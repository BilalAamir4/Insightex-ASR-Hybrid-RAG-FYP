"""The ADR-0061 decision 9 reranker logic with a fake scorer (no model is loaded)."""

from __future__ import annotations

import numpy as np
import pytest

from insightex.core.config import load_settings
from insightex.index.store import load_index, write_index
from insightex.retrieval import ask as ask_flow
from insightex.retrieval import rerank as rr
from insightex.retrieval import search as s
from insightex.retrieval.rewrite import FallbackReason, RewriteOutcome
from insightex.windows.build import build_windows

SEGS = [{"id": i + 1, "start": i * 10.0 + 1.0, "end": i * 10.0 + 9.0, "text": f"seg{i}"} for i in range(36)]


@pytest.fixture
def index(tmp_path):
    windows = build_windows(SEGS, window_s=30, stride_s=30, duration_s=360)  # 12 windows
    write_index(tmp_path, windows, np.eye(12, dtype=np.float32), {"model": {"repo": "x", "revision": "y"}})
    return load_index(tmp_path)


def by_text(scores: dict[str, float], calls=None):
    def score(query, texts):
        if calls is not None:
            calls.append((query, list(texts)))
        return [scores.get(t, 0.0) for t in texts]
    return score


def test_settings_are_the_pre_registered_ones():
    r = load_settings().retrieval
    assert (r.reranker_enabled, r.reranker_repo, r.reranker_revision, r.reranker_max_length, r.candidates) == (
        False, "BAAI/bge-reranker-v2-m3", "953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e", 1024, 10)


def test_only_the_top_candidates_are_re_sorted(index):
    ranked = [(w, 1.0 - w / 100) for w in range(12)]
    texts = {w["id"]: w["text"] for w in index.windows}
    out = rr.apply(ranked, index.windows, "q", by_text({texts[9]: 5.0, texts[11]: 9.0, texts[3]: 4.0}), 10)
    assert [w for w, _ in out.ranked] == [9, 3, 0, 1, 2, 4, 5, 6, 7, 8, 10, 11]  # 11 is below rank 10: cannot enter
    assert out.error is None and out.ms is not None and out.ranked[10:] == ranked[10:]


def test_ties_keep_the_fused_order(index):
    ranked = [(w, 0.0) for w in (4, 2, 7, 1)]
    assert [w for w, _ in rr.apply(ranked, index.windows, "q", by_text({}), 10).ranked] == [4, 2, 7, 1]


def test_an_error_keeps_the_fused_ranking(index):
    ranked = [(w, 0.0) for w in range(12)]

    def boom(query, texts):
        raise RuntimeError("x")

    out = rr.apply(ranked, index.windows, "q", boom, 10)
    assert out.ranked == ranked and out.error == "RuntimeError"
    bad = rr.apply(ranked, index.windows, "q", lambda q, t: [1.0], 10)
    assert bad.ranked == ranked and bad.error == "ValueError"


def _enc(text):
    v = np.zeros((1, 12), dtype=np.float32)
    v[0, 0] = 1.0
    return v


def test_ask_reranks_with_the_rewrite_as_query_then_dedupes_top_3(index):
    settings = load_settings()
    calls = []
    texts = {w["id"]: w["text"] for w in index.windows}
    scorer = by_text({texts[5]: 3.0, texts[8]: 2.0}, calls)
    out = ask_flow.ask(settings, index, "orig", encode=_enc, rewriter=lambda q: RewriteOutcome("rw", None, 1.0),
                       reranker=scorer)
    plain = ask_flow.ask(settings, index, "orig", encode=_enc, rewriter=lambda q: RewriteOutcome("rw", None, 1.0))
    assert calls[0][0] == "rw" and len(calls[0][1]) == 10
    assert calls[0][1] == [index.windows[w]["text"] for w, _ in plain.ranked[:10]]
    want = rr.apply(plain.ranked, index.windows, "rw", by_text({texts[5]: 3.0, texts[8]: 2.0}), 10).ranked
    assert out.ranked == want and out.citations == ask_flow.citations_from(settings, index, want)
    assert out.rerank_ms is not None and out.rerank_error is None and plain.rerank_ms is None
    no_rw = []
    ask_flow.ask(settings, index, "orig", encode=_enc,
                 rewriter=lambda q: RewriteOutcome(None, FallbackReason.LLM_NOT_LOADED, None), reranker=by_text({}, no_rw))
    assert no_rw[0][0] == "orig"


def test_without_a_reranker_nothing_changes(index):
    settings = load_settings()
    a = ask_flow.ask(settings, index, "q", encode=_enc, rewriter=lambda q: RewriteOutcome(None, None, None))
    first = s.rank_all(index, _enc("q"))
    assert [w for w, _ in a.ranked] == [h.window_id for h in first] and a.rerank_error is None
