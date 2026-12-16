"""The `graph` stage (ADR-0059 decision 10) through the real runner: fake upstream stages, a fake CPU encoder, a fake
Ollama client and synthetic labels. No lecture text, no model, no GPU."""

from __future__ import annotations

import json
import logging
import os
from contextlib import contextmanager
from typing import Any

import numpy as np
import pytest

from insightex.core.config import load_settings
from insightex.extract.calls import SELF_TEST_FORMAT
from insightex.extract.stage import EXTRACT_JSON, EXTRACTION_JSON, ExtractStage
from insightex.graph import stage as graph_stage
from insightex.graph.config import canonicaliser_sha256
from insightex.graph.graph_schema import validate_graph
from insightex.graph.stage import (
    GRAPH_JSON,
    GRAPH_RUN_JSON,
    GraphStage,
    graph_fingerprint,
    graph_summary,
)
from insightex.index.encoder import EncodeResult
from insightex.jobs import db, store
from insightex.jobs.runner import pipeline_is_current, run_job
from insightex.jobs.stages import KeyContext, Stage, StageContext, register_pipeline, stage_key
from insightex.jobs.workspace import Workspaces
from insightex.llm.ollama_client import PromptTooLong

KIND, KIND_HOLD = "graph_test", "graph_hold_test"
WS = "sha256-" + "9" * 32
LABELS = ("Support Vector Machine", "SVM", "kernel", "kernels", "margin", "soft margin", "Kernel Trick", "KT")

# window index -> concepts (label, aliases); relations (head, type, tail); window 4 failed
WINDOWS = {
    0: ([("Support Vector Machine", ["SVM"]), ("kernel", [])], [("kernel", "part_of", "Support Vector Machine")]),
    1: ([("SVM", []), ("kernels", [])], [("kernels", "part_of", "kernel")]),
    2: ([("margin", []), ("soft margin", [])], [("soft margin", "example_of", "margin")]),
    3: ([("Kernel Trick", []), ("KT", [])], []),
}
N_WINDOWS = 5


class FakeIndex(Stage):
    name = "index"
    version = "1"
    outputs = ("windows.json",)

    def config_fingerprint(self, ctx: KeyContext) -> dict[str, Any]:
        return {}

    def run(self, ctx: StageContext) -> None:
        doc = {"windows": [{"id": i, "start": 30.0 * i, "end": 30.0 * i + 30, "text": f"t{i}"}
                           for i in range(N_WINDOWS)]}
        (ctx.staging_dir / "windows.json").write_text(json.dumps(doc), encoding="utf-8")


class FakeExtract(Stage):
    """Writes a synthetic extraction (windows 0-3 ok, window 4 failed)."""
    name = "extract"
    version = "1"
    outputs = (EXTRACTION_JSON, EXTRACT_JSON)

    def config_fingerprint(self, ctx: KeyContext) -> dict[str, Any]:
        return {}

    def run(self, ctx: StageContext) -> None:
        recs = [{"window": {"lecture_id": ctx.workspace_id, "window_index": i, "start_s": 30.0 * i,
                            "end_s": 30.0 * i + 30},
                 "concepts": [{"label": lab, "aliases": al} for lab, al in cs],
                 "relations": [{"head": h, "type": t, "tail": tl} for h, t, tl in rels],
                 "important": False, "cue": None, "is_recap": False} for i, (cs, rels) in WINDOWS.items()]
        doc = {"schema_version": 1, "lecture_id": ctx.workspace_id, "producer": {"kind": "model", "name": "fake"},
               "windows": recs}
        meta = {"windows": [{"window_index": i, "status": "ok"} for i in WINDOWS]
                + [{"window_index": 4, "status": "failed"}]}
        (ctx.staging_dir / EXTRACTION_JSON).write_text(json.dumps(doc), encoding="utf-8")
        (ctx.staging_dir / EXTRACT_JSON).write_text(json.dumps(meta), encoding="utf-8")


class FakeAsr(Stage):
    name = "asr"
    version = "1"
    outputs = ("transcript.json",)

    def config_fingerprint(self, ctx: KeyContext) -> dict[str, Any]:
        return {}

    def run(self, ctx: StageContext) -> None:
        doc = {"segments": [], "language": {"id": "hindi", "tier_at_processing": "tested"}}
        (ctx.staging_dir / "transcript.json").write_text(json.dumps(doc), encoding="utf-8")


