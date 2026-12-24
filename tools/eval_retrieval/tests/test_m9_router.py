"""m9_router.py on synthetic lectures, questions, runs and a throwaway git repository. No real test lecture is read."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import m9_router as m9

LEC = "yt-synthetic01"


def _git(repo, *args):
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


def q(qid, shape, spans, set_="en", pair_of=None):
    return {"id": qid, "question": f"synthetic question {qid}", "set": set_, "shape": shape, "pair_of": pair_of,
            "spans": spans}


QUESTIONS = [
    q("L9-G01", "graph-shaped", [[0, 20]]),
    q("L9-G02", "graph-shaped", [[60, 80]]),
    q("L9-G03", "graph-shaped", [[120, 140]]),
    q("L9-O01", "ordinary", [[30, 50]]),
    q("L9-O02", "ordinary", [[90, 110]], set_="roman"),
    q("L9-G01r", "graph-shaped", [[0, 20]], set_="roman", pair_of="L9-G01"),
    q("L9-O02e", "ordinary", [[90, 110]], set_="en", pair_of="L9-O02"),
]


@pytest.fixture
def repo(tmp_path):
    repo = tmp_path / "repo"
    (repo / "lectures" / LEC).mkdir(parents=True)
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "t@example.invalid")
    _git(repo, "config", "user.name", "t")
    path = repo / "lectures" / LEC / "questions.json"
    path.write_text(json.dumps({"format": "m9-questions-v1", "lecture_id": LEC, "questions": QUESTIONS}))
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "q")
    return repo


def guard(repo, lecture=LEC, router=False):
    return m9.guard(lecture, repo / "lectures", repo, need_router_freeze=router)


# ---------- guards ----------

def test_test_lecture_refused_until_its_questions_tag(repo):
    with pytest.raises(m9.Refused, match="not frozen"):
        guard(repo)
    _git(repo, "tag", m9.questions_tag(LEC))
    assert guard(repo)[0] == "test"


def test_questions_changed_after_the_tag_are_refused(repo):
    _git(repo, "tag", m9.questions_tag(LEC))
    path = repo / "lectures" / LEC / "questions.json"
    path.write_text(path.read_text() + " ")
    with pytest.raises(m9.Refused, match="differs"):
        guard(repo)


def test_runs_on_test_lectures_need_the_router_freeze(repo):
    _git(repo, "tag", m9.questions_tag(LEC))
    with pytest.raises(m9.Refused, match=m9.ROUTER_TAG):
        guard(repo, router=True)
    _git(repo, "tag", m9.ROUTER_TAG)
    assert guard(repo, router=True)[0] == "test"


def test_unknown_lectures_are_refused_and_day4_is_dev(repo):
    for other in ("yt-YyXP7yCfOIU", "yt-HxdUBaCnBdE", "yt-5vqk6HnITko", "yt-B7TQYJLfYZQ"):
        with pytest.raises(m9.Refused, match="not an M9 lecture"):
            guard(repo, other)
    kind, path = guard(repo, m9.DAY4, router=True)  # no tags needed for dev data
    assert kind == "dev" and path == HERE / "gold_spans.json"


def test_day4_gold_loads_with_its_shapes():
    c = m9.counts(m9.load_questions(HERE / "gold_spans.json"))
    assert c == {"questions": 47, "graph_shaped": 17, "ordinary": 7, "twins": 23}


def test_entries_without_a_shape_or_with_a_dangling_twin_are_refused(tmp_path):
    p = tmp_path / "questions.json"
    p.write_text(json.dumps([{**QUESTIONS[0], "shape": None}]))
    with pytest.raises(m9.Refused, match="shape"):
        m9.load_questions(p)
    p.write_text(json.dumps([QUESTIONS[5]]))
    with pytest.raises(m9.Refused, match="pair_of"):
        m9.load_questions(p)


def test_check_prints_counts_only(repo, capsys):
    _git(repo, "tag", m9.questions_tag(LEC))
    assert m9.main(["--lectures-dir", str(repo / "lectures"), "--repo", str(repo), "check", "--lecture", LEC]) == 0
    out = capsys.readouterr().out
    assert "synthetic question" not in out and "L9-" not in out
    assert json.loads(out)["graph_shaped"] == 3


# ---------- record-rewrites ----------

def test_record_rewrites_warms_up_then_records_once(tmp_path, repo, capsys):
    calls = []

    def call(question):
        calls.append(question)
        bad = question.endswith("O01")
        return {"usable": not bad, "problems": ["empty rewrite"] if bad else [], "seconds": 2.5 if bad else 0.4,
                "rewrite": "" if bad else f"rw {question}", "done_reason": "stop", "eval_count": 9}

    doc = m9.record(m9.load_questions(repo / "lectures" / LEC / "questions.json"), call, "s" * 64, {"model": "m"})
    assert len(calls) == len(QUESTIONS) + 1 and "synthetic" not in calls[0]  # the warm-up is not a test question
    rows = {r["id"]: r for r in doc["rewrites"]}
    assert rows["L9-O01"]["rewrite"] is None and rows["L9-G01"]["rewrite"] == "rw synthetic question L9-G01"
    assert doc["summary"]["unusable"] == 1 and doc["summary"]["over_2s_or_unusable"] == 1
    out = tmp_path / "rw.json"
    out.write_text("{}")
    _git(repo, "tag", m9.questions_tag(LEC))
    assert m9.main(["--lectures-dir", str(repo / "lectures"), "--repo", str(repo), "record-rewrites",
                    "--lecture", LEC, "--out", str(out)]) == 2
    assert "recorded once" in capsys.readouterr().out


# ---------- run ----------

def test_run_hands_ids_and_questions_to_the_cli(tmp_path, repo):
    _git(repo, "tag", m9.questions_tag(LEC))
    _git(repo, "tag", m9.ROUTER_TAG)
    fake = tmp_path / "fake_cli.py"
    seen = tmp_path / "seen.json"
    fake.write_text(
        "import json, sys\n"
        "a = sys.argv[1:]\n"
        f"json.dump({{'argv': a, 'questions': json.load(open(a[a.index('--questions') + 1]))}}, open({str(seen)!r}, 'w'))\n"
        "open(a[a.index('--out') + 1], 'w').write('{}')\n")
    rw = tmp_path / "rw.json"
    rw.write_text(json.dumps({"lecture": LEC, "rewrites": []}))
    base = ["--lectures-dir", str(repo / "lectures"), "--repo", str(repo), "run", "--lecture", LEC,
            "--cli", f"{sys.executable} {fake}", "--out", str(tmp_path / "R2.json")]
    assert m9.main([*base, "--arm", "R2"]) == 2  # no rewrites
    assert m9.main([*base, "--arm", "R2", "--rewrites", str(rw)]) == 0
    got = json.loads(seen.read_text())
    assert got["argv"][:3] == ["route-eval", LEC, "--arm"] and "--rewrites" in got["argv"]
    assert [x["id"] for x in got["questions"]] == [x["id"] for x in QUESTIONS]
    rw.write_text(json.dumps({"lecture": "yt-other", "rewrites": []}))
    assert m9.main([*base, "--arm", "R1", "--rewrites", str(rw)]) == 2


# ---------- gate ----------

WINDOWS = [(30.0 * i, 30.0 * (i + 1)) for i in range(6)]  # w0 0-30 ... w5 150-180


def hits(order):
    return [{"rank": r, "window_id": w, "start": WINDOWS[w][0], "end": WINDOWS[w][1], "score": 1.0 / r}
            for r, w in enumerate(order, start=1)]


def run_doc(arm, lecture, rows, any_concept=None):
    return {"lecture": lecture, "arm": arm, "index_key": "k" * 16,
            "graph": {"state": "done", "key": "g" * 16, "windows_with_any_concept": any_concept},
            "results": [{"id": qid, "route": route, "graph_ranking": gr, "hits": hits(order)}
                        for qid, (order, route, gr) in rows.items()]}


REST = [5, 4, 3]  # filler so every ranking holds all six windows

# Gold windows: G01 w0, G02 w2, G03 w4, O01 w1, O02 w3 (and twins as their partners).
R0 = {"L9-G01": ([1, 2, 0, 5, 4, 3], "vector", []), "L9-G02": ([2, 0, 1, *REST], "vector", []),
      "L9-G03": ([0, 1, 2, *REST], "vector", []), "L9-O01": ([1, 0, 2, *REST], "vector", []),
      "L9-O02": ([3, 0, 1, 2, 5, 4], "vector", []), "L9-G01r": ([1, 2, 5, 0, 4, 3], "vector", []),
      "L9-O02e": ([3, 1, 2, 0, 4, 5], "vector", [])}
R1 = {**R0, "L9-G01r": ([0, 1, 2, *REST], "vector", []), "L9-O02": ([1, 2, 5, 3, 0, 4], "vector", [])}
R2 = {"L9-G01": ([0, 1, 2, *REST], "merge", [0]),  # tie (R1 already hit)
      "L9-G02": ([2, 0, 1, *REST], "vector", []),
      "L9-G03": ([4, 0, 1, 2, 5, 3], "merge", [4]),  # win, reached
      "L9-O01": ([0, 2, 5, 1, 4, 3], "merge", [0]),  # loss, a trigger on an ordinary question
      "L9-O02": ([1, 2, 5, 3, 0, 4], "vector", []),
      "L9-G01r": ([0, 1, 2, *REST], "merge", [0]), "L9-O02e": ([3, 1, 2, 0, 4, 5], "vector", [])}


def _lectures(*ids):
    return [(lec, "test", [dict(x) for x in QUESTIONS]) for lec in ids]


def test_gate_rules_diagnostics_and_adr0046_on_one_lecture():
    runs = {LEC: {"R0": run_doc("R0", LEC, R0), "R1": run_doc("R1", LEC, R1),
                  "R2": run_doc("R2", LEC, R2, any_concept=[0, 3, 4])}}
    doc = m9.evaluate(_lectures(LEC), runs, {LEC: None})
    k = lambda x: f"{LEC}:{x}"
    g = doc["router_gate"]
    assert doc["counts"] == {"G": 3, "O": 2, "twins": 2, "roman": 2, "english": 4}
    assert g["G"] == {"n": 3, "wins": [k("L9-G03")], "losses": [], "net": 1}
    assert g["O"] == {"n": 2, "wins": [], "losses": [k("L9-O01")], "net": -1}
    assert g["triggers"]["O"] == [k("L9-O01")] and g["trigger_limit_O"] == 0
    assert g["rules"] == {"1_benefit_G_net_ge_2": False, "2_no_harm_O_net_ge_minus_1": True,
                          "3_triggers_on_O_le_limit": False} and g["adopt"] is False
    assert g["triggered_outcomes"] == {k("L9-G01"): "tie", k("L9-G03"): "win", k("L9-O01"): "loss"}
    assert g["trigger_rate"]["twins"] == 0.5 and doc["underpowered"] is True
    ranks = g["diagnostics"]["first_hit_rank_triggered"]["G"]
    assert ranks["R1"]["mean_first_hit_rank"] == 4.0 and ranks["R2"]["mean_first_hit_rank"] == 1.0  # (3+5)/2, (1+1)/2
    fix = g["diagnostics"]["fixability_of_R1_misses"]
    assert fix["G"] == {"reached": [k("L9-G03")], "reachable_by_another_node": [], "unfixable": []}
    assert fix["O"] == {"reached": [], "reachable_by_another_node": [k("L9-O02")], "unfixable": []}  # w3 is in a node
    c = doc["adr0046_confirmation"]
    # Roman members: G01r (twin) and O02 (the independent Roman question of the "e" pair).
    assert c["roman"] == {"n": 2, "wins": [k("L9-G01r")], "losses": [k("L9-O02")], "net": 0}
    assert c["english"]["net"] == 0 and c["confirmed"] is True
    assert c["g4_pairs_R1"]["pairs"] == 2 and c["g4_pairs_R1"]["roman_losses"] == [k("L9-O02")]


def test_gate_pools_lectures_with_the_same_ids():
    lec2 = "yt-synthetic02"
    runs = {lec: {"R0": None, "R1": run_doc("R1", lec, R1), "R2": run_doc("R2", lec, R2, any_concept=[])}
            for lec in (LEC, lec2)}
    doc = m9.evaluate(_lectures(LEC, lec2), runs, {LEC: None, lec2: None})
    g = doc["router_gate"]
    assert g["G"]["net"] == 2 and g["O"]["net"] == -2 and g["trigger_limit_O"] == 0
    assert g["rules"]["1_benefit_G_net_ge_2"] and not g["rules"]["2_no_harm_O_net_ge_minus_1"]
    assert doc["per_lecture"][LEC]["router"] == {"G": 1, "O": -1}  # reported, never decides
    assert g["diagnostics"]["fixability_of_R1_misses"]["O"]["unfixable"] == [f"{LEC}:L9-O02", f"{lec2}:L9-O02"]
    assert "adr0046_confirmation" not in doc


def test_gate_refuses_mixed_indexes_and_mismatched_runs(tmp_path):
    bad = run_doc("R2", LEC, R2)
    bad["index_key"] = "x" * 16
    with pytest.raises(m9.Refused, match="different indexes"):
        m9.evaluate(_lectures(LEC), {LEC: {"R0": None, "R1": run_doc("R1", LEC, R1), "R2": bad}}, {LEC: None})
    (tmp_path / LEC).mkdir()
    (tmp_path / LEC / "R1.json").write_text(json.dumps(run_doc("R2", LEC, R2)))
    with pytest.raises(m9.Refused, match="does not match"):
        m9._load_run(tmp_path, LEC, "R1")


def test_gate_command_refuses_before_the_freezes_and_never_pools_dev_with_test(repo, tmp_path, capsys):
    base = ["--lectures-dir", str(repo / "lectures"), "--repo", str(repo), "gate", "--runs-dir", str(tmp_path)]
    assert m9.main([*base, "--lecture", LEC]) == 2
    _git(repo, "tag", m9.questions_tag(LEC))
    assert m9.main([*base, "--lecture", LEC]) == 2  # no router freeze yet
    _git(repo, "tag", m9.ROUTER_TAG)
    assert m9.main([*base, "--lecture", LEC, "--lecture", m9.DAY4]) == 2
    assert "never pooled" in capsys.readouterr().out
    (tmp_path / LEC).mkdir()
    for arm, rows in (("R1", R1), ("R2", R2)):
        (tmp_path / LEC / f"{arm}.json").write_text(json.dumps(run_doc(arm, LEC, rows, any_concept=[0])))
    assert m9.main([*base, "--lecture", LEC, "--out", str(tmp_path / "gate.json")]) == 0
    out = capsys.readouterr().out
    assert "NOT adopted" in out and "underpowered" in out and "synthetic question" not in out
    assert json.loads((tmp_path / "gate.json").read_text())["router_gate"]["adopt"] is False


def test_gate_adopts_only_when_all_three_rules_hold():
    lec2 = "yt-synthetic02"
    clean = {**R2, "L9-O01": ([1, 0, 2, *REST], "vector", [])}  # no trigger, no loss on ordinary questions
    runs = {lec: {"R0": None, "R1": run_doc("R1", lec, R1), "R2": run_doc("R2", lec, clean, any_concept=[])}
            for lec in (LEC, lec2)}
    g = m9.evaluate(_lectures(LEC, lec2), runs, {LEC: None, lec2: None})["router_gate"]
    assert g["G"]["net"] == 2 and g["O"]["net"] == 0 and g["triggers"]["O"] == []
    assert g["adopt"] is True
    one = m9.evaluate(_lectures(LEC), {LEC: runs[LEC]}, {LEC: None})["router_gate"]
    assert one["G"]["net"] == 1 and one["adopt"] is False


def test_gate_refuses_a_subset_of_the_frozen_test_lectures(repo, tmp_path, capsys):
    """Review finding 1: decision 7 pools over every test lecture whose questions are frozen."""
    second = "yt-synthetic02"
    (repo / "lectures" / second).mkdir()
    (repo / "lectures" / second / "questions.json").write_text(json.dumps({"questions": QUESTIONS}))
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "q2")
    for tag in (m9.questions_tag(LEC), m9.questions_tag(second), m9.ROUTER_TAG):
        _git(repo, "tag", tag)
    for lec in (LEC, second):
        (tmp_path / lec).mkdir()
        for arm, rows in (("R1", R1), ("R2", R2)):
            (tmp_path / lec / f"{arm}.json").write_text(json.dumps(run_doc(arm, lec, rows, any_concept=[0])))
    base = ["--lectures-dir", str(repo / "lectures"), "--repo", str(repo), "gate", "--runs-dir", str(tmp_path)]
    assert m9.main([*base, "--lecture", LEC]) == 2
    assert "every frozen test lecture" in capsys.readouterr().out
    assert m9.main([*base, "--lecture", LEC, "--lecture", second]) == 0


@pytest.mark.parametrize("change", ["misspelt", "both_english", "both_roman"])
def test_a_pair_without_exactly_one_roman_side_is_refused(tmp_path, change):
    """Review finding 3: such a pair would silently drop out of decision 8 rule 1."""
    rows = [dict(x) for x in QUESTIONS]
    twin = next(x for x in rows if x["id"] == "L9-G01r")
    partner = next(x for x in rows if x["id"] == "L9-G01")
    if change == "misspelt":
        twin["set"] = "roman-urdu"
    elif change == "both_english":
        twin["set"] = "en"
    else:
        partner["set"] = "roman"
    p = tmp_path / "questions.json"
    p.write_text(json.dumps(rows))
    with pytest.raises(m9.Refused, match="set is not one of" if change == "misspelt" else "exactly one Roman"):
        m9.load_questions(p)


def rr_doc(lecture, rows, ms=100.0, errors=()):
    d = run_doc("RR", lecture, rows)
    d["reranker"] = {"revision": "r", "rss_mib_after_load": 1.0}
    for r in d["results"]:
        r["rerank_ms"], r["rerank_error"] = (None, "RuntimeError") if r["id"] in errors else (ms, None)
    return d


def test_reranker_gate_rules():
    lec2 = "yt-synthetic02"
    # From R1: G03 (w4) and O02 (w3) miss. RR fixes both and loses nothing.
    fixed = {**R1, "L9-G03": ([4, 0, 1, 2, 5, 3], "vector", []), "L9-O02": ([3, 1, 2, 5, 0, 4], "vector", [])}
    runs = {LEC: {"R0": None, "R1": run_doc("R1", LEC, R1), "R2": None, "RR": rr_doc(LEC, fixed)}}
    g = m9.evaluate(_lectures(LEC), runs, {LEC: None})["reranker_gate"]
    assert g["G_and_O"]["net"] == 2 and g["G"]["net"] == 1 and g["O"]["net"] == 1 and g["adopt"] is True
    assert g["added_ms"]["p95"] == 100.0 and g["added_ms"]["n"] == len(QUESTIONS)  # twins included
    slow = m9.evaluate(_lectures(LEC), {LEC: {**runs[LEC], "RR": rr_doc(LEC, fixed, ms=1000.5)}}, {LEC: None})
    assert slow["reranker_gate"]["rules"]["3_p95_added_ms_le_1000"] is False and slow["reranker_gate"]["adopt"] is False
    err = m9.evaluate(_lectures(LEC), {LEC: {**runs[LEC], "RR": rr_doc(LEC, fixed, errors=("L9-G01r",))}}, {LEC: None})
    assert err["reranker_gate"]["errors"] == [f"{LEC}:L9-G01r"] and err["reranker_gate"]["adopt"] is False
    # Pooled: the second lecture loses one G and one O question, so the +2 of the first is cancelled.
    hurt = {**R1, "L9-G01": ([1, 2, 5, 0, 4, 3], "vector", []), "L9-O01": ([0, 2, 5, 1, 4, 3], "vector", [])}
    pooled = {LEC: runs[LEC], lec2: {"R0": None, "R1": run_doc("R1", lec2, R1), "R2": None, "RR": rr_doc(lec2, hurt)}}
    p = m9.evaluate(_lectures(LEC, lec2), pooled, {LEC: None, lec2: None})["reranker_gate"]
    assert p["G_and_O"]["net"] == 0 and p["O"]["net"] == 0 and p["adopt"] is False


def test_reranker_arm_needs_its_freeze_tag(repo, tmp_path, capsys):
    for tag in (m9.questions_tag(LEC), m9.ROUTER_TAG):
        _git(repo, "tag", tag)
    rw = tmp_path / "rw.json"
    rw.write_text(json.dumps({"lecture": LEC, "rewrites": []}))
    base = ["--lectures-dir", str(repo / "lectures"), "--repo", str(repo)]
    assert m9.main([*base, "run", "--lecture", LEC, "--arm", "RR", "--rewrites", str(rw), "--out",
                    str(tmp_path / "RR.json"), "--cli", "false"]) == 2
    assert m9.RERANKER_TAG in capsys.readouterr().out
    (tmp_path / LEC).mkdir()
    (tmp_path / LEC / "R1.json").write_text(json.dumps(run_doc("R1", LEC, R1)))
    (tmp_path / LEC / "RR.json").write_text(json.dumps(rr_doc(LEC, R1)))
    assert m9.main([*base, "gate", "--lecture", LEC, "--runs-dir", str(tmp_path)]) == 2
    _git(repo, "tag", m9.RERANKER_TAG)
    assert m9.main([*base, "gate", "--lecture", LEC, "--runs-dir", str(tmp_path)]) == 0
    assert "reranker NOT adopted" in capsys.readouterr().out
