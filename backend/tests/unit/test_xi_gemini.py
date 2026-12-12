"""Gemini client for the E1 diagnostic (ADR-0060): request translation, reply mapping, transport retries, key handling.
No network: httpx.MockTransport stands in for the API."""

import json

import httpx
import pytest

from insightex.core.config import load_settings
from insightex.extract.xi import gemini as g
from insightex.extract.xi.config import load_xi_config
from insightex.llm.ollama_client import OutputTruncated

KEY = "test-key-not-real"


def reply(text='{"windows": []}', finish="STOP", out=12, prompt=900, thoughts=30):
    return {"candidates": [{"content": {"parts": [{"text": "thinking...", "thought": True}, {"text": text}]},
                            "finishReason": finish}],
            "usageMetadata": {"promptTokenCount": prompt, "candidatesTokenCount": out, "thoughtsTokenCount": thoughts,
                              "totalTokenCount": prompt + out + thoughts},
            "modelVersion": "gemini-3.8-flash-001", "responseId": "r1"}


def client(tmp_path, handler, **kw):
    cfg = load_xi_config()
    return g.GeminiModelClient(load_settings(), cfg.gemini, tmp_path / "usage.jsonl", api_key=KEY,
                               transport=httpx.MockTransport(handler), sleep=lambda s: None, **kw)


MESSAGES = [{"role": "system", "content": "SYS"}, {"role": "user", "content": "U1"},
            {"role": "user", "content": "RETRY"}]


def test_request_translation_merges_user_turns_and_keeps_format():
    cfg = load_xi_config().gemini
    fmt = {"type": "object", "properties": {"windows": {"type": "array"}}}
    body = g.to_gemini_request(MESSAGES, fmt, 1024, cfg, 0.0, 42)
    assert body["systemInstruction"] == {"parts": [{"text": "SYS"}]}
    assert body["contents"] == [{"role": "user", "parts": [{"text": "U1"}, {"text": "RETRY"}]}]
    gc = body["generationConfig"]
    assert gc["responseJsonSchema"] == fmt and gc["responseMimeType"] == "application/json"
    assert gc["temperature"] == 0.0 and gc["seed"] == 42
    assert gc["maxOutputTokens"] == 1024 + cfg.thinking_token_allowance
    assert gc["thinkingConfig"] == {"thinkingLevel": cfg.thinking_level}


def test_reply_mapping_drops_thought_parts_and_maps_counts():
    content, m = g.parse_gemini_reply(reply(), 1024, 8192, 2.0)
    assert content == '{"windows": []}'
    assert m["prompt_eval_count"] == 900 and m["eval_count"] == 12 and m["thoughts_count"] == 30
    assert m["done_reason"] == "stop" and m["model_version"] == "gemini-3.8-flash-001"


@pytest.mark.parametrize("kw", [{"finish": "MAX_TOKENS"}, {"out": 1025}])
def test_truncation_is_output_truncated(kw):
    with pytest.raises(OutputTruncated):
        g.parse_gemini_reply(reply(**kw), 1024, 8192, 1.0)


def test_other_finish_reason_is_an_empty_invalid_attempt():
    content, m = g.parse_gemini_reply(reply(finish="SAFETY"), 1024, 8192, 1.0)
    assert content == "" and m["finish_reason"] == "SAFETY"


def test_transport_retry_then_success_and_usage_log_has_no_text_or_key(tmp_path):
    seen = []

    def handler(request):
        seen.append(request)
        assert request.headers["x-goog-api-key"] == KEY and KEY not in str(request.url)
        return httpx.Response(429, json={"error": {"message": "quota"}}) if len(seen) == 1 else \
            httpx.Response(200, json=reply())

    c = client(tmp_path, handler)
    content, _ = c.chat("gemini-3.8-flash", MESSAGES, {"type": "object"}, 8192, 1024)
    assert content == '{"windows": []}' and len(seen) == 2
    assert seen[0].url.path.endswith("/models/gemini-3.8-flash:generateContent")
    log = (tmp_path / "usage.jsonl").read_text()
    assert [json.loads(x)["status"] for x in log.splitlines()] == [429, 200]
    assert KEY not in log and "SYS" not in log and "windows" not in log


def test_non_retryable_error_raises_without_the_key(tmp_path):
    c = client(tmp_path, lambda r: httpx.Response(400, json={"error": {"message": "bad schema"}}))
    with pytest.raises(g.GeminiError) as e:
        c.chat("m", MESSAGES, {}, 8192, 1024)
    assert "bad schema" in str(e.value) and KEY not in str(e.value)


def test_retries_used_up(tmp_path):
    c = client(tmp_path, lambda r: httpx.Response(503, json={}))
    with pytest.raises(g.GeminiError, match="after"):
        c.chat("m", MESSAGES, {}, 8192, 1024)


def quota_429(quota_id):
    return httpx.Response(429, json={"error": {"message": "quota", "details": [
        {"@type": "type.googleapis.com/google.rpc.QuotaFailure", "violations": [{"quotaId": quota_id}]}]}})


def test_daily_quota_stops_at_once_without_retrying(tmp_path):
    seen = []
    c = client(tmp_path, lambda r: seen.append(1) or quota_429("GenerateRequestsPerDayPerProjectPerModel-FreeTier"))
    with pytest.raises(g.GeminiQuotaExhausted, match="PerDay"):
        c.chat("m", MESSAGES, {}, 8192, 1024)
    assert len(seen) == 1  # one request, no backoff retries


def test_per_minute_quota_is_retried(tmp_path):
    replies = iter([quota_429("GenerateRequestsPerMinutePerProjectPerModel-FreeTier"), httpx.Response(200, json=reply())])
    c = client(tmp_path, lambda r: next(replies))
    assert c.chat("m", MESSAGES, {}, 8192, 1024)[0]


def test_protocol_methods(tmp_path):
    c = client(tmp_path, lambda r: httpx.Response(200, json=reply()))
    assert c.digest("gemini-3.8-flash") == "gemini-api:gemini-3.8-flash"
    assert c.resident() == [] and c.unload("x") is True and "gemini-api" in c.version()


def test_read_api_key_env_then_dotenv(tmp_path):
    assert g.read_api_key("K", {"K": "abc"}, tmp_path / ".env") == "abc"
    (tmp_path / ".env").write_text('OTHER=1\nexport K="from-file"\n')
    assert g.read_api_key("K", {}, tmp_path / ".env") == "from-file"
    with pytest.raises(g.GeminiError):
        g.read_api_key("MISSING", {}, tmp_path / ".env")


def test_dotenv_is_git_ignored():
    import subprocess

    from insightex.core.config import repo_root
    r = subprocess.run(["git", "check-ignore", "-q", ".env"], cwd=repo_root(), check=False)
    assert r.returncode == 0, "the repo-root .env (API keys) must be git-ignored"
