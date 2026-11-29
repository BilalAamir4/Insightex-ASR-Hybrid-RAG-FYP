# Decision (e): relations and importance, options note (not an ADR)

Written 29 Nov 2026 as input to the ADR for decision (e), which Bilal decides. The note makes no recommendation. It uses no output from `yt-YyXP7yCfOIU`, because none exists yet.

## Facts

### Relations and important windows in every gold and pre-review file

| Lecture | File | Windows | Relations | Important windows |
|---|---|---|---|---|
| Day 4 | `bilal_pre_review.json` (v1) | 20 | 6 | 0 |
| Day 4 | `fatima.json` | 10 | 1 | 0 |
| Day 4 | `gold.json` (v1, after Amendment 4) | 20 | 1 | 0 |
| Day 4 | `gold_v2.json` | 20 | 0 | 0 |
| Day 4 | `gold_v2_1.json` (the gold in use) | 20 | 0 | 0 |
| Held-out | `bilal_pre_review.json` | 40 | 0 | 1 |
| Held-out | `fatima.json` | 10 | 0 | 0 |
| Held-out | `gold.json` | 40 | 0 | 1 |
| Fresh | `bilal_pre_review.json` | 48 | 0 | 2 |
| Fresh | `fatima.json` | 10 | 0 | 1 |
| Fresh | `gold.json` | 48 | 0 | 2 |

The counts were computed from the files on 29 Nov 2026. The files are under `tools/label_concepts/labels/<lecture>/`.

### What the model produced (final configuration, Gemma 4 E4B)

- **Day 4:** 5 relations, all judged wrong in the read-through (`c1_gemma_readthrough.md`, finding 8). No window flagged important.
- **Held-out:** 24 relations in 15 windows, plus 1 more dropped as dangling. They were read as invented, reversed or of the wrong kind, with a few plausible readings the gold does not record (`heldout/readthrough.md`, pattern 5). 9 windows flagged important against 1 in gold; 7 of the 8 extra flags rest on an emphasis word (pattern 6).

### Decision 5's minimums are not met

ADR-0048 Amendment 12, decision 5, asks the merged fresh gold for at least 10 relations and at least 3 important windows. It has 0 and 2. So relation P/R/F1 and importance P/R on this lecture are reported but cannot decide either part of (e).

No human-labelled relation exists in any gold in use. Day 4's v1 relations were dropped in the v2 relabel (Amendment 5), with relations to be evaluated on the held-out lecture, whose gold then had none. Across 108 gold windows there are 3 important windows.

## Relations: three options

What each option touches:
- **M8:** the graph build (exit: duplicate-node rate on 2 lectures, graph JSON passes schema checks).
- **F5:** graph↔timestamp navigation (M12).
- **F9:** the concept-map viewer (M12).
- **F10:** the within-lecture prerequisite gap check (M15).
- **Stage validity rules:** schema v1 requires `relations` in every window record. Dangling relations are dropped and counted (ADR-0048 section 7), and self-relations are dropped and counted (ADR-0055).

### (1) Drop relations from per-window extraction; M8 builds edges at lecture level

- **M8:** M8 owns all edges and builds them across windows, for example from co-occurrence, order of first explanation, or an LLM call per concept pair. Each such method needs its own design and evaluation in M8's ADR. M8 gets no per-window relation input.
- **F5, F9:** these work off M8's edges. The graph has only edges M8 can justify; until M8 adds them, it has nodes and timestamps but no edges.
- **F10:** needs `prerequisite_of` edges. These would come from M8's lecture-level method, so F10's evidence depends on that method being evaluated.
- **Stage:**
  - The prompt changes (relation instructions and examples removed), so this is a new frozen prompt version.
  - The schema keeps `relations` required, written as an empty list, so schema v1 still holds. Alternatively, a schema v2 makes it optional, with the copy in `tools/label_concepts` updated too.
  - The dangling and self-relation rules no longer fire.
  - A prompt change counts as a change to concept extraction too. Whether concept quality moves is untested, and testing it would need another fresh lecture (Amendment 12 decision 10).
- **Cost:** shorter outputs per call, which is a cost gain. Whether quality is unchanged is not verified.

### (2) Keep per-window relations, marked unevaluated, excluded from graph features until tested

- **M8:** stores the relations on the graph as a separate, flagged edge class (for example `unevaluated`). They are not used for merging nodes or for the duplicate-node rate.
- **F5, F9:** do not draw these edges, or draw them only behind a developer flag, until a test passes. F9 shows nodes only.
- **F10:** cannot use them. It is blocked until relations are evaluated on a gold that has them, or it uses another source.
- **Stage:** no change. Prompt v2, schema v1 and the dangling and self-relation rules stay as they are, and the extraction and cost already measured stay valid.
- **What remains open:** relations are never evaluated unless a later lecture's gold has enough of them. The guide's current rule (stated or clearly implied within one window) produced 0 gold relations on two lectures, so that may not happen.

### (3) Change the guide's relation rule and relabel

- **The change:** a new guide version with a wider rule, for example relations implied across the explanation, or a lecture-level relation pass.
- **Evidence it needs:**
  - **Relabelling:** gold is relabelled under the new rule. Under Amendment 5's precedent, a relabel is its own amendment, with its own logging, and gold v1 is unchanged.
  - **Agreement:** a new inter-annotator figure, because the old figures were measured under the old rule.
  - **A fresh lecture:** to keep relation figures unbiased, the relabel must be done on a lecture whose model output has not been seen. Day 4 and the held-out output have been read, and the fresh lecture's will have been after its baseline run. So this means a fresh lecture labelled under the new rule, or this lecture relabelled before its hold is released.
- **M8, F5, F9, F10:** these get evaluated relations if the new gold reaches decision 5's minimum. F10 would then rest on evidence.
- **Stage:** if the model's instructions are aligned with the new rule, it is a new frozen prompt version; if not, there is no change.
- **Schedule:** a guide change, relabel and agreement on top of M8. The guide is frozen (`m7_concepts.md` status line), so this is the first change since 17 Oct 2026.

## Importance

- **M14 produces the F4 P/R labels: confirmed.** `docs/BUILD_ORDER.md` Phase 3 says: "M14: F12 importance-flag review tool (it also produces the F4 precision/recall labels)". `docs/features/README.md` says F12 "also supplies labelled data for F4 precision/recall". F4 is defined as "a classification tag on the Ollama concept-extraction pass … not a standalone stage" (module M7). M17 lists "F4 flag P/R" in the full evaluation run.
- **Importance can stay in the stage unevaluated until M14.** Nothing in the build order requires F4 P/R before M14 or M17. The stage already writes `important` and `cue`, both required in schema v1, at no extra call cost. Leaving them unchanged keeps the prompt, the schema and the measured configuration as they are.
- **What carries over from the held-out read-through:** the model over-flags (9 windows against 1), mostly on emphasis words, and some cues copy the transcript against the guide's cue rule. These are recorded facts, not a measured P/R. Any user-facing F4 flag shown before M14 would rest on them.
- **Not settled here:** whether the flag is shown to users before M14 evaluates it, and how M14's review labels are protected from the model's own flags. M14's tool would show model flags to the reviewer, unlike the blind gold.
- **`is_recap`:** the stage produces it (the prompt's output format requires it), but it is not labelled or evaluated (F20, Exploratory). No gold for it exists.
