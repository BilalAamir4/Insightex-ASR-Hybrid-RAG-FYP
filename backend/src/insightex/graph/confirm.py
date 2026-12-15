"""Arm C confirmation calls (ADR-0059 decision 4): is a candidate pair of names the same idea?

One call per candidate pair to the confirmation model, with the frozen prompt (`graph.canonicaliser.
confirm_prompt_file`, refused unless its sha256 equals `confirm_prompt_sha256`). The call rules are the extraction
stage's (ADR-0049, ADR-0054, ADR-0056): temperature 0, seed 42, think false, keep_alive from `extract.stage`
(0: reload per call), truncate false, the post-call overflow check; the caller holds the GPU lease, checks the Ollama
version and model digest, runs the truncation self-test and unloads the model in `finally` (insightex.graph.eval).

A reply that is not `{"same": true|false}` gets one retry (the prompt file's `<<<RETRY>>>` template carrying the
errors); a pair that fails twice counts as not confirmed. Replies are cached by request hash, so a grid of tau_low
values asks each pair once. Nothing here prints or logs a name.
"""

from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from insightex.core.config import Settings
from insightex.extract.calls import ModelClient, prompt_overflow
from insightex.extract.prompts import FrozenText, load_frozen, retry_messages, split_prompt
from insightex.llm.ollama_client import OutputTruncated, PromptBudgetError, PromptTooLong

log = logging.getLogger(__name__)

FORMAT: dict[str, Any] = {"type": "object", "properties": {"same": {"type": "boolean"}}, "required": ["same"],
                          "additionalProperties": False}
WHAT = "arm C confirmation prompt"


def load_prompt(settings: Settings) -> FrozenText:
    c = settings.graph.canonicaliser
    prompt = load_frozen(c.confirm_prompt_file, c.confirm_prompt_sha256, WHAT)  # PromptNotFrozen until approved
    split_prompt(prompt, WHAT)
    return prompt


def first_messages(prompt: FrozenText, name_1: str, name_2: str) -> list[dict[str, str]]:
    instructions, _ = split_prompt(prompt, WHAT)
    user = json.dumps({"name_1": name_1, "name_2": name_2}, ensure_ascii=False)
    return [{"role": "system", "content": instructions}, {"role": "user", "content": user}]


def parse(content: str | None) -> tuple[bool | None, list[str]]:
    if content is None:
        return None, ["no reply"]
    try:
        obj = json.loads(content)
    except ValueError as e:
        return None, [f"reply is not JSON: {e}"]
    if not isinstance(obj, dict) or set(obj) != {"same"} or not isinstance(obj["same"], bool):
        return None, ['reply must be exactly {"same": true} or {"same": false}']
    return obj["same"], []


class ReplyCache:
    """One JSON file per request hash under `directory`; never under /mnt (config check)."""

    def __init__(self, directory: Path | None) -> None:
        self.directory = directory

    def get(self, key: str) -> dict[str, Any] | None:
        if self.directory is None:
            return None
        path = self.directory / f"{key}.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None

    def put(self, key: str, entry: dict[str, Any]) -> None:
        if self.directory is None:
            return
        self.directory.mkdir(parents=True, exist_ok=True)
        tmp = self.directory / f"{key}.json.tmp"
        tmp.write_text(json.dumps(entry, ensure_ascii=False) + "\n", encoding="utf-8")
        tmp.replace(self.directory / f"{key}.json")


@dataclass
class ConfirmStats:
    pairs: int = 0
    calls: int = 0
    cache_hits: int = 0
    retried: int = 0
    failed: int = 0  # invalid after the retry: counted as not confirmed
    confirmed: int = 0
    overflow: int = 0
    max_prompt_eval_count: int | None = None
    wall_s: float = 0.0
    failures: list[str] = field(default_factory=list)  # error texts only, never names


