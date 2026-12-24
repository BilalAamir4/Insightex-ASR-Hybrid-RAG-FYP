"""`insightex route-eval` (ADR-0061 decision 10 steps 7 and 8) on a synthetic workspace, graph and encoder."""

from __future__ import annotations

import json

import numpy as np
import pytest

from insightex.core.config import load_settings
from insightex.index.stage import config_id, index_fingerprint
from insightex.index.store import write_index
from insightex.jobs.workspace import Workspaces
from insightex.retrieval import route_eval_cli as cli
from insightex.retrieval import router_load
from insightex.windows.build import build_windows

SEGS = [{"id": i + 1, "start": i * 10.0 + 1.0, "end": i * 10.0 + 9.0, "text": f"seg {i}"} for i in range(18)]
LEC = "yt-synthetic01"
QUESTIONS = [{"id": "Q1", "question": "where is the qwertz lemma"}, {"id": "Q2", "question": "what did he say"}]


def encode(text):
    v = np.zeros((1, 6), dtype=np.float32)
    v[0, 0 if "lemma" in text else 1] = 1.0
    return v


@pytest.fixture
def env(tmp_path, monkeypatch):
    settings = load_settings()
    ws = Workspaces(tmp_path / "ws")
    windows = build_windows(SEGS, window_s=30, stride_s=30, duration_s=180)
    d = ws.stage_dir(LEC, "index", "d" * 16)
    d.mkdir(parents=True)
    fp = index_fingerprint(settings)
    write_index(d, windows, np.eye(6, dtype=np.float32), {"fingerprint": fp, "config_id": config_id(fp),
                "model": {"repo": settings.index.model_repo, "revision": settings.index.model_revision}})
    ws.record_stage(LEC, "index", "d" * 16, 1.0, ["windows.json", "dense.faiss", "index.json"])
    g = ws.stage_dir(LEC, "graph", "e" * 16)
    g.mkdir(parents=True)
    (g / "graph.json").write_text(json.dumps({
        "windows": [{"id": f"w{w.id:04d}", "index": w.id, "start_s": w.start, "end_s": w.end} for w in windows],
        "concepts": [{"id": "c0001", "label": "qwertz lemma", "aliases": [], "first_window": "w0004", "support": 1}],
        "edges": [{"type": "mentioned_in", "source": "c0001", "target": "w0004"}]}))
    ws.record_stage(LEC, "graph", "e" * 16, 1.0, ["graph.json"])
    monkeypatch.setattr(router_load, "graph_state", lambda w, s, lid: "done")
    return settings, ws


def test_arms_replay_the_rewrites_and_only_r2_routes(env):
    settings, ws = env
    rewrites = {"Q1": "qwertz lemma rewrite", "Q2": None}
    r0 = cli.run(settings, ws, LEC, "R0", QUESTIONS, None, encode)
    r1 = cli.run(settings, ws, LEC, "R1", QUESTIONS, rewrites, encode)
    r2 = cli.run(settings, ws, LEC, "R2", QUESTIONS, rewrites, encode)
    assert settings.retrieval.router_enabled is False  # R2 runs the router whatever the switch says
    assert [r["rewrite_used"] for r in r0["results"]] == [False, False]
    assert [r["rewrite_used"] for r in r1["results"]] == [True, False]  # null = recorded as unusable
    assert [r["route"] for r in r1["results"]] == ["vector", "vector"]
    assert [(r["route"], r["matched_nodes"], r["graph_ranking"]) for r in r2["results"]] == [
        ("merge", 1, [4]), ("vector", 0, [])]
    assert r2["results"][1]["hits"] == r1["results"][1]["hits"]  # no trigger: identical to R1
    assert all(len(r["hits"]) == 6 for r in r2["results"])  # the full ranking, every window
    assert r2["graph"] == {"state": "done", "key": "e" * 16, "windows_with_any_concept": [4]}
    assert "lemma" not in json.dumps(r2)  # no question, rewrite or label text


def test_refusals(env, monkeypatch):
    settings, ws = env
    with pytest.raises(ValueError, match="no recorded rewrite"):
        cli.run(settings, ws, LEC, "R1", QUESTIONS, {"Q1": None}, encode)
    monkeypatch.setattr(router_load, "graph_state", lambda w, s, lid: "skipped")
    with pytest.raises(ValueError, match="not 'done'"):
        cli.run(settings, ws, LEC, "R2", QUESTIONS, {"Q1": None, "Q2": None}, encode)
    bad = load_settings({"retrieval": {"router_stop_list_sha256": "0" * 64}})
    with pytest.raises(ValueError, match="pinned sha256"):
        cli.run(bad, ws, LEC, "R2", QUESTIONS, {"Q1": None, "Q2": None}, encode)
    with pytest.raises(ValueError, match="no search index"):
        cli.run(settings, ws, "yt-nothere0001", "R0", QUESTIONS, None, encode)


def test_rr_arm_reranks_r1_and_records_timing(env):
    settings, ws = env
    rewrites = {"Q1": "qwertz lemma rewrite", "Q2": None}
    calls = []

    def scorer(query, texts):
        calls.append(query)
        return [float(len(t)) for t in texts]

    r1 = cli.run(settings, ws, LEC, "R1", QUESTIONS, rewrites, encode)
    rr = cli.run(settings, ws, LEC, "RR", QUESTIONS, rewrites, encode, scorer)
    assert calls[0] == "warm-up" and calls[1:] == ["qwertz lemma rewrite", "what did he say"]
    assert rr["reranker"]["revision"] == settings.retrieval.reranker_revision and rr["reranker"]["candidates"] == 10
    assert all(r["rerank_ms"] is not None and r["rerank_error"] is None and r["route"] == "vector" for r in rr["results"])
    assert all(r["rerank_ms"] is None for r in r1["results"])
    assert sorted(h["window_id"] for h in rr["results"][0]["hits"]) == list(range(6))
    with pytest.raises(ValueError, match="needs a reranker"):
        cli.run(settings, ws, LEC, "RR", QUESTIONS, rewrites, encode)
