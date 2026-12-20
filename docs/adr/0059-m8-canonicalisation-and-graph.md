# ADR-0059: M8 concept canonicalisation, graph build and the duplicate-node gate

Status: Accepted

**Accepted 2026-12-12** with Amendments 1 and 2 (see "Acceptance record (2026-12-12)"); Amendments 3 and 4 accepted 2026-12-13.

**On hold (2026-12-03); hold lifted 2026-12-12 (extraction unchanged, configuration A kept by ADR-0060).**
- M8 is paused for extraction-improvement work.
- The method (decisions 1 to 10) still stands. It assumes the current frozen extractions: Day 4 key `a92d9cabba3b68fe` (extraction `7a2b02a4…413e`) and fresh `yt-YyXP7yCfOIU` extraction `30214199…313d`. If extraction changes, decision 5's inputs and the Day 4 export must be revisited before acceptance.
- ADR-0019 stays Proposed. It is superseded only when this ADR is accepted.
- Review state: see "Review state (2026-12-03)" below the Outcome section. Resume point: `docs/evidence/m8/Insightex_M8_handoff_1.md`.
Date decided: 2026-12-12 (Bilal; drafted 2026-11-29 from his planning draft)
Date recorded: 2026-11-29
Module: M8. Settles decision (d), canonical names (handoffs 5 to 7).

Supersedes ADR-0019 on acceptance (see decision 9). Related: ADR-0041 (English output), ADR-0043 and ADR-0045 (30 s grid, CPU fp32 query encoder), ADR-0048 Amendment 12 (fresh lecture), ADR-0049 and ADR-0054 (call rules, production extract stage; decision 9: raw labels plus aliases), ADR-0056 (reload per call), ADR-0057 (no stop list), ADR-0058 (relations unevaluated, importance hidden).

## Context

- The production `extract` stage (v2) writes raw model labels plus aliases per window. It merges nothing (ADR-0054 decision 9).
- **The model over-labels heavily.** On the fresh lecture `yt-YyXP7yCfOIU` it gave 79 concepts against 19 in gold (string-rule P 0.038, R 0.158). On the held-out lecture it gave 103 against 34 (handoff 7, section 2). M8 therefore merges noisy labels. A duplicate-node rate measured here says how well M8 merges. It says nothing about concept quality.
- Model relations are unevaluated and must not be used by M8, F5, F9 or F10 (ADR-0058).
- M8 exit (`docs/BUILD_ORDER.md`): the duplicate-node rate measured on 2 lectures, and the graph JSON passes schema checks.
- **Lectures available to M8** (handoff 7, section 3):
  - Day 4 (`sha256-de27cb67c2acbedebd0c2c7416932b8a`) is development data. Production extraction key `a92d9cabba3b68fe`, `extraction.json` sha256 `7a2b02a4…413e`.
  - The fresh lecture's baseline extraction `30214199…313d` (key `1087b3195fc94410`) can be used once, for the duplicate-node rate only, and only after M8's canonicalisation is frozen.
  - The held-out lecture `yt-5vqk6HnITko` cannot be used.
- Handoff 7 asks this ADR to fix, before anything reads the fresh lecture: the merge method, canonical names, M8's edge method, the relation switch, and the duplicate-node rate's definition and reference.

## Decision

### 1. Unit of identity

- **An item** is a distinct raw concept label in one lecture's extraction, after NFC normalisation and trimming outer whitespace only.
- **Two identical item strings always count as the same concept,** whichever windows they appear in. This is an assumption and is recorded as a limitation.
- **Model aliases are not items.** They are merge evidence (decision 4) and become node aliases (decision 6).
- **The graph is per lecture.** There is no merging across lectures. This follows the one-video-per-session product rule (ADR-0034).
- **Day 4 count** (export of 29 Nov 2026, `items.json` sha256 `8c3bf064…ea70`): 36 concept records give **17 items**, 6 of them in more than one window; 23 of 23 windows have a record. All 17 labels and all 5 model aliases are in Latin script. The fresh lecture's item count is not computed until its export (decision 5).

### 2. Reference: hand clusters, not the fresh gold

- **The fresh lecture's gold is not the duplicate reference.** Gold labels cover only the concepts a window explains. Under the string rule they match 3 of the 79 model concepts, so most model nodes would go unmeasured.
- **The reference is a hand clustering of each lecture's items** under `docs/labelling/m8_duplicate_clusters.md`, made with `tools/cluster_concepts`. Every item gets exactly one cluster id.
- **Guide rules:**
  1. Same cluster only if the items name the same idea at the same granularity.
  2. Differences in case, spelling, plural, word order, hyphenation, abbreviation (for example "TP" and "True Positive"), script (Latin, Urdu or Devanagari) or transliteration do not make two items different.
  3. A broader and a narrower idea are different: X and "problem of X" are separate clusters. So are a whole and its part: a matrix and one of its cells.
  4. An item that is not a real concept (noise) still gets a cluster. It joins another item only if both name the same thing.
  5. The grouper sees each item with the window indices and times it appears in, and may read or play those windows. The grouper never sees any canonicaliser output for that lecture before the reference is frozen.
  6. **The export does not show model aliases.** They are arm A's merge evidence (decision 4), and the reference must not lean on them.
- **Who groups:**
  - **Day 4:** Bilal (recorded in `roles.json`, 29 Nov 2026). No second clustering.
  - **Fresh lecture:** Fatima is the reference grouper if she is available. She has seen no Day 4 arm output and must not before her clustering is frozen. Otherwise Bilal groups it, and this is recorded as a limitation (he will have seen Day 4 arm output and the tuning). The choice is recorded with `record-roles` before the fresh export; the tool refuses the export without it.
  - **Second clustering (optional, fresh lecture):** the other person, blind. It never enters the reference and gives only an agreement figure: pairwise F1 over item pairs placed in the same cluster, reported with the pair counts.
- **Order and freezing:**
  - Day 4 is clustered and frozen (tag `m8-day4-clusters-frozen`) before any arm's output is shown on Day 4.
  - The fresh lecture's items are exported only after the canonicaliser is frozen (decision 5). They are then clustered and frozen (tag `m8-fresh-clusters-frozen`) before the graph stage runs on the fresh lecture.

### 3. Metrics and the gate

Let C be the reference clusters and N the output nodes of one canonicaliser run over the same items.

- **Duplicate count** = Σ over clusters c of (k_c − 1), where k_c is the number of nodes that contain items of c.
  - **Duplicate-node rate D** = duplicate count / |N|.
- **Wrong-merge count** = Σ over nodes n of (m_n − 1), where m_n is the number of reference clusters inside n.
  - **Wrong-merge rate W** = wrong-merge count / |N|.
