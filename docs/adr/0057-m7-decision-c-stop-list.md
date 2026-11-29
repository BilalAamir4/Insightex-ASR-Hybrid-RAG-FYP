# ADR-0057: M7 decision (c): a post-processing stop list for generic words, tested once on the fresh lecture

Status: Accepted
Date decided: 2026-11-29
Date recorded: 2026-11-29
Module: M7 (production `extract` stage, ADR-0054)

## Context

Decision (c) is carried forward in handoff 6, section 4: a stop list for generic labels and confusion-matrix-cell-like terms. The patterns came from reading model output on Day 4 and on the held-out lecture, so the filter may be evaluated only on a fresh lecture.

That lecture is `yt-YyXP7yCfOIU` (ADR-0048 Amendment 12). Its gold is frozen and merged (tag `m7-fresh-gold-frozen`, `gold.json` sha256 `fa801e4e…98ffe`): 48 windows, 19 concepts in 19 windows, 0 relations, 2 important windows. No model output exists for it, and the extraction hold is still set.

Amendment 12 decision 10 fixes the order of uses:
1. The rules ADRs for (c) and (e) are Accepted before the hold is released.
2. One baseline production run.
3. Decision (c), with Arm A = the baseline and Arm B = the filter applied to it, scored on one blind sheet pooled over both arms.
4. Decision (e).
5. The M8 duplicate-node rate.

This ADR fixes (c)'s candidate and adoption rule before any output exists.

**Where the candidates come from.** Two read-throughs:
- `docs/evidence/m7/c1_gemma_readthrough.md`, Day 4, findings 1 and 2;
- `docs/evidence/m7/heldout/readthrough.md`, patterns 1, 3 and 4.

They show four kinds of unwanted label:

| Kind | Examples seen (lecture, window) | In this ADR? |
|---|---|---|
| **Generic words** | "model": Day 4 windows 9, 12, 17, 18 and held-out window 32. "machine learning model": Day 4 window 8. | **Yes.** The guide itself names the general words (`m7_concepts.md` line 41: data, model, code, server, machine learning). They are not tied to one lecture's topic, so a fixed list carries over. |
| **Unclear tokens and bare abbreviations** | "tp" and "ff" (held-out window 36), "y" (held-out window 2) | **No.** See "The short-label rule was removed" below. |
| **Example settings** | "recommendation engine", "email spam classifier" (Day 4); "spam", "spam classification", "logistic regression", "binary classification problem statement" (held-out) | **No.** These words are specific to each lecture's example. A list built from Day 4 and the held-out lecture names spam filters and recommenders, which a new lecture is unlikely to use, so testing it would test nothing. Recognising a new lecture's example setting needs a judgement about the window's meaning, which a fixed rule cannot make. |
| **Example-table parts** | "feature", "output feature", "predicted feature", "y" (held-out window 2); "predicted", "actual", "correct prediction", "wrong prediction" (held-out window 5) | **No.** These are ordinary words that are real concepts in other windows ("feature" is a textbook term), so a fixed list would drop real concepts. |

**Confusion-matrix cells** (held-out pattern 1, 33 of 103 concepts) are not included either. They are specific to one topic. Report limitation 25 leaves open whether they are wrong or only finer than the gold.

**The short-label rule was removed (review, 29 Nov 2026).** The Proposed draft (commit `3137f50`) also dropped any label whose matching form has fewer than 3 characters. Bilal removed it at review, for two reasons:
- **Named parameters are concepts.** The guide makes a named parameter its own concept ("A named parameter, such as the learning rate, is its own concept when the window explains it", `m7_concepts.md` line 44). A rule that drops one- or two-character labels would delete legitimate parameters written as a symbol, such as k.
- **Short labels are a naming problem, not a wrong concept.** A label such as "tp" is usually a bad name for a real concept (true positive), against the full-name rule (line 53). That is decision (d), canonical names, which M8 owns (ADR-0054 decision 9). Such concepts should be renamed or merged there, not removed.

