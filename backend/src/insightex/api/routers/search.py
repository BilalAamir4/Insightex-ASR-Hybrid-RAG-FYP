"""POST /api/lectures/{id}/search: a question -> the best windows of one lecture (M5, ADR-0043, ADR-0044).

The question is encoded in this process on the CPU in float32 (`retrieval.query_*`): at query time the GPU belongs
to Ollama. The model loads on the first question and stays loaded; questions are encoded one at a time. Hits carry
times and scores only: window text is internal evidence and is never returned (ADR-0041).
"""

from __future__ import annotations

import logging
import threading
import time
from pathlib import Path

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from insightex.api.deps import settings_of, workspaces_of
from insightex.api.errors import error_response
from insightex.index.stage import IndexStage
from insightex.index.store import LectureIndex, load_index
from insightex.jobs.workspace import validate_workspace_id
from insightex.retrieval import search as s

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/lectures")

_MAX_K = 100


class SearchBody(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    k: int | None = Field(default=None, ge=1, le=_MAX_K, description="windows to return (default: retrieval.candidates)")
    dedupe: bool = Field(default=True, description="drop windows overlapping a better one (ADR-0043)")


def make_reranker(settings):
    """The process-wide reranker (ADR-0061 decision 9). Tests monkeypatch this name to avoid loading the model."""
    from insightex.retrieval.rerank import CrossEncoderScorer

    return CrossEncoderScorer(settings)


def make_query_encoder(settings) -> s.QueryEncoder:
    """The process-wide question encoder. Tests monkeypatch this name to avoid loading BGE-M3."""
    return s.QueryEncoder(settings)


class _State:
    """Per-app search state: the lazily created encoder, the lock that serialises encoding, an index cache."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.encoder = None
        self.reranker = None
        self.rerank_lock = threading.Lock()  # one reranker call at a time, apart from the encoder's lock
        self.indexes: dict[Path, LectureIndex] = {}  # keyed by the index directory, whose name holds the stage key


def _app_state(app) -> _State:
    if not hasattr(app.state, "search"):
        app.state.search = _State()
    return app.state.search


def _state(request: Request) -> _State:
    return _app_state(request.app)


def load_cached_index(app, directory: Path) -> LectureIndex:
    """The lecture's index, loaded once per index directory (its name holds the stage key, so it is never stale)."""
    state = _app_state(app)
    with state.lock:
        index = state.indexes.get(directory)
        if index is None:
            index = state.indexes[directory] = load_index(directory)
        return index


def encode_text(app, text: str):
    """The question vector, shape (1, dim). One question at a time: the model is used under the lock."""
    state = _app_state(app)
    with state.lock:
        if state.encoder is None:
            state.encoder = make_query_encoder(app.state.settings)
        return state.encoder.encode([text])


def preload_query_encoder(app) -> float | None:
    """Load the question encoder and run one question through it (API startup), so the first question does not pay for it.

    Returns the load time in seconds, or None if loading failed: the API still starts and the encoder is then created
    at the first question, which reports the failure to that caller.
    """
    state = _app_state(app)
    t0 = time.monotonic()
    try:
        with state.lock:
            encoder = make_query_encoder(app.state.settings)
            encoder.encode(["warm-up"])  # loads the weights into memory and runs the first forward pass
            state.encoder = encoder
    except Exception:  # a missing model must not stop ingestion and the library
        log.exception("could not preload the question encoder; it will load at the first question")
        return None
    return time.monotonic() - t0


def rerank_scorer(app):
    """A scorer for `ask` when `retrieval.reranker_enabled`, else None. Calls are serialised."""
    if not app.state.settings.retrieval.reranker_enabled:
        return None
    state = _app_state(app)

    def score(query, texts):
        with state.rerank_lock:
            if state.reranker is None:
                state.reranker = make_reranker(app.state.settings)
            return state.reranker(query, texts)

    return score


def preload_reranker(app) -> float | None:
    """Load the reranker and score one pair (API startup). None if loading failed (the first question retries)."""
    state = _app_state(app)
    t0 = time.monotonic()
    try:
        with state.rerank_lock:
            reranker = make_reranker(app.state.settings)
            reranker("warm-up", ["warm-up"])
            state.reranker = reranker
    except Exception:
        log.exception("could not preload the reranker; it will load at the first question")
        return None
    return time.monotonic() - t0


@router.post("/{lecture_id}/search")
def search_lecture(lecture_id: str, body: SearchBody, request: Request):
    settings, workspaces = settings_of(request), workspaces_of(request)
    try:
        validate_workspace_id(lecture_id)
        directory = workspaces.stage_output_dir(lecture_id, IndexStage.name)
    except ValueError:
        return error_response("LECTURE_NOT_FOUND", "This lecture isn't in your library.", 404)
    if directory is None:
        if workspaces.stage_output_dir(lecture_id, "normalise") is None:
            return error_response("LECTURE_NOT_FOUND", "This lecture isn't in your library.", 404)
        return error_response("LECTURE_NOT_SEARCHABLE", "This lecture isn't ready for search yet.", 409)
    state = _state(request)
    with state.lock:
        index = state.indexes.get(directory)
        if index is None:
            index = state.indexes[directory] = load_index(directory)
        try:
            s.check_compatible(settings, index)
        except s.IndexModelMismatch:
            return error_response("LECTURE_NOT_SEARCHABLE", "This lecture's search index is out of date. Add it again.", 409)
        if state.encoder is None:
            state.encoder = make_query_encoder(settings)
        vectors = state.encoder.encode([body.question])
    k = body.k or settings.retrieval.candidates
    hits = s.search(index, vectors, k)[0]
    if body.dedupe:
        hits = s.dedupe(hits, settings.retrieval.dedupe_min_overlap_s)
    return {
        "lecture_id": lecture_id,
        "index_config_id": index.meta.get("config_id"),
        "hits": [{"rank": h.rank, "window_id": h.window_id, "start": h.start, "end": h.end, "score": h.score} for h in hits],
    }