- Report both, plus |items|, |C| and |N|, for the no-merge identity (arm 0) and for each arm.
- **Gate rule, fixed before any arm output is seen:**
  1. An arm is admissible only if W ≤ 0.05.
  2. Among admissible arms, the lowest duplicate count wins.
  3. Two arms tie if their duplicate counts differ by 1 or less. A tie goes to the simpler arm (order: A, then B, then C).
  4. If no arm is admissible, arm A is kept and the failure is reported.
- **On Day 4, W ≤ 0.05 means no wrong merge at all:** |N| ≤ 17, and one wrong merge gives W ≥ 1/17 = 0.059.

### 4. Merge method: a gated comparison of three arms on Day 4

All arms are deterministic given their config. Items are processed in first-appearance order.

**Arm 0 (identity, for reference only).** One node per item.

**Arm A: rules.** Two items merge if their keys are equal.
- To build the key:
  - casefold;
  - replace hyphens, underscores and slashes with spaces;
  - strip punctuation;
  - collapse whitespace;
  - drop a leading "the", "a" or "an";
  - singularise the last token: remove a final "s", "es" or "ies → y", except after "ss", "us" and "is", and never on tokens of 3 characters or fewer.
- The key is used only for equality and is never displayed.
- **Alias evidence:** an item also merges with another item when its key equals the key of a model alias recorded on that other item. Aliases longer than 5 tokens are not used as evidence.

**Arm B: arm A, then embeddings.**
- **Encoder:** BGE-M3 dense, CPU fp32, the same encoder setup as query encoding (ADR-0045). The text embedded is the arm A key of each arm A cluster's first item.
- **Clustering:** agglomerative, complete linkage on cosine similarity. Two clusters merge only if every cross pair is at or above τ, so long chains cannot merge unrelated items.
- **Exclusion:** an item whose key is 3 characters or shorter never merges by embedding.
- **Tuning:** τ is tuned on Day 4 only, over the grid 0.70 to 0.95 in steps of 0.025. Pick the τ with the lowest duplicate count among W ≤ 0.05. On a tie, pick the highest τ.

**Arm C: arm B's candidates, confirmed by the LLM** (ADR-0019's method).
- **Candidate pairs:**
  - pairs of arm A clusters with cosine ≥ τ_low;
  - initials pairs: a 2 to 5 letter key that equals the initials of a multi-word key in the same lecture.
- **Confirmation:** each candidate pair goes to Gemma 4 E4B with a new frozen confirmation prompt. The reply is JSON `{"same": true|false}`.
- **Prompt rules:**
  - the prompt contains no text from the fresh lecture;
  - Bilal approves the prompt;
  - its sha256 is pinned in config before any Day 4 run.
- **Clustering:** complete linkage over "confirmed". Two clusters merge only if every cross pair is a confirmed candidate.
- **Call settings:** the same as extraction (ADR-0049, ADR-0054, ADR-0056): temperature 0, seed 42, `think` false, `keep_alive` 0, `truncate` false, the post-call check, the Ollama 0.40.2 version and model digest check, the GPU lease, the model unloaded in `finally`. Invalid JSON gets one retry. A pair that fails twice counts as not confirmed.
- **Tuning:** τ_low is tuned on Day 4 over the grid 0.60 to 0.85 in steps of 0.025, with the same pick rule as τ.

**Arm choice:**
- The arms are compared on Day 4 under decision 3.
- The arm and its parameters are recorded in this ADR's Outcome section.
- Tuning and comparing on the same dev lecture favours the tuned arms. This is a limitation; the fresh lecture gives the independent figure.

### 5. Freeze before the fresh lecture

- **The winning arm's full config** is written into `config/default.yaml` under `graph.canonicaliser` and pinned by a sha256 over its canonical JSON. It covers the arm, the key rules version, τ / τ_low, the encoder revision and, for arm C, the prompt hash.
- **The graph stage refuses to run** when the hash does not match.
- **The freeze is a commit tagged `m8-canonicaliser-frozen`.** `tools/cluster_concepts export` refuses the fresh lecture until that tag exists.
- **After the freeze:**
  1. record the fresh grouper (decision 2);
  2. export the fresh items;
  3. cluster and freeze them (decision 2);
  4. run the graph stage once on extraction `30214199…313d`;
  5. score.
- **No change is made after the fresh score has been seen.** If a crash makes a rerun necessary, the rerun uses the same frozen config. After this, the fresh lecture is used up for M8.

### 6. Canonical names (decision (d))

- **The node label is one of the cluster's raw labels**, picked in this order:
  1. prefer labels in Latin script (ADR-0041: users read English);
  2. then the label seen in the most windows;
  3. then the earliest first appearance (window index, then position in the window).
- **Short labels take the long form.** A label picked by steps 1 to 3 whose arm A key is 5 characters or fewer (spaces not counted) is replaced by a long form when one expands it. A long form is a cluster member's label, or a model alias recorded on one of the cluster's items, whose key is longer than 5 characters and either:
  - has initials (first letter of each key token) equal to the short key with spaces removed; or
  - is recorded as a model alias of an item whose key is the short key.
  - When several long forms qualify, steps 1 to 3 choose among them. A model alias counts with the windows and first appearance of the item it is recorded on. The short label then becomes an alias.
- **No Latin-script label in the cluster (for review):** the node label is a Latin-script model alias of the cluster's items if one exists (chosen by steps 2 and 3, then the short-label rule); otherwise the raw label is kept, and the node is counted in `stats.non_latin_labels`. Day 4 has no such cluster (decision 1).
- The label is shown exactly as the model wrote it the first time.
- **Aliases** are all other distinct raw labels in the cluster, plus the model's aliases. They are deduplicated by arm A key, exclude any alias whose key equals the label's key, and are sorted. Model aliases longer than 5 tokens are dropped and counted.
- **No LLM naming and no textbook names in M8.** Textbook names belong to M10, where the book's pages and index are ingested.

### 7. Edges: concept to window only

- **The graph is bipartite:** concept nodes and window nodes. Every window in `windows.json` gets a window node.
- **The only default edge type is `mentioned_in`**, from a concept to each window where any of its items appears.
- **No concept-to-concept edges in M8.** Co-occurrence and similar derived edges are not built. Adding one later needs its own ADR, because users would read it as "related".
- **Importance and `is_recap` are not written into the graph** (ADR-0058).

### 8. The relation switch

- **Config:** `graph.use_model_relations`, default false.
- **When false,** model relations are ignored and counted in `stats.model_relations_seen`.
- **When true,** each model relation becomes a `model_relation` edge between the canonical nodes of its endpoints, carrying `relation` and `evaluated: false`. A relation whose endpoints fall into the same node is dropped and counted.
- **Turning it on in any run used by a feature needs a later ADR with a passing evaluation** (ADR-0058).

### 9. ADR-0019

