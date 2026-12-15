"""`insightex graph-eval run`: canonicaliser arms on one lecture, for the ADR-0059 comparison (M8 Session 4).

Reads the lecture's production `extraction.json` (or `--extraction`), builds the items and writes one nodes file per
configuration (format `m8-nodes-v1`, read by `tools/cluster_concepts score`):
- arm 0 and arm A: `nodes_0.json`, `nodes_A.json`;
- arm B: `nodes_B_tau<value>.json` for every tau of `graph.eval.tau_grid` (one encoding, every threshold);
- arm C: `nodes_C_taulow<value>.json` for every tau_low of `graph.eval.tau_low_grid`: candidates are found once at
  the lowest tau_low, each pair is confirmed once (cached), and each grid value clusters its own subset.
`run.json` holds counts, hashes and costs only. Nodes files hold raw labels (lecture text); nothing is printed but
counts.

Guards: the lecture must be listed in `graph.eval.reference_tags` and its tag must exist (no arm output before the
duplicate reference is frozen, ADR-0059 decision 2, Amendment 2); `graph.eval.refuse_lectures` is never run; the
output directory must not hold a run. Arm C refuses until the confirmation prompt is approved and pinned, and runs
under the GPU lease with the extraction stage's checks (resident models unloaded, frozen Ollama version and model
digest, truncation self-test; the model unloaded in `finally`).
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import logging
import subprocess
import time
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from insightex.core.config import Settings, repo_root
from insightex.extract.calls import ModelClient, run_self_test
from insightex.graph import canonicalise as cz
from insightex.graph.config import canonicaliser_sha256
from insightex.graph.confirm import Confirmer, ReplyCache, load_prompt

log = logging.getLogger(__name__)

NODES_FORMAT = "m8-nodes-v1"
ARMS = ("0", "A", "B", "C")


class EvalRefused(Exception):
    """The run is not allowed (guards) or cannot start (missing input, unapproved prompt, model mismatch)."""


class KeyEncoder:
    """BGE-M3 on the CPU in fp32 (the ADR-0045 query setup) for the units' keys. Tests replace `make_encoder`."""

    def __init__(self, settings: Settings) -> None:
        from insightex.index.model import load_model

        c, r, i = settings.graph.canonicaliser, settings.retrieval, settings.index
        self.model = load_model(c.encoder_repo, c.encoder_revision, device=r.query_device, device_index=0,
                                dtype=r.query_dtype, max_seq_length=i.max_seq_length)
        self.batch_size = i.batch_size

    def encode(self, texts: list[str]) -> Any:
        from insightex.index.model import encode

        return encode(self.model, texts, self.batch_size)


def make_encoder(settings: Settings) -> Any:
    return KeyEncoder(settings)


def git_tag_exists(tag: str, repo: Path | None = None) -> bool:
    out = subprocess.run(["git", "-C", str(repo or repo_root()), "tag", "--list", tag], capture_output=True, text=True,
                         check=False)
    return out.returncode == 0 and out.stdout.strip() == tag


def grid(spec: tuple[float, float, float]) -> list[float]:
    start, stop, step = spec
    n = round((stop - start) / step)
    return [round(start + k * step, 6) for k in range(n + 1)]


def check_lecture(settings: Settings, lecture_id: str, tag_exists: Callable[[str], bool]) -> None:
    e = settings.graph.eval
    if lecture_id in e.refuse_lectures:
        raise EvalRefused("this lecture is never used (graph.eval.refuse_lectures)")
    tag = e.reference_tags.get(lecture_id)
    if tag is None:
        raise EvalRefused("the lecture has no reference tag in graph.eval.reference_tags; its duplicate reference "
                          "must be frozen before any arm output exists")
    if not tag_exists(tag):
        raise EvalRefused(f"tag {tag} does not exist: freeze and tag the lecture's duplicate reference first "
                          "(ADR-0059 decision 2)")


