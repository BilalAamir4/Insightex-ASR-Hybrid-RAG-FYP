"""record-roles -> export -> template -> validate -> freeze on synthetic fixtures (ADR-0059 decision 2)."""

import json
import subprocess

import cluster_concepts as cc
import pytest

LECTURE = "sha256-" + "0" * 32
LABELS = ["Gradient Descent", "gradient descent ", "Learning Rate", "LR", "Gradient Descent", "Loss"]


def _extraction(lecture, labels_per_window):
    windows = []
    for i, labels in enumerate(labels_per_window):
        windows.append({
            "window": {"lecture_id": lecture, "window_index": i, "start_s": 30.0 * i, "end_s": 30.0 * (i + 1)},
            "concepts": [{"label": lab, "aliases": ["an alias only the model wrote"]} for lab in labels],
            "relations": [], "important": False, "cue": None, "is_recap": False,
        })
    return {"schema_version": 1, "lecture_id": lecture, "producer": {"kind": "model", "name": "x"},
            "windows": windows}


def _windows(n):
    return {"schema_version": 2, "windows": [{"id": i, "start": 30.0 * i, "end": 30.0 * (i + 1), "text": "t"}
                                             for i in range(n)]}


@pytest.fixture
def env(tmp_path):
    lecture = LECTURE
    ext_dir = tmp_path / "ws" / "extract" / "abcdef0123456789"
    ext_dir.mkdir(parents=True)
    per_window = [LABELS[0:2], LABELS[2:4], [], LABELS[4:6]]
    (ext_dir / "extraction.json").write_text(json.dumps(_extraction(lecture, per_window)), encoding="utf-8")
    (tmp_path / "windows.json").write_text(json.dumps(_windows(4)), encoding="utf-8")
    root = tmp_path / "labels"
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True)

    def run(*args):
        return cc.main(["--labels-root", str(root), "--repo", str(repo), *args])

    def export(lec=lecture):
        return run("export", "--lecture", lec, "--extraction", str(ext_dir / "extraction.json"),
                   "--windows", str(tmp_path / "windows.json"))

    return run, export, root, lecture


def _fill(root, lecture, labeller, clusters):
    path = root / lecture / f"{labeller}.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    for e in doc["entries"]:
        e["cluster"] = clusters[e["item_id"]]
    path.write_text(json.dumps(doc), encoding="utf-8")


def test_export_dedups_by_nfc_strip_only_and_hides_aliases(env):
    _, export, root, lecture = env
    assert export() == 0
    doc = json.loads((root / lecture / "items.json").read_text(encoding="utf-8"))
    assert doc["records"] == 6
    labels = [it["label"] for it in doc["items"]]
    # trimmed duplicate merges; case variants and abbreviations stay separate items (that is the canonicaliser's job)
    assert labels == ["Gradient Descent", "gradient descent", "Learning Rate", "LR", "Loss"]
    assert [it["item_id"] for it in doc["items"]] == ["i001", "i002", "i003", "i004", "i005"]
    assert [w["window_index"] for w in doc["items"][0]["windows"]] == [0, 3]
    assert "alias" not in json.dumps(doc)
    assert doc["extraction_key"] == "abcdef0123456789"
    assert export() == 2  # never rewritten


def test_export_refuses_window_mismatch(env, tmp_path):
    _, export, root, lecture = env
    (tmp_path / "windows.json").write_text(json.dumps(_windows(3)), encoding="utf-8")
    assert export() == 2
    assert not (root / lecture / "items.json").exists()


def test_held_out_never_and_fresh_only_after_tag_and_roles(env, tmp_path):
    _, export, root, _ = env
    assert export(cc.HELD_OUT_LECTURE) == 2
    assert export(cc.FRESH_LECTURE) == 2  # no freeze tag
    repo = tmp_path / "repo"
    subprocess.run(["git", "-C", str(repo), "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q",
                    "--allow-empty", "-m", "x"], check=True)
    subprocess.run(["git", "-C", str(repo), "tag", cc.CANONICALISER_FREEZE_TAG], check=True)
    assert export(cc.FRESH_LECTURE) == 2  # tag exists, but no roles.json yet
    assert not (root / cc.FRESH_LECTURE / "items.json").exists()


def test_template_validate_freeze(env, capsys):
    run, export, root, lecture = env
    assert run("record-roles", "--lecture", lecture, "--reference", "bilal", "--second", "fatima",
               "--note", "test") == 0
    assert export() == 0
    assert run("template", "--lecture", lecture, "--labeller", "nobody") == 2
    assert run("template", "--lecture", lecture, "--labeller", "bilal") == 0
    assert run("validate", "--lecture", lecture, "--labeller", "bilal") == 1  # all unfilled
    assert run("freeze", "--lecture", lecture, "--labeller", "bilal") == 2
    _fill(root, lecture, "bilal", {"i001": "gd", "i002": "gd", "i003": "lr", "i004": "lr", "i005": "loss"})
    assert run("validate", "--lecture", lecture, "--labeller", "bilal") == 0
    assert run("freeze", "--lecture", lecture, "--labeller", "bilal") == 0
    frozen = json.loads((root / lecture / "frozen" / "bilal.json").read_text(encoding="utf-8"))
    assert frozen["role"] == "reference"
    assert frozen["clusters"] == [{"cluster_id": "k01", "items": ["i001", "i002"]},
                                  {"cluster_id": "k02", "items": ["i003", "i004"]},
                                  {"cluster_id": "k03", "items": ["i005"]}]
    assert run("freeze", "--lecture", lecture, "--labeller", "bilal") == 2  # never rewritten
    out = capsys.readouterr()
    for label in set(LABELS):
        assert label.strip() not in out.out + out.err  # counts and hashes only


def test_validate_catches_edits(env):
    run, export, root, lecture = env
    run("record-roles", "--lecture", lecture, "--reference", "bilal", "--note", "test")
    export()
    run("template", "--lecture", lecture, "--labeller", "bilal")
    path = root / lecture / "bilal.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    for e in doc["entries"]:
        e["cluster"] = "a"
    doc["entries"][0]["label"] = "changed"
    doc["entries"][1]["cluster"] = "  "
    doc["entries"].pop()
    path.write_text(json.dumps(doc), encoding="utf-8")
    items, sha = cc.load_items(root, lecture)
    errors, unfilled = cc.check_labels(doc, items, sha, "bilal")
    assert unfilled == 0
    assert any("label was edited" in e for e in errors)
    assert any("non-empty" in e for e in errors)
    assert any("missing" in e for e in errors)


def test_roles_second_must_differ(env):
    run, _, _, lecture = env
    assert run("record-roles", "--lecture", lecture, "--reference", "bilal", "--second", "bilal",
               "--note", "x") == 2
