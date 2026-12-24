# ADR-0061: M9 concept-name router, its gate, the reranker gate and the M9 test lectures

Status: Accepted
Date decided: 2026-12-20 (Bilal)
Date recorded: 2026-12-20
Module: M9

Accepted 2026-12-20 by Bilal, with five changes to the draft: pooling and the L3-only statement in decision 7, two diagnostics in decision 7, the stop-list exclusion in decision 3, the reranker latency note in decision 9, the roles in decision 6. (This sentence was the Status line until 2026-12-24; moved here so the line has the decision-log format.)

Applies ADR-0018 (hybrid retrieval, router checked in M9), ADR-0043 (hit rule, de-duplication, net-count rule), ADR-0045 (retrieval configuration), ADR-0046 (question rewrite), ADR-0047 (`/ask`), ADR-0058 (model relations unused) and ADR-0059 (graph, `key-v1`, support ranking only). Changes `docs/BUILD_ORDER.md`: Test C moves from M9 to M17 (decision 11).

## Context

- **What M9 must show** (`docs/BUILD_ORDER.md`, ADR-0018): "the router beats vector-only on graph-shaped queries, or the router is simplified." Today every question goes through one path (ADR-0046/0047): the original question and its English rewrite are each ranked over all windows, fused by RRF k=60, de-duplicated, top 3.
- **What the graph offers** (ADR-0059, handoff 3): per lecture, concept nodes (`label`, `aliases`) with `mentioned_in` edges to windows. No concept-to-concept edges; model relations off (ADR-0058). The nodes come from over-labelled extraction (about 1.9 model concepts per window against 0.72 in gold on the dev set), so many nodes are noise. `support` is unevaluated and is for ranking only (Amendment 3).
- **So the only thing a router can add is concept-name matching:** a question that names a concept (in English, Roman Urdu or a mix, directly or through its English rewrite) is matched to a node label or alias, and that node's windows are added as evidence. This is not graph reasoning: there are no relations and no multi-step paths.
- **Lectures** (handoff 3 section 3): L2 `yt-HxdUBaCnBdE` and the held-out `yt-5vqk6HnITko` are used up; both people have read L2's model labels (clustering). Day 4 and the fresh lecture `yt-YyXP7yCfOIU` are dev data whose model labels Bilal has seen. `yt-B7TQYJLfYZQ` is a 13.6-minute CampusX course announcement (814 s) with an existing extraction (key `4ae313af114e2305`), not a teaching lecture, and who has read its labels is not recorded (ADR-0059 Amendment 1 point 2). `yt-0zFfcEr1e9U` and `yt-z-CuYiSJEyQ` were rejected for L2 (90-minute product talk; 8-minute career video). **No existing lecture can decide an M9 gate.**

### Headroom (planning estimate from existing results; no new run)

Source: `docs/evidence/m6/g5_B_fused.json` (Day 4, original + rewrite fused, the production `/ask` ranking; `m6_verify` 2026-10-14 found the same hit/miss through `/ask`), scored with `tools/eval_retrieval/score.py score` on 2026-12-20.

| Set | Questions | Hits at 3 | Misses | Missed ids (first hit rank) |
|---|---|---|---|---|
| All | 47 | 40 (0.851) | 7 | A03 (5), A12 (4), A23 (4), A25 (none in top 10), A28 (5), A12r (8), A22r (4) |
| Independent (A01–A23, A28) | 24 | 20 (0.833) | 4 | A03, A12, A23, A28 |

- **Wins can only come from misses, and a question that does not trigger the router cannot change (decision 3).** With a Day 4-like miss rate (about 15%), 15 graph-shaped questions on one lecture leave about 2 misses: net +2 would need the router to fix **both** and lose nothing. With two lectures (about 30 questions, about 4 to 5 misses) it would need to fix about half of them net of any losses.
- **A loss is possible:** a third RRF ranking can push a correct rank-2 or rank-3 vector hit out of the top 3.
- **Limits of the estimate:** Day 4 has 23 windows; a 15 to 40 minute lecture has 30 to 80, so the vector path may miss more on the test lectures (unverified). Some misses may be on windows where the model extracted no matching concept, which no router can fix. The estimate says whether net +2 is reachable, not whether it will be reached.

## Decision

### 1. Scope of M9

M9 builds the router (decision 3), the two exposure fields (decision 2), the evaluation harness extension and the gates in decisions 7 to 9, and runs Test A on the new lectures. **Out of M9:** Test C (moved to M17, decision 11), rewrite prompt v2 (ADR-0046 "Known prompt issues" stay as they are), any graph endpoint (decision 2), any use of `support` (decision 4), model relations (ADR-0058).

### 2. Graph exposure (D1 option b)

- **Lecture document:** `GET /api/lectures` and `/api/lectures/{id}` gain `graph: {"state"}`, where `state` is `graph_summary`'s `done`, `skipped`, `outdated` or `none`. No labels, ids or counts.
- **`/ask` response:** gains `route`: `"vector"` (router off or not triggered) or `"merge"` (decision 3 triggered). Nothing about which concept matched.
- **No graph endpoint in M9.** Its first consumer is F5/F9 (M12), which designs it. `docs/contracts/api.md` is updated for both fields.
- **Log line:** the `insightex.ask` JSON line gains `route` and `matched_nodes` (a count). No label, question or rewrite text (ADR-0047 privacy unchanged).
- The UI shows neither field, so no browser check is needed for M9 unless the UI changes.

### 3. The router rule (D2)

