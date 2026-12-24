# M9 report: the concept-name router, the reranker gate and Test A on two new lectures

**Status: approved by Bilal (24 Dec 2026).** M9 is closed. M10 starts from `docs/evidence/m9/Insightex_M9_handoff.md`. Rules: ADR-0061 (decisions 1–11, Amendments 1–4, notes of 2026-12-24 and the Outcome section). The measured numbers come from `docs/evidence/m9/` (`day4_dev/` and `router_gate/`). This report adds no new measurement.

M9's exit criterion (`docs/BUILD_ORDER.md`): "the router beats vector-only on graph-shaped queries, or the router is simplified". **Met: the router is simplified.** The router failed its pre-registered gate, so questions use the vector path and `retrieval.router_enabled` stays false. The reranker also failed its gate. The ADR-0046 question rewrite was confirmed on the new lectures.

## 1. Summary

| Gate (pooled over L3 and L4, run once) | Result | Outcome |
|---|---|---|
| Router (decision 7): graph-shaped net ≥ +2; ordinary net ≥ −1; triggers on ≤ ⌊0.2 × ordinary⌋ | G 21: net **−1**; O 12: net 0; **3** triggers on O (limit 2) | **Not adopted**: router simplified, off by default |
| ADR-0046 confirmation (decision 8): Roman side of the pairs net ≥ 0; English net ≥ −1 | 20 pairs: **+1**; 25 English: 0 | **Confirmed** |
| Reranker (decision 9): G ∪ O net ≥ +2; G and O each ≥ −1; added p95 ≤ 1,000 ms; 0 errors | net **−2**; G **−2**, O 0; p95 **2,027 ms**; 0 errors | **Not adopted** |