@pytest.fixture(autouse=True)
def pipeline():
    register_pipeline(KIND, [FakeIndex(), FakeExtract(), GraphStage()], replace=True)
    register_pipeline(KIND_HOLD, [FakeAsr(), FakeIndex(), ExtractStage(), GraphStage()], replace=True)


class RecordingLease:
    def __init__(self):
        self.held: list[str] = []

    @contextmanager
    def hold(self, job_id, purpose):
        self.held.append(purpose)
        yield


def settings_for(arm="A", frozen=True, use_model_relations=False, **canon):
    """Settings for one arm (tau and tau_low null unless given), pinned to their own hash or not pinned."""
    c = {"arm": arm, "tau": None, "tau_low": None, **canon}
    over: dict[str, Any] = {"jobs": {"progress_min_interval_s": 0.0},
                            "graph": {"canonicaliser": c, "use_model_relations": use_model_relations,
                                      "frozen_config_sha256": None}}
    if frozen:
        cfg = load_settings(over).graph.canonicaliser
        over["graph"]["frozen_config_sha256"] = canonicaliser_sha256(cfg)
    return load_settings(over)


@pytest.fixture
def env():
    settings = load_settings({"jobs": {"progress_min_interval_s": 0.0}})
    conn = db.open_connection(settings.jobs.db_path, settings.jobs.busy_timeout_ms)
    db.migrate(conn)
    yield settings, conn, Workspaces(settings.jobs.workspaces_dir)
    conn.close()


def run(env, settings, payload=None, lease=None, kind=KIND):
    _, conn, workspaces = env
    job_id = store.enqueue(conn, kind, payload or {}, WS)
    run_job(conn, store.claim_next(conn, os.getpid()), settings, workspaces, gpu_lease=lease)
    return store.get_job(conn, job_id)


def graph_row(job):
    return next(s for s in job.stages if s.name == "graph")


def outputs(env):
    d = env[2].stage_output_dir(WS, "graph")
    return (json.loads((d / GRAPH_JSON).read_text(encoding="utf-8")),
            json.loads((d / GRAPH_RUN_JSON).read_text(encoding="utf-8")), d)


def windows_doc(env):
    d = env[2].stage_output_dir(WS, "index")
    return json.loads((d / "windows.json").read_text(encoding="utf-8"))


# -- freeze and skips ------------------------------------------------------------------------------------------------


def test_not_frozen_skips_and_records_it(env):
    s = settings_for(frozen=False)
    lease = RecordingLease()
    job = run(env, s, lease=lease)
    assert job.status == "succeeded"
    assert graph_row(job).status == "skipped" and graph_row(job).message == "canonicaliser not frozen"
    assert env[2].stage_output_dir(WS, "graph") is None and lease.held == []
    assert env[2].read_manifest(WS)["graph_skip"]["reason"] == "canonicaliser not frozen"
    assert graph_summary(env[2], s, WS)["state"] == "skipped"
    assert pipeline_is_current(KIND, {}, WS, s, env[2])


def test_the_default_config_is_frozen_at_arm_b():
    """The Session 4 freeze (ADR-0059 Outcome, 2026-12-16): arm B, tau 0.95, pinned hash equals the config's."""
    g = load_settings().graph
    assert (g.canonicaliser.arm, g.canonicaliser.tau, g.use_model_relations) == ("B", 0.95, False)
    assert g.frozen_config_sha256 == canonicaliser_sha256(g.canonicaliser)
    assert g.frozen_config_sha256 == "ec05249e7edc46e9a8d5c05571db1bfd411bb63f2d78b612afda25730c0ee64e"


def test_a_hash_mismatch_fails_the_job(env):
    s = load_settings({"jobs": {"progress_min_interval_s": 0.0}, "graph": {"frozen_config_sha256": "0" * 64}})
    job = run(env, s)
    assert job.status == "failed" and "GRAPH_CONFIG_MISMATCH" in job.error
    assert env[2].stage_output_dir(WS, "graph") is None


