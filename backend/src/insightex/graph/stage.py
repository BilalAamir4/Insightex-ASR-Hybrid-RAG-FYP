"""The `graph` stage (ADR-0059 decision 10): the lecture's concept graph from its published extraction.

Sixth stage of `ingest_link` and `ingest_file`, after `extract`. It reads `extraction.json` and `extract.json`
(upstream `extract`) and `windows.json` (upstream `index`), canonicalises the items with the frozen arm
(`graph.canonicaliser`), names the nodes (decision 6), builds the bipartite graph (decisions 7 and 8), checks it
(decision 10) and writes `graph.json` plus `graph_run.json` (counts, hashes and costs only).

- **Freeze (decision 5):** while `graph.frozen_config_sha256` is null the stage is skipped (`canonicaliser not
  frozen`), so no arm output exists on a lecture before the freeze; a pinned hash other than the config's fails the
  job (GRAPH_CONFIG_MISMATCH).
- **Hold until a tag:** a lecture listed in `graph.stage.hold_until_tag` is skipped (`graph held until tag <tag>
  exists`) until that git tag exists; L2 waits for `m8-l2-clusters-frozen` (ADR-0059 Amendment 1 point 4).
- **Skips:** the runner skips this stage whenever `extract` is skipped (the extraction hold); a failed `extract`
  fails the job before it. `on_skipped` / `on_upstream_skipped` record why in the manifest (`graph_skip`).
- **GPU:** none for arms A and B (arm B encodes on the CPU in a subprocess); arm C runs under the lease with the
  extraction stage's checks (insightex.graph.confirm.confirm_candidates).
- **Privacy:** logs and progress messages hold counts only, never labels.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import logging
import time
from pathlib import Path
from typing import Any

from insightex.core.config import Settings
from insightex.extract.calls import ModelClient, OllamaModelClient, SelfTestFailed
from insightex.extract.stage import EXTRACT_JSON, EXTRACTION_JSON
from insightex.graph import canonicalise as cz
from insightex.graph.build import build_graph
from insightex.graph.config import canonicaliser_sha256
from insightex.graph.confirm import ConfirmSetupError, ReplyCache, confirm_candidates, load_prompt
from insightex.graph.graph_schema import KEY_RULES_VERSION, validate_graph
from insightex.index import store as index_store
from insightex.index.encoder import Encoder, EncodeRequest, SubprocessEncoder
from insightex.ingest.errors import ErrorCode, IngestError
from insightex.jobs.stages import KeyContext, Stage, StageContext
from insightex.jobs.workspace import Workspaces
from insightex.llm.ollama_client import OllamaError

log = logging.getLogger(__name__)

GRAPH_JSON, GRAPH_RUN_JSON = "graph.json", "graph_run.json"
NOT_FROZEN_REASON = "canonicaliser not frozen"
HOLD_REASON = "graph held until tag {tag} exists"
MANIFEST_SKIP_KEY = "graph_skip"


class GraphStageError(IngestError):
    def __init__(self, code: ErrorCode | str, message: str | None = None, details: str = "") -> None:
        super().__init__(code, message)
        self.details = details


def make_encoder(settings: Settings) -> Encoder:
    """BGE-M3 on the CPU in fp32, in a subprocess (arms B and C). Tests monkeypatch this name."""
    g = settings.graph.stage
    return SubprocessEncoder(kill_grace_s=g.kill_grace_s, vram_poll_interval_s=60.0, vram_used=lambda: None)


def tag_exists(tag: str) -> bool:
    """Whether the git tag exists in the repo checkout. Tests monkeypatch this name."""
    from insightex.graph.eval import git_tag_exists

    return git_tag_exists(tag)


def make_client(settings: Settings) -> ModelClient:
    """The arm C confirmation client. Tests monkeypatch this name."""
    return OllamaModelClient(settings, keep_alive=settings.extract.stage.keep_alive)


def graph_fingerprint(settings: Settings) -> dict[str, Any]:
    """The stage key's config part (decision 10): the canonicaliser hash, the relation switch, the encoder revision
    (arms B and C) and, for arm C, the frozen Ollama version and model digest (as ADR-0054 decision 7)."""
    g, c, st = settings.graph, settings.graph.canonicaliser, settings.extract.stage
    fp: dict[str, Any] = {"canonicaliser_sha256": canonicaliser_sha256(c), "frozen_config_sha256":
                          g.frozen_config_sha256, "use_model_relations": g.use_model_relations,
                          "key_rules_code": KEY_RULES_VERSION}
    if c.arm in ("B", "C"):
        fp["encoder"] = {"repo": c.encoder_repo, "revision": c.encoder_revision}
    if c.arm == "C":
        fp["confirm"] = {"frozen_ollama_version": st.frozen_ollama_version,
                         "frozen_model_digest": st.frozen_model_digest, "model": c.confirm_model,
                         "num_ctx": settings.extract.num_ctx, "seed": settings.ollama.seed,
                         "temperature": settings.ollama.temperature, "keep_alive": st.keep_alive}
    return fp


def _record_skip(workspaces: Workspaces, workspace_id: str, job_id: str, reason: str) -> None:
    manifest = workspaces.read_manifest(workspace_id)
    manifest[MANIFEST_SKIP_KEY] = {"reason": reason, "job_id": job_id,
                                   "at": dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")}
    workspaces.write_manifest(workspace_id, manifest)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class GraphStage(Stage):
    name = "graph"
    version = "1"
    needs_gpu = False  # arm C: see needs_gpu_for
    outputs = (GRAPH_JSON, GRAPH_RUN_JSON)

    def needs_gpu_for(self, settings: Settings) -> bool:
        return settings.graph.canonicaliser.arm == "C"

    def config_fingerprint(self, ctx: KeyContext) -> dict[str, Any]:
        return graph_fingerprint(ctx.settings)

    def skip_reason(self, ctx: KeyContext, workspaces: Workspaces) -> str | None:
        if ctx.settings.graph.frozen_config_sha256 is None:
            return NOT_FROZEN_REASON
        tag = ctx.settings.graph.stage.hold_until_tag.get(ctx.workspace_id)
        if tag is not None and not tag_exists(tag):  # a failed git check also holds: never build early
            return HOLD_REASON.format(tag=tag)
        return None

    def on_skipped(self, ctx: KeyContext, workspaces: Workspaces) -> None:
        reason = self.skip_reason(ctx, workspaces) or NOT_FROZEN_REASON
        _record_skip(workspaces, ctx.workspace_id, ctx.job_id, reason)

    def on_upstream_skipped(self, ctx: KeyContext, workspaces: Workspaces, upstream: str, reason: str) -> None:
        _record_skip(workspaces, ctx.workspace_id, ctx.job_id, f"{upstream} skipped: {reason}")

    def after_stage(self, ctx: KeyContext, upstream: dict[str, Path]) -> None:
        """A published (or cached) graph clears an earlier skip record."""
        workspaces = Workspaces(ctx.settings.jobs.workspaces_dir)
        manifest = workspaces.read_manifest(ctx.workspace_id)
        if manifest.pop(MANIFEST_SKIP_KEY, None) is not None:
            workspaces.write_manifest(ctx.workspace_id, manifest)

    def manifest_extra(self, stage_dir: Path) -> dict[str, Any]:
        run = json.loads((stage_dir / GRAPH_RUN_JSON).read_text(encoding="utf-8"))
        return {"arm": run["arm"], "config_sha256": run["config_sha256"], "nodes": run["stats"]["nodes"],
                "items": run["stats"]["items"]}

    def run(self, ctx: StageContext) -> None:
        s = ctx.settings
        g, c = s.graph, s.graph.canonicaliser
        config_sha = canonicaliser_sha256(c)
        if config_sha != g.frozen_config_sha256:
            raise GraphStageError(ErrorCode.GRAPH_CONFIG_MISMATCH,
                                  details=f"config {config_sha}, frozen {g.frozen_config_sha256}")
        if (c.arm == "B" and c.tau is None) or (c.arm == "C" and c.tau_low is None):
            raise GraphStageError(ErrorCode.GRAPH_CONFIG_INCOMPLETE, details=f"arm {c.arm} without its threshold")
        t0 = time.monotonic()
        extraction_path = ctx.upstream["extract"] / EXTRACTION_JSON
        extraction = json.loads(extraction_path.read_text(encoding="utf-8"))
        extract_meta = json.loads((ctx.upstream["extract"] / EXTRACT_JSON).read_text(encoding="utf-8"))
        failed_windows = sum(1 for w in extract_meta.get("windows") or [] if w.get("status") == "failed")
        windows_doc = json.loads((ctx.upstream["index"] / index_store.WINDOWS_JSON).read_text(encoding="utf-8"))
        lecture = cz.build_items(extraction)
        items = lecture.items
        units = cz.arm_a(items, c.alias_max_tokens)
        ctx.progress(0.1, f"Building concept graph: {len(items)} names")
        run: dict[str, Any] = {"stage_version": self.version, "arm": c.arm, "config_sha256": config_sha,
                               "units_after_arm_a": len(units), "cost": {}}
        header: dict[str, Any] = {"arm": c.arm, "config_sha256": config_sha, "key_rules": c.key_rules,
                                  "encoder": None, "tau": None, "tau_low": None, "prompt_sha256": None,
                                  "model_digest": None}
        clusters = units
        if c.arm in ("B", "C") and units:
            sim = self._similarities(ctx, [cz.unit_text(items, u) for u in units], run)
            header["encoder"] = {"id": c.encoder_repo, "revision": c.encoder_revision}
            if c.arm == "B":
                header["tau"] = c.tau
                clusters = cz.arm_b(items, units, sim, c.tau, c.embed_min_key_chars)
            else:
                header["tau_low"] = c.tau_low
                candidates = cz.arm_c_candidates(items, units, sim, c.tau_low, c.embed_min_key_chars)
                res = self._confirm(ctx, candidates, run)
                header["prompt_sha256"], header["model_digest"] = run["prompt_sha256"], res.model_digest
                clusters = cz.arm_c(units, candidates, res.confirmed)
        elif c.arm in ("B", "C"):
            header["encoder"] = {"id": c.encoder_repo, "revision": c.encoder_revision}
            header["tau" if c.arm == "B" else "tau_low"] = c.tau if c.arm == "B" else c.tau_low
        ctx.progress(0.9, f"Building concept graph: {len(clusters)} concepts")
        naming = cz.name_nodes(items, clusters, c.alias_max_tokens, c.short_label_max_chars)
        extract_key = ctx.upstream["extract"].name
        doc = build_graph(lecture_id=ctx.workspace_id,
                          extraction={"sha256": _sha256(extraction_path), "key": extract_key},
                          canonicaliser=header, lecture=lecture, naming=naming, windows_doc=windows_doc,
                          failed_windows=failed_windows, use_model_relations=g.use_model_relations)
        errors = validate_graph(doc, windows_doc)
        if errors:  # messages never quote labels
            raise GraphStageError(ErrorCode.GRAPH_INVALID, details=f"{len(errors)} errors: " + "; ".join(errors[:5]))
        run["stats"] = doc["stats"]
        run["cost"]["wall_s"] = round(time.monotonic() - t0, 3)
        (ctx.staging_dir / GRAPH_JSON).write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n",
                                                  encoding="utf-8")
        (ctx.staging_dir / GRAPH_RUN_JSON).write_text(json.dumps(run, ensure_ascii=False, indent=1) + "\n",
                                                      encoding="utf-8")
        st = doc["stats"]
        log.info("graph done: arm %s, %d items, %d concepts, %d mention edges, %d model relations used",
                 c.arm, st["items"], st["nodes"], st["mention_edges"], st["model_relations_used"])
        ctx.progress(1.0, f"Concept graph: {st['nodes']} concepts")

    def _similarities(self, ctx: StageContext, texts: list[str], run: dict[str, Any]) -> Any:
        import numpy as np

        s = ctx.settings
        c, i = s.graph.canonicaliser, s.index
        work = ctx.staging_dir / "_work"
        work.mkdir(exist_ok=True)
        texts_path, out_path = work / "keys.json", work / "keys.npy"
        texts_path.write_text(json.dumps(texts, ensure_ascii=False), encoding="utf-8")
        request = EncodeRequest(texts_path=texts_path, out_path=out_path, model_repo=c.encoder_repo,
                                model_revision=c.encoder_revision, device=s.retrieval.query_device, device_index=0,
                                dtype=s.retrieval.query_dtype, max_seq_length=i.max_seq_length,
                                batch_size=i.batch_size, timeout_s=s.graph.stage.encode_timeout_s,
                                log_path=s.paths.logs_dir / "graph" / f"{ctx.job_id}.log")
        ctx.progress(0.2, f"Building concept graph: encoding {len(texts)} names")
        result = make_encoder(s).encode(request, lambda: ctx.progress(0.2, None))
        vectors = np.load(out_path)
        run["cost"]["encode_s"] = round(result.load_s + result.encode_s, 3)
        run["encoder"] = {"texts": len(texts), "truncated": result.n_truncated}
        for p in (texts_path, out_path):
            p.unlink(missing_ok=True)
        work.rmdir()
        return vectors @ vectors.T

    def _confirm(self, ctx: StageContext, candidates: list[cz.Candidate], run: dict[str, Any]) -> Any:
        s = ctx.settings
        prompt = load_prompt(s)
        ctx.progress(0.5, f"Building concept graph: checking {len(candidates)} pairs")
        try:
            res = confirm_candidates(s, make_client(s), prompt, candidates, ReplyCache(None))
        except ConfirmSetupError as e:
            code = ErrorCode.GRAPH_MODEL_MISMATCH if e.kind == "model" else ErrorCode.GRAPH_OLLAMA_VERSION
            raise GraphStageError(code, details=str(e)) from e
        except (OllamaError, SelfTestFailed) as e:
            raise GraphStageError(ErrorCode.GRAPH_OLLAMA_ERROR, details=f"{type(e).__name__}: {e}") from e
        run["prompt_sha256"] = prompt.sha256
        run["confirm"] = {"candidates": len(candidates), "initials": sum(k.initials for k in candidates),
                          "calls": res.stats.calls, "retried": res.stats.retried, "failed": res.stats.failed,
                          "confirmed": res.stats.confirmed, "overflow": res.stats.overflow,
                          "max_prompt_eval_count": res.stats.max_prompt_eval_count}
        run["ollama_version_served"], run["model_digest_served"] = res.ollama_version, res.model_digest
        run["self_test"] = res.self_test
        return res


def graph_summary(workspaces: Workspaces, settings: Settings, lecture_id: str) -> dict[str, Any]:
    """`{state, reason, nodes}` for a lecture, states checked in order: `done` (published at the key a job would use
    now), `skipped` (the last job skipped it; `reason` says why), `outdated` (published only at an older key),
    `none`. The lecture document's `graph.state` and the M9 router's gate (ADR-0061 decision 2)."""
    from insightex.jobs.stages import stage_key

    manifest = workspaces.read_manifest(lecture_id)
    stages = manifest.get("stages") or {}
    entry = stages.get(GraphStage.name) or {}
    published = bool(entry.get("key")) and workspaces.stage_is_complete(lecture_id, GraphStage.name, entry["key"],
                                                                        list(GraphStage.outputs))
    extract_key = (stages.get("extract") or {}).get("key")
    current = (stage_key(GraphStage.name, GraphStage.version, graph_fingerprint(settings), extract_key)
               if extract_key and settings.graph.frozen_config_sha256 is not None else None)
    nodes = entry.get("nodes") if published else None
    skip = manifest.get(MANIFEST_SKIP_KEY)
    if published and entry["key"] == current:
        return {"state": "done", "reason": None, "nodes": nodes}
    if skip is not None:
        return {"state": "skipped", "reason": skip.get("reason"), "nodes": nodes}
    return {"state": "outdated" if published else "none", "reason": None, "nodes": nodes}
