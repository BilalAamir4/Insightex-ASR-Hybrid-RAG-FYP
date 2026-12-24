#!/usr/bin/env python3
"""M9 router gate harness (ADR-0061 decisions 6 to 8 and 10, Amendments 1 to 4). Standalone: no imports from backend/.

    m9_router.py check   --lecture W                                  guard status and counts (no text, no ids)
    m9_router.py record-rewrites --lecture W --out rw.json            step 7: one rewrite per question, G5 settings
    m9_router.py run     --lecture W --arm R0|R1|R2 [--rewrites rw.json] --out run.json   via `insightex route-eval`
    m9_router.py gate    --lecture W [--lecture W2 ...] --runs-dir D [--rewrites-dir RD] [--out gate.json]

Lectures:
- **dev:** Day 4 (`sha256-de27cb67c2acbedebd0c2c7416932b8a`, questions in `gold_spans.json` with `shape`). Its gate
  output is a bug check and is marked "dev data: decides nothing" (decision 5).
- **test:** a folder `lectures/<id>/questions.json` (format `m9-questions-v1`). Refused until tag
  `m9-<id>-questions-frozen` exists **and** the working file is byte-identical to the file at that tag. `run` and
  `gate` on a test lecture are also refused until tag `m9-router-frozen` exists (every arm, not only R2: running the
  vector arms first would show the misses before the router is frozen, against the order of decision 10).
- **anything else is refused** (fresh, L2, held-out and `yt-B7TQYJLfYZQ` are not used in M9).

Rewrites are recorded once (`record-rewrites` refuses to overwrite) with ADR-0046's G5 settings (model warm, no
timeout) and replayed into R1 and R2, so the arms differ only in the router. An unusable recorded rewrite is stored
as null and replayed as the original-only fallback, as production would.

Nothing here prints a question, a rewrite, a label or an alias. `check` prints counts only. `gate` prints question
ids (for wins, losses and triggers) only after the router freeze (it refuses test lectures before it).

Gate rules (decision 7, pooled over every lecture given, never per lecture): with G = graph-shaped independent and
O = ordinary independent questions (twins never count), the router is adopted only if (1) wins - losses of R2 vs R1
on G >= +2, (2) on O >= -1, (3) R2 triggers on at most floor(0.2 x |O|) of O. Decision 8: R1 vs R0 on the Roman
member of each twin pair >= 0, and on the English independent questions >= -1. Hit rule, de-duplication and the
first-hit rank are `score.py`'s (ADR-0043).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import score

REPO = HERE.parents[1]
DAY4 = "sha256-de27cb67c2acbedebd0c2c7416932b8a"
DEV_LECTURES = {DAY4: HERE / "gold_spans.json"}
ROUTER_TAG = "m9-router-frozen"
RERANKER_TAG = "m9-reranker-frozen"  # decision 9: before the reranker arm runs on a test lecture
SHAPES = ("graph-shaped", "ordinary")
ENGLISH_SETS = ("en", "hard")  # score.py's English subset
QUESTION_SETS = (*ENGLISH_SETS, "roman")  # every valid `set` value (Day 4 uses all three; test lectures en/roman)
ARMS = ("R0", "R1", "R2", "RR")  # RR = R1 + the decision 9 reranker (arm B; arm A is R1)
RERANK_P95_LIMIT_MS = 1000.0  # decision 9 rule 3, fixed 2026-12-20 before any measurement (not a tunable)
TRIGGER_SHARE = 0.2  # decision 7 rule 3 (fixed by the ADR, not a tunable)
G_MINIMUM_POOLED = 20  # ADR-0061 Amendment 2 point 2: below this the test is stated as underpowered
REWRITE_PROMPT = REPO / "config" / "prompts" / "query_rewrite_v1.txt"
REWRITE_PROMPT_SHA256 = "edac0394acc27081d904a35c85ac163d5e1011c7e1414b3888d2c59cff32744e"  # ADR-0046
TIMEOUT_S = 2.0  # ADR-0046's production timeout: counted, never enforced (G5 settings)


class Refused(Exception):
    """A guard refused the lecture or the run. Messages never contain question text."""


# ---------- lectures and guards ----------

def questions_tag(lecture: str) -> str:
    return f"m9-{lecture}-questions-frozen"


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, check=False)


def tag_exists(repo: Path, tag: str) -> bool:
    return _git(repo, "rev-parse", "-q", "--verify", f"refs/tags/{tag}").returncode == 0


def file_at_tag(repo: Path, tag: str, path: Path) -> bytes | None:
    top = _git(repo, "rev-parse", "--show-toplevel")
    if top.returncode != 0:
        return None
    rel = path.resolve().relative_to(Path(top.stdout.decode().strip()).resolve()).as_posix()
    out = _git(repo, "show", f"{tag}:{rel}")
    return out.stdout if out.returncode == 0 else None


def lecture_kind(lecture: str, lectures_dir: Path) -> str:
    if lecture in DEV_LECTURES:
        return "dev"
    if (lectures_dir / lecture / "questions.json").is_file():
        return "test"
    raise Refused(f"{lecture}: not an M9 lecture (dev: Day 4; test: a folder under {lectures_dir.name}/)")


def guard(lecture: str, lectures_dir: Path, repo: Path, *, need_router_freeze: bool) -> tuple[str, Path]:
    """(kind, questions path) or Refused. Test lectures need their questions freeze, unchanged since the tag."""
    kind = lecture_kind(lecture, lectures_dir)
    if kind == "dev":
        return kind, DEV_LECTURES[lecture]
    path = lectures_dir / lecture / "questions.json"
    tag = questions_tag(lecture)
    if not tag_exists(repo, tag):
        raise Refused(f"{lecture}: tag {tag} does not exist; the questions are not frozen")
    if file_at_tag(repo, tag, path) != path.read_bytes():
        raise Refused(f"{lecture}: questions.json differs from the file at tag {tag}")
    if need_router_freeze and not tag_exists(repo, ROUTER_TAG):
        raise Refused(f"{lecture}: tag {ROUTER_TAG} does not exist; no arm runs on a test lecture before it")
    return kind, path


def load_questions(path: Path) -> list[dict]:
    """Day 4's list or an `m9-questions-v1` document, as dicts with id, question, set, shape, pair_of, spans."""
    data = json.loads(path.read_text(encoding="utf-8"))
    rows = data["questions"] if isinstance(data, dict) else data
    out = []
    for q in rows:
        if q.get("shape") not in SHAPES:
            raise Refused(f"{path.parent.name}: entry {q.get('id')} has no valid shape")
        out.append({"id": str(q["id"]), "question": q["question"], "set": q.get("set"), "shape": q["shape"],
                    "pair_of": q.get("pair_of"), "spans": q["spans"]})
    ids = [q["id"] for q in out]
    if len(set(ids)) != len(ids):
        raise Refused(f"{path.parent.name}: duplicate question ids")
    known = set(ids)
    if any(q["pair_of"] and q["pair_of"] not in known for q in out):
        raise Refused(f"{path.parent.name}: a twin's pair_of names no question")
    if any(q["set"] not in QUESTION_SETS for q in out):
        raise Refused(f"{path.parent.name}: an entry's set is not one of {', '.join(QUESTION_SETS)}")
    by_id = {q["id"]: q for q in out}
    for q in out:  # decision 8 rule 1 scores the Roman side of each pair: a pair needs exactly one
        if q["pair_of"] and (q["set"] == "roman") == (by_id[q["pair_of"]]["set"] == "roman"):
            raise Refused(f"{path.parent.name}: twin {q['id']} and its partner do not have exactly one Roman Urdu side")
    return out


