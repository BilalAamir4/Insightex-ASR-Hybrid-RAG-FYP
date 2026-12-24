"""`/ask` with the M9 router switched on (ADR-0061 decisions 2 and 3): synthetic lecture, graph and encoder only.

The graph state is forced to `done` by patching `router_load.graph_state`; `graph_summary` itself is tested in
test_graph_stage.py. No concept name, alias or question text may reach the response or the log.
"""

from __future__ import annotations

import json
import logging

import numpy as np
import pytest

from insightex.api.routers import ask as ask_router
from insightex.api.routers import lectures as lectures_router
from insightex.api.routers import search as search_router
from insightex.core.config import load_settings
from insightex.index.stage import config_id, index_fingerprint
from insightex.index.store import write_index
from insightex.retrieval import router_load
from insightex.retrieval.rewrite import RewriteOutcome
from insightex.windows.build import build_windows

SEGS = [{"id": i + 1, "start": i * 10.0 + 2.0, "end": i * 10.0 + 9.5, "text": f"segment {i}"} for i in range(12)]
LABEL = "Qwertz Lemma"


class FakeEncoder:
    """Every question points at window 1, so the vector ranking is 1, then the rest."""

    def __init__(self, settings):
        pass

    def encode(self, questions):
        v = np.zeros((len(questions), 4), dtype=np.float32)
        v[:, 1] = 1.0
        return v


@pytest.fixture
def app_settings():
    return load_settings({"retrieval": {"router_enabled": True}})


@pytest.fixture
def lecture(make_lecture, workspaces, app_settings, monkeypatch):
    monkeypatch.setattr(search_router, "make_query_encoder", FakeEncoder)
    wid = make_lecture()
    windows = build_windows(SEGS, window_s=30, stride_s=30, duration_s=120)
    key = "d" * 16
    directory = workspaces.stage_dir(wid, "index", key)
    directory.mkdir(parents=True)
    vectors = np.stack([np.eye(4, dtype=np.float32)[i % 4] for i in range(len(windows))])
    fp = index_fingerprint(app_settings)
    write_index(directory, windows, vectors, {"stage_version": "1", "fingerprint": fp, "config_id": config_id(fp),
                                              "model": {"repo": app_settings.index.model_repo,
                                                        "revision": app_settings.index.model_revision}})
    workspaces.record_stage(wid, "index", key, 1.0, ["windows.json", "dense.faiss", "index.json"])
    gdir = workspaces.stage_dir(wid, "graph", "e" * 16)
    gdir.mkdir(parents=True)
    doc = {"windows": [{"id": f"w{w.id:04d}", "index": w.id, "start_s": w.start, "end_s": w.end} for w in windows],
           "concepts": [{"id": "c0001", "label": LABEL, "aliases": [], "first_window": "w0003", "support": 1}],
           "edges": [{"type": "mentioned_in", "source": "c0001", "target": "w0003"}]}
    (gdir / "graph.json").write_text(json.dumps(doc), encoding="utf-8")
    (gdir / "graph_run.json").write_text("{}", encoding="utf-8")
    workspaces.record_stage(wid, "graph", "e" * 16, 1.0, ["graph.json", "graph_run.json"])
    return wid


@pytest.fixture
def done(monkeypatch):
    monkeypatch.setattr(router_load, "graph_state", lambda ws, settings, lid: "done")
    monkeypatch.setattr(lectures_router, "graph_state", lambda ws, settings, lid: "done")


@pytest.fixture
def no_rewrite(monkeypatch):
    monkeypatch.setattr(ask_router.rw, "load_prompt", lambda settings: "p")
    monkeypatch.setattr(ask_router.rw, "rewrite_question", lambda settings, system, q, **kw: RewriteOutcome(None, None, None))


def _starts(body):
    return [c["start"] for c in body["citations"]]


def test_a_named_concept_merges_its_windows(client, lecture, done, no_rewrite, caplog):
    caplog.set_level(logging.DEBUG)
    plain = client.post(f"/api/lectures/{lecture}/ask", json={"question": "what is this about"}).json()
    named = client.post(f"/api/lectures/{lecture}/ask", json={"question": "where is the qwertz lemma used?"}).json()
    assert plain["route"] == "vector" and named["route"] == "merge"
    assert _starts(plain)[0] == 30.0  # window 1 from the vector ranking
    assert 90.0 in _starts(named)  # window 3 from the graph ranking
    assert "qwertz" not in json.dumps(named).casefold()
    lines = [json.loads(r.getMessage()) for r in caplog.records if r.name == "insightex.ask"]
    assert [(x["route"], x["matched_nodes"]) for x in lines] == [("vector", 0), ("merge", 1)]
    assert "qwertz" not in caplog.text.casefold()


def test_not_done_or_switched_off_means_the_vector_path(client, lecture, no_rewrite, monkeypatch):
    for state in ("skipped", "outdated", "none"):
        monkeypatch.setattr(router_load, "graph_state", lambda ws, settings, lid, st=state: st)
        body = client.post(f"/api/lectures/{lecture}/ask", json={"question": "qwertz lemma"}).json()
        assert body["route"] == "vector", state
    monkeypatch.setattr(router_load, "graph_state", lambda ws, settings, lid: "done")
    client.app.state.settings = load_settings({"retrieval": {"router_enabled": False}})
    assert client.post(f"/api/lectures/{lecture}/ask", json={"question": "qwertz lemma"}).json()["route"] == "vector"


def test_a_stop_list_hash_mismatch_disables_the_router(make_lecture, workspaces, lecture, done, no_rewrite, client):
    client.app.state.settings = load_settings({"retrieval": {"router_enabled": True,
                                                             "router_stop_list_sha256": "0" * 64}})
    assert client.post(f"/api/lectures/{lecture}/ask", json={"question": "qwertz lemma"}).json()["route"] == "vector"


def test_lecture_document_shows_the_graph_state_only(client, lecture, done):
    item = client.get(f"/api/lectures/{lecture}").json()
    assert item["graph"] == {"state": "done"}
    assert client.get("/api/lectures").json()["lectures"][0]["graph"] == {"state": "done"}