- **What ADR-0019 commits to:** canonicalisation is its own module; each node is a canonical English label plus an alias list (Urdu script, Roman Urdu, English variants); merge candidates are found by embedding similarity and confirmed by the LLM. It says nothing about textbook names or edges.
- **Textbook naming:** ADR-0019 does not place it in M8, so nothing moves. This ADR places it in M10 (decision 6).
- **Two differences from ADR-0019, so this ADR supersedes it** (repo convention for a Proposed ADR whose decision changes: ADR-0039 superseded ADR-0014, ADR-0033 superseded ADR-0022):
  1. ADR-0019 fixes embedding candidates plus LLM confirmation as the method. Here that method is arm C, one of three arms chosen by the decision 3 gate.
  2. ADR-0019 says "canonical English label". Here the label is a raw model label with Latin script preferred (decision 6). Latin script is not the same as English: a Roman Urdu label can win. A cluster with no Latin-script label falls back as decision 6 says.
- **On acceptance,** ADR-0019's status line becomes "Superseded by ADR-0059", and the decision log is updated.
- No conflict with decision 7: ADR-0019 does not cover edges.

### 10. Stage, artifact and schema

- **Stage:** `graph`, version 1, the sixth stage of `ingest_link` and `ingest_file`, after `extract`.
  - **GPU:** `needs_gpu` is false, unless arm C is chosen; then it runs under the lease with the GPU contract. Arms B and C load BGE-M3 on the CPU in the stage subprocess.
  - **Cache key:** chained from the extraction key, the stage version, the canonicaliser config hash, the BGE-M3 snapshot revision (arms B and C) and, for arm C, the frozen Ollama version and the served model digest (as ADR-0054 decision 7).
- **Skips:**
  - When extraction is `held`, `failed` or `none`, the stage is skipped and records `graph.state`.
  - When extraction is `outdated`, the graph is outdated too, through the chained key.
- **Artifact:** `graph.json` in the lecture workspace, with schema `graph.schema.json`, `schema_version` 1:
  - **header:** lecture id, extraction sha256 and key, and the canonicaliser block (arm, config sha256, encoder id and revision, τ / τ_low, prompt sha256 and model digest if arm C);
  - **`windows`:** id `w####`, index, start_s, end_s;
  - **`concepts`:** id `c####` in order of first appearance, then key; label; aliases; first_window. No duplicated window lists: the edges are the single source;
  - **`edges`:** type, source, target, plus the relation fields when the switch is on;
  - **`stats`:** items, nodes, mention edges, dropped long aliases, non-Latin labels, model relations seen and used, merged-away relations, and failed extraction windows.
- **Schema location:** `backend/src/insightex/graph/graph.schema.json` (production). The M8 scorer in `tools/cluster_concepts` keeps a byte-identical copy, and a backend test fails while the copies differ (the extraction-schema convention).
- **Schema checks** (the M8 exit):
  - JSON Schema validation;
  - every edge endpoint exists;
  - every window node matches `windows.json`;
  - every concept has at least one `mentioned_in` edge;
  - ids are unique;
  - no alias key equals its label's key;
  - no alias appears under two concepts;
  - stats counts match the content.
- **Privacy:** the shell and logs print counts, hashes and costs only. No labels are printed (handoff rule).

## Alternatives considered

- **The fresh gold as the duplicate reference:** rejected; it covers 3 of 79 model concepts under the string rule (decision 2).
- **Raw concept records (36 on Day 4) as the unit to cluster:** rejected for decision 1's items (17 on Day 4). Identical strings would ask the grouper to judge pairs that decision 1 already treats as one concept.
- **`co_occurs` concept-to-concept edges:** rejected by Bilal (29 Nov 2026); users would read them as "related", and nothing evaluates them.
- **ADR-0019's embedding plus LLM method as the only method:** kept as arm C, but it must beat the simpler arms under decision 3.
- **LLM-written canonical names:** rejected; the name could be one the speaker never used and nothing evaluates it.
- **Textbook names in M8:** moved to M10, where the book is ingested.
- **Pruning noise nodes by support count, or a stop list:** not done; no lecture is left to evaluate pruning on, and the ADR-0057 stop list dropped nothing.

## Consequences

- M9's graph-first router gets label and alias matching to timestamps from `mentioned_in` edges. F5 gets graph-to-timestamp navigation. The F9 concept map gets nodes but no concept-to-concept structure until a later ADR adds edges.
- Noise nodes stay in the graph. Consumers decide what to show.
- Arm C, if chosen, adds about 7 s per candidate pair (reload per call) and the GPU lease to ingestion.
- The cluster files hold model labels from the lectures; they join the M20 list of lecture-derived text to remove before the repo is made final.

**Limitations (to carry into the M8 report):**
1. One grouper for each reference, unless the optional second clustering is made on the fresh lecture.
2. Identical strings are assumed to be the same concept.
3. τ, τ_low and the arm choice are tuned and compared on the same dev lecture.
4. The duplicate-node rate describes merging of over-labelled output (handoff 7, section 2), not a clean concept set.
5. Day 4 has only 17 items, so the arms may not separate. Ties favour the simpler arm, and the W ≤ 0.05 rule allows no wrong merge there.
6. No textbook names, and no concept-to-concept edges.
7. Latin script is preferred as a stand-in for English; a Roman Urdu label can still be the node label.
8. If Bilal groups the fresh lecture, the fresh reference is made by someone who saw the Day 4 arms and the tuning.

## Evidence

- Day 4 export (29 Nov 2026, `tools/cluster_concepts`): `roles.json` sha256 `cb101672…12ff`; `items.json` sha256 `8c3bf0644566db428de67f14b44df655767ea56a8fc6afc80a164370c36dea70`; extraction sha256 `7a2b02a48d956b5ef1f4ad61adfd3561a9ba5cfc7c1b3dec22f51a1d0d92413e` (key `a92d9cabba3b68fe`); windows sha256 `abdf37162fa6248adb9a7fdbb8236c29fce4dbe1b5a59494201b8a1e780ef9cd` (index key `9421be0f0144e186`). Counts: 36 records, 17 items, 6 in more than one window, 23 of 23 windows.
- Fresh and held-out figures: handoff 7 (`docs/evidence/m7/Insightex_M7_handoff_7.md`), sections 1 to 3.
- ADR-0019's text, read 29 Nov 2026 (decision 9).

## Gate / revisit when

- **Acceptance:** Bilal reviews this ADR, including decision 6's non-Latin fallback, before the Day 4 reference is frozen. The prompt for arm C is approved separately before any arm C run.
- **Gate (M8 exit):** the duplicate-node rate is measured on Day 4 and on the fresh lecture under decision 3, and the graph JSON passes decision 10's schema checks.
- **Revisit** if a later lecture with a reference shows the frozen arm's W above 0.05, or if M9 needs concept-to-concept edges (new ADR).

## Outcome

### Tuning comparison (Session 4, 2026-12-15; Day 4 + fresh, Amendment 2)

