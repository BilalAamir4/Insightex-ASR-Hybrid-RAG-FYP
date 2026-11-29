# ADR-0058: M7 decision (e): relations kept but unevaluated and unused; importance kept, unevaluated until M14

Status: Accepted
Date decided: 2026-11-29
Date recorded: 2026-11-29
Module: M7 (production `extract` stage, ADR-0054); constrains M8, M12, M14 and M15

## Context

Decision (e) is carried forward in handoff 6, section 4: whether the production stage keeps relations and importance. It needs a fresh lecture whose gold has relations and important windows. The options and facts are in `docs/evidence/m7/fresh_lecture/decision_e_options.md` (commit `3137f50`). Bilal chose relation option 2 and keeping importance unevaluated until M14 (29 Nov 2026).

**Relations and important windows in every gold and pre-review file** (counted from the files, 29 Nov 2026):

| Lecture | File | Windows | Relations | Important windows |
|---|---|---|---|---|
| Day 4 | `bilal_pre_review.json` (v1) | 20 | 6 | 0 |
| Day 4 | `fatima.json` | 10 | 1 | 0 |
| Day 4 | `gold.json` (v1, after Amendment 4) | 20 | 1 | 0 |
| Day 4 | `gold_v2.json` | 20 | 0 | 0 |
| Day 4 | `gold_v2_1.json` (in use) | 20 | 0 | 0 |
| Held-out | `bilal_pre_review.json` | 40 | 0 | 1 |
| Held-out | `fatima.json` | 10 | 0 | 0 |
| Held-out | `gold.json` | 40 | 0 | 1 |
| Fresh | `bilal_pre_review.json` | 48 | 0 | 2 |
| Fresh | `fatima.json` | 10 | 0 | 1 |
| Fresh | `gold.json` | 48 | 0 | 2 |

**Model output (final configuration, Gemma 4 E4B):**
- **Day 4:** 5 relations, all judged wrong in the read-through; no window flagged important.
- **Held-out:** 24 relations in 15 windows (plus 1 dropped as dangling), read as invented, reversed or of the wrong kind. 9 windows flagged important against 1 in gold.

**Decision 5's minimums are not met.** The merged fresh gold has 0 relations (minimum 10) and 2 important windows (minimum 3), so Amendment 12 decision 5 leaves both parts of (e) undecidable by measurement on this lecture. Across the 108 gold windows in use there is no human relation and there are 3 important windows. Under the guide's current rule (stated or clearly implied inside one window), labellers recorded no relation on two lectures.

### Relation validity rules that can still fail a window

The stage drops and counts two kinds of bad relation:
- dangling, where an end is not a concept label of the window (`drop_dangling`, ADR-0048 section 7);
- self-pointing, where head equals tail (`drop_self_relations`, ADR-0055).

Every other relation rule in `check_labels` (`backend/src/insightex/extract/extraction_schema.py`) is still a window error. The window is retried once with the error, then `failed`, and it loses all its concepts:

| Rule (window error, not dropped) | Can the JSON Schema `format` prevent it? |
|---|---|
| `relations` is not a list | Yes (the format requires an array) |
| More than `LIST_MAX` (10) relations left after the drops | Yes (`maxItems` 10 in the format) |
| A relation item is not an object, or has extra keys | Yes (`additionalProperties: false` and required keys in the format). A missing head or tail is dropped as dangling, not failed. |
| `type` not one of the four relation types | Yes (an `enum` in the format) |
| **A duplicate relation:** the same head, type and tail twice, or a `contrasts_with` pair entered both ways | **No.** The format cannot express it. |

**Counts.** The two committed runs had no window error of any kind, so each rule above failed 0 windows in both:

| Run | Windows | Retried | Failed | Dangling relations dropped | Self-relations |
|---|---|---|---|---|---|
| Day 4, stage v2 (`day4_stage_v2_compare.json`, key `a92d9cabba3b68fe`) | 23 | 0 | 0 | 1 | 0 (dropped and counted) |
| Held-out final run (`docs/evidence/m7/yt-5vqk6HnITko/heldout/final/run.json`, harness) | 40 | 0 | 0 | 1 | 0 (a window error in the harness; none occurred) |

These rules are left unchanged, and the cost is accepted. Relations that nothing uses can still cost a whole window's concepts through a retry, and through a `failed` window if the retry is also invalid. The only rule the format cannot prevent is the duplicate relation. It has not occurred in 63 windows, which does not show it cannot occur.

## Decision

1. **Relations: option 2, kept but unevaluated and unused.**
   - The production stage keeps producing relations exactly as now:
     - prompt v2;
     - schema v1;
     - the dangling and self-relation drops, and every validity rule above.

     There is no prompt change, no stage version change and no stage key change.
   - **Relations are marked unevaluated.**
     - **In the docs:** this ADR, the `extract` stage section of `CLAUDE.md` and `docs/BUILD_ORDER.md` (M8, M12, M15), and `backend/src/insightex/extract/README.md`. Each says that model relations are unevaluated and must not be used.
     - **In the extraction output:** the records stay byte-identical, with no version bump (decided at review, 29 Nov 2026). The marking is carried by this ADR and the stage version that produced them (stage v2, `producer` "extract stage v2"). Any consumer reads stage-v2 relations as unevaluated.
   - **M8, F5, F9 and F10 must not use model relations** until a later evaluation passes (decision 4):
     - M8 builds graph edges by its own method, decided and evaluated in M8's ADR. Model relations are not used as edges, as merge evidence, or in the duplicate-node rate.
     - **M8 requirement:** the graph builder ignores model relations unless a config switch is turned on. The switch lives in `config/default.yaml`, read through the typed settings, and is off by default. Turning it on needs a later ADR with a passing evaluation (decision 4). The switch is built in M8.
     - F5 (graph↔timestamp navigation) and F9 (the concept-map viewer) show no model-relation edges.
     - F10 (the prerequisite gap check) does not use model `prerequisite_of` relations.
   - **Measured, reported, not decided.** ADR-0057's baseline run still reports relation counts and the dangling and self-relation drops. Relation P/R/F1 against the fresh gold is not computed as a decision figure, because the gold has none. It is recorded as "n/a, gold has 0 relations".