def production_extraction(settings: Settings, lecture_id: str) -> Path:
    from insightex.extract.stage import EXTRACTION_JSON
    from insightex.jobs.workspace import Workspaces

    directory = Workspaces(settings.jobs.workspaces_dir).stage_output_dir(lecture_id, "extract")
    if directory is None:
        raise EvalRefused("the lecture has no published extract stage")
    return directory / EXTRACTION_JSON


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def nodes_doc(lecture_id: str, extraction_sha: str, arm: str, params: dict[str, Any], config_sha: str | None,
              items: list[cz.Item], clusters: list[list[int]]) -> dict[str, Any]:
    ordered = sorted(clusters, key=lambda c: min(items[i].first for i in c))
    return {"format": NODES_FORMAT, "lecture_id": lecture_id, "extraction_sha256": extraction_sha, "arm": arm,
            "params": params, "config_sha256": config_sha,
            "nodes": [{"node_id": f"n{k:04d}", "items": [items[i].label for i in sorted(c, key=lambda i: items[i].first)]}
                      for k, c in enumerate(ordered, start=1)]}


def summary(settings: Settings, items: list[cz.Item], clusters: list[list[int]]) -> dict[str, int]:
    c = settings.graph.canonicaliser
    naming = cz.name_nodes(items, clusters, c.alias_max_tokens, c.short_label_max_chars)
    return {"items": len(items), "nodes": len(clusters), "merged_away": len(items) - len(clusters),
            "dropped_long_aliases": naming.dropped_long_aliases,
            "dropped_shared_aliases": naming.dropped_shared_aliases, "non_latin_labels": naming.non_latin_labels}


@dataclass
class EvalContext:
    settings: Settings
    client_factory: Callable[[Settings], ModelClient]
    lease: Callable[[str], AbstractContextManager[Any]]
    tag_exists: Callable[[str], bool]
    encoder_factory: Callable[[Settings], Any] = make_encoder


