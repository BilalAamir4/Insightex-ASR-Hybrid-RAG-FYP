"""M8 duplicate-reference tool and scorer (ADR-0059 decisions 2, 3 and 10; Amendments 1 to 4).

Export a lecture's items, let a person cluster them, freeze; then score canonicaliser output (D and W), measure the
agreement between two frozen clusterings (pairwise F1), and run the graph.json schema checks.

Standalone: imports nothing from backend/ and nothing from tools/label_concepts (graph_schema.py and
graph.schema.json are byte-identical copies of the production files). Rules for the grouper:
docs/labelling/m8_duplicate_clusters.md.

  python cluster_concepts.py record-roles --lecture <id> --reference <name> [--second <name>] --note TEXT
  python cluster_concepts.py export   --lecture <id> --extraction <extraction.json> --windows <windows.json>
  python cluster_concepts.py template --lecture <id> --labeller <name>
  python cluster_concepts.py validate --lecture <id> --labeller <name>
  python cluster_concepts.py freeze   --lecture <id> --labeller <name>
  python cluster_concepts.py score    --run <lecture_id>=<nodes.json> [--run ...] --out <score.json>
  python cluster_concepts.py agreement --lecture <id> [--out <agreement.json>]
  python cluster_concepts.py check-graph --graph <graph.json> [--windows <windows.json>]

Only lectures in lectures.json (the registry) are exported or scored: role "tuning" (Day 4, fresh), "test" (L2:
exported and scored only after tag m8-canonicaliser-frozen) or "never" (held-out, always refused). Scoring also
needs the lecture's frozen reference and its clusters tag.

Files live in tools/cluster_concepts/labels/<lecture_id>/: roles.json (who makes the reference, recorded before the
export), items.json (the export, never rewritten), <labeller>.json (the working file the person fills in) and
frozen/<labeller>.json (the frozen clustering, never rewritten).

The shell prints counts and hashes only, never labels (ADR-0059 decision 10).
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import subprocess
import sys
import unicodedata
from pathlib import Path
from typing import Any

TOOL_VERSION = 2  # 2: registry guards (Amendments 1 and 2), score, agreement, check-graph
ITEM_RULE = "nfc-strip-v1"  # ADR-0059 decision 1: NFC normalisation, then outer whitespace trimmed; nothing else
NODES_FORMAT = "m8-nodes-v1"  # canonicaliser output read by `score` (README "Nodes file")
ARMS = ("0", "A", "B", "C")
W_MAX = 0.05  # ADR-0059 decision 3: an arm is admissible only if W <= 0.05 on every lecture (Amendment 2)

HELD_OUT_LECTURE = "yt-5vqk6HnITko"  # used up (M7 report); never exported, whatever the registry says
CANONICALISER_FREEZE_TAG = "m8-canonicaliser-frozen"  # ADR-0059 decision 5
ROLES = ("tuning", "test", "never")

TOOL_DIR = Path(__file__).resolve().parent
REPO_ROOT = TOOL_DIR.parents[1]
DEFAULT_LABELS_ROOT = TOOL_DIR / "labels"
DEFAULT_REGISTRY = TOOL_DIR / "lectures.json"


class ToolError(Exception):
    pass


# ---------- files ----------

def lecture_dir(root: Path, lecture_id: str) -> Path:
    return root / lecture_id


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_new_json(path: Path, obj: Any) -> None:
    """Write a file that must not exist yet (exports and freezes are never rewritten)."""
    if path.exists():
        raise ToolError(f"{path} exists and is never rewritten")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def read_json(path: Path) -> Any:
    if not path.exists():
        raise ToolError(f"{path} does not exist")
    return json.loads(path.read_text(encoding="utf-8"))


def now_utc() -> str:
    return dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def git_tag_exists(tag: str, repo: Path = REPO_ROOT) -> bool:
    out = subprocess.run(["git", "-C", str(repo), "tag", "--list", tag], capture_output=True, text=True, check=False)
    return out.returncode == 0 and out.stdout.strip() == tag


# ---------- registry ----------

def load_registry(path: Path) -> dict[str, dict[str, Any]]:
    lectures = read_json(path).get("lectures")
    if not isinstance(lectures, dict):
        raise ToolError("the registry has no lectures object")
    for lid, entry in lectures.items():
        if entry.get("role") not in ROLES:
            raise ToolError(f"registry: {lid} has an unknown role")
        if entry["role"] != "never" and not entry.get("clusters_tag"):
            raise ToolError(f"registry: {lid} has no clusters_tag")
    return lectures


def registered(a: argparse.Namespace, lecture_id: str) -> dict[str, Any]:
    """The lecture's registry entry; refuses the held-out lecture, unlisted lectures and role "never"."""
    if lecture_id == HELD_OUT_LECTURE:
        raise ToolError("the held-out lecture is used up and is never exported or scored")
    entry = load_registry(a.registry).get(lecture_id)
    if entry is None:
        raise ToolError("the lecture is not in the registry (tools/cluster_concepts/lectures.json)")
    if entry["role"] == "never":
        raise ToolError("the registry marks this lecture as never used")
    if entry["role"] == "test" and not git_tag_exists(CANONICALISER_FREEZE_TAG, a.repo):
        raise ToolError(f"a test lecture is exported and scored only after tag {CANONICALISER_FREEZE_TAG} exists "
                        "(ADR-0059 decision 5, Amendment 1)")
    return entry


