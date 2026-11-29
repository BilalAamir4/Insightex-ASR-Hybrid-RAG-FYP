# Insightex M7 handoff 7 (29 Nov 2026): decisions (c) and (e) closed, before M8 planning

This handoff follows handoff 6 (`Insightex_M7_handoff_6.md`) and is the starting point for M8 planning. It holds counts, hashes and decisions only: no labels, no model output and no transcript text.

## 1. What changed since handoff 6

**The fresh lecture `yt-YyXP7yCfOIU`** (ADR-0048 Amendment 12): codebasics Hindi, k-means, 48 windows, tested tier.
- **Gold** (tag `m7-fresh-gold-frozen`): `gold.json` `fa801e4e88e75cef898d6a0066274a18ee723d940a82b7c9f7bee34bfa298ffe`, labelled by Bilal.
  - 48 windows, 19 concepts in 19 windows (7 distinct labels), 0 relations, 2 important windows.
  - 6 logged corrections were made on shared windows 3, 18, 19 and 43 after a blind review sheet.
- **Human ceiling:** concept F1 0.400 on 10 shared windows, string rule (Bilal against Fatima; matched 2, Bilal 6, Fatima 4). Records: `docs/evidence/m7/fresh_lecture/agreement.md` and `labelling.md`.
- **Recorded procedure departures** (in `labelling.md`): Fatima labelled before freeze A, at the same time as Bilal; and the review sheet, which contains window text, was pasted into a claude.ai chat to turn notes into ticks.

**ADR-0057, decision (c), stop list: no filter.**
- The candidate was 6 generic words, applied offline as post-processing. It dropped 0 concepts on the baseline, so the net was 0 against the required 3.
- The adjudication sheet `c-stop-list-20261129T150347Z.json` (76 entries) was left unadjudicated by decision, a recorded departure from Amendment 12 decision 10 step 3. It cannot be adjudicated later.
- `backend/src/insightex/extract/stop_list.py` stays committed and tested, and is not wired into the stage.

**ADR-0058, decision (e), relations and importance.**
- **Relations:** the stage keeps producing relations unchanged (stage v2, records byte-identical), but they are unevaluated. M8, F5, F9 and F10 must not use them.
- **M8's graph builder** ignores model relations unless a config switch is turned on. The switch is off by default, and turning it on needs a later ADR with a passing evaluation. M8 builds edges by its own method.
- **Importance:** unevaluated until M14's F4 labels, and not shown in any UI before then.

**The baseline extraction** (ADR-0057 Arm A; evidence `docs/evidence/m7/fresh_lecture/baseline/`, commit `9776ba8`):
- **Run:** hold released 2026-11-29T14:54:21Z. Production stage v2, key `1087b3195fc94410`. 48 of 48 windows ok, 0 retried, 0 failed. 9 dangling relations dropped, 0 self-relations. 410.1 s; VRAM 4,790 MiB above baseline.
- **Output:** `extraction.json` `30214199e052fe1f34035702c7a80036355e9eea25dcad618bfabd61de06313d`, with 79 concepts and 15 relations.

| String rule, not adjudicated | Fresh (baseline) | Held-out (final) |
|---|---|---|
| Concept P / R / F1 | 0.038 / 0.158 / 0.061 | 0.107 / 0.324 / 0.161 |
| Matched / model / gold concepts | 3 / 79 / 19 | 11 / 103 / 34 |
| Model F1 on the 10 shared windows / human ceiling | 0.000 / 0.400 | 0.085 / 0.190 |
| Relations, model / gold | 15 / 0 | 24 / 0 |
| Important windows, model / gold / both | 4 / 2 / 2 | 9 / 1 / 1 |

The held-out adjudicated concept F1 is 0.204. The fresh lecture has no adjudicated figure.

The production extract configuration is unchanged from handoff 6, section 2: Gemma 4 E4B, frozen prompt v2 `c7e061fc…`, original-language transcript, one window per call, no context, reload per call, Ollama 0.40.2.

