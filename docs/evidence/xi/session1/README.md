# Extraction improvement, Session 1 (5 Dec 2026): plan, ADR-0060 draft, adapters, smoke tests

Counts and validity only: no labels, no model output, no scores of any E arm. ADR: `docs/adr/0060-extraction-improvement-round-1.md` (Proposed). Branch `xi-s1-plan-adapters`, not merged.

## Baseline recomputation (already-reported figures, no new model output)

`tools/eval_extraction/xi_score.py score --name A-baseline` on the three committed baseline runs reproduces the M7 string-rule figures exactly: Day 4 8/25/25 (F1 0.320), held-out 11/103/34 (0.161), fresh 3/79/19 (0.061). **Pooled: 22/207/78, P 0.106, R 0.282, F1 0.154**; concepts per window 1.92 (model) vs 0.72 (gold).

## Lenient rule calibration (gold only)

`lenient_calibration.json` (`xi_score.py calibrate`; BGE-M3 `5617a9f6…`, CPU fp32). It reads gold labels only.
- Same-concept pairs (gold label vs gold alias): 2, cosine 0.782 and 0.798.
- Different-concept pairs (distinct gold labels within a lecture): 87, max 0.951, 99th percentile 0.868.
- The 0.951 pair is one concept spelled two ways in the fresh gold, so it is not truly different. The next are pairs the guide keeps apart (0.868, 0.855).
- **A cosine threshold cannot separate them, so L2 is not proposed.** The lexical rule L1 merges only that spelling pair, matches neither alias pair (synonyms), and needs no threshold.

## Smoke tests (validity only)

Inputs: the ADR-0049 synthetic windows 18, 20, 21 (`docs/evidence/m7/session3/keepalive/adr0049_case.json`, checked to share no text with Day 4) and Day 4 reserved windows 0 and 5 (not gold; the CLI refuses gold windows). One window per call. Raw run files stay outside the repo, under `<data_dir>/eval_cache/xi/smoke/`.

| | E1 Gemini (prompt v2, schema 1) | E2 Gemma (draft prompt v5, schema 2) |
|---|---|---|
| Summary file | `smoke/E1-gemini_gemini-3.6-flash.json` | `smoke/E2-v5.json` |
| Model | `gemini-3.6-flash` (`--model` override; see below), served version `gemini-3.6-flash` | `gemma4:e4b` `dc35e8d9…`, Ollama 0.40.2 (`check_ollama_frozen.py` OK) |
| Windows valid | 5 of 5 | 5 of 5 |
| Needed retry / recovered / empty after retry | 0 / 0 / 0 | 0 / 0 / 0 |
| Prompt overflow / truncated | 0 / 0 | 0 / 0 |
| Self-test | skipped (API; reason in run.json) | refused as designed (2,950 tokens at num_ctx 2048) |
| Largest prompt | 1,918 tokens | 2,236 tokens |
| Tokens (prompt / output / thought) | 9,522 / 366 / 45 | 11,112 / 587 / 0 |
| Dropped: dangling / self / unquoted | 0 / 0 / n.a. | 4 / 0 / 4 |
| VRAM above baseline | n.a. | 4,883 MiB (synthetic), 4,765 MiB (Day 4) |

**E2 quote check on Day 4 windows 0 and 5:** 8 concepts proposed, 4 kept, 4 dropped, all as "quote not found". The 4 dropped concepts share one 23-word quote in window 0, 18 of whose words occur as one contiguous run in the window: a near copy, not a script change (the quote is mostly Latin, like the window). Window 0 is the guide's passing-mention example. No check setting was changed after this.

**Request format confirmed on the live API:** `responseJsonSchema` with the harness `format`, `responseMimeType`, `thinkingConfig.thinkingLevel: low`, `seed`, `temperature`, `systemInstruction`, merged user parts. No HTTP 400.

