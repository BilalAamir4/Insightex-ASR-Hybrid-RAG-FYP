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

- **Phase 0 (Foundation) complete; M1 to M7 complete; M7 Session 3 (production extraction stage) closed 26 Nov 2026; decisions (c) and (e) closed 29 Nov 2026 (ADR-0057, ADR-0058); M8 step 1 done 29 Nov 2026 (`99b1421`), M8 on hold 3–12 Dec 2026 for the extraction-improvement round (ADR-0060, closed 12 Dec 2026: nothing adopted, configuration A kept); M8 resumed 12 Dec 2026 with ADR-0059 Accepted (Amendments 1–5); **M8 closed 20 Dec 2026** (report `docs/reports/M8_canonicalisation_report.md` approved); **M9 closed 24 Dec 2026** (router simplified: vector path, router off; reranker not adopted; report `docs/reports/M9_router_report.md` approved); next: M10 (book ingest) from `docs/evidence/m9/Insightex_M9_handoff.md`.** The build plan is in `docs/BUILD_ORDER.md` (modules M0–M20, each with exit criteria).
- **Done:**
  - M5 retrieval (11 Oct 2026): `index` stage after `asr` (fixed 30 s grid windows, BGE-M3 dense fp16 on the GPU, FAISS `IndexFlatIP` per lecture, ADR-0044/0045), `POST /api/lectures/{id}/search` (question encoded on CPU fp32 in the API process, loaded and warmed at startup, window times and scores only), `insightex search`, Test A scorer `tools/eval_retrieval/score.py`. Gates (ADR-0043, Day 4 lecture; **no longer provisional:** the ADR-0043 rules and the ADR-0045 configuration were applied unchanged on two more lectures in M9, without re-comparing alternatives there): fixed grid stride 30 s and dense only kept (snapping, 15 s stride, sparse all tied); CPU fp32 questions equal GPU fp16 (G1 passed); Recall@3 0.8085 over 47 questions, 0.8696 for English. **Open: G4 says a Roman Urdu fix is needed (Roman twins: 3 net losses over 23 pairs); decided in ADR-0046 (Accepted; **confirmed on L3+L4 in M9, no longer provisional**: rewrite every question into English with the LLM, search both, RRF; gate G5 passed), built in M6. A03, A12, A23 (and twins) have the right window at rank 4: the M9 reranker failed its gate, so no fix.** The re-add check now compares every stage's own cache key. Evidence `docs/evidence/m5/`.
  - M4 ASR stage (10 Oct 2026): `asr` runs after `normalise` in both ingest pipelines. Whisper large-v3 runs in a subprocess per job under the GPU lease and writes `transcript.json` and `transcript.vtt` (schema `docs/contracts/transcript.schema.json`; the VTT is a developer check only). **Every submission needs a language** (CLI `--language`, link API `language`, upload header `X-Insightex-Language`, a required dropdown): chosen per lecture from `config/languages.yaml`, no default, no auto-detect (ADR-0040). Hindi (Whisper code `ur`, evidence ADR-0039) is the only tested language; all others are untested and shown with an "Untested language" badge; untested lectures are excluded from thesis evaluation numbers. Users read English only; transcripts are internal and never shown (ADR-0041). Stage design: ADR-0042. `tools/m4_verify` 12/12 (Day 4: 351 segments identical to the gate, RTF 0.113, peak 4,523 MiB above baseline); evidence `docs/evidence/m4/`.
  - M2 upload ingestion (10 Oct 2026): `insightex ingest-file` (CLI) and `POST /api/ingest/upload` (raw streamed body, ADR-0037) feed one shared normalisation engine (`normalise_media`, `NORMALISER_VERSION` 4) that link ingestion also uses. Validation and the closed error-code table are in ADR-0036. The A/V sync invariant is in ADR-0038 (see "Decisions already made"). `tools/m2_verify` 13/13 on the Day 4 lecture; the by-hand browser checklist passed after the ADR-0038 fix. Evidence: `docs/evidence/m2/`.
  - M1 core (9 Oct 2026): SQLite job queue + single worker with crash recovery and resume, GPU lease, workspaces with chained stage keys and a cache index with eviction (ADR-0033 to ADR-0035). Link ingestion runs on the runner as the `ingest_link` pipeline (`fetch`, `normalise`); the API exposes jobs, Server-Sent Events progress, the library and delete (`docs/contracts/api.md`). One job system, one workspace layout (`$INSIGHTEX_DATA/workspaces/`). Lectures in the old `lectures/` folder are not read and must be re-ingested. Evidence: `docs/evidence/m1/`.
  - M0b repo scaffold, typed config and decision log (8 Oct 2026): `config/default.yaml`, `insightex config show|validate`, commit-msg hook, ADRs in `docs/adr/` (decision log: `docs/adr/README.md`), textbook chosen (ADR-0029: Géron, Hands-On Machine Learning, 2nd Edition). Repo and tag `import-baseline` exist.
  - M0 environment verification (7 Oct 2026): cold-boot pass, `scripts/verify_env.sh` 12/12 after a full Windows restart with Ollama started by Task Scheduler. State in `docs/ENVIRONMENT.md`, Ollama contract in `docs/adr/0002-ollama-call-contract.md`.
  - M3 link ingestion (6 Oct 2026), moved onto the runner in M1.
