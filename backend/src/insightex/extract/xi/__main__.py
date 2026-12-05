"""`python -m insightex.extract.xi` - extraction-improvement experiments (ADR-0060, Proposed).

  smoke    --provider gemini|ollama [--lecture ID --windows I ...]
           The ADR-0049 synthetic windows plus a few NON-gold windows of a lecture, through the E1 arm (gemini) or the
           E2 arm with the draft prompt v5 (ollama). Prints and writes validity counts only, never model text or
           scores. Refuses any gold window.
  run      --arm NAME --lecture ID
           A scored run over the lecture's gold windows (its label_concepts sample.json). Refused while
           `adr_accepted` is false, and refused for a draft prompt v5.
  estimate Calls and tokens of the full E1 run, from the baseline runs' recorded prompt and output counts and the
           smoke test's Gemini usage.

The shell output is counts only (M7 blinding convention): labels and model output stay in the run files.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path
from typing import Any

from insightex.core.config import Settings, load_settings, repo_root
from insightex.extract import harness as h
from insightex.extract.calls import OllamaModelClient, WindowText
from insightex.extract.xi.config import XiArm, XiConfig, load_xi_config
from insightex.extract.xi.runner import (
    XiError,
    load_arm_prompts,
    make_context,
    run_xi_arm,
    validity_summary,
    write_xi_evidence,
)

SYNTHETIC_CASE = "docs/evidence/m7/session3/keepalive/adr0049_case.json"
SYNTHETIC_LECTURE = "synthetic-adr0049"
SMOKE_ARM = {"gemini": "E1-gemini", "ollama": "E2-v5"}
DAY4 = "sha256-de27cb67c2acbedebd0c2c7416932b8a"
GOLD_LECTURES = {DAY4: "gold_v2_1.json", "yt-5vqk6HnITko": "gold.json", "yt-YyXP7yCfOIU": "gold.json"}


def client_for(settings: Settings, cfg: XiConfig, arm: XiArm) -> h.ModelClient:
    if arm.provider == "gemini":
        from insightex.extract.xi.gemini import GeminiModelClient
        return GeminiModelClient(settings, cfg.gemini, cfg.usage_log(settings))
    return OllamaModelClient(settings)


def gold_windows(lecture_id: str) -> set[int]:
    labels = h.repo_labels_dir() / lecture_id
    out: set[int] = set()
    for name in ("sample.json", GOLD_LECTURES.get(lecture_id, "gold.json")):
        p = labels / name
        if p.is_file():
            out |= {int(w.get("window_index", (w.get("window") or {}).get("window_index")))
                    for w in json.loads(p.read_text(encoding="utf-8"))["windows"]}
    return out


def synthetic_windows(day4: list[WindowText] | None) -> list[WindowText]:
    case = json.loads((repo_root() / SYNTHETIC_CASE).read_text(encoding="utf-8"))
    seen: dict[int, str] = {}
    for c in case["cases"]:
        for w in json.loads(c["body"]["messages"][1]["content"])["windows"]:
            seen.setdefault(int(w["window_index"]), w["text"])
    if day4 and set(seen.values()) & {w.text for w in day4}:
        raise XiError("the synthetic case contains lecture text; refusing")
    return [WindowText(i, 30.0 * i, 30.0 * i + 30.0, t) for i, t in sorted(seen.items())]


def _stamp() -> str:
    return dt.datetime.now(dt.UTC).strftime("%Y%m%dT%H%M%SZ")


def cmd_smoke(settings: Settings, cfg: XiConfig, args: argparse.Namespace) -> int:
    from insightex.extract.cli import lecture_windows

    arm = cfg.arm(SMOKE_ARM[args.provider])
    if args.model:  # smoke only: e.g. another Gemini model when the configured one is unavailable; recorded
        if arm.provider != "gemini":
            raise XiError("--model is only for the gemini smoke test")
        arm = arm.model_copy(update={"model": args.model})
        cfg = cfg.model_copy(update={"gemini": cfg.gemini.model_copy(update={"model": args.model})})
    prompts, frozen = load_arm_prompts(settings, cfg, arm, allow_draft=True)
    gold = gold_windows(args.lecture)
    bad = sorted(set(args.windows) & gold)
    if bad:
        raise XiError(f"window(s) {bad} are gold windows of {args.lecture}; the smoke test uses non-gold windows only")
    lecture = lecture_windows(settings, args.lecture, None)
    runs = [(SYNTHETIC_LECTURE, synthetic_windows(lecture), None), (args.lecture, lecture, sorted(args.windows))]
    raw_root = cfg.cache_dir(settings) / "smoke" / f"{_stamp()}-{arm.name}"  # raw evidence stays out of the repo
    summary: dict[str, Any] = {"at": _stamp(), "arm": arm.model_dump(by_alias=True), "prompt_frozen": frozen,
                               "model_override": args.model,
                               "prompt_sha256": prompts.extraction.sha256, "parts": []}
    for lecture_id, windows, targets in runs:
        targets = targets or [w.window_index for w in windows]
        ctx = make_context(settings, cfg, arm, client_for(settings, cfg, arm))
        doc, run, doc_v2 = run_xi_arm(ctx, cfg, arm, prompts, frozen, lecture_id, windows, targets)
        write_xi_evidence(raw_root / lecture_id, doc, run, ctx.calls_log, doc_v2)
        part = {"lecture": lecture_id, "targets": targets, "model_digest": run["model_digest"],
                "server_version": run["ollama_version"], "self_test": _self_test_brief(run["truncate_self_test"]),
                "validity": validity_summary(run),
                "max_prompt_eval_count": run["cost"]["max_prompt_eval_count"], "wall_s": round(run["cost"]["wall_s"], 1),
                "vram": run["cost"]["vram"],
                "model_versions": sorted({c["metrics"].get("model_version") for c in run["calls"]
                                          if c["metrics"] and c["metrics"].get("model_version")})}
        summary["parts"].append(part)
    summary["raw_evidence_dir"] = str(raw_root)
    out = Path(args.out) if args.out else cfg.evidence_dir() / "session1" / "smoke" / f"{arm.name}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"written": str(out), "parts": [{k: p[k] for k in ("lecture", "targets", "validity")}
                                                     for p in summary["parts"]]}, indent=1))
    return 0


def _self_test_brief(st: dict | None) -> Any:
    if not st:
        return None
    return {k: st[k] for k in ("refused", "prompt_tokens", "skipped") if k in st}


def cmd_run(settings: Settings, cfg: XiConfig, args: argparse.Namespace) -> int:
    from insightex.extract.cli import lecture_windows

    if not cfg.adr_accepted:
        raise XiError("ADR-0060 is not accepted (config/xi_experiments.yaml adr_accepted: false): no scored run")
    arm = cfg.arm(args.arm)
    prompts, frozen = load_arm_prompts(settings, cfg, arm, allow_draft=False)
    windows = lecture_windows(settings, args.lecture, None)
    grid = {w.window_index: w for w in windows}
    targets = h.load_targets(h.repo_labels_dir() / args.lecture / "sample.json", grid)
    ctx = make_context(settings, cfg, arm, client_for(settings, cfg, arm), fresh=args.fresh)
    doc, run, doc_v2 = run_xi_arm(ctx, cfg, arm, prompts, frozen, args.lecture, windows, targets)
    out = cfg.evidence_dir() / args.lecture / arm.experiment / arm.name
    write_xi_evidence(out, doc, run, ctx.calls_log, doc_v2)
    print(json.dumps({"written": str(out), "validity": validity_summary(run)}, indent=1))
    return 0


def cmd_estimate(settings: Settings, cfg: XiConfig, args: argparse.Namespace) -> int:
    """Gemma's recorded prompt/output token counts on the three baseline runs (one call per window, no retries),
    scaled by the smoke test's measured Gemini/Gemma prompt ratio when available, plus Gemini thought tokens."""
    ev = repo_root() / "docs" / "evidence" / "m7"
    runs = {DAY4: ev / DAY4 / "C1" / "C1-gemma4-e4b" / "run.json",
            "yt-5vqk6HnITko": ev / "yt-5vqk6HnITko" / "heldout" / "final" / "run.json"}
    per = {}
    for lec, p in runs.items():
        calls = [c for c in json.loads(p.read_text(encoding="utf-8"))["calls"] if c["kind"] == "extract"]
        per[lec] = {"calls": len(calls), "prompt": sum(c["metrics"]["prompt_eval_count"] for c in calls),
                    "output": sum(c["metrics"]["eval_count"] for c in calls)}
    fresh = json.loads((ev / "fresh_lecture" / "baseline" / "extract.json").read_text(encoding="utf-8"))
    per["yt-YyXP7yCfOIU"] = _fresh_tokens(fresh)
    known = [v for v in per.values() if v["prompt"] is not None]
    n_known = sum(v["calls"] for v in known)
    mean_p = sum(v["prompt"] for v in known) / n_known
    mean_o = sum(v["output"] for v in known) / n_known
    windows = sum(v["calls"] for v in per.values())
    est: dict[str, Any] = {"windows": windows, "first_attempt_calls": windows,
                           "gemma_prompt_tokens_per_call": round(mean_p), "gemma_output_tokens_per_call": round(mean_o)}
    usage = _smoke_usage(cfg.usage_log(settings))
    if usage:  # measured Gemini per-call means (smoke test) replace Gemma's counts
        est["gemini_smoke"] = usage
        p_call, o_call, t_call = usage["prompt_per_call"], usage["output_per_call"], usage["thoughts_per_call"]
    else:
        p_call, o_call, t_call = mean_p, mean_o, None
    est["gemini_tokens"] = {"prompt": round(p_call * windows), "visible_output": round(o_call * windows),
                            "thoughts": None if t_call is None else round(t_call * windows)}
    print(json.dumps({"gemma_baseline_tokens": per, "e1_estimate": est}, indent=1))
    return 0


