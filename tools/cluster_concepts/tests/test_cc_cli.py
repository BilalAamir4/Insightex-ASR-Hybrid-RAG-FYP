"""record-roles -> export -> template -> validate -> freeze on synthetic fixtures (ADR-0059 decision 2)."""

import json
import subprocess

import cluster_concepts as cc
import pytest

LECTURE = "sha256-" + "0" * 32
TEST_LECTURE = "yt-TESTLECTURE"
UNLISTED = "sha256-" + "f" * 32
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
    registry = tmp_path / "lectures.json"
    registry.write_text(json.dumps({"lectures": {
        lecture: {"name": "synthetic", "role": "tuning", "clusters_tag": "t-clusters"},
        TEST_LECTURE: {"name": "synthetic test", "role": "test", "clusters_tag": "t-test-clusters"},
        cc.HELD_OUT_LECTURE: {"name": "held-out", "role": "never", "clusters_tag": None},
    }}), encoding="utf-8")

    def run(*args):
        return cc.main(["--labels-root", str(root), "--repo", str(repo), "--registry", str(registry), *args])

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
    run, export, root, lecture = env
    assert export() == 2  # roles.json is recorded before every export
    assert run("record-roles", "--lecture", lecture, "--reference", "bilal", "--note", "t") == 0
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
    run, export, root, lecture = env
    run("record-roles", "--lecture", lecture, "--reference", "bilal", "--note", "t")
    (tmp_path / "windows.json").write_text(json.dumps(_windows(3)), encoding="utf-8")
    assert export() == 2
    assert not (root / lecture / "items.json").exists()


def _tag(tmp_path, tag):
    repo = tmp_path / "repo"
    subprocess.run(["git", "-C", str(repo), "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q",
                    "--allow-empty", "-m", "x"], check=True)
    subprocess.run(["git", "-C", str(repo), "tag", tag], check=True)


def test_registry_guards(env, tmp_path):
    run, export, root, _ = env
    assert export(cc.HELD_OUT_LECTURE) == 2  # never
    assert export(UNLISTED) == 2  # not in the registry
    assert run("record-roles", "--lecture", TEST_LECTURE, "--reference", "bilal", "--second", "fatima",
               "--note", "t") == 0
    assert export(TEST_LECTURE) == 2  # a test lecture needs the canonicaliser freeze tag
    _tag(tmp_path, cc.CANONICALISER_FREEZE_TAG)
    assert export(TEST_LECTURE) == 2  # the tag passes now, but this fixture extraction belongs to another lecture
    assert not (root / TEST_LECTURE / "items.json").exists()


def test_test_lecture_exports_after_tag(env, tmp_path):
    """With the freeze tag and roles.json, a test lecture's own extraction exports."""
    run = env[0]
    ext = tmp_path / "t_ext" / "fedcba9876543210" / "extraction.json"
    ext.parent.mkdir(parents=True)
    ext.write_text(json.dumps(_extraction(TEST_LECTURE, [["X"], ["Y"]])), encoding="utf-8")
    (tmp_path / "w2.json").write_text(json.dumps(_windows(2)), encoding="utf-8")
    args = ("export", "--lecture", TEST_LECTURE, "--extraction", str(ext), "--windows", str(tmp_path / "w2.json"))
    run("record-roles", "--lecture", TEST_LECTURE, "--reference", "bilal", "--note", "t")
    assert run(*args) == 2
    _tag(tmp_path, cc.CANONICALISER_FREEZE_TAG)
    assert run(*args) == 0


def test_registry_loader_rejects_bad_entries(tmp_path):
    bad = tmp_path / "r.json"
    bad.write_text(json.dumps({"lectures": {"x": {"name": "x", "role": "maybe", "clusters_tag": "t"}}}))
    with pytest.raises(cc.ToolError):
        cc.load_registry(bad)
    bad.write_text(json.dumps({"lectures": {"x": {"name": "x", "role": "tuning", "clusters_tag": None}}}))
    with pytest.raises(cc.ToolError):
        cc.load_registry(bad)


def test_committed_registry():
    reg = cc.load_registry(cc.DEFAULT_REGISTRY)
    assert reg["sha256-de27cb67c2acbedebd0c2c7416932b8a"]["role"] == "tuning"
    assert reg["sha256-de27cb67c2acbedebd0c2c7416932b8a"]["clusters_tag"] == "m8-day4-clusters-frozen"
    assert reg["yt-YyXP7yCfOIU"] == {"name": "fresh (k-means)", "role": "tuning",
                                     "clusters_tag": "m8-fresh-clusters-frozen"}
    assert reg[cc.HELD_OUT_LECTURE]["role"] == "never"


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


# ---------- score, agreement, check-graph ----------

