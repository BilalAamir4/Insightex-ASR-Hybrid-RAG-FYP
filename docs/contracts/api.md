# HTTP API contract

Base: `http://127.0.0.1:8000`. JSON in and out. Errors are `{"error": {"code": "<CODE>", "message": "<text for a person>"}}` with a 4xx status (request-body validation errors that FastAPI raises itself keep its 422 shape). Field names below are stable; fields are only added.

The API enqueues and reads jobs; the worker (`insightex worker`) runs them. On startup the API runs the idempotent `db migrate`.

## Ingest

`POST /api/ingest/probe` `{"url": "..."}` returns metadata without downloading (and, for a YouTube link already in the library, answers from disk):

```json
{"canonical_id": "yt:a7YHpixqiUg", "workspace_id": "yt-a7YHpixqiUg", "source_type": "youtube",
 "normalized_url": "https://www.youtube.com/watch?v=a7YHpixqiUg", "title": "...", "uploader": "...",
 "duration_s": 1140.0, "thumbnail_url": "https://i.ytimg.com/...", "exists_locally": false}
```

`workspace_id` is `null` for links that are not YouTube (the id is the content hash, known after download).

`GET /api/languages` returns the selectable lecture languages (ADR-0040), tested first, each group sorted by label; the tier always comes from the current `config/languages.yaml`:

```json
{"groups": [
  {"tier": "tested", "label": "Tested", "languages": [{"id": "hindi", "label": "Hindi (including Hindi-English mixed)", "tier": "tested"}]},
  {"tier": "untested", "label": "Not tested — transcription quality unknown", "languages": [{"id": "afrikaans", "label": "Afrikaans", "tier": "untested"}, "..."]}
]}
```

`POST /api/ingest/link` `{"url": "...", "rights_confirmed": true, "language": "hindi"}` returns **202**:

```json
{"job_id": "d6d9b09576704269871640c87b32b77d", "workspace_id": "yt-a7YHpixqiUg", "deduplicated": false}
```

- `workspace_id` of a non-YouTube link is `pending-<job_id>` until `fetch` finishes; the job document then carries the final `sha256-...` id.
- `deduplicated: true` means a queued or running job for the same workspace (YouTube) or the same normalised URL (other links) **and the same language** was returned.
- `language` is required: an `id` from `GET /api/languages`. There is no default.
- **400**: `RIGHTS_NOT_CONFIRMED` (anything but JSON `true`), `MISSING_LANGUAGE`, `UNKNOWN_LANGUAGE` (the message names the value), `UNSUPPORTED_URL`, `PLAYLIST_NOT_SUPPORTED`. Nothing is enqueued.

`GET /api/ingest/limits` returns `{"max_upload_bytes": 4294967296}` (`ingest.url.max_download_bytes`).

`POST /api/ingest/upload` takes the file as the **raw request body** (not multipart). Request headers:

| Header | Meaning |
|---|---|
| `Content-Type: application/octet-stream` | |
| `Content-Length` | required |
| `X-Insightex-Filename` | percent-encoded original name; display text only |
| `X-Insightex-Rights-Confirmed: true` | must be exactly `true` |
| `X-Insightex-Language` | required; a language `id` from `GET /api/languages` (percent-encoded) |

Checks run before any body byte is read, in this order: rights missing or not `true` → **400** `RIGHTS_NOT_CONFIRMED`; language missing → **400** `MISSING_LANGUAGE`, not in the list → **400** `UNKNOWN_LANGUAGE`; no valid `Content-Length` → **411** `LENGTH_REQUIRED`; length 0 → **400** `EMPTY_FILE`; over the limit → **413** `TOO_LARGE`; another upload running → **409** `UPLOAD_BUSY`; free-space rule → **507** `INSUFFICIENT_DISK`. These responses carry `Connection: close`. While the body streams, more or fewer bytes than `Content-Length` or a dropped connection → the staged copy is deleted and the answer is **400** `UPLOAD_INTERRUPTED`.

