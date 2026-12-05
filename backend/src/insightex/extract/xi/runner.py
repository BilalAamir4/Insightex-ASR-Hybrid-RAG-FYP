"""Run one extraction-improvement arm (ADR-0060) over a lecture's target windows.

The loop is the M7 harness's `run_arm` (harness 8) with two differences, both stated in ADR-0060 decision 3:

1. the reply parser is pluggable: schema 1 uses the shared `parse_reply` with `drop_self=True` (the production
   validity rule of ADR-0055: dangling and self-pointing relations are dropped, not window errors); schema 2 uses
   `schema_v2.parse_reply_v2` (quote check, then the same drops);
2. a Gemini arm runs no GPU lease, no VRAM sampler and no Ollama truncation self-test (the API never truncates a
   prompt silently; the post-call check guards num_ctx), and it never runs `fresh`: its replies are always read from
   the cache when present, so the API arm runs once.

Everything else is the harness's own code, imported, not copied: request building (`extraction_messages`,
`extraction_format`), the reply cache and its key (`ReplyCache`, `_cached_call`, so HARNESS_VERSION 8 is in every
key), the post-call overflow check, the one retry in the same unit with the frozen retry template and the errors
(`retry_messages`), `run.json` (`_run_record`) and `write_evidence`. Nothing the harness or the stage sends changes.
"""

from __future__ import annotations

import json
import logging
from contextlib import nullcontext
from pathlib import Path
from typing import Any

from insightex.core.config import Settings
from insightex.extract import harness as h
from insightex.extract.calls import CallPlan, parse_reply
from insightex.extract.extraction_schema import check_document
from insightex.extract.prompts import (
    draft_text,
    extraction_messages,
    load_frozen,
    retry_messages,
    split_extraction_prompt,
)
from insightex.extract.xi.config import XiArm, XiConfig
from insightex.extract.xi.schema_v2 import (
    QUOTE_NORMALISATION_VERSION,
    SCHEMA_V2_VERSION,
    QuoteRule,
    XiWindowOutcome,
    extraction_format_v2,
    parse_reply_v2,
    quote_tokens,
    to_v1_document,
)

log = logging.getLogger(__name__)
XI_RUNNER_VERSION = 1


def quote_rule(q) -> QuoteRule:
    """The schema v2 quote rule from `evidence_quote:` in config/xi_experiments.yaml."""
    return QuoteRule(q.min_token_share, q.max_chars, q.min_tokens, q.min_tokens_outside_name,
                     frozenset(t for w in q.stopwords for t in quote_tokens(w)))


class XiError(Exception):
    pass


class NullSampler:
    """Stands in for the VRAM sampler on an API arm (no local GPU use)."""

    def start(self) -> None: ...

    def stop(self) -> None: ...

    def phase(self, name: str) -> None: ...

    def report(self) -> dict[str, Any]:
        return {"not_applicable": "API arm: no local GPU use"}


def load_arm_prompts(settings: Settings, cfg: XiConfig, arm: XiArm, allow_draft: bool) -> tuple[h.Prompts, bool]:
    """(prompts, frozen). v2 is the frozen M7 prompt; v5 is frozen only once its sha256 is pinned in the xi config.
    A draft v5 is refused unless `allow_draft` (the smoke test)."""
    if arm.missing():
        raise XiError(f"arm {arm.name!r} has unset fields {arm.missing()}: set them from E2's committed decision")
    x = settings.extract
    if arm.prompt == "v2":
        extraction, frozen = load_frozen(x.prompt_file, x.prompt_sha256, "extraction prompt"), True
    elif cfg.prompt_v5.sha256:
        extraction, frozen = load_frozen(cfg.prompt_v5_file(), cfg.prompt_v5.sha256, "extraction prompt v5"), True
    elif allow_draft:
        extraction, frozen = draft_text(cfg.prompt_v5_file()), False
    else:
        raise XiError("prompt v5 is a draft (no sha256 pinned in config/xi_experiments.yaml); a scored run needs it "
                      "frozen first (ADR-0060 decision 4)")
    split_extraction_prompt(extraction)
    context = (load_frozen(x.context_block_file, x.context_block_sha256, "context block")
               if arm.context == "previous" else None)
    return h.Prompts(extraction=extraction, context_block=context, translation=None), frozen