Test A on the production path (R1: original question + English rewrite, RRF, today's `/ask`):

| Lecture | Windows | Recall@3, all questions | Recall@3, independent | MRR, independent |
|---|---|---|---|---|
| L3 `yt-RANHxyAvtM4` (regression trees) | 71 | 0.909 (20/22) | 0.917 (11/12) | 0.657 |
| L4 `yt-sluoVhT0ehg` (feature engineering) | 50 | 0.871 (27/31) | 0.857 (18/21) | 0.759 |
| Day 4 (dev, M5/M6 evidence, for reference) | 23 | 0.851 (40/47) | 0.833 (20/24) | not reported here |

## 2. What M9 built

All of it was built in Session 1 on synthetic fixtures. The test-question files were not opened.

- **Router** (`insightex.retrieval.router`, decision 3).
  - **Keys:** each concept node's label and aliases are keyed with `key-v1`. Keys equal to an ADR-0057 stop-list key are removed; the list is pinned by hash, and a mismatch disables the router.
  - **Matching:** every run of 1 to L consecutive words of the question and of its rewrite is keyed and compared by exact equality. The longest match wins, counted in the matched key's tokens and then its characters (the 2026-12-24 clarification); a tie uses every tied node.
  - **Merge:** the chosen nodes' windows, in time order, become a third RRF ranking (k = 60) next to the original and the rewrite.
  - **No match:** the code path is the ADR-0047 one, bit for bit. Tests on synthetic data and a 47-question replay test check this; the replay was not run in M9, but the Day 4 dev run confirmed the same thing on real data.
  - **Not used:** `support`, model relations, the GPU.
- **Exposure:** `graph: {"state"}` on the lecture documents and `route` (`vector` or `merge`) on `/ask`. The `insightex.ask` log line gains `route`, `matched_nodes`, `rerank_ms` and `rerank_error`. There are no labels anywhere and no graph endpoint (decision 2).
- **Reranker** (`insightex.retrieval.rerank`, decision 9).
  - **Model:** `BAAI/bge-reranker-v2-m3`, revision `953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e`, CPU fp32, loaded at API startup when enabled.
  - **Pairs:** (rewrite or original, window text), the window side truncated so each pair fits 1,024 tokens.
  - **Ranking:** the top 10 of the fused ranking are re-sorted by the model's logit with a stable sort, then de-duplicated, then the top 3 taken. A scoring error keeps the fused order.
- **Evaluation:** `insightex route-eval` runs one arm through the production `ask` code with recorded rewrites:
  - R0: original only;
  - R1: original + rewrite;
  - R2: R1 + router;
  - RR: R1 + reranker.

  `tools/eval_retrieval/m9_router.py` records the rewrites once (G5 settings), runs the arms and scores the gates and diagnostics, pooled. It refuses:
  - any lecture other than Day 4, L3 and L4;
  - a test lecture without its questions tag, or whose `questions.json` differs from the tagged file;
  - any arm on a test lecture before `m9-router-frozen`, and the reranker arm before `m9-reranker-frozen`;
  - a gate that leaves out a frozen test lecture.
- **Quality checks on the build:**
  - The tests caught one bug before any data existed (`all(rules)` iterated the dict's keys, so every gate would have read "adopted").
  - An independent review of the gate code against ADR-0061 found no arithmetic error. It found two guard gaps, both fixed with tests: a gate could pool a subset of the frozen lectures, and a twin pair without exactly one Roman Urdu side would silently drop out of decision 8.

## 3. Procedure (decision 10, in order)

1. ADR-0061 accepted (20 Dec). L3 and L4 chosen, language confirmed by listening, ingested with `--hold-extract` (Amendment 1, 22 Dec). Questions written, spans checked, frozen at `7053700` (Amendments 2–4, 23 Dec).
2. Session 1 build (24 Dec). Day 4 shapes tagged before any router output (`b4ac793`; mechanical rule applied by the formatting Claude Code session, accepted by Bilal).
3. Day 4 dev run: router and then reranker, both bug checks that decide nothing (section 5).
4. Router frozen: tag `m9-router-frozen` (`b9f935c`), with no change after the Day 4 run.
5. `check_ollama_frozen.py` OK. Holds released; extraction and graph ran once per lecture through the unchanged production stages:
   - L3: 71 of 71 windows valid, 111 model concepts, 57 nodes, graph valid.
   - L4: 50 of 50 windows valid, 85 concepts, 47 nodes, graph valid.
   - Only counts were looked at.
6. 53 rewrites recorded once (all usable, none over 2 s; median 0.45 s, p95 0.88 s).
7. R0, R1 and R2 run once per lecture; decisions 7 and 8 scored once.
8. Reranker built and run on Day 4 as a bug check. Then tag `m9-reranker-frozen` (`6a13d96`), RR run once per lecture, decision 9 scored once.

No setting was changed after any test-lecture output existed.

## 4. Test results (L3 + L4, pooled; each scored once)

### 4.1 Router (decision 7)

- **Sets:** G is 21 graph-shaped independent questions (L3 10, L4 11). O is 12 ordinary independent questions (L3 2, L4 10). Twins never count.
- **Hits at 3:** G: R1 19, R2 18. O: 10 for both.
- **Wins and losses:** on G, 0 wins and 1 loss (L3-G02); on O, 0 and 0.
- **Triggers:** G 18 of 21 (0.86), O 3 of 12 (0.25: L3-O02, L4-O07, L4-O09), twins 13 of 20.
- Of the 21 triggered independent questions, 1 lost and 20 tied.
- **Per lecture** (reported, never decides): L3 G −1, O 0; L4 G 0, O 0.
- **Power:** pooled G is 21, at least the Amendment 2 minimum of 20, and two lectures were pooled. So decision 7's "underpowered" statement does not apply, and this is a real negative result at this size.

**Diagnostics** (reported, never gating):
- **First-hit rank:** over the triggered questions it got worse with the router. G (18): R1 1.44 → R2 1.83. O (3): 2.00 → 2.33. No question had no hit at any rank.
- **Fixability of R1's misses:** all four R1 misses were untriggered, and each was "reachable by another node". G: L3-G03, L4-G10. O: L4-O03, L4-O08. A node of the graph mentions the right window, but the question did not name it. No miss was "reached" or "unfixable".

**Why it failed (reading of the counts, not a measured cause):**
- **Little headroom.** The vector path already hit 19 of 21 graph-shaped questions, so +2 needed both of the 2 misses fixed and no loss. Neither miss triggered the router.
- **Noise on ordinary questions.** 3 ordinary questions matched a node key, although an ordinary question names no concept by definition. Words in the questions matched extracted labels that are not the concept the question asks about, which is the risk the trigger limit was there to catch.

### 4.2 ADR-0046 confirmation (decision 8)

R1 against R0:
- **Roman Urdu side of the 20 pairs:** 1 win (L3-O01), 0 losses, net **+1**.
- **25 English independent questions:** net **0**.
- **G4-style comparison under R1:** each Roman Urdu side against its English partner over the 20 pairs gives 0 Roman wins and 0 Roman losses.

**ADR-0046 is confirmed and is no longer provisional.** This is the "does not hurt" bar (decision 8), not ADR-0046's adoption bar.

### 4.3 Reranker (decision 9)

Arm A is R1, because the router is off. Arm B is RR.
- **Hits at 3:** G: R1 19, RR 17. O: 10 for both.
- **Losses:** L3-G02 and L4-G04, with no wins. Net on G ∪ O **−2**, on G **−2**, on O 0. Twins −2: the twins of the same two questions.
- **MRR:** G 0.734 → 0.727; O 0.700 → 0.784. Reported only.
- **Added time per question** (scoring 10 pairs), over 53 questions: median 1,768 ms, **p95 2,027 ms**, max 2,135 ms. Errors 0.
- **Memory:** process RSS after loading the question encoder and the reranker was 3,784 MiB.
- **Rules:** 1, 2 (on G) and 3 fail, so the reranker is **not adopted**.
- **Speed is a CPU cost:** on Day 4, scoring 10 pairs of about 120 tokens alone takes about 1.45 s with 10 torch threads, fp32 and the model in eval mode. The latency limit fails independently of the quality result.

## 5. Day 4 dev runs (dev data, decide nothing)

- **Rewrites:** the 47 rewrites recorded for M9 are identical to the G5 rewrites.
- **Reproduction:** R0 and R1 reproduce `g5_A_original.json` and `g5_B_fused.json` exactly (top 10 and scores). R2 equals R1 bit for bit on the 20 untriggered questions.
- **Router:**
  - Triggers: G 13 of 17, O 0 of 7.
  - G: 1 win (A28), 1 loss (A07), net 0.
  - First-hit rank over triggered G: 2.00 → 2.85.
- **Reranker:**
  - Net +2 (A23, A28; no losses), but added p95 2,173 ms.
  - The rank-4 misses that motivated it were only partly fixed: A23 was, A03 and A12 were not.
  - On the test lectures, the +2 did not carry over (−2).
- **The dominant-concept failure mode.** On Day 4, 13 of the 27 router triggers brought in one node that is mentioned in 12 of the lecture's 23 windows.
  - A third ranking that covers half the lecture adds little evidence and can push a correct vector hit out of the top 3 (A07). Over-labelled extraction (about 1.9 model concepts per window against 0.72 in gold) makes such broad nodes likely.
  - Bilal decided (24 Dec) that this is the expected failure mode, and that no frequency cap is added because Day 4 is too small to set one. **A cap is a candidate for a later ADR, evaluated on a new lecture.**
  - On L3 and L4 no node was that broad: the largest graph ranking was 4 of 71 windows on L3 and 11 of 50 on L4. The router still did not help.

## 6. Amendments, departures and disclosures

**ADR-0061 amendments:**
- **Amendment 1 (22 Dec): CampusX as a reused speaker for L3 and L4.** CampusX is the speaker of Day 4, the dev lecture, so both test lectures share the dev lecture's speaker and the pooled gate rests on that one speaker. Two candidates were dropped before ingest on the topic rule: overfitting, and PCA. A question rule was fixed before writing: no L3 question on overfitting or underfitting, and no L4 question on PCA.
- **Amendment 2 (23 Dec): roles and the graph-shaped minimum.**
  - The graph-shaped minimum fell from 15 to 6 per lecture, and 20 pooled.
  - Claude recorded L3's first six graph-shaped questions, and so saw them before the router freeze. The router rule had been fully fixed on 20 Dec with no tunable, so this exposure cannot have shaped it.
- **Amendment 3 (23 Dec): writers, shapes, estimated ends, twins.**
  - Every question in both lectures comes from Bilal's notes. The planned role of Fatima writing the ordinary questions was not followed.
  - Shapes were assigned mechanically by Claude (claude.ai), and one yes/no question was dropped.
  - Twins marked [CT] were translated by Claude (claude.ai). The twins used in decision 8 are therefore machine translations, not a person's own phrasing.
  - The ordinary minimum fell to 2 per lecture and 12 pooled.
  - Claude Code formatted the files in a separate session and saw every question.
- **Amendment 4 (23 Dec): span check by Claude from the transcript.** It replaced Fatima's check.
  - Claude adjusted only the edges of spans the writer set: estimated ends were set, and starts were moved only if they were more than 10 s off. No spans were added. **There was no second human span check.**
  - Rule 8 split spans longer than 60 s into equal parts of at most 30 s, because a 30 s window could never hit them. A long explanation is easier to hit than a short span, equally for every arm.
- **Notes of 24 Dec:**
  - Decision 3 clarified: longest match counts key tokens.
  - The stop list was pinned as frozen config.
  - Every arm on a test lecture needs the router freeze, which is stricter than decision 10's wording.
  - Decision 8 scores the Roman Urdu side of each pair.
  - The Day 4 decision (above), the reranker download and its build details.
  - **Reranker latency was measured in the `route-eval` process, not in the running API process.** It is the same code with the same two models loaded the same way, but it is a departure from decision 9's wording.

**Question exposure in the router-building session (Claude Code, 24 Dec):**
- It did not open any `questions.json` or the span-check log before `m9-router-frozen`.
- After the freeze, the harness read the question files to score them. Claude saw question ids and counts but no question text, rewrite or label.
- The L3 and L4 graphs were read only for counts.

**Day 4 shapes** were tagged before any router output existed (`b4ac793`). The formatting Claude Code session applied the Amendment 3 mechanical rule (a question that names a concept is graph-shaped; a twin takes its partner's shape). Bilal skimmed the resulting list and accepted it.

## 7. Limitations

1. **Two test lectures, one speaker**, the speaker of the dev lecture (Amendment 1 point 3). Bilal has read Day 4's labels and graph. Scores may be slightly optimistic, which would only favour the router and the reranker, and both failed.
2. **Small sets.** 21 graph-shaped and 12 ordinary questions, so one flip moves Recall@3 by 5 to 8 points. The router could have won at most +2 on G, because the vector path missed only 2.
3. **The question writer knows Gemma's naming habits** (Limitation 1), which could favour the router. It did not help.
4. **Spans were checked by Claude, not by a second person** (Amendment 4), and long spans were split (rule 8).
5. **The twins used for ADR-0046 are Claude translations** (Amendment 3 point 4).
6. **Rewrites were replayed into every arm.** In real use, fallbacks (`llm_not_loaded`, `gpu_busy`) leave the router and the reranker with the original question alone, which was not measured (Limitation 3).
7. **The reranker gate reused the router gate's questions** after the router result was known (decision 9, Limitation 5). Its latency was measured outside the API process (section 6).
8. **ADR-0043 and ADR-0045** were applied unchanged on L3 and L4 and gave Recall@3 0.909 and 0.871. No alternative configuration was compared on these lectures, so this confirms the configuration still works, not that it is the best one.
9. **Router simplified does not mean the graph is useless.** The graph stays for F5 and F9. Its nodes are over-labelled, and neither `support` nor relations were tried as a filter (decisions 3 and 4).

## 8. What M10 inherits

- **Production retrieval** is unchanged from M6: original + English rewrite, RRF k = 60, de-duplicate, top 3.
  - The router and the reranker exist in code with tests, are off by default, and need a new ADR plus a passing evaluation on a new lecture to be turned on.
  - The `/ask` response carries `route` (always `vector` while the router is off). Lectures carry `graph.state`.
- **Lectures:** L3 and L4 are used up for M9. Day 4 stays dev data. The fresh lecture, L2, the held-out lecture and `yt-B7TQYJLfYZQ` are spent or unsuitable as before. Any later retrieval claim needs a new lecture.
- **Open candidates (later ADRs, new lectures):**
  - a router frequency cap;
  - a rewrite prompt v2 (ADR-0046 "Known prompt issues");
  - any faster reranker.
- **Test C moved to M17** (decision 11).

## 9. Evidence

- `docs/evidence/m9/day4_dev/`: rewrites, R0, R1, R2 and RR runs, `gate_dev.json`, `gate_dev_reranker.json`, README.
- `docs/evidence/m9/router_gate/`: rewrites, R0, R1, R2 and RR runs per lecture, `gate.json`, `gate_reranker.json`, README with the stage keys and counts.
- **Tags:**
  - `m9-yt-RANHxyAvtM4-questions-frozen` and `m9-yt-sluoVhT0ehg-questions-frozen` (`7053700`);
  - `m9-router-frozen` (`b9f935c`);
  - `m9-reranker-frozen` (`6a13d96`).
- `docs/adr/0061-m9-router-gates-and-test-lectures.md` (Outcome section).
