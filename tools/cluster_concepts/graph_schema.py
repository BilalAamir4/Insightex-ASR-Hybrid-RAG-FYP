"""M8 graph schema v1 (ADR-0059 decision 10, Amendment 3): validator, the arm A key rule and the Latin-script test.

The JSON Schema is `graph.schema.json` next to this file. `validate_graph` checks everything that schema checks
(standard library only, no jsonschema dependency) plus the decision 10 checks a JSON Schema cannot state:
- every edge endpoint exists, with the right node kind;
- every concept has at least one mentioned_in edge, and its support equals its distinct mentioned_in targets;
- ids are unique and sequential (w + index, c0001...), and concepts are ordered by first appearance;
- first_window is the earliest mentioned window;
- aliases are sorted, deduplicated by key, and no alias key equals its label's key or appears under two concepts;
- stats counts match the content;
- with a windows.json document, every window node matches it, and every window in it has a node.

Error messages name ids and counts only, never labels or aliases (handoff privacy rule).

`arm_a_key` (decision 4) lives here because the alias checks need it and the canonicaliser uses the same rule; the
key is used only for equality and is never displayed.

Two byte-identical copies exist: backend/src/insightex/graph/graph_schema.py (production) and
tools/cluster_concepts/graph_schema.py (tools are standalone and never import backend/).
backend/tests/unit/test_graph_schema.py fails if the copies, or the two JSON Schema files, differ.
"""

from __future__ import annotations

import json
import math
import re
import unicodedata
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1
SCHEMA_PATH = Path(__file__).with_name("graph.schema.json")
KEY_RULES_VERSION = "key-v1"
ARMS = ("A", "B", "C")
RELATION_TYPES = ("prerequisite_of", "part_of", "example_of", "contrasts_with")
NAME_MAX = 200  # characters; labels, aliases and names (matches $defs/nonblank)
STATS_FIELDS = ("items", "nodes", "mention_edges", "dropped_long_aliases", "dropped_shared_aliases", "non_latin_labels",
                "model_relations_seen", "model_relations_used", "merged_away_relations", "failed_extraction_windows")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_KEY16 = re.compile(r"^[0-9a-f]{16}$")
_WID = re.compile(r"^w[0-9]{4,}$")
_CID = re.compile(r"^c[0-9]{4,}$")
_LEADING_ARTICLES = ("the", "a", "an")
_SINGULAR_KEEP = ("ss", "us", "is", "ias")  # no singularisation after these endings (decision 4, plus "-ias")
_SIBILANT_ES = ("sses", "xes", "zes", "ches", "shes")  # "es" plurals; any other final "s" loses only the "s"
_ACRONYM_PLURAL = re.compile(r"[A-Z][A-Z0-9]+s")  # an all-caps acronym + "s" (GPUs, CNNs, TPs)


def load_schema() -> dict[str, Any]:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


# ---------- arm A key (decision 4) and script test (decision 6) ----------

def _singular(token: str) -> str:
    if len(token) <= 3:
        return token
    if token.endswith("ies"):
        return token[:-3] + "y"
    if token.endswith("iases"):  # biases -> bias, aliases -> alias
        return token[:-2]
    if token.endswith(_SIBILANT_ES):
        return token[:-2]
    if token.endswith("s") and not token.endswith(_SINGULAR_KEEP):
        return token[:-1]
    return token


def arm_a_key(label: str) -> str:
    """Key rule key-v1 (ADR-0059 decision 4), used only for equality and never displayed.

    NFC; hyphens, underscores and slashes become spaces; every punctuation character (Unicode P*) is removed;
    whitespace is collapsed; a leading "the", "a" or "an" is dropped; casefold. The last token is singularised:
    - an all-caps acronym + "s" (checked before casefolding, e.g. GPUs, CNNs, TPs) loses the "s";
    - otherwise tokens of 3 characters or fewer are left alone;
    - "ies" -> "y"; "iases" -> "ias"; "sses", "xes", "zes", "ches", "shes" lose "es";
    - any other final "s" is removed unless the token ends in "ss", "us", "is" or "ias" (bias, alias).
    Fixed before any arm output (ADR-0059, note of 2026-12-13). Known limits: "analyses" -> "analyse" and
    "axes" -> "ax" (not "analysis", "axis"); singular words in "-as" other than "-ias" lose the "s" ("atlas" ->
    "atla"). The "-ias" limit replaced a wider "as" exception on 2026-12-15, before any arm output.
    """
    text = unicodedata.normalize("NFC", label)
    text = re.sub(r"[-_/]", " ", text)
    text = "".join(ch for ch in text if not unicodedata.category(ch).startswith("P"))
    tokens = text.split()
    if len(tokens) > 1 and tokens[0].casefold() in _LEADING_ARTICLES:
        tokens = tokens[1:]
    if not tokens:
        return ""
    last = tokens[-1]
    acronym = bool(_ACRONYM_PLURAL.fullmatch(last))
    tokens = [t.casefold() for t in tokens]
    tokens[-1] = tokens[-1][:-1] if acronym else _singular(tokens[-1])
    return " ".join(tokens)


