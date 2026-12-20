"""M8 Session 5: the nodes file that scores L2's published graph (ADR-0059 Amendment 1 point 4).

`graph.json` names each concept but does not list the items it was built from, and `tools/cluster_concepts score`
needs that membership (an `m8-nodes-v1` file). This script recomputes the published graph with the same code and
the same frozen settings (`GraphStage.run` in a scratch directory, BGE-M3 on CPU fp32), keeps the clusters it
names, and requires the recomputed `graph.json` to equal the published one exactly. Only then does it write the
nodes file. On any difference it writes nothing and exits 1.

    bash scripts/run_in_env.sh python docs/evidence/m8/scripts/l2_nodes_from_graph.py --lecture yt-HxdUBaCnBdE \
        --out ~/insightex-data/eval/m8/session5/nodes_L2_B_tau0.950.json

Prints counts and hashes only, never labels. Exit 0 ok, 1 mismatch or refusal.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
from pathlib import Path

from insightex.core.config import load_settings
from insightex.extract.stage import EXTRACTION_JSON
from insightex.graph import canonicalise as cz
from insightex.graph import stage as graph_stage
from insightex.graph.config import canonicaliser_sha256
from insightex.graph.eval import nodes_doc
from insightex.jobs.stages import StageContext
from insightex.jobs.workspace import Workspaces


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--lecture", required=True)
    ap.add_argument("--out", required=True, type=Path)
    a = ap.parse_args()
    if a.out.exists():
        print("refused: the output file exists (never rewritten)")
        return 1
    s = load_settings()
    c = s.graph.canonicaliser
    config_sha = canonicaliser_sha256(c)
    if config_sha != s.graph.frozen_config_sha256 or c.arm != "B":
        print("refused: the config is not the frozen arm B config")
        return 1
    ws = Workspaces(s.jobs.workspaces_dir)
    dirs = {n: ws.stage_output_dir(a.lecture, n) for n in ("extract", "index", "graph")}
    if any(d is None for d in dirs.values()):
        print("refused: missing published stage(s): " + ", ".join(n for n, d in dirs.items() if d is None))
        return 1
    published = json.loads((dirs["graph"] / graph_stage.GRAPH_JSON).read_text(encoding="utf-8"))

    captured: list[tuple[list[cz.Item], list[list[int]]]] = []
    real_name_nodes = cz.name_nodes

    def capture(items, clusters, *args, **kwargs):
        captured.append((list(items), [list(cl) for cl in clusters]))
        return real_name_nodes(items, clusters, *args, **kwargs)

    cz.name_nodes = capture
    try:
        with tempfile.TemporaryDirectory() as tmp:
            ctx = StageContext(job_id="m8-session5-l2-nodes", payload={}, workspace_id=a.lecture, settings=s,
                               staging_dir=Path(tmp), upstream={"extract": dirs["extract"], "index": dirs["index"]},
                               reporter=lambda f, m: None, stage_key="recompute", workspace_dir=None)
            graph_stage.GraphStage().run(ctx)
            recomputed = json.loads((Path(tmp) / graph_stage.GRAPH_JSON).read_text(encoding="utf-8"))
    finally:
        cz.name_nodes = real_name_nodes
    if len(captured) != 1:
        print(f"mismatch: name_nodes called {len(captured)} times")
        return 1
    if recomputed != published:
        diff = [k for k in sorted(set(recomputed) | set(published)) if recomputed.get(k) != published.get(k)]
        print(f"mismatch: the recomputed graph.json differs from the published one in: {', '.join(diff)}")
        return 1
    items, clusters = captured[0]
    extraction_sha = hashlib.sha256((dirs["extract"] / EXTRACTION_JSON).read_bytes()).hexdigest()
    doc = nodes_doc(a.lecture, extraction_sha, "B", {"tau": c.tau}, config_sha, items, clusters)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"published graph key {dirs['graph'].name}: recomputed graph.json identical; items {len(items)}, "
          f"nodes {len(clusters)}; nodes file sha256 {hashlib.sha256(a.out.read_bytes()).hexdigest()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