def test_held_extraction_skips_the_graph_with_it(env, fake_extract):
    s = settings_for()
    lease = RecordingLease()
    job = run(env, s, {"hold_extract": True}, lease=lease, kind=KIND_HOLD)
    assert job.status == "succeeded"
    assert [x.status for x in job.stages] == ["succeeded", "succeeded", "skipped", "skipped"]
    assert graph_row(job).message == "extract skipped: extraction held"
    assert lease.held == [] and fake_extract.chats == []
    assert env[2].read_manifest(WS)["graph_skip"]["reason"] == "extract skipped: extraction held"
    assert pipeline_is_current(KIND_HOLD, {}, WS, s, env[2])


def test_a_failed_extract_fails_the_job_before_the_graph(env, fake_extract):
    fake_extract.served_digest = "f" * 64
    job = run(env, settings_for(), kind=KIND_HOLD)
    assert job.status == "failed" and graph_row(job).status == "pending"


# -- arm A -----------------------------------------------------------------------------------------------------------


def test_arm_a_writes_a_valid_graph(env, caplog):
    s = settings_for()
    lease = RecordingLease()
    with caplog.at_level(logging.DEBUG):
        job = run(env, s, lease=lease)
    assert job.status == "succeeded", job.error
    assert graph_row(job).status == "succeeded" and lease.held == []
    doc, run_doc, _ = outputs(env)
    assert validate_graph(doc, windows_doc(env)) == []
    assert [w["id"] for w in doc["windows"]] == [f"w{i:04d}" for i in range(N_WINDOWS)]
    assert [c["id"] for c in doc["concepts"]] == [f"c{i:04d}" for i in range(1, len(doc["concepts"]) + 1)]
    svm = next(c for c in doc["concepts"] if c["label"] == "Support Vector Machine")
    assert svm["aliases"] == ["SVM"] and svm["support"] == 2 and svm["first_window"] == "w0000"
    assert {e["type"] for e in doc["edges"]} == {"mentioned_in"}
    st = doc["stats"]
    assert (st["items"], st["model_relations_seen"], st["model_relations_used"]) == (8, 3, 0)
    assert st["failed_extraction_windows"] == 1
    assert doc["canonicaliser"] == {"arm": "A", "config_sha256": canonicaliser_sha256(s.graph.canonicaliser),
                                    "key_rules": "key-v1", "encoder": None, "tau": None, "tau_low": None,
                                    "prompt_sha256": None, "model_digest": None}
    assert doc["extraction"]["key"] == env[2].stage_output_dir(WS, "extract").name
    entry = env[2].read_manifest(WS)["stages"]["graph"]
    assert entry["nodes"] == st["nodes"] and entry["arm"] == "A"
    assert graph_summary(env[2], s, WS) == {"state": "done", "reason": None, "nodes": st["nodes"]}
    # counts only: no label in graph_run.json, the job's messages or the log
    text = json.dumps(run_doc) + " ".join(x.message or "" for x in job.stages) + caplog.text
    for label in LABELS:
        assert label not in text


def test_a_skip_record_is_cleared_once_the_graph_is_built(env):
    run(env, settings_for(frozen=False))
    assert "graph_skip" in env[2].read_manifest(WS)
    run(env, settings_for())
    assert "graph_skip" not in env[2].read_manifest(WS)


def test_rerun_is_cached_and_the_relation_switch_changes_the_key(env):
    s = settings_for()
    run(env, s)
    again = run(env, s)
    assert graph_row(again).status == "cached"
    on = settings_for(use_model_relations=True)
    assert graph_summary(env[2], on, WS)["state"] == "outdated"
    job = run(env, on)
    assert graph_row(job).status == "succeeded"
    doc, _, _ = outputs(env)
    assert validate_graph(doc, windows_doc(env)) == []
    rel = [e for e in doc["edges"] if e["type"] == "model_relation"]
    # kernel part_of SVM: used; kernels part_of kernel: same node (merged away); soft margin example_of margin: used
    assert len(rel) == 2 and all(e["evaluated"] is False for e in rel)
    assert (doc["stats"]["model_relations_used"], doc["stats"]["merged_away_relations"]) == (2, 1)


def _key(settings) -> str:
    return stage_key("graph", GraphStage.version, graph_fingerprint(settings), "0" * 16)


