# insightex.retrieval

**Purpose:** Question to citations: search (`search.py`, M5), the English rewrite (`rewrite.py`, ADR-0046), the ask flow with RRF fusion and de-duplication (`ask.py`, ADR-0047) and the M9 concept-name router (`router.py`, `router_load.py`, ADR-0061 decision 3).

**Model used:** BGE-M3 on the CPU for questions; reranker: UNDECIDED (gate pre-registered in ADR-0061 decision 9).

**Router:** off by default (`retrieval.router_enabled`). When on and the lecture's graph is `done`, an exact `key-v1` match of a concept label or alias in the question or its rewrite (ADR-0057 stop-list keys excluded, longest match, ties use all) adds that concept's windows in time order as a third RRF ranking. Without a match the path is byte-identical to ADR-0047's.

**CLIs:** `insightex search` (raw rankings, `cli.py`) and `insightex route-eval` (one M9 arm with replayed rewrites, `route_eval_cli.py`), both reached by `tools/eval_retrieval`.
