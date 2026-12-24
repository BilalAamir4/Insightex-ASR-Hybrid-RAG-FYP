"""Question -> citations (ADR-0047): rewrite, search both ways, fuse, de-duplicate, take the top few.

With a prepared graph (the M9 router, ADR-0061 decision 3), a question or rewrite that names a concept adds that
concept's windows as a third RRF ranking (`route` "merge"); otherwise the path is exactly the ADR-0047 one
(`route` "vector"). Pure of the web layer: the caller supplies the encoder lock, the rewriter and the graph.
Nothing here logs the question.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from insightex.core.config import Settings
from insightex.index.store import LectureIndex
from insightex.retrieval import rerank as rr
from insightex.retrieval import router as rt
from insightex.retrieval import search as s
from insightex.retrieval.rewrite import RewriteOutcome


@dataclass(frozen=True)
class Citation:
    rank: int
    start: float  # window start, seconds
    end: float  # window end, seconds
    seek_s: float  # start of the first transcript segment inside the window (ADR-0044)


@dataclass(frozen=True)
class AskResult:
    citations: list[Citation]
    rewrite: RewriteOutcome
    search_ms: float
    ranked: list[tuple[int, float]]  # the full ranking the citations come from: (window id, score), best first
    route: str = rt.ROUTE_VECTOR  # "merge" when the router added a graph ranking (ADR-0061 decision 2)
    match: rt.RouteMatch = rt.NO_MATCH  # the chosen concepts (positions only) and the graph ranking
    rerank_ms: float | None = None  # time the reranker took (ADR-0061 decision 9); None without the reranker
    rerank_error: str | None = None  # exception type when the reranker failed (the fused order was kept)


def citations_from(settings: Settings, index: LectureIndex, ranked: list[tuple[int, float]]) -> list[Citation]:
    """De-duplicate the ranking, then take the top `retrieval.citations` (ADR-0043)."""
    hits = [s.Hit(r, wid, index.windows[wid]["start"], index.windows[wid]["end"], score) for r, (wid, score) in enumerate(ranked, start=1)]
    kept = s.dedupe(hits, settings.retrieval.dedupe_min_overlap_s)[: settings.retrieval.citations]
    out = []
    for h in kept:
        w = index.windows[h.window_id]
        out.append(Citation(h.rank, w["start"], w["end"], max(w["first_segment_start"], w["start"])))
    return out


def ask(settings: Settings, index: LectureIndex, question: str, *, encode: Callable[[str], Any],
        rewriter: Callable[[str], RewriteOutcome], graph: rt.RouterGraph | None = None,
        reranker: rr.Scorer | None = None) -> AskResult:
    """`encode(text)` returns a (1, dim) unit vector (the caller serialises access to the model); `rewriter(question)`
    returns the rewrite or the reason there is none. `graph`: the router's prepared graph, or None (router off, or
    the lecture's graph is not `done`): then nothing below differs from ADR-0047. `reranker`: the decision 9 scorer,
    or None (off): it re-sorts the top `retrieval.candidates` windows of the final ranking before de-duplication,
    with the rewrite as its query when there is one."""
    outcome = rewriter(question)
    t0 = time.perf_counter()
    original = s.rank_all(index, encode(question))
    rankings = [[h.window_id for h in original]]
    scores = {h.window_id: h.score for h in original}
    if outcome.rewrite is not None:
        rewritten = s.rank_all(index, encode(outcome.rewrite))
        rankings.append([h.window_id for h in rewritten])
        ranked = s.fuse(rankings, settings.retrieval.rrf_k)
    else:
        ranked = [(wid, scores[wid]) for wid in rankings[0]]
    found = rt.NO_MATCH
    if graph is not None:
        found = rt.match(graph, [question] if outcome.rewrite is None else [question, outcome.rewrite])
        if found.triggered:  # original, rewrite (if any), graph: summed in that order
            ranked = s.fuse([*rankings, found.ranking], settings.retrieval.rrf_k)
    rerank_ms = rerank_error = None
    if reranker is not None:
        query = question if outcome.rewrite is None else outcome.rewrite
        res = rr.apply(ranked, index.windows, query, reranker, settings.retrieval.candidates)
        ranked, rerank_ms, rerank_error = res.ranked, res.ms, res.error
    cites = citations_from(settings, index, ranked)
    route = rt.ROUTE_MERGE if found.triggered else rt.ROUTE_VECTOR
    return AskResult(cites, outcome, (time.perf_counter() - t0) * 1000, ranked, route, found, rerank_ms, rerank_error)
