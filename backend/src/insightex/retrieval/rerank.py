"""The ADR-0061 decision 9 reranker: re-sort the top `retrieval.candidates` windows of the fused ranking.

`CrossEncoderScorer` loads `retrieval.reranker_repo` at the pinned `retrieval.reranker_revision` on the CPU in
float32 (the GPU belongs to Ollama at query time). It scores (query, window text) pairs in one forward pass; each pair
is cut to `retrieval.reranker_max_length` tokens by truncating the window text, never the query; the score is the
model's single logit.

`apply` takes the final fused ranking, scores its top `candidates` windows, sorts them by score (a stable sort, so
ties keep their fused order), and puts them back in front of the rest, which keep their fused order. A window below
rank `candidates` cannot move up. De-duplication and the top 3 are taken by the caller from the result, as without
the reranker. A scoring error leaves the fused ranking unchanged and is reported, never raised.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from insightex.core.config import Settings

Scorer = Callable[[str, list[str]], list[float]]


class CrossEncoderScorer:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._model: Any = None
        self._tokenizer: Any = None

    def load(self) -> None:
        if self._model is not None:
            return
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        from insightex.index.model import resolve_snapshot

        r = self.settings.retrieval
        path = resolve_snapshot(r.reranker_repo, r.reranker_revision)
        self._tokenizer = AutoTokenizer.from_pretrained(path)
        self._model = AutoModelForSequenceClassification.from_pretrained(path, torch_dtype=torch.float32).eval()

    def __call__(self, query: str, texts: list[str]) -> list[float]:
        import torch

        self.load()
        batch = self._tokenizer([query] * len(texts), texts, padding=True, truncation="only_second",
                                max_length=self.settings.retrieval.reranker_max_length, return_tensors="pt")
        with torch.inference_mode():
            logits = self._model(**batch).logits
        return [float(x) for x in logits.reshape(-1).tolist()]


@dataclass(frozen=True)
class RerankOutcome:
    ranked: list[tuple[int, float]]  # top `candidates` re-sorted (reranker scores), then the rest (fused scores)
    ms: float | None  # time to score the pairs (tokenise + forward), None when nothing was scored
    error: str | None  # exception type name; the ranking is then the fused one, unchanged


def apply(ranked: list[tuple[int, float]], windows: list[dict[str, Any]], query: str, scorer: Scorer,
          candidates: int) -> RerankOutcome:
    top, rest = ranked[:candidates], ranked[candidates:]
    if not top:
        return RerankOutcome(ranked, None, None)
    t0 = time.perf_counter()
    try:
        scores = scorer(query, [windows[wid]["text"] for wid, _ in top])
        if len(scores) != len(top):
            raise ValueError(f"{len(scores)} scores for {len(top)} pairs")
    except Exception as exc:  # noqa: BLE001 - a reranker failure must never fail the question
        return RerankOutcome(ranked, (time.perf_counter() - t0) * 1000, type(exc).__name__)
    ms = (time.perf_counter() - t0) * 1000
    order = sorted(range(len(top)), key=lambda i: -scores[i])  # stable: ties keep the fused order
    return RerankOutcome([(top[i][0], scores[i]) for i in order] + rest, ms, None)