# ---------- roles ----------

def cmd_record_roles(a: argparse.Namespace) -> int:
    if a.second and a.second == a.reference:
        raise ToolError("the second annotator must differ from the reference grouper")
    path = lecture_dir(a.labels_root, a.lecture) / "roles.json"
    write_new_json(path, {
        "lecture_id": a.lecture,
        "reference": a.reference,
        "second": a.second,
        "note": a.note,
        "recorded_at": now_utc(),
        "items_exported_before": (lecture_dir(a.labels_root, a.lecture) / "items.json").exists(),
    })
    print(f"roles.json written: reference 1, second {1 if a.second else 0}; sha256 {sha256_file(path)}")
    return 0


def load_roles(root: Path, lecture_id: str) -> dict[str, Any]:
    return read_json(lecture_dir(root, lecture_id) / "roles.json")


# ---------- export ----------

def item_key(label: str) -> str:
    return unicodedata.normalize("NFC", label).strip()


def build_items(extraction: dict[str, Any], windows_doc: dict[str, Any], lecture_id: str) -> dict[str, Any]:
    if extraction.get("schema_version") != 1:
        raise ToolError("extraction schema_version is not 1")
    if extraction.get("lecture_id") != lecture_id:
        raise ToolError("extraction lecture_id does not match --lecture")
    grid = {int(w["id"]): (float(w["start"]), float(w["end"])) for w in windows_doc["windows"]}
    items: dict[str, dict[str, Any]] = {}
    records = 0
    for rec in extraction["windows"]:
        win = rec["window"]
        idx = int(win["window_index"])
        if win.get("lecture_id") != lecture_id:
            raise ToolError(f"window {idx}: lecture_id does not match")
        if idx not in grid or grid[idx] != (float(win["start_s"]), float(win["end_s"])):
            raise ToolError(f"window {idx}: index or times differ from windows.json")
        for concept in rec["concepts"]:
            records += 1
            key = item_key(concept["label"])
            if not key:
                raise ToolError(f"window {idx}: empty concept label")
            entry = items.setdefault(key, {"label": key, "windows": {}})
            entry["windows"][idx] = grid[idx]
    out = []
    width = max(3, len(str(len(items))))
    for n, entry in enumerate(items.values(), start=1):  # insertion order = first appearance (window, position)
        mentions = [{"window_index": i, "start_s": s, "end_s": e} for i, (s, e) in sorted(entry["windows"].items())]
        out.append({"item_id": f"i{n:0{width}d}", "label": entry["label"], "windows": mentions})
    return {
        "records": records,
        "items": out,
        "windows_in_extraction": len(extraction["windows"]),
        "windows_in_grid": len(grid),
    }


