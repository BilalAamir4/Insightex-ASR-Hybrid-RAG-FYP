"""Schema v2 draft (ADR-0060 E2): quote normalisation, the quote check, the v2 format, parsing and the v1 projection.
Synthetic text only."""

import json

import pytest

from insightex.extract.calls import CallPlan, WindowText
from insightex.extract.extraction_schema import check_document
from insightex.extract.prompts import extraction_format
from insightex.extract.xi import schema_v2 as v2

TEXT = "Gradient descent ek optimisation method hai, jo loss ko step by step kam karta hai. یہ ماڈل ‌سیکھتا ہے۔"
GRID = {3: WindowText(3, 90.0, 120.0, TEXT)}


def test_quote_tokens_rules():
    assert v2.quote_tokens("  Loss,  ko-step!! ") == ["loss", "ko", "step"]
    assert v2.quote_tokens("ＧＲＡＤＩＥＮＴ") == ["gradient"]  # NFKC + case-fold
    assert v2.quote_tokens("ماڈل۔ سیکھتا") == ["ماڈل", "سیکھتا"]  # Urdu full stop (P*) is a separator


def test_in_order_matches_is_the_longest_common_subsequence():
    assert v2.in_order_matches(list("abcd"), list("xaybzd")) == 3
    assert v2.in_order_matches(list("dcba"), list("abcd")) == 1  # order counts


RULE = v2.QuoteRule(0.8, 300, 4, 2, frozenset({"a", "an", "the", "of", "and", "is"}))


def names(*ns):
    return v2.window_name_tokens([{"label": n, "aliases": []} for n in ns])


@pytest.mark.parametrize("quote,ns,reasons", [
    ("gradient descent ek optimisation method", ["gradient descent"], []),        # exact; 3 outside the names
    ("Gradient  descent, ek optimisation METHOD!", ["gradient descent"], []),     # case, punctuation, spacing
    ("gradient descent ek naya optimisation method", ["gradient descent"], []),   # 5 of 6 in order = 83%
    ("gradient descent ek bohat naya optimisation method", ["x"], ["below_share"]),  # 5 of 7 = 71%
    ("method optimisation ek descent gradient", ["x"], ["below_share"]),          # wrong order
    ("gradient descent", ["gradient descent"], ["too_short", "name_only"]),       # a bare name
    ("descent", ["gradient descent"], ["too_short", "name_only"]),                # part of the name
    ("gradient descent ek optimisation", ["gradient descent", "optimisation"], ["name_only"]),  # another concept's name
    ("loss ko step by", ["loss"], []),                                            # 3 outside: ko, step, by
    ("x" * 301, ["x"], ["too_long"]),
    ("...", ["x"], ["no_tokens"]),
])
def test_check_quote(quote, ns, reasons):
    assert v2.check_quote(quote, names(*ns), TEXT, RULE)[0] == reasons


def test_window_names_include_aliases_and_every_concept():
    got = v2.window_name_tokens([{"label": "Batch learning", "aliases": ["offline learning"]},
                                 {"label": "online learning", "aliases": []}, "junk"])
    assert got == {"batch", "learning", "offline", "online"}


def test_a_title_phrase_naming_two_concepts_is_evidence_for_neither():
    window = "today batch versus online learning"
    ns = names("batch learning", "online learning")
    assert v2.check_quote("batch versus online learning", ns, window, RULE)[0] == ["name_only"]  # only "versus"


def test_stopwords_do_not_count_outside_the_name():
    window = "batch learning is the old way of training"
    assert v2.check_quote("batch learning is the", names("batch learning"), window, RULE)[0] == ["name_only"]
    assert v2.check_quote("batch learning is the old way", names("batch learning"), window, RULE)[0] == []


def test_share_exactly_80_percent_passes():
    got, share = v2.check_quote("gradient descent ek optimisation zzz", names("gd"), TEXT, RULE)
    assert got == [] and share == 0.8


def test_format_v2_is_v1_plus_evidence():
    f1, f2 = extraction_format([3]), v2.extraction_format_v2([3], 300)
    c2 = f2["properties"]["windows"]["items"]["properties"]["concepts"]["items"]
    assert c2["required"] == ["label", "aliases", "evidence"] and c2["properties"]["evidence"]["maxLength"] == 300
    del c2["properties"]["evidence"]
    c2["required"] = ["label", "aliases"]
    assert f2 == f1  # nothing else differs
    assert "evidence" not in json.dumps(extraction_format([3]))  # v1 builder untouched


def reply(concepts, relations=()):
    return json.dumps({"windows": [{"window_index": 3, "concepts": concepts, "relations": list(relations),
                                    "important": False, "cue": None, "is_recap": False}]})


def test_unquoted_concept_dropped_and_its_relation_counted_once_as_dangling():
    concepts = [{"label": "gradient descent", "aliases": [], "evidence": "Gradient descent ek optimisation method hai"},
                {"label": "loss function", "aliases": ["loss"], "evidence": "the loss is minimised by the model"}]
    rel = [{"head": "loss function", "type": "part_of", "tail": "gradient descent"},
           {"head": "gradient descent", "type": "part_of", "tail": "gradient descent"}]
    out = v2.parse_reply_v2(reply(concepts, rel), None, CallPlan((3,), ()), "lec", GRID, RULE)[3]
    assert out.valid and out.dropped_unquoted == 1 and out.dropped_relations == 1 and out.dropped_self_relations == 1
    assert [c["label"] for c in out.record["concepts"]] == ["gradient descent"]
    assert out.quote_failures == [{"label": "loss function", "reason": "below_share", "reasons": ["below_share"],
                                  "share": 0.2857}]  # loss, by: 2 of 7
    assert out.quote_shares == [1.0, 0.2857]
    doc = v2.to_v1_document({"schema_version": 2, "lecture_id": "lec", "producer": {"kind": "model", "name": "x"},
                             "windows": [out.record]})
    assert check_document(doc) == [] and "evidence" not in json.dumps(doc)


def test_missing_evidence_is_a_window_error_for_the_retry():
    out = v2.parse_reply_v2(reply([{"label": "gradient descent", "aliases": []}]), None, CallPlan((3,), ()), "lec",
                            GRID, RULE)[3]
    assert not out.valid and out.category == "schema_invalid" and "evidence" in out.errors[0]


def test_schema_v2_json_is_v1_plus_evidence():
    from pathlib import Path

    import insightex.extract as pkg
    base = Path(pkg.__file__).parent
    s1 = json.loads((base / "extraction.schema.json").read_text())
    s2 = json.loads((base / "xi" / "extraction_v2.schema.json").read_text())
    assert "evidence" in json.dumps(s2) and "evidence" not in json.dumps(s1)