Run before the freeze, after both references were frozen and tagged (`m8-day4-clusters-frozen` → `52f6558`, frozen sha256 `b9fabdbf…c638`; `m8-fresh-clusters-frozen` → `2410aa7`, frozen sha256 `3e3dd9cb…9f98`). Inputs: Day 4 extraction `7a2b02a4…413e` (key `a92d9cabba3b68fe`), 17 items, 16 reference clusters; fresh extraction `30214199…313d` (key `1087b3195fc94410`), 45 items, 36 reference clusters. Pre-checks: `check_ollama_frozen.py` OK (Ollama 0.40.2, `gemma4:e4b` digest `dc35e8d9c606…`), no model resident, lease free. Arm C: prompt `b1a20a76…`, self-test refused on both lectures, 0 retried, 0 failed, 0 overflow; candidates 32 (Day 4) and 35 (fresh), 0 by initials; confirmed 1 and 6. Cost: arm B encoding 13.4 s and 5.9 s (CPU fp32); arm C 296 s and 284 s (reload per call). Runs, nodes files and score files: `~/insightex-data/eval/m8/session4/` (outside the repo: they are arm output, which Fatima must not see).

|N|, duplicate count / D and wrong-merge count / W per lecture; duplicate counts summed. Admissible = W ≤ 0.05 on **both** lectures.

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
| arm B, τ 0.925–0.950 | 16 | 0 | 0.000 | 0 | 0.000 | 41 | 7 | 0.171 | 2 | 0.049 | 7 | yes |
| arm C, τ_low 0.600–0.675 | 15 | 0 | 0.000 | 1 | 0.067 | 37 | 3 | 0.081 | 2 | 0.054 | 3 | no |
| arm C, τ_low 0.700–0.725 | 16 | 0 | 0.000 | 0 | 0.000 | 37 | 3 | 0.081 | 2 | 0.054 | 3 | no |
| arm C, τ_low 0.750–0.800 | 16 | 0 | 0.000 | 0 | 0.000 | 38 | 4 | 0.105 | 2 | 0.053 | 4 | no |
| arm C, τ_low 0.825–0.850 | 16 | 0 | 0.000 | 0 | 0.000 | 40 | 6 | 0.150 | 2 | 0.050 | 6 | yes |

(Rows with a range group grid values whose counts are equal on Day 4 and whose summed duplicates are equal; per-value files are in the score folder.)

- **τ choice (equal sum → highest):** arm B τ = 0.950 (0.925 and 0.950 both sum to 7); arm C τ_low = 0.850 (0.825 and 0.850 both sum to 6). Both are at the top of their grids.
- **Fresh wrong merges:** all three admissible arms have the same 2 wrong merges on the fresh lecture. They come from arm A's rules and are carried into B and C (every arm A node lies inside one B or C node). B adds 1 merge and C adds 2, none of them wrong. Arm A's W on fresh (2/42 = 0.048) is just under the gate; arm C's (2/40 = 0.050) is at it.
- **Config hashes (decision 5), not pinned:** arm A `053a37ce…9bc4`; arm B τ 0.950 `ec05249e…e64e`; arm C τ_low 0.850 `56bff001…b4f5`.
- **Arm choice: arm B, τ 0.950 (Bilal, 2026-12-15).** Summed duplicates of the admissible arms: A 8, B 7, C 6. Decision 3 (and Amendment 2, point 4) says two arms tie when their duplicate counts differ by 1 or less, and a tie goes to the simpler arm. It does not say how to handle a chain of ties: C ties with B, B ties with A, but C does not tie with A. **This reading was chosen after seeing the Session 4 results**, because the rule did not cover chains. The three readings were:
  1. ties are judged against the lowest count: the arms within 1 of the best count (6) are B and C, and the simpler of the two is B → **B** (chosen);
  2. ties are applied as a chain (C to B, then B to A) → A;
  3. only pairwise ties count, so the lowest count wins outright → C.

  Reading 1 was chosen because it keeps the rule's purpose: an arm wins only by being within 1 of the best count, and among those the simpler arm wins. Reading 2 would let a chain choose an arm 2 duplicates worse than the best; reading 3 would ignore the tie rule. No rule was changed.
- **Limitations recorded with this choice (no rule changes):**
  1. **Arm A's key rules cause the only 2 wrong merges on the fresh lecture, and arms B and C inherit them** (every arm A node lies inside one B or C node). Arm B's W on fresh is 2/41 = 0.049, just under the gate, so L2 may exceed W ≤ 0.05 through arm A's rules alone.
  2. **The chosen thresholds are at the top of their grids** (τ 0.950 for B, τ_low 0.850 for C), so higher values were never tested.
- **Freeze (as written on 2026-12-15: not yet done; done 2026-12-16):** L2 was chosen and extracted first (Amendment 1, point 4; Amendment 5), then arm B τ 0.950 was written to `graph.canonicaliser`, `graph.frozen_config_sha256` pinned to `ec05249e…e64e` and the commit tagged `m8-canonicaliser-frozen` (`8e54e6d`); see the freeze note of 2026-12-16.
- **Held outside the repo until Fatima's L2 clustering was frozen** (Amendment 2, point 5; Amendment 4, point 3), because it holds arm output. Drafted 2026-12-15 (draft sha256 `7d6602b9…ad58`), committed 2026-12-20 after the tag `m8-l2-clusters-frozen`, with only the two bullets above updated for the freeze.

### Test measurement on L2 (Session 5, 2026-12-20; measured once)

- **Order kept (Amendment 1, point 4):** L2 (`yt-HxdUBaCnBdE`, Amendment 5) extracted 2026-12-16 → canonicaliser frozen (`m8-canonicaliser-frozen`, `8e54e6d`) → roles recorded and items exported (`587ef0c`) → both L2 clusterings frozen (`d9b9cc1`, tag `m8-l2-clusters-frozen`; procedure note of 2026-12-20 in the grouping guide) → graph stage run once → scored once. Until the tag existed, the graph stage was held on L2 (`graph.stage.hold_until_tag`), so no arm output existed for L2 before both clusterings were frozen.
- **Pre-checks:** `check_ollama_frozen.py` OK (Ollama 0.40.2, `gemma4:e4b` digest `dc35e8d9c606…`); GPU lease free.
- **Scoring method:** `graph.json` does not list each concept's items, so `docs/evidence/m8/scripts/l2_nodes_from_graph.py` recomputes the published graph with the same code and frozen settings, requires the result to equal the published `graph.json` exactly, and only then writes the `m8-nodes-v1` file that `tools/cluster_concepts score` reads. **Cross-check on Day 4 first (tuning data):** Day 4 re-added (job `a100c1fc…`, every earlier stage cached, graph key `1bc8845a0ebee58b`, 17 items → 16 concepts); `tools/m8_verify` 5/5 (`docs/evidence/m8/m8_verify_20261220T133204Z.json`); the recomputed graph equals the published one; its nodes equal Session 4's `nodes_B_tau0.950.json` for Day 4 exactly (same nodes and order); score D 0, W 0, as in Session 4.
- **The L2 run:** one re-add (job `d9476f95…`), fetch to extract cached (extract key `1fe5b694b23b1c52`), graph stage succeeded: key `792d544bc832b2f8`, `graph.json` sha256 `4a2fc0619e616855f3e8f6bc2072bb89bf6c6dbbfde54ee49611afc243c5d7be`, arm B, config `ec05249e…e64e`. 50 items → 49 after arm A → 49 concepts (arm B at τ 0.95 merged nothing further); 81 `mentioned_in` edges over 59 windows; 0 dropped long or shared aliases, 0 non-Latin labels; 15 model relations seen, 0 used (switch off); 1 failed extraction window. `check-graph` 0 errors. Encoding 5.2 s on CPU, stage wall 6.8 s.
- **Score (reference: Bilal, `frozen/bilal.json`, 42 clusters):** nodes file sha256 `7802fadb…ea1e`, score file sha256 `b2696a27…5a10` (both in `~/insightex-data/eval/m8/session5/`).

