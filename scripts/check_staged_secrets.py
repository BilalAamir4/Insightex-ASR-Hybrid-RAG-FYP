#!/usr/bin/env python3
"""Refuse a commit that stages an API key or a .env file (ADR-0060 decision 9). Standard library only.

Checks the lines ADDED in the staged diff (`git diff --cached`) and the staged paths:
- a path whose file name is `.env` or ends in `.env` is refused outright;
- an added line matching a key pattern is refused: a Google API key (AIza + 35 key characters), an `sk-` style
  secret key, or an assignment of a long value to a name containing api_key/apikey/secret/token/password.
The hook prints the file and line number only, never the matched text. Run by scripts/git-hooks/pre-commit; to check
by hand: python3 scripts/check_staged_secrets.py.
"""

from __future__ import annotations

import re
import subprocess
import sys

PATTERNS = [
    ("Google API key", re.compile(r"AIza[0-9A-Za-z_\-]{35}")),
    ("secret key (sk-...)", re.compile(r"\bsk-[A-Za-z0-9_\-]{20,}")),
    ("key assignment", re.compile(r"(?i)(api[_-]?key|secret|token|passw(or)?d)[\"']?\s*[:=]\s*[\"']?"
                                  r"[A-Za-z0-9_\-/+=.]{24,}")),
]


def is_env_file(path: str) -> bool:
    name = path.rsplit("/", 1)[-1]
    return name == ".env" or name.endswith(".env")


def scan_diff(diff: str) -> list[str]:
    """Findings in a unified diff with zero context (`git diff --cached -U0`)."""
    findings, path, line_no = [], None, 0
    for line in diff.splitlines():
        if line.startswith("+++ "):
            path = line[6:] if line.startswith("+++ b/") else None
            continue
        if line.startswith("@@"):
            m = re.search(r"\+(\d+)", line)
            line_no = int(m.group(1)) if m else 0
            continue
        if line.startswith("+") and path is not None:
            for what, pat in PATTERNS:
                if pat.search(line[1:]):
                    findings.append(f"{path}:{line_no}: looks like a {what}")
                    break
            line_no += 1
    return findings


def main() -> int:
    paths = subprocess.run(["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR"], check=True,
                           capture_output=True, text=True).stdout.split()
    findings = [f"{p}: .env files hold keys and are never committed" for p in paths if is_env_file(p)]
    diff = subprocess.run(["git", "diff", "--cached", "-U0", "--no-color", "--diff-filter=ACMR"], check=True,
                          capture_output=True, text=True).stdout
    findings += scan_diff(diff)
    if findings:
        print("pre-commit: refused, a staged change looks like a secret (ADR-0060):", file=sys.stderr)
        for f in findings:
            print("  " + f, file=sys.stderr)
        print("Keep keys in the environment or the git-ignored .env; unstage the change and retry.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