def frozen_test_lectures(lectures_dir: Path, repo: Path) -> set[str]:
    """Every test lecture folder whose questions tag exists (decision 7 pools over all of them)."""
    return {d.name for d in lectures_dir.iterdir()
            if (d / "questions.json").is_file() and tag_exists(repo, questions_tag(d.name))}


def counts(questions: list[dict]) -> dict:
    ind = [q for q in questions if not q["pair_of"]]
    return {"questions": len(questions), "graph_shaped": sum(q["shape"] == "graph-shaped" for q in ind),
            "ordinary": sum(q["shape"] == "ordinary" for q in ind), "twins": len(questions) - len(ind)}


# ---------- check ----------

def cmd_check(args) -> int:
    try:
        kind, path = guard(args.lecture, Path(args.lectures_dir), Path(args.repo), need_router_freeze=False)
        c = counts(load_questions(path))
    except Refused as exc:
        print(f"refused: {exc}")
        return 2
    router = tag_exists(Path(args.repo), ROUTER_TAG)
    print(json.dumps({"lecture": args.lecture, "kind": kind, "questions_frozen": kind == "test" or None,
                      "router_frozen": router, **c}))
    return 0


# ---------- record-rewrites (decision 10 step 7) ----------

def pctl(values: list[float], q: float) -> float:
    s = sorted(values)
    return s[math.ceil(q * len(s)) - 1]  # nearest rank, as g5_rewrite.py


