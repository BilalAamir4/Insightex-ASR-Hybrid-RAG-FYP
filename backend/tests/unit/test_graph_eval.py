"""ADR-0059 arm C confirmation and `insightex graph-eval` on synthetic input: fake Ollama client, fake encoder, fake
lease and fake tags. No lecture text, no model, no GPU."""

import json
from contextlib import contextmanager
from pathlib import Path

import numpy as np
import pytest

from insightex.core.config import load_settings, repo_root
from insightex.extract.calls import SELF_TEST_FORMAT
from insightex.extract.prompts import PromptNotFrozen, sha256_text
from insightex.graph import cli as gcli
from insightex.graph import confirm as cf
from insightex.graph import eval as ev
from insightex.graph.config import canonicaliser_block, canonicaliser_sha256
from insightex.llm.ollama_client import OutputTruncated, PromptTooLong

LECTURE = "sha256-" + "1" * 32
PROMPT = repo_root() / "config" / "prompts" / "m8_confirm_v1.txt"
PROMPT_SHA = sha256_text(PROMPT.read_text(encoding="utf-8"))


def settings_for(**eval_over):
    s = load_settings()
    st = s.extract.stage
    over = {"graph": {"canonicaliser": {"confirm_prompt_sha256": PROMPT_SHA},
                      "eval": {"reference_tags": {LECTURE: "t-ref"}, **eval_over}},
            "gpu": {"lease_enabled": False}}
    return load_settings(over), st


class FakeClient:
    def __init__(self, decide=None, version=None, digest=None):
        s = load_settings()
        self.v = version or s.extract.stage.frozen_ollama_version
        self.d = digest or s.extract.stage.frozen_model_digest
        self.decide = decide or (lambda n1, n2: {"same": n1.lower()[:3] == n2.lower()[:3]})
        self.calls = []
        self.unloaded = []

    def digest(self, model):
        return self.d

    def version(self):
        return self.v

    def resident(self):
        return [{"name": "other:latest"}]

    def unload(self, model):
        self.unloaded.append(model)
        return True

    def chat(self, model, messages, format_schema, num_ctx, num_predict):
        if format_schema == SELF_TEST_FORMAT:
            raise PromptTooLong(3000, num_ctx, "refused")
        self.calls.append(messages)
        names = json.loads(messages[1]["content"])
        reply = self.decide(names["name_1"], names["name_2"]) if len(messages) == 2 else \
            self.decide(names["name_1"], names["name_2"], retry=True)
        if isinstance(reply, Exception):
            raise reply
        content = reply if isinstance(reply, str) else json.dumps(reply)
        return content, {"prompt_eval_count": 300, "total_duration_s": 0.5}


# ---------- confirmation ----------


def test_prompt_refused_until_pinned():
    unpinned = load_settings({"graph": {"canonicaliser": {"confirm_prompt_sha256": None}}})
    with pytest.raises(PromptNotFrozen):
        cf.load_prompt(unpinned)
    wrong = load_settings({"graph": {"canonicaliser": {"confirm_prompt_sha256": "0" * 64}}})
    with pytest.raises(PromptNotFrozen):
        cf.load_prompt(wrong)
    assert cf.load_prompt(load_settings()).sha256 == PROMPT_SHA  # approved and pinned 2026-12-15
    assert PROMPT_SHA == "b1a20a763651764a81cd0f382e2126730b4ad232026c15d503cb6201e5f1bfe0"


def test_prompt_messages_and_format():
    s, _ = settings_for()
    p = cf.load_prompt(s)
    msgs = cf.first_messages(p, "a", "ب")
    assert msgs[0]["role"] == "system" and "<<<RETRY>>>" not in msgs[0]["content"]
    assert json.loads(msgs[1]["content"]) == {"name_1": "a", "name_2": "ب"}
    assert cf.parse('{"same": true}') == (True, []) and cf.parse('{"same": false}') == (False, [])
    for bad in ('{"same": "yes"}', '{"same": true, "x": 1}', "nope", None):
        assert cf.parse(bad)[0] is None


