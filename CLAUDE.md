# CLAUDE.md

Guidance for Claude Code in this repository. This file loads at the start of every session, so it stays short (target under 150 lines). More detail lives in places that load only when needed:
- `.claude/rules/*.md`: path-scoped rules. Each one loads only when you touch files matching its `paths:` globs.
- Nested `CLAUDE.md` files (e.g. `tools/CLAUDE.md`). These load when you work in that folder.
- `docs/features/`, `docs/adr/` and `docs/reports/`. Read these on demand.

## What this is

**Insightex** is a final-year project (Bilal Aamir and Fatima Asad, Bahria University Islamabad). It is a timestamp-grounded knowledge base for code-switched Urdu/English lecture videos. A student or teacher asks a question and gets an answer whose citations seek the video to the right moment.

- The **ASR pipeline is the committed Baseline.**
- The **visual pipeline** (scene detection + OCR) is Optional. It sits behind `visual.enabled`, is time-boxed, and must never block a Baseline milestone.
- Feature numbers (F1–F20) follow the proposal. Tiers and per-feature notes are in `docs/features/`.

## Current state (update this block at every milestone)

- **M0 to M9 complete (M9 closed 24 Dec 2026); next: M10 (book ingest) from `docs/evidence/m9/Insightex_M9_handoff.md`.** The build plan, each module's exit and its full history are in `docs/BUILD_ORDER.md` (modules M0–M20); approved reports are in `docs/reports/`. Closed modules, one line each:
  - **M0 / M0b (7–8 Oct 2026):** environment verified (`scripts/verify_env.sh` 12/12 after a cold boot; `docs/ENVIRONMENT.md`); repo scaffold, typed config (`insightex config show|validate`), commit-msg hook, decision log `docs/adr/README.md`, textbook ADR-0029 (Géron, 2nd ed.), tag `import-baseline`.
  - **M1 (9 Oct 2026):** SQLite job queue, one worker with crash recovery, GPU lease, workspaces with chained stage keys and a cache with eviction (ADR-0033 to ADR-0035; `docs/contracts/api.md`). Lectures in the old `lectures/` folder are not read and must be re-ingested. Evidence `docs/evidence/m1/`.
  - **M2 (10 Oct 2026):** upload ingestion (`insightex ingest-file`, `POST /api/ingest/upload`) through the one `normalise_media` engine (`NORMALISER_VERSION` 4; ADR-0036 to ADR-0038). Evidence `docs/evidence/m2/`. **M3 (6 Oct 2026):** link ingestion, moved onto the runner in M1 (`ingest_link`: `fetch`, `normalise`).
  - **M4 (10 Oct 2026):** `asr` stage (Whisper large-v3 in a subprocess under the GPU lease; `transcript.json` is the source of truth; ADR-0039 to ADR-0042). **Every submission needs a language** (CLI `--language`, API `language`, header `X-Insightex-Language`); lectures in an untested language are excluded from thesis evaluation numbers. Evidence `docs/evidence/m4/`.
  - **M5 (11 Oct 2026):** `index` stage and question search (ADR-0043 to ADR-0045); Day 4 Recall@3 0.8085 over 47 questions. The ADR-0043 rules and ADR-0045 configuration are no longer provisional: they were applied unchanged on two more lectures in M9, without re-comparing alternatives there. A03, A12, A23 have the right window at rank 4, with no fix (the M9 reranker failed). Evidence `docs/evidence/m5/`.
  - **M6 (15 Oct 2026):** `/ask` with the ADR-0046 rewrite (2 s timeout, original-only fallback), RRF, top 3 citations that seek to the first transcript segment inside the window (ADR-0044, ADR-0047); ADR-0046 confirmed on L3+L4 in M9, no longer provisional. Evidence `docs/evidence/m6/`.
  - **M7 (20 Nov 2026; Session 3 26 Nov; decisions (c), (e) 29 Nov):** extraction gate and comparisons C1–C4 (ADR-0048 to ADR-0053), production `extract` stage with the extraction hold `--hold-extract` (ADR-0054 to ADR-0058), extraction-improvement round 1 with nothing adopted (ADR-0060; its code in `backend/src/insightex/extract/xi/` is never production). Report `docs/reports/M7_extraction_report.md`; evidence `docs/evidence/m7/`, `docs/evidence/xi/`.
  - **M8 (20 Dec 2026):** canonicaliser frozen (arm B, τ 0.95, `graph.frozen_config_sha256` `ec05249e…e64e`, tag `m8-canonicaliser-frozen`) and the `graph` stage (ADR-0059); L2 duplicate-node rate D 0.143, W 0.000, gate passed. Report `docs/reports/M8_canonicalisation_report.md`.
  - **M9 (24 Dec 2026):** router and reranker built and gated once on L3+L4 pooled (ADR-0061 Outcome): router not adopted (graph-shaped net −1, 3 of 12 ordinary triggered, limit 2), ADR-0046 confirmed (Roman +1, English 0), reranker not adopted (net −2, p95 2,027 ms). Test A on R1: L3 Recall@3 0.909 (20/22), L4 0.871 (27/31). Report `docs/reports/M9_router_report.md`; evidence `docs/evidence/m9/`.
