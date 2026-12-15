"""m8_verify on a synthetic workspace: a hand-written graph, a fake CLI and git; the real check-graph script runs.
No lecture text, no backend import."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import m8_verify as mv

FROZEN = "b" * 64


def write(path: Path, doc) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc), encoding="utf-8")
    return path


def workspace(tmp_path, *, relation=False, config_sha=FROZEN):
    ws = tmp_path / "workspaces" / mv.DAY4
    ext = write(ws / "stages" / "extract" / "1111222233334444" / "extraction.json", {"windows": []})
    write(ws / "stages" / "index" / "aaaabbbbccccdddd" / "windows.json",
          {"windows": [{"id": 0, "start": 0.0, "end": 30.0}, {"id": 1, "start": 30.0, "end": 60.0}]})
    edges = [{"type": "mentioned_in", "source": "c0001", "target": "w0000"},
             {"type": "mentioned_in", "source": "c0002", "target": "w0001"}]
    if relation:
        edges.append({"type": "model_relation", "source": "c0002", "target": "c0001", "relation": "part_of",
                      "evaluated": False})
    graph = {"schema_version": 1, "lecture_id": mv.DAY4,
             "extraction": {"sha256": hashlib.sha256(ext.read_bytes()).hexdigest(), "key": "1111222233334444"},
             "canonicaliser": {"arm": "A", "config_sha256": config_sha, "key_rules": "key-v1", "encoder": None,
                               "tau": None, "tau_low": None, "prompt_sha256": None, "model_digest": None},
             "windows": [{"id": "w0000", "index": 0, "start_s": 0.0, "end_s": 30.0},
                         {"id": "w0001", "index": 1, "start_s": 30.0, "end_s": 60.0}],
             "concepts": [{"id": "c0001", "label": "alpha", "aliases": [], "first_window": "w0000", "support": 1},
                          {"id": "c0002", "label": "beta", "aliases": [], "first_window": "w0001", "support": 1}],
             "edges": edges,
             "stats": {"items": 2, "nodes": 2, "mention_edges": 2, "dropped_long_aliases": 0,
                       "dropped_shared_aliases": 0, "non_latin_labels": 0, "model_relations_seen": int(relation),
                       "model_relations_used": int(relation), "merged_away_relations": 0,
                       "failed_extraction_windows": 0}}
    g = ws / "stages" / "graph" / "5555666677778888"
    write(g / "graph.json", graph)
    write(g / "graph_run.json", {"arm": "A"})
    write(ws / "manifest.json", {"stages": {"extract": {"key": "1111222233334444"},
                                            "index": {"key": "aaaabbbbccccdddd"},
                                            "graph": {"key": "5555666677778888"}}})
    return tmp_path / "workspaces"


def repo_copy(tmp_path, frozen=FROZEN, switch="false"):
    """A repo root with the real tools and a minimal config/default.yaml."""
    real = Path(__file__).resolve().parents[3]
    root = tmp_path / "repo"
    (root / "config").mkdir(parents=True)
    (root / "config" / "default.yaml").write_text(
        f"jobs: {{}}\ngraph:\n  use_model_relations: {switch}\n  frozen_config_sha256: {frozen or 'null'}\n",
        encoding="utf-8")
    (root / "tools").mkdir()
    (root / "tools" / "cluster_concepts").symlink_to(real / "tools" / "cluster_concepts")
    return root


def fake_runner(tag=True, config_hash=FROZEN, lease="free", calls=None):
    def run(cmd):
        if calls is not None:
            calls.append(cmd)
        if cmd[0] == "git":
            return subprocess.CompletedProcess(cmd, 0, mv.FREEZE_TAG + "\n" if tag else "", "")
        if "insightex.cli" in cmd:
            args = cmd[cmd.index("insightex.cli") + 1:]
            if args[:2] == ["graph-eval", "config-hash"]:
                return subprocess.CompletedProcess(cmd, 0, config_hash + "\n", "")
            if args[:2] == ["gpu", "status"]:
                return subprocess.CompletedProcess(cmd, 0, f"state: {lease}\n", "")
            return subprocess.CompletedProcess(cmd, 0, "", "")
        return subprocess.run(cmd, capture_output=True, text=True, check=False)  # the real check-graph
    return run


def go(tmp_path, ws, repo, runner, *extra):
    env = mv.Env(repo=repo, workspaces=ws, run=runner)
    return mv.main(["--workspaces", str(ws), "--out", str(tmp_path / "ev"), *extra], env=env), env


def test_all_checks_pass_and_evidence_has_no_label(tmp_path, capsys):
    code, env = go(tmp_path, workspace(tmp_path), repo_copy(tmp_path), fake_runner())
    out = capsys.readouterr().out
    assert code == 0, out
    assert [r["check"] for r in env.results] == ["freeze", "published graph", "decision 10 checks",
                                                 "relation switch off", "GPU lease free"]
    (ev,) = (tmp_path / "ev").glob("m8_verify_*.json")
    text = ev.read_text(encoding="utf-8") + out
    assert "alpha" not in text and "beta" not in text


@pytest.mark.parametrize("lecture", ["yt-5vqk6HnITko", "yt-YyXP7yCfOIU", "sha256-" + "0" * 32])
def test_other_lectures_are_refused(tmp_path, lecture):
    calls = []
    code, _ = go(tmp_path, workspace(tmp_path), repo_copy(tmp_path), fake_runner(calls=calls), "--lecture", lecture)
    assert code == 2 and calls == []


def test_refused_before_the_freeze_tag(tmp_path):
    code, env = go(tmp_path, workspace(tmp_path), repo_copy(tmp_path), fake_runner(tag=False))
    assert code == 2 and env.results == [] and not (tmp_path / "ev").exists()


@pytest.mark.parametrize("case", ["config_hash", "graph_hash", "relation", "lease", "not_frozen"])
def test_each_failure_is_reported(tmp_path, case):
    ws = workspace(tmp_path, relation=case == "relation", config_sha="c" * 64 if case == "graph_hash" else FROZEN)
    repo = repo_copy(tmp_path, frozen=None if case == "not_frozen" else FROZEN)
    runner = fake_runner(config_hash="d" * 64 if case == "config_hash" else FROZEN,
                         lease="held" if case == "lease" else "free")
    code, env = go(tmp_path, ws, repo, runner)
    assert code == 1
    failed = {r["check"] for r in env.results if not r["ok"]}
    expect = {"config_hash": {"freeze"}, "graph_hash": {"published graph"}, "relation": {"relation switch off"},
              "lease": {"GPU lease free"}, "not_frozen": {"freeze", "published graph"}}[case]
    assert failed == expect


def test_an_invalid_graph_fails_the_decision_10_checks(tmp_path):
    ws = workspace(tmp_path)
    g = ws / mv.DAY4 / "stages" / "graph" / "5555666677778888" / "graph.json"
    doc = json.loads(g.read_text(encoding="utf-8"))
    doc["concepts"][1]["support"] = 2
    g.write_text(json.dumps(doc), encoding="utf-8")
    code, env = go(tmp_path, ws, repo_copy(tmp_path), fake_runner())
    assert code == 1 and {r["check"] for r in env.results if not r["ok"]} == {"decision 10 checks"}


def test_readd_compares_key_and_bytes(tmp_path):
    calls = []
    code, env = go(tmp_path, workspace(tmp_path), repo_copy(tmp_path), fake_runner(calls=calls), "--readd", "/x.mp4")
    assert code == 0 and any("ingest-file" in c for c in calls)
    assert any(r["check"] == "re-add is a cache hit" and r["ok"] for r in env.results)
