# M8 report: concept canonicalisation and the lecture graph

**Status: approved by Bilal (20 Dec 2026).** M8 is closed. M9 planning starts from `docs/evidence/m8/Insightex_M8_handoff_3.md`. Rules: ADR-0059 (decisions 1–10, Amendments 1–5, dated notes); the measured numbers are in its Outcome section. This report adds no new measurement.

M8's exit criterion (`docs/BUILD_ORDER.md`): the duplicate-node rate measured on 2 lectures, and the graph JSON passes schema checks. Both are met. The rate was measured on Day 4 and the fresh lecture as tuning data (Session 4), and once on the test lecture L2 after the freeze (Session 5). The graphs of Day 4 and L2 pass the decision 10 checks.

## 1. Summary

| | L2 (`yt-HxdUBaCnBdE`, test, measured once) |
|---|---|
| Frozen canonicaliser | arm B (rules, then BGE-M3 on CPU, complete linkage), τ 0.95; config sha256 `ec05249e…e64e` |
| Items / reference clusters / nodes | 50 / 42 / 49 |
| Duplicates, D | 7, **D 0.143** |
| Wrong merges, W | 0, **W 0.000** |
| Gate (W ≤ 0.05) | **passed** |
| Agreement between groupers | pairwise F1 **0.714** (same-cluster pairs: Bilal 14, Fatima 14, in both 10) |

- **On L2, the embedding step made no merges.** 50 items became 49 nodes through arm A's key rules alone, and BGE-M3 at τ 0.95 merged nothing further. **On the test lecture, arm B gave exactly arm A's output, so B's added value over A is not demonstrated there.** On the tuning data its advantage was one duplicate on the fresh lecture (section 4).
- The graph stage runs in every ingest pipeline after `extract`, on the CPU, with no GPU lease (L2: encoding 5.2 s, stage 6.8 s).

## 2. What M8 does

The M7 extraction stage writes, for every 30 s window, the concept names the model found there, exactly as it wrote them. The same idea often appears under several names: "PCA", "principal component analysis", "Principal Components", or a plural, a different case or a different script. M8 turns these names into a per-lecture graph:

- **Items:** each distinct name in one lecture's extraction is an item (after Unicode NFC and trimming). Two identical names always count as one item.
- **Canonicalisation:** items that name the same idea are merged into one **concept node**. A node gets one label (one of its raw names, Latin script preferred, with a short label replaced by a long form whose initials match) and the other names as aliases.
- **Graph:** a bipartite graph of concept nodes and window nodes, with a `mentioned_in` edge from a concept to every window where one of its names appears. There are no concept-to-concept edges.

Two errors are possible, and M8 measures both against a hand clustering of the items (the reference, made by a person following `docs/labelling/m8_duplicate_clusters.md`):

