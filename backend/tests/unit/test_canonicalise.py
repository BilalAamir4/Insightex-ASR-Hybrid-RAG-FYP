"""ADR-0059 decisions 1, 4 and 6 on synthetic items: arm A rules, complete linkage (arm B), arm C over confirmed
candidates, and node names. No lecture text."""

import numpy as np
import pytest

from insightex.graph import canonicalise as cz
from insightex.graph.graph_schema import validate_graph

LECTURE = "sha256-" + "0" * 32


def extraction(windows):
    """windows: list of lists of (label, [aliases]) per window index 0.."""
    return {"schema_version": 1, "lecture_id": LECTURE, "producer": {"kind": "model", "name": "synthetic"},
            "windows": [{"window": {"lecture_id": LECTURE, "window_index": i, "start_s": 30.0 * i,
                                    "end_s": 30.0 * i + 30},
                         "concepts": [{"label": lab, "aliases": al} for lab, al in concepts],
                         "relations": [], "important": False, "cue": None, "is_recap": False}
                        for i, concepts in enumerate(windows)]}


def labels(items, clusters):
    return [[items[i].label for i in c] for c in clusters]


def test_build_items_first_appearance_windows_and_aliases():
    lec = cz.build_items(extraction([
        [("Gradient Descent ", ["GD", "Gradient Descent"]), ("Loss", [])],
        [],
        [("Loss", ["cost"]), ("Gradient Descent", ["GD"])],
    ]))
    assert [it.label for it in lec.items] == ["Gradient Descent", "Loss"]
    gd, loss = lec.items
    assert gd.first == (0, 0) and gd.windows == {0, 2} and [a.text for a in gd.aliases] == ["GD"]
    assert loss.first == (0, 1) and [a.text for a in loss.aliases] == ["cost"]
    assert lec.records == 4 and lec.windows == [0, 1, 2]


def test_arm_a_keys_and_alias_evidence():
    lec = cz.build_items(extraction([
        [("Learning Rates", ["LR", "a very long alias that has six tokens"]), ("the learning-rate", [])],
        [("LR", []), ("six tokens", []), ("Momentum", [])],
        [("...", []), ("!!!", [])],
    ]))
    clusters = cz.arm_a(lec.items, alias_max_tokens=5)
    assert labels(lec.items, clusters) == [["Learning Rates", "the learning-rate", "LR"], ["six tokens"],
                                           ["Momentum"], ["..."], ["!!!"]]  # empty keys never merge


def test_arm_a_alias_longer_than_limit_is_not_evidence():
    lec = cz.build_items(extraction([[("Alpha", ["one two three four five six"])], [("one two three four five six", [])]]))
    assert len(cz.arm_a(lec.items, alias_max_tokens=5)) == 2
    assert len(cz.arm_a(lec.items, alias_max_tokens=6)) == 1


def test_complete_linkage_never_chains():
    sim = np.array([[1, .9, .5], [.9, 1, .9], [.5, .9, 1]])
    groups = cz.complete_linkage(3, lambda a, b: float(sim[a][b]), 0.8, [True] * 3)
    assert groups == [[0, 1], [2]]  # tie (0,1)/(1,2) goes to the smaller pair; 0-2 at 0.5 blocks the chain
    assert cz.complete_linkage(3, lambda a, b: float(sim[a][b]), 0.4, [True] * 3) == [[0, 1, 2]]
    assert cz.complete_linkage(3, lambda a, b: float(sim[a][b]), 0.95, [True] * 3) == [[0], [1], [2]]


def test_arm_b_threshold_and_short_key_exclusion():
    lec = cz.build_items(extraction([[("neural net", []), ("neural network", []), ("NN", []), ("nets", [])]]))
    units = cz.arm_a(lec.items, 5)
    sim = np.ones((4, 4))
    sim[0, 3] = sim[3, 0] = sim[1, 3] = sim[3, 1] = 0.2
    clusters = cz.arm_b(lec.items, units, sim, tau=0.9, min_chars=4)
    # "nn" (2 characters) never merges by embedding; "nets" -> key "net" (3) is excluded too
    assert labels(lec.items, clusters) == [["neural net", "neural network"], ["NN"], ["nets"]]


def test_initials_pairs_and_candidates():
    lec = cz.build_items(extraction([[("Support Vector Machine", []), ("kernel trick", [])], [("SVM", [])]]))
    units = cz.arm_a(lec.items, 5)
    assert cz.initials_pairs(lec.items, units) == {(0, 2): (2, 0)}
    sim = np.eye(3)
    cands = cz.arm_c_candidates(lec.items, units, sim, tau_low=0.6, min_chars=4)
    assert [(c.units, c.initials, c.names) for c in cands] == [((0, 2), True, ("Support Vector Machine", "SVM"))]
    sim[0, 1] = sim[1, 0] = 0.7
    cands = cz.arm_c_candidates(lec.items, units, sim, tau_low=0.6, min_chars=4)
    assert [c.units for c in cands] == [(0, 1), (0, 2)]  # cosine first, highest first


