# ADR-0057: M7 decision (c): a post-processing stop list for generic words and unclear tokens, tested once on the fresh lecture

Status: Proposed
Date decided: not decided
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

| Kind | Examples seen (lecture, window) | Can a fixed post-processing rule catch it on a new lecture? |
|---|---|---|
| **Generic words** | "model": Day 4 windows 9, 12, 17, 18 and held-out window 32. "machine learning model": Day 4 window 8. | **Yes.** The guide itself names the general words (`m7_concepts.md` line 41: data, model, code, server, machine learning). They are not tied to one lecture's topic. |
| **Unclear tokens and bare abbreviations** | "tp" and "ff" (held-out window 36), "y" (held-out window 2) | **Yes, by form.** A label whose matching form (ADR-0048 `normalise`) has fewer than 3 characters. This also breaks the guide's full-name rule ("Prefer the full name over an acronym", line 53). |
| **Example settings** | "recommendation engine", "email spam classifier" (Day 4); "spam", "spam classification", "logistic regression", "binary classification problem statement" (held-out) | **No.** These words are specific to each lecture's example. A list built from Day 4 and the held-out lecture names spam filters and recommenders, which a k-means lecture is unlikely to use. Testing that list would test nothing. Recognising a new lecture's example setting needs a judgement about the window's meaning, which a fixed rule cannot make. |
| **Example-table parts** | "feature", "output feature", "predicted feature", "y" (held-out window 2); "predicted", "actual", "correct prediction", "wrong prediction" (held-out window 5) | **No, except the short-token case.** These are ordinary words that are real concepts in other windows ("feature" is a textbook term). Only "y" is caught, by the short-label rule. |

**Confusion-matrix cells** (held-out pattern 1, 33 of 103 concepts) are not included either. They are specific to one topic. Report limitation 25 leaves open whether they are wrong or only finer than the gold. A k-means lecture has none to test.

**Why post-processing and not a prompt change.** Prompt v2 already tells the model to leave out general words and the example's setting (Day 4 finding 2: "it did not hold"). A prompt change would need a new frozen prompt version, a second production run on the fresh lecture, and its own validity check. For the two kinds a fixed rule can catch, post-processing is deterministic, needs no new call, and is exactly Amendment 12's Arm B ("the stop list applied to it, post-processing, no new call"). For the two kinds it cannot catch, the reason is given in the table above. They are left out of this ADR, not turned into a prompt change.

**Exposure.** The candidates below are fixed from the two read-throughs and the guide only. Claude Code drafted this ADR having seen the fresh gold's counts (concepts, windows, relations, important windows and the distinct-label count), but no fresh gold label, no window text and no model output. Bilal labelled the gold and knows its labels; the list was fixed without reference to them.

## Decision

1. **The candidate.** One post-processing rule, `stop_list v1`, applied to each valid window record after `drop_dangling` and `drop_self_relations`:
   - **(G) Generic words.** Drop a concept whose label's matching form (`extraction_schema.normalise`) equals the matching form of one of these 6 labels: `data`, `model`, `code`, `server`, `machine learning`, `machine learning model`.
     - The first five are the guide's line 41 list; the sixth is Day 4 finding 2.
     - Only the label is checked, not the aliases.
   - **(U) Short labels.** Drop a concept whose label's matching form has fewer than 3 characters.
   - **Relations.** After the drops, run `drop_dangling` again, so any relation with a dropped end is removed.
   - **Counts.** Each dropped item is counted, as `dropped_stop_list_concepts` (by rule, G or U) and `dropped_stop_list_relations`. A window left with no concepts is still a valid record.
   - **Fixed now.** The list and the length bound are fixed here and do not change after any output for `yt-YyXP7yCfOIU` exists. A different list is a new candidate and needs another fresh lecture.
2. **Where it lives if adopted.** The rule runs inside the production stage. Its configuration goes in `config/default.yaml` under `extract.stage.stop_list`:
   - `enabled`;
   - `labels` (the 6 labels above);
   - `min_label_chars` (3, a count of characters in the matching form).

   It is part of the stage key, and enabling it bumps the stage version to 3. The harness keeps the M7 rules. Until adoption, `enabled` is false and production is unchanged.
3. **Built and frozen before the run.** The function is written as a pure function in `insightex.extract` and tested on synthetic fixtures only.
   - It is committed, and its commit and the sha256 of the file are recorded in the evidence, before the hold is released.
   - The same function produces Arm B for the evaluation and would run in the stage after adoption.
   - It is not changed after the baseline output exists. A crash may be fixed under Amendment 12 decision 10, but not the rule.
