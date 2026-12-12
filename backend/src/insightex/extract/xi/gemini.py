"""Gemini API client behind the M7 harness's `ModelClient` protocol (ADR-0060 decision 2, E1 diagnostic only).

The harness builds the request (frozen prompt, user message, JSON Schema `format`, retry template) exactly as for
Gemma; this client only translates it to Gemini's REST `generateContent` and maps the reply back:

- messages: a `system` message becomes `systemInstruction`; consecutive `user` messages (the retry appends one after
  the first) are merged into one `user` content with one part each, in order;
- `format` is sent unchanged as `generationConfig.responseJsonSchema` with `responseMimeType: application/json`.
  Gemini ignores keywords it does not support (for example minLength/maxLength); the harness validates every reply
  locally with the same validator as for Gemma, so a reply that breaks one of them is invalid exactly as there;
- temperature and seed from the `ollama:` settings (0 and 42), as for Gemma. Thinking cannot be turned off on
  gemini-3.8-flash; `thinkingLevel` is set to the lowest accepted level (config) and thought tokens are logged;
- output cap: `maxOutputTokens` = num_predict + `thinking_token_allowance`, so thinking cannot use up the visible
  allowance; a reply whose visible output (`candidatesTokenCount`) exceeds num_predict, or that stops with
  MAX_TOKENS, raises OutputTruncated, as `done_reason: length` does for Gemma (ADR-0049 decision 4);
- num_ctx: Gemini never truncates a prompt silently, so the harness's post-call check (prompt_eval_count +
  num_predict > num_ctx) is the guard; `promptTokenCount` is reported as `prompt_eval_count`;
- any other finish reason (SAFETY, RECITATION, ...) returns an empty content with the reason in the metrics, so the
  attempt is invalid (`not_json`) and gets the one retry, with the reason visible in calls.jsonl.

HTTP 429/5xx and connection errors are retried with exponential backoff (`transport_retries`); these are not harness
attempts. Every HTTP call appends one line (tokens, finish reason, model version, timing; never text or the key) to
the usage log. The key is read from the environment or the git-ignored repo-root `.env`; it is sent only in the
`x-goog-api-key` header and never logged.
"""

from __future__ import annotations

import datetime as dt
import json
import logging
import os
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx

from insightex.core.config import Settings, repo_root
from insightex.extract.xi.config import GeminiCfg
from insightex.llm.ollama_client import OutputTruncated

log = logging.getLogger(__name__)

RETRYABLE_STATUS = frozenset({429, 500, 502, 503, 504})
CLIENT_VERSION = 1  # bump when the request translation changes (recorded by version(), so it reaches run.json)


class GeminiError(RuntimeError):
    """A Gemini call failed for a reason that is not about the window (auth, bad request, retries used up)."""


class GeminiQuotaExhausted(GeminiError):
    """HTTP 429 naming a per-day quota: no retry can succeed before the reset, so the run stops at once (every reply
    already received stays in the reply cache, and a later run resumes from it)."""


def _daily_quota(r: httpx.Response) -> str | None:
    """The quotaId of a 429's per-day quota violation (e.g. GenerateRequestsPerDayPerProjectPerModel-FreeTier)."""
    try:
        details = (r.json().get("error") or {}).get("details") or []
    except ValueError:
        return None
    for d in details:
        for v in d.get("violations") or []:
            if "PerDay" in str(v.get("quotaId", "")):
                return str(v["quotaId"])
    return None


def read_api_key(env_name: str, environ: dict[str, str] | None = None, dotenv: Path | None = None) -> str:
    """The key from the environment, else from `NAME=value` in the repo-root .env. Raises GeminiError if absent."""
    environ = os.environ if environ is None else environ
    if environ.get(env_name):
        return environ[env_name].strip()
    dotenv = dotenv or repo_root() / ".env"
    if dotenv.is_file():
        for line in dotenv.read_text(encoding="utf-8").splitlines():
            name, sep, value = line.strip().partition("=")
            if sep and name.strip().removeprefix("export ").strip() == env_name:
                value = value.strip().strip('"').strip("'")
                if value:
                    return value
    raise GeminiError(f"no API key: set {env_name} in the environment or in the git-ignored .env")


def to_gemini_request(messages: list[dict], format_schema: dict, num_predict: int, cfg: GeminiCfg,
                      temperature: float, seed: int) -> dict[str, Any]:
    system = [m["content"] for m in messages if m["role"] == "system"]
    contents: list[dict[str, Any]] = []
    for m in messages:
        if m["role"] == "system":
            continue
        role = "model" if m["role"] == "assistant" else "user"
        if contents and contents[-1]["role"] == role:
            contents[-1]["parts"].append({"text": m["content"]})
        else:
            contents.append({"role": role, "parts": [{"text": m["content"]}]})
    body: dict[str, Any] = {
        "contents": contents,
        "generationConfig": {
            "temperature": temperature,
            "seed": seed,
            "maxOutputTokens": num_predict + cfg.thinking_token_allowance,
            "responseMimeType": "application/json",
            "responseJsonSchema": format_schema,
            "thinkingConfig": {"thinkingLevel": cfg.thinking_level},
        },
    }
    if system:
        body["systemInstruction"] = {"parts": [{"text": "\n\n".join(system)}]}
    return body


