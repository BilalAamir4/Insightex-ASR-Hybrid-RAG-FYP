"""The canonicaliser config hash (ADR-0059 decision 5).

sha256 over the canonical JSON (sorted keys, no spaces, UTF-8) of `graph.canonicaliser`, with the prompt path written
relative to the repo root so the hash does not depend on where the repo is checked out. `overrides` gives the
effective config of one evaluation run (arm, tau or tau_low set to that run's values).
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from insightex.core.config import GraphCanonicaliser, repo_root


def canonicaliser_block(cfg: GraphCanonicaliser, **overrides: Any) -> dict[str, Any]:
    block = cfg.model_dump(mode="json")
    path = cfg.confirm_prompt_file
    try:
        block["confirm_prompt_file"] = path.relative_to(repo_root()).as_posix()
    except ValueError:
        block["confirm_prompt_file"] = path.as_posix()
    unknown = set(overrides) - set(block)
    if unknown:
        raise KeyError(f"not canonicaliser fields: {sorted(unknown)}")
    block.update(overrides)
    return block


def canonicaliser_sha256(cfg: GraphCanonicaliser, **overrides: Any) -> str:
    text = json.dumps(canonicaliser_block(cfg, **overrides), sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