def record(questions: list[dict], call, prompt_sha: str, settings: dict) -> dict:
    """One rewrite call per question (after one warm-up call that is not recorded). `call(question)` is
    g5_rewrite.rewrite_call with the G5 settings bound."""
    import g5_rewrite

    call(g5_rewrite.WARM_UP)
    rows = []
    for q in questions:
        r = call(q["question"])
        rows.append({"id": q["id"], "rewrite": r["rewrite"] if r["usable"] else None, "usable": r["usable"],
                     "problems": r["problems"], "seconds": r["seconds"],
                     "over_timeout": r["seconds"] is None or r["seconds"] > TIMEOUT_S,
                     "done_reason": r.get("done_reason"), "eval_count": r.get("eval_count")})
    secs = [r["seconds"] for r in rows if r["seconds"] is not None]
    summary = {"prompt_sha256": prompt_sha, **settings, "questions": len(rows),
               "unusable": sum(not r["usable"] for r in rows),
               "over_2s_or_unusable": sum(r["over_timeout"] or not r["usable"] for r in rows),
               "rewrite_s": {"median": statistics.median(secs), "p95": pctl(secs, 0.95), "max": max(secs)}
               if secs else None}
    return {"summary": summary, "rewrites": rows}


def cmd_record(args) -> int:
    out = Path(args.out)
    try:
        if out.exists():
            raise Refused(f"{out} exists: rewrites are recorded once (decision 10 step 7)")
        _, path = guard(args.lecture, Path(args.lectures_dir), Path(args.repo), need_router_freeze=False)
        questions = load_questions(path)
        raw = Path(args.prompt).read_bytes()
        if hashlib.sha256(raw).hexdigest() != REWRITE_PROMPT_SHA256:
            raise Refused("the rewrite prompt does not have ADR-0046's sha256")
    except Refused as exc:
        print(f"refused: {exc}")
        return 2
    import g5_rewrite

    system = raw.decode("utf-8").rstrip("\n")
    settings = {"model": args.model, "num_ctx": args.num_ctx, "num_predict": args.num_predict, "seed": args.seed,
                "keep_alive": args.keep_alive}

    def call(question):
        return g5_rewrite.rewrite_call(args.ollama, args.model, system, question, args.num_ctx, args.num_predict,
                                       args.seed, args.keep_alive)

    doc = record(questions, call, REWRITE_PROMPT_SHA256, settings)
    doc["lecture"] = args.lecture
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(doc["summary"]))  # counts and timings only
    return 0


# ---------- run (one arm through production code) ----------