REF = {"i001": "gd", "i002": "gd", "i003": "lr", "i004": "lr", "i005": "loss"}


def _frozen_lecture(env, tmp_path, second=None, tag=True):
    run, export, root, lecture = env
    extra = ("--second", "fatima") if second else ()
    run("record-roles", "--lecture", lecture, "--reference", "bilal", *extra, "--note", "t")
    export()
    for who, clusters in (("bilal", REF), ("fatima", second)):
        if clusters is None:
            continue
        run("template", "--lecture", lecture, "--labeller", who)
        _fill(root, lecture, who, clusters)
        assert run("freeze", "--lecture", lecture, "--labeller", who) == 0
    if tag:
        _tag(tmp_path, "t-clusters")
    items = json.loads((root / lecture / "items.json").read_text(encoding="utf-8"))
    return run, root, lecture, items


def _nodes(tmp_path, lecture, items, groups, arm="A", params=None, name="nodes.json", sha=None):
    doc = {"format": cc.NODES_FORMAT, "lecture_id": lecture, "extraction_sha256": sha or items["extraction_sha256"],
           "arm": arm, "params": params or {}, "config_sha256": None,
           "nodes": [{"node_id": f"n{k:04d}", "items": g} for k, g in enumerate(groups, start=1)]}
    path = tmp_path / name
    path.write_text(json.dumps(doc), encoding="utf-8")
    return path


def test_duplicate_and_wrong_merge_counts():
    ref = {"a": "k1", "b": "k1", "c": "k1", "d": "k2", "e": "k3"}
    # k1 split over two nodes (1 duplicate); node n2 holds k1 and k2 (1 wrong merge)
    node = {"a": "n1", "b": "n1", "c": "n2", "d": "n2", "e": "n3"}
    assert cc.duplicate_and_wrong_merge(ref, node) == (1, 1)
    assert cc.duplicate_and_wrong_merge(ref, {i: i for i in ref}) == (2, 0)  # identity: k1 in 3 nodes
    assert cc.duplicate_and_wrong_merge(ref, {i: "all" for i in ref}) == (0, 2)


def test_score_identity_and_perfect(env, tmp_path, capsys):
    run, _, lecture, items = _frozen_lecture(env, tmp_path)
    labels = [it["label"] for it in items["items"]]
    ident = _nodes(tmp_path, lecture, items, [[lab] for lab in labels], arm="0", name="n0.json")
    assert run("score", "--run", f"{lecture}={ident}", "--out", str(tmp_path / "s0.json")) == 0
    s0 = json.loads((tmp_path / "s0.json").read_text(encoding="utf-8"))
    r = s0["runs"][0]
    assert (r["items"], r["clusters"], r["nodes"], r["duplicate_count"], r["wrong_merge_count"]) == (5, 3, 5, 2, 0)
    assert r["D"] == pytest.approx(0.4) and r["W"] == 0 and r["admissible"]
    perfect = _nodes(tmp_path, lecture, items, [labels[0:2], labels[2:4], labels[4:5]], name="n1.json")
    assert run("score", "--run", f"{lecture}={perfect}", "--out", str(tmp_path / "s1.json")) == 0
    s1 = json.loads((tmp_path / "s1.json").read_text(encoding="utf-8"))
    assert s1["summed"] == {"lectures": 1, "duplicate_count": 0, "wrong_merge_count": 0, "admissible_all": True}
    assert run("score", "--run", f"{lecture}={perfect}", "--out", str(tmp_path / "s1.json")) == 2  # never rewritten
    out = capsys.readouterr()
    for lab in labels:
        assert lab not in out.out + out.err


def test_score_wrong_merge_is_inadmissible(env, tmp_path):
    run, _, lecture, items = _frozen_lecture(env, tmp_path)
    labels = [it["label"] for it in items["items"]]
    merged = _nodes(tmp_path, lecture, items, [labels[0:4], labels[4:5]])
    assert run("score", "--run", f"{lecture}={merged}", "--out", str(tmp_path / "s.json")) == 0
    r = json.loads((tmp_path / "s.json").read_text(encoding="utf-8"))["runs"][0]
    assert r["wrong_merge_count"] == 1 and r["W"] == pytest.approx(0.5) and not r["admissible"]


