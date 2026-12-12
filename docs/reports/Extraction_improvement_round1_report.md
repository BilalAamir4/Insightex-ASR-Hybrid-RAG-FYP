# Extraction improvement, round 1: report (ADR-0060)

Dates: 5 to 12 Dec 2026. Branches `xi-s1-plan-adapters`, `xi-s2-e1-e2` (not merged at the time of writing; the round's work is on main at `f590871`, noted 2026-12-12). Decision record: ADR-0060 (Accepted 2026-12-05), its section 10 "Results record". Evidence: `docs/evidence/xi/session1/README.md`, `docs/evidence/xi/session2/README.md`.

## 1. Outcome

- **No change is adopted. M8 resumes with configuration A, the unchanged production M7 setup:** Gemma 4 E4B (`gemma4:e4b`, digest `dc35e8d9…`, Ollama 0.40.2), frozen prompt v2 (`c7e061fc…`), schema v1, the original-language transcript, one 30 s window per call, no context, reload per call, the production self-relation drop (extract stage v2).
- E2 (evidence quotes) improved pooled F1 by +0.0304 but failed the 100%-valid check (107/108). E3 (previous-window context) was worse. E1 (Gemini) is a diagnostic and is never adopted.
- **Extraction tuning stops here** (Bilal, 2026-12-12). The interpretation in section 5 is why.

## 2. What was run

| Arm | Model | Prompt / schema | Input unit | Role |
|---|---|---|---|---|
| A | Gemma 4 E4B (local) | v2 / v1 | one window, no context | baseline: the committed M7 runs, reused after an identity check (ADR-0060 decision 6; all 108 requests reproduced) |
| E1 | `gemini-3.6-flash` (Google API) | v2 / v1 | one window, no context | diagnostic: is the local model the limit? Never adopted |
| E2 | Gemma 4 E4B | v5 (frozen `521afb25…7892`) / v2 draft (evidence quote per concept, quote check) | one window, no context | precision candidate |
| E3 | Gemma 4 E4B | v2 / v1 + frozen C4 previous-window block (`3132e2f9…`) | one window + previous window as context | context candidate, run on A because E2 was not adopted |

- **Dev set:** all three gold sets pooled, 108 windows: Day 4 gold v2.1 (20), held-out (40), fresh (48). This overrides "held-out used up" and the fresh lecture's reservation for M8 (Bilal, ADR-0060 decision 5).
- **No new test lecture.** Every number after A is **tuned-on-dev**: the prompts, rules and choices were made while looking at results on these lectures (v5 was frozen on non-gold windows only, but the round's design reacts to M7's results on the same golds). No number in this report is an independent estimate of extraction quality.
- **Scoring:** the ADR-0048 string rule (one-to-one, no adjudication), micro-pooled over 108 windows, with a per-lecture breakdown. Secondary: L1, the lexical lenient rule approved before any run (plural, word order, articles, acronyms; no threshold). Adoption rule (approved before any run): 100% valid windows, pooled F1 gain ≥ 0.03, no lecture losing more than one matched concept; a tie keeps the simpler config.

## 3. Results: every arm next to the untuned M7 baseline

Matched / model / gold concepts; P, R, F1 by the string rule; L1 = lenient matched / F1; concepts per window (gold: pooled 0.72, Day 4 1.25, held-out 0.85, fresh 0.40).

### Pooled (108 windows)

| Arm | Valid windows | Matched / model / gold | P | R | F1 | L1 | Concepts per window |
|---|---|---|---|---|---|---|---|
| **A (untuned M7)** | 108/108 | 22 / 207 / 78 | 0.106 | 0.282 | **0.154** | 23 / 0.161 | 1.92 |
| E1 Gemini (diagnostic) | 104/108 | 21 / 152 / 78 | 0.138 | 0.269 | 0.183 | 21 / 0.183 | 1.41 |
| E2 evidence quotes | 107/108 | 23 / 171 / 78 | 0.135 | 0.295 | 0.185 | 23 / 0.185 | 1.58 |
| E3 previous-window context | 107/108 | 22 / 252 / 78 | 0.087 | 0.282 | 0.133 | 23 / 0.139 | 2.33 |

### Day 4 (20 windows)

| Arm | Valid | Matched / model / gold | P | R | F1 | L1 | Concepts per window |
|---|---|---|---|---|---|---|---|
| **A (untuned M7)** | 20/20 | 8 / 25 / 25 | 0.320 | 0.320 | **0.320** | 8 / 0.320 | 1.25 |
| E1 | 20/20 | 6 / 18 / 25 | 0.333 | 0.240 | 0.279 | 6 / 0.279 | 0.90 |
| E2 | 20/20 | 8 / 24 / 25 | 0.333 | 0.320 | 0.327 | 8 / 0.327 | 1.20 |
| E3 | 20/20 | 8 / 31 / 25 | 0.258 | 0.320 | 0.286 | 8 / 0.286 | 1.55 |

### Held-out (40 windows)

| Arm | Valid | Matched / model / gold | P | R | F1 | L1 | Concepts per window |
|---|---|---|---|---|---|---|---|
| **A (untuned M7)** | 40/40 | 11 / 103 / 34 | 0.107 | 0.324 | **0.161** | 12 / 0.175 | 2.58 |
| E1 | 37/40 | 10 / 71 / 34 | 0.141 | 0.294 | 0.190 | 10 / 0.190 | 1.77 |
| E2 | 40/40 | 12 / 75 / 34 | 0.160 | 0.353 | 0.220 | 12 / 0.220 | 1.88 |
| E3 | 39/40 | 11 / 116 / 34 | 0.095 | 0.324 | 0.147 | 12 / 0.160 | 2.90 |

The held-out M7 report's 0.204 is the adjudicated figure; it is never compared with string-rule numbers (ADR-0060 Context). Its string-rule figure is the 0.161 above.

### Fresh (48 windows)

| Arm | Valid | Matched / model / gold | P | R | F1 | L1 | Concepts per window |
|---|---|---|---|---|---|---|---|
| **A (untuned M7)** | 48/48 | 3 / 79 / 19 | 0.038 | 0.158 | **0.061** | 3 / 0.061 | 1.65 |
| E1 | 47/48 | 5 / 63 / 19 | 0.079 | 0.263 | 0.122 | 5 / 0.122 | 1.31 |
| E2 | 47/48 | 3 / 72 / 19 | 0.042 | 0.158 | 0.066 | 3 / 0.066 | 1.50 |
| E3 | 48/48 | 3 / 105 / 19 | 0.029 | 0.158 | 0.048 | 3 / 0.048 | 2.19 |

### Validity and adoption

| Arm | Retried windows / recovered | Invalid after retry (cause) | Other drops | Adoption verdict |
|---|---|---|---|---|
| E1 | 8 / 4 | 4 (duplicate concept names) | none | never adopted (decision 8); for the record it fails validity, the +0.03 gain (+0.028) and the Day 4 guard (−2 matches) |
| E2 | 1 / 0 | 1 fresh (duplicate names, both attempts) | 17 concepts dropped by the quote check; 11 dangling relations | **keep A**: gain +0.0304 passes, no lecture loses a match, but 107/108 fails "100% valid" |
| E3 | 4 / 3 | 1 held-out (duplicate names) | 20 dangling, 2 self-relations dropped | **keep A**: gain −0.021, 107/108 |

Every invalid window in every arm had the same cause: a concept name repeated after normalisation, on both attempts.

**What E2 did:** it cut 36 model concepts (207 → 171) without losing a match (22 → 23), almost all of the gain on the held-out lecture (F1 0.161 → 0.220). It was kept out by one fresh window. "Keep A" stands exactly as the approved rule gives it; the validity and retry policy were not changed after the results were seen (Bilal, 2026-12-05).

**What E3 did:** the previous window's text made Gemma propose 45 more concepts (207 → 252) and match none more.

## 4. How the E1 calls were made

- **Model:** `gemini-3.6-flash` on every successful call (the response's `modelVersion`), REST `generateContent`, temperature 0, seed 42, thinking level `low` (thinking cannot be turned off; 129 thought tokens were reported in total). `gemini-3.8-flash`, the first choice, did not answer on 2026-12-05 (HTTP 503 and timeouts) and was replaced by Bilal's decision before any scored call.
- **Keys and tier:** all calls ran on **free-tier keys**, which allow 20 generate requests per day per model. E1 was run on 2026-12-05 and 2026-12-12 with **five free-tier keys in total** (Bilal's count). On 2026-12-12 Bilal replaced the key in the git-ignored `.env` four times, each time the previous key hit its daily limit; every key was free tier (each stopped on `GenerateRequestsPerDayPerProjectPerModel-FreeTier`). Keys were never printed, logged or committed; a pre-commit check refuses staged keys and `.env` files.
- **Data sent:** window transcripts and the frozen prompt only. On the free tier Google may use the content to improve its products; the lectures are public teaching videos (Day 4's public origin rests on the M7 report). Bilal accepted this (ADR-0060 decision 2).
- **Calls:** 194 HTTP requests: 116 succeeded (108 first attempts + 8 schema retries), 75 returned HTTP 429 and 3 timed out. The 429s were mostly per-minute limits that the backoff passed; each per-day 429 stopped the run at once without retrying (a client change on 2026-12-12). Every reply is cached by request hash, so no window was called twice and each new key resumed where the last stopped; a dry pass confirmed after each stop that no window was left between its first attempt and its retry.
- **Tokens:** 218,732 prompt, 12,665 output, 129 thought.
- **Not reproducible:** an API model can change or be retired; the cached replies are the record. E1 is context only and gates nothing.
- **Order:** ADR-0060 planned E1 before E2; because of the quota, E2 and E3 ran first. No decision depends on E1.

## 5. The E1 reading (an interpretation, not a measurement)

**Question:** is the local model the ceiling?

**Reading:** probably not the main one.
- With the same prompt, input and unit, Gemini's pooled F1 (0.183) is within 0.002 of Gemma with the tightened prompt (E2, 0.185), and 0.029 above Gemma with the M7 prompt (A).
- Gemini gains through precision, by proposing fewer concepts (152 vs 207), not through recall: it matches one concept fewer than A (21 vs 22). Both models find under a third of the gold concepts (R 0.27 to 0.30).
- Gemini still proposes about twice as many concepts per window as the gold (1.41 vs 0.72).
- Two people labelling the same windows under the same frozen guide agree only at string-rule F1 **0.19 to 0.40** (held-out 0.190, Day 4 v1 0.240, fresh 0.400, each on 10 shared windows). The model's figures sit in the lower part of that range.

So the main limit looks like **the task definition and the gold's naming and granularity**, which concepts a window "explains" and what they are called, more than model size.

**Caveats:**
1. One run, on one API model, that cannot be reproduced.
2. A different model family from production, with thinking on (low) where Gemma has it off.
3. Small counts: the F1 differences rest on 21 to 23 matched concepts out of 78 gold; one match is about 0.007 pooled.
4. Tuned-on-dev: E1 uses the M7 prompt, which was written while looking at Day 4.
5. The human figures come from 10 shared windows per lecture and are not adjudicated.

## 6. What M8 should know

- **M8 resumes with A.** Day 4's production extraction key is still `a92d9cabba3b68fe` (checked 2026-12-12), so ADR-0059's Day 4 export (`items.json` `8c3bf064…ea70`) stands, and its on-hold condition ("if extraction changes") did not trigger.
- **The fresh lecture is dev data now** (ADR-0060 decision 5). M8 needs a different lecture for its duplicate-node rate; ADR-0059 Amendment 1 (Proposed) drafts the change. Handoff: `docs/evidence/m8/Insightex_M8_handoff_2.md`.
- **The noise stays.** About 2 model concepts per window against 0.7 in gold, and about 1 in 10 model concepts matches gold. M8 merges noisy labels.

## 7. Ideas left for later (not adopted, not decided)

- **Duplicate-name dedupe:** merge or drop a concept whose name repeats another's after normalisation, instead of failing the window. It is the only cause of invalid windows in this round. It would be a separately decided change with its own evaluation, not a post-hoc fix to E2.
- **Google Translate input:** translate each window to English with a machine-translation service before extraction (an English-input arm different from M7's C2, which used the model's own translation). Out of scope in this round (ADR-0060 Context).
- **The quote check as a flag, not a filter:** keep E2's evidence quote on each concept as a confidence signal for M8 or the UI, without dropping anything. Untested.

## 8. Limitations

1. No independent test lecture: every post-A number is tuned-on-dev.
2. The dev set is three lectures, two speakers' styles, 78 gold concepts.
3. The string rule cannot credit a correct concept named differently from the gold; L1 recovers at most one extra match per arm.
4. The gold has low inter-annotator agreement (0.19 to 0.40), so a small F1 difference may not be a real quality difference.
5. E1 is a single non-reproducible API run on free-tier keys.
6. The adoption guard counts matched concepts per lecture; Day 4's figures move 0.04 per match.

## 9. Files

| What | Where |
|---|---|
| Decision record and results | `docs/adr/0060-extraction-improvement-round-1.md` (sections 4, 8, 10) |
| Session 1: plan, smoke tests, v5 freeze, identity check | `docs/evidence/xi/session1/README.md` |
| Session 2: E1, E2, E3 runs, scores, adoption | `docs/evidence/xi/session2/README.md`, `score_*.json`, `adoption_*.json` |
| Runs | `docs/evidence/xi/<lecture>/{E1,E2,E3}/<arm>/` |
| Support-filter what-if for M8 (section 6 of the M8 handoff) | `docs/evidence/xi/session2/scripts/support_filter.py` |
| Scorer | `tools/eval_extraction/xi_score.py` |
| Untuned baseline runs | `docs/evidence/m7/` (Day 4 C1 Gemma, held-out final, fresh baseline arm A) |