- **Lecture and evaluation rules still in force:**
  - **Lectures:** Day 4 is dev data. The held-out lecture `yt-5vqk6HnITko`, L2 `yt-HxdUBaCnBdE` and L3/L4 (`yt-RANHxyAvtM4`, `yt-sluoVhT0ehg`) are used up: no change made after seeing their output may be evaluated on them. The fresh lecture `yt-YyXP7yCfOIU` is extraction dev and M8 tuning data. `yt-B7TQYJLfYZQ` is not a teaching lecture. A new claim needs a new lecture.
  - **Gold and blinding:** **never label or pre-fill gold windows yourself** (the gold set is human-made). Shell commands print counts and costs only, never raw model output, until a comparison's decisions are frozen, and each comparison stays blinded until then.
- **Before any further WER gate (language promotion, ADR-0040):** re-ingest the eval lectures through normaliser v4 (older `audio.wav` files predate the start-offset padding). Lectures added before M4 session 2 show "Not transcribed"; add them again with a language.
- Before starting a module, check its open decisions in `docs/BUILD_ORDER.md` ("Pending decisions by module"). Settle them before building.

## Pipeline (target)

Each stage runs as its own process (see the GPU contract below).

ingest (URL or upload, with the lecture's language) → fetch → ffmpeg normalise → asr (faster-whisper) → 30 s grid windows → BGE-M3 dense (GPU fp16) → FAISS `IndexFlatIP` (the `index` stage; sparse was tested and dropped, ADR-0045)
                                                        ↘ Ollama concept extraction (JSON Schema, the `extract` stage) → canonicalise + bipartite `graph.json` (the `graph` stage, ADR-0059)
query → vector path of ADR-0046 (original + English rewrite, RRF; the ADR-0061 router and reranker exist but are off by default, both failed their gates) → grounded answer with validated citations → `seekTo(seconds)`

Per-video workspace: `$INSIGHTEX_DATA/workspaces/<workspace_id>/` (`yt-<id>` or `sha256-<32 hex>`), with `manifest.json` and `stages/<stage>/<key>/` per completed stage (`video.mp4`, `audio.wav`, `thumbnail.jpg` and `normalise.json` come from `normalise`; `source.json` describes the source). Later stages add their outputs here; `asr` adds `transcript.json` (the source of truth) and `transcript.vtt`. Find files with `Workspaces.stage_output_dir`.

## Commands

```bash
# Every Python/GPU command goes through the wrapper. It sets the env and CUDA libs and activates the venv.
bash ~/insightex/scripts/run_in_env.sh python <script.py> ...
# Without the wrapper, faster-whisper fails at INFERENCE time with "libcublas.so.12 is not found".

# Worker (background) + API + UI together (binds 127.0.0.1:8000; host/port from `api:` in config/default.yaml)
bash ~/insightex/scripts/dev_run.sh
# The worker is a separate process: `insightex worker`; `insightex gpu status`, `insightex cache list|pin|delete|gc`, `insightex jobs list|show`
# Ingest a local file: `insightex ingest-file <path> --confirm-rights --language <id> [--wait]` (exit 0 ok/deduplicated, 2 rejected, 1 internal error); ids: `insightex languages list`
# API alone (jobs only run while a worker runs): bash ~/insightex/scripts/run_in_env.sh python -m insightex.api
# Backend tests (offline suites; network tests only with `pytest -m network`; media fixtures only with `-m media`)
bash ~/insightex/scripts/run_in_env.sh pytest
# Frontend tests (Deno from the venv)
bash ~/insightex/scripts/test_frontend.sh
# Lint (ruff pinned in the `dev` extra: pip install -e '.[dev]'); tools/ still has pre-existing findings
bash ~/insightex/scripts/run_in_env.sh ruff check
```

Run commands from a WSL shell. Do not nest them through PowerShell (`wsl -- bash -lc "..."`), because quoting breaks `$` and `&&`.

## Environment (short version; full detail in `docs/ENVIRONMENT.md`)

- WSL2 Ubuntu-24.04 runs on a Windows host. `/mnt/e/FYP` is `E:\FYP`. The repo is `~/insightex`, runtime data is `~/insightex-data`, and both sit on the ext4 vhdx stored on `E:\FYP\wsl`.
- Main venv: `~/envs/insightex` (Py 3.12, torch cu128). It is pinned in `requirements.lock.txt`. PaddleOCR has its own venv, `~/envs/paddleocr-vl`.
- `env/insightex_env.sh` sets `INSIGHTEX_HOME`, `INSIGHTEX_DATA`, `INSIGHTEX_MODEL_CACHE_MASTER`, `HF_HOME`, `HF_HUB_OFFLINE=1`, `TORCH_HOME`, `OLLAMA_BASE_URL` and CUDA `LD_LIBRARY_PATH`.
- The runtime HF cache is `~/cache/huggingface` (ext4). The master copy is `E:\FYP\cache`.
  - **Never point caches at `/mnt/e`.** DrvFS loads are 3.5–7x slower; this was tested and rejected.
  - To add a model: download it with `HF_HUB_OFFLINE=0 HF_HOME=$INSIGHTEX_MODEL_CACHE_MASTER/huggingface`, `cp -ru` it into `~/cache/huggingface/hub/`, then verify with `tools/audit_env/run_F7_check.py`.
- Ollama runs on Windows at `127.0.0.1:11434`. WSL reaches it as `localhost` through mirrored networking.
  - **Never set `OLLAMA_HOST=0.0.0.0`.**
  - Bilal starts it by hand, through the Ollama app, only while working on the FYP (the logon task `Insightex Ollama` exists but he cancels it on purpose). If it is not running, ask him to start it.
  - **The app's auto-update must stay off** (`auto_update_enabled = 0` since 13 Nov 2026): the app installed 0.40.15 by itself on 9 Nov 2026, and 0.40.2, the frozen M7 version, was reinstalled on 13 Nov (`docs/ENVIRONMENT.md` section 5). Before any measured run, `python3 docs/evidence/m7/scripts/check_ollama_frozen.py` must print OK (version, `gemma4:e4b` digest, no staged installer); on STOP, do not run and tell Bilal.
- Do not search, modify or delete `E:\FYP\cache`, `E:\FYP\LLMs`, `E:\FYP\wsl` or `E:\FYP\docker`. The original pre-migration files on `E:\FYP` are the backup.
- Nothing project-related should grow on C:.

## GPU / VRAM contract (RTX 3070, 8 GB) — hard rules

- Never run two CUDA stages at once. Each stage is its own subprocess and must exit fully before the next one starts.
- Ollama (`qwen3.5:latest`) alone peaks at about 7.4 GB at `num_ctx` 8192 (measured 2026-10-07), leaving 510 to 818 MiB depending on the Windows desktop's VRAM use (`docs/ENVIRONMENT.md`). Always set `num_ctx` explicitly; 16384 spills to CPU.
- Before any GPU run, check `ollama ps`, then run `ollama stop <model>` if a model is loaded. Ask the user before stopping Ollama.
- Unloading the model through the GPU lease (ADR-0033) is the approved way to free VRAM and needs no confirmation; stopping the Ollama service still does.
- Ollama calls go through `insightex.llm.ollama_client.chat_json`: `/api/chat` with a JSON Schema `format`, `think: false`, `keep_alive: "10m"`, `num_ctx` required (default 8192), `temperature` 0, `num_predict` explicit (default 1024).
  - Estimated prompt tokens + `num_predict` must fit in `num_ctx`; `done_reason: length` is an error, never parsed.
  - In a `finally` block, call `unload()` (`keep_alive: 0`, then poll `/api/ps` until the model is gone).
  - Full contract and measurements: `docs/adr/0002-ollama-call-contract.md`.
- Query time: the GPU belongs to Ollama. BGE-M3 question encoding (CPU fp32, loaded and warmed at API startup, about 2.3 GiB RAM) runs inside the API process; the reranker will too.
- Normalisation (ffmpeg, libx264) is CPU-only and takes no GPU lease.

## Decisions already made (don't relitigate without new evidence)

Each decision has an ADR in `docs/adr/` (index: `docs/adr/README.md`, the decision log). Decision records are in `docs/reports/`.

- **Embeddings:** `BAAI/bge-m3`, on 30 s non-overlapping windows of native-script Whisper text. Never embed Roman Urdu; it is used only for WER.
- **Retrieval:** L2-normalised embeddings searched with `IndexFlatIP`. Candidates are adopted only by the ADR-0043 rules: a hit covers >= 50% of a gold span, overlapping windows are de-duplicated, and a candidate needs wins - losses >= 2 (a tie keeps the simpler option). Fixed 30 s grid, stride 30 s, dense only, CPU fp32 questions (ADR-0045). The old bake-off's "strictly overlaps" rule is retired.
- **Bake-off numbers:** use only `docs/reports/embedding_bakeoff/results_seq1024/`. When re-running, pass `--max-seq-length 1024`. Older artefacts are in tag `import-baseline`.
- **Link ingestion:** a single path for every source, which is to download fully and play locally (no embedded YouTube player). Link sources are kept after normalising (ADR-0035); uploaded originals are deleted unless `ingest.file.keep_original`.
- **Media normalisation (ADR-0036 to ADR-0038):** every source goes through `normalise_media`. Never add a second normalisation path.
  - `audio.wav` (16 kHz mono) is always derived from `video.mp4` with start padding, never from the source, so transcript time equals player time.
  - `video.mp4` must stay within one frame of A/V sync even in a player that ignores all MP4 edit lists (bound: one frame or the AAC priming, whichever is larger). So libx264 runs with `bframes=0`, copied video is re-encoded when its ignored-edit-list skew exceeds the bound, and `-avoid_negative_ts make_zero` is not used.
  - Any change to normalisation must keep the flash/beep sync tests passing, both honouring and ignoring edit lists, and must bump `NORMALISER_VERSION`.
- **Infrastructure:** no Celery, Redis, Docker Compose or Neo4j until the core pipeline is validated. Use SQLite jobs with one worker.
- Read `docs/reports/Embedding_Report.md` and `docs/reports/OCR_report.md` before changing anything they cover.
- **Whisper:** large-v3 (ADR-0039). The language is chosen per lecture from a two-tier list; Hindi -> `ur` is the only tested entry, every other language is untested, there is no default and no auto-detect (ADR-0040). Everything users read is English (ADR-0041). Stage design and failure codes: ADR-0042. A language moves to tested only through the WER gate in ADR-0040.
- **M7 extraction model:** Gemma 4 E4B (ADR-0050, C1 tie on Day 4 gold v2 and v2.1, smaller VRAM peak kept).
- **M7 extraction input:** the original-language transcript, not an English translation (ADR-0051, C2 tie on Day 4 gold v2.1).
- **M7 extraction unit:** one window per call, not batches (ADR-0052, C3 tie on Day 4 gold v2.1).
- **M7 extraction context:** the window alone, no previous-window context (ADR-0053, C4 context arm invalid on Day 4).
- **M7 production stage:** reload per call (`extract.stage.keep_alive` 0, ADR-0054 decision 2); keeping the model loaded failed ADR-0056's rule and can come back only through a quality check on a fresh lecture.
- **M8 canonicalisation (ADR-0059, Amendments 1 and 2):** arms 0/A/B/C compared by D and W against hand clusters; W ≤ 0.05 per lecture; graph is bipartite (concept → window `mentioned_in` only); node labels are raw model labels, Latin script preferred; model relations off by default.
- **M7 relations and importance (ADR-0058):** the stage keeps producing both unchanged, but stage-v2 model relations are **unevaluated and must not be used** by M8, F5, F9 or F10 (M8 builds its own edges; its graph builder ignores model relations unless a default-off config switch is turned on by a later ADR with a passing evaluation). Importance is unevaluated until M14's F4 labels and is not shown in any UI before then.
- **M9 router and reranker (ADR-0061 Outcome):** neither adopted. `retrieval.router_enabled` and `retrieval.reranker_enabled` stay false; turning either on needs a new ADR with a passing evaluation on a new lecture. L3 and L4 are used up for M9.
- **Still open:** textbook (M0b), Test B and Test C (moved to M17, ADR-0061).

## Working norms

- Production code goes in `backend/src/insightex/` (workers in `workers/`, UI in `frontend/`). Diagnostic and benchmark scripts go in `tools/`; they are standalone and must never import from `backend/`. When a tool needs a production file (e.g. the extraction schema), it keeps a byte-identical copy and a backend test checks the copy. Tool tests that should run with the suite are added to `testpaths` in `pyproject.toml` (now `tools/label_concepts/tests`).
- Trust output files over chat summaries, because earlier agent summaries misreported numbers. Recompute derived figures from the files, and tie every number to its window, model and run.
- Ask before downloads, `sudo`, torch installs or stopping Ollama.
- Do not generate labelled query ranges from the SRT, because that makes the evaluation circular.
  - Do not call labels "hand-labelled" or "spot-checked" unless the user confirms it.
  - Verify on synthetic fixtures, not on the real lecture.
- Recommend, but let the user make final model and design calls.
  - State limits honestly and mark unverified claims as unverified.
  - Label carried-over measurements as not re-run.
  - Frame risky technical claims as decision gates with a measurable exit, not as assertions.
- No hardcoded tunables in `backend/src/`. A new tunable goes into `config/default.yaml` with a comment (one line, with unit) and is read through the typed settings object (`insightex.core.config`). Entry points load settings once and pass them down.
- Every new or changed project decision gets an ADR in `docs/adr/` (template: `docs/adr/template.md`). A new decision gets a new ADR; a changed decision gets a new ADR that supersedes the old one, and the old ADR is never rewritten beyond its status line.
- Anything a browser plays needs a by-hand browser check before its module closes; ffmpeg-based measurements do not prove browser behaviour (ADR-0038).
- After any automated lint fix, run the full test suite (a ruff autofix once broke `sqlite3.Row` access).
- Git: do not add a Claude co-author trailer to commits.

## Where to look

| Need | File |
|---|---|
| Directory map; models, storage map, VRAM budget | `README.md`; `docs/MODELS.md` |
| Build plan, exit criteria, pending decisions; per-feature spec (F1–F20) | `docs/BUILD_ORDER.md`; `docs/features/README.md` |
| Why a decision was made; the decision log (one ADR per decision, index and status, ADR-0001 to ADR-0061) | `docs/adr/`, `docs/reports/`; `docs/adr/README.md` |
| API contract (ingest link/upload, jobs, SSE, library) | `docs/contracts/api.md` |
| Extraction schema v1 (gold labels and model output, ADR-0048); the old draft `docs/contracts/extraction.json` is superseded | `backend/src/insightex/extract/extraction.schema.json` |
| M7 labelling rules and the gold-label tool; draft JSON Schema of the ASR segment list (id, start, end, text, avg_logprob, no_speech_prob) | `docs/labelling/m7_concepts.md`, `tools/label_concepts/README.md`; `docs/contracts/segments.json` |
| Current environment state, how to verify (`scripts/verify_env.sh`); Ollama call contract (ADR) and probe measurements | `docs/ENVIRONMENT.md`; `docs/adr/0002-ollama-call-contract.md`, `docs/measurements/` |
| Setup and after-restart steps; proposal and feature list (placeholder; documents not added yet) | `docs/runbooks/setup.md`, `docs/runbooks/after_restart_checklist.md`; `docs/proposal/README.md` |
| Reports: `Embedding_Report`, `OCR_report`, `vl_probe_REPORT`, `PRE_MIGRATION_AUDIT`, `MIGRATION_REPORT`, `M7_extraction_report`, `M8_canonicalisation_report`, `M9_router_report` | `docs/reports/` |
| Test lecture (mp4, WAVs, SRT/JSON, Roman-Urdu reference, queries) | `~/insightex-data/eval/day04_batch_vs_online/` |