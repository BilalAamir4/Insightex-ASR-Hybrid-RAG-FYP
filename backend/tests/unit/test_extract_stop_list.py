"""ADR-0057 stop list: synthetic window records only."""
from __future__ import annotations

import copy
from pathlib import Path

import pytest

from insightex.extract.extraction_schema import check_window_record
from insightex.extract.stop_list import apply_stop_list, load_stop_list

LIST_FILE = Path(__file__).resolve().parents[3] / "config" / "m7_stop_list_v1.txt"
WORDS = ["data", "model", "code", "server", "machine learning", "machine learning model"]


def record(concepts, relations=()):
    return {"window": {"lecture_id": "fake", "window_index": 0, "start_s": 0.0, "end_s": 30.0},
            "concepts": [{"label": c, "aliases": []} for c in concepts],
            "relations": [{"head": h, "type": t, "tail": tl} for h, t, tl in relations],
            "important": False, "cue": None}


@pytest.fixture(scope="module")
def stop():
    return load_stop_list(LIST_FILE)


def test_list_file_holds_exactly_the_six_words(stop):
    from insightex.extract.extraction_schema import normalise
    assert len(stop) == 6
    assert stop == frozenset(normalise(w) for w in WORDS)


@pytest.mark.parametrize("word", WORDS)
def test_each_generic_word_is_dropped(stop, word):
    rec = record([word, "gradient descent"])
    assert apply_stop_list(rec, stop) == (1, 0)
    assert [c["label"] for c in rec["concepts"]] == ["gradient descent"]
    assert check_window_record(rec) == []


@pytest.mark.parametrize("variant", ["Model", "MODEL", "Machine-Learning", "machine  learning", "Data."])
def test_case_punctuation_and_spacing_variants_are_dropped(stop, variant):
    rec = record([variant])
    assert apply_stop_list(rec, stop) == (1, 0)
    assert rec["concepts"] == []
    assert check_window_record(rec) == []


@pytest.mark.parametrize("near_miss", ["models", "data point", "training data", "model selection", "decoder",
                                       "machine learning models", "codebook", "k", "tp"])
def test_near_misses_are_kept(stop, near_miss):
    rec = record([near_miss])
    before = copy.deepcopy(rec)
    assert apply_stop_list(rec, stop) == (0, 0)
    assert rec == before


def test_alias_match_does_not_drop_the_concept(stop):
    rec = record(["linear regression"])
    rec["concepts"][0]["aliases"] = ["model"]
    assert apply_stop_list(rec, stop) == (0, 0)
    assert len(rec["concepts"]) == 1


def test_dependent_relation_is_dropped_and_counted_and_others_kept(stop):
    rec = record(["model", "overfitting", "underfitting", "learning rate", "gradient descent"],
                 [("overfitting", "part_of", "model"), ("model", "contrasts_with", "underfitting"),
                  ("overfitting", "contrasts_with", "underfitting"),
                  ("learning rate", "part_of", "gradient descent")])
    assert apply_stop_list(rec, stop) == (1, 2)
    assert [c["label"] for c in rec["concepts"]] == ["overfitting", "underfitting", "learning rate",
                                                     "gradient descent"]
    assert rec["relations"] == [{"head": "overfitting", "type": "contrasts_with", "tail": "underfitting"},
                                {"head": "learning rate", "type": "part_of", "tail": "gradient descent"}]
    assert check_window_record(rec) == []


def test_nothing_dropped_leaves_existing_relations_untouched(stop):
    rec = record(["k-means", "centroid"], [("centroid", "part_of", "k-means")])
    before = copy.deepcopy(rec)
    assert apply_stop_list(rec, stop) == (0, 0)
    assert rec == before


def test_empty_window_is_unchanged(stop):
    rec = record([])
    assert apply_stop_list(rec, stop) == (0, 0)
    assert check_window_record(rec) == []


def test_line_without_letters_is_rejected(tmp_path):
    p = tmp_path / "bad.txt"
    p.write_text("model\n--\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_stop_list(p)
