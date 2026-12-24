"""The M9 concept-name router (ADR-0061 decision 3) on synthetic graphs and a synthetic index only.

Every concept name here is made up (alpha, zeta function, ...); no lecture's labels, questions or text are used.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from insightex.core.config import load_settings
from insightex.graph import graph_schema as gs
from insightex.index.store import load_index, write_index
from insightex.retrieval import ask as ask_flow
from insightex.retrieval import router as rt
from insightex.retrieval import router_load
from insightex.retrieval import search as s
from insightex.retrieval.rewrite import FallbackReason, RewriteOutcome
from insightex.windows.build import build_windows

ROOT = Path(__file__).resolve().parents[3]
STOP_SHA = "8eab04a477e3fabc502387308032c59fad793223d0da08547c66a3454217877d"

SEGS = [{"id": i + 1, "start": i * 10.0 + 1.0, "end": i * 10.0 + 9.0, "text": f"seg {i}"} for i in range(24)]


@pytest.fixture
def index(tmp_path):
    windows = build_windows(SEGS, window_s=30, stride_s=30, duration_s=240)  # 8 windows, no overlap
    vectors = np.stack([np.eye(8, dtype=np.float32)[i] for i in range(len(windows))])
    write_index(tmp_path, windows, vectors, {"model": {"repo": "x", "revision": "y"}})
    return load_index(tmp_path)


def graph_doc(index_windows, concepts):
    """A schema-valid graph. `concepts`: [(label, aliases, [window ids])], in first-appearance order."""
    windows = [{"id": f"w{w['id']:04d}", "index": w["id"], "start_s": w["start"], "end_s": w["end"]}
               for w in index_windows]
    nodes, edges = [], []
    for n, (label, aliases, wids) in enumerate(concepts, start=1):
        cid = f"c{n:04d}"
        nodes.append({"id": cid, "label": label, "aliases": sorted(aliases), "first_window": f"w{min(wids):04d}",
                      "support": len(set(wids))})
        edges += [{"type": "mentioned_in", "source": cid, "target": f"w{w:04d}"} for w in sorted(set(wids))]
    return {
        "schema_version": 1, "lecture_id": "sha256-" + "0" * 32,
        "extraction": {"sha256": "a" * 64, "key": "0123456789abcdef"},
        "canonicaliser": {"arm": "B", "config_sha256": "b" * 64, "key_rules": gs.KEY_RULES_VERSION,
                          "encoder": {"id": "m", "revision": "r"}, "tau": 0.95, "tau_low": None,
                          "prompt_sha256": None, "model_digest": None},
        "windows": windows, "concepts": nodes, "edges": edges,
        "stats": {"items": len(nodes), "nodes": len(nodes), "mention_edges": len(edges), "dropped_long_aliases": 0,
                  "dropped_shared_aliases": 0, "non_latin_labels": sum(not gs.is_latin_script(c[0]) for c in concepts),
                  "model_relations_seen": 0, "model_relations_used": 0, "merged_away_relations": 0,
                  "failed_extraction_windows": 0},
    }


CONCEPTS = [  # in first-appearance order, as graph.json requires
    ("Zeta", [], [0]),  # 0: a shorter name inside concept 1's
    ("Zeta Function", ["zeta fn"], [5, 1]),  # 1: first mention w0001
    ("model", ["linear model"], [2]),  # 2: stop-listed label, its alias still matches
    ("تیٹا", [], [2]),  # 3: non-Latin label
    ("data", [], [3]),  # 4: stop-listed only
    ("gamma gain", [], [4]),  # 5: ties with 7 (2 tokens, 10 characters)
    ("Omega-Ratio", [], [6]),  # 6: hyphenated label
    ("delta gain", [], [7]),  # 7
]


@pytest.fixture
def stop():
    keys = rt.load_stop_keys(ROOT / "config" / "m7_stop_list_v1.txt", STOP_SHA)
    assert keys is not None
    return keys


@pytest.fixture
def graph(index, stop):
    doc = graph_doc(index.windows, CONCEPTS)
    assert gs.validate_graph(doc, {"windows": index.windows}) == []  # the fixture is a real graph.json shape
    return rt.prepare(doc, stop, index.windows)


# ---------- stop list ----------

def test_stop_list_keys_and_hash_check(tmp_path):
    path = ROOT / "config" / "m7_stop_list_v1.txt"
    settings = load_settings()
    assert settings.retrieval.router_stop_list_sha256 == STOP_SHA and settings.retrieval.router_stop_list_file == path
    assert router_load.stop_keys(settings) == {"data", "model", "code", "server", "machine learning",
                                               "machine learning model"}
    assert rt.load_stop_keys(path, "0" * 64) is None  # mismatch disables the router
    assert rt.load_stop_keys(tmp_path / "missing.txt", STOP_SHA) is None


def test_router_is_off_by_default():
    assert load_settings().retrieval.router_enabled is False  # ADR-0061 decision 7: off until the gate passes


# ---------- matching ----------

def m(graph, *texts):
    return rt.match(graph, list(texts))


def test_exact_key_match_with_key_v1_variants(graph):
    for q in ("where is the zeta function defined?", "Zeta-Functions kab explain kiya?", "zeta_function, please",
              "ZETA FUNCTION!"):
        assert m(graph, q).concepts == (1,), q
    assert m(graph, "explain the zeta fn").concepts == (1,)  # an alias
    assert m(graph, "what is omega ratio").concepts == (6,)  # hyphen in the label, space in the question
    assert m(graph, "what is omega/ratio").concepts == (6,)
    assert m(graph, "تیٹا کیا ہے؟").concepts == (3,)  # non-Latin label, Urdu question mark removed


def test_no_fuzzy_no_substring_no_partial_token(graph):
    for q in ("zetafunction", "omegaratio", "the zet function", "gain", "nothing here"):
        assert not m(graph, q).triggered, q
    assert m(graph, "zetas").concepts == (0,)  # plural of "zeta" by key-v1, not fuzzy


def test_stop_list_keys_never_trigger_but_other_keys_of_the_node_do(graph):
    assert not m(graph, "what does the model do with data?").triggered
    assert m(graph, "how is a linear model fitted").concepts == (2,)  # the stop-listed node's alias still matches


def test_longest_match_wins_over_both_texts(graph):
    assert m(graph, "zeta function").concepts == (1,)  # 2 tokens beat "zeta" (1 token)
    assert m(graph, "zeta kya hai", "what is the zeta function").concepts == (1,)  # the longer match is in the rewrite
    assert m(graph, "zeta and omega ratio").concepts == (6,)  # 2 tokens beat 1


def test_ties_use_every_node_in_time_order(graph):
    r = m(graph, "delta gain vs gamma gain")
    assert r.concepts == (5, 7) and r.ranking == [4, 7]  # union in ascending time
    one = m(graph, "zeta function")
    assert one.ranking == [1, 5]  # one node: ascending time = order of first mention


def test_character_count_breaks_a_token_tie(index, stop):
    g = rt.prepare(graph_doc(index.windows, [("ab cd", [], [3]), ("abc def", [], [1])]), stop, index.windows)
    assert m(g, "ab cd and abc def").concepts == (1,)


def test_shared_key_across_nodes_matches_both(index, stop):
    g = rt.prepare(graph_doc(index.windows, [("Kappa Rule", [], [6]), ("kappa rules", [], [2])]), stop, index.windows)
    r = m(g, "kappa rule")
    assert r.concepts == (0, 1) and r.ranking == [2, 6]


def test_empty_graph_and_empty_question(index, stop):
    g = rt.prepare(graph_doc(index.windows, []), stop, index.windows)
    assert g.max_tokens == 0 and not m(g, "zeta function").triggered and g.windows_with_any_concept == ()
    only_stop = rt.prepare(graph_doc(index.windows, [("data", [], [1])]), stop, index.windows)
    assert only_stop.max_tokens == 0 and not m(only_stop, "data").triggered


def test_windows_with_any_concept(graph):
    assert graph.windows_with_any_concept == (0, 1, 2, 3, 4, 5, 6, 7)


def test_a_graph_from_another_index_is_refused(index, stop):
    doc = graph_doc(index.windows, CONCEPTS)
    doc["windows"][3]["start_s"] += 1.0
    with pytest.raises(rt.GraphMismatch):
        rt.prepare(doc, stop, index.windows)
    with pytest.raises(rt.GraphMismatch):
        rt.prepare(graph_doc(index.windows[:7], CONCEPTS[:1]), stop, index.windows)


def test_prepare_dir_falls_back_to_none(tmp_path, index, stop):
    (tmp_path / "graph.json").write_text("{not json", encoding="utf-8")
    assert router_load.prepare_dir(tmp_path, stop, index) is None
    (tmp_path / "graph.json").write_text(json.dumps(graph_doc(index.windows, CONCEPTS)), encoding="utf-8")
    assert router_load.prepare_dir(tmp_path, stop, index) is not None


# ---------- the ask flow ----------

def _encoder(text):
    v = np.zeros((1, 8), dtype=np.float32)
    v[0, 3 if "rewrite" in text else 0] = 1.0
    v[0, 1] = 0.5
    return v / np.linalg.norm(v)


def _with(rewrite):
    return lambda q: RewriteOutcome(rewrite, None if rewrite else FallbackReason.LLM_NOT_LOADED, None)


@pytest.mark.parametrize("rewrite", [None, "a rewrite"])
def test_no_trigger_is_byte_identical_to_the_vector_path(index, graph, rewrite):
    settings = load_settings()
    q = "what did he say about the example?"
    off = ask_flow.ask(settings, index, q, encode=_encoder, rewriter=_with(rewrite))
    on = ask_flow.ask(settings, index, q, encode=_encoder, rewriter=_with(rewrite), graph=graph)
    assert on.ranked == off.ranked and on.citations == off.citations  # scores bit for bit
    assert on.route == off.route == "vector" and on.match == rt.NO_MATCH


def test_trigger_adds_the_graph_ranking_as_a_third_rrf_ranking(index, graph):
    settings = load_settings()
    out = ask_flow.ask(settings, index, "zeta function?", encode=_encoder, rewriter=_with("a rewrite"), graph=graph)
    first = [h.window_id for h in s.rank_all(index, _encoder("zeta function?"))]
    second = [h.window_id for h in s.rank_all(index, _encoder("a rewrite"))]
    assert out.route == "merge" and out.match.concepts == (1,)
    assert out.ranked == s.fuse([first, second, [1, 5]], settings.retrieval.rrf_k)
    assert out.citations == ask_flow.citations_from(settings, index, out.ranked)


def test_trigger_without_a_rewrite_fuses_original_and_graph(index, graph):
    settings = load_settings()
    out = ask_flow.ask(settings, index, "omega ratio", encode=_encoder, rewriter=_with(None), graph=graph)
    first = [h.window_id for h in s.rank_all(index, _encoder("omega ratio"))]
    assert out.route == "merge" and out.ranked == s.fuse([first, [6]], settings.retrieval.rrf_k)


def test_the_rewrite_is_matched_only_when_it_was_used(index, graph):
    settings = load_settings()
    used = ask_flow.ask(settings, index, "kya hai", encode=_encoder, rewriter=_with("what is zeta fn"), graph=graph)
    assert used.route == "merge"
    unusable = ask_flow.ask(settings, index, "kya hai", encode=_encoder,
                            rewriter=lambda q: RewriteOutcome(None, FallbackReason.UNUSABLE, None), graph=graph)
    assert unusable.route == "vector"


# ---------- replay of the recorded G5 rewrites with an empty graph (real Day 4 workspace, BGE-M3) ----------


@pytest.mark.replay
@pytest.mark.real_env
def test_replay_g5_rewrites_with_an_empty_graph_equals_g5_b_fused():
    """ADR-0061 decision 3: with the router on and an empty graph, the 47 G5 questions give g5_B_fused.json."""
    from insightex.core.config import get_settings
    from insightex.index.stage import index_searchable
    from insightex.jobs.workspace import Workspaces

    settings = get_settings()
    lecture = "sha256-de27cb67c2acbedebd0c2c7416932b8a"
    directory = Workspaces(settings.jobs.workspaces_dir).stage_output_dir(lecture, "index")
    if directory is None or not index_searchable(directory, settings):
        pytest.skip("Day 4 workspace with a current index is not present")
    index = load_index(directory)
    keys = router_load.stop_keys(settings)
    empty = rt.prepare(graph_doc(index.windows, []), keys, index.windows)
    evidence = ROOT / "docs" / "evidence" / "m6"
    rows = json.loads((evidence / "g5_rewrites.json").read_text(encoding="utf-8"))["rewrites"]
    fused = {r["id"]: r["hits"] for r in json.loads((evidence / "g5_B_fused.json").read_text(encoding="utf-8"))["results"]}
    encoder = s.QueryEncoder(settings)
    for row in rows:
        out = ask_flow.ask(settings, index, row["original"], encode=lambda t: encoder.encode([t]),
                           rewriter=lambda q, row=row: RewriteOutcome(row["rewrite"], None, row["rewrite_s"]),
                           graph=empty)
        want = fused[row["id"]]
        assert out.route == "vector", row["id"]
        assert [w for w, _ in out.ranked[: len(want)]] == [h["window_id"] for h in want], row["id"]
        assert [sc for _, sc in out.ranked[: len(want)]] == pytest.approx([h["score"] for h in want], abs=1e-12)