def make_context(settings: Settings, cfg: XiConfig, arm: XiArm, client: h.ModelClient,
                 fresh: bool = False) -> h.RunContext:
    from insightex.extract.cli import lease_factory
    from insightex.extract.translation import TranslationCache
    from insightex.extract.vram import VramSampler

    if arm.provider == "gemini" and fresh:
        raise XiError("an API arm never runs fresh: its replies are read from the cache, so it runs once "
                      "(ADR-0060 decision 2)")
    cache_dir = cfg.cache_dir(settings)
    api = arm.provider == "gemini"
    return h.RunContext(settings=settings, client=client, cache=h.ReplyCache(cache_dir),
                        translations=TranslationCache(cache_dir / "translations-unused"),
                        lease=(lambda purpose: nullcontext()) if api else lease_factory(settings),
                        sampler=NullSampler() if api else VramSampler(settings.extract.vram_poll_interval_s),
                        fresh=fresh)


def run_xi_arm(ctx: h.RunContext, cfg: XiConfig, arm: XiArm, prompts: h.Prompts, prompt_frozen: bool,
               lecture_id: str, windows: list[h.WindowText], targets: list[int]
               ) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any] | None]:
    """Returns (v1 extraction document, run record, v2 document or None). Nothing is written here."""
    assert arm.model is not None
    grid = {w.window_index: w for w in windows}
    missing = [t for t in targets if t not in grid]
    if missing:
        raise XiError(f"target windows not in the grid: {missing}")
    plans = h.plan_calls(targets, grid, 1, arm.context == "previous")
    digest = ctx.client.digest(arm.model)
    server_version = ctx.client.version()
    q = cfg.evidence_quote
    outcomes: dict[int, Any] = {}
    attempts_used: dict[int, int | None] = {}
    errors: dict[int, list[list[str]]] = {t: [] for t in targets}
    systems: set[str] = set()
    t_start = ctx.clock()
    with ctx.lease(f"xi-eval:{arm.name}"):
        for m in ctx.client.resident():
            ctx.client.unload(m["name"])
        ctx.sampler.start()
        try:
            if arm.provider == "ollama":
                ctx.sampler.phase("self_test")
                ctx.self_test = h.truncate_self_test(ctx, arm.model)
            else:
                ctx.self_test = {"skipped": "API arm: the Gemini API does not truncate prompts silently; the "
                                            "post-call check (prompt_eval_count + num_predict <= num_ctx) guards it"}
            ctx.sampler.phase("extraction")
            for plan in plans:
                messages = extraction_messages(prompts.extraction, prompts.context_block,
                                               [(t, grid[t].text) for t in plan.targets],
                                               [(c, p, grid[c].text) for c, p in plan.context])
                systems.add(messages[0]["content"])
                fmt = (extraction_format_v2(list(plan.targets), q.max_chars) if arm.schema_ == 2
                       else h.extraction_format(list(plan.targets)))
                pending, sent = list(plan.targets), messages
                for attempt in range(1, h.RETRIES + 2):
                    entry = h._cached_call(ctx, "extract", arm.model, digest, sent, fmt,
                                           h.extraction_num_predict(ctx.settings, len(plan.targets)), attempt,
                                           {"targets": list(plan.targets),
                                            "context": [list(c) for c in plan.context]})
                    parsed = _parse(arm, cfg, entry, plan, lecture_id, grid)
                    for t in pending:
                        errors[t].append(parsed[t].errors)
                        if parsed[t].valid or t not in outcomes:
                            outcomes[t] = parsed[t]
                        if parsed[t].valid:
                            attempts_used[t] = attempt
                    pending = [t for t in pending if not outcomes[t].valid]
                    if not pending:
                        break
                    sent = retry_messages(messages, prompts.extraction, [e for t in pending for e in parsed[t].errors],
                                          ctx.settings.extract.retry_error_chars)
                for t in pending:
                    attempts_used[t] = None
        finally:
            ctx.sampler.stop()
            try:
                ctx.client.unload(arm.model)
            except Exception as e:  # noqa: BLE001 - the run's own error matters more
                log.warning("unload of %s failed: %s", arm.model, e)
    wall = ctx.clock() - t_start
    records = [outcomes[t].record for t in sorted(targets) if outcomes[t].valid]
    producer = {"kind": "model", "name": f"xi {arm.name} ({arm.model})"}
    doc_v2 = ({"schema_version": SCHEMA_V2_VERSION, "lecture_id": lecture_id, "producer": producer,
               "windows": records} if arm.schema_ == 2 else None)
    doc = (to_v1_document(doc_v2) if doc_v2 is not None
           else {"schema_version": 1, "lecture_id": lecture_id, "producer": producer, "windows": records})
    doc_errors = check_document(doc)
    if doc_errors:
        raise XiError("extraction document is invalid: " + "; ".join(doc_errors[:5]))
    run = h._run_record(ctx, arm, prompts, lecture_id, targets, plans, digest, server_version, outcomes,
                        attempts_used, errors, sorted(systems), wall, 0.0, [])
    _add_xi_fields(run, cfg, arm, prompt_frozen, outcomes, targets)
    return doc, run, doc_v2