**`gemini-3.8-flash` was unavailable on 5 Dec 2026** (usage log): 8 calls, 2 HTTP 503 "This model is currently experiencing high demand" and 6 read timeouts at 120 s; a two-word probe also timed out at 60 s while `gemini-3.6-flash` answered in 1.9 s. The model list call (HTTP 200) confirmed the key and that `gemini-3.8-flash` exists. Two probe calls made by hand (the model list and one bare request per model) are not in the usage log.

## Estimate for the full E1 run (108 gold windows, one call each)

From the Gemma baseline runs (`python -m insightex.extract.xi estimate`: Day 4 and held-out 1,899 prompt and 78 output tokens per call; the fresh stage records no per-call counts) and the Gemini smoke (1,904 prompt, 73 output tokens per call):

| | Per call | 108 calls |
|---|---|---|
| Prompt tokens | ~1,900 | **~206,000** |
| Visible output tokens | ~75 | **~8,000** |
| Thought tokens | 9 on `gemini-3.6-flash` at `low`; unknown on `gemini-3.8-flash` | ~1,000 on 3.6; at most 108 × 4,096 = 442,000 (the allowance) |
| Calls | 1 (+ a retry for an invalid window; 0 in every baseline run) | **108**, up to ~119 at a 10% retry rate |

Cost at the published `gemini-3.8-flash` paid price until 31 Dec 2026 ($0.75 input, $3.75 output incl. thinking, per 1M tokens): input ≈ $0.15, output ≈ $0.03 to $1.69 depending on thinking; **about $0.2 to $1.9** (double from 1 Jan 2027). Free tier: no charge, but the content may be used by Google (ADR-0060 decision 2). `gemini-3.6-flash` prices were not checked.

## v5 smoke rerun under the revised quote rule (2026-12-05, after acceptance; v5 NOT frozen)

Rule (ADR-0060 decision 4 as accepted): prompt asks for a short exact phrase, at most 12 words, not a full sentence; validator passes a quote when at least 80% of its tokens (NFKC, case-fold, punctuation to space, whitespace collapsed) appear in order in the window (longest common subsequence); `QUOTE_NORMALISATION_VERSION` 2. Draft prompt v5 sha256 `4e81e884…8bf4`. Same 5 non-gold windows as Session 1 (synthetic ADR-0049 18, 20, 21; Day 4 reserved 0, 5), `gemma4:e4b` digest `dc35e8d9…`, Ollama 0.40.2 (frozen check OK). Summary `smoke/E2-v5.json`; the Session 1 run is kept as `smoke/E2-v5_rule1.json`. Raw output (not committed): `<data>/eval_cache/xi/smoke/20261205T163821Z-E2-v5`.

| Part | Windows valid | Retries | Concepts proposed | Dropped by quote check | Dangling relations dropped | Max prompt tokens | VRAM peak above baseline |
|---|---|---|---|---|---|---|---|
| Synthetic (18, 20, 21) | 3/3 | 0 | 0 | 0 | 0 | 2,239 | 4,793 MiB |
| Day 4 reserved (0, 5) | 2/2 | 0 | 8 | **0** | 4 (window 0) | 2,212 | 4,745 MiB |

Quote shares: all 8 quotes 1.00 (copied exactly). Session 1's rule dropped 4 of 8 on the same windows.