def run(ctx: EvalContext, lecture_id: str, arm: str, out: Path, extraction_path: Path | None = None
        ) -> dict[str, Any]:
    s = ctx.settings
    c = s.graph.canonicaliser
    if arm not in ARMS:
        raise EvalRefused(f"arm must be one of {', '.join(ARMS)}")
    check_lecture(s, lecture_id, ctx.tag_exists)
    if (out / "run.json").exists():
        raise EvalRefused(f"{out} already holds a run; choose another directory (runs are never rewritten)")
    path = extraction_path or production_extraction(s, lecture_id)
    if not path.is_file():
        raise EvalRefused(f"no extraction at {path}")
    doc = json.loads(path.read_text(encoding="utf-8"))
    if doc.get("lecture_id") != lecture_id:
        raise EvalRefused("the extraction belongs to another lecture")
    extraction_sha = sha256_file(path)
    prompt = load_prompt(s) if arm == "C" else None  # refuse before any work while the prompt is not approved
    lecture = cz.build_items(doc)
    items = lecture.items
    units = cz.arm_a(items, c.alias_max_tokens)
    t0 = time.monotonic()
    record: dict[str, Any] = {
        "lecture_id": lecture_id, "arm": arm, "created_at": dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "extraction": {"path_key": path.parent.name, "sha256": extraction_sha, "records": lecture.records,
                       "windows_with_record": len(lecture.windows)},
        "key_rules": c.key_rules, "units_after_arm_a": len(units), "runs": [], "cost": {},
    }
    outputs: list[tuple[str, dict[str, Any]]] = []

    def add(name: str, clusters: list[list[int]], params: dict[str, Any], overrides: dict[str, Any] | None) -> None:
        config_sha = canonicaliser_sha256(c, **overrides) if overrides is not None else None
        outputs.append((name, nodes_doc(lecture_id, extraction_sha, arm, params, config_sha, items, clusters)))
        record["runs"].append({"file": name, "params": params, "config_sha256": config_sha,
                               **summary(s, items, clusters)})

    if arm == "0":
        add("nodes_0.json", cz.arm_zero(items), {}, None)
    elif arm == "A":
        add("nodes_A.json", units, {}, {"arm": "A"})
    else:
        texts = [cz.unit_text(items, u) for u in units]
        t_enc = time.monotonic()
        vectors = ctx.encoder_factory(s).encode(texts) if units else []
        sim = (vectors @ vectors.T) if len(units) else []
        record["cost"]["encode_s"] = round(time.monotonic() - t_enc, 3)
        record["encoder"] = {"repo": c.encoder_repo, "revision": c.encoder_revision, "texts": len(texts)}
        if arm == "B":
            for tau in grid(s.graph.eval.tau_grid):
                clusters = cz.arm_b(items, units, sim, tau, c.embed_min_key_chars)
                add(f"nodes_B_tau{tau:.3f}.json", clusters, {"tau": tau}, {"arm": "B", "tau": tau})
        else:
            assert prompt is not None
            taus = grid(s.graph.eval.tau_low_grid)
            candidates = cz.arm_c_candidates(items, units, sim, taus[0], c.embed_min_key_chars)
            confirmed, conf = _confirm_all(ctx, prompt, candidates, record)
            for tau_low in taus:
                subset = [k for k in candidates if k.initials or k.cosine >= tau_low]
                clusters = cz.arm_c(units, subset, confirmed)
                add(f"nodes_C_taulow{tau_low:.3f}.json", clusters, {"tau_low": tau_low},
                    {"arm": "C", "tau_low": tau_low})
            record["confirm"] = {k: v for k, v in asdict(conf.stats).items() if k != "failures"}
            record["confirm"]["failure_kinds"] = sorted({f.split(":")[0] for f in conf.stats.failures})
            record["candidates"] = {"total": len(candidates), "initials": sum(k.initials for k in candidates)}
    record["cost"]["wall_s"] = round(time.monotonic() - t0, 3)
    out.mkdir(parents=True, exist_ok=True)
    for name, nd in outputs:
        (out / name).write_text(json.dumps(nd, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        for r in record["runs"]:
            if r["file"] == name:
                r["sha256"] = sha256_file(out / name)
    (out / "run.json").write_text(json.dumps(record, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return record


def _confirm_all(ctx: EvalContext, prompt: Any, candidates: list[cz.Candidate], record: dict[str, Any]
                 ) -> tuple[set[tuple[int, int]], Confirmer]:
    s = ctx.settings
    st = s.extract.stage
    model = s.graph.canonicaliser.confirm_model
    client = ctx.client_factory(s)
    confirmed: set[tuple[int, int]] = set()
    with ctx.lease("m8-eval:arm-C"):
        try:
            for m in client.resident():
                client.unload(m["name"])
            version, digest = client.version(), client.digest(model)
            record["ollama_version_served"], record["model_digest_served"] = version, digest
            if model != st.model or digest != st.frozen_model_digest:
                raise EvalRefused(f"the confirmation model must be the frozen extraction model ({st.model}, digest "
                                  f"{st.frozen_model_digest}); served {model} with digest {digest}")
            if version != st.frozen_ollama_version:
                raise EvalRefused(f"Ollama is {version}, not the frozen {st.frozen_ollama_version}")
            record["self_test"] = run_self_test(client, s, model) if candidates else None
            conf = Confirmer(s, client, prompt, digest, ReplyCache(s.graph.eval.cache_dir))
            for k in candidates:
                if conf.confirm(*k.names):
                    confirmed.add(k.units)
        finally:
            try:
                client.unload(model)
            except Exception as e:  # noqa: BLE001 - the unload must not hide the run's own error
                log.warning("graph-eval: unload of the confirmation model failed: %s", e)
    record["prompt_sha256"] = prompt.sha256
    return confirmed, conf
