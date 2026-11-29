"""M8 duplicate-reference tool (ADR-0059 decision 2): export a lecture's items, let a person cluster them, freeze.

Standalone: imports nothing from backend/ and nothing from tools/label_concepts. Rules for the grouper:
docs/labelling/m8_duplicate_clusters.md.

  python cluster_concepts.py record-roles --lecture <id> --reference <name> [--second <name>] --note TEXT
  python cluster_concepts.py export   --lecture <id> --extraction <extraction.json> --windows <windows.json>
  python cluster_concepts.py template --lecture <id> --labeller <name>
  python cluster_concepts.py validate --lecture <id> --labeller <name>
  python cluster_concepts.py freeze   --lecture <id> --labeller <name>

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

TOOL_VERSION = 1
ITEM_RULE = "nfc-strip-v1"  # ADR-0059 decision 1: NFC normalisation, then outer whitespace trimmed; nothing else

FRESH_LECTURE = "yt-YyXP7yCfOIU"  # ADR-0048 Amendment 12: exported only after the canonicaliser freeze
HELD_OUT_LECTURE = "yt-5vqk6HnITko"  # used up (M7 report); never exported
CANONICALISER_FREEZE_TAG = "m8-canonicaliser-frozen"  # ADR-0059 decision 5

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_LABELS_ROOT = Path(__file__).resolve().parent / "labels"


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
    if a.lecture == HELD_OUT_LECTURE:
        raise ToolError("the held-out lecture is used up and is never exported")
    if a.lecture == FRESH_LECTURE and not git_tag_exists(CANONICALISER_FREEZE_TAG, a.repo):
        raise ToolError(f"the fresh lecture is exported only after tag {CANONICALISER_FREEZE_TAG} exists "
                        "(ADR-0059 decision 5)")
    if a.lecture == FRESH_LECTURE:
        load_roles(a.labels_root, a.lecture)  # the grouper is decided and recorded before the fresh export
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


# ---------- main ----------

def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--labels-root", type=Path, default=DEFAULT_LABELS_ROOT)
    p.add_argument("--repo", type=Path, default=REPO_ROOT, help="git repo checked for the canonicaliser freeze tag")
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

    a = p.parse_args(argv)
    try:
        return a.fn(a)
    except ToolError as exc:
        print(f"ERROR {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
