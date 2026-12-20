# Insightex M8 handoff 3 (20 Dec 2026): M8 measured, handing over to M9

This handoff follows handoff 2 (`Insightex_M8_handoff_2.md`, 12 Dec 2026). Like the earlier handoffs, it holds counts, hashes and decisions only: no labels, no model output and no transcript text. The full account is the M8 report, `docs/reports/M8_canonicalisation_report.md` (approved by Bilal, 20 Dec 2026; M8 closed); the rules and numbers are in ADR-0059 (Outcome section and dated notes).

## 1. State at handover

- **M8 is closed (20 Dec 2026). Its exit criterion is met:** duplicate-node rate measured on Day 4 and fresh (tuning) and once on the test lecture L2; the graphs pass the decision 10 schema checks.
- **Frozen canonicaliser:** arm B (arm A rules, then BGE-M3 CPU fp32, complete linkage), τ 0.95. `graph.frozen_config_sha256` `ec05249e7edc46e9a8d5c05571db1bfd411bb63f2d78b612afda25730c0ee64e`, tag `m8-canonicaliser-frozen` (`8e54e6d`). Changing anything in `graph.canonicaliser` makes the graph stage fail with `GRAPH_CONFIG_MISMATCH` until a new ADR re-freezes it.
- **L2 result (measured once, 20 Dec 2026):** 50 items, 42 reference clusters, 49 nodes; D 0.143 (7 duplicates), W 0.000; gate passed. Grouper agreement pairwise F1 0.714 (pairs 14 / 14 / 10 in both).
- **On L2 the embedding step merged nothing,** so arm B equalled arm A there. B's added value over A is not demonstrated on the test lecture.
- **Tags:** `m8-day4-clusters-frozen`, `m8-fresh-clusters-frozen`, `m8-canonicaliser-frozen`, `m8-l2-clusters-frozen` (`d9b9cc1`).
- **Tests:** full suite 1,293 passed (20 Dec 2026). `tools/m8_verify` on Day 4: 5 of 5.

## 2. What M9 inherits

| Item | State | Where |
|---|---|---|
| `graph` stage v1 | sixth stage of `ingest_link` and `ingest_file`, after `extract`; arm B runs on the CPU with no GPU lease (L2: 6.8 s) | `backend/src/insightex/graph/stage.py`, `build.py`, `canonicalise.py` |
| `graph.json` | `schema_version` 1; header (lecture id, extraction sha256 and key, canonicaliser block); `windows` (`w####`, index, start_s, end_s); `concepts` (`c####`, `label`, `aliases`, `first_window`, `support`); `edges` (`mentioned_in` only); `stats` | `backend/src/insightex/graph/graph.schema.json`, validator `graph_schema.py` |
| `support` | integer ≥ 1, distinct windows a concept is mentioned in; **ranking only, never a filter** (ADR-0059 Amendment 3); unevaluated | |
| Model relations | **off** (`graph.use_model_relations: false`); counted in `stats.model_relations_seen`; turning on needs a later ADR with a passing evaluation (ADR-0058) | `config/default.yaml` |
| Graph state | `graph_summary(workspaces, settings, lecture_id)` gives `done`, `skipped`, `outdated` or `none`; a skip is recorded as `graph_skip` in the manifest | `stage.py` |
| API / UI | **no graph API and no UI yet**; `docs/contracts/api.md` says "not exposed through the API yet (M9)" | |
| Published graphs | Day 4 (`sha256-de27cb67c2acbedebd0c2c7416932b8a`, key `1bc8845a0ebee58b`, 16 concepts); L2 (`yt-HxdUBaCnBdE`, key `792d544bc832b2f8`, 49 concepts) | `Workspaces.stage_output_dir(id, "graph")` |
| Other lectures | no graph yet; a re-add builds one (every earlier stage cached, seconds on the CPU) | |
| L2 guard | `graph.stage.hold_until_tag` still lists L2 with `m8-l2-clusters-frozen`; the tag exists, so it no longer holds anything. **Kept on purpose (Bilal, 20 Dec 2026):** harmless, and it documents the L2 procedure. Do not remove it | `config/default.yaml` |

## 3. Rules that carry into M9

1. **No node may be dropped or hidden for its support** without a later ADR with a passing evaluation; sorting by support is allowed.
2. **No concept-to-concept edges** without their own ADR (users would read them as "related"). Model relations stay unused by M9, F5, F9 and F10 (ADR-0058).
3. **Lecture roles:** L2 is used up for M8, and no change made after seeing its score may be evaluated on it. The fresh lecture is M8 tuning data and extraction dev data. The held-out lecture `yt-5vqk6HnITko` stays used up and its extraction stays held. Day 4 is dev data.
4. **Labels are lecture text:** shell and log output print counts, hashes and ids only. Cluster files, nodes files and graphs hold model labels and join the M20 list of lecture-derived text to remove before the repo is made final.
5. **The graph is per lecture;** there is no cross-lecture merging (ADR-0034).
6. **The graph is built from over-labelled extraction** (about 1.9 model concepts per window against 0.72 in gold on the dev set). Many nodes are noise; M8 merges names and removes nothing.

## 4. Open for M9 (to decide in M9's ADRs, not here)

1. **Graph exposure:** an endpoint or a field on the lecture document for `graph.json` or `graph_summary`, and its contract in `docs/contracts/api.md`.
2. **The router's graph-first rule:** when a question goes to the graph (for example, only on an exact label or alias match, optionally with a support bound) and when to the vector path of ADR-0046, or a merge of both. Handoff 2 section 4 lists the options considered (5: graph-first only on a confident match).
3. **Graph-shaped queries for M9's exit** ("the router beats vector-only on graph-shaped queries, or the router is simplified"): they must be written without reading any lecture's model labels first where that lecture is used for evaluation, and not on L2 or the held-out lecture.
4. **Whether support helps ranking:** unevaluated; any use beyond ordering needs an evaluation.
5. **Carried from M5/M6:** the reranker candidate (A03, A12, A23 at rank 4), Test A on more lectures, Test C.

## 5. Limitations to keep in view (from the report, section 6)

L2 shares its speaker with the fresh tuning lecture; one test lecture of 50 items; τ at the top of its grid; tie reading chosen after the results; tuning and comparison on the same data; Fatima's L2 file handled through Bilal; one grouper per reference; over-labelling feeds the graph; support unevaluated; identical strings assumed the same concept; Latin script as a stand-in for English; no textbook names, no concept edges.

## 6. Evidence

- ADR-0059 (Outcome; notes of 2026-12-13 to 2026-12-16); grouping guide `docs/labelling/m8_duplicate_clusters.md` (procedure notes).
- `docs/evidence/m8/m8_verify_20261220T133204Z.json`; `docs/evidence/m8/scripts/l2_nodes_from_graph.py`.
- Outside the repo (hold lecture labels): `~/insightex-data/eval/m8/session4/` (tuning runs and scores), `~/insightex-data/eval/m8/session5/` (L2 nodes, score, agreement; Day 4 cross-check).
