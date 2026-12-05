"""Pooled scorer (ADR-0060 decisions 5 to 7) on synthetic fixtures: the lexical lenient rule L1, the greedy one-to-one
extra pairs, the adoption rule, and per-lecture scoring of a run directory."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import xi_score as x
from matching import match_window


@pytest.mark.parametrize("a,b,ok", [
    ("k-means clustering", "k means clustering", True),
    ("k mean clustering", "K-Means Clustering", True),  # plural folded
    ("decision trees", "decision tree", True),
    ("the confusion matrix", "confusion matrix", True),  # article dropped
    ("matrix confusion", "confusion matrix", True),  # word order ignored
    ("SVM", "support vector machine", True),  # acronym
    ("support vector machine", "SVM", True),
    ("batch learning", "problem of batch learning", False),  # broader/narrower stay apart (guide)
    ("accuracy", "precision", False),
    ("loss", "class", False),  # "ss" endings untouched; different words
    ("ML", "machine", False),  # a single-token name has no acronym
])
def test_lexical_rule(a, b, ok):
    assert x.lexical_match([a], [b]) is ok


def concept(label, aliases=()):
    return {"label": label, "aliases": list(aliases)}


def rec(i, concepts):
    return {"window": {"lecture_id": "lec", "window_index": i, "start_s": 0.0, "end_s": 30.0},
            "concepts": concepts, "relations": [], "important": False, "cue": None}


def test_lenient_extra_only_on_string_rule_leftovers_and_one_to_one():
    pred = rec(0, [concept("decision trees"), concept("decision tree classifier"), concept("SVM")])
    gold = rec(0, [concept("decision tree"), concept("support vector machine"), concept("overfitting")])
    s = match_window(pred, gold, 0)
    assert s.concept_tp == 0
    extra = x.lenient_extra(s, x.lexical_similarity, 1.0)
    assert [(p, g) for p, g, _ in extra] == [("decision trees", "decision tree"), ("SVM", "support vector machine")]


def test_adoption_rule():
    def score(name, tps, pooled, recall=0.3, valid=True):
        return {"name": name, "valid": valid, "pooled": {"f1": pooled, "recall": recall},
                "lectures": {k: {"string_rule": {"tp": t, "f1": 0.0}} for k, t in zip(("day4", "heldout", "fresh"), tps)}}
    rule = x.load_config()["adoption"]
    assert rule["approved"] is True and rule["max_lecture_tp_loss"] == 1 and rule["min_pooled_f1_gain"] == 0.03
    cur = score("A", [8, 11, 3], 0.154)
    d = x.adoption_decision(cur, score("E2-v5", [7, 13, 6], 0.20), rule)  # Day 4 loses one match: allowed
    assert d["decision"] == "adopt" and d["rule_status"] == "approved" and d["lecture_tp_loss"]["day4"] == 1
    assert x.adoption_decision(cur, score("E2-v5", [6, 14, 6], 0.20), rule)["decision"] == "keep_current"  # loses 2
    assert x.adoption_decision(cur, score("E2-v5", [8, 11, 3], 0.18), rule)["decision"] == "keep_current"  # +0.026
    assert x.adoption_decision(cur, score("E2-v5", [8, 11, 3], 0.184), rule)["decision"] == "adopt"  # +0.030
    assert x.adoption_decision(cur, score("E2-v5", [9, 12, 4], 0.3, valid=False), rule)["decision"] == "keep_current"
    assert x.adoption_decision(cur, score("E1-gemini", [20, 20, 10], 0.5), rule)["decision"] == "keep_current"


def test_score_lecture_on_a_synthetic_run(tmp_path, monkeypatch):
    lec = "yt-YyXP7yCfOIU"  # a dev lecture id, with a synthetic gold passed in directly (no file read)
    gold = {"schema_version": 1, "lecture_id": lec, "producer": {"kind": "human", "name": "t"},
            "windows": [rec(0, [concept("k means clustering")]), rec(1, [])]}
    for w in gold["windows"]:
        w["window"]["lecture_id"] = lec
    model = {"schema_version": 1, "lecture_id": lec, "producer": {"kind": "model", "name": "m"},
             "windows": [rec(0, [concept("k mean clustering"), concept("centroid")]), rec(1, [concept("data")])]}
    for w in model["windows"]:
        w["window"]["lecture_id"] = lec
    (tmp_path / "extraction.json").write_text(json.dumps(model))
    (tmp_path / "run.json").write_text(json.dumps({"run_version": 1, "windows": [
        {"window_index": 0, "valid": True, "attempt_used": 1}, {"window_index": 1, "valid": True, "attempt_used": 1}]}))
    out = x.score_lecture(tmp_path, lec, gold, x.lexical_similarity, 1.0)
    assert out["valid"] and out["string_rule"]["tp"] == 0 and out["string_rule"]["pred"] == 3
    assert out["lenient"]["tp"] == 1 and out["concepts_per_window"] == {"model": 1.5, "gold": 0.5}


def test_lenient_refused_until_approved(monkeypatch):
    cfg = x.load_config()
    assert cfg["lenient_rule"]["approved"] is True and cfg["lenient_rule"]["method"] == "lexical"
    monkeypatch.setattr(x, "load_config", lambda: {**cfg, "lenient_rule": {**cfg["lenient_rule"], "approved": False}})
    with pytest.raises(SystemExit, match="not approved"):
        x.main(["score", "--name", "A", "--lenient", "--run", "day4=a", "--run", "heldout=b", "--run", "fresh=c"])


def test_frozen_gold_hashes():
    for lec in x.DEV_SET:
        x.load_dev_gold(lec)  # raises if a frozen gold file changed
