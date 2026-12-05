# Extraction improvement, Session 2 (ADR-0060): E1 and E2

Branch `xi-s2-e1-e2` (from `xi-s1-plan-adapters` at `7903be5`). Dev set: the 108 gold windows (Day 4 v2.1 20, held-out 40, fresh 48); run targets equal the gold windows on all three lectures (checked). Scores: `tools/eval_extraction/xi_score.py` (string rule primary; L1 lexical lenient, approved; adoption rule approved). Post-tuning scores are **tuned-on-dev**: every figure sits next to the untuned M7 string-rule baseline A (Day 4 0.320, held-out 0.161, fresh 0.061, pooled 0.154).

## E1 (Gemini `gemini-3.6-flash`, prompt v2): NOT complete (2026-12-05)

- The key is on the **free tier: 20 generate requests per day per model** (`GenerateRequestsPerDayPerProjectPerModel-FreeTier`, quotaValue 20, retryDelay 53,402 s at 17:10 UTC). Today's 20 were used by the smoke tests (5) and 16 E1 calls (all Day 4) before HTTP 429.
- No E1 evidence was written (each lecture's run stopped at the first 429). The 16 successful replies are in the response cache, so a later `run --arm E1-gemini` reuses them (no new call, same replies).
- To finish: 92 calls left = 5 more free-tier days at 20/day (well before 2026-12-31), or a paid key (cost under $1 at the estimate in Session 1; content then not used by Google).
- **Order departure:** ADR-0060 decision 1 runs E1 before E2. E2 was run first because E1 was blocked; E1 is context, not a gate, so E2's decision does not depend on it.

## E2 (Gemma `gemma4:e4b`, frozen prompt v5 `521afb25…7892`, schema v2) (2026-12-05)

Frozen check OK (Ollama 0.40.2, digest `dc35e8d9…`), no worker, no model resident. Evidence `docs/evidence/xi/<lecture>/E2/E2-v5/`.

| Lecture | Windows valid | Retried | Dropped by quote check | Dangling relations dropped | Prompt / output tokens |
|---|---|---|---|---|---|
| Day 4 | 20/20 | 0 | 2 | 0 | 45,345 / 1,540 |
| Held-out | 40/40 | 0 | 10 | 4 | 90,137 / 3,992 |
| Fresh | **47/48** | 1 (not recovered) | 5 | 7 | 110,035 / 4,554 |

The invalid fresh window: two concepts with the same name after normalisation, on both attempts (a v1 validator error).

## Scores (string rule; L1 lenient secondary)

| Config | Lecture | Matched / model / gold | P | R | F1 | L1 matched / F1 | Concepts per window (gold) |
|---|---|---|---|---|---|---|---|
| A (untuned M7) | pooled | 22 / 207 / 78 | 0.106 | 0.282 | 0.154 | 23 / 0.161 | 1.92 (0.72) |
| | Day 4 | 8 / 25 / 25 | 0.320 | 0.320 | 0.320 | 8 / 0.320 | 1.25 (1.25) |
| | held-out | 11 / 103 / 34 | 0.107 | 0.324 | 0.161 | 12 / 0.175 | 2.58 (0.85) |
| | fresh | 3 / 79 / 19 | 0.038 | 0.158 | 0.061 | 3 / 0.061 | 1.65 (0.40) |
| E2 (tuned-on-dev) | pooled | 23 / 171 / 78 | 0.135 | 0.295 | 0.185 | 23 / 0.185 | 1.58 |
| | Day 4 | 8 / 24 / 25 | 0.333 | 0.320 | 0.327 | 8 / 0.327 | 1.20 |
| | held-out | 12 / 75 / 34 | 0.160 | 0.353 | 0.220 | 12 / 0.220 | 1.88 |
| | fresh | 3 / 72 / 19 | 0.042 | 0.158 | 0.066 | 3 / 0.066 | 1.50 |

Files: `score_A-baseline.json`, `score_E2-v5.json`, `adoption_E2-v5.json`.

## E2 adoption verdict: **keep A** (rule applied mechanically)

| Check | Result |
|---|---|
| 100% valid (108/108) | **fail**: 107/108 (one fresh window invalid after its retry) |
| Pooled F1 gain ≥ 0.03 | pass, +0.0304 (one matched concept fewer would fail it) |
| No lecture loses more than one matched concept | pass (Day 4 0, held-out +1, fresh 0) |

`decision: keep_current`. E3 therefore runs on top of A (prompt v2, schema v1), unless Bilal decides otherwise.