def parse_gemini_reply(data: dict[str, Any], num_predict: int, num_ctx: int, wall_s: float) -> tuple[str, dict]:
    """(visible content, metrics in the harness's shape). Raises OutputTruncated for a MAX_TOKENS stop or a visible
    output over num_predict."""
    usage = data.get("usageMetadata") or {}
    cands = data.get("candidates") or []
    cand = cands[0] if cands else {}
    finish = cand.get("finishReason") or ("BLOCKED:" + str((data.get("promptFeedback") or {}).get("blockReason")))
    parts = (cand.get("content") or {}).get("parts") or []
    content = "".join(p.get("text", "") for p in parts if not p.get("thought"))
    out_n = int(usage.get("candidatesTokenCount") or 0)
    metrics = {
        "prompt_eval_count": int(usage.get("promptTokenCount") or 0),
        "eval_count": out_n,
        "thoughts_count": int(usage.get("thoughtsTokenCount") or 0),
        "total_token_count": int(usage.get("totalTokenCount") or 0),
        "eval_duration_s": wall_s,  # API: no separate decode time; tokens/s is visible tokens over wall time
        "tokens_per_sec": out_n / wall_s if wall_s else 0.0,
        "total_duration_s": wall_s,
        "load_duration_s": 0.0,
        "done_reason": {"STOP": "stop", "MAX_TOKENS": "length"}.get(finish, finish),
        "finish_reason": finish,
        "num_ctx": num_ctx,
        "model_version": data.get("modelVersion"),
        "response_id": data.get("responseId"),
    }
    if finish == "MAX_TOKENS" or out_n > num_predict:
        raise OutputTruncated(out_n, num_predict)
    if finish != "STOP":
        log.warning("gemini finish reason %s: attempt counted invalid", finish)
        return "", metrics
    return content, metrics


class GeminiModelClient:
    """`ModelClient` for the harness (digest, version, chat, resident, unload)."""

    def __init__(self, settings: Settings, cfg: GeminiCfg, usage_log: Path, api_key: str | None = None,
                 transport: httpx.BaseTransport | None = None, sleep: Callable[[float], None] = time.sleep,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.settings, self.cfg, self.usage_log = settings, cfg, usage_log
        self._key = api_key if api_key is not None else read_api_key(cfg.api_key_env)
        self._transport, self._sleep, self._clock = transport, sleep, clock
        self._last = -1e9
        self._lock = threading.Lock()

    # the harness puts digest() into every cache key and run.json: an API model has no weights digest, so the exact
    # model code stands in for it (the served `modelVersion` is recorded per call in the metrics)
    def digest(self, model: str) -> str:
        return f"gemini-api:{model}"

    def version(self) -> str:
        return f"gemini-api {self.cfg.base_url.rsplit('/', 1)[-1]} client {CLIENT_VERSION}"

    def resident(self) -> list[dict[str, Any]]:
        return []

    def unload(self, model: str) -> bool:
        return True

    def chat(self, model: str, messages: list[dict], format_schema: dict, num_ctx: int,
             num_predict: int) -> tuple[str, dict[str, Any]]:
        o = self.settings.ollama
        body = to_gemini_request(messages, format_schema, num_predict, self.cfg, o.temperature, o.seed)
        url = f"{self.cfg.base_url.rstrip('/')}/models/{model}:generateContent"
        data, wall = self._post(url, body, model)
        return parse_gemini_reply(data, num_predict, num_ctx, wall)

    def _post(self, url: str, body: dict, model: str) -> tuple[dict[str, Any], float]:
        wait = self.cfg.backoff_initial_s
        last_error = ""
        for http_attempt in range(1, self.cfg.transport_retries + 2):
            with self._lock:
                gap = self._clock() - self._last
                if gap < self.cfg.min_interval_s:
                    self._sleep(self.cfg.min_interval_s - gap)
                self._last = self._clock()
            t0 = self._clock()
            status, last_error = None, ""
            try:
                with httpx.Client(timeout=self.cfg.request_timeout_s, transport=self._transport) as c:
                    r = c.post(url, json=body, headers={"x-goog-api-key": self._key})
                status = r.status_code
            except httpx.TransportError as e:
                last_error = f"{type(e).__name__}"
            wall = self._clock() - t0
            if status == 200:
                data = r.json()
                self._log(model, http_attempt, status, wall, data)
                return data, wall
            if status is not None:
                last_error = f"HTTP {status}: {_error_message(r)}"
            self._log(model, http_attempt, status, wall, None, last_error)
            if status == 429 and (quota := _daily_quota(r)):
                raise GeminiQuotaExhausted(f"Gemini daily quota used up ({quota}); stopped without retrying")
            if status is not None and status not in RETRYABLE_STATUS:
                raise GeminiError(f"Gemini {last_error}")
            if http_attempt <= self.cfg.transport_retries:
                self._sleep(min(wait, self.cfg.backoff_max_s))
                wait *= 2
        raise GeminiError(f"Gemini call failed after {self.cfg.transport_retries + 1} tries: {last_error}")

    def _log(self, model: str, http_attempt: int, status: int | None, wall: float, data: dict | None,
             error: str = "") -> None:
        usage = (data or {}).get("usageMetadata") or {}
        cand = ((data or {}).get("candidates") or [{}])[0]
        line = {"at": dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"), "model": model,
                "model_version": (data or {}).get("modelVersion"), "http_attempt": http_attempt, "status": status,
                "error": error or None, "wall_s": round(wall, 3), "finish_reason": cand.get("finishReason"),
                "prompt_tokens": usage.get("promptTokenCount"), "output_tokens": usage.get("candidatesTokenCount"),
                "thought_tokens": usage.get("thoughtsTokenCount"), "total_tokens": usage.get("totalTokenCount")}
        self.usage_log.parent.mkdir(parents=True, exist_ok=True)
        with self.usage_log.open("a", encoding="utf-8") as f:
            f.write(json.dumps(line) + "\n")


def _error_message(r: httpx.Response) -> str:
    """Gemini's error message (never the request, which holds no key anyway), cut to 300 characters."""
    try:
        msg = (r.json().get("error") or {}).get("message", "")
    except ValueError:
        msg = r.text
    return str(msg)[:300]