def cmd_export(a: argparse.Namespace) -> int:
    registered(a, a.lecture)
    load_roles(a.labels_root, a.lecture)  # the groupers are decided and recorded before every export
    extraction_path, windows_path = Path(a.extraction), Path(a.windows)
    built = build_items(read_json(extraction_path), read_json(windows_path), a.lecture)
    doc = {
        "tool_version": TOOL_VERSION,
        "item_rule": ITEM_RULE,
        "lecture_id": a.lecture,
        "extraction_key": extraction_path.parent.name,
        "extraction_sha256": sha256_file(extraction_path),
        "windows_sha256": sha256_file(windows_path),
        "exported_at": now_utc(),
        "records": built["records"],
        "windows_in_extraction": built["windows_in_extraction"],
        "windows_in_grid": built["windows_in_grid"],
        "items": built["items"],
    }
    path = lecture_dir(a.labels_root, a.lecture) / "items.json"
    write_new_json(path, doc)
    multi = sum(1 for it in built["items"] if len(it["windows"]) > 1)
    print(f"items.json written: records {built['records']}, items {len(built['items'])}, items in >1 window {multi}, "
          f"extraction windows {built['windows_in_extraction']} of {built['windows_in_grid']}")
    print(f"extraction sha256 {doc['extraction_sha256']}; windows sha256 {doc['windows_sha256']}")
    print(f"items.json sha256 {sha256_file(path)}")
    return 0


# ---------- template, validate, freeze ----------

def load_items(root: Path, lecture_id: str) -> tuple[dict[str, Any], str]:
    path = lecture_dir(root, lecture_id) / "items.json"
    return read_json(path), sha256_file(path)


def cmd_template(a: argparse.Namespace) -> int:
    roles = load_roles(a.labels_root, a.lecture)
    if a.labeller not in (roles["reference"], roles.get("second")):
        raise ToolError("the labeller is not recorded in roles.json")
    items, items_sha = load_items(a.labels_root, a.lecture)
    doc = {
        "lecture_id": a.lecture,
        "items_sha256": items_sha,
        "labeller": a.labeller,
        "instructions": "Give every item a cluster name (any short text). Items with the same cluster name are the "
                        "same idea. Rules: docs/labelling/m8_duplicate_clusters.md. Do not edit item_id or label.",
        "entries": [{"item_id": it["item_id"], "label": it["label"],
                     "windows": [w["window_index"] for w in it["windows"]], "cluster": None}
                    for it in items["items"]],
    }
    path = lecture_dir(a.labels_root, a.lecture) / f"{a.labeller}.json"
    write_new_json(path, doc)
    print(f"{path.name} written: entries {len(doc['entries'])}, clusters filled 0")
    return 0


def check_labels(doc: Any, items: dict[str, Any], items_sha: str, labeller: str) -> tuple[list[str], int]:
    """Return (errors, unfilled count). Errors never quote labels."""
    errors: list[str] = []
    if not isinstance(doc, dict):
        return ["the working file is not a JSON object"], 0
    if doc.get("items_sha256") != items_sha:
        errors.append("items_sha256 does not match items.json")
    if doc.get("labeller") != labeller:
        errors.append("labeller does not match")
    expected = {it["item_id"]: it["label"] for it in items["items"]}
    entries = doc.get("entries")
    if not isinstance(entries, list):
        return errors + ["entries is not a list"], 0
    seen: set[str] = set()
    unfilled = 0
    for n, e in enumerate(entries):
        iid = e.get("item_id") if isinstance(e, dict) else None
        if iid not in expected:
            errors.append(f"entry {n}: unknown item_id")
            continue
        if iid in seen:
            errors.append(f"{iid}: appears twice")
        seen.add(iid)
        if e.get("label") != expected[iid]:
            errors.append(f"{iid}: label was edited")
        cluster = e.get("cluster")
        if cluster is None:
            unfilled += 1
        elif not isinstance(cluster, str) or not cluster.strip():
            errors.append(f"{iid}: cluster must be a non-empty string")
    for iid in expected:
        if iid not in seen:
            errors.append(f"{iid}: missing")
    return errors, unfilled