## 2. Quality warning for M8

**The model over-labels heavily.** On the fresh lecture it gave 79 concepts against 19 in gold: P 0.038, R 0.158 (string rule, not adjudicated). That is about 1.6 concepts per window against 0.4 in gold. The held-out lecture showed the same pattern: 103 against 34, or 2.6 per window against 0.85.

M8 therefore starts from noisy nodes. Most model concepts have no gold counterpart under the string rule, and the stop list did not reduce them. A duplicate-node rate measured on this output describes M8's merging of noisy labels. It does not describe a clean concept set.

## 3. What M8 may use

| Lecture | Use in M8 |
|---|---|
| Day 4 (`sha256-de27cb67c2acbedebd0c2c7416932b8a`) | Development data: may be read and iterated on. Production extraction, stage v2, key `a92d9cabba3b68fe` (`extraction.json` `7a2b02a4…413e`); gold v2.1 |
| Fresh `yt-YyXP7yCfOIU` | **The duplicate-node rate only**, measured once on the baseline extraction `30214199…313d`, with M8's canonicalisation frozen before it reads this lecture (Amendment 12 decision 10, step 5). Whether this gold's labels serve as the duplicate reference is decided in M8's ADR, before the measurement. **After that it is used up.** |
| Held-out `yt-5vqk6HnITko` | **Not usable.** It is used up (M7 report), and its extraction hold stays set |
| `yt-B7TQYJLfYZQ` | Extraction exists (key `4ae313af114e2305`). It is not an evaluation lecture |

M8's exit (`docs/BUILD_ORDER.md`): duplicate-node rate measured on 2 lectures (Day 4 and the fresh lecture), and the graph JSON passes schema checks.

## 4. Open items and decisions carried forward

- **Decision (d), canonical names: M8 now owns it.**
  - The stage writes raw model labels plus aliases (ADR-0054 decision 9).
  - Textbook names, merging and ADR-0019 are decided in M8.
  - Short or abbreviated labels go to M8 here, not to a stop list (ADR-0057 Context).
- **Warm-up loop (bug).** An open lecture page sent 326 warm-up requests during the Day 4 v2 stage's lease, all skipped as `gpu_busy`, and 278 loads after the lease was released (counts from ADR-0056, Correction 2026-11-26).
  - ADR-0047 intended one warm-up on page open, plus a re-warm after `llm_not_loaded`. So the page retries without backoff.
  - Fix target: M19 hardening, or earlier if it is a small backoff change. Not fixed now.
- **VRAM-peak mismatch** (handoff 6, section 5).
  - Day 4 stage v2's VRAM peak (6,169 MiB above baseline, against 4,656 MiB in m7_verify) is still unexplained. The stage records hold no residency fields.
  - The fresh baseline ran with the worker only (no API or UI), at 4,790 MiB above baseline. That supports but does not prove the open-tab hypothesis.
- **`IndexStageError` missing from `_FAILED_CODE_RE`** in `ingest/file_jobs.py`. It has been there since M5 and is not fixed.
- **`m7_verify` prints a traceback** instead of a clear message when the API is not reachable. Not fixed.
- **yt-dlp test crash:** `test_ytdlp_download.py::test_byte_cap_enforced_by_hook_without_content_length` crashed once (9 Nov 2026). It has not recurred: the full suite passed on 26 and 29 Nov 2026 (1086 passed, 7 deselected).
- **Also carried from handoff 6:** context-aware extraction and batching each need new evidence; the void v1 C1 sheet stays committed and unused; there is no Day 4 v2 inter-annotator figure.
- **`docs/report-notes/`** stays untracked.

## 5. Next

**M8 planning: concept canonicalisation and graph build.** Check M8's pending decisions in `docs/BUILD_ORDER.md` ("M8: Concept identity across scripts"). Fix in M8's ADR, before anything reads the fresh lecture:
- the merge method;
- canonical names (decision (d));
- M8's own edge method;
- the relation switch (off by default);
- the duplicate-node rate's definition and reference.
