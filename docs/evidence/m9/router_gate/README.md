# M9 router gate and ADR-0046 confirmation on the test lectures (ADR-0061 decisions 7 and 8, steps 6 to 8)

Run once on 2026-12-24 after tag `m9-router-frozen` (`b9f935c`). Pooled over every frozen test lecture: L3 `yt-RANHxyAvtM4` and L4 `yt-sluoVhT0ehg` (tags `m9-<id>-questions-frozen`; `questions.json` byte-identical to the tagged files, checked by the harness). **No change was made after seeing these results, and L3 and L4 are now used up for M9 (decision 5).** This file has counts and question ids only: no question text, rewrite or label.

## Step 6: hold released, extraction and graph once each

- `check_ollama_frozen.py` printed OK before the release. Then `insightex extract-hold release` on both, and one re-add of each link (language `hindi`). Fetch, normalise, ASR and index came from cache; `extract` and `graph` ran once through the production stages, unchanged.

| | L3 | L4 |
|---|---|---|
| Windows (index key) | 71 (`62d82a9d00eb3e62`) | 50 (`e4c7315aeb870ca1`) |
| Extraction key, windows valid / failed | `a0744a659af12812`, 71 / 0 | `b5432c3f14d83ec9`, 50 / 0 |
| Model concepts (sum over windows) | 111 | 85 |
| Graph key, state | `e4d1df9b09e9bff3`, done | `4a5b5467283f1d95`, done |
| `validate_graph` against windows.json | valid | valid |
| Canonicaliser | arm B, τ 0.95, frozen config hash matches | same |
| Items / nodes / mention edges | 60 / 57 / 111 | 50 / 47 / 85 |
| Windows mentioned by some node | 59 of 71 | 48 of 50 |
| Most windows for one node | 13 | 11 |
| Model relations seen / used | 24 / 0 | 10 / 0 |

## Step 7: rewrites, recorded once (`rewrites/<lecture>.json`)

These were recorded with G5's settings (qwen3.5:latest, prompt `edac0394…2744e`, `num_ctx` 8192, `num_predict` 64, seed 42, one warm-up call, no timeout).
- **L3:** 22 calls; L4: 31 calls. All 53 usable; 0 over 2 s or unusable.
- **Latency:** median 0.452 s, p95 0.880 s pooled.

## Step 8: arms (`runs/<lecture>/R0.json`, `R1.json`, `R2.json`) and scores (`gate.json`)

Bug checks passed on both lectures:
- All three arms used the same index.
- R2 equals R1 exactly on every non-triggered question.
- Every ranking holds all windows, and graph rankings are in time order.
- Every trigger matched exactly 1 node.

Sets (pooled): G 21 graph-shaped independent questions (L3 10, L4 11); O 12 ordinary (L3 2, L4 10); 20 twin pairs; 25 English independent questions.

### Hits at 3, pooled

| Arm | G (21) | O (12) | Roman side of pairs (20) | English (25) |
|---|---|---|---|---|
| R0 | 19 | 9 | 17 | 22 |
| R1 | 19 | 10 | 18 | 22 |
| R2 | 18 | 10 | 17 | 21 |

### Decision 7: the router gate (R2 against R1, pooled)

| Rule | Result | Holds? |
|---|---|---|
| 1. G: wins − losses ≥ +2 | 0 wins, 1 loss (L3-G02): **−1** | **no** |
| 2. O: wins − losses ≥ −1 | 0 wins, 0 losses: 0 | yes |
| 3. Triggers on O ≤ ⌊0.2 × 12⌋ = 2 | **3** (L3-O02, L4-O07, L4-O09) | **no** |

**The router is not adopted.** `retrieval.router_enabled` stays `false`, the default, and the code and tests stay (decision 7). The pooled graph-shaped count is 21, at least the minimum of 20 (Amendment 2), and two lectures are pooled, so decision 7's underpowered statement does not apply.

**Per lecture (reported, never decides):**
- L3: G net −1, O net 0; triggers G 8/10, O 1/2, twins 8/10.
- L4: G net 0, O net 0; triggers G 10/11, O 2/10, twins 5/10.

**Trigger rates (pooled):** G 18/21 (0.857), O 3/12 (0.25), twins 13/20 (0.65).