def cluster_counts(entries: list[dict[str, Any]]) -> dict[str, int]:
    groups: dict[str, int] = {}
    for e in entries:
        if isinstance(e.get("cluster"), str) and e["cluster"].strip():
            groups[e["cluster"].strip()] = groups.get(e["cluster"].strip(), 0) + 1
    multi = [n for n in groups.values() if n > 1]
    return {"clusters": len(groups), "multi_item_clusters": len(multi), "items_in_multi_item_clusters": sum(multi)}


def cmd_validate(a: argparse.Namespace) -> int:
    items, items_sha = load_items(a.labels_root, a.lecture)
    doc = read_json(lecture_dir(a.labels_root, a.lecture) / f"{a.labeller}.json")
    errors, unfilled = check_labels(doc, items, items_sha, a.labeller)
    for err in errors:
        print(f"ERROR {err}")
    c = cluster_counts(doc.get("entries", []) if isinstance(doc, dict) else [])
    print(f"items {len(items['items'])}, unfilled {unfilled}, clusters {c['clusters']}, "
          f"multi-item clusters {c['multi_item_clusters']}, items in them {c['items_in_multi_item_clusters']}, "
          f"errors {len(errors)}")
    return 1 if errors or unfilled else 0


def frozen_clustering(doc: dict[str, Any], items: dict[str, Any]) -> list[dict[str, Any]]:
    """Clusters renumbered k01.. by the item order of items.json (first appearance), members in that order."""
    by_item = {e["item_id"]: e["cluster"].strip() for e in doc["entries"]}
    order: dict[str, list[str]] = {}
    for it in items["items"]:
        order.setdefault(by_item[it["item_id"]], []).append(it["item_id"])
    width = max(2, len(str(len(order))))
    return [{"cluster_id": f"k{n:0{width}d}", "items": members} for n, members in enumerate(order.values(), start=1)]


def cmd_freeze(a: argparse.Namespace) -> int:
    roles = load_roles(a.labels_root, a.lecture)
    if a.labeller == roles["reference"]:
        role = "reference"
    elif a.labeller == roles.get("second"):
        role = "second"
    else:
        raise ToolError("the labeller is not recorded in roles.json")
    items, items_sha = load_items(a.labels_root, a.lecture)
    work_path = lecture_dir(a.labels_root, a.lecture) / f"{a.labeller}.json"
    doc = read_json(work_path)
    errors, unfilled = check_labels(doc, items, items_sha, a.labeller)
    if errors or unfilled:
        raise ToolError(f"cannot freeze: errors {len(errors)}, unfilled {unfilled} (run validate)")
    clusters = frozen_clustering(doc, items)
    out = {
        "tool_version": TOOL_VERSION,
        "lecture_id": a.lecture,
        "labeller": a.labeller,
        "role": role,
        "items_sha256": items_sha,
        "working_file_sha256": sha256_file(work_path),
        "frozen_at": now_utc(),
        "clusters": clusters,
    }
    path = lecture_dir(a.labels_root, a.lecture) / "frozen" / f"{a.labeller}.json"
    write_new_json(path, out)
    multi = [c for c in clusters if len(c["items"]) > 1]
    print(f"frozen/{a.labeller}.json written ({role}): items {len(items['items'])}, clusters {len(clusters)}, "
          f"multi-item clusters {len(multi)}, items in them {sum(len(c['items']) for c in multi)}")
    print(f"sha256 {sha256_file(path)}")
    return 0


# ---------- score (ADR-0059 decision 3, Amendment 2) ----------

def load_frozen(root: Path, lecture_id: str, labeller: str, items_sha: str) -> tuple[dict[str, str], Path]:
    """item_id -> cluster_id from frozen/<labeller>.json, checked against items.json."""
    path = lecture_dir(root, lecture_id) / "frozen" / f"{labeller}.json"
    doc = read_json(path)
    if doc.get("items_sha256") != items_sha:
        raise ToolError(f"frozen/{labeller}.json was made against another items.json")
    out: dict[str, str] = {}
    for c in doc["clusters"]:
        for iid in c["items"]:
            if iid in out:
                raise ToolError(f"frozen/{labeller}.json puts an item in two clusters")
            out[iid] = c["cluster_id"]
    return out, path


