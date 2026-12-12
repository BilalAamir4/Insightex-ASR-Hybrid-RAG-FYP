# Extraction improvement, Session 2 (ADR-0060): E1 and E2

Branch `xi-s2-e1-e2` (from `xi-s1-plan-adapters` at `7903be5`). Dev set: the 108 gold windows (Day 4 v2.1 20, held-out 40, fresh 48); run targets equal the gold windows on all three lectures (checked). Scores: `tools/eval_extraction/xi_score.py` (string rule primary; L1 lexical lenient, approved; adoption rule approved). Post-tuning scores are **tuned-on-dev**: every figure sits next to the untuned M7 string-rule baseline A (Day 4 0.320, held-out 0.161, fresh 0.061, pooled 0.154).

## E1 (Gemini `gemini-3.6-flash`, prompt v2): NOT complete (2026-12-05)

- The key is on the **free tier: 20 generate requests per day per model** (`GenerateRequestsPerDayPerProjectPerModel-FreeTier`, quotaValue 20, retryDelay 53,402 s at 17:10 UTC). That day's 20 were used by the smoke tests (5 on 3.6-flash, earlier) and 16 E1 calls before HTTP 429. **Correction (2026-12-12, from the reply cache):** the 16 were 15 Day 4 windows and 1 fresh window, not 16 Day 4 windows as first written.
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

## E1 progress, day 2 (2026-12-12, free tier, Bilal's decision)

- Client change first: a 429 naming a per-day quota now stops the run at once (`GeminiQuotaExhausted`, no backoff retries); per-minute 429s are still retried with backoff (tests in `backend/tests/unit/test_xi_gemini.py`).
- Run order as before: Day 4, held-out, fresh; the next lecture starts only if the previous one finished.
- HTTP requests: **32** (21 × 200, 11 × 429). Of the 429s, 10 were per-minute limits that the backoff got past and 1 was the per-day quota, which stopped the held-out run. The 21 successes = 20 first attempts + 1 schema retry of a held-out window. **Correction (2026-12-12, third key):** this was first written as "valid on retry"; that was checked only as "the retry call returned", not as a valid reply. The completed held-out run shows 3 windows invalid after their retry, none recovered.
- Windows done (first attempt cached, any retry finished): **36 / 108**. Day 4 20/20 (its run completed: 20/20 valid, 0 retries; evidence written, not scored), held-out 15/40, fresh 1/48.
- Remaining: **72 windows** = 72 first-attempt calls plus any schema retries. At 20 calls/day: **4 more days** (5 if retries add up). Every reply is cached, so no window is ever called twice.
- Token totals today: 39,905 prompt, 2,151 output, 0 thought (`thoughtsTokenCount` absent on 3.6-flash today).

## E3 (Gemma `gemma4:e4b`, A + previous-window context) (2026-12-12)

Arm (Bilal, 2026-12-05): prompt v2 (`c7e061fc…`), schema v1, the frozen C4 context block `m7_context_block_v1.txt` (`3132e2f9…`), production self-relation drop. Frozen check OK (Ollama 0.40.2, `dc35e8d9…`), no worker, no model resident. No API calls. Evidence `docs/evidence/xi/<lecture>/E3/E3-context/`.

| Lecture | Windows valid | Retried / recovered | Dangling dropped | Self-relations dropped | Prompt / output tokens |
|---|---|---|---|---|---|
| Day 4 | 20/20 | 1 / 1 | 3 | 1 | 48,088 / 1,483 |
| Held-out | **39/40** | 3 / 2 | 4 | 0 | 97,229 / 4,261 |
| Fresh | 48/48 | 0 / 0 | 13 | 1 | 107,161 / 4,033 |

Retry causes: duplicate concept names (a name repeated within a concept, or shared by two concepts). The invalid held-out window failed both attempts.