def cmd_run(args) -> int:
    try:
        kind, path = guard(args.lecture, Path(args.lectures_dir), Path(args.repo), need_router_freeze=True)
        if args.arm == "RR" and kind == "test" and not tag_exists(Path(args.repo), RERANKER_TAG):
            raise Refused(f"{args.lecture}: tag {RERANKER_TAG} does not exist; the reranker arm waits for it")
        questions = load_questions(path)
        if args.arm != "R0" and not args.rewrites:
            raise Refused("R1, R2 and RR need --rewrites (the recorded rewrites)")
        if args.rewrites:
            rw = json.loads(Path(args.rewrites).read_text(encoding="utf-8"))
            if rw.get("lecture") != args.lecture:
                raise Refused("the rewrites file belongs to another lecture")
    except Refused as exc:
        print(f"refused: {exc}")
        return 2
    with tempfile.TemporaryDirectory() as tmp:
        qfile = Path(tmp) / "questions.json"
        qfile.write_text(json.dumps([{"id": q["id"], "question": q["question"]} for q in questions],
                                    ensure_ascii=False), encoding="utf-8")
        cmd = [*args.cli.split(), "route-eval", args.lecture, "--arm", args.arm, "--questions", str(qfile),
               "--out", args.out]
        if args.rewrites and args.arm != "R0":
            cmd += ["--rewrites", args.rewrites]
        res = subprocess.run(cmd, capture_output=True, text=True, check=False, cwd=REPO)
    print(res.stdout.strip())
    if res.returncode != 0:
        print(res.stderr.strip(), file=sys.stderr)
    return res.returncode


# ---------- gate ----------

def _scores(run: dict, questions: list[dict]) -> dict[str, dict]:
    by_id = {r["id"]: r for r in run["results"]}
    missing = [q["id"] for q in questions if q["id"] not in by_id]
    if missing:
        raise Refused(f"{run.get('arm')} run lacks {len(missing)} questions")
    out = {}
    for q in questions:
        r = by_id[q["id"]]
        s = score.score_query(r["hits"], q["spans"])
        s["route"] = r.get("route", "vector")
        s["graph_ranking"] = r.get("graph_ranking", [])
        s["hit_windows"] = sorted(h["window_id"] for h in r["hits"] if score.is_hit(h, q["spans"]))
        out[q["id"]] = s
    return out


def net(a: dict[str, dict], b: dict[str, dict], ids: list[str]) -> dict:
    wins = [q for q in ids if b[q]["hit3"] and not a[q]["hit3"]]
    losses = [q for q in ids if a[q]["hit3"] and not b[q]["hit3"]]
    return {"n": len(ids), "wins": wins, "losses": losses, "net": len(wins) - len(losses)}


def summary(scores: dict[str, dict], ids: list[str]) -> dict:
    n = len(ids)
    return {"n": n, "recall_at_3": sum(scores[q]["hit3"] for q in ids) / n if n else None,
            "mrr": sum(scores[q]["rr"] for q in ids) / n if n else None}


def mean_first_rank(scores: dict[str, dict], ids: list[str]) -> dict:
    ranks = [scores[q]["first_rank"] for q in ids if scores[q]["first_rank"] is not None]
    return {"n": len(ids), "mean_first_hit_rank": statistics.mean(ranks) if ranks else None,
            "no_hit_at_any_rank": len(ids) - len(ranks)}


def fixability(r1: dict[str, dict], r2: dict[str, dict], ids: list[str], any_concept: set[int] | None) -> dict:
    """Decision 7 diagnostic 2 over the R1 misses among `ids`: reached / reachable by another node / unfixable."""
    out = {"reached": [], "reachable_by_another_node": [], "unfixable": []}
    for q in ids:
        if r1[q]["hit3"]:
            continue
        hits = set(r1[q]["hit_windows"])
        if hits & set(r2[q]["graph_ranking"]):
            out["reached"].append(q)
        elif any_concept is not None and hits & any_concept:
            out["reachable_by_another_node"].append(q)
        else:
            out["unfixable"].append(q)
    return out


