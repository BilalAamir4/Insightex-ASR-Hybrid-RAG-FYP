"""M8 graph schema v1 (ADR-0059 decision 10, Amendment 3): copies, JSON Schema parity, key rule and the checks.

Synthetic graphs only; no lecture text.
"""

import copy
import json

import jsonschema
import pytest

from insightex.core.config import repo_root
from insightex.graph import graph_schema as gs

TOOL_DIR = repo_root() / "tools" / "cluster_concepts"
PROD_DIR = repo_root() / "backend" / "src" / "insightex" / "graph"


@pytest.mark.parametrize("name", ["graph_schema.py", "graph.schema.json"])
def test_tool_copy_is_byte_identical(name):
    """tools/ may not import backend/, so it keeps its own copy; this test is what keeps the copies equal."""
    assert (TOOL_DIR / name).read_bytes() == (PROD_DIR / name).read_bytes(), f"copy {name} again to {TOOL_DIR}"


def test_schema_constants_match_the_json_schema():
    schema = gs.load_schema()
    jsonschema.Draft202012Validator.check_schema(schema)
    assert schema["properties"]["schema_version"]["const"] == gs.SCHEMA_VERSION == 1
    assert tuple(schema["properties"]["canonicaliser"]["properties"]["arm"]["enum"]) == gs.ARMS
    assert tuple(schema["properties"]["stats"]["required"]) == gs.STATS_FIELDS
    assert tuple(schema["$defs"]["edge"]["oneOf"][1]["properties"]["relation"]["enum"]) == gs.RELATION_TYPES
    assert schema["$defs"]["nonblank"]["maxLength"] == gs.NAME_MAX
    assert schema["$defs"]["concept_node"]["properties"]["support"]["minimum"] == 1


def _windows(n):
    return [{"id": f"w{i:04d}", "index": i, "start_s": 30.0 * i, "end_s": 30.0 * (i + 1)} for i in range(n)]


def _graph():
    """Three windows, two concepts: c0001 in w0000 and w0002, c0002 in w0001."""
    return {
        "schema_version": 1,
        "lecture_id": "sha256-" + "0" * 32,
        "extraction": {"sha256": "a" * 64, "key": "0123456789abcdef"},
        "canonicaliser": {"arm": "A", "config_sha256": "b" * 64, "key_rules": gs.KEY_RULES_VERSION,
                          "encoder": None, "tau": None, "tau_low": None, "prompt_sha256": None, "model_digest": None},
        "windows": _windows(3),
        "concepts": [
            {"id": "c0001", "label": "Alpha Beta", "aliases": ["AB", "alpha-betas x"], "first_window": "w0000",
             "support": 2},
            {"id": "c0002", "label": "Gamma", "aliases": [], "first_window": "w0001", "support": 1},
        ],
        "edges": [
            {"type": "mentioned_in", "source": "c0001", "target": "w0000"},
            {"type": "mentioned_in", "source": "c0001", "target": "w0002"},
            {"type": "mentioned_in", "source": "c0002", "target": "w0001"},
        ],
        "stats": {"items": 3, "nodes": 2, "mention_edges": 3, "dropped_long_aliases": 0, "dropped_shared_aliases": 0,
                  "non_latin_labels": 0,
                  "model_relations_seen": 1, "model_relations_used": 0, "merged_away_relations": 0,
                  "failed_extraction_windows": 0},
    }


def _windows_doc(n):
    return {"schema_version": 2, "windows": [{"id": i, "start": 30.0 * i, "end": 30.0 * (i + 1), "text": "t"}
                                             for i in range(n)]}


def test_valid_graph_passes_both_validators():
    g = _graph()
    jsonschema.validate(g, gs.load_schema())
    assert gs.validate_graph(g, _windows_doc(3)) == []


def test_model_relation_edge_is_valid_when_counted():
    g = _graph()
    g["edges"].append({"type": "model_relation", "source": "c0001", "target": "c0002", "relation": "part_of",
                       "evaluated": False})
    g["stats"]["model_relations_used"] = 1
    jsonschema.validate(g, gs.load_schema())
    assert gs.validate_graph(g) == []


def _mutate(fn):
    g = copy.deepcopy(_graph())
    fn(g)
    return g


