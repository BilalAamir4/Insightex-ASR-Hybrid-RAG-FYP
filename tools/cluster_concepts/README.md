# tools/cluster_concepts

**Purpose:** the M8 duplicate reference and its scoring (ADR-0059 decisions 2, 3 and 10; Amendments 1 to 4).
- `record-roles`, `export`, `template`, `validate`, `freeze`: export a lecture's items (distinct concept labels after NFC normalisation and trimming, from a production `extraction.json`), write an empty working file for the grouper, validate it and freeze it. Grouping rules and the procedure: `docs/labelling/m8_duplicate_clusters.md`.
- `score`: duplicate and wrong-merge counts (D, W) of canonicaliser output against the frozen reference, per lecture and summed over the lectures given (Amendment 2: W ≤ 0.05 on every lecture, never pooled).
- `agreement`: pairwise F1 over same-cluster item pairs between the frozen reference and the frozen second clustering, always with the pair counts (decision 2, Amendment 4).
- `check-graph`: the decision 10 schema checks on a `graph.json` (the M8 exit), with Amendment 3's support check.

It makes no model calls and does no canonicalisation.

**Standalone:** it imports nothing from `backend/` or from `tools/label_concepts`. `graph_schema.py` and `graph.schema.json` are byte-identical copies of `backend/src/insightex/graph/`; `backend/tests/unit/test_graph_schema.py` fails while they differ. Input paths are passed explicitly; the export checks every extraction window against `windows.json` and records both sha256 values and the extraction key (the stage directory name).

**Registry and guards** (`lectures.json`):
- only lectures listed there are exported or scored; role `tuning` (Day 4, fresh), `test` (L2, added when chosen) or `never` (held-out);
- the held-out lecture `yt-5vqk6HnITko` is always refused, whatever the registry says;
- a `test` lecture is exported and scored only after git tag `m8-canonicaliser-frozen` exists (decision 5, Amendment 1);
- every export needs the lecture's `roles.json` first;
- `score` needs the lecture's frozen reference and its `clusters_tag` (for example `m8-day4-clusters-frozen`), so no arm output is scored before the reference is frozen and tagged;
- `roles.json`, `items.json`, `frozen/<labeller>.json` and every score or agreement file are never rewritten;
- the shell prints counts, ids and hashes only, never labels.

**Nodes file** (`format` `m8-nodes-v1`), the canonicaliser output `score` reads (written by the M8 Session 2 evaluation command):

```json
{"format": "m8-nodes-v1", "lecture_id": "...", "extraction_sha256": "<as in items.json>",
 "arm": "0 | A | B | C", "params": {"tau": 0.85}, "config_sha256": null,
 "nodes": [{"node_id": "n0001", "items": ["<raw label>", "..."]}]}
```

Every item of `items.json` must be in exactly one node; members are matched after NFC normalisation and trimming. `score` refuses runs with different `arm` or `params`, because duplicate counts are summed only over one configuration.

**Commands:** see the module docstring. Tests: `tools/cluster_concepts/tests` (synthetic fixtures; in `testpaths`).