def _load_run(runs_dir: Path, lecture: str, arm: str) -> dict | None:
    p = runs_dir / lecture / f"{arm}.json"
    if not p.is_file():
        return None
    doc = json.loads(p.read_text(encoding="utf-8"))
    if doc.get("lecture") != lecture or doc.get("arm") != arm:
        raise Refused(f"{p.name} under {lecture}: lecture or arm field does not match its path")
    return doc


def _roman_member(q: dict, by_id: dict[str, dict]) -> dict | None:
    """The Roman Urdu side of the twin pair `q` (a twin) belongs to."""
    partner = by_id[q["pair_of"]]
    if q["set"] == "roman":
        return q
    return partner if partner["set"] == "roman" else None


def evaluate(lectures: list[tuple[str, str, list[dict]]], runs: dict[str, dict[str, dict | None]],
             rewrites: dict[str, dict | None]) -> dict:
    """Pooled gate document. `lectures`: (id, kind, questions); `runs[lecture][arm]`; `rewrites[lecture]`."""
    pooled = {"G": [], "O": [], "twins": [], "roman": [], "english": []}
    scores: dict[str, dict[str, dict]] = {arm: {} for arm in ARMS}
    per_lecture, any_concept_by_q = {}, {}
    for lecture, _kind, questions in lectures:
        by_id = {q["id"]: q for q in questions}
        key = lambda q, lec=lecture: f"{lec}:{q}"
        sets = {
            "G": [q["id"] for q in questions if not q["pair_of"] and q["shape"] == "graph-shaped"],
            "O": [q["id"] for q in questions if not q["pair_of"] and q["shape"] == "ordinary"],
            "twins": [q["id"] for q in questions if q["pair_of"]],
            "roman": sorted({m["id"] for q in questions if q["pair_of"]
                             if (m := _roman_member(q, by_id)) is not None}),
            "english": [q["id"] for q in questions if not q["pair_of"] and q["set"] in ENGLISH_SETS],
        }
        lec_scores = {}
        index_keys = set()
        for arm in ARMS:
            run = runs[lecture].get(arm)
            if run is None:
                continue
            index_keys.add(run.get("index_key"))
            lec_scores[arm] = _scores(run, questions)
            for q, sc in lec_scores[arm].items():
                scores[arm][key(q)] = sc
        if len(index_keys) > 1:
            raise Refused(f"{lecture}: the arms ran on different indexes")
        r2 = runs[lecture].get("R2")
        any_concept = set(r2["graph"]["windows_with_any_concept"] or []) if r2 else None
        for q in questions:
            any_concept_by_q[key(q["id"])] = any_concept
        for name, ids in sets.items():
            pooled[name] += [key(q) for q in ids]
        per_lecture[lecture] = {
            "counts": {k: len(v) for k, v in sets.items()},
            "summary": {arm: {name: summary(sc, ids) for name, ids in sets.items()} for arm, sc in lec_scores.items()},
        }
        if "R1" in lec_scores and "R2" in lec_scores:
            per_lecture[lecture]["router"] = {n: net(lec_scores["R1"], lec_scores["R2"], sets[n])["net"]
                                              for n in ("G", "O")}
            per_lecture[lecture]["triggers"] = {n: sum(lec_scores["R2"][q]["route"] == "merge" for q in sets[n])
                                                for n in ("G", "O", "twins")}
    have = {arm: all(runs[lec].get(arm) is not None for lec, _, _ in lectures) for arm in ARMS}
    doc: dict = {"lectures": [lec for lec, _, _ in lectures],
                 "dev_only": all(kind == "dev" for _, kind, _ in lectures),
                 "counts": {k: len(v) for k, v in pooled.items()}, "per_lecture": per_lecture,
                 "summary": {arm: {n: summary(scores[arm], ids) for n, ids in pooled.items()}
                             for arm in ARMS if have[arm]}}
    if have["R1"] and have["R2"]:
        r1, r2 = scores["R1"], scores["R2"]
        g, o = net(r1, r2, pooled["G"]), net(r1, r2, pooled["O"])
        trig = {n: [q for q in pooled[n] if r2[q]["route"] == "merge"] for n in ("G", "O", "twins")}
        limit = math.floor(TRIGGER_SHARE * len(pooled["O"]))
        rules = {"1_benefit_G_net_ge_2": g["net"] >= 2, "2_no_harm_O_net_ge_minus_1": o["net"] >= -1,
                 "3_triggers_on_O_le_limit": len(trig["O"]) <= limit}
        doc["router_gate"] = {
            "G": g, "O": o, "triggers": trig, "trigger_limit_O": limit,
            "trigger_rate": {n: len(trig[n]) / len(pooled[n]) if pooled[n] else None for n in trig},
            "rules": rules, "adopt": all(rules.values()),
            "triggered_outcomes": {q: ("win" if r2[q]["hit3"] and not r1[q]["hit3"] else
                                       "loss" if r1[q]["hit3"] and not r2[q]["hit3"] else "tie")
                                   for n in ("G", "O") for q in trig[n]},
            "diagnostics": {
                "first_hit_rank_triggered": {n: {"R1": mean_first_rank(r1, trig[n]), "R2": mean_first_rank(r2, trig[n])}
                                             for n in ("G", "O")},
                "fixability_of_R1_misses": {
                    n: _fix_pooled(r1, r2, pooled[n], any_concept_by_q) for n in ("G", "O")},
            },
        }
        doc["underpowered"] = len(pooled["G"]) < G_MINIMUM_POOLED or len(lectures) == 1
    if have["R0"] and have["R1"]:
        r0, r1 = scores["R0"], scores["R1"]
        roman, english = net(r0, r1, pooled["roman"]), net(r0, r1, pooled["english"])
        rules = {"1_roman_twins_net_ge_0": roman["net"] >= 0, "2_english_net_ge_minus_1": english["net"] >= -1}
        doc["adr0046_confirmation"] = {"roman": roman, "english": english, "rules": rules, "confirmed": all(rules.values()),
                                       "g4_pairs_R1": _g4_pairs(lectures, r1)}
    if have["R1"] and have["RR"]:
        doc["reranker_gate"] = _reranker_gate(lectures, runs, scores, pooled)
    lat = [rw["summary"] for rw in rewrites.values() if rw]
    if lat:
        secs = [r["seconds"] for rw in rewrites.values() if rw for r in rw["rewrites"] if r["seconds"] is not None]
        doc["rewrite_latency"] = {"calls": sum(s["questions"] for s in lat),
                                  "median_s": statistics.median(secs) if secs else None,
                                  "p95_s": pctl(secs, 0.95) if secs else None,
                                  "over_2s_or_unusable": sum(s["over_2s_or_unusable"] for s in lat)}
    return doc


