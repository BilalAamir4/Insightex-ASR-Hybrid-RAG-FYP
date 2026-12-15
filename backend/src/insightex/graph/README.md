# insightex.graph

**Purpose:** the M8 lecture graph (ADR-0059): canonical concept nodes, window nodes and `mentioned_in` edges, written as `graph.json`.

**Model used:** arms B and C: BGE-M3 (`graph.canonicaliser.encoder_*`) on the CPU in fp32; arm C: Gemma 4 E4B (the frozen extraction model) to confirm candidate pairs.

**Feature numbers:** used by F5, F9, F10 and the M9 router.

**Files:**
- `graph.schema.json`, `graph_schema.py`: graph schema v1 and its standard-library validator (decision 10 checks, Amendment 3 `support`), the arm A key rule `key-v1` and the Latin-script test. Byte-identical copies in `tools/cluster_concepts/`; `backend/tests/unit/test_graph_schema.py` keeps them equal (Session 1).
- `canonicalise.py`: items, arms 0/A/B/C and node names (decisions 1, 4 and 6); pure functions, no I/O (Session 2).
- `confirm.py`: arm C confirmation calls with the frozen prompt, one retry, a reply cache (Session 2).
- `config.py`: the `graph.canonicaliser` hash (decision 5).
- `stage.py`, `build.py`: the `graph` stage (Session 3) and the pure `graph.json` writer; `graph_summary` for M9.
- `eval.py`, `cli.py`: `insightex graph-eval run|config-hash`, the comparison runner for Session 4; writes `m8-nodes-v1` files for `tools/cluster_concepts score` and a counts-only `run.json`.

**Status:** Sessions 1 and 2 done (13 and 15 Dec 2026, synthetic fixtures only). Session 3 done (15 Dec 2026): the `graph` stage runs after `extract` but is skipped until the Session 4 freeze pins `graph.frozen_config_sha256`. The arm C confirmation prompt is approved and pinned (15 Dec 2026); arm C refuses any other prompt hash.
