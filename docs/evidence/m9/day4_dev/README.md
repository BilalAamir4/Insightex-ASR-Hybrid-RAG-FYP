# M9 Day 4 dev run (ADR-0061 decision 10 step 4): a bug check that decides nothing

Run on 2026-12-24 after M9 Session 1 was merged (`90b382c`). Day 4 (`sha256-de27cb67c2acbedebd0c2c7416932b8a`) is M9 dev data (decision 5). **These numbers decide nothing** and nothing was tuned on them. No test lecture was touched, and no freeze tag was made.

## Setup

- `check_ollama_frozen.py`: OK (Ollama 0.40.2, `gemma4:e4b` digest `dc35e8d9c606`, no installer staged).
- **Rewrites** (`rewrites.json`): recorded once with `m9_router.py record-rewrites`, using G5's settings (qwen3.5:latest, prompt sha256 `edac0394…2744e`, `num_ctx` 8192, `num_predict` 64, seed 42, keep_alive 10m, one warm-up call first, no timeout).
  - 47 of 47 usable; 0 calls over 2 s or unusable.
  - Rewrite call median 0.585 s, p95 0.726 s, max 0.735 s.
  - All 47 are identical to the G5 rewrites in `docs/evidence/m6/g5_rewrites.json`.
- **Arms** (`runs/<lecture>/R0.json`, `R1.json`, `R2.json`): run with `m9_router.py run`, which calls `insightex route-eval` (production `ask` code, CPU fp32, recorded rewrites replayed).
  - Index key `9421be0f0144e186` (23 windows) for all three.
  - Graph key `1bc8845a0ebee58b`: state `done`, 16 nodes, 21 of 23 windows mentioned by some node.
- **Gate:** `gate_dev.json` from `m9_router.py gate`.

## Bug checks (all passed)

- R0's top-10 orders equal `g5_A_original.json` for all 47 questions.
- R1's top-10 orders and scores equal `g5_B_fused.json` for all 47 questions (largest score difference 0.0).
- R2 equals R1 exactly (full ranking, scores bit for bit) on the 20 questions where the router did not trigger.
- Every graph ranking is in time order, and every arm's ranking holds all 23 windows.
- Every trigger matched exactly 1 node.

## Results (dev data)

Sets: G = 17 graph-shaped independent questions, O = 7 ordinary independent questions, 23 twins (all Roman Urdu `…r`/A24–A27; the Roman side of every pair is the twin), 23 English independent questions (A01–A23).

### Hits at 3, by arm

| Arm | G (17) | O (7) | Twins (23) | English (23) |
|---|---|---|---|---|
| R0 | 15 | 6 | 17 | 20 |
| R1 | 14 | 6 | 20 | 20 |
| R2 | 14 | 6 | 19 | 19 |

### Router, R2 against R1

- **Triggers:** G 13 of 17 (0.765); O 0 of 7 (limit would be 1); twins 14 of 23 (0.609).
- **G:** 1 win (A28) and 1 loss (A07), net 0; the other 11 triggered questions tied. O: net 0.
- If this were a gate, rule 1 would fail (net 0 < +2); rules 2 and 3 would hold.
- **Graph ranking sizes:** of the 27 triggers (G and twins), 13 have a graph ranking of 12 of the 23 windows, 6 of 2 windows and 8 of 1 window.
- **Diagnostic 1:** mean first-hit rank over the 13 triggered G questions is R1 2.00 and R2 2.85; no question has no hit at any rank.
- **Diagnostic 2,** fixability of R1's misses:
  - G (3 misses): A03 and A28 reached (A28 won; A03's hit window is in the graph ranking but A03 still tied as a miss); A12 unfixable (no node mentions its hit window).
  - O (1 miss): A23 reachable by another node.

### ADR-0046 confirmation, R1 against R0 (dev data; decision 8 scores test lectures only)

- **Roman side of the 23 pairs:** 3 wins (A03r, A19r, A23r) and 0 losses, net +3.
- **English independent questions:** net 0.
- **G4-style, Roman side against its English partner under R1:** 2 Roman wins (A03r, A23r) and 2 Roman losses (A25, A22r), net 0.
- **A28,** the G5 loss, is an independent Roman Urdu question. It is in neither decision 8 set (rule 1 counts twins, rule 2 counts English independent questions), so it shows here only as R0 15 → R1 14 on G.

## Reranker dev run (decision 9, dev data, decides nothing)

Run on 2026-12-24 after the reranker was built and before tag `m9-reranker-frozen`, as decision 9 allows.
- **Run:** arm RR (R1 + `BAAI/bge-reranker-v2-m3` @ `953dc6f6…d08d41e`) in `runs/<lecture>/RR.json`, scored in `gate_dev_reranker.json`.
- **Bug checks passed:** in all 47 questions the reranker reordered only the top 10 (the same 10 windows as R1), ranks 11 and below were unchanged, and there were 0 errors.
- **Hits at 3 under RR:** G 15 of 17 (R1 14), O 7 of 7 (R1 6), twins 20 of 23 (R1 20), English 21 of 23 (R1 20).
- **RR against R1:** G and O together +2 (wins A23, A28; no losses); G +1, O +1; twins net 0 (win A22r, loss A03r). A03 and A12 stay misses.
- **Added time per question** (scoring the 10 pairs): median 2,010 ms, p95 2,173 ms, max 4,233 ms over 47 questions.
  - That is over decision 9's limit of 1,000 ms, which may not be moved after any measurement.
  - **Setup check:** torch uses 10 threads, the model is in eval mode at fp32, and Day 4's pairs are 100 to 130 tokens. Scoring 10 pairs alone takes about 1.45 s.
  - So this is the model's cost on this CPU, not a setup bug. Nothing was changed.
- **Memory:** load and warm-up took 4.3 s, and process RSS after load was 3,784 MiB (BGE-M3 and the reranker both loaded).

## Decision on this run (Bilal, 2026-12-24)

- **No change to the router; it is frozen as built.**
- **The dominant-concept effect is the expected failure mode.** On Day 4, 13 of the 27 triggers brought in one node mentioned in 12 of the 23 windows. A third ranking that covers half the lecture adds little evidence and can push a correct vector hit down (A07). Over-labelled extraction makes such broad nodes likely (ADR-0061 Context).
- **No frequency cap was added** (for example, ignoring a node mentioned in more than some share of windows). Day 4 is too small to set one, and a cap fitted on dev data would be a tunable that decision 3 does not have. **A cap is a candidate for a later ADR**, evaluated on a new lecture.

## Limits

- One lecture with 23 windows, the dev lecture; Bilal has read its model labels and graph (decision 5, Amendment 1 point 3).
- Gate-like figures above are for the bug check only. ADR-0061 states the headroom for this lecture in its Context.
