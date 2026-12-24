# Insightex M9 handoff (24 Dec 2026): M9 closed, handing over to M10

## 1. State at handover

- **M9 is closed.** The exit is met as "router simplified: questions use the vector path; router off by default (ADR-0061)".
- **Report:** `docs/reports/M9_router_report.md`, **approved by Bilal (24 Dec 2026)**.
- **Rules:** ADR-0061, with Amendments 1–4, the notes of 2026-12-24 and the Outcome section.
- **Gates,** each run once, pooled over L3 `yt-RANHxyAvtM4` and L4 `yt-sluoVhT0ehg`:
  - **Router: not adopted.** Graph-shaped 21, net −1; ordinary 12, net 0; 3 triggers on ordinary, over the limit of 2. `retrieval.router_enabled` stays false.
  - **ADR-0046: confirmed.** Roman Urdu side +1; English 0. The rewrite is no longer provisional.
  - **Reranker: not adopted.** `BAAI/bge-reranker-v2-m3` @ `953dc6f6…`: net −2, added p95 2,027 ms over the 1,000 ms limit, 0 errors. `retrieval.reranker_enabled` stays false.
- **Test A on R1,** the production `/ask` path:
  - L3: Recall@3 0.909 (20/22); independent questions 0.917 (11/12), MRR 0.657.
  - L4: Recall@3 0.871 (27/31); independent questions 0.857 (18/21), MRR 0.759.
- **Tags:**
  - `m9-yt-RANHxyAvtM4-questions-frozen` and `m9-yt-sluoVhT0ehg-questions-frozen` (`7053700`);
  - `m9-router-frozen` (`b9f935c`);
  - `m9-reranker-frozen` (`6a13d96`).

  All pushed. Suite green at the reranker commit (1,344 passed).

## 2. What M10 inherits

- **Retrieval in production**, unchanged since M6 (ADR-0045, ADR-0046, ADR-0047):
  - 30 s grid windows, BGE-M3 dense, `IndexFlatIP`, questions encoded on the CPU in fp32;
  - original question + English rewrite, RRF k = 60, de-duplicate, top 3 citations.
- **Code that exists but is off,** with tests:
  - the concept-name router (`insightex.retrieval.router`, `router_load`);
  - the reranker (`insightex.retrieval.rerank`);
  - `insightex route-eval` and `tools/eval_retrieval/m9_router.py`, the reusable gate harness with freeze guards.
- **API:**
  - Lectures carry `graph: {"state"}` (`done`, `skipped`, `outdated` or `none`).
  - `/ask` carries `route` (`vector` while the router is off).
  - The `insightex.ask` log line carries `route`, `matched_nodes`, `rerank_ms` and `rerank_error`.
  - Contract: `docs/contracts/api.md`.
- **Graphs:** L3 and L4 have production extraction (keys `a0744a659af12812`, `b5432c3f14d83ec9`) and graphs (`e4d1df9b09e9bff3`, `4a5b5467283f1d95`), both state `done`. Day 4's graph is `1bc8845a0ebee58b`.
- **Models:** the reranker is in both caches (master and `~/cache/huggingface`, verified), registered as `pending` in `config/models.yaml`. It is not used.

## 3. Rules that carry into M10

- **L3 and L4 are used up for M9.** No change made after seeing their scores may be evaluated on them. Day 4 stays dev data. The fresh lecture, L2, the held-out lecture and `yt-B7TQYJLfYZQ` stay as before (not for new claims).
- **Turning on the router or the reranker** needs a new ADR with a passing evaluation on a new lecture (the ADR-0058 pattern).
- **Router candidates** go to later ADRs, never to tuning on L3, L4 or Day 4. They include a frequency cap for broad nodes (the Day 4 failure mode) and any other matching rule.
- **Rewrite prompt v2** (ADR-0046 "Known prompt issues") needs its own ADR and G5-style gate on lectures not used so far.
- **Blindness and freeze discipline** (questions frozen before runs; tools print counts; one run, one score) is the pattern for Test B.
- **Before any measured run:** `check_ollama_frozen.py` must print OK.

## 4. Open for M10 (to decide in M10's ADRs, not here)

- **Textbook status (check first).** ADR-0029 is Accepted (Géron, *Hands-On Machine Learning*, 2nd edition), but CLAUDE.md's "Still open" line still lists the textbook (M0b). The pending item in BUILD_ORDER notes that Géron is copyrighted for a public demo. Settle whether ADR-0029 stands, and how the PDF is obtained, before building.
- **Page numbering** (BUILD_ORDER pending item): store both the PDF page index and the printed page label (`page.get_label()`, possibly empty), or the ±2-page rule of Test B breaks silently.
- **Test B design:** concept → textbook page within ±2 pages on at least 20 queries.
  - Who writes the queries, and from what.
  - Which lectures' concepts are used: not L3 or L4 for any retrieval claim already made.
  - The gate rules, fixed before any run.
- **Timestamp↔page fusion (F1, F2):** the design is not started; `insightex.book` is a skeleton.

## 5. Limitations to keep in view (report section 7)

- Both test lectures are by the dev lecture's speaker (CampusX).
- The sets were small (21 graph-shaped, 12 ordinary), and the vector path missed only 2 graph-shaped questions.
- Spans were checked by Claude from the transcript, with no second human check. Long spans were split.
- The twins used for ADR-0046 are Claude translations.
- Rewrites were replayed. Fallback behaviour (no rewrite) was not measured.
- Reranker latency was measured in the `route-eval` process, not the running API.
- CLAUDE.md is now 171 lines, over its 150-line target. Trimming older module history into the reports is a housekeeping item.

## 6. Evidence

- `docs/evidence/m9/day4_dev/`: Day 4 dev runs for the router and the reranker.
- `docs/evidence/m9/router_gate/`: test-lecture runs, `gate.json`, `gate_reranker.json`, README with stage keys and counts.
- `docs/adr/0061-m9-router-gates-and-test-lectures.md` (Outcome section).
- `docs/reports/M9_router_report.md` (approved).
