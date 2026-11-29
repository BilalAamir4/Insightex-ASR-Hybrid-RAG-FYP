"""M7 decision (c): the post-processing stop list (ADR-0057).

Drops a concept whose label has the same matching form (`extraction_schema.normalise`, as in ADR-0048) as a label
in the frozen list file, then drops the relations left with a dropped end (`drop_dangling`). Only the label is
checked, never the aliases. Applied offline to arm B of the ADR-0057 evaluation; it is not wired into the
production `extract` stage.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from insightex.extract.calls import drop_dangling
from insightex.extract.extraction_schema import normalise


def load_stop_list(path: Path) -> frozenset[str]:
    """Matching forms of the labels in a stop-list file (one label per line; `#` comments and blank lines skipped)."""
    out = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            key = normalise(line)
            if not key:
                raise ValueError(f"stop-list line {line!r} has no letters or digits after normalisation")
            out.add(key)
    return frozenset(out)


def apply_stop_list(record: dict[str, Any], stop: frozenset[str]) -> tuple[int, int]:
    """Drop stop-listed concepts from one window record, then the relations left dangling. In place.

    Returns (concepts dropped, relations dropped). A record left with no concepts stays a valid record."""
    concepts = record.get("concepts")
    if not isinstance(concepts, list):
        return 0, 0
    kept = [c for c in concepts
            if not (isinstance(c, dict) and isinstance(c.get("label"), str) and normalise(c["label"]) in stop)]
    record["concepts"] = kept
    dropped_concepts = len(concepts) - len(kept)
    dropped_relations = drop_dangling(record) if dropped_concepts else 0
    return dropped_concepts, dropped_relations
