# tools/cluster_concepts

**Purpose:** make the M8 duplicate reference (ADR-0059 decision 2). The tool exports a lecture's items (distinct concept labels after NFC normalisation and trimming, from a production `extraction.json`), writes an empty working file for the person who groups them, validates it and freezes it. It makes no model calls and does no canonicalisation. Grouping rules and the procedure: `docs/labelling/m8_duplicate_clusters.md`.

**Standalone:** it imports nothing from `backend/` or from `tools/label_concepts`. Input paths are passed explicitly (`--extraction`, `--windows`); the export checks every extraction window against `windows.json` and records both sha256 values and the extraction key (the stage directory name).

**Guards:**
- the held-out lecture `yt-5vqk6HnITko` is never exported;
- the fresh lecture `yt-YyXP7yCfOIU` is exported only after git tag `m8-canonicaliser-frozen` exists and its `roles.json` is recorded (ADR-0059 decision 5);
- `roles.json`, `items.json` and `frozen/<labeller>.json` are never rewritten;
- the shell prints counts and hashes only, never labels.

**Commands:** `record-roles`, `export`, `template`, `validate`, `freeze` (see the module docstring). Tests: `tools/cluster_concepts/tests` (synthetic fixtures; in `testpaths`).

Not built yet: the scorer (D and W per arm, ADR-0059 decision 3) and the agreement figure between the reference and a second clustering. Both come with M8 step 2.