4. **The single evaluation, on `yt-YyXP7yCfOIU` only.**
   - **Arm A, the baseline.** `check_ollama_frozen.py` prints OK, the hold is released, and the lecture is re-added. The production `extract` stage runs once on the unchanged production configuration (handoff 6, section 2; stop list disabled).
     - This is **the one baseline run that Amendment 12 decision 10 puts first**; decision (e) and M8 reuse it.
     - Until (c)'s adjudication decisions are frozen, it is read only through count-and-cost output (Amendment 10, decision 7).
   - **Arm B, the filtered records.** The same records with `stop_list v1` applied offline. There is no new model call.
   - **Scoring.** Both arms are scored against `gold.json` for concept precision, recall and F1, under the string rule and under adjudication.
     - Adjudication uses one blind sheet pooled over both arms, with no arm shown (ADR-0048 section 4). Because Arm B is a subset of Arm A, the sheet's items are Arm A's string-rule-unmatched concepts.
     - The sheet is committed before it is opened, and its decisions are frozen and tagged before any score is shown.
   - **Reported alongside:**
     - the per-rule counts (G and U), and how many dropped concepts were matched;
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
   - **Anything else keeps the simpler option: no filter.** That covers a tie, a filter that drops nothing, and any case where one of the three conditions fails. The outcome and all counts are recorded in a new ADR either way.
   - The string-rule figures are reported but do not decide. If they disagree in direction with the adjudicated ones, that is recorded as a limitation.
6. **The hold.** `yt-YyXP7yCfOIU` stays held until this ADR and the ADR for decision (e) are both Accepted and the function in decision 3 is committed (Amendment 12 decision 10, step 1).

## Alternatives considered

- **A fixed list of example settings and table parts taken from Day 4 and the held-out lecture.** Rejected. The words are specific to those lectures' examples and would almost certainly drop nothing on a k-means lecture, so the test would decide nothing. Being specific to one lecture is also why they cannot carry over to production.
- **A prompt rule (new frozen prompt version).** Not chosen here. Prompt v2 already carries the general-word and example-setting rules, and they did not hold on Gemma. A prompt change costs a second production run on the fresh lecture and adds a validity risk. It would need its own ADR and, under decision 10, its own arm.
- **Dropping confusion-matrix cells.** Rejected for this ADR. They are specific to one topic and untestable on this lecture, and whether they are wrong at all is open (report limitation 25).
- **Filtering on aliases too.** Rejected. Aliases carry surface forms that M8 uses for merging (ADR-0054 decision 9). Dropping a concept because of an alias would remove real concepts that the speaker named casually.

## Consequences

- **Small sample.** One lecture and 19 gold concepts mean only a large effect can pass. A filter that removes a handful of false positives and no true positive passes. A small real gain or loss cannot be detected, and the result says nothing about quality beyond this lecture.
- **Recall is guarded, precision must rise.** The filter cannot be adopted on precision alone if it costs more than one matched concept.
- **After adoption,** the stage drops generic and short labels on every lecture, including windows where the guide would allow such a word because the window explains it. That cost is accepted only because the pass rule weighs it on this lecture.
- **What is left untested:** example settings, example-table parts and finer-grained terms stay unfiltered. Their handling, if any, is for M8's canonicalisation or a later fresh-lecture test.
- **The lecture is used up** after Amendment 12's uses (decision 10). No change to this list may be evaluated on it afterwards.

## Evidence

- Read-throughs: `docs/evidence/m7/c1_gemma_readthrough.md` (Day 4, findings 1–2) and `docs/evidence/m7/heldout/readthrough.md` (patterns 1, 3, 4).
- Guide: `docs/labelling/m7_concepts.md` lines 41 (general words) and 53 (full name over acronym).
- Matching form: `backend/src/insightex/extract/extraction_schema.py` `normalise`.
- Post-processing precedent: `drop_dangling` and `drop_self_relations` in `backend/src/insightex/extract/calls.py` (ADR-0048 section 7, ADR-0055).
- Gold: `tools/label_concepts/labels/yt-YyXP7yCfOIU/gold.json` (counts in `docs/evidence/m7/fresh_lecture/labelling.md`).
- Rules of use: ADR-0048 Amendment 12, decisions 5 and 10.

## Gate / revisit when

- Accepted before the hold is released, together with the ADR for decision (e).
- Decided once, by decision 5's rule, after the baseline run and frozen adjudication. The outcome goes in a new ADR.
- Revisited only with another fresh lecture under a new amendment, for example a list for example settings or a prompt rule.