def load_nodes(path: Path, lecture_id: str, items: dict[str, Any]) -> tuple[dict[str, Any], dict[str, str]]:
    """Read a nodes file and map every item to its node id. Errors name node ids and counts, never labels."""
    doc = read_json(path)
    if doc.get("format") != NODES_FORMAT:
        raise ToolError(f"{path.name}: format is not {NODES_FORMAT}")
    if doc.get("lecture_id") != lecture_id:
        raise ToolError(f"{path.name}: lecture_id does not match")
    if doc.get("extraction_sha256") != items["extraction_sha256"]:
        raise ToolError(f"{path.name}: extraction_sha256 differs from the one items.json was exported from")
    if doc.get("arm") not in ARMS:
        raise ToolError(f"{path.name}: arm is not one of {', '.join(ARMS)}")
    if not isinstance(doc.get("params"), dict):
        raise ToolError(f"{path.name}: params is not an object")
    by_label = {it["label"]: it["item_id"] for it in items["items"]}
    item_node: dict[str, str] = {}
    node_ids: set[str] = set()
    unknown = 0
    for n, node in enumerate(doc.get("nodes") or []):
        nid = node.get("node_id")
        if not isinstance(nid, str) or not nid or nid in node_ids:
            raise ToolError(f"{path.name}: node {n} has a missing or repeated node_id")
        node_ids.add(nid)
        members = node.get("items")
        if not isinstance(members, list) or not members:
            raise ToolError(f"{path.name}: node {nid} has no items")
        for label in members:
            iid = by_label.get(item_key(label)) if isinstance(label, str) else None
            if iid is None:
                unknown += 1
            elif iid in item_node:
                raise ToolError(f"{path.name}: an item is in node {item_node[iid]} and node {nid}")
            else:
                item_node[iid] = nid
    if unknown:
        raise ToolError(f"{path.name}: {unknown} node members are not items of this lecture")
    missing = len(by_label) - len(item_node)
    if missing:
        raise ToolError(f"{path.name}: {missing} items are in no node")
    return doc, item_node


def duplicate_and_wrong_merge(item_cluster: dict[str, str], item_node: dict[str, str]) -> tuple[int, int]:
    """Decision 3: duplicates = sum over clusters of (nodes touching it - 1); wrong merges = sum over nodes of
    (clusters inside it - 1)."""
    nodes_per_cluster: dict[str, set[str]] = {}
    clusters_per_node: dict[str, set[str]] = {}
    for iid, cid in item_cluster.items():
        nid = item_node[iid]
        nodes_per_cluster.setdefault(cid, set()).add(nid)
        clusters_per_node.setdefault(nid, set()).add(cid)
    dup = sum(len(v) - 1 for v in nodes_per_cluster.values())
    wrong = sum(len(v) - 1 for v in clusters_per_node.values())
    return dup, wrong


def score_run(a: argparse.Namespace, lecture_id: str, nodes_path: Path) -> dict[str, Any]:
    entry = registered(a, lecture_id)
    if not git_tag_exists(entry["clusters_tag"], a.repo):
        raise ToolError(f"{lecture_id}: tag {entry['clusters_tag']} does not exist; the reference must be frozen "
                        "and tagged before any arm output is scored")
    roles = load_roles(a.labels_root, lecture_id)
    items, items_sha = load_items(a.labels_root, lecture_id)
    item_cluster, ref_path = load_frozen(a.labels_root, lecture_id, roles["reference"], items_sha)
    if set(item_cluster) != {it["item_id"] for it in items["items"]}:
        raise ToolError(f"{lecture_id}: the frozen reference does not cover exactly the exported items")
    doc, item_node = load_nodes(nodes_path, lecture_id, items)
    dup, wrong = duplicate_and_wrong_merge(item_cluster, item_node)
    n_nodes = len(set(item_node.values()))
    w = wrong / n_nodes
    return {
        "lecture_id": lecture_id, "name": entry["name"], "role": entry["role"],
        "nodes_file": nodes_path.name, "nodes_sha256": sha256_file(nodes_path),
        "arm": doc["arm"], "params": doc["params"], "config_sha256": doc.get("config_sha256"),
        "items_sha256": items_sha, "reference": roles["reference"], "reference_sha256": sha256_file(ref_path),
        "items": len(item_cluster), "clusters": len(set(item_cluster.values())), "nodes": n_nodes,
        "duplicate_count": dup, "D": dup / n_nodes, "wrong_merge_count": wrong, "W": w, "admissible": w <= W_MAX,
    }