def _reranker_gate(lectures, runs, scores, pooled) -> dict:
    """Decision 9, pooled: B = RR against A = R1 (the decision 7 config; the router is off)."""
    a, b = scores["R1"], scores["RR"]
    both = net(a, b, pooled["G"] + pooled["O"])
    g, o, twins = net(a, b, pooled["G"]), net(a, b, pooled["O"]), net(a, b, pooled["twins"])
    ms, errors, info = [], [], {}
    for lecture, _, _ in lectures:
        run = runs[lecture]["RR"]
        info[lecture] = run.get("reranker")
        for r in run["results"]:  # every test question, twins included (rule 3)
            if r.get("rerank_error") is not None:
                errors.append(f"{lecture}:{r['id']}")
            elif r.get("rerank_ms") is not None:
                ms.append(r["rerank_ms"])
    p95 = pctl(ms, 0.95) if ms else None
    rules = {"1_G_and_O_net_ge_2": both["net"] >= 2, "2a_G_net_ge_minus_1": g["net"] >= -1,
             "2b_O_net_ge_minus_1": o["net"] >= -1,
             "3_p95_added_ms_le_1000": p95 is not None and p95 <= RERANK_P95_LIMIT_MS,
             "4_zero_errors": not errors}
    return {"G_and_O": both, "G": g, "O": o, "twins": twins, "errors": errors,
            "added_ms": {"n": len(ms), "median": statistics.median(ms) if ms else None, "p95": p95,
                         "max": max(ms) if ms else None},
            "reranker": info, "rules": rules, "adopt": all(rules.values())}


