# m8_verify

Checks of the production `graph` stage (ADR-0059 decision 10) on the **Day 4 dev lecture only**
(`sha256-de27cb67c2acbedebd0c2c7416932b8a`). Every other lecture is refused before any command runs: the held-out
lecture is never used, and the fresh lecture and L2 are scored only through `tools/cluster_concepts`.

It also refuses to start until the tag `m8-canonicaliser-frozen` exists: before the freeze, the graph stage is
skipped on every lecture (`graph.frozen_config_sha256` is null), so there is nothing to check.

Standalone: it runs the `insightex` CLI and `tools/cluster_concepts check-graph` as subprocesses and reads published
files. It imports nothing from `backend/` and never writes into a workspace.

## Checks

1. **freeze:** the tag exists, and `graph.frozen_config_sha256` in `config/default.yaml` equals `insightex graph-eval config-hash`.
2. **published graph:** the manifest's `graph` entry has `graph.json` and `graph_run.json`; graph.json's config hash equals the frozen one; its extraction sha256 and key equal the published extraction's.
3. **decision 10 checks:** `check-graph` with the lecture's `windows.json` passes.
4. **relation switch off:** no `model_relation` edge, and `model_relations_used` is 0.
5. **GPU lease free:** `insightex gpu status` says `state: free`.
6. Optional, `--readd FILE`: `insightex ingest-file FILE` runs again; the graph key and graph.json bytes are unchanged (a cache hit). This needs a running worker.

Output: one line per check (`[ok]` or `[FAIL]`), counts and hashes only, never a label. Results go to
`docs/evidence/m8/m8_verify_<UTC stamp>.json`. Exit codes: 0 all passed, 1 a check failed, 2 refused.

## Run (after the canonicaliser freeze, Session 4)

```bash
python3 tools/m8_verify/m8_verify.py [--readd <Day 4 video file>]
```

Tests (synthetic workspace, fake CLI): `tools/m8_verify/tests`, run with the suite.
