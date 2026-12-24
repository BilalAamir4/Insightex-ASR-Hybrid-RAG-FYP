"""The M9 concept-name router (ADR-0061 decision 3). Pure: no I/O apart from `load_stop_keys`.

A question that names a graph concept, directly or through its English rewrite, adds that concept's windows to the
fusion as a third ranking. Nothing else: no support, no relations, no fuzzy or embedding match, no tunable apart from
`retrieval.router_enabled` (the fusion reuses `retrieval.rrf_k`).

- **Node keys:** `key-v1` (`arm_a_key`) of each concept's label and of each alias; empty keys are ignored. Keys
  equal to the key of a line of the frozen ADR-0057 stop list are removed (the node keeps its other keys).
- **Question runs:** the original question and the rewrite (when it was used) are split into tokens with key-v1's
  own pre-steps (NFC; hyphens, underscores and slashes to spaces; Unicode punctuation removed; whitespace split).
  Every contiguous run of 1 to L tokens (L = most tokens in any node key) is keyed with `arm_a_key` and compared
  with the node keys by exact equality.
- **Longest match:** over both texts together, the matched key with the most tokens, then the most characters;
  every node under every tied key is used. (Length is the matched key's: a run with a leading article keys to the
  same name as the run without it, so the article never makes a match longer.)
- **Graph ranking:** the union of the chosen nodes' `mentioned_in` windows in ascending time (ties by window id).
  For one node this is its order of first mention; for tied nodes, time order over the union (decision 3).

Nothing here logs or returns a label, an alias or question text: callers get window ids and a node count.
"""

from __future__ import annotations

import hashlib
import logging
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from insightex.graph.graph_schema import arm_a_key

log = logging.getLogger(__name__)

ROUTE_VECTOR, ROUTE_MERGE = "vector", "merge"


def load_stop_keys(path: Path, sha256: str) -> frozenset[str] | None:
    """key-v1 keys of the stop list's label lines, or None (router disabled) when the file is unreadable or its
    sha256 is not the pinned one. Lines starting with # and blank lines are skipped, as in ADR-0057's loader."""
    try:
        raw = path.read_bytes()
    except OSError:
        log.error("router disabled: cannot read the stop list %s", path)
        return None
    if hashlib.sha256(raw).hexdigest() != sha256:
        log.error("router disabled: %s does not have the sha256 pinned in retrieval.router_stop_list_sha256 "
                  "(ADR-0061 decision 3)", path)
        return None
    keys = set()
    for line in raw.decode("utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            key = arm_a_key(line)
            if key:
                keys.add(key)
    return frozenset(keys)


def tokens(text: str) -> list[str]:
    """key-v1's pre-steps, then a whitespace split (the article drop, casefold and singular are applied per run)."""
    text = unicodedata.normalize("NFC", text)
    text = re.sub(r"[-_/]", " ", text)
    text = "".join(ch for ch in text if not unicodedata.category(ch).startswith("P"))
    return text.split()


@dataclass(frozen=True)
class RouterGraph:
    """One lecture's graph, prepared for matching. Built once per published graph.json."""

    keys: dict[str, tuple[int, ...]]  # match key -> positions of the concepts that carry it
    max_tokens: int  # L: the most tokens in any match key (0: nothing can match)
    concept_windows: tuple[tuple[int, ...], ...]  # per concept position: window ids with a mentioned_in edge
    window_start: dict[int, float]  # window id -> start, seconds
    windows_with_any_concept: tuple[int, ...]  # every window some concept mentions, ascending id (diagnostics)


class GraphMismatch(ValueError):
    """graph.json's window nodes are not the index's windows (the graph was built from another index)."""


def prepare(graph_doc: dict[str, Any], stop_keys: frozenset[str], index_windows: list[dict[str, Any]]) -> RouterGraph:
    """Match keys and window lists of a published graph. Raises GraphMismatch when its windows are not the index's."""
    windows = graph_doc["windows"]
    if len(windows) != len(index_windows) or any(
            w["index"] != n or w["start_s"] != iw["start"] or w["end_s"] != iw["end"]
            for n, (w, iw) in enumerate(zip(windows, index_windows, strict=True))):
        raise GraphMismatch(f"graph has {len(windows)} window nodes that do not match the index's {len(index_windows)}")
    window_index = {w["id"]: int(w["index"]) for w in windows}
    position = {c["id"]: n for n, c in enumerate(graph_doc["concepts"])}
    mentioned: list[set[int]] = [set() for _ in graph_doc["concepts"]]
    for e in graph_doc["edges"]:
        if e.get("type") == "mentioned_in":
            mentioned[position[e["source"]]].add(window_index[e["target"]])
    keys: dict[str, set[int]] = {}
    for n, c in enumerate(graph_doc["concepts"]):
        for name in (c["label"], *c["aliases"]):
            key = arm_a_key(name)
            if key and key not in stop_keys:
                keys.setdefault(key, set()).add(n)
    starts = {int(w["index"]): float(w["start_s"]) for w in windows}
    return RouterGraph(
        keys={k: tuple(sorted(v)) for k, v in keys.items()},
        max_tokens=max((len(k.split()) for k in keys), default=0),
        concept_windows=tuple(tuple(sorted(m, key=lambda w: (starts[w], w))) for m in mentioned),
        window_start=starts,
        windows_with_any_concept=tuple(sorted(set().union(*mentioned))) if mentioned else (),
    )


@dataclass(frozen=True)
class RouteMatch:
    concepts: tuple[int, ...]  # positions of the chosen concepts; empty: no trigger
    ranking: list[int]  # the graph ranking (window ids); empty: no trigger

    @property
    def triggered(self) -> bool:
        return bool(self.concepts)


NO_MATCH = RouteMatch((), [])


def match(graph: RouterGraph, texts: list[str]) -> RouteMatch:
    """Decision 3 over the given texts (the original question, then the rewrite when it was used)."""
    if graph.max_tokens == 0:
        return NO_MATCH
    found: set[str] = set()
    for text in texts:
        toks = tokens(text)
        for i in range(len(toks)):
            for j in range(i + 1, min(i + graph.max_tokens, len(toks)) + 1):
                key = arm_a_key(" ".join(toks[i:j]))
                if key in graph.keys:
                    found.add(key)
    if not found:
        return NO_MATCH
    best = max((len(k.split()), len(k)) for k in found)
    chosen = sorted({n for k in found if (len(k.split()), len(k)) == best for n in graph.keys[k]})
    windows = {w for n in chosen for w in graph.concept_windows[n]}
    return RouteMatch(tuple(chosen), sorted(windows, key=lambda w: (graph.window_start[w], w)))
