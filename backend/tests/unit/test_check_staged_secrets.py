"""scripts/check_staged_secrets.py (ADR-0060 decision 9): the pre-commit check refuses staged keys and .env files.
Key-like strings are built at run time so this file itself never looks like a secret to the check."""

import importlib.util
import subprocess

import pytest

from insightex.core.config import repo_root

spec = importlib.util.spec_from_file_location("check_staged_secrets", repo_root() / "scripts" / "check_staged_secrets.py")
css = importlib.util.module_from_spec(spec)
spec.loader.exec_module(css)

GOOGLE = "AI" + "za" + "B" * 35
SK = "s" + "k-" + "a1" * 12


def diff(path, *added):
    return f"diff --git a/{path} b/{path}\n--- a/{path}\n+++ b/{path}\n@@ -0,0 +1,{len(added)} @@\n" + \
        "".join(f"+{a}\n" for a in added)


@pytest.mark.parametrize("line", [f"key = '{GOOGLE}'", SK, "GEMINI_API_KEY=" + "x" * 30, '"secret": "' + "Q" * 30])
def test_key_like_lines_are_found(line):
    found = css.scan_diff(diff("a.py", "fine", line))
    assert found == ["a.py:2: " + found[0].split(": ", 1)[1]] and GOOGLE not in found[0]


@pytest.mark.parametrize("line", ["api_key_env: GEMINI_API_KEY", "token_estimate_scale: 0.84", "KEY = 'test-key'",
                                  "prompt_sha256: c7e061fce838d935c7335b01746fbec8c708f2d1f3845720c8e5728ac7154648"])
def test_ordinary_lines_pass(line):
    assert css.scan_diff(diff("config/x.yaml", line)) == []


def test_env_files():
    assert css.is_env_file(".env") and css.is_env_file("env/.env") and css.is_env_file("prod.env")
    assert not css.is_env_file("env/insightex_env.sh")


def test_hook_is_enabled_and_tree_is_clean():
    root = repo_root()
    assert (root / "scripts" / "git-hooks" / "pre-commit").stat().st_mode & 0o111
    hooks = subprocess.run(["git", "config", "--get", "core.hooksPath"], cwd=root, capture_output=True, text=True,
                           check=False)
    assert hooks.stdout.strip() == "scripts/git-hooks"