**Disclosure.** Bilal knew this lecture's topic (k-means) when he made this change, and k is that topic's parameter. The reason comes from the guide (line 44) and from where decision (d) belongs, not from this lecture's gold or output. No model output for this lecture exists, and the change was made before any. It narrows the candidate, and it cannot be tuned on output that does not exist.

**Why post-processing and not a prompt change.** Prompt v2 already tells the model to leave out general words and the example's setting (`config/prompts/m7_extraction_v2.txt` lines 16–17). On Gemma it did not hold (Day 4 finding 2). A prompt change would need a new frozen prompt version, a second production run on the fresh lecture, and its own validity check. For generic words, post-processing is deterministic, needs no new call, and is exactly Amendment 12's Arm B ("the stop list applied to it, post-processing, no new call").

**Exposure.** The candidate is fixed from the two read-throughs and the guide only. Claude Code drafted this ADR having seen the fresh gold's counts (concepts, windows, relations, important windows and the distinct-label count), but no fresh gold label, no window text and no model output. Bilal labelled the gold and knows its labels.

## Decision

1. **The candidate: `stop_list v1`.**
   - **The rule.** Drop a concept whose label's matching form (`extraction_schema.normalise`, ADR-0048) equals the matching form of one of 6 labels: `data`, `model`, `code`, `server`, `machine learning`, `machine learning model`.
     - The first five are the guide's line 41 list; the sixth is Day 4 finding 2.
     - Only the label is checked, not the aliases.
   - **Relations.** After the drops, run `drop_dangling` again, so any relation with a dropped end is removed.
   - **Counts.** Dropped concepts and dropped relations are counted separately. A window left with no concepts is still a valid record.
   - **Order.** The rule runs on each valid window record after the stage's own `drop_dangling` and `drop_self_relations`.
   - **The list file.** It is `config/m7_stop_list_v1.txt`, frozen. It does not change after any output for `yt-YyXP7yCfOIU` exists; a different list is a new candidate and needs another fresh lecture.
2. **Built and frozen before the run (done 29 Nov 2026).** The function is `apply_stop_list` (with `load_stop_list`) in `backend/src/insightex/extract/stop_list.py`. It is tested on synthetic records only, in `backend/tests/unit/test_extract_stop_list.py`, which covers:
   - each of the 6 words, and case, punctuation and spacing variants;
   - near misses that must be kept: plurals, compounds, substrings, an alias match, and "k" and "tp";
   - a dependent relation dropped and counted while the others are kept;
   - the record staying valid after the drops.

   | File | sha256 |
   |---|---|
   | `backend/src/insightex/extract/stop_list.py` | `daf326368769e307f78fe70fd3c25b03a49682d96a739b45f817912d5b5e92fc` |
   | `config/m7_stop_list_v1.txt` | `8eab04a477e3fabc502387308032c59fad793223d0da08547c66a3454217877d` |

   - **Not in the production stage.** The function is applied offline to Arm A's records, to make Arm B. Production is unchanged.
   - **Frozen for the run.** It is not changed after the baseline output exists. A crash may be fixed under Amendment 12 decision 10, but not the rule.
