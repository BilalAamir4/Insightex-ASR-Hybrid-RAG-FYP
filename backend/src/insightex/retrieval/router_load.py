"""Find and prepare a lecture's graph for the M9 router (ADR-0061 decisions 2 and 3).

The graph is used only when `graph_summary` says `done` (published at the key a job would use now); any other state
means the vector path. Shared by the API (`/ask`) and the evaluation CLI (`insightex route-eval`).
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

from insightex.core.config import Settings
from insightex.graph.stage import GRAPH_JSON, GraphStage, graph_summary
from insightex.index.store import LectureIndex
from insightex.jobs.workspace import Workspaces
from insightex.retrieval import router as rt

log = logging.getLogger(__name__)


def stop_keys(settings: Settings) -> frozenset[str] | None:
    """The frozen stop list's keys, or None when its hash is not the pinned one (the router is then disabled)."""
    r = settings.retrieval
    return rt.load_stop_keys(r.router_stop_list_file, r.router_stop_list_sha256)


def graph_state(workspaces: Workspaces, settings: Settings, lecture_id: str) -> str:
    """`done`, `skipped`, `outdated` or `none` (the lecture document's `graph.state`)."""
    return graph_summary(workspaces, settings, lecture_id)["state"]


def graph_dir(workspaces: Workspaces, settings: Settings, lecture_id: str) -> Path | None:
    """The published graph directory when the state is `done`, else None."""
    if graph_state(workspaces, settings, lecture_id) != "done":
        return None
    return workspaces.stage_output_dir(lecture_id, GraphStage.name)


def prepare_dir(directory: Path, keys: frozenset[str], index: LectureIndex) -> rt.RouterGraph | None:
    """Prepare `directory/graph.json` against the index; None (vector path, error logged) if it cannot be used."""
    try:
        doc = json.loads((directory / GRAPH_JSON).read_text(encoding="utf-8"))
        return rt.prepare(doc, keys, index.windows)
    except (OSError, ValueError, KeyError, TypeError) as exc:  # GraphMismatch is a ValueError
        log.error("router not used for %s: %s", directory.name, type(exc).__name__)
        return None
