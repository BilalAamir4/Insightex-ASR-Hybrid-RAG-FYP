#!/usr/bin/env python3
"""m8_verify: checks of the production `graph` stage (ADR-0059 decision 10) on the Day 4 dev lecture only.

Standalone: runs the `insightex` CLI and `tools/cluster_concepts` as subprocesses and reads published files. It
imports nothing from `backend/` and never writes into a workspace. It refuses to start:
- on any lecture but Day 4 (`sha256-de27cb67c2acbedebd0c2c7416932b8a`): the held-out lecture is never used, the fresh
  lecture and L2 are scored only through `tools/cluster_concepts`;
- until the tag `m8-canonicaliser-frozen` exists (no graph exists before the freeze; ADR-0059 decision 5).

Checks (each prints `[ok]` or `[FAIL]`, counts and hashes only, never a label):
1. freeze: the tag exists; `graph.frozen_config_sha256` in config/default.yaml equals `insightex graph-eval
   config-hash`;
2. published graph: the manifest has a `graph` entry whose outputs exist; graph.json's config hash equals the frozen
   one; its extraction sha256 and key equal the published extraction's;
3. decision 10 checks: `tools/cluster_concepts check-graph` with the lecture's windows.json passes;
4. relation switch off: no `model_relation` edge and `model_relations_used` 0 (when the config switch is off);
5. GPU lease free (`insightex gpu status`).
6. optional, `--readd FILE`: `insightex ingest-file FILE` again; the graph stage key and graph.json bytes are
   unchanged (a cache hit).

Results: `docs/evidence/m8/m8_verify_<UTC stamp>.json` (counts, hashes, statuses only).
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[2]
WRAPPER = REPO / "scripts" / "run_in_env.sh"
DAY4 = "sha256-de27cb67c2acbedebd0c2c7416932b8a"
HELD_OUT = "yt-5vqk6HnITko"
FREEZE_TAG = "m8-canonicaliser-frozen"
GRAPH_JSON, GRAPH_RUN_JSON = "graph.json", "graph_run.json"


class Refused(Exception):
    pass


Runner = Callable[[list[str]], subprocess.CompletedProcess]


def default_runner(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, check=False)


@dataclass
class Env:
    repo: Path
    workspaces: Path
    run: Runner = default_runner
    results: list[dict[str, Any]] = field(default_factory=list)

    def cli(self, *args: str) -> subprocess.CompletedProcess:
        return self.run(["bash", str(self.repo / "scripts" / "run_in_env.sh"), "python", "-m", "insightex.cli", *args])

    def record(self, name: str, ok: bool, detail: str, **data: Any) -> bool:
        self.results.append({"check": name, "ok": ok, "detail": detail, **data})
        print(f"[{'ok' if ok else 'FAIL'}]{'   ' if ok else ' '}{name}: {detail}")
        return ok


def refuse_lecture(lecture: str) -> None:
    if lecture == HELD_OUT:
        raise Refused("the held-out lecture is never used")
    if lecture != DAY4:
        raise Refused("m8_verify runs on the Day 4 dev lecture only")


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def config_value(repo: Path, name: str) -> str | None:
    """A scalar under `graph:` in config/default.yaml (stdlib only: one `name: value` line)."""
    text = (repo / "config" / "default.yaml").read_text(encoding="utf-8")
    block = text[text.index("\ngraph:"):]
    m = re.search(rf"^\s+{re.escape(name)}:\s*(\S+)", block, re.MULTILINE)
    if m is None:
        return None
    return None if m.group(1) == "null" else m.group(1)


def stage_dir(env: Env, lecture: str, stage: str) -> Path | None:
    manifest = json.loads((env.workspaces / lecture / "manifest.json").read_text(encoding="utf-8"))
    entry = (manifest.get("stages") or {}).get(stage) or {}
    if not entry.get("key"):
        return None
    return env.workspaces / lecture / "stages" / stage / entry["key"]


def check_freeze(env: Env) -> str | None:
    tag = env.run(["git", "-C", str(env.repo), "tag", "--list", FREEZE_TAG])
    if tag.stdout.strip() != FREEZE_TAG:
        raise Refused(f"tag {FREEZE_TAG} does not exist: freeze the canonicaliser first (ADR-0059 decision 5)")
    frozen = config_value(env.repo, "frozen_config_sha256")
    out = env.cli("graph-eval", "config-hash")
    current = out.stdout.strip()
    env.record("freeze", frozen is not None and frozen == current,
               f"tag {FREEZE_TAG}; frozen {str(frozen)[:12]}, config {current[:12]}", frozen=frozen, config=current)
    return frozen


def check_published(env: Env, lecture: str, frozen: str | None) -> Path | None:
    g = stage_dir(env, lecture, "graph")
    if g is None or not (g / GRAPH_JSON).is_file() or not (g / GRAPH_RUN_JSON).is_file():
        env.record("published graph", False, "no published graph stage")
        return None
    doc = json.loads((g / GRAPH_JSON).read_text(encoding="utf-8"))
    ext = stage_dir(env, lecture, "extract")
    ext_sha = sha256_file(ext / "extraction.json") if ext else None
    ok = (doc["canonicaliser"]["config_sha256"] == frozen and doc["extraction"]["sha256"] == ext_sha
          and ext is not None and doc["extraction"]["key"] == ext.name)
    st = doc["stats"]
    env.record("published graph", ok,
               f"key {g.name}, arm {doc['canonicaliser']['arm']}, items {st['items']}, concepts {st['nodes']}, "
               f"mention edges {st['mention_edges']}, failed extraction windows {st['failed_extraction_windows']}",
               graph_key=g.name, graph_sha256=sha256_file(g / GRAPH_JSON), stats=st,
               extraction_sha256=ext_sha)
    return g


def check_schema(env: Env, lecture: str, g: Path) -> bool:
    windows = stage_dir(env, lecture, "index")
    cmd = [sys.executable, str(env.repo / "tools" / "cluster_concepts" / "cluster_concepts.py"), "check-graph",
           "--graph", str(g / GRAPH_JSON)]
    if windows is not None:
        cmd += ["--windows", str(windows / "windows.json")]
    out = env.run(cmd)
    errors = sum(1 for line in out.stdout.splitlines() if line.startswith("ERROR"))
    return env.record("decision 10 checks", out.returncode == 0 and windows is not None,
                      f"check-graph exit {out.returncode}, {errors} errors", errors=errors)


def check_relations(env: Env, g: Path) -> bool:
    doc = json.loads((g / GRAPH_JSON).read_text(encoding="utf-8"))
    switch = config_value(env.repo, "use_model_relations")
    edges = sum(1 for e in doc["edges"] if e["type"] == "model_relation")
    ok = switch == "false" and edges == 0 and doc["stats"]["model_relations_used"] == 0
    return env.record("relation switch off", ok,
                      f"switch {switch}, model_relation edges {edges}, seen {doc['stats']['model_relations_seen']}")


def check_lease(env: Env, name: str = "GPU lease free") -> bool:
    out = env.cli("gpu", "status")
    return env.record(name, "state: free" in out.stdout, "insightex gpu status: " +
                      ("free" if "state: free" in out.stdout else "not free"))


def check_readd(env: Env, lecture: str, g: Path, path: str) -> bool:
    before = (g.name, sha256_file(g / GRAPH_JSON))
    out = env.cli("ingest-file", path, "--confirm-rights", "--language", "hindi", "--wait")
    after_dir = stage_dir(env, lecture, "graph")
    after = (after_dir.name, sha256_file(after_dir / GRAPH_JSON)) if after_dir else None
    return env.record("re-add is a cache hit", out.returncode == 0 and after == before,
                      f"exit {out.returncode}, graph key {'unchanged' if after and after[0] == before[0] else 'changed'}"
                      f", graph.json {'unchanged' if after == before else 'changed'}")


def main(argv: list[str] | None = None, env: Env | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--lecture", default=DAY4)
    p.add_argument("--workspaces", default=str(Path.home() / "insightex-data" / "workspaces"))
    p.add_argument("--readd", help="the Day 4 video file, to check that a re-add is a cache hit")
    p.add_argument("--out", default=str(REPO / "docs" / "evidence" / "m8"))
    a = p.parse_args(argv)
    try:
        refuse_lecture(a.lecture)
        env = env or Env(repo=REPO, workspaces=Path(a.workspaces))
        frozen = check_freeze(env)
        g = check_published(env, a.lecture, frozen)
        if g is not None:
            check_schema(env, a.lecture, g)
            check_relations(env, g)
            if a.readd:
                check_readd(env, a.lecture, g, a.readd)
        check_lease(env)
    except Refused as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    stamp = dt.datetime.now(dt.UTC).strftime("%Y%m%dT%H%M%SZ")
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"m8_verify_{stamp}.json"
    path.write_text(json.dumps({"lecture_id": a.lecture, "at": stamp, "checks": env.results}, indent=1) + "\n",
                    encoding="utf-8")
    passed = sum(r["ok"] for r in env.results)
    print(f"{passed} of {len(env.results)} checks passed; wrote {path}")
    return 0 if passed == len(env.results) else 1


if __name__ == "__main__":
    sys.exit(main())