def _fresh_tokens(extract_json: dict) -> dict[str, Any]:
    """The stage's extract.json has no per-call token counts: only the number of calls is known."""
    return {"calls": len(extract_json.get("windows", [])), "prompt": None, "output": None,
            "note": "no per-call counts in the stage's extract.json; estimated from the other two lectures' mean"}


def _smoke_usage(log: Path) -> dict[str, Any] | None:
    """Per-call means of the successful Gemini calls in the usage log (the smoke test's calls)."""
    if not log.is_file():
        return None
    ok = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines() if line.strip()]
    ok = [x for x in ok if x.get("status") == 200]
    if not ok:
        return None
    n = len(ok)
    return {"calls": n, "prompt_per_call": sum(x["prompt_tokens"] or 0 for x in ok) / n,
            "output_per_call": sum(x["output_tokens"] or 0 for x in ok) / n,
            "thoughts_per_call": sum(x["thought_tokens"] or 0 for x in ok) / n}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m insightex.extract.xi", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("smoke")
    s.add_argument("--provider", choices=sorted(SMOKE_ARM), required=True)
    s.add_argument("--lecture", default=DAY4)
    s.add_argument("--windows", type=int, nargs="+", default=[0, 5])
    s.add_argument("--model", help="gemini smoke only: model code other than gemini.model (recorded)")
    s.add_argument("--out")
    r = sub.add_parser("run")
    r.add_argument("--arm", required=True)
    r.add_argument("--lecture", required=True, choices=sorted(GOLD_LECTURES))
    r.add_argument("--fresh", action="store_true")
    sub.add_parser("estimate")
    args = p.parse_args(argv)
    settings, cfg = load_settings(), load_xi_config()
    try:
        return {"smoke": cmd_smoke, "run": cmd_run, "estimate": cmd_estimate}[args.cmd](settings, cfg, args)
    except (XiError, h.HarnessError, RuntimeError) as e:  # RuntimeError: GeminiError (auth, bad request, retries used up)
        print(f"error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
