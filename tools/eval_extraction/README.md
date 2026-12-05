# tools/eval_extraction

**Purpose:** Evaluation of LLM concept extraction quality.

**Where it lives:** the M7 scorer and the blind adjudication sheet were built inside `tools/label_concepts/` (Session 2a, 17 Oct 2026) because they reuse its matching code and gold files: `label_concepts.py score|compare|adjudication-sheet|adjudicate` (`scoring.py`, `adjudication.py`). The model runs they score are written by `insightex extract-eval run` (`backend/src/insightex/extract/`). See `tools/label_concepts/README.md`.

This folder held nothing else until the extraction-improvement round (below).

**Since 5 Dec 2026:** `xi_score.py`, the pooled scorer of the extraction-improvement round (ADR-0060, Proposed). `score` (string rule pooled over the 108 dev windows, per-lecture breakdown, concepts per window; `--lenient` refused until the lenient rule is approved), `compare` (the adoption rule), `calibrate` (gold-only evidence for the lenient rule). Reuses `tools/label_concepts` (matching, scoring); never imports `backend/`. Tests in `tests/` (run with the suite).