def test_arm_c_complete_linkage_over_confirmed():
    units = [[0], [1], [2]]
    cands = [cz.Candidate((0, 1), .9, False, ("a", "b")), cz.Candidate((1, 2), .8, False, ("b", "c")),
             cz.Candidate((0, 2), .7, False, ("a", "c"))]
    assert cz.arm_c(units, cands, {(0, 1), (1, 2)}) == [[0, 1], [2]]
    assert cz.arm_c(units, cands, {(0, 1), (1, 2), (0, 2)}) == [[0, 1, 2]]
    assert cz.arm_c(units, cands, set()) == [[0], [1], [2]]


def _name(windows, clusters_fn=None):
    lec = cz.build_items(extraction(windows))
    clusters = clusters_fn(lec.items) if clusters_fn else [list(range(len(lec.items)))]
    return lec, cz.name_nodes(lec.items, clusters, alias_max_tokens=5, short_max_chars=5)


def test_label_prefers_latin_then_windows_then_earliest():
    _, n = _name([[("سیکھنے کی شرح", []), ("learning rate", [])], [("Learning-Rate", [])], [("Learning-Rate", [])]])
    assert n.nodes[0].label == "Learning-Rate"  # Latin, 2 windows beats 1
    assert sorted(n.nodes[0].aliases) == n.nodes[0].aliases
    assert "learning rate" not in n.nodes[0].aliases  # same key as the label
    assert "سیکھنے کی شرح" in n.nodes[0].aliases
    _, n = _name([[("learning rate", [])], [("Learning Rate", [])]])
    assert n.nodes[0].label == "learning rate" and n.nodes[0].aliases == []  # tie on windows: earliest


def test_short_label_takes_long_form():
    _, n = _name([[("SVM", [])], [("SVM", [])], [("support vector machine", [])]])
    assert n.nodes[0].label == "support vector machine" and n.nodes[0].aliases == ["SVM"]
    _, n = _name([[("LR", ["learning rate"])], [("LR", [])]])  # a model alias recorded on the short item
    assert n.nodes[0].label == "learning rate" and n.nodes[0].aliases == ["LR"]
    _, n = _name([[("LR", ["logistic"])]])  # initials do not match: the short label stays (note of 2026-12-15)
    assert n.nodes[0].label == "LR" and n.nodes[0].aliases == ["logistic"]
    _, n = _name([[("LR", ["logistic regression"])]])
    assert n.nodes[0].label == "logistic regression" and n.nodes[0].aliases == ["LR"]
    _, n = _name([[("LR", ["L-R"])]])  # no long form: stays short
    assert n.nodes[0].label == "LR"


def test_non_latin_fallback():
    _, n = _name([[("سیکھنے کی شرح", ["learning rate"])]])
    assert n.nodes[0].label == "learning rate" and n.non_latin_labels == 0
    _, n = _name([[("سیکھنے کی شرح", ["شرح"])]])
    assert n.nodes[0].label == "سیکھنے کی شرح" and n.non_latin_labels == 1


def test_long_and_shared_aliases_dropped_and_counted():
    _, n = _name([[("Alpha", ["one two three four five six", "AB"]), ("Beta", ["ab", "B1"])]],
                   lambda items: [[0], [1]])
    assert n.dropped_long_aliases == 1
    assert n.dropped_shared_aliases == 2  # "AB" and "ab" share a key: dropped from both nodes
    assert [(x.label, x.aliases) for x in n.nodes] == [("Alpha", []), ("Beta", ["B1"])]


def _graph(lec, naming):
    windows = [{"id": f"w{i:04d}", "index": i, "start_s": 30.0 * i, "end_s": 30.0 * i + 30} for i in lec.windows]
    concepts, edges = [], []
    for k, node in enumerate(naming.nodes, start=1):
        cid = f"c{k:04d}"
        concepts.append({"id": cid, "label": node.label, "aliases": node.aliases,
                         "first_window": f"w{node.windows[0]:04d}", "support": len(node.windows)})
        edges += [{"type": "mentioned_in", "source": cid, "target": f"w{w:04d}"} for w in node.windows]
    return {"schema_version": 1, "lecture_id": LECTURE, "extraction": {"sha256": "a" * 64, "key": "0" * 16},
            "canonicaliser": {"arm": "A", "config_sha256": "b" * 64, "key_rules": "key-v1", "encoder": None,
                              "tau": None, "tau_low": None, "prompt_sha256": None, "model_digest": None},
            "windows": windows, "concepts": concepts, "edges": edges,
            "stats": {"items": len(lec.items), "nodes": len(concepts), "mention_edges": len(edges),
                      "dropped_long_aliases": naming.dropped_long_aliases,
                      "dropped_shared_aliases": naming.dropped_shared_aliases,
                      "non_latin_labels": naming.non_latin_labels, "model_relations_seen": 0,
                      "model_relations_used": 0, "merged_away_relations": 0, "failed_extraction_windows": 0}}


@pytest.mark.parametrize("arm", ["0", "A"])
def test_named_nodes_pass_the_graph_schema_checks(arm):
    lec = cz.build_items(extraction([
        [("Support Vector Machine", ["SVM"]), ("kernel", ["kernels", "kernel trick"])],
        [("SVM", []), ("Kernels", [])],
        [("margin", ["Margin", "one two three four five six"]), ("سیکھنے کی شرح", [])],
    ]))
    clusters = cz.arm_zero(lec.items) if arm == "0" else cz.arm_a(lec.items, 5)
    naming = cz.name_nodes(lec.items, clusters, 5, 5)
    assert validate_graph(_graph(lec, naming)) == []