def test_score_refusals(env, tmp_path):
    run, _, lecture, items = _frozen_lecture(env, tmp_path, tag=False)
    labels = [it["label"] for it in items["items"]]
    good = _nodes(tmp_path, lecture, items, [[lab] for lab in labels])
    out = str(tmp_path / "s.json")
    assert run("score", "--run", f"{lecture}={good}", "--out", out) == 2  # no clusters tag yet
    _tag(tmp_path, "t-clusters")
    cases = [
        _nodes(tmp_path, lecture, items, [[lab] for lab in labels[:-1]], name="missing.json"),
        _nodes(tmp_path, lecture, items, [[lab] for lab in labels] + [["not an item"]], name="unknown.json"),
        _nodes(tmp_path, lecture, items, [[lab] for lab in labels] + [[labels[0]]], name="twice.json"),
        _nodes(tmp_path, lecture, items, [[lab] for lab in labels], sha="0" * 64, name="sha.json"),
        _nodes(tmp_path, lecture, items, [[lab] for lab in labels], arm="D", name="arm.json"),
    ]
    for path in cases:
        assert run("score", "--run", f"{lecture}={path}", "--out", out) == 2, path.name
    assert run("score", "--run", f"{cc.HELD_OUT_LECTURE}={good}", "--out", out) == 2
    assert run("score", "--run", f"{lecture}={good}", "--run", f"{lecture}={good}", "--out", out) == 2
    assert run("score", "--run", f"{lecture}={good}", "--out", out) == 0


def test_score_member_labels_are_nfc_trimmed(env, tmp_path):
    run, _, lecture, items = _frozen_lecture(env, tmp_path)
    labels = [it["label"] for it in items["items"]]
    padded = _nodes(tmp_path, lecture, items, [[f"  {lab} "] for lab in labels])
    assert run("score", "--run", f"{lecture}={padded}", "--out", str(tmp_path / "s.json")) == 0


def test_pairwise_agreement_values():
    ref = {"a": "1", "b": "1", "c": "1", "d": "2"}
    sec = {"a": "x", "b": "x", "c": "y", "d": "y"}
    res = cc.pairwise_agreement(ref, sec)  # ref pairs ab ac bc; sec pairs ab cd; common ab
    assert (res["reference_pairs"], res["second_pairs"], res["common_pairs"]) == (3, 2, 1)
    assert res["precision"] == pytest.approx(0.5) and res["recall"] == pytest.approx(1 / 3)
    assert res["f1"] == pytest.approx(0.4)
    singles = {"a": "1", "b": "2"}
    assert cc.pairwise_agreement(singles, singles)["f1"] is None
    assert cc.pairwise_agreement(singles, {"a": "1", "b": "1"})["f1"] == 0.0
    assert cc.pairwise_agreement(ref, ref)["f1"] == 1.0


def test_agreement_command(env, tmp_path, capsys):
    second = {"i001": "a", "i002": "a", "i003": "b", "i004": "c", "i005": "d"}
    run, _, lecture, _ = _frozen_lecture(env, tmp_path, second=second)
    assert run("agreement", "--lecture", lecture, "--out", str(tmp_path / "ag.json")) == 0
    ag = json.loads((tmp_path / "ag.json").read_text(encoding="utf-8"))
    assert (ag["reference_pairs"], ag["second_pairs"], ag["common_pairs"]) == (2, 1, 1)
    assert ag["f1"] == pytest.approx(2 / 3)
    assert "pairs" in capsys.readouterr().out


def test_agreement_needs_a_second(env, tmp_path):
    run, _, lecture, _ = _frozen_lecture(env, tmp_path)
    assert run("agreement", "--lecture", lecture) == 2


def test_check_graph(env, tmp_path, capsys):
    run = env[0]
    g = {"schema_version": 1, "lecture_id": "x", "extraction": {"sha256": "a" * 64, "key": "0123456789abcdef"},
         "canonicaliser": {"arm": "A", "config_sha256": "b" * 64, "key_rules": "key-v1", "encoder": None,
                           "tau": None, "tau_low": None, "prompt_sha256": None, "model_digest": None},
         "windows": [{"id": "w0000", "index": 0, "start_s": 0.0, "end_s": 30.0}],
         "concepts": [{"id": "c0001", "label": "Secret Label", "aliases": [], "first_window": "w0000",
                       "support": 1}],
         "edges": [{"type": "mentioned_in", "source": "c0001", "target": "w0000"}],
         "stats": {"items": 1, "nodes": 1, "mention_edges": 1, "dropped_long_aliases": 0,
                   "dropped_shared_aliases": 0, "non_latin_labels": 0,
                   "model_relations_seen": 0, "model_relations_used": 0, "merged_away_relations": 0,
                   "failed_extraction_windows": 0}}
    path = tmp_path / "graph.json"
    path.write_text(json.dumps(g), encoding="utf-8")
    assert run("check-graph", "--graph", str(path)) == 0
    g["concepts"][0]["support"] = 2
    path.write_text(json.dumps(g), encoding="utf-8")
    assert run("check-graph", "--graph", str(path)) == 1
    assert "Secret" not in capsys.readouterr().out