class Confirmer:
    def __init__(self, settings: Settings, client: ModelClient, prompt: FrozenText, digest: str,
                 cache: ReplyCache) -> None:
        self.settings = settings
        self.client = client
        self.prompt = prompt
        self.digest = digest
        self.cache = cache
        self.stats = ConfirmStats()

    def _options(self) -> dict[str, Any]:
        s = self.settings
        return {"num_ctx": s.extract.num_ctx, "num_predict": s.graph.canonicaliser.confirm_num_predict,
                "temperature": s.ollama.temperature, "seed": s.ollama.seed, "think": s.ollama.think,
                "keep_alive": s.extract.stage.keep_alive, "truncate": s.extract.truncate}

    def _key(self, messages: list[dict[str, str]]) -> str:
        body = {"model": self.settings.graph.canonicaliser.confirm_model, "digest": self.digest,
                "prompt_sha256": self.prompt.sha256, "format": FORMAT, "options": self._options(),
                "messages": messages}
        return hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()

    def _attempt(self, messages: list[dict[str, str]]) -> tuple[str | None, list[str]]:
        key = self._key(messages)
        hit = self.cache.get(key)
        if hit is not None:
            self.stats.cache_hits += 1
            return hit["content"], hit["errors"]
        opts = self._options()
        content: str | None = None
        errors: list[str] = []
        metrics: dict[str, Any] = {}
        self.stats.calls += 1
        try:
            content, metrics = self.client.chat(self.settings.graph.canonicaliser.confirm_model, messages, FORMAT,
                                                opts["num_ctx"], opts["num_predict"])
        except (OutputTruncated, PromptTooLong, PromptBudgetError) as e:
            errors = [f"{type(e).__name__}: {e}"]
        else:
            n = metrics.get("prompt_eval_count")
            if isinstance(n, int):
                m = self.stats.max_prompt_eval_count
                self.stats.max_prompt_eval_count = n if m is None else max(m, n)
            over = prompt_overflow(metrics, opts["num_predict"], opts["num_ctx"])
            if over:
                self.stats.overflow += 1
                content, errors = None, [over]
            self.stats.wall_s += float(metrics.get("total_duration_s") or 0.0)
        self.cache.put(key, {"content": content, "errors": errors})
        return content, errors

    def confirm(self, name_1: str, name_2: str) -> bool:
        """True only for a valid {"same": true}; a pair invalid on both attempts is not confirmed."""
        self.stats.pairs += 1
        messages = first_messages(self.prompt, name_1, name_2)
        content, errors = self._attempt(messages)
        same, parse_errors = (None, errors) if errors else parse(content)
        if same is None:
            self.stats.retried += 1
            retry = retry_messages(messages, self.prompt, parse_errors, self.settings.extract.retry_error_chars, WHAT)
            if content is not None:
                retry.insert(len(messages), {"role": "assistant", "content": content})
            content, errors = self._attempt(retry)
            same, parse_errors = (None, errors) if errors else parse(content)
        if same is None:
            self.stats.failed += 1
            self.stats.failures.extend(parse_errors)
            return False
        self.stats.confirmed += same
        return same


class ConfirmSetupError(Exception):
    """Arm C cannot start: the served model or Ollama version is not the frozen one. `kind` is `model` or
    `version`."""

    def __init__(self, kind: str, message: str) -> None:
        super().__init__(message)
        self.kind = kind


@dataclass
class ConfirmRun:
    confirmed: set[tuple[int, int]]
    stats: ConfirmStats
    ollama_version: str
    model_digest: str
    self_test: dict[str, Any] | None


def confirm_candidates(settings: Settings, client: ModelClient, prompt: FrozenText, candidates: list[Any],
                       cache: ReplyCache) -> ConfirmRun:
    """The arm C calls with the extraction stage's start checks; the caller holds the GPU lease.

    Unloads every resident model, checks the served Ollama version and model digest against `extract.stage`'s frozen
    values (ConfirmSetupError otherwise), runs the truncation self-test when there is a candidate, confirms each
    candidate's names once and unloads the model in `finally`. `candidates` are `canonicalise.Candidate`s."""
    from insightex.extract.calls import run_self_test

    st = settings.extract.stage
    model = settings.graph.canonicaliser.confirm_model
    try:
        for m in client.resident():
            client.unload(m["name"])
        version, digest = client.version(), client.digest(model)
        if model != st.model or digest != st.frozen_model_digest:
            raise ConfirmSetupError("model", f"the confirmation model must be the frozen extraction model ({st.model}, "
                                             f"digest {st.frozen_model_digest}); served {model} with digest {digest}")
        if version != st.frozen_ollama_version:
            raise ConfirmSetupError("version", f"Ollama is {version}, not the frozen {st.frozen_ollama_version}")
        self_test = run_self_test(client, settings, model) if candidates else None
        conf = Confirmer(settings, client, prompt, digest, cache)
        confirmed = {k.units for k in candidates if conf.confirm(*k.names)}
    finally:
        try:
            client.unload(model)
        except Exception as e:  # noqa: BLE001 - the unload must not hide the run's own error
            log.warning("arm C: unload of the confirmation model failed: %s", e)
    return ConfirmRun(confirmed, conf.stats, version, digest, self_test)