def cmd_score(a: argparse.Namespace) -> int:
    runs = []
    seen: set[str] = set()
    for spec in a.run:
        lecture_id, sep, path = spec.partition("=")
        if not sep or not path:
            raise ToolError("--run takes <lecture_id>=<nodes.json>")
        if lecture_id in seen:
            raise ToolError("a lecture is given twice")
        seen.add(lecture_id)
        runs.append(score_run(a, lecture_id, Path(path)))
    if len({(r["arm"], json.dumps(r["params"], sort_keys=True)) for r in runs}) != 1:
        raise ToolError("the runs differ in arm or params; duplicate counts are summed only over one configuration")
    out = {
        "tool_version": TOOL_VERSION, "scored_at": now_utc(), "w_max": W_MAX,
        "arm": runs[0]["arm"], "params": runs[0]["params"], "runs": runs,
        "summed": {  # Amendment 2: W per lecture, never pooled; duplicate counts summed
            "lectures": len(runs),
            "duplicate_count": sum(r["duplicate_count"] for r in runs),
            "wrong_merge_count": sum(r["wrong_merge_count"] for r in runs),
            "admissible_all": all(r["admissible"] for r in runs),
        },
    }
    write_new_json(Path(a.out), out)
    for r in runs:
        print(f"{r['name']}: items {r['items']}, clusters {r['clusters']}, nodes {r['nodes']}, "
              f"duplicates {r['duplicate_count']} (D {r['D']:.4f}), wrong merges {r['wrong_merge_count']} "
              f"(W {r['W']:.4f}), admissible {r['admissible']}")
    s = out["summed"]
    print(f"arm {out['arm']}: summed duplicates {s['duplicate_count']}, summed wrong merges {s['wrong_merge_count']}, "
          f"admissible on every lecture {s['admissible_all']}")
    print(f"{Path(a.out).name} sha256 {sha256_file(Path(a.out))}")
    return 0


# ---------- agreement (ADR-0059 decision 2, Amendment 4) ----------

def same_cluster_pairs(item_cluster: dict[str, str]) -> set[tuple[str, str]]:
    groups: dict[str, list[str]] = {}
    for iid, cid in item_cluster.items():
        groups.setdefault(cid, []).append(iid)
    pairs: set[tuple[str, str]] = set()
    for members in groups.values():
        members.sort()
        pairs.update((x, y) for i, x in enumerate(members) for y in members[i + 1:])
    return pairs


def pairwise_agreement(reference: dict[str, str], second: dict[str, str]) -> dict[str, Any]:
    """Pairwise F1 over same-cluster item pairs, with the pair counts. P, R, F1 are null when undefined."""
    ref, sec = same_cluster_pairs(reference), same_cluster_pairs(second)
    both = len(ref & sec)
    p = both / len(sec) if sec else None
    r = both / len(ref) if ref else None
    if not ref and not sec:
        f1 = None  # nobody put two items together: agreement on pairs is undefined
    elif not ref or not sec or not both:
        f1 = 0.0
    else:
        f1 = 2 * p * r / (p + r)
    return {"reference_pairs": len(ref), "second_pairs": len(sec), "common_pairs": both,
            "precision": p, "recall": r, "f1": f1}