def _confirmer(s, client, tmp_path):
    return cf.Confirmer(s, client, cf.load_prompt(s), "digest", cf.ReplyCache(tmp_path / "cache"))


def test_confirm_valid_retry_and_failure(tmp_path):
    s, _ = settings_for()

    def decide(n1, n2, retry=False):
        if n1 == "bad-once":
            return '{"same": true}' if retry else "not json"
        if n1 == "bad-twice":
            return "still not json"
        if n1 == "truncated":
            return OutputTruncated(32, 32)
        return {"same": n1 == n2.lower()}

    client = FakeClient(decide)
    c = _confirmer(s, client, tmp_path)
    assert c.confirm("x", "X") is True
    assert c.confirm("x", "y") is False
    assert c.confirm("bad-once", "z") is True
    retry = client.calls[-1]
    assert [m["role"] for m in retry] == ["system", "user", "assistant", "user"]
    assert "could not be used" in retry[-1]["content"]
    assert c.confirm("bad-twice", "z") is False
    assert c.confirm("truncated", "z") is False
    st = c.stats
    assert (st.pairs, st.retried, st.failed, st.confirmed) == (5, 3, 2, 2)


def test_confirm_cache_asks_each_request_once(tmp_path):
    s, _ = settings_for()
    client = FakeClient()
    _confirmer(s, client, tmp_path).confirm("abcx", "abcy")
    n = len(client.calls)
    c2 = _confirmer(s, client, tmp_path)
    assert c2.confirm("abcx", "abcy") is True
    assert len(client.calls) == n and c2.stats.cache_hits == 1


# ---------- config hash ----------


def test_config_hash_is_stable_and_sensitive():
    c = load_settings().graph.canonicaliser
    assert canonicaliser_sha256(c) == canonicaliser_sha256(c)
    assert canonicaliser_block(c)["confirm_prompt_file"] == "config/prompts/m8_confirm_v1.txt"
    assert canonicaliser_sha256(c, tau=0.8) != canonicaliser_sha256(c, tau=0.825)
    assert canonicaliser_sha256(c, arm="A") != canonicaliser_sha256(c)
    with pytest.raises(KeyError):
        canonicaliser_sha256(c, nope=1)


# ---------- graph-eval ----------


def extraction_file(tmp_path, lecture=LECTURE):
    windows = [[("Support Vector Machine", ["SVM"]), ("kernel", [])], [("SVM", []), ("kernels", [])],
               [("support-vector machines", []), ("margin", [])], [("soft margin", []), ("Kernel Trick", []), ("KT", [])]]
    doc = {"schema_version": 1, "lecture_id": lecture, "producer": {"kind": "model", "name": "synthetic"},
           "windows": [{"window": {"lecture_id": lecture, "window_index": i, "start_s": 30.0 * i,
                                   "end_s": 30.0 * i + 30},
                        "concepts": [{"label": lab, "aliases": al} for lab, al in cs],
                        "relations": [], "important": False, "cue": None, "is_recap": False}
                       for i, cs in enumerate(windows)]}
    path = tmp_path / "ext" / "0123456789abcdef" / "extraction.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(doc), encoding="utf-8")
    return path


class FakeEncoder:
    """Deterministic unit vectors from the first letters of a key."""

    def encode(self, texts):
        out = []
        for t in texts:
            v = np.zeros(26)
            for k, ch in enumerate(t.replace(" ", "")[:4]):
                if ch.isalpha() and ch.isascii():
                    v[ord(ch) - 97] += 1.0 / (k + 1)
            out.append(v / (np.linalg.norm(v) or 1))
        return np.array(out, dtype="float32")


def context(s, client=None, tags=("t-ref",), leases=None):
    leases = leases if leases is not None else []

    @contextmanager
    def lease(purpose):
        leases.append(purpose)
        yield

    return ev.EvalContext(settings=s, client_factory=lambda _s: client or FakeClient(), lease=lease,
                          tag_exists=lambda t: t in tags, encoder_factory=lambda _s: FakeEncoder())


