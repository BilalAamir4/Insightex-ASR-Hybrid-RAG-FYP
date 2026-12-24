"""`insightex route-eval`: run one M9 arm over a lecture with replayed rewrites (ADR-0061 decisions 7, 8 and 10).

    insightex route-eval <lecture_id> --arm R0|R1|R2 --questions q.json [--rewrites rw.json] --out run.json

- R0: the original question only (no rewrite; `--rewrites` is not read).
- R1: the vector path of today's `/ask`: original + the recorded rewrite, fused (router off).
- R2: R1 + the router of decision 3, whatever `retrieval.router_enabled` says; refused unless the lecture's graph is
  `done` and the stop list has its pinned hash.
- RR: R1 + the decision 9 reranker (arm B of the reranker gate; arm A is R1, the config decision 7 chose), whatever
  `retrieval.reranker_enabled` says. The model is loaded and warmed before the first question, as at API startup;
  each result carries `rerank_ms` and `rerank_error`, and the document `reranker` (repo, revision, RSS after load).

`q.json` is a JSON list of `{"id", "question"}`; `rw.json` is `{"rewrites": [{"id", "rewrite"}]}` (`rewrite` null:
the recorded call was unusable, so the arm falls back to the original, as production would). Every arm runs through
`insightex.retrieval.ask.ask`, the code `/ask` runs, with the recorded rewrite in place of the live call.

Writes one JSON document in the `insightex search` shape (`results[].hits`: the full fused ranking, every window,
before de-duplication) plus, per question, `route`, `matched_nodes` and `graph_ranking` (window ids), and at the
top `graph` (`state`, `key`, `windows_with_any_concept`). No question text, rewrite, label or alias is written or
printed: the output is ids, times, scores and counts. Lecture guards (frozen questions, router freeze) live in
the standalone harness `tools/eval_retrieval/m9_router.py`, which calls this command.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from insightex.core.config import ConfigError, load_settings
from insightex.index.store import load_index
from insightex.jobs.workspace import Workspaces
from insightex.retrieval import ask as ask_flow
from insightex.retrieval import router_load
from insightex.retrieval import search as s
from insightex.retrieval.rewrite import FallbackReason, RewriteOutcome

ARMS = ("R0", "R1", "R2", "RR")


def _rewrites(path: str) -> dict[str, str | None]:
    rows = json.loads(Path(path).read_text(encoding="utf-8"))["rewrites"]
    return {str(r["id"]): r["rewrite"] for r in rows}


def replay(recorded: str | None) -> RewriteOutcome:
    """The outcome production would have had: the rewrite, or the original-only fallback when it was unusable."""
    if recorded is None:
        return RewriteOutcome(None, FallbackReason.UNUSABLE, None)
    return RewriteOutcome(recorded, None, None)


def _rss_mib() -> float | None:
    try:
        for line in Path("/proc/self/status").read_text().splitlines():
            if line.startswith("VmRSS:"):
                return round(int(line.split()[1]) / 1024, 1)
    except OSError:
        pass
    return None


def run(settings, workspaces: Workspaces, lecture: str, arm: str, questions: list[dict],
        rewrites: dict[str, str | None] | None, encode, reranker=None) -> dict:
    """The arm's run document. Raises ValueError for a refused run (message without question text)."""
    directory = workspaces.stage_output_dir(lecture, "index")
    if directory is None:
        raise ValueError(f"lecture {lecture!r} has no search index")
    index = load_index(directory)
    s.check_compatible(settings, index)
    state = router_load.graph_state(workspaces, settings, lecture)
    graph, gdir = None, None
    if arm == "R2":
        keys = router_load.stop_keys(settings)
        if keys is None:
            raise ValueError("the stop list does not have its pinned sha256: the router is disabled")
        gdir = router_load.graph_dir(workspaces, settings, lecture)
        if gdir is None:
            raise ValueError(f"the lecture's graph state is {state!r}, not 'done': R2 cannot run")
        graph = router_load.prepare_dir(gdir, keys, index)
        if graph is None:
            raise ValueError("the lecture's graph.json cannot be used with its index")
    rerank_info = None
    if arm == "RR":
        if reranker is None:
            raise ValueError("RR needs a reranker")
        t0 = time.perf_counter()
        reranker("warm-up", ["warm-up"])  # load and first forward pass, not timed per question
        rerank_info = {"repo": settings.retrieval.reranker_repo, "revision": settings.retrieval.reranker_revision,
                       "max_length": settings.retrieval.reranker_max_length,
                       "candidates": settings.retrieval.candidates,
                       "load_and_warm_s": round(time.perf_counter() - t0, 3), "rss_mib_after_load": _rss_mib()}
    if arm != "R0":
        missing = [q["id"] for q in questions if q["id"] not in (rewrites or {})]
        if missing:
            raise ValueError(f"{len(missing)} questions have no recorded rewrite (first id {missing[0]})")
    results = []
    for q in questions:
        rewriter = ((lambda _q: RewriteOutcome(None, FallbackReason.REWRITE_DISABLED, None)) if arm == "R0"
                    else (lambda _q, rec=rewrites[q["id"]]: replay(rec)))
        out = ask_flow.ask(settings, index, q["question"], encode=encode, rewriter=rewriter, graph=graph,
                           reranker=reranker if arm == "RR" else None)
        results.append({
            "rerank_ms": out.rerank_ms, "rerank_error": out.rerank_error,
            "id": q["id"], "rewrite_used": out.rewrite.rewrite is not None, "route": out.route,
            "matched_nodes": len(out.match.concepts), "graph_ranking": out.match.ranking,
            "hits": [{"rank": r, "window_id": wid, "start": index.windows[wid]["start"],
                      "end": index.windows[wid]["end"], "score": sc}
                     for r, (wid, sc) in enumerate(out.ranked, start=1)]})
    return {"lecture": lecture, "arm": arm, "index_config_id": index.meta.get("config_id"),
            "index_key": directory.name, "windows": index.size,
            "graph": {"state": state, "key": gdir.name if gdir else None,
                      "windows_with_any_concept": list(graph.windows_with_any_concept) if graph else None},
            "router_stop_list_sha256": settings.retrieval.router_stop_list_sha256 if arm == "R2" else None,
            "rrf_k": settings.retrieval.rrf_k, "reranker": rerank_info, "results": results}


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="insightex route-eval")
    parser.add_argument("lecture", help="workspace id of the lecture")
    parser.add_argument("--arm", required=True, choices=ARMS)
    parser.add_argument("--questions", required=True, help="JSON list of {id, question}")
    parser.add_argument("--rewrites", help="recorded rewrites {rewrites: [{id, rewrite}]} (R1, R2)")
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    if args.arm != "R0" and not args.rewrites:
        print("error: R1 and R2 need --rewrites (the recorded rewrites)", file=sys.stderr)
        return 2
    try:
        settings = load_settings()
        questions = [{"id": str(q["id"]), "question": q["question"]}
                     for q in json.loads(Path(args.questions).read_text(encoding="utf-8"))]
        rewrites = _rewrites(args.rewrites) if args.arm != "R0" else None
    except (ConfigError, OSError, ValueError, KeyError, TypeError) as exc:
        print(f"error: {type(exc).__name__}", file=sys.stderr)
        return 1
    encoder = s.QueryEncoder(settings)  # the API's setup: CPU fp32, one question at a time
    _ = encoder.encode(["warm-up"])  # loaded before the reranker, as at API startup
    reranker = None
    if args.arm == "RR":
        from insightex.retrieval.rerank import CrossEncoderScorer

        reranker = CrossEncoderScorer(settings)
    try:
        doc = run(settings, Workspaces(settings.jobs.workspaces_dir), args.lecture, args.arm, questions, rewrites,
                  lambda text: encoder.encode([text]), reranker)
    except (ValueError, s.IndexModelMismatch) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    Path(args.out).write_text(json.dumps(doc, ensure_ascii=False) + "\n", encoding="utf-8")
    merged = sum(r["route"] == "merge" for r in doc["results"])
    print(json.dumps({"arm": args.arm, "questions": len(doc["results"]), "merge": merged,
                      "rewrite_used": sum(r["rewrite_used"] for r in doc["results"]),
                      "rerank_errors": sum(r["rerank_error"] is not None for r in doc["results"])}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