- **When the graph is used:** only when the lecture's graph state is `done`. Any other state means the vector path.
- **Node keys:** for each concept, `arm_a_key` (`key-v1`, `insightex.graph.graph_schema`) of its `label` and of each alias. Empty keys are ignored.
- **Stop-list exclusion (frozen rule, not tuning):** a node key equal to `arm_a_key` of any label line of the ADR-0057 stop list `config/m7_stop_list_v1.txt` (frozen; sha256 `8eab04a477e3fabc502387308032c59fad793223d0da08547c66a3454217877d`, checked at load; a mismatch disables the router) is removed from the match keys. The list is the six generic words fixed in ADR-0057 before any M9 data existed: data, model, code, server, machine learning, machine learning model. It is used as it stands, never edited or extended for M9.
  - Only a whole key equal to a list key is excluded. A longer key that contains a list word (for example "linear model") still matches.
  - The node stays in the graph, and its other label or alias keys still match. Nothing is dropped or hidden (handoff 3 rule 1); the exclusion only says which names can trigger the router.
  - Accepted cost: a question that names only "machine learning" (or another listed word) never triggers.
- **Question runs:** the original question and, when the rewrite was used, the rewrite. Each is split into tokens after `key-v1`'s own pre-steps (NFC; hyphens, underscores and slashes to spaces; Unicode punctuation removed; whitespace split). For every contiguous run of 1 to L tokens (L = the most tokens in any node key of that graph), `key-v1` of the run is compared with the node keys. **A match is exact key equality.** No fuzzy match, no embedding match, no minimum key length; the only excluded keys are the stop-list keys above.
- **Longest match:** over all matches in the original and the rewrite together, take the match with the most tokens, then the most characters. If several nodes tie, use all of them.
- **Graph ranking:** the windows with a `mentioned_in` edge from the chosen node(s), in order of first mention, then time. For one node this is simply ascending window time (its first window is its first mention); for tied nodes it is ascending time over the union. Fixed here, never tuned.
- **Merge:** the graph ranking is a third ranking in the production `fuse` (RRF, `retrieval.rrf_k` 60, ties by smaller window id) next to the original ranking and the rewrite ranking (or next to the original ranking alone when the rewrite fell back). A window not in the graph ranking gets nothing from it. Then de-duplicate and take the top `retrieval.citations` (3), as today.
- **No trigger:** exactly today's path. A test asserts the citations equal the current code's for the 47 recorded G5 rewrites with an empty graph (`g5_B_fused.json` replay), and that a non-triggering question gives the same citations with router on and off.
- **Not used:** `support` (decision 4), model relations, concept-to-concept anything, the GPU (the router reads `graph.json` in the API process).
- **Config:** `retrieval.router_enabled` (bool; its default is set by decision 7's outcome). The router has no other tunable; it reuses `retrieval.rrf_k`.

### 4. Support (D4)

Not used by M9 in any form, including as a tie-break. Any later use is its own pre-registered evaluation.

### 5. Lectures

- **Dev:** Day 4 only. Its 47 Test A questions (frozen at `0f5e5ab`, written before any extraction existed) are tagged `graph-shaped` or `ordinary` by Bilal, by form alone (decision 6 definitions), **before any router output exists on Day 4**, and the tags are committed. The Day 4 router run is a bug check and is reported as dev data; it decides nothing. Fresh and `yt-B7TQYJLfYZQ` are not used in M9.
- **Test: at least one new lecture, L3; a second, L4, if Bilal finds one.** Each must:
  - not be any lecture named in the Context;
  - be in the tested language (Hindi, Whisper `ur`; ADR-0040), confirmed by listening, and ingested with it;
  - be a machine learning teaching lecture, 15 to 40 minutes, on a topic not used in the extraction prompt v2 examples, the M7 labelling guide, the M8 grouping guide or the arm C prompt, and not the topic of an earlier lecture (batch vs online learning, performance metrics, k-means, PCA);
  - be from a new speaker if possible. **A reused speaker is allowed on the terms of ADR-0059 Amendment 5:** recorded in this ADR with the metadata check, and stated as a limitation.
- **Hold:** each test lecture is ingested with `--hold-extract`. ASR and index run; extraction is held and the graph stage is skipped with it. Until the release step (decision 10, step 6), nobody reads its model labels or graph (none exist), and **nobody runs `search` or `ask` on it**.
- **After M9 scores them, L3 and L4 are used up for M9:** no change made after seeing their scores may be evaluated on them.

### 6. Questions for the test lectures

- **Definitions** (applied by the writer from watching the lecture, never from the graph):
  - **graph-shaped:** the question names at least one concept the lecture teaches, in any script or mix, the way a student would say it ("where is X first defined?", "X kab explain kiya?", "how does he use X in the code?").
  - **ordinary:** the question names no concept the lecture teaches. It describes the idea in other words, or asks about an example, the speaker's advice or the lecture's flow. Each one still has an answer span.
- **Per lecture:** at least 15 graph-shaped and at least 10 ordinary **independent** questions, plus **10 Roman Urdu twin pairs**: Roman Urdu twins of 10 of the English independent questions (at least 4 graph-shaped and at least 4 ordinary), carrying their partner's spans (`pair_of`, as in `gold_spans.json`). Twins never count in the router or reranker gates (ADR-0043: paired questions flip together).
- **Gold spans:** seconds, from watching the video; times may be checked against the transcript. Questions are not copied from the transcript and not generated from it.
- **Roles (every test lecture): Bilal writes the questions and their gold spans; Fatima checks the spans.** Recorded in the lecture's roles file before writing starts. Fatima agrees with each span or Bilal revises it before the freeze; every disagreement and its resolution is logged.
- **Blindness:** neither of them sees that lecture's model labels or graph (none exist before the release step), and neither runs a search or ask on it. Fatima checks spans against the video and the transcript times only. **Claude does not open a test lecture's question file before `m9-router-frozen`;** before then, tools print counts only.
- **Format and freeze:** `tools/eval_retrieval/lectures/<lecture_id>/questions.json`, the `gold_spans.json` format plus `shape` (`graph-shaped` | `ordinary`); validated, then frozen with tag `m9-<lecture_id>-questions-frozen`. The harness refuses a test lecture until its tag exists.

### 7. The router gate (pre-registered)

Arms, on every test lecture: **R1** = vector path (original + rewrite, today's `/ask`); **R2** = router (decision 3). Same recorded rewrites in both (decision 10, step 7). Hit rule, de-duplication and net counting as ADR-0043.

Sets: **G** = graph-shaped independent questions; **O** = ordinary independent questions. **Every rule below is applied once, pooled over every test lecture whose questions are frozen when step 8 runs** (L3, or L3 and L4). Per-lecture figures are reported and never decide. No lecture is added after step 8 runs.

**Stated in advance: with L3 alone the test is underpowered.** On a Day 4-like miss rate, about 15 graph-shaped questions leave about 2 misses the router could fix (Context, Headroom), so rule 1 needs every one of them fixed and no loss. **If only L3 is frozen, router-off is the expected outcome, and a failure of rule 1 is not evidence against concept-name routing,** only a failure to show a benefit at this size. The M9 report must say so in those words.

The router is **adopted only if all three hold:**
1. **Benefit:** wins − losses of R2 against R1 on G is **at least +2**.
2. **No harm:** wins − losses on O is **at least −1** (R2 does not lose 2 or more net).
3. **Trigger rate on ordinary questions:** R2 triggers (`route` = `merge`) on **at most 20% of O, pooled across the test lectures** (at most ⌊0.2 × |O|⌋ questions). O questions name no concept, so every trigger on them is a match on a generic or noise label, which undermines the router's premise even when it costs no hit. With 10 ordinary questions per lecture this allows 2 for L3 alone, 4 for L3 and L4.

**Reported, not deciding:** Recall@3 and MRR per arm, set and lecture; trigger rate on G and on the twins; for each triggered question, whether it won, lost or tied.

**Two diagnostics on triggered questions (reported, never gating; counts and ranks only, no labels):**
1. **Mean rank of the first hit**, R1 and R2, over the triggered questions in G and in O separately. The rank is the question's first hit in the full de-duplicated ranking (all windows, not only the top 10). A question with no hit at any rank is counted separately and left out of the mean.
2. **Fixability of every R1 miss** (in G and O, triggered or not), in three classes:
   - **reached:** a node matched by decision 3 has a `mentioned_in` edge to a hit window (a window covering at least 50% of a gold span);
   - **reachable by another node:** no matched node reaches a hit window, but some node of the graph does, so a different matching rule could in principle reach it;
   - **unfixable by any router:** no node of the graph has an edge to any hit window, so no concept-name router over this graph can bring it in.

   The reached class bounds what the router could win on this graph; the unfixable class is what no router could win.

**If any of 1 to 3 fails, the router is not adopted** (decided now, not after the results):
- `retrieval.router_enabled` stays **false**, the default. The code and its tests stay, so the evaluation remains reproducible. **The router is not removed.**
- Turning it on later needs a new ADR with a passing evaluation on a new lecture, as with the relation switch (ADR-0058).
- `docs/BUILD_ORDER.md` records M9's exit as "router simplified: questions use the vector path; router off by default (ADR-0061)". The graph stays in use for F5 and F9.

If all three hold, `retrieval.router_enabled` becomes true.

### 8. ADR-0046 confirmation on the new lectures (pre-registered)

Arms, on the vector path: **R0** = original question only; **R1** = original + rewrite. Rewrites from decision 10, step 7.

**ADR-0046 is confirmed on the M9 lectures if both hold:**
1. **Roman twins (10 per lecture, pooled):** wins − losses of R1 against R0 is **at least 0**.
2. **English questions** (the independent questions written in English, pooled): wins − losses is **at least −1**.

**Reported:** Recall@3 for R0 and R1 on twins and partners; the G4-style comparison of each Roman twin with its English partner under R1; rewrite-call latency (median, p95) and the count of calls over 2 s or unusable (ADR-0046's rules).

**If not confirmed:** production is unchanged, the M9 report records "ADR-0046 not confirmed on the M9 lectures", and any change (a v2 prompt, removing the rewrite) needs a new ADR and a new gate on lectures not used here. No prompt tuning on these questions. The bar is "does not hurt" rather than ADR-0046's adoption bar of +2, because 10 to 20 pairs measure whether the fix still holds, not whether it would be adopted again.

### 9. The reranker gate (pre-registered; run after the router decision)

- **Disclosure:** this gate reuses the router's test questions after the router result is known. Its candidate, rules and limits are fixed here, before any test lecture output exists. Like M5's G3-then-G2, it is a second comparison on the same questions.
- **Candidate (one only, no bake-off):** `BAAI/bge-reranker-v2-m3`, CPU fp32, in the API process, loaded and warmed at startup like the question encoder. The revision is pinned at download. **The download needs Bilal's OK.** Without it, the gate is not run and the reranker is not adopted.
- **What it does:** it scores the **top 10 windows** (`retrieval.candidates`) of the final fused ranking of the config decided in decision 7. Each pair is (query, window text), where the query is the rewrite when it was used and the original question otherwise; pair length is at most 1,024 tokens. Those 10 windows are re-sorted by reranker score (ties by fused rank), then de-duplicated, and the top 3 are taken. A window below rank 10 cannot enter.
- **Arms:** A = the decision 7 config; B = A + reranker.
- **Adopted only if all four hold** (pooled over the same test lectures as decision 7):
  1. wins − losses of B against A on G ∪ O (pooled, twins excluded) is **at least +2**;
  2. wins − losses on G alone and on O alone are each **at least −1**;
  3. **latency:** the added time per question (scoring the 10 pairs) has **p95 ≤ 1.0 s** over all test questions, twins included, with the model loaded and warm, measured in the API process. Today's `/ask` p95 is about 0.76 s for the rewrite (m6_verify), so this keeps a question under about 2 s. **This limit was set on 2026-12-20, before any reranker latency had been measured on this machine, and may not be moved after any measurement,** including the Day 4 dev run;
  4. **0 reranker errors** in the run.
- **Reported, not deciding:** API process RAM after load (no limit set); twins; the Day 4 dev run (A03, A12, A23, the rank-4/5 misses that motivated the reranker), which may be run before the reranker freeze as a bug check.
- **Freeze:** the reranker code and config are tagged `m9-reranker-frozen` before it runs on a test lecture. If it fails a limit, it is not adopted. **No other model, candidate count or limit is tried on these questions.**

### 10. Order

1. This ADR accepted.
2. L3 (and L4) chosen from metadata, language confirmed by listening, ingested with `--hold-extract`; recorded here as an amendment.
3. Roles recorded; questions written, spans checked, frozen (`m9-<id>-questions-frozen`).
4. Router, fields and harness built on synthetic fixtures; Day 4 shapes tagged by Bilal and committed; Day 4 dev run (bugs fixed, nothing tuned).
5. Router frozen: tag `m9-router-frozen` (code and config). Steps 3 and 5 may happen in either order; both come before step 6.
6. Hold released on each test lecture: production extraction and graph run once, unchanged (`check_ollama_frozen.py` OK first). Only keys, hashes and counts are recorded.
7. Rewrites recorded once per test question with ADR-0046's G5 settings (model warm, no timeout) and replayed into every arm, so arms differ only in what they test.
8. R0, R1 and R2 run once each; decisions 7 and 8 scored once.
9. If the download is approved: reranker built, Day 4 dev run, `m9-reranker-frozen`, gate run once, scored once.
10. M9 report and handoff. The report describes the router's effect as **concept-name matching across scripts** (model labels and aliases matched by `key-v1` against the question and its English rewrite; relations off), **not graph reasoning**.

### 11. BUILD_ORDER change: Test C moves to M17

Test C (English concept summaries against raw text, `docs/reports/Embedding_Report.md`) moves from M9 to M17, which already lists "retrieval A/B/C". It needs an LLM pass over every window, and ADR-0045 and ADR-0051 already found English questions working over original-language windows. The M9 line becomes "Router + fusion, reranker gate, retrieval eval harness (Test A on more lectures; Test C moved to M17 by ADR-0061)".

## Alternatives considered

- **Graph only on a match** (cite the node's windows in time order). With this much noise in the nodes, the graph would become the only source of citations on a false match. Rejected (D2).
- **Filter** (rank only the matched node's windows by meaning). It can drop a correct window the model did not label. Rejected (D2).
- **Fuzzy or embedding match, or a minimum key length.** More triggers on noise labels, and more tunables to fit on dev data. Decision 7 rule 3 measures false triggers instead; the only exclusion is the ADR-0057 list, which was frozen before M9.
- **A new M9 stop list** (for example from Day 4's noise nodes). It would be fitted on dev labels; the ADR-0057 list is reused unchanged.
- **Support as a tie-break or bound.** Unevaluated; it would mix two ideas into one gate (D4).
- **Removing the router on a failed gate.** It would lose reproducibility for little gain; off by default with an ADR-gated switch is the ADR-0058 pattern.
- **Trigger limit as a ratio to G's trigger rate, or 25%.** A fixed 20% is simpler to read and is stricter at 10 questions per lecture.
- **ADR-0046 confirmation at net ≥ +2.** With 10 to 20 pairs, a working fix could fail on noise. The bar is "does not hurt", and a failure reopens the decision rather than reverting it.
- **A reranker bake-off.** Several candidates on the same reused questions would be selection on test data.
- **Using fresh, `yt-B7TQYJLfYZQ` or L2 for testing.** Their model labels have been seen (fresh, L2), their role in M8 tuning makes their graphs optimistic (fresh), they are not teaching lectures (B7TQ), or they are used up (L2).

## Consequences

- M9 needs one or two new lectures and human-written questions: about 35 per lecture including twins. This is the main manual cost.
- Wins and losses come only from triggered questions. A test lecture where the router rarely triggers on G cannot pass rule 1. That is a result, not a reason to change the rule.
- `/ask` gains `route`; lectures gain `graph.state`; no graph content reaches the API.
- With the router off (a likely outcome given the headroom), M9 still produces Test A figures on new lectures, the ADR-0046 confirmation and the reranker decision.

## Limitations

1. The writer (Bilal) knows Gemma's naming habits from reading model labels on Day 4, fresh, held-out and L2, and could phrase questions closer to model labels. Mitigation: student phrasing, no transcript copying. Not enforceable. Fatima checks spans, not phrasing.
2. One or two test lectures; with about 15 to 30 G questions, one flip is 3 to 7 points of Recall@3. With L3 alone the router gate is underpowered and router-off is the expected outcome (decision 7).
3. Replayed rewrites measure the router with the rewrite present. In real use, fallbacks (`llm_not_loaded`, `gpu_busy`) mean the router matches on the original question alone; this is not measured.
4. If a reused speaker is allowed, the decision 3 rule was designed with that speaker's lectures (fresh, L2) seen.
5. The reranker gate reuses the router's questions after its result (decision 9).
6. Day 4's headroom is from a 23-window lecture (Context).

## Evidence

- Headroom: `docs/evidence/m6/g5_B_fused.json` scored by `tools/eval_retrieval/score.py` (2026-12-20, no new run).
- To come: `docs/evidence/m9/` (question freezes, lecture records, run files with index and graph keys, gate scores, rewrite logs, latency).

## Gate / revisit when

- Decisions 7, 8 and 9 as written, each run and scored once.
- Revisit the router if a later extraction change reduces node noise, or when relations are evaluated (ADR-0058). Either needs a new lecture.

## Amendment 1 (Accepted 2026-12-22): CampusX as a reused speaker for L3 and L4

Status: Accepted (2026-12-22, Bilal, as drafted; point 5 records the metadata checks).

**Why.** Bilal's candidates for L3 and L4 are CampusX lectures. CampusX is not a new speaker: Day 4, M9's dev lecture, is CampusX's "100 Days of Machine Learning, Day 4" (`docs/reports/M7_extraction_report.md`, Day 4 lecture line), and ADR-0059 Amendment 1 named CampusX as a speaker already used. Decision 5 allows a reused speaker only on the terms of ADR-0059 Amendment 5.

1. **CampusX is allowed as the speaker of L3 and L4** on the terms of ADR-0059 Amendment 5. Before a lecture is ingested, its metadata check is recorded in this ADR:
   - video id, title, uploader, duration and upload date, read from metadata only (no download);
   - no existing workspace and no job, workspace or stage row for the id;
   - the decision 5 topic check: the topic is not used in extraction prompt v2, the M7 labelling guide, the M8 grouping guide or the arm C prompt, and is not the topic of an earlier lecture;
   - the language (Hindi) confirmed by Bilal listening.
2. **The topic rule of decision 5 is unchanged.** Every other criterion, the hold, the blindness rules, the roles and the order of decision 10 are unchanged.
3. **Limitation (replaces limitation 4 for CampusX lectures):** CampusX is the speaker of Day 4, the M9 dev lecture. The Day 4 router run is a bug check on that speaker's lecture, and Bilal has read Day 4's model labels and graph. That speaker's naming habits, and the way the model names his concepts, were seen during development, so **M9 test scores on L3 and L4 may be slightly optimistic.** The router has no tunables (decision 3), so the effect goes through the question writer's familiarity and the extraction's naming, not through any fitted setting. If both test lectures are CampusX, the pooled gate rests on a single speaker, the dev lecture's.
4. **Candidates checked and not used** (metadata only; neither was ingested):
   - `mDEV0Iucwz0` (CampusX, "Decision Trees - Hyperparameters | Overfitting and Underfitting in Decision Trees", about 27 min): **fails the topic rule.** Overfitting is the worked example in extraction prompt v2 (Example 5) and a guide-example topic (ADR-0059 Amendment 1), and it is central to the video. Dropped by Bilal on 2026-12-22, before ingest. Checked first: no workspace and no job row for the id.
   - `iRbsBi5W0-c` (CampusX, "Principle Component Analysis (PCA) | Part 1 | Geometric Intuition", 2034 s = 33.9 min, uploaded 2021-05-06, metadata language `hi`, no workspace): **fails the topic rule.** PCA is the topic of an earlier lecture (L2 `yt-HxdUBaCnBdE`).
5. **Metadata checks (2026-12-22; yt-dlp metadata only, no download; chapters and description read, no subtitles or transcript):**
   - **File search** for each lecture's topic words (regression tree, regression, best fit, splitting, feature importance, Streamlit, feature engineering, feature selection, feature extraction, feature construction, missing values, imputation, categorical, encoding, one-hot, outlier, scaling, standardisation, ensemble, bagging, boosting, random forest, stacking, voting, wisdom of the crowd, mean squared, variance) in extraction prompt v2, the M7 labelling guide, the M8 grouping guide and the arm C prompt: **0 matches.** The one near-hit, "normalisation" in the grouping guide, is Unicode text normalisation.
   - **No ingestion:** none of the three ids has a workspace or any row in `jobs`, `workspaces` or `job_stages` (database opened read-only).
   - **L3 = `RANHxyAvtM4`:** CampusX, "Regression Trees | Decision Trees Part 3", 2114 s (35.2 min, about 71 windows), uploaded 2021-07-05, metadata language `hi`. Chapters: intro, best fit line, finding the splitting criteria, final criteria, a Streamlit web app (1250–1867 s), a code example, feature importance. **Passes:** the main topic is regression trees and their splitting criterion. The Streamlit demo may show tree depth and overfitting, but no chapter is about overfitting. It is part 3 of a series that includes the rejected `mDEV0Iucwz0`; the chapters suggest it is self-contained (unverified until watched).
   - **L4 = `sluoVhT0ehg`:** CampusX, "What is Feature Engineering | Day 23 | 100 Days of Machine Learning", 1491 s (24.9 min, about 50 windows), uploaded 2021-04-08, metadata language `hi`. An overview: its chapters are feature engineering, its types, missing-value imputation, categorical values, outlier detection, feature scaling, feature construction, feature selection and feature extraction (1212–1491 s, 279 s, 19% of the video). **Passes:** PCA, the topic of L2, may be mentioned as an example in the feature-extraction chapter, but it is not the topic of the video or of any chapter. Same series as Day 4 (point 3).
   - **Backup = `bHK1fE_BUms`:** CampusX, "Introduction to Ensemble Learning | Ensemble Techniques in Machine Learning", 2262 s (37.7 min), uploaded 2021-07-12, metadata language `hi`. **Passes**; not used unless L3 or L4 is dropped.
   - **Language:** Hindi confirmed by Bilal listening, for L3 and L4, on 2026-12-22 before ingest (point 1).
6. **Pre-registered question rule (2026-12-22, fixed before any question is written):**
   - **L3 (`RANHxyAvtM4`):** no question, graph-shaped or ordinary, whose named concept is overfitting or underfitting (overfitting is the worked example of extraction prompt v2).
   - **L4 (`sluoVhT0ehg`):** no question, graph-shaped or ordinary, whose named concept is PCA (L2's topic). Questions about feature extraction itself are allowed.
   - The rule binds the writer (Bilal) when writing and the span checker (Fatima) when checking; a question that breaks it is removed before the freeze, and the removal is logged. It does not change decision 6's minimum counts.

## Amendment 2 (Accepted 2026-12-23): question roles, graph-shaped minimum, L3's first questions

Status: Accepted (2026-12-23, Bilal). Made before any further question is written and before any run.

1. **Roles (replaces the roles of decision 6 for L3 and L4):**
   - **Graph-shaped questions and their Roman Urdu twins: written by Bilal.**
   - **Ordinary questions and their Roman Urdu twins: written by Fatima.** She has not seen either lecture or any model output for them.
   - **Span checks are crossed:** Fatima checks the spans of Bilal's questions; Bilal checks the spans of Fatima's. The checker agrees or the writer revises, as in decision 6, and each check is written in the question's `span_check`.
   - The blindness rules of decision 6 and the question rule of Amendment 1 point 6 bind both writers and both checkers.
   - `roles.json` of both lectures records this.
   - Limitation 1 (the writer knows Gemma's naming habits) now concerns the graph-shaped questions. Fatima has read model labels before (L2 items, M8 Session 5), but not for L3 or L4, and ordinary questions name no concept.
2. **Graph-shaped minimum (replaces decision 6's 15 per lecture):**
   - **At least 6 graph-shaped independent questions per lecture,** and **at least 20 pooled over every frozen test lecture.** Reason: Bilal judged, from watching L3, that it supports 6 suitable named-concept questions.
   - Unchanged: at least 10 ordinary independent questions per lecture, and 10 Roman Urdu twin pairs per lecture (at least 4 graph-shaped and at least 4 ordinary).
   - **If the pooled minimum of 20 is not met, the gate still runs, and the M9 report states that the test is underpowered,** in the same terms as decision 7's one-lecture statement (router-off is then the expected outcome and is not evidence against concept-name routing).
   - Headroom at the pooled minimum: at a Day 4-like miss rate, 20 graph-shaped questions leave about 3 misses, so rule 1 of decision 7 (net ≥ +2) needs about 2 of them fixed net of any loss.
3. **L3's six graph-shaped questions are recorded** in `tools/eval_retrieval/lectures/yt-RANHxyAvtM4/questions.json` (ids `L3-G01` to `L3-G06`, writer Bilal, `span_check` empty), as Bilal gave them on 2026-12-23. Times were given as mm:ss and are stored in seconds.
4. **Disclosed departure from decision 6:** Claude recorded these six questions, so Claude has seen L3's graph-shaped questions before `m9-router-frozen`. Mitigation:
   - The router rule (decision 3) was fully specified on 2026-12-20, before any question existed, and has no tunable. Session 1 builds it as written.
   - Any change to decision 3 before the freeze needs its own amendment, and the M9 report lists this exposure.
   - From now on, the writers enter their questions themselves, and Claude does not open a test lecture's `questions.json` before `m9-router-frozen` (decision 6 again applies in full).
5. **Question ids:** `L<n>-G<nn>` for graph-shaped, `L<n>-O<nn>` for ordinary; a twin is its partner's id + `r`. The two writers' ids therefore cannot collide. Each entry also records its `writer`.

## Amendment 3 (Accepted 2026-12-23): all questions from Bilal's notes, estimated ends, Claude-translated twins, ordinary minimum

Status: Accepted (2026-12-23, Bilal). Made before the freeze and before any run. The questions were formatted into the files in a formatting-only session; no router code was built or changed in it.

1. **Writer.** Every question in both lectures, graph-shaped and ordinary, comes from Bilal's notes. **Amendment 2's role for ordinary questions (Fatima writes them) was not followed; disclosed.** Fatima checks every span in both lectures. `roles.json` of both lectures records this.
2. **Shape, assigned mechanically by Claude (claude.ai):** a question that names a concept is graph-shaped, otherwise ordinary. One yes/no question was dropped (L4 "Is feature engineering science?"). No question was reworded.
3. **Estimated ends.** Where the writer gave only a start time, end = start + 30 s and the entry has `end_estimated: true`. Fatima sets the true end during her span check. **No lecture is frozen while any entry has `end_estimated: true`.** Entries with both times have `end_estimated: false`.
4. **Twins marked [CT]** were translated by Claude (claude.ai) from the writer's question; each carries `translated_by: "claude"`. Disclosed: the twins used for the ADR-0046 confirmation (decision 8) are machine translations, not a person's own phrasing. A twin carries its partner's spans and `end_estimated`.
5. **Ordinary minimum (replaces 10 per lecture):** at least 2 ordinary independent questions per lecture and **at least 12 pooled**. The trigger limit stays 20% of ordinary questions, pooled (decision 7 rule 3). L3's twin pairs are 8 graph-shaped + 2 ordinary, so for L3 the twin minimum of at least 4 ordinary is lowered to 2; L4 keeps 4. Counts now: L3 10 graph-shaped + 2 ordinary + 10 twins; L4 11 graph-shaped + 10 ordinary + 10 twins (5 + 5); pooled 21 graph-shaped (minimum 20 met) and 12 ordinary (minimum 12 met). With 12 ordinary questions the 20% limit allows at most 2 triggers.
6. **L4 O10** (the axis question, 22:38) lies in the feature-extraction part of L4. It names no PCA, so Amendment 1 point 6 allows it.
7. **Ids and exposure.** A Roman Urdu twin of an English question is its partner's id + `r`; an English twin of a Roman Urdu question is its partner's id + `e` (extends Amendment 2 point 5). Claude (Claude Code) wrote the files in this session and so has seen every L3 and L4 question; Amendment 2 point 4's mitigation applies. **The router-building session is a separate session: it does not see this session's transcript and does not open any test lecture's `questions.json`** before `m9-router-frozen`.

## Amendment 4 (Accepted 2026-12-23): span check by Claude from the transcript

Status: Accepted (2026-12-23, Bilal). Written before Claude read either test transcript.

**Why.** Bilal and Fatima set the starts and ends while watching, so Fatima's check (Amendment 3 point 1) would not be independent. A check by Claude against the transcript replaces it.

**Limitation (disclosed):** there is no second human span check on L3 or L4.

**CLAUDE.md's rule "do not generate labelled query ranges from the SRT" is set aside only for adjusting the edges of writer-set spans (rules 2 and 3 below), never for creating new spans.** Bilal's proposed rule for adding extra spans was dropped before any transcript was read, because spans added where a concept is named would sit where the router's `mentioned_in` windows are and would favour the router by construction.

Rules, fixed before the transcripts were read:

1. Only spans change. Question text, shape and pairing never change.
2. **Estimated ends** (`end_estimated: true`): the end becomes the end of the last transcript segment that still answers the question (the same topic continuing), at most 90 s after the start. `end_estimated` is then cleared.
3. **Starts:** the writer's start is kept unless the transcript shows that the answer begins more than 10 s earlier or later; then it is adjusted and the reason logged.
4. **No new spans.** For L4 G02 and G03 (the chapters from 16:40 and 20:12) and L4 O08 (its start), Claude logs notes only; Bilal judges them by watching. O08's start is not changed by Claude.
5. Amendment 1 point 6 still holds: no span is moved onto a passage whose subject is PCA (L4) or overfitting/underfitting (L3).
6. Twins copy their partner's final spans.
7. Every change is logged (id, old, new, reason) in `docs/evidence/m9/span_check_claude.md`, with no transcript text quoted. Each entry's `span_check` is `{"by": "claude-transcript", "result": "agreed" | "revised", "note": …}`.

**Decisions on the span-check notes (Bilal, 2026-12-23, after the check and before the freeze):**

- **L4-O10 kept.** Disclosed: its passage leads into the lecture's PCA example; the span (1358–1365.9) ends before PCA is named, and the question does not name PCA.
- **L3-G10 and L3-O01 kept.** Disclosed: their answers are close to overfitting (a high or low max-leaf-nodes value over- or underfits; the random splitter reduces overfitting), though neither question names it.
- **L4-G09:** the 90 s cap of rule 2 counts from the moved start (span 65.7–154.3).
- **L4-G01, G02, G03 and O08 unchanged.** Claude's notes on them (chapter ranges, O08's start) are in the log; no span was added.

8. **Long spans are split (decided after a hittability check, before any run or model output).** Under the ADR-0043 hit rule (`tools/eval_retrieval/score.py`: one window must cover at least 50% of one span), no 30 s window can hit a span longer than 60 s. The check found 7 graph-shaped questions (and 5 twins) that neither arm could ever hit: L3-G01, G08, G09 and L4-G04, G05, G08, G09 (3 of them caused by rule-2 ends). So, uniformly and regardless of who set the span:
   - **Every span longer than 60 s is stored as consecutive equal parts of at most 30 s covering exactly the same range** (for example 89.7 s → 3 × 29.9 s). Spans of 60 s or less are unchanged. This covers L3-G01, G08, G09; L4-G04, G05, G08, G09; and L4-G01's second span.
   - Each such entry records its range before splitting in `original_spans`, so the report can show both. Twins copy their partner's split spans.
   - After the split, every question and twin is hittable by at least one window (log, hittability table).
   - **Disclosed:** a long explanation becomes easier to hit than a short span (2 to 5 windows can hit a split span, against 1 for most short spans). The effect is the same for both arms of every gate.

## Note (2026-12-24, M9 Session 1): clarification of decision 3, before `m9-router-frozen`

Approved by Bilal on 2026-12-24, after Session 1 was built on synthetic fixtures only and before the router freeze. No test lecture output exists. This clarifies decision 3; it does not change it.

1. **Longest match counts the tokens of the matched key.** "Most tokens, then most characters" means the matched `key-v1` key, not the question words that produced it. A run with a leading article ("the decision tree") keys to the same name as the run without it, so it counts as 2 tokens and never wins a tie over the bare run. Code: `insightex.retrieval.router.match`.
2. **Stop list pinned as frozen config.** `retrieval.router_stop_list_file` (`config/m7_stop_list_v1.txt`) and `retrieval.router_stop_list_sha256` (`8eab04a4…7877d`) are in `config/default.yaml`, marked frozen and not tunable. A hash mismatch disables the router.
3. **Harness guards (`tools/eval_retrieval/m9_router.py`).** Every arm (R0, R1, R2) and the gate on a test lecture need tag `m9-router-frozen`, as well as the lecture's questions tag with `questions.json` byte-identical to the tagged file. Running the vector arms first would show the misses before the router is frozen (decision 10 order). `record-rewrites` needs only the questions tag.
4. **Decision 8 twin scoring.** Rule 1 scores the Roman Urdu side of each twin pair. For a pair whose twin is an English `…e` twin (Amendment 3 point 7), that is the independent Roman Urdu question.

## Note (2026-12-24, before `m9-router-frozen`): Day 4 dev run, router frozen as built, reranker downloaded

- **Day 4 dev run** (step 4, dev data, decides nothing): `docs/evidence/m9/day4_dev/`. The bug checks passed and nothing was changed. Bilal: no change to the router; it is frozen as built. The dominant-concept effect (one node mentioned in 12 of 23 windows, behind 13 of the 27 triggers) is the expected failure mode. No frequency cap was added, because Day 4 is too small to set one; a cap is a candidate for a later ADR, evaluated on a new lecture.
- **Reranker downloaded** with Bilal's OK (decision 9): `BAAI/bge-reranker-v2-m3`, revision `953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e`, through the master-cache procedure; verified in both copies (`config/models.yaml`, `docs/MODELS.md`). Nothing is built or run; the gate waits for Bilal's OK. Its rules are decision 9 as written, unchanged, and are covered by the `m9-router-frozen` tag.

## Note (2026-12-24, before `m9-reranker-frozen`): how the reranker is built, and the Day 4 dev run

Approved by Bilal on 2026-12-24 (reranker gate approved, run on R1 because the router is off). These details were fixed when the code was written, before any reranker measurement. Decision 9's candidate, rules and limits are unchanged.

1. **Arm A is R1.** It is the decision 7 configuration, because the router was not adopted. Arm B is R1 plus the reranker (`route-eval --arm RR`).
2. **Pairs and scoring.**
   - Each pair is (query, window text): the query is the recorded rewrite when it was used, the original question otherwise. Each is tokenized with `truncation="only_second"`, `max_length` 1024, so only the window side is ever cut.
   - All 10 pairs are scored in one forward pass, CPU fp32, at torch's default thread count. The score is the model's single logit.
   - The top 10 are sorted by score with a stable sort, so ties keep their fused order. Ranks 11 and below keep their fused order. Then the results are de-duplicated and the top 3 taken.
   - A scoring error keeps the fused order and counts as an error.
3. **Latency** is the time to tokenize and score the 10 pairs, per question, with both models loaded and warmed first. **Disclosed departure:** it is measured in the `insightex route-eval` process, which runs the same `ask` code with the same two models loaded the same way as the API at startup, **not in the running API process**. No API server was started for the gate.
4. **Production:** `retrieval.reranker_enabled` is false by default. When it is true, the API loads and warms the reranker at startup and `/ask` uses it. The log line gains `rerank_ms` and `rerank_error`.
5. **Day 4 dev run** (bug check, decides nothing; `docs/evidence/m9/day4_dev/`): RR against R1 was +2 net on G and O, with 0 errors. The added time was median 2,010 ms and p95 2,173 ms, over the 1,000 ms limit. Scoring 10 pairs alone takes about 1.45 s with 10 torch threads, so this is the model's cost on this CPU and not a setup bug. **Nothing was changed after this measurement, and the limit was not moved.**

## Outcome (2026-12-24): router not adopted, ADR-0046 confirmed, reranker not adopted

Evidence: `docs/evidence/m9/router_gate/` (README, `gate.json`, `gate_reranker.json`). Each run was made once and scored once, pooled over L3 and L4.
- **Step 6:** extraction and graph ran once on each lecture, unchanged. L3: 71 of 71 windows valid, 57 nodes. L4: 50 of 50 windows valid, 47 nodes. Both graphs are valid.
- **Step 7:** 53 rewrites, all usable, none over 2 s.
- **Decision 7, router not adopted.**
  - Rule 1 fails: G 21, net −1 (loss L3-G02).
  - Rule 2 holds: O 12, net 0.
  - Rule 3 fails: 3 triggers on O, over the limit of 2.
  - Not underpowered: pooled G is 21, at least 20, and two lectures are pooled.
  - So `retrieval.router_enabled` stays false. M9's exit is "router simplified: questions use the vector path; router off by default (ADR-0061)".
- **Decision 8, ADR-0046 confirmed on the M9 lectures.** Roman Urdu side of the 20 pairs +1 (L3-O01); English independent questions (25) net 0.
- **Decision 9, reranker not adopted.**
  - Rule 1 fails: G ∪ O net −2 (losses L3-G02 and L4-G04).
  - Rule 2 fails on G: net −2.
  - Rule 3 fails: added p95 2,027 ms, against the limit of 1,000 ms.
  - Rule 4 holds: 0 errors.
  - So `retrieval.reranker_enabled` stays false.
- **L3 and L4 are now used up for M9.**