@pytest.mark.parametrize("over", [
    {"canonicaliser": {"alias_max_tokens": 4}}, {"canonicaliser": {"short_label_max_chars": 4}},
    {"use_model_relations": True}, {"frozen_config_sha256": "a" * 64}])
def test_each_fingerprint_field_changes_the_key(over):
    assert _key(load_settings({"graph": over})) != _key(load_settings())


@pytest.mark.parametrize("over", [{"stage": {"encode_timeout_s": 1}}, {"eval": {"lease_timeout_s": 1}}])
def test_runtime_settings_do_not_change_the_key(over):
    assert _key(load_settings({"graph": over})) == _key(load_settings())


def test_arm_c_key_includes_the_frozen_model():
    c = {"graph": {"canonicaliser": {"arm": "C", "tau_low": 0.7}}}
    other = {"graph": {"canonicaliser": {"arm": "C", "tau_low": 0.7}}, "extract": {"stage": {"frozen_model_digest": "e" * 64}}}
    assert _key(load_settings(c)) != _key(load_settings(other))
    assert _key(load_settings({"graph": {"canonicaliser": {"arm": "B", "tau": 0.8, "encoder_revision": "x"}}})) != \
        _key(load_settings({"graph": {"canonicaliser": {"arm": "B", "tau": 0.8}}}))


# -- arms B and C ----------------------------------------------------------------------------------------------------


class FakeEncoder:
    def __init__(self):
        self.requests = []

    def encode(self, request, tick):
        self.requests.append(request)
        tick()
        texts = json.loads(request.texts_path.read_text(encoding="utf-8"))
        out = []
        for t in texts:
            v = np.zeros(26)
            for k, ch in enumerate(t.replace(" ", "")[:4]):
                if ch.isascii() and ch.isalpha():
                    v[ord(ch) - 97] += 1.0 / (k + 1)
            out.append(v / (np.linalg.norm(v) or 1))
        np.save(request.out_path, np.array(out, dtype="float32"))
        return EncodeResult(load_s=0.1, encode_s=0.1, count=len(texts), dim=26, n_truncated=0,
                            peak_allocated_mib=None, peak_vram_mib=None)


@pytest.fixture
def encoder(monkeypatch):
    enc = FakeEncoder()
    monkeypatch.setattr(graph_stage, "make_encoder", lambda settings: enc)
    return enc


def test_arm_b_encodes_on_the_cpu_without_the_lease(env, encoder):
    s = settings_for("B", tau=0.8)
    lease = RecordingLease()
    job = run(env, s, lease=lease)
    assert job.status == "succeeded", job.error
    assert lease.held == []
    (req,) = encoder.requests
    assert (req.device, req.dtype) == ("cpu", "float32")
    assert req.model_revision == s.graph.canonicaliser.encoder_revision
    doc, run_doc, d = outputs(env)
    assert validate_graph(doc, windows_doc(env)) == []
    assert doc["canonicaliser"]["tau"] == 0.8 and doc["canonicaliser"]["encoder"]["id"] == "BAAI/bge-m3"
    assert run_doc["encoder"]["texts"] == run_doc["units_after_arm_a"]
    assert not (d / "_work").exists()


def test_arm_b_without_tau_fails(env, encoder):
    job = run(env, settings_for("B"))
    assert job.status == "failed" and "GRAPH_CONFIG_INCOMPLETE" in job.error


class FakeClient:
    def __init__(self, digest=None):
        st = load_settings().extract.stage
        self.v, self.d = st.frozen_ollama_version, digest or st.frozen_model_digest
        self.calls, self.unloaded = 0, []

    def digest(self, model):
        return self.d

    def version(self):
        return self.v

    def resident(self):
        return []

    def unload(self, model):
        self.unloaded.append(model)
        return True

    def chat(self, model, messages, format_schema, num_ctx, num_predict):
        if format_schema == SELF_TEST_FORMAT:
            raise PromptTooLong(3000, num_ctx, "refused")
        self.calls += 1
        names = json.loads(messages[1]["content"])
        same = names["name_1"].lower()[:3] == names["name_2"].lower()[:3] or names["name_2"] in ("SVM", "KT")
        return json.dumps({"same": same}), {"prompt_eval_count": 300, "total_duration_s": 0.1}