CASES = {
    "support_mismatch": (lambda g: g["concepts"][0].update(support=1), "support"),
    "no_mention_edge": (lambda g: g["edges"].pop(2), "no mentioned_in edge"),
    "dangling_target": (lambda g: g["edges"][0].update(target="w0009"), "does not exist"),
    "dangling_source": (lambda g: g["edges"][0].update(source="c0009"), "does not exist"),
    "duplicate_concept_id": (lambda g: g["concepts"][1].update(id="c0001"), "duplicate id"),
    "id_not_sequential": (lambda g: g["concepts"][1].update(id="c0005"), "id is not"),
    "window_id_index": (lambda g: g["windows"][1].update(index=7), "does not match its index"),
    "alias_label_key": (lambda g: g["concepts"][1].update(aliases=["the gamma."]), "label's key"),
    "alias_two_concepts": (lambda g: g["concepts"][1].update(aliases=["ab"]), "also appears under"),
    "alias_repeat_key": (lambda g: g["concepts"][0].update(aliases=["AB", "ab."]), "repeats"),
    "aliases_unsorted": (lambda g: g["concepts"][0].update(aliases=["alpha-betas x", "AB"]), "not sorted"),
    "first_window": (lambda g: g["concepts"][0].update(first_window="w0002"), "first_window"),
    "order": (lambda g: (g["concepts"].reverse(), g["concepts"][0].update(id="c0001"),
                         g["concepts"][1].update(id="c0002"),
                         [e.update(source={"c0001": "c0002", "c0002": "c0001"}[e["source"]]) for e in g["edges"]]),
              "ordered by first appearance"),
    "stats_nodes": (lambda g: g["stats"].update(nodes=3), "stats.nodes"),
    "stats_mentions": (lambda g: g["stats"].update(mention_edges=2), "stats.mention_edges"),
    "stats_non_latin": (lambda g: g["stats"].update(non_latin_labels=1), "stats.non_latin_labels"),
    "relation_evaluated": (lambda g: g["edges"].append({"type": "model_relation", "source": "c0001",
                                                        "target": "c0002", "relation": "part_of",
                                                        "evaluated": True}), "evaluated"),
    "self_relation": (lambda g: (g["edges"].append({"type": "model_relation", "source": "c0001", "target": "c0001",
                                                    "relation": "part_of", "evaluated": False}),
                                 g["stats"].update(model_relations_used=1)), "to itself"),
    "extra_field": (lambda g: g["concepts"][0].update(windows=["w0000"]), "unexpected fields"),
    "arm_zero": (lambda g: g["canonicaliser"].update(arm="0"), "canonicaliser.arm"),
}


@pytest.mark.parametrize("name", sorted(CASES))
def test_each_check_fires(name):
    fn, fragment = CASES[name]
    errors = gs.validate_graph(_mutate(fn))
    assert any(fragment in e for e in errors), errors


def test_windows_doc_must_match():
    assert any("do not match windows.json" in e for e in gs.validate_graph(_graph(), _windows_doc(4)))
    wd = _windows_doc(3)
    wd["windows"][1]["end"] = 59.0
    assert any("differ from windows.json" in e for e in gs.validate_graph(_graph(), wd))


def test_errors_never_quote_labels():
    g = _graph()
    g["concepts"][1]["aliases"] = ["ab"]
    g["concepts"][0]["support"] = 5
    text = json.dumps(gs.validate_graph(g))
    for word in ("Alpha", "Gamma", "alpha-betas", '"ab"', "AB"):
        assert word not in text


@pytest.mark.parametrize("label,key", [
    ("Gradient Descent", "gradient descent"),
    ("the Learning-Rates", "learning rate"),
    ("Probabilities", "probability"),
    ("Classes", "class"),
    ("boxes", "box"),
    ("Features", "feature"),
    ("Loss", "loss"),
    ("Analysis", "analysis"),
    ("Radius", "radius"),
    ("TPs", "tp"),  # all-caps acronym + "s" loses the "s", even at 3 characters
    ("GPUs", "gpu"),
    ("CNNs", "cnn"),
    ("the SVMs", "svm"),
    ("Bias", "bias"),
    ("biases", "bias"),
    ("aliases", "alias"),
    ("basis", "basis"),
    ("Axis", "axis"),
    ("atlas", "atla"),  # known limit: only "-ias" words keep a final "s" after "a"
    ("cases", "case"),
    ("databases", "database"),
    ("CLASSES", "class"),  # all caps but not acronym + lower-case s: the ordinary rules apply
    ("gas", "gas"),
    ("analyses", "analyse"),  # known limit: not "analysis"
    ("axes", "ax"),  # known limit: not "axis"
    ("deltas", "delta"),
    ("schemas", "schema"),
    ("Lambdas", "lambda"),
    ("formulas", "formula"),
    ("betas", "beta"),
    ("k_means/clustering", "k means clustering"),
    ("A", "a"),
    ("an  apple's   core.", "apples core"),
    ("Bayes' theorem", "bayes theorem"),
])
def test_arm_a_key(label, key):
    assert gs.arm_a_key(label) == key


def test_latin_script():
    assert gs.is_latin_script("k-means 2")
    assert gs.is_latin_script("Régression")
    assert not gs.is_latin_script("لرننگ ریٹ")
    assert not gs.is_latin_script("learning दर")
    assert not gs.is_latin_script("123")