| Config | Lecture | Matched / model / gold | P | R | F1 | L1 matched / F1 | Concepts per window |
|---|---|---|---|---|---|---|---|
| A (untuned M7) | pooled | 22 / 207 / 78 | 0.106 | 0.282 | 0.154 | 23 / 0.161 | 1.92 |
| | Day 4 | 8 / 25 / 25 | 0.320 | 0.320 | 0.320 | 8 / 0.320 | 1.25 |
| | held-out | 11 / 103 / 34 | 0.107 | 0.324 | 0.161 | 12 / 0.175 | 2.58 |
| | fresh | 3 / 79 / 19 | 0.038 | 0.158 | 0.061 | 3 / 0.061 | 1.65 |
| E3 (tuned-on-dev) | pooled | 22 / 252 / 78 | 0.087 | 0.282 | 0.133 | 23 / 0.139 | 2.33 |
| | Day 4 | 8 / 31 / 25 | 0.258 | 0.320 | 0.286 | 8 / 0.286 | 1.55 |
| | held-out | 11 / 116 / 34 | 0.095 | 0.324 | 0.147 | 12 / 0.160 | 2.90 |
| | fresh | 3 / 105 / 19 | 0.029 | 0.158 | 0.048 | 3 / 0.048 | 2.19 |

Gold concepts per window: 0.72 pooled (Day 4 1.25, held-out 0.85, fresh 0.40).

**Adoption verdict: keep A.** 100% valid: fail (107/108). Pooled F1 gain ≥ 0.03: fail (−0.0211). No lecture loses more than one match: pass (0, 0, 0). Files `score_E3-context.json`, `adoption_E3-context.json`. The context adds concepts (2.33 vs 1.92 per window), not matches: the same over-labelling failure, made worse.

## E1 progress, day 2 second key (2026-12-12, 13:46–13:55 UTC)

- Bilal replaced the API key in the git-ignored `.env` (a different key with its own quota; same model `gemini-3.6-flash`). It is **also free tier**: it stopped on `GenerateRequestsPerDayPerProjectPerModel-FreeTier`, so it has its own 20 requests a day.
- Day 4 came entirely from the cache (20/20 cache hits, no request). Held-out resumed at its 16th window.
- HTTP requests: **26** (21 × 200, 4 × 429, 1 read timeout). The timeout and 3 of the 429s were per-minute or transport failures, retried with backoff; the last 429 was the per-day quota, which stopped the run without retrying. The 21 successes = 20 first attempts + 1 schema retry (finished).
- Tokens: 39,474 prompt, 2,814 output, 0 thought.
- **Windows done: 56 / 108** (Day 4 20/20, held-out 35/40, fresh 1/48). Remaining: **52 windows** plus any retries = 3 more days at 20 calls a day on one key.

## E1 progress, day 2 third key (2026-12-12, 13:59–14:04 UTC)

- Bilal replaced the API key again (a different key, also **free tier**: stopped on `GenerateRequestsPerDayPerProjectPerModel-FreeTier`). Same model `gemini-3.6-flash`.
- Day 4 from the cache (20/20 hits). **Held-out completed:** 40 windows, 43 calls (37 from the cache); **3 windows invalid after their one retry** (duplicate concept names, "repeats a name of the same concept"), 0 recovered; evidence written, **not scored**. Fresh resumed at its 2nd window.
- HTTP requests: **30** (22 × 200, 8 × 429). Seven 429s were per-minute limits passed by the backoff; the last was the per-day quota, which stopped the fresh run without retrying.
- A dry pass through the runner (a client that refuses every call) shows the next call needed is the **first attempt of fresh's 17th window**: the first 16 fresh windows are complete, retries included; nothing is half-done.
- **Windows done: 76 / 108** (Day 4 20/20, held-out 40/40, fresh 16/48). Remaining: **32 fresh windows** plus any retries = 2 more days at 20 calls a day on one key.
- E1 validity so far (not scores): Day 4 20/20 valid; held-out 37/40 valid. E1 is never adopted (ADR-0060 decision 8); its validity is part of the diagnostic reading.

## E1 progress, day 2 fourth key (2026-12-12, 14:06–14:11 UTC)