def _fix_pooled(r1, r2, ids, any_concept_by_q) -> dict:
    out = {"reached": [], "reachable_by_another_node": [], "unfixable": []}
    for q in ids:
        for k, v in fixability(r1, r2, [q], any_concept_by_q[q]).items():
            out[k] += v
    return out


def _g4_pairs(lectures, r1) -> dict:
    """Each Roman member against its English partner under R1 (G4 style): Roman wins and losses."""
    wins, losses, n = [], [], 0
    for lecture, _, questions in lectures:
        by_id = {q["id"]: q for q in questions}
        for q in questions:
            if not q["pair_of"]:
                continue
            roman = _roman_member(q, by_id)
            if roman is None:
                continue
            english = by_id[q["pair_of"]] if roman is q else q
            n += 1
            ro, en = r1[f"{lecture}:{roman['id']}"], r1[f"{lecture}:{english['id']}"]
            if ro["hit3"] and not en["hit3"]:
                wins.append(f"{lecture}:{roman['id']}")
            if en["hit3"] and not ro["hit3"]:
                losses.append(f"{lecture}:{roman['id']}")
    return {"pairs": n, "roman_wins": wins, "roman_losses": losses, "net": len(wins) - len(losses)}


def _print_gate(doc: dict) -> None:
    head = "DEV DATA (Day 4): a bug check, decides nothing" if doc["dev_only"] else "TEST LECTURES, pooled"
    print(f"{head}: {', '.join(doc['lectures'])}  counts {doc['counts']}")
    for arm, sets in doc["summary"].items():
        print(f"  {arm}: " + "  ".join(f"{n} R@3={score.fmt(s['recall_at_3'])} MRR={score.fmt(s['mrr'])}"
                                       for n, s in sets.items()))
    g = doc.get("router_gate")
    if g:
        print(f"router: G net {g['G']['net']:+d} (wins {g['G']['wins']}, losses {g['G']['losses']}); "
              f"O net {g['O']['net']:+d}; triggers on O {len(g['triggers']['O'])} (limit {g['trigger_limit_O']})")
        print(f"  rules {g['rules']}")
        if doc["dev_only"]:
            print("  dev data: no adoption decision")
        else:
            print(f"  -> {'router ADOPTED (retrieval.router_enabled true)' if g['adopt'] else 'router NOT adopted: router simplified, off by default (ADR-0061)'}")
        if doc.get("underpowered") and not doc["dev_only"]:
            print("  The test is underpowered: router-off is the expected outcome, and a failure of rule 1 is not "
                  "evidence against concept-name routing, only a failure to show a benefit at this size.")
    rg = doc.get("reranker_gate")
    if rg:
        print(f"reranker: G+O net {rg['G_and_O']['net']:+d} (wins {rg['G_and_O']['wins']}, losses "
              f"{rg['G_and_O']['losses']}); G {rg['G']['net']:+d}; O {rg['O']['net']:+d}; twins {rg['twins']['net']:+d}; "
              f"added ms median {rg['added_ms']['median']} p95 {rg['added_ms']['p95']}; errors {len(rg['errors'])}")
        print(f"  rules {rg['rules']}")
        if doc["dev_only"]:
            print("  dev data: no adoption decision")
        else:
            print(f"  -> {'reranker ADOPTED' if rg['adopt'] else 'reranker NOT adopted'}")
    c = doc.get("adr0046_confirmation")
    if c:
        print(f"ADR-0046: Roman net {c['roman']['net']:+d}, English net {c['english']['net']:+d} -> "
              f"{'confirmed' if c['confirmed'] else 'not confirmed on the M9 lectures'}")
    if doc.get("rewrite_latency"):
        print(f"rewrites: {doc['rewrite_latency']}")


