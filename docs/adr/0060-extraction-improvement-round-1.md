# ADR-0060: Extraction improvement, round 1: experiments E1-E3 on a pooled 108-window dev set

Status: Accepted
Date decided: 2026-12-05 (accepted by Bilal after review of the Session 1 draft, with the changes listed in "Acceptance" below; drafted 2026-12-05)
Date recorded: 2026-12-05
Module: M7 (extraction), done before M8 resumes (M8 on hold since 2026-12-03, ADR-0059)

Related: ADR-0048 (schema v1, gold, gate rules; this ADR departs from sections 2, 6 and 7 for this round, see decision 5), ADR-0049 (harness call rules), ADR-0050 to ADR-0053 (the M7 final configuration), ADR-0054 and ADR-0055 (production stage, self-relations dropped), ADR-0057, ADR-0058, ADR-0059 (Proposed, on hold).

## Acceptance (2026-12-05)

Bilal accepted this ADR with these changes, which the text below already includes:
1. **Lenient rule:** L1 (lexical) approved; the cosine rule L2 is dropped (decision 7).
2. **Adoption rule:** 100% valid windows and a pooled string-rule F1 gain of at least 0.03 approved; the per-lecture guard "no lecture's F1 drops by more than 0.02" is replaced by **"no lecture loses more than one matched concept"** (decision 8).
3. **Quote check revised before the v5 freeze** (decision 4): a short exact phrase of at most 12 words, and an in-order token rule (at least 80% of the quote's tokens). The v5 smoke test is re-run with it and shown to Bilal before v5 is frozen.
4. **E1 model:** `gemini-3.6-flash`; E1 runs before 2026-12-31 (decision 2).
5. **Free-tier key** and the data sent to Google (decision 2); the fresh lecture stays in the dev set, with an M8 open item (decision 5); string-rule figures are compared only with string-rule figures (Context).
6. **Fresh baseline:** identity check only; it is re-run through the xi runner only if the check fails (decision 6).
7. Conflicts 1, 3, 4, 5, 6 and 9 of the Session 1 report are accepted as recorded here.

In config: `adr_accepted`, `lenient_rule.approved` and `adoption.approved` are true; `gemini.model` is `gemini-3.6-flash`; `adoption.max_lecture_tp_loss` is 1.

## Context

- **The production extraction is weak.** String-rule concept F1 of the frozen configuration (Gemma 4 E4B, prompt v2 `c7e061fc…`, original transcript, one window, no context):

  | Lecture (gold) | Windows | Matched / model / gold | P | R | **F1 (string rule)** | Adjudicated F1 |
  |---|---|---|---|---|---|---|
  | Day 4 (v2.1) | 20 | 8 / 25 / 25 | 0.320 | 0.320 | **0.320** | 0.320 |
  | Held-out `yt-5vqk6HnITko` (v1) | 40 | 11 / 103 / 34 | 0.107 | 0.324 | **0.161** | 0.204 |
  | Fresh `yt-YyXP7yCfOIU` | 48 | 3 / 79 / 19 | 0.038 | 0.158 | **0.061** | none |
  | **Pooled** | **108** | **22 / 207 / 78** | **0.106** | **0.282** | **0.154** | n/a |

  Recomputed on 2026-12-05 with `tools/eval_extraction/xi_score.py score` from the committed runs; equal to the M7 report, handoff 7 and ADR-0057.
- **String rule is compared only with string rule.** This round reports string-rule figures (decision 7), so the untuned figures they sit next to are the string-rule column: Day 4 0.320, **held-out 0.161**, fresh 0.061, pooled 0.154. The held-out adjudicated 0.204 is shown for the record and is never compared with a string-rule figure.
- **The main failure is over-labelling:** 1.92 model concepts per window against 0.72 in gold (pooled). The read-throughs (M7 report limitation 20) add naming and granularity mismatches (confusion-matrix cells, descriptive gold labels).
- **Bilal decided on 2026-12-03 to 2026-12-05,** before this ADR:
  - the dev set is all three gold lectures pooled (108 windows), which overrides the M7 rule that the held-out lecture is used up;
  - there is no new test lecture: scores after tuning are tuned-on-dev scores, disclosed as such, always next to the untuned M7 numbers above;
  - a Gemini API key is available for a diagnostic;
  - translated input (Google Cloud Translation) is out of scope for this round.

## Decision

### 1. Experiments, one variable at a time, in this order

| Arm | What changes against its base | Base | Can be adopted |
|---|---|---|---|
| **A** (baseline) | nothing: the current production configuration | none | it is the current configuration |
| **E1** Gemini diagnostic | the model: a Gemini Flash model through the API | A | **never** (information only) |
| **E2** prompt v5 (precision) | prompt v5 + schema v2 (one evidence quote per concept, quote check) | A | yes |
| **E3** previous-window context | the frozen C4 context block `m7_context_block_v1.txt` (`3132e2f9…`) added | whichever of A or E2 is adopted | yes |

- E1 runs first. Its result is context for reading E2 and E3 ("is the local model the ceiling?"), not a gate.
- E2 is compared with A. E3 is compared with the adopted configuration (A or E2). Each has one decision (decision 8).
- Arms live in `config/xi_experiments.yaml` (`arms:`). E3's prompt and schema are `null` there and the arm refuses to run until they are set from E2's committed decision.

### 2. E1: the Gemini diagnostic

- **Model: `gemini-3.6-flash`** (Bilal, 2026-12-05). E1 runs before 2026-12-31. The exact model code and the run date are recorded in `run.json` (`arm.model`, `created_at`, per call `metrics.model_version`).
  - Why not `gemini-3.8-flash`, the newest stable Flash in the docs: on 2026-12-05 it did not answer (HTTP 503 "high demand" and 60–120 s read timeouts for about 10 minutes, even for a two-word prompt), while `gemini-3.6-flash` answered in about 2 s and passed the smoke test.
  - The model stays fixed once E1 has run.
- **Same request as Gemma.** The harness builds the request with the frozen prompt v2, schema v1 `format`, the original transcript, one window, no context, temperature 0 and seed 42. `GeminiModelClient` (`backend/src/insightex/extract/xi/gemini.py`) maps it to REST `generateContent`:
  - `system` → `systemInstruction`; consecutive `user` messages (first attempt + retry template) → one `user` content with one part each;
  - `format` → `generationConfig.responseJsonSchema` unchanged, `responseMimeType: application/json`. Gemini ignores keywords it does not support (for example `minLength`/`maxLength`); every reply is validated locally by the same v1 validator, so the rule is the same;
  - the same one retry in the same unit with the frozen retry template and the errors (the harness's `retry_messages`).
- **Recorded departures from ADR-0049 (cannot be avoided on an API):**
  1. **Thinking is not off.** On gemini-3.8-flash it cannot be (the docs: `minimal` is refused); for `gemini-3.6-flash` the same setting is used: `thinkingLevel` `low`, accepted by the API in the smoke test (45 thought tokens over 5 calls). Thought tokens are logged per call.
  2. **Output cap:** `maxOutputTokens` = 1024 + `thinking_token_allowance` (4096), so thinking cannot use up the visible allowance; a reply whose visible output exceeds 1024 tokens, or that stops at MAX_TOKENS, is a truncated attempt, as for Gemma.
  3. **No truncation self-test, no `truncate`, no `keep_alive`, no reload, no VRAM.** The API does not cut prompts silently; the post-call check (`promptTokenCount` + 1024 ≤ `num_ctx` 8192) still applies. `run.json` records the self-test as skipped with this reason.
  4. **Not reproducible.** API models change under the same name, and temperature 0 with a seed is not a determinism guarantee there. Recorded as a limitation; mitigated by decision 2's run-once rule.
  5. **Other finish reasons** (SAFETY, RECITATION, …) give an empty reply: an invalid attempt (`not_json`) with the reason in `calls.jsonl`, followed by the one retry.
- **Run once, cached.** Every reply is stored in the reply cache (`<data_dir>/eval_cache/xi`) under the harness's own key (full request + `gemini-api:<model>` + harness version 8 + attempt). A Gemini arm never runs `--fresh`, so a rerun reads the cache and makes no call.
- **Usage log.** Every HTTP call (including transport retries) appends one line to `<cache_dir>/gemini_usage.jsonl`: time, model, served model version, HTTP status, finish reason, prompt/output/thought tokens. No text, no key.
- **E1 is never adopted** and never becomes production (decision 8). Production stays fully local (Gemma via Ollama).
- **Data sent to Google** (confirmed by Bilal, 2026-12-05):
  - Only window transcripts and the frozen prompt are sent; no names and no user data (ADR-0034 privacy rule).
  - **The key is a free-tier key.** Google may use free-tier content to improve its products (Gemini model page). Bilal accepts this.
  - **The lectures are public teaching videos.** The held-out and fresh lectures are public YouTube lectures (their workspaces hold the links). **Day 4's public origin rests on the M7 report** (CampusX, "Day 4, batch vs online learning"): its workspace records an upload (`source.json`: kind upload, title "lecture_test"), not a link.

### 3. Common run rules (A, E2, E3; E1 where applicable)

- **The M7 harness machinery, imported, not copied:** `extraction_messages`, `extraction_format`, `ReplyCache`, `_cached_call` (estimate warning, post-call overflow check), `retry_messages`, `_run_record`, `write_evidence`. `HARNESS_VERSION` stays 8. The production stage, `calls.py`, `prompts.py`, the validator and both schema copies, the frozen prompt v2, `ollama_client.py` and every frozen gold are **unchanged**.
- **The xi runner** (`backend/src/insightex/extract/xi/runner.py`, run as `python -m insightex.extract.xi`) is `run_arm`'s loop with a pluggable parser.
- **Validity rule: the production rule (ADR-0055), not the harness rule.** Dangling and self-pointing relations are dropped and counted; every other validator error is a window error with the one retry; an arm with any invalid window after the retry fails decision 8's validity check.
  - Reason: the round chooses a production configuration, and E3 exists because ADR-0055 now drops the self-relation that rejected C4.
  - Baseline A is not affected: its three runs had 0 windows that needed a retry (Day 4 C1 Gemma run, held-out final, fresh stage v2), so no self-relation reached a first attempt there.
- **Ollama arms:** ADR-0049 unchanged (Gemma `dc35e8d9…`, Ollama 0.40.2, `check_ollama_frozen.py` OK before each scored run, `num_ctx` 8192, 1024 per window, reload per call, `truncate` false, self-test, GPU lease, VRAM peak).
- **Shell output:** counts, validity and the decision-8 figures only; labels and model text stay in the run files.

### 4. E2: prompt v5 and schema v2 (precision)

- **Prompt v5** (`config/prompts/xi_extraction_v5.txt`, draft until frozen) = prompt v2 with one added EVIDENCE section and an `evidence` field in the worked examples' outputs. Everything else is word for word v2.
  - **Evidence wording (revised at acceptance):** one short exact phrase copied from the window, **at most 12 words, not a full sentence**, showing the window explaining or substantively using the concept.
  - **The freeze:** v5 is frozen (its sha256 pinned in `prompt_v5.sha256`) only after Bilal has seen the smoke rerun under the revised rule (non-gold input only: the ADR-0049 synthetic windows and Day 4 reserved windows 0 and 5), **before** any run on a gold window. No iteration on gold windows. A change after the freeze is a new version and E2 is re-run.
- **Schema v2 draft** (`backend/src/insightex/extract/xi/extraction_v2.schema.json`, `schema_v2.py`): v1 plus a required concept field `evidence` (string, at most 300 characters). Schema v1 and its validator are unchanged.
  - **v1 stays readable:** each E2 run writes `extraction.json` as a v1 document (evidence removed), which the M7 scorer and `xi_score` read like any run, and `extraction_v2.json` (schema_version 2) with the quotes.
- **The quote check (revised at acceptance; replaces the Session 1 substring rule)**, a reply-handling rule like the dangling-relation drop:
  - **Normalisation**, applied to the quote and to the window text: NFKC; case-fold; every punctuation character (Unicode P\*) becomes a space; whitespace runs collapse to one space, trimmed. **Tokens** are the space-separated pieces.
  - **Pass:** at least **80%** of the quote's tokens appear **in order** in the window's tokens: the longest common subsequence of the quote's tokens and the window's tokens is at least 0.8 × the number of quote tokens. A quote with no tokens fails. A raw quote longer than 300 characters fails (Gemini ignores `maxLength`).
  - **Two more rules (Bilal, 2026-12-05, after the first rerun let name-only quotes through):** the quote has **at least 4 tokens**, and **at least 2 of its tokens (counted with repeats) are outside every label and alias of every concept the reply lists for that window** (same normalisation; first rerun: the concept's own label and aliases only; changed to the window-wide set by Bilal on 2026-12-05 because a title phrase naming two concepts passed for both), not counting the stopwords a, an, the, of, and, is. A quote must pass all three rules; every rule it fails is recorded (`too_short`, `name_only`, `below_share`).
  - **The 12-word limit is in the prompt**, not in the validator.
  - **Fail:** the concept is dropped and counted (`dropped_unquoted`, with the reason and the in-order share per concept in `run.json`; no quote text). Not a window error.
  - **Order per record:** evidence field present and a string (else a schema error, so the window gets the retry) → quote check → dangling relations (relations of dropped concepts end here) → self-relations → v1 validator on the projection. Each item is counted once, under the first rule.
  - **What it cannot check:** that the phrase explains the concept. Urdu function words are not stopwords, so a name plus two of them passes ("performance matrix کے بارے میں", "about performance matrix"); a romanised copy of a real explaining sentence fails the in-order rule; a formula made of concept names ("true positive plus false negative") fails the name rule.
  - **Smoke windows (Bilal, 2026-12-05):** the ADR-0049 synthetic windows; the 8 held-out windows outside its 40-window gold sample (4, 11, 16, 22, 28, 34, 41, 46: in no label file, at most 2 consecutive words shared with the prompt, no example concept named); and Day 4 windows 0 and 5, reported separately as **prompt-example windows**, because prompt v2's (and v5's) Examples 1 and 3 are English glosses of them (Example 2 of window 3).
  - **Freeze (2026-12-05): prompt v5 frozen at sha256 `521afb25…7892`** after four smoke iterations on non-gold windows only (Session 1 substring rule; 80% in-order rule; + minimum length and own-name rule; + window-wide names and new smoke windows; then the prompt rewording below). No gold window was used.
  - **The fourth iteration went past Bilal's earlier "last iteration" rule, by his decision.** Iteration 3 stopped under that rule because a real explanation (held-out window 22, recall) was dropped on a romanised quote; Bilal chose to reword the prompt once (option 3), with a hard stop: two lines added to the EVIDENCE section ("Copy the phrase exactly as written in the transcript, in the same script; never romanise or translate it." and "Choose the part that explains the concept (a definition, formula or example), not the sentence that only names the topic."), nothing else changed, and v5 frozen whatever the result unless output were invalid or retries jumped. Why: individual drops on 10 smoke windows cannot measure E2's recall cost; the scored 108-window run and the adoption rule (decision 8) do.
  - **Result of the reworded prompt:** all windows valid, 0 retries; held-out non-gold 19 → 11 concepts, prompt-example windows 8 → 2; the window 22 recall quote was romanised again (1 quote not found, romanised; 0 otherwise). The rewording changed almost nothing.
  - **Observed:** Gemma proposed 6 concepts on Day 4 window 0 (draft v5, all 3 runs from the same cached reply), although prompt Example 1, a gloss of that window, has no concepts.

### 5. The dev set, and the departures from ADR-0048

- **Pooled dev set (Bilal, 2026-12-05):** Day 4 gold v2.1 (20 windows, `53248bbb…7d2c`), held-out gold (40, `8c92dd27…23f7`), fresh gold (48, `fa801e4e…8ffe`): 108 windows, 78 gold concepts. `xi_score` refuses a gold file whose sha256 differs.
- **This overrides, for this round:**
  - **ADR-0048 section 2 and M7 report limitation 24:** "the held-out lecture is used once … any change after seeing its output must not be evaluated on it". The held-out lecture is now dev data. Its M7 figures (0.161 string, 0.204 adjudicated) stay the only untuned held-out result.
  - **ADR-0048 Amendment 12 decision 10 and ADR-0059:** the fresh lecture was reserved for M8's duplicate-node rate, then used up. **It stays in the dev set** (Bilal, 2026-12-05). **Open item for when M8 resumes:** M8 needs a different lecture for its duplicate-node rate, and ADR-0059 must be amended then (see Consequences).
  - **ADR-0048 section 6:** the primary metric there is adjudicated F1. Here the primary is the string rule, with no adjudication (decision 6).
  - **ADR-0048 section 7:** the per-window net-wins rule is replaced by decision 8 for this round.
- **No test lecture.** Every score after this round is reported as **tuned on the dev set**, as a limitation, always next to the untuned M7 table in Context.

### 6. Baseline A

- **Reuse, with an identity check, no new run where the check passes:**
  - Day 4: `docs/evidence/m7/sha256-de27…/C1/C1-gemma4-e4b` (harness 7; ADR-0051 showed its requests equal harness 8's);
  - held-out: `docs/evidence/m7/yt-5vqk6HnITko/heldout/final` (harness 8, Ollama 0.40.2);
  - fresh: `docs/evidence/m7/fresh_lecture/baseline/armA` (production stage v2, key `1087b3195fc94410`, `extraction.json` `30214199…313d`).
- **Identity check (before E1; the fresh lecture is re-run through the xi runner only if its check fails, Bilal 2026-12-05):** for each lecture, rebuild every first-attempt request with today's code (arm `A-baseline`) and compare it with the recorded request (the cache key recomputed under the run's harness version; for the fresh stage run, ADR-0054's byte-identical request test).
- **If a check fails:** that lecture's baseline is re-run once through the xi runner (`A-baseline`) and the re-run is used for every comparison; the difference is reported.

### 7. Scoring

- **Primary: the ADR-0048 string rule**, one-to-one, no adjudication. Micro concept P/R/F1 **pooled over the 108 windows**, with a per-lecture breakdown (P/R/F1 and matched/model/gold counts) and **concepts per window** (model and gold), so over-labelling is visible. Tool: `tools/eval_extraction/xi_score.py score`.
- **Secondary (reported, never decides): one lenient rule, approved by Bilal on 2026-12-05 before any run, now fixed.**
  - **Approved: L1, lexical.** On the concepts the string rule left unmatched in a window, one-to-one: two concepts match if some name of each (label or alias) gives the same key, where the key is NFKC + case-fold, punctuation and symbols as spaces, the tokens "a", "an", "the", "of" dropped, a final single "s" removed from tokens of 4+ letters (not "ss"), and tokens sorted; or if a single-token name of 2–6 Latin letters is the initials of the other's multi-token name (stop words dropped). No threshold, deterministic. It targets the naming mismatches (plural, word order, acronym) and keeps broader/narrower ideas apart, as the guide does.
  - **Rejected and dropped: L2, BGE-M3 cosine with a fixed threshold.** Calibrated on gold-only name pairs (`docs/evidence/xi/session1/lenient_calibration.json`, no model output read): the only 2 same-concept pairs (label vs gold alias) score 0.78–0.80, while different-concept gold label pairs reach 0.87 ("batch learning" / "problem of batch learning") and 0.86 ("accuracy" / "precision"). No threshold separates them: any value that admits the real alias pairs would merge concepts the guide keeps apart. The code path stays (`method: cosine`) but is not used.
  - **L1 on the same gold pairs:** 0 of the 87 different-concept pairs merged, apart from one pair that is the same concept spelled two ways in the fresh gold ("k mean clustering" / "k means clustering"). It matches neither of the 2 alias pairs (they are synonyms, not variants).
  - `score --lenient` refuses while `lenient_rule.approved` is false; no lenient score existed before approval.
- **Not computed:** adjudication, relation and importance scores (ADR-0058), a significance test. A paired bootstrap over windows could be added as information if Bilal wants one.

### 8. Adoption rule (approved by Bilal 2026-12-05; fixed in `config/xi_experiments.yaml` `adoption:`)

A candidate (E2 against A; E3 against the adopted configuration) is adopted only if **all** hold; otherwise it is a tie and the simpler configuration is kept:

1. **100% valid:** every one of the 108 windows valid after one retry (decision 3's rule);
2. **pooled string-rule concept F1 gain ≥ 0.03;**
3. **no lecture loses more than one matched concept** (string rule) against the current configuration.

No pooled recall guard (not chosen). E1 (Gemini) is never adopted, whatever its score. "Simpler" = A over E2 (no evidence field, no quote check), and window-only over context.

**What the gain threshold means** (at the baseline set sizes):

| | Gold | Model (A) | One more matched concept = F1 |
|---|---|---|---|
| Pooled | 78 | 207 | +0.0070 |
| Day 4 | 25 | 25 | +0.040 |
| Held-out | 34 | 103 | +0.015 |
| Fresh | 19 | 79 | +0.020 |

- **+0.03 pooled** ≈ 5 more matched concepts at the same sizes (22 → 27), or about 47 fewer model concepts at the same matches (207 → 160).
- **Guard 3** is counted in matched concepts so it means the same on every lecture; the Session 1 draft's "−0.02 F1" was finer than one Day 4 concept (0.04).

### 9. Keys and secrets

- Keys only in environment variables or the repo-root `.env`, which is now git-ignored (`.env`, `*.env`; it was untracked but **not ignored** before this ADR).
- `scripts/git-hooks/pre-commit` → `scripts/check_staged_secrets.py`: refuses a commit that stages a `.env` file or adds a line that looks like a Google API key, an `sk-` key or a long value assigned to a key/secret/token/password name. It prints file and line only. Tested (`backend/tests/unit/test_check_staged_secrets.py`) and checked live with a throwaway fake key (refused, exit 1).
- The key is sent only in the `x-goog-api-key` header, never in a URL, a log or an error message (tested).

### 10. Results record (appended as the round runs; the decisions above are unchanged)

- **E2 (2026-12-05): not adopted, "keep A", exactly as the approved rule gives it** (Bilal, 2026-12-05; no post-hoc change to the validity or retry policy).
  - E2 raised pooled string-rule F1 by **+0.0304** (0.154 → 0.185), almost all of it on the held-out lecture (0.161 → 0.220), by cutting **36 model concepts with no lost match** (207 → 171 model concepts, 22 → 23 matched).
  - It failed only the 100%-valid check: **107/108 windows valid**; one fresh window gave a duplicate concept name on both attempts.
  - **All figures are tuned-on-dev numbers** (decision 5).
  - A duplicate-name dedupe rule may be proposed later as a separate, separately decided change; it is not adopted in this round.
- **E3 runs on A** (prompt v2, schema v1, the frozen C4 previous-window block `m7_context_block_v1.txt` `3132e2f9…`, the production self-relation drop of decision 3) (Bilal, 2026-12-05).
- **E3 (2026-12-12): not adopted, "keep A"** (rule applied mechanically). With the previous-window block, Gemma proposed **45 more concepts (207 → 252) and matched none more (22)**: pooled string-rule F1 0.154 → 0.133 (−0.021); every lecture lower (Day 4 0.320 → 0.286, held-out 0.161 → 0.147, fresh 0.061 → 0.048), no lecture lost a match. **107/108 valid** (one held-out window: duplicate concept names on both attempts; 4 windows needed the retry, 3 recovered). The self-relation drop fired twice (ADR-0053's C4 failure mode, now handled). Tuned-on-dev numbers.
- **E1 (complete 2026-12-12; diagnostic, never adopted):** `gemini-3.6-flash`, prompt v2, 108/108 windows run over 5 free-tier keys, **104/108 valid**. Pooled string-rule F1 **0.183** (A 0.154): P 0.138, R 0.269; 21 matched of 152 proposed (A: 22 of 207); 1.41 concepts per window (A 1.92, gold 0.72). Per lecture: Day 4 0.279 (A 0.320), held-out 0.190 (A 0.161), fresh 0.122 (A 0.061). Not reproducible (decision 2).
- **The round's adopted configuration is therefore A**, unchanged (the production M7 configuration), pending only E1's diagnostic reading.
- **Round closed (2026-12-12, Bilal):** no arm adopted; **M8 resumes with configuration A**; extraction tuning stops here. Report: `docs/reports/Extraction_improvement_round1_report.md` (every tuned number next to the untuned M7 baseline; E1 read as an interpretation: the main limit looks like the task definition and gold naming/granularity, human agreement 0.19–0.40, rather than model size). Ideas left for later, not adopted: a duplicate-name dedupe, machine-translated (Google Translate) input. ADR-0059 Amendment 1 (Proposed) moves M8's duplicate-node rate to a new lecture.
- **E1 runs on the free tier** (Bilal, 2026-12-12): 20 requests per day for `gemini-3.6-flash`, resuming from the reply cache each day; the client stops at the first per-day-quota 429 without retrying. E1 is not scored until all 108 windows are done. Its run order departs from decision 1 (E2 and E3 ran first) because E1 was quota-bound; E1 is context, not a gate, so no decision depends on the order.

## Alternatives considered

- **Keep the held-out lecture used up and label a new test lecture.** Gives an untuned figure. Rejected by Bilal for this round (time); the cost is that every new number is tuned-on-dev.
- **Adjudicate E-arm output (ADR-0048 section 4).** Fairer to naming variation, but slow and done by one person; replaced by the fixed lenient rule as a secondary.
- **BGE-M3 cosine as the lenient rule.** Rejected on gold-only evidence (decision 7).
- **Keep the harness rule (self-relation = window error).** Would re-create C4's failure in E3 under a rule production no longer uses.
- **Change the v1 validator to accept `evidence`.** Would change the rule every gold file and M7 run is judged by; a projection keeps v1 intact.
- **Make the quote failure a window error (retry).** One bad quote would cost the window; dropping the concept matches the precision aim and the dangling-relation precedent.
- **Gemini through Google's SDK.** Needs a new dependency (a download); httpx is already pinned.
- **Translated input (Google Cloud Translation).** Out of scope by Bilal's decision; a possible later experiment (it would revisit ADR-0051 with a stronger translator than Gemma's C2 arm).

## Consequences

**Limitations to record with every result of this round:**
1. **Tuned on the dev set:** no untuned test figure exists for any configuration chosen here; the M7 table stays next to every new number.
2. **The held-out lecture's "used once" status is given up;** its output has been read (M7 `readthrough.md`) before this round, so E2's prompt was written knowing its failure patterns.
3. **The fresh lecture's role for M8 changes** (below).
4. **Gold limitations carried over:** single annotator, low inter-annotator agreement (0.190 held-out, 0.400 fresh, none for Day 4 v2.1), Day 4 v2.1 not blind to qwen3.5 output, descriptive held-out labels (M7 limitation 25).
5. **String rule without adjudication** under-credits naming variants; the lenient secondary is a partial check.
6. **E1:** not reproducible, thinking on (low), free-tier key (Google may use the content), a different model family from production, and not the newest Flash (`gemini-3.6-flash`).
7. **Small effects are not distinguishable from noise:** one pooled match is 0.007 F1; there is no significance test.
8. **E2's quote check needs close copying.** The 80% in-order rule tolerates a few changed words, but a model that romanises Urdu-script text or paraphrases loses concepts it may have got right (recall risk), shown in `dropped_unquoted`. With no minimum length, a phrase that only names the concept passes.

**Impact on M8 (ADR-0059, on hold):**
- If E2 or E3 is adopted, the production stage changes (prompt, schema v2 records or a projection, possibly context): a new ADR and a stage version bump, so every lecture is re-extracted.
- Then, before M8 resumes: the Day 4 extraction (key `a92d9cabba3b68fe`, `7a2b02a4…413e`) and the fresh extraction (`30214199…313d`) are regenerated, the M8 Day 4 export (17 items, `items.json` `8c3bf064…ea70`) is redone as a new file, and ADR-0059 decision 5's inputs are revisited.
- **The fresh lecture is dev data now (decided).** **Open item for when M8 resumes:** M8 needs a different lecture for its duplicate-node rate (handoff 1, section 4), and **ADR-0059 must be amended then** (its decision 2 reference and grouper-blinding rule, and decision 5's fresh-lecture inputs), because anyone reading E-arm output on the fresh lecture will have seen model labels for it.

**Code (this session, branch `xi-s1-plan-adapters`, not merged):** `backend/src/insightex/extract/xi/` (config, Gemini client, schema v2 draft, runner, CLI), `config/xi_experiments.yaml`, `config/prompts/xi_extraction_v5.txt` (draft), `tools/eval_extraction/xi_score.py`, `scripts/check_staged_secrets.py` and the pre-commit hook, tests. No production file changed.

## Evidence

- Baseline recomputation: `xi_score score` on the three committed baseline runs (Context table).
- Lenient calibration (gold only): `docs/evidence/xi/session1/lenient_calibration.json`.
- Smoke tests (validity only): `docs/evidence/xi/session1/smoke/` and `docs/evidence/xi/session1/README.md`.
- Gemini docs checked 2026-12-05 (model list, structured output, thinking, generateContent, pricing).

## Gate / revisit when

- **Accepted 2026-12-05** (see "Acceptance"); `adr_accepted`, `lenient_rule.approved` and `adoption.approved` set to true in config.
- **Before the v5 freeze:** the revised quote check is implemented and the v5 smoke test re-run on the same 5 non-gold windows; Bilal sees how many concepts are dropped and why, then v5 is frozen (or revised again, still on non-gold input only).
- **Session 2:** baseline identity check (fresh re-run only on failure), E1 on `gemini-3.6-flash` before 2026-12-31, E2 run, scores, E2 decision.
- **Session 3:** E3 on the adopted configuration, the round's report and a handoff back to M8, which opens the M8 item above (another lecture for the duplicate-node rate, an ADR-0059 amendment).