- Bilal replaced the API key again (also **free tier**: stopped on `GenerateRequestsPerDayPerProjectPerModel-FreeTier`). Same model `gemini-3.6-flash`.
- Day 4 and held-out entirely from the cache (20/20 and 43/43 hits; held-out validity unchanged, 37/40). Fresh resumed at its 17th window.
- HTTP requests: **39** (21 × 200, 18 × 429). 17 of the 429s were per-minute limits passed by the backoff (backoff chains of up to 6 tries); the last was the per-day quota, which stopped the run without retrying. The 21 successes are 21 fresh first attempts, 0 retries.
- Tokens: 39,060 prompt, 1,849 output, 129 thought (the first thought tokens reported on these E1 calls).
- Dry pass: the next call needed is the **first attempt of fresh's 38th window**; the first 37 fresh windows are complete.
- **Windows done: 97 / 108** (Day 4 20/20, held-out 40/40, fresh 37/48). Remaining: **11 fresh windows** plus any retries: one more key's quota or one more day.

## E1 complete, fifth key (2026-12-12) and E1 scores

- Bilal replaced the API key again (free tier). Day 4 and held-out from the cache; fresh finished: 48 windows, 53 calls (38 from the cache), **5 windows retried, 4 recovered, 1 invalid** (duplicate names). HTTP requests this key: 21 (15 × 200, 5 × 429 per-minute and 1 read timeout, all passed by the backoff). Tokens 28,388 prompt / 1,631 output / 0 thought.
- **E1 is complete: 108/108 windows run, 104/108 valid** (Day 4 20/20, held-out 37/40, fresh 47/48; every invalid window: duplicate concept names after the one retry). Across the whole run: **5 API keys** (all free tier, 20 requests/day each), 2026-12-05 and 2026-12-12; model `gemini-3.6-flash` on every successful call (`modelVersion`); thinking `low`.

| Config | Lecture | Matched / model / gold | P | R | F1 | L1 matched / F1 | Concepts per window |
|---|---|---|---|---|---|---|---|
| A (untuned M7, Gemma) | pooled | 22 / 207 / 78 | 0.106 | 0.282 | 0.154 | 23 / 0.161 | 1.92 |
| | Day 4 | 8 / 25 / 25 | 0.320 | 0.320 | 0.320 | 8 / 0.320 | 1.25 |
| | held-out | 11 / 103 / 34 | 0.107 | 0.324 | 0.161 | 12 / 0.175 | 2.58 |
| | fresh | 3 / 79 / 19 | 0.038 | 0.158 | 0.061 | 3 / 0.061 | 1.65 |
| E1 (Gemini, prompt v2, diagnostic) | pooled | 21 / 152 / 78 | 0.138 | 0.269 | 0.183 | 21 / 0.183 | 1.41 |
| | Day 4 | 6 / 18 / 25 | 0.333 | 0.240 | 0.279 | 6 / 0.279 | 0.90 |
| | held-out | 10 / 71 / 34 | 0.141 | 0.294 | 0.190 | 10 / 0.190 | 1.77 |
| | fresh | 5 / 63 / 19 | 0.079 | 0.263 | 0.122 | 5 / 0.122 | 1.31 |

Gold concepts per window: 0.72 pooled (Day 4 1.25, held-out 0.85, fresh 0.40). Files `score_E1-gemini.json`, `adoption_E1-gemini.json`.

**Adoption: not applicable; E1 is never adopted** (ADR-0060 decision 8; `compare` returns keep_current for that reason). For the record only, the rule's checks against A: valid 104/108 (fail), pooled gain +0.0282 (fail, below 0.03), per-lecture match loss Day 4 −2 and held-out −1 (fail on Day 4), fresh +2.

**What the numbers show (counts, before interpretation):** on the same prompt, input and unit, Gemini proposes fewer concepts than Gemma (152 vs 207; 1.41 vs 1.92 per window, still about twice gold's 0.72), matches one fewer (21 vs 22: −2 Day 4, −1 held-out, +2 fresh), and is less often valid (104 vs 108). Its pooled F1 (0.183) is within 0.002 of Gemma with prompt v5 (E2, 0.185). The interpretation (is the local model the ceiling?) belongs to the round's final report.