def cmd_agreement(a: argparse.Namespace) -> int:
    registered(a, a.lecture)
    roles = load_roles(a.labels_root, a.lecture)
    if not roles.get("second"):
        raise ToolError("roles.json records no second grouper")
    _items, items_sha = load_items(a.labels_root, a.lecture)
    ref, _ = load_frozen(a.labels_root, a.lecture, roles["reference"], items_sha)
    sec, _ = load_frozen(a.labels_root, a.lecture, roles["second"], items_sha)
    if set(ref) != set(sec):
        raise ToolError("the two frozen clusterings cover different items")
    res = {"tool_version": TOOL_VERSION, "lecture_id": a.lecture, "items": len(ref),
           "reference": roles["reference"], "second": roles["second"], **pairwise_agreement(ref, sec)}
    if a.out:
        write_new_json(Path(a.out), res)

    def fmt(v: float | None) -> str:
        return "undefined" if v is None else f"{v:.4f}"

    print(f"items {res['items']}; same-cluster pairs: reference {res['reference_pairs']}, second "
          f"{res['second_pairs']}, in both {res['common_pairs']}; pairwise P {fmt(res['precision'])}, "
          f"R {fmt(res['recall'])}, F1 {fmt(res['f1'])}")
    return 0


# ---------- check-graph (ADR-0059 decision 10, Amendment 3) ----------

def cmd_check_graph(a: argparse.Namespace) -> int:
    import graph_schema  # byte-identical copy of backend/src/insightex/graph/graph_schema.py

    doc = read_json(Path(a.graph))
    windows_doc = read_json(Path(a.windows)) if a.windows else None
    errors = graph_schema.validate_graph(doc, windows_doc)
    for err in errors:
        print(f"ERROR {err}")
    if isinstance(doc, dict) and isinstance(doc.get("concepts"), list) and isinstance(doc.get("edges"), list):
        print(f"windows {len(doc.get('windows') or [])}, concepts {len(doc['concepts'])}, edges {len(doc['edges'])}, "
              f"errors {len(errors)}")
    else:
        print(f"errors {len(errors)}")
    return 1 if errors else 0


# ---------- main ----------

def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--labels-root", type=Path, default=DEFAULT_LABELS_ROOT)
    p.add_argument("--repo", type=Path, default=REPO_ROOT, help="git repo checked for the freeze tags")
    p.add_argument("--registry", type=Path, default=DEFAULT_REGISTRY, help="lecture registry (lectures.json)")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("record-roles", help="record who makes the reference (and the optional second clustering)")
    s.add_argument("--lecture", required=True)
    s.add_argument("--reference", required=True)
    s.add_argument("--second")
    s.add_argument("--note", required=True)
    s.set_defaults(fn=cmd_record_roles)

    s = sub.add_parser("export", help="write items.json from a production extraction and its windows.json")
    s.add_argument("--lecture", required=True)
    s.add_argument("--extraction", required=True)
    s.add_argument("--windows", required=True)
    s.set_defaults(fn=cmd_export)

    s = sub.add_parser("template", help="write the working file with every cluster empty")
    s.add_argument("--lecture", required=True)
    s.add_argument("--labeller", required=True)
    s.set_defaults(fn=cmd_template)

    s = sub.add_parser("validate", help="check the working file; prints counts only")
    s.add_argument("--lecture", required=True)
    s.add_argument("--labeller", required=True)
    s.set_defaults(fn=cmd_validate)

    s = sub.add_parser("freeze", help="write frozen/<labeller>.json from a complete working file")
    s.add_argument("--lecture", required=True)
    s.add_argument("--labeller", required=True)
    s.set_defaults(fn=cmd_freeze)

    s = sub.add_parser("score", help="duplicate and wrong-merge counts of canonicaliser output against the reference")
    s.add_argument("--run", action="append", required=True, help="<lecture_id>=<nodes.json>; repeat per lecture")
    s.add_argument("--out", required=True, help="score file to write (never rewritten)")
    s.set_defaults(fn=cmd_score)

    s = sub.add_parser("agreement", help="pairwise F1 between the frozen reference and the frozen second clustering")
    s.add_argument("--lecture", required=True)
    s.add_argument("--out", help="agreement file to write (never rewritten)")
    s.set_defaults(fn=cmd_agreement)

    s = sub.add_parser("check-graph", help="graph.json schema checks (the M8 exit); prints counts and ids only")
    s.add_argument("--graph", required=True)
    s.add_argument("--windows", help="the lecture's windows.json, to check the window nodes")
    s.set_defaults(fn=cmd_check_graph)

    a = p.parse_args(argv)
    try:
        return a.fn(a)
    except ToolError as exc:
        print(f"ERROR {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