def is_latin_script(label: str) -> bool:
    """True when the label has at least one letter and every letter is a Latin-script letter (decision 6)."""
    letters = [ch for ch in label if unicodedata.category(ch).startswith("L")]
    return bool(letters) and all(unicodedata.name(ch, "").startswith("LATIN") for ch in letters)


# ---------- structural checks (what graph.schema.json states) ----------

def _is_int(v: Any) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _is_num(v: Any) -> bool:
    return (isinstance(v, (int, float)) and not isinstance(v, bool)) and math.isfinite(v)


def _nonblank(v: Any) -> bool:
    return isinstance(v, str) and 0 < len(v) <= NAME_MAX and bool(v.strip())


def _keys(obj: Any, where: str, required: tuple[str, ...], errors: list[str]) -> bool:
    if not isinstance(obj, dict):
        errors.append(f"{where}: not an object")
        return False
    extra = sorted(set(obj) - set(required))
    missing = [k for k in required if k not in obj]
    if extra:
        errors.append(f"{where}: unexpected fields {extra}")
    if missing:
        errors.append(f"{where}: missing fields {missing}")
    return not missing


def _check_canonicaliser(c: Any, errors: list[str]) -> None:
    req = ("arm", "config_sha256", "key_rules", "encoder", "tau", "tau_low", "prompt_sha256", "model_digest")
    if not _keys(c, "canonicaliser", req, errors):
        return
    if c["arm"] not in ARMS:
        errors.append("canonicaliser.arm: not A, B or C")
    if not (isinstance(c["config_sha256"], str) and _SHA256.match(c["config_sha256"])):
        errors.append("canonicaliser.config_sha256: not a sha256")
    if not _nonblank(c["key_rules"]):
        errors.append("canonicaliser.key_rules: blank")
    enc = c["encoder"]
    if (enc is not None and _keys(enc, "canonicaliser.encoder", ("id", "revision"), errors)
            and not (_nonblank(enc["id"]) and _nonblank(enc["revision"]))):
        errors.append("canonicaliser.encoder: blank id or revision")
    for name in ("tau", "tau_low"):
        v = c[name]
        if v is not None and not (_is_num(v) and 0 <= v <= 1):
            errors.append(f"canonicaliser.{name}: not null or a number in [0, 1]")
    if c["prompt_sha256"] is not None and not (isinstance(c["prompt_sha256"], str) and _SHA256.match(c["prompt_sha256"])):
        errors.append("canonicaliser.prompt_sha256: not null or a sha256")
    if c["model_digest"] is not None and not _nonblank(c["model_digest"]):
        errors.append("canonicaliser.model_digest: not null or a non-blank string")