- **A duplicate:** one idea split over several nodes, so the same concept appears twice in the graph. Duplicate count = Σ over reference clusters of (nodes holding that cluster's items − 1); **D** = duplicates / nodes.
- **A wrong merge:** two different ideas forced into one node, so a question about one would lead to the other's timestamps. Wrong-merge count = Σ over nodes of (reference clusters inside the node − 1); **W** = wrong merges / nodes.

A wrong merge is the worse error, so the gate is on W: an arm is admissible only if **W ≤ 0.05 on every lecture**, never pooled. Among admissible arms the lowest summed duplicate count wins, and arms within 1 duplicate of each other tie, with the tie going to the simpler arm (A, then B, then C).

The arms compared:
- **Arm 0 (identity, reference only):** one node per item.
- **Arm A (rules):** merge items whose normalised keys are equal (case, punctuation, hyphens, a leading article, a final plural), or whose key equals a model alias recorded on another item.
- **Arm B:** arm A, then BGE-M3 embeddings of the keys (CPU fp32), complete-linkage clustering at cosine τ.
- **Arm C:** arm A, then candidate pairs (cosine ≥ τ_low, or initials pairs), each confirmed by Gemma 4 E4B with a frozen prompt, then complete linkage over confirmed pairs.

## 3. Procedure

The order was fixed in ADR-0059 (decision 5; Amendment 1 point 4; Amendment 2) before any arm output existed, so that no reference was made by someone who had seen what an arm did on that lecture.

1. **References for the tuning lectures frozen before any arm output.** Day 4 (Bilal; tag `m8-day4-clusters-frozen`, 17 items, 16 clusters) and the fresh lecture `yt-YyXP7yCfOIU` (Bilal; tag `m8-fresh-clusters-frozen`, 45 items, 36 clusters). `insightex graph-eval` refuses a lecture until its reference tag exists.
2. **Tuning on Day 4 + fresh (Session 4, 15 Dec 2026).** All arms over their τ / τ_low grids, scored per lecture (section 4). Bilal chose arm B, τ 0.95.
3. **L2 chosen and extracted before the freeze** (Amendment 5): `yt-HxdUBaCnBdE`, codebasics Hindi, PCA, 29.3 min. Ingested with the extraction held, then extracted on 16 Dec 2026 by the unchanged production stage (key `1fe5b694b23b1c52`, 58 of 59 windows valid, 81 concept records). Counts only: nobody read its labels.
4. **Freeze (16 Dec 2026).** Arm B τ 0.95 written to `graph.canonicaliser`, its hash pinned in `graph.frozen_config_sha256`, commit tagged `m8-canonicaliser-frozen` (`8e54e6d`). A guard (`graph.stage.hold_until_tag`) kept the graph stage off L2 until its references were frozen.
5. **L2 references frozen.** Items exported after the freeze (50 items). Bilal (reference) and Fatima (second grouper, blind) each clustered them; both files frozen on 16 Dec 2026 and tagged `m8-l2-clusters-frozen` (`d9b9cc1`). Fatima saw no arm output on any lecture and not Bilal's clustering.
6. **L2 measured once (Session 5, 20 Dec 2026).** One re-add ran the graph stage once; the graph was scored once against Bilal's reference. The scoring script was first cross-checked on Day 4, where it reproduced the published graph and Session 4's arm B τ 0.950 nodes exactly. L2 is now used up for M8.

## 4. Tuning comparison (Session 4, Day 4 + fresh; tuning data)

These figures are tuned on the same data they are reported on.

| Config | Day 4 \|N\| | dup | D | wm | W | Fresh \|N\| | dup | D | wm | W | Summed dup | Admissible |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| arm 0 (identity) | 17 | 1 | 0.059 | 0 | 0.000 | 45 | 9 | 0.200 | 0 | 0.000 | 10 | (reference only) |
| arm A | 16 | 0 | 0.000 | 0 | 0.000 | 42 | 8 | 0.190 | 2 | 0.048 | 8 | yes |
| arm B, τ 0.700 | 10 | 0 | 0.000 | 6 | 0.600 | 30 | 1 | 0.033 | 7 | 0.233 | 1 | no |
| arm B, τ 0.725 | 11 | 0 | 0.000 | 5 | 0.455 | 30 | 1 | 0.033 | 7 | 0.233 | 1 | no |
| arm B, τ 0.750 | 11 | 0 | 0.000 | 5 | 0.455 | 31 | 2 | 0.065 | 7 | 0.226 | 2 | no |
| arm B, τ 0.775 | 14 | 0 | 0.000 | 2 | 0.143 | 32 | 4 | 0.125 | 8 | 0.250 | 4 | no |
| arm B, τ 0.800–0.850 | 15 | 0 | 0.000 | 1 | 0.067 | 34–37 | 5 | 0.135–0.147 | 4–7 | 0.108–0.206 | 5 | no |
| arm B, τ 0.875–0.900 | 16 | 0 | 0.000 | 0 | 0.000 | 40 | 7 | 0.175 | 3 | 0.075 | 7 | no |
| **arm B, τ 0.925–0.950** | 16 | 0 | 0.000 | 0 | 0.000 | 41 | 7 | 0.171 | 2 | 0.049 | 7 | yes |
| arm C, τ_low 0.600–0.675 | 15 | 0 | 0.000 | 1 | 0.067 | 37 | 3 | 0.081 | 2 | 0.054 | 3 | no |
| arm C, τ_low 0.700–0.725 | 16 | 0 | 0.000 | 0 | 0.000 | 37 | 3 | 0.081 | 2 | 0.054 | 3 | no |
| arm C, τ_low 0.750–0.800 | 16 | 0 | 0.000 | 0 | 0.000 | 38 | 4 | 0.105 | 2 | 0.053 | 4 | no |
| arm C, τ_low 0.825–0.850 | 16 | 0 | 0.000 | 0 | 0.000 | 40 | 6 | 0.150 | 2 | 0.050 | 6 | yes |

(Ranges group grid values with equal Day 4 counts and equal summed duplicates; dup = duplicates, wm = wrong merges.)

- **Within each arm:** equal summed duplicates go to the highest threshold, which gives arm B τ 0.950 and arm C τ_low 0.850. Both are the top of their grids.
- **Every lower threshold failed the gate on the fresh lecture** (arm B τ ≤ 0.900: W 0.075 to 0.250; arm C τ_low ≤ 0.800: W 0.053 to 0.054). Lower thresholds removed duplicates but added wrong merges.
- **Fresh wrong merges:** the 2 wrong merges of every admissible arm come from arm A's key rules, and B and C inherit them. B adds 1 correct merge on fresh and C adds 2.
- **The tie-reading decision (made by Bilal on 15 Dec 2026, after seeing these results).** Summed duplicates of the admissible arms were A 8, B 7, C 6. The tie rule (differences of 1 or less tie; the simpler arm wins) did not say how to handle a chain: C ties B, B ties A, but C does not tie A. Three readings were possible:
  1. ties are judged against the lowest count: the arms within 1 of the best (6) are B and C, and the simpler is B → **B (chosen)**;
  2. ties applied as a chain (C to B, then B to A) → A;
  3. only the lowest count wins outright → C.

  Reading 1 was chosen because it keeps the rule's purpose: only arms within 1 of the best count can win, and among those the simpler wins. **Because the reading was chosen after the results were known, the arm choice is not a pre-registered outcome.** No rule was changed.
- **Cost on the tuning lectures:** arm B encoding 13.4 s (Day 4) and 5.9 s (fresh) on the CPU; arm C 296 s and 284 s, with the GPU lease (one model reload per call).

## 5. Test result on L2 (measured once)

| Lecture | Items | Reference clusters | \|N\| | Duplicates | D | Wrong merges | W | W ≤ 0.05 |
|---|---|---|---|---|---|---|---|---|
| L2 (`yt-HxdUBaCnBdE`) | 50 | 42 | 49 | 7 | **0.143** | 0 | **0.000** | **yes** |

- **The gate passed.** No node holds two of the reference's ideas. The risk recorded at the arm choice, that arm A's rules alone would push W over 0.05 on L2, did not happen.
- **Duplicates:** with no wrong merge, the duplicates are simply the surplus of nodes over reference clusters (49 − 42 = 7). Seven of the 49 nodes repeat an idea that has another node. The ADR sets no bar on D; it is reported as measured.
- **What merged:** arm A's rules made the only merge (50 → 49). **The embedding step at τ 0.95 merged nothing on L2, so arm B gave exactly arm A's output.** B's advantage over A on the tuning data was 1 duplicate on the fresh lecture, which decision 3 itself counts as a tie. Its added value over A is therefore **not demonstrated on the test lecture**. No other arm or threshold was run on L2, and none may be now, so whether a lower τ would have caught L2's duplicates without a wrong merge is unknown.
- **The graph:** 59 window nodes, 49 concepts, 81 `mentioned_in` edges; 0 non-Latin labels, 0 dropped aliases; 15 model relations seen, 0 used (switch off); 1 failed extraction window. Decision 10 checks: 0 errors. Graph key `792d544bc832b2f8`, `graph.json` sha256 `4a2fc061…c5d7be`.
- **Agreement between groupers** (Amendment 4: an agreement figure only, never part of the reference): Bilal 42 clusters, Fatima 40. Same-cluster pairs: Bilal 14, Fatima 14, in both 10, so pairwise precision = recall = F1 = **0.714**. The two people agree on most merges but not all, which bounds how precisely D can be read: a few of the 7 duplicates may be pairs another grouper would keep apart, and the reverse.

## 6. Limitations

1. **L2 shares its speaker with the fresh tuning lecture** (Amendment 5: no suitable lecture from a new channel was found). His naming habits were in the data used to choose the arm and τ, so L2's D and W may be slightly optimistic.
2. **One test lecture, 50 items.** The test figures rest on 49 nodes. It would still have passed with up to 2 wrong merges; a 3rd would have failed (W 0.061).
3. **τ is at the top of its grid** (0.95; arm C's τ_low 0.85 likewise). Higher values were never tested. At τ 0.95 the embedding step merges almost nothing (one merge on fresh, none on Day 4 beyond arm A, none on L2).
4. **The arm choice rests on a tie reading chosen after the results were seen** (section 4).
5. **Tuning and comparison used the same data** (Day 4 + fresh). L2 is the only untuned figure.
6. **Fatima's L2 file was handled through Bilal.** She filled an empty template and returned it; Bilal placed, validated and froze it without opening it (grouping-guide note of 2026-12-20). Her clustering's independence, and the agreement figure, rest on his account. Bilal's reference was frozen 12 minutes before hers.
7. **One grouper per reference.** Day 4 and fresh have Bilal's reference only; L2's second clustering gives agreement, not a second reference.
8. **The model's over-labelling from M7 still feeds the graph.** On the fresh lecture the model gave 79 concepts against 19 in gold (string-rule precision 0.038), and on the held-out lecture 103 against 34; on the pooled dev set it gives about 1.9 concepts per window against 0.72 in gold. M8 merges names; it removes no noise. **D and W describe how well noisy names are merged, not whether the nodes are real concepts.** L2 has no concept gold, so its share of noise nodes is unknown.
9. **The `support` count is unevaluated.** It counts how many windows the model named a concept in, which measures labelling frequency, not importance; a noise concept can have high support. It is a ranking signal only and has never been tested as one.
10. **Identical strings are assumed to be the same concept** across the whole lecture.
11. **Latin script stands in for English** in label choice; a Roman Urdu label can still become a node label (0 non-Latin labels on L2).
12. **No textbook names and no concept-to-concept edges** (M10 and a later ADR).

## 7. What M9 inherits

- **`graph.json` per lecture** (schema `backend/src/insightex/graph/graph.schema.json`, `schema_version` 1), the `graph` stage's output in the lecture workspace (`Workspaces.stage_output_dir(id, "graph")`):
  - header: lecture id, extraction sha256 and key, canonicaliser block (arm B, config sha256, encoder id and revision, τ);
  - `windows`: `w####`, index, start_s, end_s (the 30 s grid of `windows.json`);
  - `concepts`: `c####` in order of first appearance; `label`; `aliases`; `first_window`; `support`;
  - `edges`: `mentioned_in` from a concept to each window where it appears (the only edge type);
  - `stats`: counts.
- **`support` is for ranking only** (Amendment 3). No consumer may drop or hide a node for its support without a later ADR with a passing evaluation.
- **Model relations are off** (`graph.use_model_relations: false`; ADR-0058). Turning them on needs a later ADR with a passing evaluation.
- **No graph API yet.** The graph is not exposed through the API or UI; `graph_summary` (states `done`, `skipped`, `outdated`, `none`) exists in the backend only. The router, any graph endpoint and the graph-first rule are M9's to design.
- **Lectures with a published graph:** Day 4 (key `1bc8845a0ebee58b`) and L2 (`792d544bc832b2f8`). Any other lecture gets one on its next re-add (CPU only, seconds).
- **Lecture roles:** L2 is used up for M8 (no change made after seeing its score may be evaluated on it). The fresh lecture is M8 tuning data and extraction dev data. The held-out lecture stays used up. Day 4 is dev data.

The handoff for M9 is `docs/evidence/m8/Insightex_M8_handoff_3.md`.

## 8. Evidence

- ADR-0059 Outcome (Session 4 table, L2 measurement) and its notes; the grouping guide's procedure notes (`docs/labelling/m8_duplicate_clusters.md`).
- Tags: `m8-day4-clusters-frozen`, `m8-fresh-clusters-frozen`, `m8-canonicaliser-frozen` (`8e54e6d`), `m8-l2-clusters-frozen` (`d9b9cc1`).
- `tools/m8_verify` on Day 4: 5 of 5 (`docs/evidence/m8/m8_verify_20261220T133204Z.json`).
- L2 scoring script: `docs/evidence/m8/scripts/l2_nodes_from_graph.py`. Nodes, score and agreement files: `~/insightex-data/eval/m8/session5/`; Session 4 runs and scores: `~/insightex-data/eval/m8/session4/` (outside the repo; they hold lecture labels).
