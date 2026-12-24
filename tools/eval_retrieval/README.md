# tools/eval_retrieval

**Purpose:** Retrieval evaluation. Test A (question to lecture window, gold spans in seconds) is built; Test B (concept to textbook page, +-2 pages) and Test C (English concept summaries) are planned.

**Rules:** `docs/adr/0043-m5-retrieval-gate-rules.md` (hit rule, de-duplication, net-count rule, gates G0 to G4).

**How to run (Test A):**

```bash
python tools/eval_retrieval/score.py questions                      # writes gold_questions.json from the gold file
python tools/eval_retrieval/score.py run --lecture <workspace_id> --out run.json [--device cuda]   # calls `insightex search`
python tools/eval_retrieval/score.py score --search run.json --table
python tools/eval_retrieval/score.py compare --a runA.json --b runB.json --subset g23
```

**M9 router gate (ADR-0061):** `m9_router.py` (`check`, `record-rewrites`, `run`, `gate`; see its docstring). Dev lecture Day 4 only (output marked "decides nothing"); a test lecture (`lectures/<id>/`) is refused until tag `m9-<id>-questions-frozen` exists and its `questions.json` is byte-identical to the tagged file, and every `run`/`gate` on it is refused until tag `m9-router-frozen`. Rewrites are recorded once with the G5 settings and replayed into the arms; arms run through `insightex route-eval` (production `ask` code). Nothing prints question text, rewrites or labels. Tests: `tests/` (synthetic only, in the suite's `testpaths`).

`g0_compare.py` checks the production encoder against the legacy bake-off encoder (rank order and cosine scores).

**Inputs:** `gold_spans.json` (frozen at commit `0f5e5ab`; never edited by M5; on 2026-12-23 a `shape` field, `graph-shaped` or `ordinary`, was added to every entry for M9 router development: Day 4 is dev data and never decides a gate; rule of ADR-0061 Amendment 3 point 2 applied mechanically, a question naming a concept is graph-shaped, a twin takes its partner's shape; tagged before any router output existed; no question, span or other field changed), a lecture with a search index.

**Outputs:** Recall@3 and MRR per subset, per-query hits, wins/losses/net between two configs. Gate evidence is committed under `docs/evidence/m5/`.

**Status:** Test A scorer built in M5 session A. Test B is blocked until the textbook pipeline exists (M10); Test C needs Ollama extraction.

Standalone tool: it must not import from `backend/`. It reaches production code only through the `insightex` CLI or API.