def test_arm_c_runs_under_the_lease_and_unloads(env, encoder, monkeypatch):
    client = FakeClient()
    monkeypatch.setattr(graph_stage, "make_client", lambda settings: client)
    s = settings_for("C", tau_low=0.7)
    lease = RecordingLease()
    job = run(env, s, lease=lease)
    assert job.status == "succeeded", job.error
    assert lease.held == ["graph"] and client.calls > 0
    assert client.unloaded[-1] == s.graph.canonicaliser.confirm_model
    doc, run_doc, _ = outputs(env)
    assert validate_graph(doc, windows_doc(env)) == []
    h = doc["canonicaliser"]
    assert h["prompt_sha256"] == s.graph.canonicaliser.confirm_prompt_sha256 and h["tau_low"] == 0.7
    assert h["model_digest"] == s.extract.stage.frozen_model_digest
    assert run_doc["confirm"]["calls"] == client.calls and run_doc["self_test"]["refused"] is True


def test_arm_c_refuses_another_model_digest(env, encoder, monkeypatch):
    client = FakeClient(digest="f" * 64)
    monkeypatch.setattr(graph_stage, "make_client", lambda settings: client)
    job = run(env, settings_for("C", tau_low=0.7))
    assert job.status == "failed" and "GRAPH_MODEL_MISMATCH" in job.error
    assert client.unloaded[-1] == load_settings().graph.canonicaliser.confirm_model


# -- hold until a tag (L2: ADR-0059 Amendment 1 point 4) ---------------------------------------------------------------


def held_settings():
    s = settings_for()
    return load_settings({"jobs": {"progress_min_interval_s": 0.0},
                          "graph": {"canonicaliser": {"arm": "A", "tau": None, "tau_low": None},
                                    "frozen_config_sha256": s.graph.frozen_config_sha256,
                                    "stage": {"hold_until_tag": {WS: "t-l2"}}}})


def test_a_held_lecture_is_skipped_until_its_tag_exists(env, monkeypatch):
    tags: set[str] = set()
    monkeypatch.setattr(graph_stage, "tag_exists", lambda tag: tag in tags)
    s = held_settings()
    lease = RecordingLease()
    job = run(env, s, lease=lease)
    assert job.status == "succeeded" and graph_row(job).status == "skipped"
    assert graph_row(job).message == "graph held until tag t-l2 exists"
    assert env[2].stage_output_dir(WS, "graph") is None and lease.held == []
    assert env[2].read_manifest(WS)["graph_skip"]["reason"] == "graph held until tag t-l2 exists"
    assert pipeline_is_current(KIND, {}, WS, s, env[2])  # a re-add creates no job while held
    tags.add("t-l2")
    assert not pipeline_is_current(KIND, {}, WS, s, env[2])
    job = run(env, s)
    assert graph_row(job).status == "succeeded"
    assert "graph_skip" not in env[2].read_manifest(WS)


def test_the_real_tag_check_is_false_for_a_missing_tag_or_repo(tmp_path):
    from insightex.graph.eval import git_tag_exists

    assert git_tag_exists("no-such-tag-anywhere-0000") is False
    assert git_tag_exists("m8-canonicaliser-frozen", repo=tmp_path) is False  # not a git repo: holds


def test_other_lectures_are_not_held(env, monkeypatch):
    monkeypatch.setattr(graph_stage, "tag_exists", lambda tag: False)
    s = load_settings({"jobs": {"progress_min_interval_s": 0.0},
                       "graph": {"canonicaliser": {"arm": "A", "tau": None, "tau_low": None},
                                 "frozen_config_sha256": settings_for().graph.frozen_config_sha256,
                                 "stage": {"hold_until_tag": {"yt-other": "t-l2"}}}})
    assert graph_row(run(env, s)).status == "succeeded"


def test_the_default_config_holds_l2_and_the_hold_is_not_in_the_key():
    g = load_settings().graph
    assert g.stage.hold_until_tag == {"yt-HxdUBaCnBdE": "m8-l2-clusters-frozen"}
    assert _key(load_settings({"graph": {"stage": {"hold_until_tag": {}}}})) == _key(load_settings())
    assert canonicaliser_sha256(g.canonicaliser) == g.frozen_config_sha256