def cmd_gate(args) -> int:
    lectures_dir, repo, runs_dir = Path(args.lectures_dir), Path(args.repo), Path(args.runs_dir)
    try:
        if len(set(args.lecture)) != len(args.lecture):
            raise Refused("a lecture is given twice")
        loaded, runs, rewrites = [], {}, {}
        for lec in args.lecture:
            kind, path = guard(lec, lectures_dir, repo, need_router_freeze=True)
            loaded.append((lec, kind, load_questions(path)))
            runs[lec] = {arm: _load_run(runs_dir, lec, arm) for arm in ARMS}
            if runs[lec]["RR"] is not None and kind == "test" and not tag_exists(repo, RERANKER_TAG):
                raise Refused(f"{lec}: a reranker run exists but tag {RERANKER_TAG} does not")
            rp = Path(args.rewrites_dir) / f"{lec}.json" if args.rewrites_dir else None
            rewrites[lec] = json.loads(rp.read_text(encoding="utf-8")) if rp and rp.is_file() else None
        if len({k for _, k, _ in loaded}) > 1:
            raise Refused("dev and test lectures are never pooled")
        if loaded[0][1] == "test":
            frozen = frozen_test_lectures(lectures_dir, repo)
            if set(args.lecture) != frozen:
                raise Refused(f"the gate pools every frozen test lecture ({len(frozen)} frozen, "
                              f"{len(args.lecture)} given; missing {sorted(frozen - set(args.lecture))})")
        doc = evaluate(loaded, runs, rewrites)
    except Refused as exc:
        print(f"refused: {exc}")
        return 2
    _print_gate(doc)
    if args.out:
        Path(args.out).write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--lectures-dir", default=str(HERE / "lectures"))
    p.add_argument("--repo", default=str(REPO), help="git repository holding the freeze tags")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("--lecture", required=True)
    c.set_defaults(func=cmd_check)
    r = sub.add_parser("record-rewrites")
    r.add_argument("--lecture", required=True)
    r.add_argument("--out", required=True)
    r.add_argument("--prompt", default=str(REWRITE_PROMPT))
    r.add_argument("--ollama", default="http://127.0.0.1:11434")
    r.add_argument("--model", default="qwen3.5:latest")
    r.add_argument("--num-ctx", type=int, default=8192)
    r.add_argument("--num-predict", type=int, default=64)
    r.add_argument("--seed", type=int, default=42)
    r.add_argument("--keep-alive", default="10m")
    r.set_defaults(func=cmd_record)
    u = sub.add_parser("run")
    u.add_argument("--lecture", required=True)
    u.add_argument("--arm", required=True, choices=ARMS)
    u.add_argument("--rewrites")
    u.add_argument("--out", required=True)
    u.add_argument("--cli", default="bash scripts/run_in_env.sh python -m insightex.cli")
    u.set_defaults(func=cmd_run)
    g = sub.add_parser("gate")
    g.add_argument("--lecture", required=True, action="append")
    g.add_argument("--runs-dir", required=True, help="<runs-dir>/<lecture>/R0.json, R1.json, R2.json")
    g.add_argument("--rewrites-dir", help="<rewrites-dir>/<lecture>.json from record-rewrites (latency report)")
    g.add_argument("--out")
    g.set_defaults(func=cmd_gate)
    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
