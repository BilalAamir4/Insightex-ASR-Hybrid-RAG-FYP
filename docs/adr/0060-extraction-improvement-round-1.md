# ADR-0060: Extraction improvement, round 1: experiments E1-E3 on a pooled 108-window dev set

Status: Proposed
Date decided: not yet (drafted 2026-12-05, Session 1, for Bilal's review). **No scored run may happen before acceptance**: `config/xi_experiments.yaml` has `adr_accepted: false`, and `python -m insightex.extract.xi run` refuses until it is true.
Date recorded: 2026-12-05
Module: M7 (extraction), done before M8 resumes (M8 on hold since 2026-12-03, ADR-0059)

Related: ADR-0048 (schema v1, gold, gate rules; this ADR departs from sections 2, 6 and 7 for this round, see decision 5), ADR-0049 (harness call rules), ADR-0050 to ADR-0053 (the M7 final configuration), ADR-0054 and ADR-0055 (production stage, self-relations dropped), ADR-0057, ADR-0058, ADR-0059 (Proposed, on hold).

## Context

- **The production extraction is weak.** String-rule concept F1 of the frozen configuration (Gemma 4 E4B, prompt v2 `c7e061fc…`, original transcript, one window, no context):

  | Lecture (gold) | Windows | Matched / model / gold | P | R | **F1 (string rule)** | Adjudicated F1 |
  |---|---|---|---|---|---|---|
  | Day 4 (v2.1) | 20 | 8 / 25 / 25 | 0.320 | 0.320 | **0.320** | 0.320 |
  | Held-out `yt-5vqk6HnITko` (v1) | 40 | 11 / 103 / 34 | 0.107 | 0.324 | **0.161** | 0.204 |
  | Fresh `yt-YyXP7yCfOIU` | 48 | 3 / 79 / 19 | 0.038 | 0.158 | **0.061** | none |
  | **Pooled** | **108** | **22 / 207 / 78** | **0.106** | **0.282** | **0.154** | n/a |

  Recomputed on 2026-12-05 with `tools/eval_extraction/xi_score.py score` from the committed runs; equal to the M7 report, handoff 7 and ADR-0057. **0.204 is the held-out adjudicated figure; its string-rule figure is 0.161.**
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

- **Model.** Proposed `gemini-3.8-flash`, the newest stable Flash listed in the Gemini API docs (checked 2026-12-05). The exact model code and the date are recorded in `run.json` (`arm.model`, per call `metrics.model_version`).
  - **Open point for Bilal:** on 2026-12-05 `gemini-3.8-flash` did not answer at all (HTTP 503 "high demand" and 60–120 s read timeouts, about 10 minutes, even for a two-word prompt). `gemini-3.6-flash` answered in about 2 s. The smoke test therefore ran on `gemini-3.6-flash` (`--model`, recorded). Choose one: run E1 on `gemini-3.8-flash` when it answers, or fix `gemini-3.6-flash` now. Once E1 has run, the model stays fixed.
- **Same request as Gemma.** The harness builds the request with the frozen prompt v2, schema v1 `format`, the original transcript, one window, no context, temperature 0 and seed 42. `GeminiModelClient` (`backend/src/insightex/extract/xi/gemini.py`) maps it to REST `generateContent`:
  - `system` → `systemInstruction`; consecutive `user` messages (first attempt + retry template) → one `user` content with one part each;
  - `format` → `generationConfig.responseJsonSchema` unchanged, `responseMimeType: application/json`. Gemini ignores keywords it does not support (for example `minLength`/`maxLength`); every reply is validated locally by the same v1 validator, so the rule is the same;
  - the same one retry in the same unit with the frozen retry template and the errors (the harness's `retry_messages`).
- **Recorded departures from ADR-0049 (cannot be avoided on an API):**
  1. **Thinking cannot be off** on gemini-3.8-flash (the docs: `minimal` is refused). `thinkingLevel` is the lowest accepted, `low`. Thought tokens are logged per call.
  2. **Output cap:** `maxOutputTokens` = 1024 + `thinking_token_allowance` (4096), so thinking cannot use up the visible allowance; a reply whose visible output exceeds 1024 tokens, or that stops at MAX_TOKENS, is a truncated attempt, as for Gemma.
  3. **No truncation self-test, no `truncate`, no `keep_alive`, no reload, no VRAM.** The API does not cut prompts silently; the post-call check (`promptTokenCount` + 1024 ≤ `num_ctx` 8192) still applies. `run.json` records the self-test as skipped with this reason.
  4. **Not reproducible.** API models change under the same name, and temperature 0 with a seed is not a determinism guarantee there. Recorded as a limitation; mitigated by decision 2's run-once rule.
  5. **Other finish reasons** (SAFETY, RECITATION, …) give an empty reply: an invalid attempt (`not_json`) with the reason in `calls.jsonl`, followed by the one retry.
- **Run once, cached.** Every reply is stored in the reply cache (`<data_dir>/eval_cache/xi`) under the harness's own key (full request + `gemini-api:<model>` + harness version 8 + attempt). A Gemini arm never runs `--fresh`, so a rerun reads the cache and makes no call.
- **Usage log.** Every HTTP call (including transport retries) appends one line to `<cache_dir>/gemini_usage.jsonl`: time, model, served model version, HTTP status, finish reason, prompt/output/thought tokens. No text, no key.
- **E1 is never adopted** and never becomes production (decision 8). Production stays fully local (Gemma via Ollama).
- **Data sent to Google.** Only window transcripts and the frozen prompt; no names, no user data (ADR-0034 privacy rule). The held-out and fresh lectures are public YouTube lectures (links in their workspaces). **Day 4 was ingested as an upload** (`source.json`: kind upload, title "lecture_test"); that it is the public CampusX YouTube lecture rests on the M7 report's description, not on the workspace. **Free tier:** the model page says free-tier content is used to improve Google's products (paid content is not). The smoke response reported `serviceTier: standard`; which billing tier the key is on is not verified. Bilal confirms this is acceptable before E1.

### 3. Common run rules (A, E2, E3; E1 where applicable)

- **The M7 harness machinery, imported, not copied:** `extraction_messages`, `extraction_format`, `ReplyCache`, `_cached_call` (estimate warning, post-call overflow check), `retry_messages`, `_run_record`, `write_evidence`. `HARNESS_VERSION` stays 8. The production stage, `calls.py`, `prompts.py`, the validator and both schema copies, the frozen prompt v2, `ollama_client.py` and every frozen gold are **unchanged**.
- **The xi runner** (`backend/src/insightex/extract/xi/runner.py`, run as `python -m insightex.extract.xi`) is `run_arm`'s loop with a pluggable parser.
- **Validity rule: the production rule (ADR-0055), not the harness rule.** Dangling and self-pointing relations are dropped and counted; every other validator error is a window error with the one retry; an arm with any invalid window after the retry fails decision 8's validity check.
  - Reason: the round chooses a production configuration, and E3 exists because ADR-0055 now drops the self-relation that rejected C4.
  - Baseline A is not affected: its three runs had 0 windows that needed a retry (Day 4 C1 Gemma run, held-out final, fresh stage v2), so no self-relation reached a first attempt there.
- **Ollama arms:** ADR-0049 unchanged (Gemma `dc35e8d9…`, Ollama 0.40.2, `check_ollama_frozen.py` OK before each scored run, `num_ctx` 8192, 1024 per window, reload per call, `truncate` false, self-test, GPU lease, VRAM peak).
- **Shell output:** counts, validity and the decision-8 figures only; labels and model text stay in the run files.

### 4. E2: prompt v5 and schema v2 (precision)

- **Prompt v5** (`config/prompts/xi_extraction_v5.txt`, draft, not frozen) = prompt v2 with one added EVIDENCE section and an `evidence` field in the worked examples' outputs. Everything else is word for word v2 (diff in Session 1 evidence).
  - **The freeze:** v5 is frozen (its sha256 pinned in `prompt_v5.sha256`) after a validity check on non-gold input only (the ADR-0049 synthetic windows and Day 4 reserved windows 0, 3 and 5), **before** any run on a gold window. No iteration on gold windows. A change after the freeze is a new version and E2 is re-run.
- **Schema v2 draft** (`backend/src/insightex/extract/xi/extraction_v2.schema.json`, `schema_v2.py`): v1 plus a required concept field `evidence` (string, at most 300 characters). Schema v1 and its validator are unchanged.
  - **v1 stays readable:** each E2 run writes `extraction.json` as a v1 document (evidence removed), which the M7 scorer and `xi_score` read like any run, and `extraction_v2.json` (schema_version 2) with the quotes.
- **The quote check** (a reply-handling rule, like the dangling-relation drop):
  - **Normalisation** `quote_normalise`, applied to the quote and to the window text: (1) NFKC, then case-fold; (2) Arabic-script variants folded to the Urdu forms Whisper writes: U+064A and U+0649 → U+06CC, U+0643 → U+06A9; (3) Arabic diacritics (U+0610–U+061A, U+064B–U+065F, U+0670, U+06D6–U+06ED) and format characters (Cf, e.g. ZWNJ) removed; (4) every punctuation (P\*) and symbol (S\*) character becomes a space; (5) whitespace runs collapse to one space, trimmed.
  - **Pass:** the normalised quote is a substring of the normalised window text **and** has at least 4 words (space-separated tokens), and the raw quote is at most 300 characters.
  - **Fail:** the concept is dropped and counted (`dropped_unquoted`, with the reason per concept in `run.json`; no quote text). Not a window error.
  - **Order per record:** evidence field present and a string (else a schema error, so the window gets the retry) → quote check → dangling relations (relations of dropped concepts end here) → self-relations → v1 validator on the projection. Each item is counted once, under the first rule.
  - **What it cannot check:** that the quote explains the concept rather than just naming it. The 4-word minimum stops a bare name; the rest is the prompt's job.

### 5. The dev set, and the departures from ADR-0048

- **Pooled dev set (Bilal, 2026-12-05):** Day 4 gold v2.1 (20 windows, `53248bbb…7d2c`), held-out gold (40, `8c92dd27…23f7`), fresh gold (48, `fa801e4e…8ffe`): 108 windows, 78 gold concepts. `xi_score` refuses a gold file whose sha256 differs.
- **This overrides, for this round:**
  - **ADR-0048 section 2 and M7 report limitation 24:** "the held-out lecture is used once … any change after seeing its output must not be evaluated on it". The held-out lecture is now dev data. Its M7 figures (0.161 string, 0.204 adjudicated) stay the only untuned held-out result.
  - **ADR-0048 Amendment 12 decision 10 and ADR-0059:** the fresh lecture was reserved for M8's duplicate-node rate, then used up. Using it as dev data here is decided by Bilal; the consequence for M8 is in Consequences.
  - **ADR-0048 section 6:** the primary metric there is adjudicated F1. Here the primary is the string rule, with no adjudication (decision 6).
  - **ADR-0048 section 7:** the per-window net-wins rule is replaced by decision 8 for this round.
- **No test lecture.** Every score after this round is reported as **tuned on the dev set**, as a limitation, always next to the untuned M7 table in Context.

### 6. Baseline A

- **Reuse, with an identity check, no new run where the check passes:**
  - Day 4: `docs/evidence/m7/sha256-de27…/C1/C1-gemma4-e4b` (harness 7; ADR-0051 showed its requests equal harness 8's);
  - held-out: `docs/evidence/m7/yt-5vqk6HnITko/heldout/final` (harness 8, Ollama 0.40.2);
  - fresh: `docs/evidence/m7/fresh_lecture/baseline/armA` (production stage v2, key `1087b3195fc94410`, `extraction.json` `30214199…313d`).
- **Identity check (Session 2, before E1):** for each lecture, rebuild every first-attempt request with today's code (arm `A-baseline`) and compare it with the recorded request (the cache key recomputed under the run's harness version; for the fresh stage run, ADR-0054's byte-identical request test).
- **Proposed extra:** re-run the fresh baseline once through the xi runner (`A-baseline`, about 7 minutes, local) so all three lectures have harness-style `calls.jsonl`. Its window records must equal the stage's (producer line aside); if they differ, report it and use the xi run for every comparison.

### 7. Scoring

- **Primary: the ADR-0048 string rule**, one-to-one, no adjudication. Micro concept P/R/F1 **pooled over the 108 windows**, with a per-lecture breakdown (P/R/F1 and matched/model/gold counts) and **concepts per window** (model and gold), so over-labelling is visible. Tool: `tools/eval_extraction/xi_score.py score`.
- **Secondary (reported, never decides): one lenient rule, proposed here, approved by Bilal before any run, then fixed.**
  - **Proposed: L1, lexical.** On the concepts the string rule left unmatched in a window, one-to-one: two concepts match if some name of each (label or alias) gives the same key, where the key is NFKC + case-fold, punctuation and symbols as spaces, the tokens "a", "an", "the", "of" dropped, a final single "s" removed from tokens of 4+ letters (not "ss"), and tokens sorted; or if a single-token name of 2–6 Latin letters is the initials of the other's multi-token name (stop words dropped). No threshold, deterministic. It targets the naming mismatches (plural, word order, acronym) and keeps broader/narrower ideas apart, as the guide does.
  - **Rejected alternative: L2, BGE-M3 cosine with a fixed threshold.** Calibrated on gold-only name pairs (`docs/evidence/xi/session1/lenient_calibration.json`, no model output read): the only 2 same-concept pairs (label vs gold alias) score 0.78–0.80, while different-concept gold label pairs reach 0.87 ("batch learning" / "problem of batch learning") and 0.86 ("accuracy" / "precision"). No threshold separates them: any value that admits the real alias pairs would merge concepts the guide keeps apart. L2 stays implemented (`method: cosine`) but is not proposed.
  - **L1 on the same gold pairs:** 0 of the 87 different-concept pairs merged, apart from one pair that is the same concept spelled two ways in the fresh gold ("k mean clustering" / "k means clustering"). It matches neither of the 2 alias pairs (they are synonyms, not variants).
  - `score --lenient` refuses until `lenient_rule.approved` is true, so no lenient score exists before approval.
- **Not computed:** adjudication, relation and importance scores (ADR-0058), a significance test. A paired bootstrap over windows could be added as information if Bilal wants one.

### 8. Adoption rule (proposed defaults; Bilal approves, then fixed in `config/xi_experiments.yaml` `adoption:`)

A candidate (E2 against A; E3 against the adopted configuration) is adopted only if **all** hold; otherwise it is a tie and the simpler configuration is kept:

1. **100% valid:** every one of the 108 windows valid after one retry (decision 3's rule);
2. **pooled string-rule concept F1 gain ≥ 0.03;**
3. **no lecture's string-rule F1 drops by more than 0.02;**
4. (optional, off unless Bilal turns it on) pooled recall drops by no more than a fixed amount.

E1 (Gemini) is never adopted, whatever its score. "Simpler" = A over E2 (no evidence field, no quote check), and window-only over context.

**What the thresholds mean in concepts** (at the baseline set sizes):

| | Gold | Model (A) | One more matched concept = F1 |
|---|---|---|---|
| Pooled | 78 | 207 | +0.0070 |
| Day 4 | 25 | 25 | +0.040 |
| Held-out | 34 | 103 | +0.015 |
| Fresh | 19 | 79 | +0.020 |

- **+0.03 pooled** ≈ 5 more matched concepts at the same sizes (22 → 27), or about 47 fewer model concepts at the same matches (207 → 160).
- **−0.02 per lecture is finer than one Day 4 concept** (0.04). Under it, Day 4 may not lose a single match unless the model's count there also falls. Bilal may prefer "no lecture loses more than one matched concept"; either is fixed before the run.
- F1 already balances precision and recall, but a precision-only change can raise pooled F1 while losing matches on one lecture: guard 3 (and optional guard 4) cover that.

### 9. Keys and secrets

- Keys only in environment variables or the repo-root `.env`, which is now git-ignored (`.env`, `*.env`; it was untracked but **not ignored** before this ADR).
- `scripts/git-hooks/pre-commit` → `scripts/check_staged_secrets.py`: refuses a commit that stages a `.env` file or adds a line that looks like a Google API key, an `sk-` key or a long value assigned to a key/secret/token/password name. It prints file and line only. Tested (`backend/tests/unit/test_check_staged_secrets.py`) and checked live with a throwaway fake key (refused, exit 1).
- The key is sent only in the `x-goog-api-key` header, never in a URL, a log or an error message (tested).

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
6. **E1:** not reproducible, thinking on (low), free-tier data use (if the key is free tier), a different model family from production.
7. **Small effects are not distinguishable from noise:** one pooled match is 0.007 F1; there is no significance test.
8. **E2's quote check needs exact copying of Urdu-script text.** A model that romanises or paraphrases loses concepts it may have got right (recall risk), shown in `dropped_unquoted`.

**Impact on M8 (ADR-0059, on hold):**
- If E2 or E3 is adopted, the production stage changes (prompt, schema v2 records or a projection, possibly context): a new ADR and a stage version bump, so every lecture is re-extracted.
- Then, before M8 resumes: the Day 4 extraction (key `a92d9cabba3b68fe`, `7a2b02a4…413e`) and the fresh extraction (`30214199…313d`) are regenerated, the M8 Day 4 export (17 items, `items.json` `8c3bf064…ea70`) is redone as a new file, and ADR-0059 decision 5's inputs are revisited.
- **The fresh lecture is dev data now.** ADR-0059's plan to measure the duplicate-node rate on it, "after which it is used up", and its grouper-blinding rule (decision 2: the grouper never sees canonicaliser output) need revisiting: anyone reading E-arm output on it has seen model labels for it. M8 may need another lecture for its second measurement (handoff 1, section 4, open decision).

**Code (this session, branch `xi-s1-plan-adapters`, not merged):** `backend/src/insightex/extract/xi/` (config, Gemini client, schema v2 draft, runner, CLI), `config/xi_experiments.yaml`, `config/prompts/xi_extraction_v5.txt` (draft), `tools/eval_extraction/xi_score.py`, `scripts/check_staged_secrets.py` and the pre-commit hook, tests. No production file changed.

## Evidence

- Baseline recomputation: `xi_score score` on the three committed baseline runs (Context table).
- Lenient calibration (gold only): `docs/evidence/xi/session1/lenient_calibration.json`.
- Smoke tests (validity only): `docs/evidence/xi/session1/smoke/` and `docs/evidence/xi/session1/README.md`.
- Gemini docs checked 2026-12-05 (model list, structured output, thinking, generateContent, pricing).

## Gate / revisit when

- **Acceptance:** Bilal approves decisions 1–9, the E1 model (decision 2), the free-tier question, the lenient rule (decision 7) and the adoption thresholds (decision 8). Then `adr_accepted`, `lenient_rule.approved` and `adoption.approved` are set to true in one commit, before any scored run.
- **Session 2:** baseline identity check, E1 run, prompt v5 freeze (non-gold check), E2 run, scores, E2 decision.
- **Session 3:** E3 on the adopted configuration, the round's report and a handoff back to M8.