def run_cli(ctx, *args):
    return gcli._run(ctx.settings, gcli_args(*args), ctx)


def gcli_args(*args):
    import argparse

    ns = argparse.Namespace(extraction=None)
    it = iter(args)
    for k in it:
        setattr(ns, k.lstrip("-").replace("-", "_"), next(it))
    return ns


def test_refusals(tmp_path):
    s, _ = settings_for()
    ext = extraction_file(tmp_path)
    with pytest.raises(ev.EvalRefused, match="never used"):
        ev.run(context(s), "yt-5vqk6HnITko", "A", tmp_path / "o1", ext)
    with pytest.raises(ev.EvalRefused, match="no reference tag"):
        ev.run(context(s), "sha256-" + "2" * 32, "A", tmp_path / "o2", ext)
    with pytest.raises(ev.EvalRefused, match="does not exist"):
        ev.run(context(s, tags=()), LECTURE, "A", tmp_path / "o3", ext)
    other = extraction_file(tmp_path / "x", "sha256-" + "3" * 32)
    with pytest.raises(ev.EvalRefused, match="another lecture"):
        ev.run(context(s), LECTURE, "A", tmp_path / "o4", other)
    ev.run(context(s), LECTURE, "A", tmp_path / "o5", ext)
    with pytest.raises(ev.EvalRefused, match="already holds a run"):
        ev.run(context(s), LECTURE, "A", tmp_path / "o5", ext)
    with pytest.raises(PromptNotFrozen):  # prompt not pinned
        ev.run(context(load_settings({"graph": {"eval": {"reference_tags": {LECTURE: "t-ref"}},
                                                "canonicaliser": {"confirm_prompt_sha256": None}}})),
               LECTURE, "C", tmp_path / "o6", ext)
    assert not (tmp_path / "o6").exists()


def test_arms_0_and_a_write_nodes_files(tmp_path, capsys):
    s, _ = settings_for()
    ext = extraction_file(tmp_path)
    r0 = ev.run(context(s), LECTURE, "0", tmp_path / "a0", ext)
    ra = ev.run(context(s), LECTURE, "A", tmp_path / "aA", ext)
    n0 = json.loads((tmp_path / "a0" / "nodes_0.json").read_text(encoding="utf-8"))
    na = json.loads((tmp_path / "aA" / "nodes_A.json").read_text(encoding="utf-8"))
    assert n0["format"] == "m8-nodes-v1" and n0["arm"] == "0" and n0["config_sha256"] is None
    assert n0["extraction_sha256"] == ev.sha256_file(ext)
    items = [lab for n in n0["nodes"] for lab in n["items"]]
    assert sorted(items) == sorted(lab for n in na["nodes"] for lab in n["items"])  # every item exactly once
    assert len(n0["nodes"]) == 9 and r0["runs"][0]["nodes"] == 9  # 9 items
    # arm A: SVM (alias evidence) + Support Vector Machine + support-vector machines; kernel + kernels
    assert ra["runs"][0]["nodes"] == 6
    assert ["SVM", "Support Vector Machine", "support-vector machines"] in [sorted(n["items"]) for n in na["nodes"]]
    assert na["config_sha256"] == canonicaliser_sha256(s.graph.canonicaliser, arm="A")
    run_json = json.loads((tmp_path / "aA" / "run.json").read_text(encoding="utf-8"))
    assert run_json["runs"][0]["sha256"] == ev.sha256_file(tmp_path / "aA" / "nodes_A.json")
    assert "Support" not in json.dumps(run_json)  # run.json: counts and hashes only