2. **Importance: kept in the stage, unevaluated until M14.**
   - The stage keeps writing `important` and `cue` (schema v1, prompt v2) unchanged.
   - It stays unevaluated until M14's importance-flag review tool (F12) produces the F4 precision/recall labels (`docs/BUILD_ORDER.md` Phase 3; `docs/features/README.md` F12). F4 is evaluated in M17's full evaluation run.
   - **The flag is not shown to users in any UI before then:** no badge, no filter, no highlight and no "important" list, for students or teachers.
   - M14's review tool is the first place a person sees model flags, as a reviewer. How its labels are kept from simply following the model's flags is decided in M14's ADR.
   - ADR-0057's baseline run reports importance P/R against the fresh gold (2 gold windows) as information only (decision 5).
3. **`is_recap`** stays as it is: produced, not labelled, not evaluated, not shown (F20, Exploratory).
4. **What would reopen this.**
   - **Relations:** a later evaluation of model relations against a human gold made under a guide rule that does produce relations. That needs a guide change or a new relation-labelling pass under its own amendment, on a lecture whose model output has not been seen, with enough relations to meet a support minimum fixed beforehand. Only that evaluation's pass, in a new ADR, lets M8, F5, F9 or F10 use model relations.
   - **Importance:** M14's F4 labels.
   - **Separately:** a window lost to a relation-only validity error in any production run. That would be evidence for dropping and counting that rule too, under its own ADR, as ADR-0055 did for self-relations.

## Alternatives considered

- **Option 1: drop relations from per-window extraction; M8 builds edges at lecture level.** Not chosen. It is a prompt change, so a new frozen prompt version. It could move concept quality, which is untested, and testing it needs another fresh lecture (Amendment 12 decision 10).
- **Option 3: change the guide's relation rule and relabel.** Not chosen now. It needs a guide change (the first since 17 Oct 2026), a relabel under its own amendment, a new agreement figure and an unseen lecture. It stays open as the way back (decision 4).
- **Dropping importance from the stage.** Not chosen. M14 will produce F4 labels, and F4 is defined as a tag on the extraction pass (`docs/features/README.md`). Removing the field would change the prompt and the schema for no measured gain.
- **Showing the importance flag before M14.** Rejected. The only read-through evidence is over-flagging (9 against 1 on the held-out lecture), with cues that copy the transcript.

## Consequences

- **The graph starts without model edges.** M8's own edge method has to carry F5, F9 and F10, and their evidence depends on that method's evaluation.
- **No change to production cost or behaviour.** The same prompt, records and stage key mean every measurement already made stays valid. Relations keep costing output tokens, and the validity rules above, for data nothing uses.
- **F4 has no user-facing effect until M14.** Thesis claims about importance wait for M17.
- **Docs to update:** `CLAUDE.md`, `docs/BUILD_ORDER.md` (M8, M12, M14, M15 notes) and `backend/src/insightex/extract/README.md`. No code changes in M7; the M8 switch is built in M8.

## Evidence

- `docs/evidence/m7/fresh_lecture/decision_e_options.md`; `docs/evidence/m7/fresh_lecture/labelling.md`; `docs/evidence/m7/fresh_lecture/agreement.md`.
- Gold and pre-review files under `tools/label_concepts/labels/` (counts above).
- `docs/evidence/m7/c1_gemma_readthrough.md` (finding 8); `docs/evidence/m7/heldout/readthrough.md` (patterns 5 and 6).
- `docs/evidence/m7/session3/day4_stage_v2_compare.json`; `docs/evidence/m7/yt-5vqk6HnITko/heldout/final/run.json` and `calls.jsonl` (40 calls, all attempt 1, no errors).
- Validity rules: `check_labels` in `backend/src/insightex/extract/extraction_schema.py`; `drop_dangling` and `drop_self_relations` in `backend/src/insightex/extract/calls.py`; format in `backend/src/insightex/extract/prompts.py`.
- ADR-0048 Amendment 12, decisions 5 and 10.
- **Fresh lecture baseline (added 29 Nov 2026, commit `9776ba8`):** the production stage (v2, key `1087b3195fc94410`) produced 15 relations on `yt-YyXP7yCfOIU`, after dropping 9 dangling ones, and 0 self-relations. The gold has 0 relations. 48 of 48 windows were valid with no retry, so no window was lost to a relation validity rule. Importance: the model flagged 4 windows, the gold has 2, and both are among the 4; this is information only (`docs/evidence/m7/fresh_lecture/baseline/README.md`).

## Gate / revisit when

- **Marking in the output, decided at review (29 Nov 2026): records unchanged.** The alternative, a stage version bump adding a `relations_evaluated: false` field, was rejected. It would re-key the stage, so the ADR-0057 baseline would run on a new stage version, and the v2-identity evidence would no longer describe production.
- Accepted after ADR-0057 and before the hold on `yt-YyXP7yCfOIU` is released (Amendment 12 decision 10, step 1).
- Reopen on decision 4's triggers.