| Lecture | Items | Reference clusters | \|N\| | Duplicates | D | Wrong merges | W | W ≤ 0.05 |
|---|---|---|---|---|---|---|---|---|
| L2 (`yt-HxdUBaCnBdE`) | 50 | 42 | 49 | 7 | **0.143** | 0 | **0.000** | **yes** |

- **Gate:** W ≤ 0.05 holds on L2 (0 wrong merges). The ADR sets no threshold on D; D is reported as measured. The risk recorded with the choice (that arm A's rules might push W over the gate on L2) did not happen.
- **Agreement between groupers (Amendment 4; agreement only, not a score of the arm):** Fatima (second, blind) 40 clusters; same-cluster pairs: Bilal 14, Fatima 14, in both 10; pairwise P = R = F1 = 0.714. It rests on Bilal's account of how her file was handled (procedure note of 2026-12-20).
- **Reading the result:** 49 nodes for 42 reference clusters with no wrong merge, so 7 nodes are duplicates that the reference would have merged into another node. On L2 the embedding step merged nothing at τ 0.95, so every merge came from arm A's key rules; arm B behaved on L2 as arm A would have. No other arm and no other τ was run on L2, so whether a lower τ would have helped on L2 is unknown, and it must not be checked on L2.
- **Limitations:** (1) L2 shares its speaker with the fresh tuning lecture (Amendment 5), so D and W may be slightly optimistic. (2) One lecture, 50 items: one wrong merge would have given W 0.020, so the gate margin is small in count terms. (3) The chosen τ is at the top of its grid (Session 4). (4) The second clustering's independence rests on Bilal's account.
- **L2 is now used up for M8:** no change made after seeing this score may be evaluated on it.

## Review state (2026-12-03)

**Pending, not yet reviewed by Bilal.** These four points were added to Bilal's draft on 29 Nov 2026 (commit `99b1421`):
1. Model aliases are hidden from the grouper (decision 2, guide rule 6).
2. The non-Latin label fallback (decision 6) and limitation 7.
3. W ≤ 0.05 means zero wrong merges on Day 4 (decision 3).
4. Pairwise F1 over same-cluster item pairs as the fresh-lecture agreement figure (decision 2).

**Open question (undecided):** whether to amend decision 4 so that `yt-B7TQYJLfYZQ` (extraction key `4ae313af114e2305`, not an evaluation lecture) is also clustered, to give τ and τ_low tuning more than Day 4's 17 items.

**Day 4 export state:**
- `tools/cluster_concepts/labels/sha256-de27cb67c2acbedebd0c2c7416932b8a/items.json` (sha256 `8c3bf064…ea70`) stays committed as is. It is tied to extraction `7a2b02a4…413e`.
- Day 4 has **not** been clustered, and tag `m8-day4-clusters-frozen` does not exist.
- If extraction changes, a new export replaces it as a new file; the old file is never rewritten.

## Amendment 1 (Accepted 2026-12-12): a new lecture for the duplicate-node rate

Status: Accepted (2026-12-12, Bilal), with three changes to the draft: the blindness rule in point 2 reworded, and two criteria added to point 2 (an ML teaching lecture on a topic outside the examples; a size bound).

**Why.** ADR-0060 (decision 5, Accepted 2026-12-05) made the fresh lecture `yt-YyXP7yCfOIU` part of the extraction dev set. Its gold, its model labels and three experimental extractions of it have since been produced and scored. It can no longer be the lecture on which M8's frozen canonicaliser is measured once, by a grouper who has seen no model output for it. Extraction did not change: the round kept configuration A, and Day 4's production extraction key is still `a92d9cabba3b68fe` (checked 2026-12-12), so the Day 4 export (`items.json` `8c3bf064…ea70`) and the on-hold condition are unaffected.

**Proposed changes:**

1. **The second measurement moves to a new lecture, "L2".** Every reference to the fresh lecture as M8's test lecture (Context, decisions 2 and 5, limitation 8, Gate) reads as L2.
2. **What L2 must be:**
   - not one of the dev lectures (Day 4, held-out `yt-5vqk6HnITko`, fresh `yt-YyXP7yCfOIU`);
   - in the tested language (Hindi, Whisper code `ur`; ADR-0040), ingested with that language;
   - extracted by the production stage under configuration A (extract stage v2, the frozen M7 setup); its extraction key and `extraction.json` sha256 recorded before the canonicaliser freeze;
   - **blindness:** before the canonicaliser freeze, nobody reads L2's model labels (counts and hashes only). After the freeze, only the recorded grouper reads them, and only through the export, until the reference clustering is frozen. The grouper rule of decision 2 applies unchanged: Fatima if available (she has seen no arm output), otherwise Bilal, recorded with `record-roles` before the export;
   - **a machine learning teaching lecture** (prompt v2 is written for "a university machine learning lecture"), on a topic not used by the prompt-v2 examples or the labelling-guide examples (batch, online and incremental learning; development environment; learning rate and gradient descent; overfitting; support vector machine; true positive and the performance metrics), and not the topic of a dev lecture (batch vs online learning, performance metrics, k-means);
   - **15 to 40 minutes long** (about 30 to 80 windows), so one person can group its items in one sitting.
   - Candidates: `yt-0zFfcEr1e9U` and `yt-z-CuYiSJEyQ` were checked from metadata only (2026-12-12) and **rejected**: the first is a 90-minute product talk (CampusX, about 180 windows), the second an 8-minute career-advice video (about 18 windows), and neither is an ML teaching lecture. Bilal chooses a new lecture from a speaker not used so far (not CampusX, Krish Naik Hindi or codebasics Hindi), confirms its language by listening, and it is ingested with `--hold-extract`. `yt-B7TQYJLfYZQ` is not L2: whether anyone has read its labels is not verified, and it is a course announcement, not a lecture.
3. **L2 needs no concept gold.** The duplicate-node reference is the hand clustering of L2's items (decision 2: concept gold is not the reference). Concept gold would be needed only for an extraction-quality claim, which M8 does not make. A blind second clustering by the other person stays optional and gives only the agreement figure.
4. **Order (decision 5, unchanged in substance):** choose and ingest L2 (any time); run its extraction (any time; counts only); freeze the canonicaliser (tag `m8-canonicaliser-frozen`); record the grouper; export L2's items; cluster and freeze them (tag `m8-l2-clusters-frozen`); run the graph stage once; score once. After that L2 is used up for M8.
5. **The fresh lecture's new role in M8:** tuning data for the arms, τ and τ_low, together with Day 4 (decided in Amendment 2).
6. **Tool change (M8 step 2, not now):** `tools/cluster_concepts` keeps refusing the held-out lecture; its fresh-lecture guard (refuse until the freeze tag) moves to L2; the fresh lecture is allowed under Amendment 2 (its export needs its `roles.json`, as Day 4's did).

**Limitations added:** L2 is a different lecture (and possibly a different speaker) from Day 4, so the tuned arm is measured out of domain; one measurement only. The model's over-labelling (about 2 concepts per window against 0.7 in gold on the dev set; ADR-0060 report) is unchanged, so limitation 4 still applies.

## Amendment 2 (Accepted 2026-12-12): tuning and arm choice on Day 4 plus the fresh lecture

Status: Accepted (2026-12-12, Bilal). Changes decision 4 (tuning and arm choice) and decision 3 (how the gate is applied over two lectures). Settles the open τ-tuning question of the Review state and Amendment 1 point 5.

**Why.** Day 4 alone gives 17 items. With so few real duplicates many τ values tie, and the tie rule (highest τ) can leave arms B and C equal to arm A, so the tuning would say little. The fresh lecture `yt-YyXP7yCfOIU` became extraction dev data in ADR-0060 (decision 5) and is no longer M8's test lecture (Amendment 1), so it can now serve as tuning data. It is a real Hindi ML lecture (48 windows, 79 concept records in its production extraction). `yt-B7TQYJLfYZQ` was not chosen: it is a course announcement rather than a lecture, and whether anyone has read its labels is not verified.

**Decisions:**

1. **Tuning lectures:** Day 4 (extraction `7a2b02a4…413e`, key `a92d9cabba3b68fe`) and the fresh lecture (extraction `30214199e052fe1f34035702c7a80036355e9eea25dcad618bfabd61de06313d`, key `1087b3195fc94410`). τ, τ_low and the arm are chosen over both.
2. **Fresh reference:** Bilal groups the fresh lecture under the grouping guide (reference Bilal, no second clustering, recorded with `record-roles` before the export). It is frozen and tagged `m8-fresh-clusters-frozen` **before any arm's output exists for it**, as for Day 4. (This tag now names the tuning reference, not a test reference.)
3. **The W rule is applied per lecture, never pooled:** an arm, or a τ / τ_low value, is admissible only if W ≤ 0.05 on Day 4 **and** W ≤ 0.05 on the fresh lecture. On Day 4 this still means no wrong merge at all.
4. **Duplicate counts are summed over the two lectures.** Among admissible arms (or τ values), the lowest summed duplicate count wins; a tie is a summed difference of 1 or less (arm choice) or an equal sum (τ choice), broken as in decisions 3 and 4 (simpler arm, then highest τ). If no arm is admissible, arm A is kept and the failure is reported.
5. **Fatima sees no arm output on either tuning lecture** (nodes, merges or scores), so she can still group L2 as a grouper who has seen no arm output.
6. **Report:** D, W, |items|, |C| and |N| per lecture and summed, for arm 0 and every arm.

**Limitations added:** the fresh lecture's items will have been seen by Bilal during the extraction round, which does not matter for tuning data but means the fresh reference is not blind to its model labels; tuning and arm choice still happen on dev data (limitation 3); limitation 5 (Day 4's 17 items) is eased but not removed.

## Acceptance record (2026-12-12)

Bilal accepted this ADR on 2026-12-12 after reviewing it with the M8 handoff 2:
- **The four additions of 29 Nov 2026 are accepted as drafted:** (1) model aliases are hidden from the grouper; (2) the non-Latin label fallback with the `stats.non_latin_labels` counter, and limitation 7; (3) W ≤ 0.05, which means zero wrong merges on Day 4, applied per lecture and never pooled (Amendment 2 point 3); (4) pairwise F1 over same-cluster item pairs as the agreement figure for an optional second clustering (now on L2), always reported with the pair counts.
- **Amendment 1 accepted** with the three changes listed under it; **Amendment 2 accepted.**
- **L2 is not chosen yet.** Its extraction key and `extraction.json` sha256 are recorded here before the canonicaliser freeze.
- ADR-0019's status becomes "Superseded by ADR-0059" (decision 9).
- Still open, not part of this acceptance: the noise-robustness options of handoff 2 section 4 (for example a per-concept support count in `graph.json`, which would need its own amendment), and the arm C confirmation prompt, approved separately before any arm C run.

## Amendment 3 (Accepted 2026-12-13): per-concept support count in `graph.json`

Status: Accepted (2026-12-13, Bilal), as drafted on 2026-12-12.

**Why.** About 1.9 model concepts per window come out against 0.72 in gold, so many graph nodes are noise (ADR-0060 report). A hard support filter does not help on the dev evidence: keeping concepts seen in ≥ 2 windows removes real and noise concepts about equally (pooled F1 0.154 → 0.150; Day 4 loses half its matches; handoff 2, section 4). The count can still help consumers rank nodes. Decision 10 keeps window lists out of `concepts` (the edges are the single source), so the count is added as a derived integer, not as a list.

**Changes:**
1. **Field:** each entry in `concepts` gets `support`, an integer ≥ 1: the number of distinct window nodes the concept has a `mentioned_in` edge to, which is the number of distinct windows in which any of its items appears. Windows whose extraction failed contribute nothing. `model_relation` edges (decision 8) never count.
2. **Ranking signal only, never a filter.** The graph stage never drops, hides or merges a node because of its support. No consumer (router, F5, F9, F10) may remove a node for its support without a later ADR with a passing evaluation; sorting or ranking by support is allowed. "Pruning noise nodes by support count" stays rejected (Alternatives).
3. **Schema check added to decision 10:** each concept's `support` equals the number of distinct targets of its `mentioned_in` edges.
4. **No other change.** The canonicaliser config, its hash and the D/W scoring are unaffected (support is computed after merging). `graph.schema.json` stays `schema_version` 1, because no graph artifact exists yet.

**Limitation added:** support measures how often the model labelled a concept, not how important it is; over-labelling can give a noise concept high support. Importance stays unevaluated until M14 (ADR-0058).

## Amendment 4 (Accepted 2026-12-13): L2 roles

Status: Accepted (2026-12-13, Bilal). Replaces, for L2, decision 2's "Fatima if available" for the reference grouper (Amendment 1 point 2).

1. **Reference grouper for L2: Bilal.** Limitation 8 applies: the reference is made by someone who will have seen the Day 4 and fresh arm output and the tuning.
2. **Second grouper for L2: Fatima, blind.** Her clustering never enters the reference; it gives only the agreement figure, pairwise F1 over same-cluster item pairs, always reported with the pair counts.
3. **Fatima's blindness:** she sees no arm output on any lecture (nodes, merges or scores), no model labels for L2 before the canonicaliser freeze (after it, only through the export), and not Bilal's L2 clustering before her own is frozen.
4. Both roles are recorded with `record-roles` (reference `bilal`, second `fatima`) before the L2 export.

## Amendment 5 (Accepted 2026-12-16): L2 from a reused speaker

Status: Accepted (2026-12-16, Bilal).

**Why.** Amendment 1, point 2, asks Bilal to choose L2 "from a speaker not used so far (not CampusX, Krish Naik Hindi or codebasics Hindi)". Bilal found no suitable 15 to 40 minute Hindi/Urdu machine learning teaching lecture from a new channel.

1. **A reused speaker is allowed for L2.** This replaces only the speaker condition of Amendment 1, point 2. Every other L2 criterion, the blindness rule and the order of point 4 are unchanged.
2. **L2 = `yt-HxdUBaCnBdE`:** codebasics Hindi, "Hindi Machine Learning Tutorial 16 - Principal Component Analysis (PCA) with Python Code", 1758 s (29.3 min, about 59 windows). The metadata check of 2026-12-16 (metadata only, no download) found that:
   - it is not a dev lecture and had no workspace;
   - it is an ML teaching lecture;
   - it is within the 15 to 40 minute bound;
   - it is Hindi, the tested language, confirmed by Bilal listening to a minute;
   - PCA, principal components, dimensionality, eigenvectors and variance appear in neither extraction prompt v2, the M7 labelling guide, the M8 grouping guide nor the confirmation prompt, and PCA is not a dev lecture topic.
3. **Limitation:** L2 shares its speaker with the fresh tuning lecture (`yt-YyXP7yCfOIU`, codebasics Hindi). That speaker's naming habits were in the data used to choose the arm and τ (Amendment 2), so L2's D and W may be slightly optimistic.
4. **Nothing else changes.**
5. **L2 extraction record (2026-12-16, before the canonicaliser freeze; counts and hashes only, nobody read a label):**
   - **Ingest:** `--language hindi --hold-extract` (job `f386a255…`). The first attempt (job `f8320f9e…`) failed at fetch with a YouTube HTTP 403 on the video data, and a retry downloaded it. Normalise, ASR and index succeeded: 59 windows, 837 segments, speech to 1757 s of 1758 s, no gap over 60 s, Hindi (tested tier). Extraction was held and the graph stage was skipped with it.
   - **Release and extraction:** hold released (job `63c2e8c5…`), then re-added (job `c769a744…`). Pre-check `check_ollama_frozen.py` OK.
   - **Extraction:** stage v2, key **`1fe5b694b23b1c52`**, `extraction.json` sha256 **`cac8fe6484987cffc560bbdcd59988730e37be8ab569b487b622fd27490d611c`**. Extract `config_id` `5849f87a7eb9`, equal to Day 4's and the fresh lecture's (configuration A). Ollama 0.40.2, `gemma4:e4b` digest `dc35e8d9c606…`, prompt v2 `c7e061fc…`, self-test refused.
   - **Counts:** 59 windows; 57 ok, 1 ok after retry, 1 failed; 81 concept records in 58 windows; 6 dropped relations, 0 self-relations; 61 calls; 605 s.
   - **Graph stage:** skipped (`canonicaliser not frozen`), so no arm output exists for L2.

## Note (2026-12-13, M8 Session 1): key rule, shared aliases, node ids

Recorded with Bilal's decisions of 2026-12-13, **before any arm output exists on any lecture**. They make decisions 4, 6 and 10 precise; they change no method.

1. **Arm A key rule `key-v1`** (decision 4, `arm_a_key` in `backend/src/insightex/graph/graph_schema.py`): NFC; hyphens, underscores and slashes become spaces; Unicode punctuation removed; whitespace collapsed; a leading "the", "a" or "an" dropped; casefold. The last token is singularised:
   - an all-caps acronym plus "s" (checked before casefolding: GPUs, CNNs, TPs) loses the "s";
   - otherwise tokens of 3 characters or fewer are left alone;
   - "ies" → "y"; "iases" → "ias" (biases → bias, aliases → alias); "sses", "xes", "zes", "ches", "shes" lose "es";
   - any other final "s" is removed unless the token ends in "ss", "us", "is" or "as" ("as" added to decision 4's list: bias, atlas).
   - Known limits, pinned in the tests: "analyses" → "analyse" and "axes" → "ax" (not "analysis", "axis"); plurals of words ending in "a" keep their "s" ("deltas", "schemas", a consequence of the "as" exception).
2. **Shared aliases** (decisions 6 and 10): when two concept nodes claim the same alias key, the alias is dropped from both and counted in the new `stats.dropped_shared_aliases` (graph schema v1, before any graph artifact exists). The decision 10 check "no alias appears under two concepts" compares alias keys.
3. **Ids** (decision 10): concept ids `c0001`, `c0002`, … in list order (ordered by first appearance); window ids `w` + the window index zero-padded to 4 digits (`w0000`, …); `first_window` is a window id.

## Note (2026-12-15, M8 Session 2): key rule change, readings of decisions 4 and 6, arm C prompt draft

Recorded **before any arm output exists on any lecture** (no arm has run on a real lecture; Session 2 used synthetic fixtures only).

1. **`key-v1` changed (Bilal, 2026-12-15):** the "as" exception of the 2026-12-13 note is limited to "-ias" words: a final "s" is kept after "ss", "us", "is" or "ias" (bias, alias), so plurals such as deltas, betas, lambdas, schemas and formulas become singular. Known limits, pinned in the tests: "analyses" → "analyse", "axes" → "ax", and singular words in "-as" other than "-ias" lose the "s" ("atlas" → "atla"). The rule keeps its name `key-v1`, because no arm output exists yet.
2. **Readings of decision 4** (code: `backend/src/insightex/graph/canonicalise.py`):
   - "An item whose key is 3 characters or shorter never merges by embedding" applies to the arm A unit's embedded key (its first item's key), spaces not counted (`graph.canonicaliser.embed_min_key_chars` 4), in arm B and in arm C's cosine candidates. Arm C's initials candidates are exempt, because pairing a short key with its expansion is their purpose.
   - An empty key (a label of punctuation only) never merges by rule and is never an alias.
   - Complete linkage (arm B): at each step the cluster pair with the highest linkage merges; ties go to the smallest cluster indices (first-appearance order). Arm C takes confirmed candidates in order of cosine (highest first), then unit indices, and merges two clusters only if every cross pair of their units is a confirmed candidate.
   - Arm C shows the LLM the two units' first items' raw labels, or the two matching labels of an initials pair, as `{"name_1", "name_2"}` in first-appearance order. The confirmation model must be the frozen extraction model with the frozen Ollama version (`extract.stage`), and the run includes the truncation self-test.
   - Tuning: each pair is confirmed once at the lowest tau_low of the grid; each grid value clusters its own subset of the same confirmations.
3. **Reading of decision 6, as written and pinned in the tests:** a model alias recorded on the item whose key is the short key counts as a long form whatever its initials, so if the model recorded a wrong long alias on a short label, that alias becomes the node label. The alternative, initials-only, would need a change to decision 6.
4. **Config hash (decision 5):** sha256 over the canonical JSON of `graph.canonicaliser` (sorted keys, no spaces), with the prompt path relative to the repo root; `insightex graph-eval config-hash` prints it.
5. **Evaluation guard:** `insightex graph-eval run` refuses a lecture whose duplicate-reference tag (`graph.eval.reference_tags`) does not exist, so no arm output exists before the reference is frozen (decision 2, Amendment 2).
6. **Arm C confirmation prompt:** draft `config/prompts/m8_confirm_v1.txt` (sha256 in the M8 Session 2 report), awaiting Bilal's approval. `graph.canonicaliser.confirm_prompt_sha256` stays null, and every arm C run is refused until it is pinned. The prompt contains no lecture text; its examples are invented.

## Note (2026-12-15, second, before Session 3): decision 6 long forms need matching initials; arm C prompt approved

Recorded **before any arm output exists on any lecture**.

1. **Decision 6 changed (Bilal, 2026-12-15):** a long form (a cluster member's label or a recorded model alias, key longer than `short_label_max_chars`) replaces a short label only if its initials (the first letter of each key token) equal the short key with spaces removed. The second route of decision 6 ("recorded as a model alias of an item whose key is the short key") is removed: "LR" with the alias "logistic regression" takes the long form; "LR" with the alias "logistic" keeps "LR" (and "logistic" stays an alias). This replaces point 3 of the first 2026-12-15 note. **Naming does not affect D or W:** the scorer compares which items share a node, never node labels.
2. **Arm C confirmation prompt approved (Bilal, 2026-12-15):** `config/prompts/m8_confirm_v1.txt`, sha256 `b1a20a763651764a81cd0f382e2126730b4ad232026c15d503cb6201e5f1bfe0`, pinned as `graph.canonicaliser.confirm_prompt_sha256`. A changed prompt is a new freeze.
3. **Readings accepted (Bilal, 2026-12-15):** the arm C initials-candidate exemption from the 3-character rule and the other readings of the first 2026-12-15 note (points 2, 4 and 5).

## Note (2026-12-15, M8 Session 3): the graph stage before the freeze, skips, GPU

Recorded **before any arm output exists on any lecture**. Session 3 used synthetic fixtures only.

1. **Before the freeze, the stage is skipped.** `graph.frozen_config_sha256` (new, default null) holds the decision 5 hash. While it is null, the `graph` stage is `skipped` with the message `canonicaliser not frozen`: it publishes nothing and counts as current for a re-add. So no lecture gets arm output from the pipeline before the freeze, and the duplicate references (decision 2, Amendment 2) stay untouched. A pinned hash other than the config's fails the job with `GRAPH_CONFIG_MISMATCH` (decision 5: "refuses to run"). The Session 4 freeze sets the field and tags the commit `m8-canonicaliser-frozen`.
2. **Skips cascade (decision 10).** The runner used to allow only the last stage to skip. Now, when a stage is skipped, every later stage is skipped too, with the message `<stage> skipped: <reason>`, because nothing can chain from a skipped stage. A held extraction therefore skips the graph (`extract skipped: extraction held`). A failed `extract` fails the job before `graph`. An outdated extraction gives an outdated graph through the chained key.
3. **Recording the state.** A skip writes `graph_skip: {reason, job_id, at}` in the workspace manifest; a published or cached graph clears it. `graph_summary` derives `done`, `skipped`, `outdated` or `none`. It is not in the API yet: the router and UI come in M9.
4. **GPU.** The lease is held only for arm C (`Stage.needs_gpu_for`). Arms B and C encode the unit keys with BGE-M3 on the CPU in fp32 in a subprocess (the index encoder's subprocess with `device` cpu). Arm C uses the same start checks as `graph-eval` (resident models unloaded, frozen Ollama version and model digest, truncation self-test, unload in `finally`), with no reply cache.
5. **Cache key:** the stage version, the canonicaliser hash, the pinned hash, `use_model_relations`, the key rules version, the encoder repo and revision (arms B and C), and for arm C the frozen Ollama version and model digest plus the call settings. Runtime settings (`graph.stage.*`, `graph.eval.*`) are not in it.
6. **Model relations (decision 8, switch on):** a relation whose endpoint has no item is counted as seen and not used. The same relation between the same two nodes in several windows is written once.
7. **Outputs:** `graph.json` (schema v1, checked by `validate_graph` with the lecture's `windows.json` before publishing; any error fails with `GRAPH_INVALID`), and `graph_run.json` (counts, hashes and costs only).
8. **`tools/m8_verify`:** Day 4 only, refused before the freeze tag; it runs after the Session 4 freeze.

## Note (2026-12-16): the canonicaliser freeze (decision 5)

- **Frozen config:** arm B, τ 0.95 (Bilal's choice, 2026-12-15), with every other `graph.canonicaliser` field unchanged. Its hash is `ec05249e7edc46e9a8d5c05571db1bfd411bb63f2d78b612afda25730c0ee64e`, equal to the hash computed for that configuration in the Session 4 comparison. It is pinned as `graph.frozen_config_sha256`, and the commit is tagged `m8-canonicaliser-frozen`.
- **Order kept (Amendment 1, point 4):** L2 was chosen (Amendment 5), ingested and extracted (point 5 of Amendment 5) before the freeze.
- **From now on the `graph` stage runs on every lecture it reaches**, except a lecture held by `graph.stage.hold_until_tag`. **Guard (Bilal, 2026-12-16):** L2 is listed there with `m8-l2-clusters-frozen`. Until that git tag exists, the stage is skipped on L2 (`graph held until tag m8-l2-clusters-frozen exists`): nothing is published, the skip is recorded in the manifest, a re-add creates no job, and a failed git check also holds. The setting is outside `graph.canonicaliser` and the stage key, so the frozen hash is unchanged. After the tag, one re-add runs the graph stage once and L2 is scored once.
- **The Outcome section stays a placeholder in the repo until Fatima's L2 clustering is frozen,** because the Session 4 scores are arm output she must not see (Amendment 2, point 5; Amendment 4, point 3). The draft is kept outside the repo.
