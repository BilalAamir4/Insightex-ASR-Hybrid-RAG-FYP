"""ADR-0060 decision 6: identity check of the three baseline A runs against the requests the xi runner's A-baseline arm
builds today. Prints and writes counts and hashes only (no labels, no model text).

- Day 4 (C1 Gemma run, harness 7) and held-out (final, harness 8): every recorded first-attempt call's cache key is
  recomputed from today's request (prompt v2, `extraction_messages`, `extraction_format`, `call_options` with the
  harness keep_alive, the run's model and digest) under the run's own harness version, and compared with the key in
  calls.jsonl. Equal keys mean byte-identical request bodies.
- Fresh (production stage v2, no request record): (1) today's stage key for the workspace equals the run's key
  1087b3195fc94410 (it chains the fingerprint and the index key, so prompt, model, digest, options and windows are
  unchanged); (2) per window, the stage's attempt-1 request (`stage.window_request`) equals the xi request, and the
  stage's keep_alive equals the harness's; (3) no request-building file changed since the run's commit.
  ADR-0054's byte-identical request test (stage bodies == harness bodies) is run separately with pytest.

Run: bash scripts/run_in_env.sh python docs/evidence/xi/session1/scripts/baseline_identity.py
"""

from __future__ import annotations

import hashlib
import json
import subprocess

from insightex.core.config import load_settings, repo_root
from insightex.extract import harness as h
from insightex.extract import stage as st
from insightex.extract.calls import call_options, extraction_num_predict
from insightex.extract.cli import lecture_windows
from insightex.extract.prompts import extraction_format, extraction_messages, load_frozen
from insightex.jobs.workspace import Workspaces

ROOT = repo_root()
EV = ROOT / "docs" / "evidence" / "m7"
HARNESS_RUNS = {
    "sha256-de27cb67c2acbedebd0c2c7416932b8a": EV / "sha256-de27cb67c2acbedebd0c2c7416932b8a" / "C1" / "C1-gemma4-e4b",
    "yt-5vqk6HnITko": EV / "yt-5vqk6HnITko" / "heldout" / "final",
}
FRESH = "yt-YyXP7yCfOIU"
FRESH_KEY = "1087b3195fc94410"
FRESH_RUN_COMMIT = "9776ba8"  # the commit that recorded the fresh baseline run (29 Nov 2026)
REQUEST_FILES = ["backend/src/insightex/extract/calls.py", "backend/src/insightex/extract/prompts.py",
                 "backend/src/insightex/extract/stage.py", "backend/src/insightex/extract/extraction_schema.py",
                 "backend/src/insightex/extract/extraction.schema.json", "backend/src/insightex/llm/ollama_client.py",
                 "config/prompts/m7_extraction_v2.txt", "config/default.yaml"]


def key(harness_version: int, request: dict, attempt: int = 1) -> str:
    return hashlib.sha256(h.canonical({"kind": "extract", "harness_version": harness_version, "request": request,
                                       "attempt": attempt}).encode("utf-8")).hexdigest()


def main() -> int:
    s = load_settings()
    prompt = load_frozen(s.extract.prompt_file, s.extract.prompt_sha256, "extraction prompt")
    options = call_options(s, extraction_num_predict(s, 1), s.extract.keep_alive)
    out: dict = {"what": "ADR-0060 decision 6 baseline identity check", "prompt_sha256": prompt.sha256,
                 "lectures": {}}
    for lec, d in HARNESS_RUNS.items():
        run = json.loads((d / "run.json").read_text(encoding="utf-8"))
        grid = {w.window_index: w for w in lecture_windows(s, lec, None)}
        calls = [json.loads(x) for x in (d / "calls.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
        first = [c for c in calls if c["kind"] == "extract" and c["attempt"] == 1]
        equal, differ = 0, []
        for c in first:
            (t,) = c["targets"]
            request = {"model": run["arm"]["model"], "model_digest": run["model_digest"],
                       "messages": extraction_messages(prompt, None, [(t, grid[t].text)], []),
                       "format": extraction_format([t]), "options": options}
            if key(run["harness_version"], request) == c["key"]:
                equal += 1
            else:
                differ.append(t)
        out["lectures"][lec] = {"run": str(d.relative_to(ROOT)), "harness_version": run["harness_version"],
                                "targets": len(run["targets"]), "first_attempt_calls": len(first),
                                "keys_equal": equal, "keys_differ": differ,
                                "passed": equal == len(run["targets"]) == len(first) and not differ}
    ws = Workspaces(s.jobs.workspaces_dir)
    manifest = ws.read_manifest(FRESH)
    today_key = st.current_key(manifest, s)
    windows = lecture_windows(s, FRESH, None)
    same_req = sum(1 for w in windows
                   if st.window_request(s, prompt, w)[:2] == (extraction_messages(prompt, None, [(w.window_index, w.text)], []),
                                                              extraction_format([w.window_index])))
    changed = subprocess.run(["git", "diff", "--name-only", FRESH_RUN_COMMIT, "HEAD", "--", *REQUEST_FILES],
                             cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()
    out["lectures"][FRESH] = {
        "run": "docs/evidence/m7/fresh_lecture/baseline/armA (production stage v2)",
        "recorded_key": FRESH_KEY, "today_key": today_key, "key_equal": today_key == FRESH_KEY,
        "windows": len(windows), "stage_request_equals_xi_request": same_req,
        "stage_keep_alive": s.extract.stage.keep_alive, "harness_keep_alive": s.extract.keep_alive,
        "request_files_changed_since_run_commit": changed,
        "passed": today_key == FRESH_KEY and same_req == len(windows) == 48
        and s.extract.stage.keep_alive == s.extract.keep_alive and not changed,
    }
    out["passed"] = all(v["passed"] for v in out["lectures"].values())
    dest = ROOT / "docs" / "evidence" / "xi" / "session1" / "baseline_identity.json"
    dest.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=1))
    return 0 if out["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