def _check_structure(doc: Any, errors: list[str]) -> bool:
    top = ("schema_version", "lecture_id", "extraction", "canonicaliser", "windows", "concepts", "edges", "stats")
    if not _keys(doc, "document", top, errors):
        return False
    if doc["schema_version"] != SCHEMA_VERSION:
        errors.append("schema_version: not 1")
    if not _nonblank(doc["lecture_id"]):
        errors.append("lecture_id: blank")
    ext = doc["extraction"]
    if _keys(ext, "extraction", ("sha256", "key"), errors):
        if not (isinstance(ext["sha256"], str) and _SHA256.match(ext["sha256"])):
            errors.append("extraction.sha256: not a sha256")
        if not (isinstance(ext["key"], str) and _KEY16.match(ext["key"])):
            errors.append("extraction.key: not 16 hex characters")
    _check_canonicaliser(doc["canonicaliser"], errors)
    ok = True
    for name in ("windows", "concepts", "edges"):
        if not isinstance(doc[name], list):
            errors.append(f"{name}: not a list")
            ok = False
    if not ok:
        return False
    for n, w in enumerate(doc["windows"]):
        where = f"windows[{n}]"
        if _keys(w, where, ("id", "index", "start_s", "end_s"), errors):
            if not (isinstance(w["id"], str) and _WID.match(w["id"])):
                errors.append(f"{where}.id: bad window id")
            if not (_is_int(w["index"]) and w["index"] >= 0):
                errors.append(f"{where}.index: not a non-negative integer")
            for t in ("start_s", "end_s"):
                if not (_is_num(w[t]) and w[t] >= 0):
                    errors.append(f"{where}.{t}: not a non-negative number")
    for n, c in enumerate(doc["concepts"]):
        where = f"concepts[{n}]"
        if _keys(c, where, ("id", "label", "aliases", "first_window", "support"), errors):
            if not (isinstance(c["id"], str) and _CID.match(c["id"])):
                errors.append(f"{where}.id: bad concept id")
            if not _nonblank(c["label"]):
                errors.append(f"{where}.label: blank or longer than {NAME_MAX}")
            if not (isinstance(c["aliases"], list) and all(_nonblank(a) for a in c["aliases"])):
                errors.append(f"{where}.aliases: not a list of non-blank strings")
            if not (isinstance(c["first_window"], str) and _WID.match(c["first_window"])):
                errors.append(f"{where}.first_window: bad window id")
            if not (_is_int(c["support"]) and c["support"] >= 1):
                errors.append(f"{where}.support: not an integer >= 1")
    for n, e in enumerate(doc["edges"]):
        where = f"edges[{n}]"
        if not isinstance(e, dict):
            errors.append(f"{where}: not an object")
            continue
        if e.get("type") == "mentioned_in":
            if _keys(e, where, ("type", "source", "target"), errors):
                if not (isinstance(e["source"], str) and _CID.match(e["source"])):
                    errors.append(f"{where}.source: not a concept id")
                if not (isinstance(e["target"], str) and _WID.match(e["target"])):
                    errors.append(f"{where}.target: not a window id")
        elif e.get("type") == "model_relation":
            if _keys(e, where, ("type", "source", "target", "relation", "evaluated"), errors):
                for end in ("source", "target"):
                    if not (isinstance(e[end], str) and _CID.match(e[end])):
                        errors.append(f"{where}.{end}: not a concept id")
                if e["relation"] not in RELATION_TYPES:
                    errors.append(f"{where}.relation: unknown type")
                if e["evaluated"] is not False:
                    errors.append(f"{where}.evaluated: must be false (ADR-0058)")
        else:
            errors.append(f"{where}.type: not mentioned_in or model_relation")
    if _keys(doc["stats"], "stats", STATS_FIELDS, errors):
        for f in STATS_FIELDS:
            if not (_is_int(doc["stats"][f]) and doc["stats"][f] >= 0):
                errors.append(f"stats.{f}: not a non-negative integer")
    return not errors


# ---------- decision 10 checks ----------