3. **Where it lives if adopted.** If decision 5 adopts the filter, a new ADR wires the same function and list file into the production stage after `drop_self_relations`. That means a stage version bump, the list file's sha256 in the stage key, and drop counts in the stage records. Until then nothing in production changes.
4. **The single evaluation, on `yt-YyXP7yCfOIU` only.**
   - **Arm A, the baseline.** `check_ollama_frozen.py` prints OK, the hold is released, and the lecture is re-added. The production `extract` stage runs once, on the unchanged production configuration (handoff 6, section 2).
     - This is **the one baseline run that Amendment 12 decision 10 puts first**; decision (e) and M8 reuse it.
     - Until (c)'s adjudication decisions are frozen, it is read only through count-and-cost output (Amendment 10, decision 7).
   - **Arm B, the filtered records.** Arm A's records with `stop_list v1` applied offline, using the function in decision 2. There is no new model call.
   - **Scoring.** Both arms are scored against `gold.json` for concept precision, recall and F1, under the string rule and under adjudication.
     - Adjudication uses one blind sheet pooled over both arms, with no arm shown (ADR-0048 section 4). Because Arm B is a subset of Arm A, the sheet's items are Arm A's string-rule-unmatched concepts.
     - The sheet is committed before it is opened, and its decisions are frozen and tagged before any score is shown.
   - **Reported alongside:**
     - the number of dropped concepts, and how many of them were matched;
     - string-rule F1 against the human ceiling (0.400 on the 10 shared windows, Amendment 3's fairness rule);
     - the relation and importance figures, for decision (e).
5. **The adoption rule, fixed now.** It uses the adjudicated figures.
   - **Definitions:**
     - wins = Arm A's unmatched concepts that Arm B removes (false positives removed);
     - losses = matched gold concepts that Arm A has and Arm B does not (true positives lost).
   - **The filter is adopted only if all three hold:**
     1. wins − losses ≥ 3. This is section 7's net-3 threshold, applied to a filter.
     2. losses ≤ 1. Recall falls by at most one matched concept.
     3. Arm B's micro concept precision is higher than Arm A's, and its micro F1 is not lower.
   - **Anything else keeps the simpler option: no filter.** That covers a tie, a filter that drops nothing, and any case where one of the three conditions fails.
   - **A filter that barely fires ends as a tie.** A filter that drops fewer than 3 unmatched concepts cannot reach wins − losses ≥ 3, so no filter is kept. With only the generic-word rule, this is a likely outcome.
   - The outcome and all counts are recorded in a new ADR either way.
   - The string-rule figures are reported but do not decide. If they disagree in direction with the adjudicated ones, that is recorded as a limitation.
6. **The hold.** `yt-YyXP7yCfOIU` stays held until this ADR and the ADR for decision (e) are both Accepted (Amendment 12 decision 10, step 1). The function in decision 2 is already committed.

## Alternatives considered

- **A short-label rule** (labels under 3 characters after normalisation). Removed at review (Context): it would delete named parameters written as a symbol, and short names belong to decision (d) in M8.
- **A fixed list of example settings and table parts taken from Day 4 and the held-out lecture.** Rejected. The words are specific to those lectures' examples and would almost certainly drop nothing on a new lecture, so the test would decide nothing. Being specific to one lecture is also why they cannot carry over to production.
- **A prompt rule (new frozen prompt version).** Not chosen. Prompt v2 already carries the general-word and example-setting rules, and they did not hold on Gemma. A prompt change costs a second production run on the fresh lecture and adds a validity risk. It would need its own ADR and, under decision 10, its own arm.
- **Dropping confusion-matrix cells.** Rejected. They are specific to one topic and untestable on this lecture, and whether they are wrong at all is open (report limitation 25).
- **Filtering on aliases too.** Rejected. Aliases carry surface forms that M8 uses for merging (ADR-0054 decision 9). Dropping a concept because of an alias would remove real concepts that the speaker named casually.

## Consequences

- **Small sample.** One lecture and 19 gold concepts mean only a large effect can pass. A small real gain or loss cannot be detected, and the result says nothing about quality beyond this lecture.
- **Recall is guarded, precision must rise.** The filter cannot be adopted on precision alone if it costs more than one matched concept.
- **After adoption,** the stage drops the 6 generic words on every lecture, including windows where the guide would allow such a word because the window explains it. That cost is accepted only because the pass rule weighs it on this lecture.
- **What is left untested:**
  - short and abbreviated labels, which go to decision (d) in M8;
  - example settings, example-table parts and finer-grained terms, which stay unfiltered. Their handling, if any, is for M8's canonicalisation or a later fresh-lecture test.
- **The lecture is used up** after Amendment 12's uses (decision 10). No change to this list may be evaluated on it afterwards.

## Evidence

- Read-throughs: `docs/evidence/m7/c1_gemma_readthrough.md` (Day 4, findings 1–2) and `docs/evidence/m7/heldout/readthrough.md` (patterns 1, 3, 4).
- Guide: `docs/labelling/m7_concepts.md` lines 41 (general words), 44 (named parameters) and 53 (full name over acronym).
- Prompt: `config/prompts/m7_extraction_v2.txt` lines 16–17.
- Function and tests: `backend/src/insightex/extract/stop_list.py`, `config/m7_stop_list_v1.txt`, `backend/tests/unit/test_extract_stop_list.py` (hashes in decision 2).
- Post-processing precedent: `drop_dangling` and `drop_self_relations` in `backend/src/insightex/extract/calls.py` (ADR-0048 section 7, ADR-0055).
- Gold: `tools/label_concepts/labels/yt-YyXP7yCfOIU/gold.json` (counts in `docs/evidence/m7/fresh_lecture/labelling.md`).
- Rules of use: ADR-0048 Amendment 12, decisions 5 and 10.

## Outcome (2026-11-29): no filter

This records the outcome of the accepted rule (decision 5); it is not a new decision, and the status stays Accepted. It is recorded here, as ADR-0056 did, rather than in a new ADR as decision 5 and the gate say.

- **Result: no filter.** Arm B dropped 0 concepts and 0 relations, so its records are identical to Arm A's. Correct removals (wins) are 0 and wrong removals (losses) are 0. The net, wins − losses = 0, is below the required 3. This holds whatever the adjudication says: adjudication decides which Arm A concepts are matched, and with nothing removed, neither wins nor losses can change. The production stage stays as it is: the filter is not wired in, and `stop_list.py` stays committed as the tested candidate.
- **Adjudication was not done.** Bilal decided this on 29 Nov 2026, before any score for this lecture was computed or shown. The sheet `tools/label_concepts/labels/yt-YyXP7yCfOIU/adjudication_sheets/c-stop-list-20261129T150347Z.json` (76 entries, seed 20261129, sha256 `8e42f99b…0efe`) stays committed and unadjudicated.
  - **Why:** no adjudication result could change the outcome, and the final configuration already has an adjudicated figure from the held-out lecture (concept F1 0.204, `docs/reports/M7_extraction_report.md`).
  - **It cannot be adjudicated later.** Arm A's string-rule score is computed after this decision, so any later adjudication would be made with the score known and would not be blind.
- **Departure from the accepted rules.** This departs from decision 4 here (both arms are scored under adjudication, and the sheet's decisions are frozen before any score is shown) and from ADR-0048 Amendment 12 decision 10 step 3 (both arms are scored with a blind pooled sheet, decided before any score is shown).
  - **Why it is accepted:** the adjudication's only use in (c) was the pass rule, which is already settled by the counts. Skipping it changes no figure that (c) decides.
  - **What it costs:** this lecture has no adjudicated concept figure. Its Arm A concept score is string rule only and is reported as "string rule, not adjudicated" (`docs/evidence/m7/fresh_lecture/baseline/README.md`).
- **Evidence:** commit `9776ba8` (`docs/evidence/m7/fresh_lecture/baseline/`).
  - The hold was released 2026-11-29T14:54:21Z.
  - Arm A: production stage v2, key `1087b3195fc94410`; 48 of 48 windows ok, 0 failed, 0 retried; 9 dangling relations dropped, 0 self-relations; 79 concepts and 15 relations kept; 410.1 s; VRAM 4,790 MiB above baseline; `extraction.json` sha256 `30214199…313d`.
  - Arm B: `stop_list v1` applied offline, with both recorded hashes checked; 0 concepts and 0 relations dropped; `extraction.json` sha256 `e0e5274b…861f` (only `producer.name` differs).
- **What this says:** on this lecture, the model produced none of the guide's six generic words as a concept label. The rule's effect elsewhere is untested, and the lecture is not used again for (c).

## Gate / revisit when

- Decided once, by decision 5's rule, after the baseline run and frozen adjudication. The outcome goes in a new ADR.
- Revisited only with another fresh lecture under a new amendment, for example a list for example settings or a prompt rule.