def test_arm_b_grid(tmp_path):
    s, _ = settings_for()
    rec = ev.run(context(s), LECTURE, "B", tmp_path / "b", extraction_file(tmp_path))
    taus = ev.grid(s.graph.eval.tau_grid)
    assert taus[0] == 0.7 and taus[-1] == 0.95 and len(taus) == 11
    assert [r["params"]["tau"] for r in rec["runs"]] == taus
    assert all((tmp_path / "b" / f"nodes_B_tau{t:.3f}.json").is_file() for t in taus)
    nodes = [r["nodes"] for r in rec["runs"]]
    assert nodes == sorted(nodes)  # a higher tau never merges more
    assert len({r["config_sha256"] for r in rec["runs"]}) == len(taus)


def test_arm_c_checks_lease_and_unload(tmp_path):
    s, _ = settings_for()
    leases = []
    client = FakeClient()
    rec = ev.run(context(s, client=client, leases=leases), LECTURE, "C", tmp_path / "c", extraction_file(tmp_path))
    assert leases == ["m8-eval:arm-C"]
    assert client.unloaded[0] == "other:latest" and client.unloaded[-1] == s.graph.canonicaliser.confirm_model
    assert rec["self_test"]["refused"] is True
    assert rec["prompt_sha256"] == PROMPT_SHA
    assert rec["candidates"]["initials"] >= 1
    assert len(rec["runs"]) == len(ev.grid(s.graph.eval.tau_low_grid))
    assert rec["confirm"]["calls"] == rec["candidates"]["total"]  # each pair asked once for the whole grid
    nodes = [r["nodes"] for r in rec["runs"]]
    assert nodes == sorted(nodes, reverse=True)  # a lower tau_low offers more candidates


@pytest.mark.parametrize("bad", [{"version": "0.40.15"}, {"digest": "f" * 64}])
def test_arm_c_refuses_other_model_or_version(tmp_path, bad):
    s, _ = settings_for()
    client = FakeClient(**bad)
    with pytest.raises(ev.EvalRefused):
        ev.run(context(s, client=client), LECTURE, "C", tmp_path / "c", extraction_file(tmp_path))
    assert client.unloaded[-1] == s.graph.canonicaliser.confirm_model  # unloaded in finally
    assert not (tmp_path / "c").exists()


def test_cli_prints_counts_only(tmp_path, capsys):
    s, _ = settings_for()
    ext = extraction_file(tmp_path)
    ns = gcli_args("--lecture", LECTURE, "--arm", "A", "--out", str(tmp_path / "cli"))
    ns.extraction = str(ext)
    assert gcli._run(s, ns, context(s)) == 0
    out = capsys.readouterr().out
    assert "nodes_A.json" in out and "nodes 6" in out
    for word in ("Support", "SVM", "kernel", "margin", "KT"):
        assert word not in out


def test_cli_config_hash(capsys):
    assert gcli.main(["config-hash"]) == 0
    assert capsys.readouterr().out.strip() == canonicaliser_sha256(load_settings().graph.canonicaliser)


def test_nodes_file_scores_with_the_tool(tmp_path):
    """The nodes file contract: the standalone scorer in tools/cluster_concepts reads what graph-eval writes."""
    import sys

    sys.path.insert(0, str(repo_root() / "tools" / "cluster_concepts"))
    try:
        import cluster_concepts as cc
    finally:
        sys.path.pop(0)
    s, _ = settings_for()
    ext = extraction_file(tmp_path)
    ev.run(context(s), LECTURE, "A", tmp_path / "a", ext)
    items = cc.build_items(json.loads(ext.read_text(encoding="utf-8")),
                           {"windows": [{"id": i, "start": 30.0 * i, "end": 30.0 * i + 30} for i in range(4)]},
                           LECTURE)
    items_doc = {"extraction_sha256": ev.sha256_file(ext), "items": items["items"]}
    doc, item_node = cc.load_nodes(tmp_path / "a" / "nodes_A.json", LECTURE, items_doc)
    assert doc["arm"] == "A" and len(item_node) == 9 and len(set(item_node.values())) == 6
    assert Path(PROMPT).is_file()
