# Fresh lecture `yt-YyXP7yCfOIU`: baseline run (ADR-0057 Arm A) and Arm B

This record has counts and costs only. The model output stays blind until the (c) adjudication decisions are frozen (Amendment 12 decision 10; ADR-0057 decision 4). **Do not open `armA/extraction.json` or `armB/extraction.json` before then.** The sheet itself shows model labels; that is its purpose.

## Pre-checks (29 Nov 2026)

- **Repository:** the tree was clean apart from `docs/report-notes/`, at `af62e9d`. The full suite gave 1086 passed, 7 deselected.
- **Processes:** no worker, API, `dev_run.sh` or `serve` was running.
- **Ollama:** 0.40.2, and `check_ollama_frozen.py` printed OK (gemma4:e4b digest `dc35e8d9c606`, no installer staged). `/api/ps` was empty.

## Hold release and run

1. **Release:** `insightex extract-hold release yt-YyXP7yCfOIU` ran as job `a966d4da3bfb4b87b04f9fabb26ccf51`, which finished at **2026-11-29T14:54:21Z**. `yt-5vqk6HnITko` stays held.
2. **Re-add:** `insightex ingest https://www.youtube.com/watch?v=YyXP7yCfOIU --confirm-rights --language hindi` ran as job `6c84c01e8dc24aeca637ce791f5af8ce`.
   - fetch, normalise, asr and index were cached; extract succeeded.
   - The worker ran on its own, with no API or UI. It was stopped after the job, and `/api/ps` was empty afterwards.

## Arm A: the production `extract` stage, unchanged configuration

| | |
|---|---|
| Stage key | `1087b3195fc94410` (config id `5849f87a7eb9`) |
| Stage version | 2 |
| Model and digest | gemma4:e4b, `dc35e8d9c606…`, Ollama 0.40.2 |
| Prompt sha256 | `c7e061fc…` (frozen v2) |
| Windows | 48: ok 48, ok after retry 0, failed 0, empty after retry 0 |
| Calls | 48, reused from store 0 |
| Dropped dangling relations | 9 |
| Dropped self-relations | 0 |
| Concepts / relations kept | 79 / 15 |
| Wall time | 410.1 s (the stage's `wall_s`; the runner logged 410.3 s), 137.6 tok/s |
| VRAM | baseline 1,648 MiB, peak 6,438 MiB, **4,790 MiB above baseline** (whole-GPU nvidia-smi) |
| Max prompt eval count | 1,973 tokens |

The stage's self-test refused, as designed (2,950 tokens against `num_ctx` 2048).

The files are copied unchanged from the workspace `stages/extract/1087b3195fc94410/`:
- `extract.json`, sha256 `1923cb8b0b22a9231eb8698509419e7064d771fca502178fc27eff0009bbd338`;
- `armA/extraction.json`, sha256 `30214199e052fe1f34035702c7a80036355e9eea25dcad618bfabd61de06313d`.

## Arm B: `stop_list v1` applied offline

The script is `docs/evidence/m7/fresh_lecture/scripts/arm_b.py`. Before running, it checks that `stop_list.py` has sha256 `daf32636…` and `config/m7_stop_list_v1.txt` has `8eab04a4…`, the hashes recorded in ADR-0057. Every record stayed valid.

- **Dropped concepts: 0. Dropped dependent relations: 0.** No window lost anything.
- `armB/extraction.json` (sha256 `e0e5274b…861f`) has the same records as Arm A. Only `producer.name` differs, marking the offline filter.
- Counts: `arm_b_counts.json`.

## Adapters for the scorer

`armA/run.json` and `armB/run.json` are written from the stage record, for the `label_concepts` scorer, which expects a harness `run.json` (run_version 1). They hold each window's status, attempt and dropped counts, the stage key, and the record's sha256. They are not harness runs. Both arms pass the scorer's validity check: 48 of 48 gold windows valid, none missing or retried.

## Blind pooled adjudication sheet

- **Command:** `adjudication-sheet --lecture yt-YyXP7yCfOIU --gold v1 --comparison c-stop-list --arm armA=… --arm armB=… --seed 20261129`
- **File:** `tools/label_concepts/labels/yt-YyXP7yCfOIU/adjudication_sheets/c-stop-list-20261129T150347Z.json`, sha256 `8e42f99bbd056afa511155b12d88a1f7b723607a477359e9de44cb6587c10efe`.
- **Entries:** 76 to decide, with 0 earlier decisions; this lecture has no `adjudications.json` yet.
- **Blinding:** each entry is a pooled, de-duplicated string-rule-unmatched model concept (window, normalised label), shuffled by the seed, with no arm field. The sheet's `inputs` lists only the two `extraction.json` hashes, sorted. There is no A/B key: the sheet names no arm, and the two arms' records are identical.
- **Committed before it was opened.**

## Not done yet

- **Scores:** none computed or shown. ADR-0057 decision 4 and Amendment 12 decision 10 step 3 say adjudication decisions are frozen and tagged before any score is shown.
- **Outcome:** the pass rule has not been applied and no outcome is recorded.