def _parse(arm: XiArm, cfg: XiConfig, entry: dict, plan: CallPlan, lecture_id: str, grid: dict) -> dict:
    if arm.schema_ == 2:
        q = cfg.evidence_quote
        return parse_reply_v2(entry["content"], entry["error"], plan, lecture_id, grid, quote_rule(q))
    return parse_reply(entry["content"], entry["error"], plan, lecture_id, grid, drop_self=True)


def _add_xi_fields(run: dict, cfg: XiConfig, arm: XiArm, prompt_frozen: bool, outcomes: dict,
                   targets: list[int]) -> None:
    run["arm"] = arm.model_dump(by_alias=True)
    run["xi"] = {
        "runner_version": XI_RUNNER_VERSION,
        "adr": "ADR-0060 (Proposed)" if not cfg.adr_accepted else "ADR-0060",
        "experiment": arm.experiment, "provider": arm.provider, "schema_version": arm.schema_,
        "prompt_frozen": prompt_frozen,
        "validity_rule": "dangling and self-pointing relations dropped and counted (production rule, ADR-0055); "
                         "every other v1 rule is a window error with one retry",
        "quote_rule": ({"normalisation_version": QUOTE_NORMALISATION_VERSION, **cfg.evidence_quote.model_dump()}
                       if arm.schema_ == 2 else None),
        "gemini": ({k: getattr(cfg.gemini, k) for k in ("model", "thinking_level", "thinking_token_allowance")}
                   if arm.provider == "gemini" else None),
    }
    by_t = {w["window_index"]: w for w in run["windows"]}
    for t in targets:
        o = outcomes[t]
        by_t[t]["dropped_self_relations"] = o.dropped_self_relations if o.valid else 0
        if isinstance(o, XiWindowOutcome):
            by_t[t]["dropped_unquoted"] = o.dropped_unquoted if o.valid else 0
            by_t[t]["quote_failures"] = o.quote_failures if o.valid else []
            by_t[t]["quote_shares"] = o.quote_shares if o.valid else []
    tot = run["totals"]
    tot["dropped_self_relations"] = sum(w.get("dropped_self_relations", 0) for w in run["windows"])
    tot["dropped_unquoted"] = sum(w.get("dropped_unquoted", 0) for w in run["windows"])
    calls = [c for c in run["calls"] if not c["cache_hit"] and c["metrics"]]
    tot["tokens"] = {"prompt": sum(c["metrics"].get("prompt_eval_count", 0) or 0 for c in calls),
                     "output": sum(c["metrics"].get("eval_count", 0) or 0 for c in calls),
                     "thoughts": sum(c["metrics"].get("thoughts_count", 0) or 0 for c in calls)}


def write_xi_evidence(out_dir: Path, doc: dict, run: dict, calls: list[dict], doc_v2: dict | None) -> None:
    h.write_evidence(out_dir, doc, run, calls)
    if doc_v2 is not None:
        (out_dir / "extraction_v2.json").write_text(json.dumps(doc_v2, ensure_ascii=False, indent=1) + "\n",
                                                    encoding="utf-8")


def validity_summary(run: dict) -> dict[str, Any]:
    """Counts only (no labels, no model text): what the smoke test and the shell may print before decisions."""
    t = run["totals"]
    return {"windows": t["windows"], "invalid_windows": t["invalid_windows"],
            "needed_retry_windows": t["needed_retry_windows"], "recovered_by_retry": t["retried_windows"],
            "valid_empty_after_retry": t["valid_empty_after_retry_windows"],
            "prompt_overflow_calls": t["prompt_overflow_calls"], "calls": t["calls"], "cache_hits": t["cache_hits"],
            "dropped_dangling": t["dropped_relations"], "dropped_self": t["dropped_self_relations"],
            "dropped_unquoted": t["dropped_unquoted"], "tokens": t["tokens"],
            "error_kinds": sorted({_kind(e) for w in run["windows"] for att in w["errors"] for e in att})}


def _kind(error: str) -> str:
    """A validator or reply error reduced to its rule (window numbers and labels removed)."""
    import re
    s = re.sub(r"window \d+", "window N", error)
    s = re.sub(r"\[\d+\]", "[i]", s)
    s = re.sub(r"'[^']*'|\"[^\"]*\"|`[^`]*`", "X", s)
    return s[:120]
