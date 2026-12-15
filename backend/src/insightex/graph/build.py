"""Write a lecture's `graph.json` from named nodes (ADR-0059 decisions 7, 8 and 10, Amendment 3). Pure: no I/O.

Bipartite: one window node per window in the index stage's `windows.json`; one concept node per named cluster,
ordered by first appearance (window index, position) then arm A key; `mentioned_in` edges from a concept to every
window where any of its items appears. Model relations become `model_relation` edges only when
`graph.use_model_relations` is on; otherwise they are counted in `stats.model_relations_seen` and ignored.
"""

from __future__ import annotations

from typing import Any

from insightex.graph.canonicalise import Lecture, Naming, nfc_strip
from insightex.graph.graph_schema import arm_a_key

SCHEMA_VERSION = 1


def window_id(index: int) -> str:
    return f"w{index:04d}"


def concept_id(n: int) -> str:
    return f"c{n:04d}"


def build_graph(*, lecture_id: str, extraction: dict[str, Any], canonicaliser: dict[str, Any], lecture: Lecture,
                naming: Naming, windows_doc: dict[str, Any], failed_windows: int, use_model_relations: bool
                ) -> dict[str, Any]:
    """`extraction` is `{"sha256", "key"}`; `canonicaliser` is the header block of the schema."""
    windows = [{"id": window_id(int(w["id"])), "index": int(w["id"]), "start_s": float(w["start"]),
                "end_s": float(w["end"])} for w in sorted(windows_doc["windows"], key=lambda w: int(w["id"]))]
    order = sorted(range(len(naming.nodes)), key=lambda k: (naming.nodes[k].first, arm_a_key(naming.nodes[k].label)))
    node_cid: dict[int, str] = {}
    concepts: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []
    for n, k in enumerate(order, start=1):
        node = naming.nodes[k]
        cid = node_cid[k] = concept_id(n)
        wins = sorted(set(node.windows))
        concepts.append({"id": cid, "label": node.label, "aliases": list(node.aliases),
                         "first_window": window_id(wins[0]), "support": len(wins)})
        edges += [{"type": "mentioned_in", "source": cid, "target": window_id(w)} for w in wins]
    mention_edges = len(edges)

    seen, used, merged_away = len(lecture.model_relations), 0, 0
    if use_model_relations:
        node_of_item = {i: k for k, node in enumerate(naming.nodes) for i in node.items}
        item_of_label = {it.label: i for i, it in enumerate(lecture.items)}
        written: set[tuple[str, str, str]] = set()
        for _, head, relation, tail in lecture.model_relations:
            hi, ti = item_of_label.get(nfc_strip(head)), item_of_label.get(nfc_strip(tail))
            if hi is None or ti is None:
                continue  # an endpoint with no item (an empty label): seen, not used
            src, dst = node_cid[node_of_item[hi]], node_cid[node_of_item[ti]]
            if src == dst:
                merged_away += 1
                continue
            if (src, dst, relation) in written:
                continue  # the same edge stated in several windows is written once
            written.add((src, dst, relation))
            edges.append({"type": "model_relation", "source": src, "target": dst, "relation": relation,
                          "evaluated": False})
            used += 1

    return {
        "schema_version": SCHEMA_VERSION, "lecture_id": lecture_id, "extraction": dict(extraction),
        "canonicaliser": dict(canonicaliser), "windows": windows, "concepts": concepts, "edges": edges,
        "stats": {"items": len(lecture.items), "nodes": len(concepts), "mention_edges": mention_edges,
                  "dropped_long_aliases": naming.dropped_long_aliases,
                  "dropped_shared_aliases": naming.dropped_shared_aliases,
                  "non_latin_labels": naming.non_latin_labels, "model_relations_seen": seen,
                  "model_relations_used": used, "merged_away_relations": merged_away,
                  "failed_extraction_windows": failed_windows},
    }