- **Done (M6):**
  - M6 (ADR-0047): session A done (14 Oct 2026): `POST /api/lectures/{id}/ask` (ADR-0046 rewrite with the 2 s timeout and fallback, RRF, de-duplicate, top 3 citations with `seek_s`), `POST .../warm-up`, `searchable` on the lecture document, JSON count-only log lines (no question text). Session B done (14 Oct 2026): ask box + up to 3 citation buttons on the player page, `index` progress label, warm-up on open and after `llm_not_loaded`, `tools/m6_verify` 13/13 (`docs/evidence/m6/`). **M6 closed 15 Oct 2026: manual browser checklist signed (`docs/evidence/m6/manual_check_report.md`; audio at cited moments and the old-lecture disabled box not checked).** A citation seeks to the start of the first transcript segment inside the window (ADR-0044).
- **Done (M7, closed 20 Nov 2026):** report `docs/reports/M7_extraction_report.md` (approved). Held-out lecture `yt-5vqk6HnITko` (Krish Naik Hindi, performance metrics) run once with the final configuration: 40 of 40 windows valid, concept P 0.136 R 0.412 F1 0.204 adjudicated (string rule 0.161), human ceiling 0.190 vs model 0.085 on 10 shared windows (string rule), no gold relations, 1 gold important window; Day 4 F1 0.320. **The held-out lecture is used up: no change made after seeing its output may be evaluated on it.** Session 3 (the production extraction stage) is in the bullet below. History: Session 1 done (15 Oct 2026): extraction schema v1 (`backend/src/insightex/extract/extraction.schema.json` + `extraction_schema.py`; byte-identical copy in `tools/label_concepts/`, kept equal by a test), labelling guide `docs/labelling/m7_concepts.md`, labelling tool `tools/label_concepts/` (sample, serve, validate, agreement, merge), gate rules **ADR-0048 Accepted (15 Oct 2026)**; labelling page browser check passed; Day 4 `sample.json` committed. Day 4 dev gold = census of 20 windows (0, 3, 5 reserved as guide examples), labelled by Bilal (ADR-0048 Amendment 1; gold = his labels). Amendment 3 (17 Oct 2026): Fatima labels the 10 shared windows blind as a second annotator; `agreement --a bilal --b fatima` (string rule only, on the frozen `bilal_pre_review.json`) is the inter-annotator figure, compared only with string-rule-only model F1; Bilal may then correct clear errors on those windows, each logged (`log-correction`); `bilal_repeat` dropped. Amendment 4 (18 Oct 2026): invalid relations in any Day 4 gold window may be deleted or reversed (`log-correction --amendment 4`; concepts, aliases, importance unchanged); windows 14 and 15 corrected under it. **Day 4 dev gold merged (18 Oct 2026):** `gold.json` sha256 `7fcec636…a4ff`, 20 windows, 27 concepts, 1 relation (window 16), so Day 4 relation scores are not meaningful; review in `docs/labelling/m7_day4_agreement_review.md`. Guide rule update done ("Unnamed concepts", 17 Oct 2026; the guide is now frozen); Amendment 2 adds comparison C4 (previous-window context) after C3. **Never label or pre-fill gold windows yourself**; the gold set is human-made. Session 2a done (17 Oct 2026, synthetic fixtures only): scorer + blind adjudication sheet in `tools/label_concepts` (`score`, `compare`, `adjudication-sheet`, `adjudicate`; append-only `adjudications.json`), harness `insightex extract-eval run|measure` (`backend/src/insightex/extract/`, arms in `config/m7_arms.yaml`, `extract:` config; refuses to run until `extract.prompt_file`/`prompt_sha256` are frozen), evidence layout `docs/evidence/m7/README.md`. Session 2b (18 Oct 2026): prompt iteration v1–v4 on Day 4 (qwen3.5), v2 frozen; C1 ran (both arms valid). **Amendment 5 (20 Oct 2026): gold v1 breaks the guide's explanation rule and canonical names, so C1 adjudication is stopped (the v1 sheet is void and unopened) and Bilal relabels Day 4 as gold v2 (`relabel-*` commands; gold v1 and its tag unchanged); Amendment 6 (22 Oct 2026) also allows adding concepts in that pass; gold v2 frozen (tag `m7-day4-gold-v2-frozen`); Amendment 7: gold v2.1 = v2 plus one concept added after seeing model output (tag `m7-day4-gold-v2.1-frozen`).** **C1 decided: ADR-0050 (Accepted 25 Oct 2026), Gemma 4 E4B kept on a tie; Gemma read-through `docs/evidence/m7/c1_gemma_readthrough.md`, no prompt change.** **C2 decided: ADR-0051 (Accepted 9 Nov 2026), original-language input kept on a tie** (gold v2.1 only, ADR-0048 Amendment 8; arm A = the C1 Gemma run, reused after an identity check; arm B = Gemma's own per-window English, frozen translation prompt `m7_translate_v2.txt`, translation stage keyed by window text/model digest/prompt sha256, harness v8, `extract-eval run --fresh` for measured cost). **C3 decided: ADR-0052 (Accepted 9 Nov 2026), single-window calls kept on a tie** (k = 5 checked, Amendment 9; arm A = the C1 Gemma run reused; a window 19–22 blinding exposure recorded, decision independent of it). **C4 decided: ADR-0053 (Accepted 9 Nov 2026), window-only input kept: the context arm was rejected on validity** (window 6: a relation with head = tail, both attempts; scores informational only; frozen context block `m7_context_block_v1.txt` kept for the record, unused). **The Day 4 comparisons C1–C4 are complete.** Final configuration: Gemma 4 E4B, original-language transcript, one window per call, no context, frozen prompt v2 (`c7e061fc…`) alone. Held-out run and report done (handoff 4, then the report above). Shell commands print counts and costs only, never raw model output, until a comparison's decisions are frozen (`docs/evidence/m7/scripts/validity_cost.py`). Each comparison stays blinded (no scores, outputs or per-window results) until its adjudication decisions are frozen.
- **Done (M7 Session 3, closed 26 Nov 2026; handoff 6):** production `extract` stage after `index` (ADR-0054, Amendments 1–3), stage v2 drops and counts self-pointing relations (ADR-0055), extraction hold (`--hold-extract`; the held-out lecture is held), Recent jobs list on the home page, `tools/m7_verify` 7/7 plus both manual checks. **Step 4, decision (a): ADR-0056 rule failed (26 Nov 2026, session `20261126T144306Z`): Day 4 identical in all 3 repeats, but the ADR-0049 k = 3 case differed in all 3, so reload per call stays (`extract.stage.keep_alive` 0, ADR-0054 decision 2).** The production extract configuration is unchanged from the M7 final configuration. Decision (d), canonical names, belongs to M8.
- **Done (fresh lecture `yt-YyXP7yCfOIU`, ADR-0048 Amendment 12, 29 Nov 2026):** gold frozen (tag `m7-fresh-gold-frozen`; 48 windows, 19 concepts, 0 relations, 2 important windows; inter-annotator 0.400 on 10 shared windows), baseline production run (stage v2, key `1087b3195fc94410`, 48/48 ok; concept F1 0.061, string rule, not adjudicated). **Decision (c) closed: ADR-0057, no filter** (the 6-word stop list dropped nothing; sheet left unadjudicated by decision). **Decision (e) closed: ADR-0058** (relations kept but unevaluated and unused by M8/F5/F9/F10; importance unevaluated until M14, not shown in any UI). **The fresh lecture is now extraction dev data (ADR-0060 decision 5) and M8 tuning data (ADR-0059 Amendment 2); M8's test lecture is L2 (Amendment 1).**
- **M8 (resumed 12 Dec 2026; handoff 2):** step 1 done (`99b1421`): grouping guide `docs/labelling/m8_duplicate_clusters.md`, standalone tool `tools/cluster_concepts/`, Day 4 export (36 records, 17 items, `items.json` `8c3bf064…ea70`, tied to extraction `7a2b02a4…413e`, key `a92d9cabba3b68fe` unchanged). **ADR-0059 Accepted (12 Dec 2026)** with its four 29 Nov additions as drafted; ADR-0019 superseded. **Amendment 1:** the duplicate-node rate is measured once on a new test lecture L2 (ML teaching lecture, 15–40 min, new speaker, topic outside the prompt/guide examples; no concept gold; nobody reads its labels before the canonicaliser freeze; Bilal is choosing it, to be ingested with `--hold-extract`). **Amendment 2:** the arm, τ and τ_low are tuned on Day 4 plus the fresh lecture; Bilal clusters both before any arm output exists; W ≤ 0.05 per lecture, never pooled; duplicate counts summed; Fatima sees no arm output. **Amendment 3:** per-concept `support` in `graph.json`, ranking only, never a filter. **Amendment 4:** L2 reference Bilal, Fatima second grouper (blind, agreement only). **Session 1 done (13 Dec 2026):** `graph.schema.json` + `graph_schema.py` (decision 10 checks, `support`, `dropped_shared_aliases`, key rule `key-v1` fixed before any arm output: ADR-0059 note of 13 Dec) in `backend/src/insightex/graph/` with tool copies; `tools/cluster_concepts` v2: registry `lectures.json` (fresh allowed as tuning data, L2 as `test` after the canonicaliser tag, held-out never), `score` (D/W per lecture, summed), `agreement` (pairwise F1), `check-graph`. **Session 2 done (15 Dec 2026, synthetic only):** `insightex.graph.canonicalise` (items, arms 0/A/B/C, decision 6 names), `confirm` (arm C calls), `graph.canonicaliser` config + hash, `insightex graph-eval run|config-hash` (refuses a lecture until its reference tag exists; writes `m8-nodes-v1` files); arm C prompt `config/prompts/m8_confirm_v1.txt` approved and pinned (sha `b1a20a76…f1bfe0`, 15 Dec 2026); decision 6 changed the same day: a long form replaces a short label only if its initials match (ADR-0059 second note of 2026-12-15). **Session 3 done (15 Dec 2026, synthetic only):** `graph` stage v1 after `extract` in both pipelines (`insightex.graph.stage`, `build.py`), skipped until `graph.frozen_config_sha256` is pinned at the Session 4 freeze; a skipped stage now skips every later stage (held extraction → graph skipped); lease only for arm C; `graph.json` checked by `validate_graph` before publishing; relation switch off; `tools/m8_verify` (Day 4 only, after the freeze tag); ADR-0059 Session 3 note. **References frozen (15 Dec 2026):** Day 4 (tag `m8-day4-clusters-frozen`, 17 items, 16 clusters) and fresh (tag `m8-fresh-clusters-frozen`, 45 items, 36 clusters). **Session 4 done (15 Dec 2026):** arms compared on Day 4 + fresh; Bilal chose **arm B, τ 0.95** (scores held outside the repo until Fatima's L2 clustering is frozen). **L2 = `yt-HxdUBaCnBdE`** (codebasics Hindi, PCA, ADR-0059 Amendment 5): extraction key `1fe5b694b23b1c52`, sha256 `cac8fe64…611c`. **Canonicaliser frozen (16 Dec 2026):** `graph.frozen_config_sha256` `ec05249e…e64e`, tag `m8-canonicaliser-frozen`; the graph stage now runs. **L2 is guarded:** the graph stage skips it until tag `m8-l2-clusters-frozen` exists (`graph.stage.hold_until_tag`). Router graph-first rule left to M9.
- **Extraction-improvement round 1 (ADR-0060, 5–12 Dec 2026, closed):** dev set = the three golds pooled (108 windows); E1 Gemini `gemini-3.6-flash` (diagnostic, never adopted) pooled string-rule F1 0.183, E2 evidence quotes (prompt v5) 0.185 but 107/108 valid, E3 previous-window context 0.133, against A 0.154: **nothing adopted, M8 resumes with A**, extraction tuning stops (Bilal). All post-A numbers are tuned-on-dev. Report `docs/reports/Extraction_improvement_round1_report.md`; evidence `docs/evidence/xi/`; experiment code `backend/src/insightex/extract/xi/` (never production), scorer `tools/eval_extraction/xi_score.py`. The round's work is on main (`f590871`).
- **M8 closed (20 Dec 2026; report `docs/reports/M8_canonicalisation_report.md` approved).** Session 5 (20 Dec 2026): both L2 clusterings frozen (tag `m8-l2-clusters-frozen`, `d9b9cc1`; grouper agreement F1 0.714), graph stage run once on L2 (key `792d544bc832b2f8`) and scored once: **D 0.143 (7 of 49 nodes), W 0.000, gate passed**; ADR-0059 Outcome committed. **L2 is used up for M8.** **Not started:** answers (M11).
- **Done (M9, closed 24 Dec 2026; ADR-0061 with Amendments 1–4 and notes of 24 Dec):** Session 1 built on synthetic fixtures only:
  - The concept-name router (`insightex.retrieval.router`; exact `key-v1` match, ADR-0057 stop-list keys excluded, longest match counted in key tokens, the node's windows as a third RRF ranking).
  - `graph.state` on lectures and `route` on `/ask` (`docs/contracts/api.md`).
  - `insightex route-eval` and the harness `tools/eval_retrieval/m9_router.py` (guards: questions tag plus byte-identical file, `m9-router-frozen`, `m9-reranker-frozen`).
  - The reranker `insightex.retrieval.rerank` (`BAAI/bge-reranker-v2-m3` @ `953dc6f6…`, CPU fp32, top 10).
  **Day 4 dev run** (decides nothing): router G net 0; failure mode, one node in 12 of 23 windows behind 13 of 27 triggers; no frequency cap added (later-ADR candidate).
  **Gates, each run once, pooled over L3 `yt-RANHxyAvtM4` and L4 `yt-sluoVhT0ehg`** (evidence `docs/evidence/m9/router_gate/`):
  - **Router not adopted:** graph-shaped 21, net −1; ordinary 12, net 0; 3 triggers on ordinary, over the limit of 2.
  - **ADR-0046 confirmed:** Roman side +1, English 0.
  - **Reranker not adopted:** net −2, added p95 2,027 ms over the 1,000 ms limit.
  **Test A on R1** (today's `/ask`): L3 Recall@3 0.909 (20/22; independent 11/12, MRR 0.657); L4 0.871 (27/31; independent 18/21, MRR 0.759).
  Day 4 stays M9 dev data; L3 and L4 are now used up for M9. Report `docs/reports/M9_router_report.md` (approved by Bilal); handoff `docs/evidence/m9/Insightex_M9_handoff.md`.
- **Before any further WER gate (language promotion, ADR-0040):** re-ingest the eval lectures through normaliser v4. Older `audio.wav` files predate the start-offset padding, so their timings may be shifted. Lectures added before M4 session 2 have no transcript and show "Not transcribed"; add them again with a language.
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
| Directory map | `README.md` |
| Models, storage map, VRAM budget | `docs/MODELS.md` |
| Build plan, exit criteria, pending decisions | `docs/BUILD_ORDER.md` |
| Per-feature spec (F1–F20) | `docs/features/README.md` |
| Why a decision was made | `docs/adr/`, `docs/reports/` |
| Decision log: one ADR per decision, with index and status (ADR-0001 to ADR-0061) | `docs/adr/README.md` |
| API contract (ingest link/upload, jobs, SSE, library) | `docs/contracts/api.md` |
| Extraction schema v1 (gold labels and model output, ADR-0048); the old draft `docs/contracts/extraction.json` is superseded | `backend/src/insightex/extract/extraction.schema.json` |
| M7 labelling rules and the gold-label tool | `docs/labelling/m7_concepts.md`, `tools/label_concepts/README.md` |
| Draft JSON Schema: ASR segment list (id, start, end, text, avg_logprob, no_speech_prob) | `docs/contracts/segments.json` |
| Current environment state, how to verify (`scripts/verify_env.sh`) | `docs/ENVIRONMENT.md` |
| Ollama call contract (ADR) and probe measurements | `docs/adr/0002-ollama-call-contract.md`, `docs/measurements/` |
| Setup and after-restart steps | `docs/runbooks/setup.md`, `docs/runbooks/after_restart_checklist.md` |
| Proposal, feature list (placeholder; documents not added yet) | `docs/proposal/README.md` |
| Reports: `Embedding_Report`, `OCR_report`, `vl_probe_REPORT`, `PRE_MIGRATION_AUDIT`, `MIGRATION_REPORT`, `M7_extraction_report` | `docs/reports/` |
| Test lecture (mp4, WAVs, SRT/JSON, Roman-Urdu reference, queries) | `~/insightex-data/eval/day04_batch_vs_online/` |