**Triggered questions:**
- G: 18 triggered, 1 loss (L3-G02), 17 ties.
- O: 3 triggered, all ties.

**Graph ranking sizes of the 34 triggers** (G, O and twins):
- L3: 1 to 4 windows.
- L4: 1 to 11 windows.

There is no Day 4-like half-lecture node.

**Diagnostic 1:** mean first-hit rank over the triggered questions.
- G (18): R1 1.44, R2 1.83.
- O (3): R1 2.00, R2 2.33.
- No question has no hit at any rank.

**Diagnostic 2:** fixability of the R1 misses.
- G (2 misses, neither triggered): L3-G03 and L4-G10 are reachable by another node.
- O (2 misses, neither triggered): L4-O03 and L4-O08 are reachable by another node.
- No miss is reached or unfixable.

The router can win only on R1 misses. R1 missed 2 of 21 G questions, so the most rule 1 could reach on this set is +2, and only with both fixed and no loss.

### Decision 8: ADR-0046 confirmation (R1 against R0, pooled)

| Rule | Result | Holds? |
|---|---|---|
| 1. Roman Urdu side of the 20 pairs: wins − losses ≥ 0 | 1 win (L3-O01), 0 losses: **+1** | yes |
| 2. English independent questions (25): wins − losses ≥ −1 | 0 wins, 0 losses: 0 | yes |

**ADR-0046 is confirmed on the M9 lectures.**

- **G4-style comparison under R1:** each Roman Urdu side against its English partner over the 20 pairs gives 0 Roman wins and 0 Roman losses.
- **Rewrite latency:** reported above. There were 0 calls over 2 s or unusable, and ADR-0046's production timeout is 2 s.

## Decision 9: the reranker gate (run once, 2026-12-24, after tag `m9-reranker-frozen` `6a13d96`)

Arm A is R1, the decision 7 configuration (the router is off). Arm B is RR: R1 plus `BAAI/bge-reranker-v2-m3` @ `953dc6f6…d08d41e`, re-sorting the top 10 windows (`runs/<lecture>/RR.json`, scored in `gate_reranker.json`).
- **Inputs:** the same recorded rewrites as R1, the same indexes.
- **Bug checks passed:** in every question the reranker reordered only R1's top 10, and ranks 11 and below were unchanged.

| Rule (pooled over L3 and L4) | Result | Holds? |
|---|---|---|
| 1. G ∪ O: wins − losses ≥ +2 | 0 wins, 2 losses (L3-G02, L4-G04): **−2** | **no** |
| 2. G alone ≥ −1 and O alone ≥ −1 | G **−2**, O 0 | **no** (G) |
| 3. Added time per question, p95 ≤ 1,000 ms (all 53 questions, twins included) | median 1,768 ms, **p95 2,027 ms**, max 2,135 ms | **no** |
| 4. 0 reranker errors | 0 | yes |

**The reranker is not adopted.** `retrieval.reranker_enabled` stays `false`. No other model, candidate count or limit is tried on these questions (decision 9).

**Reported, not deciding:**
- **Hits at 3:**
  - G: R1 19 of 21, RR 17.
  - O: 10 of 12 for both.
  - Twins: R1 18 of 20, RR 16 (losses L3-G02r, L4-G04r, the twins of the two G losses).
  - English independent questions: R1 22 of 25, RR 20.
- **MRR:** G 0.734 → 0.727; O 0.700 → 0.784.
- **Memory:** the RR process's RSS after loading both models was 3,784 MiB; load and warm-up took 1.3 s (files cached).
- **Process:** latency was measured in the `route-eval` process, not the running API (ADR-0061 note of 2026-12-24).

## Limits (ADR-0061 Limitations and Amendments 1–4)

- Both lectures are CampusX, the speaker of the dev lecture Day 4 (Amendment 1 point 3).
- Every question comes from Bilal's notes (Amendment 3). The twins marked [CT] were translated by Claude.
- Spans were checked by Claude from the transcript, with no second human check (Amendment 4). Spans over 60 s were split (rule 8).
- Rewrites were replayed into every arm. In real use the router also runs without a rewrite after a fallback, and that case is not measured (Limitation 3).
- The reranker gate reuses the router gate's questions after the router result was known (decision 9 disclosure, Limitation 5).