**Why nothing was dropped, per concept (Day 4 window 0 is the guide's passing-mention example):**
- window 0: 6 concepts kept; quote lengths 4, 4, 1, 1, 1, 1 words. The two 4-word quotes are the same phrase (the lecture's title phrase naming both concepts); the four 1-word quotes are part of the concept's name. None shows an explanation: these are the passing mentions the guide excludes, and the revised rule cannot catch them (a name-only quote passes; ADR-0060 decision 4 "What it cannot check").
- window 5: 2 concepts kept; quote lengths 18 and 12 words. The 18-word quote breaks the prompt's 12-word limit, which the validator does not enforce (by decision).
- The 4 dangling relations in window 0 point at concepts the reply never listed (model output; not caused by the quote check).

## v5 smoke rerun 2: plus minimum length and tokens outside the name (2026-12-05; v5 NOT frozen)

Rules added (Bilal): at least 4 tokens; at least 2 tokens (with repeats) outside the concept's own label and aliases, ignoring a, an, the, of, and, is; 80% in-order kept; `QUOTE_NORMALISATION_VERSION` 3. Prompt v5 unchanged (`4e81e884…8bf4`), so all 5 replies came from the cache (5 of 5 hits): **the same model output as rerun 1, only the rule differs.** Summary `smoke/E2-v5.json` (rerun 1 kept as `smoke/E2-v5_rule2.json`). Raw: `<data>/eval_cache/xi/smoke/20261205T164427Z-E2-v5`.

Synthetic 18, 20, 21: 3/3 valid, 0 concepts. Day 4 reserved 0, 5: 2/2 valid, 0 retries, 8 proposed, **4 dropped** (all window 0), 4 dangling relations dropped (window 0, as before).

| Window | Concept | Quote tokens | Outside own name | Kept? | Rules failed |
|---|---|---|---|---|---|
| 0 | batch learning | 4 | 2 | kept | none |
| 0 | online learning | 4 | 2 | kept | none |
| 0 | supervised learning | 1 | 0 | dropped | too_short, name_only |
| 0 | unsupervised learning | 1 | 0 | dropped | too_short, name_only |
| 0 | semi-supervised learning | 2 | 0 | dropped | too_short, name_only |
| 0 | reinforcement learning | 1 | 0 | dropped | too_short, name_only |
| 5 | batch learning | 18 | 17 | kept | none |
| 5 | incremental learning | 12 | 9 | kept | none |

Not implemented, computed on the same replies for Bilal's decision: counting tokens outside **every** concept name and alias in the window record gives 1 for both window 0 title-phrase concepts (dropped) and 16 and 9 in window 5 (kept).

**Prompt-example overlap:** prompt v5's (and v2's) Example 1 is an English gloss of Day 4 window 0, Example 2 of window 3, Example 3 of window 5 (the guide's reserved example windows). The smoke test on windows 0 and 5 is partly testing on the examples.

## v5 smoke rerun 3: names counted over the whole window; new smoke windows (2026-12-05; v5 NOT frozen, stopped)

Rule (Bilal): a quote needs at least 4 tokens, at least 2 tokens outside **every** label and alias the reply lists for the window (stopwords a, an, the, of, and, is ignored), and at least 80% of its tokens in order in the window; `QUOTE_NORMALISATION_VERSION` 4. Prompt v5 draft unchanged (`4e81e884…8bf4`). Frozen check OK (Ollama 0.40.2, `gemma4:e4b` `dc35e8d9…`).

**Smoke windows (Bilal's choice):**
- held-out `yt-5vqk6HnITko` windows 4, 11, 16, 22, 28, 34, 41, 46: the 8 of 48 not in its 40-window gold sample; in no label file (sample, bilal, fatima, bilal_pre_review, gold); longest word run shared with prompt v5: 1–2 words; no example concept named. New model calls (0 of 8 from the cache). Summary `smoke/E2-v5_heldout_nongold.json`, raw `<data>/eval_cache/xi/smoke/20261205T164705Z-E2-v5`.
- **prompt-example windows** Day 4 0 and 5 (prompt Examples 1 and 3 are glosses of them; shared runs of 5 words): cached replies, the same model output as reruns 1 and 2. Summary `smoke/E2-v5_prompt_example_windows.json`, raw `…/20261205T164830Z-E2-v5`. Rerun 2's summary is kept as `smoke/E2-v5_rule3.json`.
- synthetic ADR-0049 18, 20, 21 (both runs): valid, 0 concepts.

Validity: every window valid, 0 retries, 0 overflow. Dangling relations dropped: held-out 2, Day 4 4 (window 0).

**Held-out non-gold windows: concepts per window before → after the filter:** 4: 1 → 1; 11: 5 → 4; 16: 2 → 2; 22: 4 → 1; 28: 1 → 1; 34: 5 → 1; 41: 1 → 1; 46: 1 → 1. Total 20 → 12 (8 dropped), 2.50 → 1.50 per window.

| Window | Concept | Quote tokens | Result | Rules failed |
|---|---|---|---|---|
| 4 | confusion matrix | 6 | kept | |
| 11 | true positive | 9 | kept | |
| 11 | true negative | 8 | kept | |
| 11 | false negative | 4 | kept | |
| 11 | false positive | 3 | dropped | too_short, name_only |
| 11 | accuracy | 11 | kept | |
| 16 | accuracy | 14 | kept | |
| 16 | imbalance data set | 8 | kept | |
| 22 | false positive | 2 | dropped | too_short, name_only |
| 22 | recall | 6 | dropped | below_share (romanised copy of an Urdu-script phrase) |
| 22 | true positive | 9 | kept | |
| 22 | false negative | 5 | dropped | name_only (a formula of concept names) |
| 28 | confusion matrix | 5 | kept | |
| 34 | confusion matrix | 6 | kept | |
| 34 | true positive / true negative / false positive / false negative | 2 each | dropped (4) | too_short, name_only |
| 41 | beta | 8 | kept | |
| 46 | performance matrix | 5 | kept | |

**Prompt-example windows: before → after:** window 0: 6 → 0 (batch learning and online learning: name_only, the shared title phrase; supervised, unsupervised, semi-supervised, reinforcement learning: too_short, name_only); window 5: 2 → 2 (batch learning 18 tokens, incremental learning 12 tokens, kept). Gemma proposed these 6 window 0 concepts although prompt Example 1, a gloss of window 0, has none.

**Stop-rule reading (Bilal's rule 4):** stopped, not frozen. Window 22 explains recall (its formula and "out of all the actual results how many of them are correctly predicted"), but the model's quote was a romanised copy, so the concept was dropped: a real explanation dropped. Also seen: window 11's false negative / false positive got the same treatment in the window but different quote lengths (kept / dropped); name-plus-Urdu-function-word quotes pass (windows 28, 46).

## v5 smoke iteration 4: prompt reworded once, then FROZEN (2026-12-05)

Bilal chose option 3 once with a hard stop (past his earlier "last iteration" rule, by his decision; ADR-0060 decision 4). Two lines added to the prompt's EVIDENCE section, nothing else changed (schema and validator rules unchanged): "Copy the phrase exactly as written in the transcript, in the same script; never romanise or translate it." and "Choose the part that explains the concept (a definition, formula or example), not the sentence that only names the topic." New prompt sha256 `521afb25…7892`, all calls new (0 cache hits). Summaries `smoke/E2-v5_heldout_nongold.json`, `smoke/E2-v5_prompt_example_windows.json` (iteration 3's kept with suffix `_rule4`). Raw `<data>/eval_cache/xi/smoke/20261205T165256Z-E2-v5` (held-out) and `…/20261205T165439Z-E2-v5` (Day 4).

Validity: every window valid (synthetic 3, held-out 8, Day 4 2), 0 retries. Dangling relations dropped: held-out 2, Day 4 4.

Held-out non-gold, before → after the filter: 4: 1 → 1; 11: 5 → 4; 16: 1 → 1; 22: 4 → 1; 28: 1 → 1; 34: 5 → 1; 41: 1 → 1; 46: 1 → 1. Total 19 → 11. The same concepts and quotes as iteration 3, except window 16 (now 1 concept, accuracy, quote "accuracy parameter نہیں use کرتے", kept; imbalance data set no longer proposed). Quotes below 80% in order: 1 (window 22 recall, "if we recall ka baat karein": romanised again). Other quotes: every token found in the window.

Prompt-example windows: window 0: 6 → 0 (same concepts and drops as iteration 3); window 5: 2 → 2 (same quotes, kept). Not found: 0.

**Prompt v5 frozen at `521afb25bc117e5adc3985b677c04c4f2a83f6048bfeeca4796871f6e7818892`** (config `prompt_v5.sha256`), as Bilal decided before the run (output valid, no retry increase).
