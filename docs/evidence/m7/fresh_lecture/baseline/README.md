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

## Outcome and score (29 Nov 2026)

- **ADR-0057 outcome: no filter.** It was recorded in commit `8967bb6`, before any score was computed. The sheet above was left unadjudicated by Bilal's decision, and it cannot be adjudicated later, because the score below has now been seen.
- **Arm A's concept score, string rule, not adjudicated.** File: `score_string_rule.json`, sha256 `852a492579d37913a5c5781f3ac5c546d80fec3fd805d45455b919319bab19eb`.
  - **The file's "adjudicated" block is not adjudicated.** This lecture has no `adjudications.json`, so the scorer's "adjudicated" block equals the string rule, with 76 entries pending. Read it as string rule only.

| String rule, not adjudicated | Fresh `yt-YyXP7yCfOIU` (Arm A) | Held-out `yt-5vqk6HnITko` (final run) |
|---|---|---|
| Concept precision | 0.038 | 0.107 |
| Concept recall | 0.158 | 0.324 |
| Concept F1 | **0.061** | **0.161** |
| Matched / model / gold concepts | 3 / 79 / 19 | 11 / 103 / 34 |
| Model F1 on the 10 shared windows | 0.000 | 0.085 |
| Human ceiling on the 10 shared windows (string rule) | 0.400 | 0.190 |
| Relations: model / gold | 15 / 0 (P 0.000; R and F1 n/a) | 24 / 0 |
| Important windows: model / gold / both | 4 / 2 / 2 | 9 / 1 / 1 |

The held-out column comes from `docs/evidence/m7/yt-5vqk6HnITko/heldout/score.json` and was not re-run. The held-out adjudicated concept F1 was 0.204; this lecture has no adjudicated figure.

**Limits:**
- 19 gold concepts, 3 matched. One match more or less moves recall by 0.053.
- The string rule cannot match a different but acceptable name. On the held-out lecture, adjudication raised F1 from 0.161 to 0.204.
- Importance (2 gold windows) and relations (0 gold) are below Amendment 12 decision 5's minimums. They are information only (ADR-0058).

## Remaining use

The M8 duplicate-node rate, measured once on Arm A's `extraction.json` (sha256 `30214199…313d`), as M8's second lecture with Day 4 (Amendment 12 decision 10, step 5). After that, the lecture is used up.