On success: **202** `{"lecture_id": "sha256-<32 hex>", "job_id": "...", "deduplicated": false}`. If a job for the same bytes and language is already queued or running, that job's id is returned with `deduplicated: true` (202). If an up-to-date lecture already exists with a current transcript in the same language: **200** `{"lecture_id": "...", "job_id": null, "deduplicated": true}`. Follow the job with `/api/jobs/{job_id}/events`; a media rejection (`NO_VIDEO_STREAM`, `NO_AUDIO_STREAM`, `NOT_A_VIDEO`, `TOO_SHORT`, ...) appears as the failed `normalise` stage's error (`IngestRejected: <CODE>: <message>`); an ASR failure appears on the `asr` stage as `AsrError: <CODE>: <message>` (`INSUFFICIENT_VRAM`, `GPU_NOT_AVAILABLE`, `MODEL_LOAD_FAILED`, `GPU_OUT_OF_MEMORY`, `TRANSCRIBE_CRASHED`, `TRANSCRIBE_TIMEOUT`, `EMPTY_TRANSCRIPT`, `MISSING_LANGUAGE`, `UNKNOWN_LANGUAGE`); a concept extraction failure appears on the `extract` stage as `ExtractStageError: <CODE>: <message>` (see "Concept extraction" below). Submitting the same file in another language queues a new job that re-runs only `asr`; its transcript replaces the old one (ADR-0042). There is no CORS: other origins cannot call this endpoint from a browser (ADR-0037).

## Jobs

`GET /api/jobs/{job_id}` (404 `JOB_NOT_FOUND`), `GET /api/jobs?limit=20&status=queued|running|succeeded|failed|cancelled` (newest first, `limit` 1 to 200; 400 for an unknown status):

```json
{"id": "d6d9...", "kind": "ingest_link", "status": "running",
 "workspace_id": "yt-a7YHpixqiUg", "workspace_deleted": false,
 "created_at": "2026-10-09T08:15:02.123Z", "started_at": "2026-10-09T08:15:03.001Z", "finished_at": null,
 "error": null,
 "stages": [
   {"name": "fetch", "status": "succeeded", "progress": 1.0, "message": null, "error": null},
   {"name": "normalise", "status": "succeeded", "progress": 1.0, "message": null, "error": null},
   {"name": "asr", "status": "running", "progress": 0.31, "message": "Transcribed 3:33 of 11:28", "error": null}
 ],
 "language": {"id": "hindi", "label": "Hindi (including Hindi-English mixed)", "tier": "tested"},
 "warnings": []}
```

Stage `status`: `pending | running | succeeded | cached | skipped | failed | cancelled` (`skipped`: the `extract` stage of a held lecture, message `extraction held`; shown as "Skipped (extraction held)", ADR-0054). A stage `error` holds `Type: message` and a trimmed traceback; show its first line. `workspace_deleted` is true for a finished job whose workspace directory is gone. `language` is the job's language with its **current** tier (`null` for jobs from before M4 session 2; `tier` is `null` if the id was removed from the config). `warnings` are the transcript warnings (`{code, message, segment_ids}`: `TEMPERATURE_FALLBACK`, `HIGH_COMPRESSION_RATIO`) once the job's `asr` stage succeeded or was cached, followed by `{"code": "EXTRACT_WINDOWS_FAILED", "failed": k, "windows": n}` once its `extract` stage succeeded or was cached with failed windows. ASR progress is the last transcribed second over the audio duration, updated at most every 2 s and only after 2 more percentage points.

`GET /api/jobs/{job_id}/events` is Server-Sent Events (`Content-Type: text/event-stream`, `Cache-Control: no-cache`, `X-Accel-Buffering: no`). The first event is sent at once; later ones only when the document changes:

```
event: status
data: {<the job document above, one line>}

: keepalive
```

A `: keepalive` comment is sent after `api.sse_keepalive_s` of silence. After the event with `succeeded`, `failed` or `cancelled` the server closes the stream. The database is polled every `api.sse_poll_interval_s`.

`POST /api/jobs/{job_id}/cancel` and `POST /api/jobs/{job_id}/retry` return the job document. **409** `INVALID_STATE` when the job is already final (cancel) or not failed/cancelled (retry); 404 for an unknown job. A running job stops at its next progress call, so the cancel response can still say `running`.

## Library

