# insightex.graph

**Purpose:** the M8 lecture graph (ADR-0059): canonical concept nodes, window nodes and `mentioned_in` edges, written as `graph.json`.

**Model used:** none yet (arms B and C will use BGE-M3 on the CPU; arm C also Gemma 4 E4B).

**Feature numbers:** used by F5, F9, F10 and the M9 router.

**Status:** M8 Session 1 (13 Dec 2026): `graph.schema.json` (schema_version 1, with the Amendment 3 `support` field) and `graph_schema.py` (standard-library validator for the decision 10 checks, the arm A key rule `key-v1` and the Latin-script test). Byte-identical copies live in `tools/cluster_concepts/`; `backend/tests/unit/test_graph_schema.py` keeps them equal. The canonicaliser (Session 2) and the `graph` stage (Session 3) are not built yet.