def validate_graph(doc: Any, windows_doc: dict[str, Any] | None = None) -> list[str]:
    """Return a list of errors (empty when valid). Messages never quote labels or aliases."""
    errors: list[str] = []
    if not _check_structure(doc, errors):
        return errors

    windows: dict[str, dict[str, Any]] = {}
    seen_index: set[int] = set()
    prev_index = -1
    for n, w in enumerate(doc["windows"]):
        if w["id"] in windows:
            errors.append(f"windows[{n}]: duplicate id {w['id']}")
        windows[w["id"]] = w
        if w["id"] != f"w{w['index']:04d}":
            errors.append(f"windows[{n}]: id does not match its index")
        if w["index"] in seen_index:
            errors.append(f"windows[{n}]: duplicate index")
        seen_index.add(w["index"])
        if w["index"] <= prev_index:
            errors.append(f"windows[{n}]: not in index order")
        prev_index = w["index"]
        if not w["end_s"] > w["start_s"]:
            errors.append(f"windows[{n}]: end_s is not after start_s")

    concepts: dict[str, dict[str, Any]] = {}
    for n, c in enumerate(doc["concepts"]):
        if c["id"] in concepts:
            errors.append(f"concepts[{n}]: duplicate id {c['id']}")
        concepts[c["id"]] = c
        if c["id"] != f"c{n + 1:04d}":
            errors.append(f"concepts[{n}]: id is not c{n + 1:04d}")

    targets: dict[str, set[str]] = {cid: set() for cid in concepts}
    mention_edges = 0
    relation_edges = 0
    seen_edges: set[tuple[str, str, str, str]] = set()
    for n, e in enumerate(doc["edges"]):
        sig = (e["type"], e["source"], e["target"], e.get("relation", ""))
        if sig in seen_edges:
            errors.append(f"edges[{n}]: duplicate edge")
        seen_edges.add(sig)
        if e["source"] not in concepts:
            errors.append(f"edges[{n}]: source {e['source']} does not exist")
        if e["type"] == "mentioned_in":
            mention_edges += 1
            if e["target"] not in windows:
                errors.append(f"edges[{n}]: target {e['target']} does not exist")
            elif e["source"] in targets:
                targets[e["source"]].add(e["target"])
        else:
            relation_edges += 1
            if e["target"] not in concepts:
                errors.append(f"edges[{n}]: target {e['target']} does not exist")
            if e["source"] == e["target"]:
                errors.append(f"edges[{n}]: model_relation from a concept to itself")

    alias_owner: dict[str, str] = {}
    prev_first = -1
    non_latin = 0
    for cid, c in concepts.items():
        hit = targets[cid]
        if not hit:
            errors.append(f"{cid}: no mentioned_in edge")
        if c["support"] != len(hit):
            errors.append(f"{cid}: support {c['support']} but {len(hit)} distinct mentioned windows")
        if hit:
            first = min(hit, key=lambda wid: windows[wid]["index"])
            if c["first_window"] != first:
                errors.append(f"{cid}: first_window is not the earliest mentioned window")
        if c["first_window"] in windows:
            idx = windows[c["first_window"]]["index"]
            if idx < prev_first:
                errors.append(f"{cid}: concepts are not ordered by first appearance")
            prev_first = idx
        if not is_latin_script(c["label"]):
            non_latin += 1
        label_key = arm_a_key(c["label"])
        if c["aliases"] != sorted(c["aliases"]):
            errors.append(f"{cid}: aliases are not sorted")
        own: set[str] = set()
        for k, alias in enumerate(c["aliases"]):
            key = arm_a_key(alias)
            if key == label_key:
                errors.append(f"{cid}: alias {k} has the label's key")
            if key in own:
                errors.append(f"{cid}: alias {k} repeats another alias's key")
            own.add(key)
            if key in alias_owner and alias_owner[key] != cid:
                errors.append(f"{cid}: alias {k} also appears under {alias_owner[key]}")
            alias_owner.setdefault(key, cid)

    s = doc["stats"]
    if s["nodes"] != len(concepts):
        errors.append(f"stats.nodes {s['nodes']} but {len(concepts)} concepts")
    if s["mention_edges"] != mention_edges:
        errors.append(f"stats.mention_edges {s['mention_edges']} but {mention_edges} mentioned_in edges")
    if s["model_relations_used"] != relation_edges:
        errors.append(f"stats.model_relations_used {s['model_relations_used']} but {relation_edges} model_relation edges")
    if s["non_latin_labels"] != non_latin:
        errors.append(f"stats.non_latin_labels {s['non_latin_labels']} but {non_latin} non-Latin labels")
    if s["items"] < s["nodes"]:
        errors.append("stats.items is smaller than stats.nodes")
    if s["model_relations_seen"] < s["model_relations_used"] + s["merged_away_relations"]:
        errors.append("stats.model_relations_seen is smaller than used + merged away")
    if s["failed_extraction_windows"] > len(windows):
        errors.append("stats.failed_extraction_windows is larger than the window count")

    if windows_doc is not None:
        grid = {int(w["id"]): (float(w["start"]), float(w["end"])) for w in windows_doc.get("windows", [])}
        nodes = {w["index"]: (float(w["start_s"]), float(w["end_s"])) for w in windows.values()}
        if set(grid) != set(nodes):
            errors.append(f"window nodes {len(nodes)} do not match windows.json ({len(grid)} windows)")
        for idx in sorted(set(grid) & set(nodes)):
            if grid[idx] != nodes[idx]:
                errors.append(f"w{idx:04d}: start_s or end_s differ from windows.json")
    return errors