| Request | Response |
|---|---|
| `GET /api/lectures` | `{"lectures": [{"lecture_id", "title", "duration_s", "thumbnail_url", "created_at", "language", "searchable"}]}`, newest first; only workspaces whose `normalise` stage is complete. `searchable` is true when the lecture has a search index built with the configured model and the current windows format (a question can be asked, ADR-0047). `language` is `{id, label, tier}` of the current transcript (tier from the current config), or `null` when the lecture has no transcript. `extraction` is `{state, windows, failed}` (see "Concept extraction"). `graph` is `{"state"}`: `done` (the concept graph is published at the key a job would use now), `skipped` (the last job skipped the graph stage, for example because extraction is held), `outdated` (published only at an older key) or `none`; no labels, ids or counts (ADR-0061 decision 2) |
| `GET /api/lectures/{id}` | the item above plus `video_url`, `max_question_chars` (the ask box's limit, ADR-0047), `external_timestamp_url_template` (`null` unless YouTube) and `warnings` (the `{code, detail}` list from `normalise.json`, for example `AUDIO_NEAR_SILENT`, `ROTATED`, followed by the current transcript's `{code, message, segment_ids}` warnings, `TEMPERATURE_FALLBACK` and `HIGH_COMPRESSION_RATIO`, then the published extraction's `{code: EXTRACT_WINDOWS_FAILED, failed, windows}`; the UI shows a plain sentence per code, never the code) |
| `GET/HEAD /api/lectures/{id}/video` | `video/mp4`, Range requests (`206`, `Content-Range`, `416`) |
| `GET/HEAD /api/lectures/{id}/thumbnail` | `image/jpeg` |
| `DELETE /api/lectures/{id}` | **204**; **409** `LECTURE_BUSY` while a queued or running job uses it; 404 `LECTURE_NOT_FOUND` |

`{id}` is a workspace id (`yt-<id>` or `sha256-<32 hex>`). The player page keeps `?lecture=<id>`.

## Concept extraction (M7 Session 3, ADR-0054)

`ingest_link` and `ingest_file` jobs have a fifth stage, `extract` ("Find concepts"), after `index`. Its progress message is `Finding concepts: window i of n` (plus `, k failed`). The job succeeds when at least one window gave valid concepts; failed windows give the `EXTRACT_WINDOWS_FAILED` warning on the job and the lecture. The stage fails with one of these codes:

| Code | When |
|---|---|
| `EXTRACT_MODEL_MISMATCH` | Ollama serves the model with another digest than the evaluated one |
| `EXTRACT_MODEL_MISSING` | the model (`extract.stage.model`) is not in Ollama, at the start check or mid-run |
| `EXTRACT_OLLAMA_VERSION` | Ollama is not the evaluated version and `extract.stage.allow_other_ollama_version` is off |
| `EXTRACT_SELF_TEST_FAILED` | Ollama answered the over-long test prompt instead of refusing it |
| `EXTRACT_ALL_WINDOWS_FAILED` | every window was still invalid after its retry |
| `EXTRACT_OLLAMA_UNREACHABLE` | Ollama could not be reached, or did not answer within `ollama.request_timeout_s` (different messages) |
| `EXTRACT_OLLAMA_ERROR` | Ollama returned another HTTP error; the message names the window and the HTTP status, never the body |
| `INSUFFICIENT_VRAM`, `GPU_NOT_AVAILABLE` | the VRAM pre-flight |

The lecture's `extraction` is `{"state", "windows", "failed"}`. `state`, checked in this order: `held` (an unreleased extraction hold), `done` (published at the key a job would use now), `failed` (the latest finished job with an `extract` stage failed there), `outdated` (published only at an older key), `none`. `windows` and `failed` are the published extraction's counts, `null` without one.

**The extraction hold** is CLI only: `insightex ingest <youtube url> --hold-extract` or `insightex ingest-file <path> --hold-extract` runs every stage except `extract` (`skipped`, no model call, no GPU lease) and records a sticky hold in the workspace manifest. It is refused before any job with `EXTRACT_HOLD_JOB_ACTIVE` (a job for the lecture is queued or running) or `EXTRACT_HOLD_AFTER_EXTRACTION` (the lecture was already extracted); a non-YouTube link is refused without a code. `insightex extract-hold release <lecture_id>` enqueues a job of kind `extract_hold_release` (no stages: `stages` is `[]`), which writes `released_at`; a later re-add extracts. `insightex extract-hold list` lists held lectures. A held lecture is never evicted from the cache.

## Concept graph (M8 Session 3, ADR-0059)

`ingest_link` and `ingest_file` jobs have a sixth stage, `graph` ("Build concept graph"), after `extract`. It writes `graph.json` (schema `backend/src/insightex/graph/graph.schema.json`) and `graph_run.json` (counts and costs only). It is `skipped`, with nothing published:
- while `graph.frozen_config_sha256` is null (the canonicaliser is not frozen yet), with the message `canonicaliser not frozen`;
- whenever `extract` is skipped (the extraction hold), with the message `extract skipped: extraction held`;
- on a lecture listed in `graph.stage.hold_until_tag` until its git tag exists, with the message `graph held until tag <tag> exists` (L2 waits for `m8-l2-clusters-frozen`).

A failed `extract` fails the job before `graph`. The stage fails with one of these codes:

| Code | When |
|---|---|
| `GRAPH_CONFIG_MISMATCH` | `graph.canonicaliser` hashes to something other than `graph.frozen_config_sha256` (ADR-0059 decision 5) |
| `GRAPH_CONFIG_INCOMPLETE` | arm B without `tau`, or arm C without `tau_low` |
| `GRAPH_MODEL_MISMATCH` | arm C: the served confirmation model is not the frozen extraction model and digest |
| `GRAPH_OLLAMA_VERSION` | arm C: Ollama is not the frozen version |
| `GRAPH_OLLAMA_ERROR` | arm C: Ollama unreachable, an HTTP error, or the truncation self-test failed |
| `GRAPH_INVALID` | the built graph failed the decision 10 checks; nothing was published |

The graph is not exposed through the API yet (M9).

## Search

| Request | Response |
|---|---|
| `POST /api/lectures/{id}/search` with `{"question": str (1 to 2000 chars), "k"?: int (1 to 100), "dedupe"?: bool (default true)}` | `{"lecture_id", "index_config_id", "hits": [{"rank", "window_id", "start", "end", "score"}]}`, best first; `start`/`end` are seconds on the video timeline; `score` is cosine similarity. With `dedupe`, a window overlapping a better one by more than `retrieval.dedupe_min_overlap_s` is dropped (ADR-0043). **404** `LECTURE_NOT_FOUND`; **409** `LECTURE_NOT_SEARCHABLE` while the lecture has no search index or its index was built with another model revision. No window text is returned (ADR-0041). |

The question is encoded in the API process on the CPU in float32 (`retrieval.query_device`, `retrieval.query_dtype`); the model loads on the first question and stays loaded. A citation should seek to the start of the first transcript segment inside the hit's window (ADR-0044); the segment time is not in this response yet (M6).

### Ask (M6, ADR-0047)

| Request | Response |
|---|---|
| `POST /api/lectures/{id}/ask` with `{"question": str}` | `{"lecture_id", "index_config_id", "citations": [{"rank", "start", "end", "seek_s"}], "rewrite": {"used": bool, "fallback_reason": str \| null}, "route": "vector" \| "merge"}`. At most `retrieval.citations` (3) citations, best first, windows not overlapping each other; `start`/`end` are the window's time range and `seek_s` the start of the first transcript segment inside it (what a click seeks to), all in seconds. No text, scores or window ids. **400** `QUESTION_EMPTY`, `QUESTION_TOO_LONG` (over `retrieval.max_question_chars`, 300; the question is never echoed); **404** `LECTURE_NOT_FOUND`; **409** `LECTURE_NOT_SEARCHABLE`. `fallback_reason` is one of `rewrite_disabled`, `gpu_busy`, `llm_not_loaded`, `llm_unreachable`, `timeout`, `unusable`, `error` (the search then used the original question only; ADR-0046). `route` is `"vector"` (the router is off, the lecture's `graph.state` is not `done`, or the question and its rewrite name no concept of the graph) or `"merge"` (the M9 router added the windows of the named concept as a third ranking, ADR-0061 decision 3); nothing says which concept matched. The router is off by default (`retrieval.router_enabled`) |
| `POST /api/lectures/{id}/warm-up` | **202** `{"state": "started" \| "skipped", "reason"}`; loads the rewrite model in the background when the GPU lease is free. Same 404/409 as `ask` |

Transcripts are internal (ADR-0041): no endpoint serves `transcript.json` or `transcript.vtt`.
