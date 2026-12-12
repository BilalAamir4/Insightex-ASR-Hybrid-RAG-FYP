"""The xi runner (ADR-0060): the harness loop with a pluggable parser, the production validity rule, the one retry with
errors, API arms without lease/self-test and never fresh, and the draft-prompt and acceptance guards."""

import json
from contextlib import nullcontext

import pytest

from insightex.core.config import load_settings
from insightex.extract import harness as h
from insightex.extract.calls import WindowText
from insightex.extract.xi import runner as xr
from insightex.extract.xi.__main__ import main as xi_main
from insightex.extract.xi.config import load_xi_config

TEXTS = {1: "Overfitting tab hota hai jab model training data ko yaad kar leta hai aur naye data par fail hota hai.",
         2: "Regularisation ek technique hai jo overfitting ko kam karti hai weights par penalty laga kar."}
WINDOWS = [WindowText(i, 30.0 * i, 30.0 * i + 30, t) for i, t in TEXTS.items()]


def record(i, concepts, relations=()):
    return {"window_index": i, "concepts": concepts, "relations": list(relations), "important": False, "cue": None,
            "is_recap": False}


class Fake:
    def __init__(self, respond, api=True):
        self.respond, self.api, self.calls = respond, api, []

    def digest(self, model):
        return ("gemini-api:" if self.api else "digest-") + model

    def version(self):
        return "fake"

    def chat(self, model, messages, fmt, num_ctx, num_predict):
        if fmt == h.SELF_TEST_FORMAT:
            from insightex.llm.ollama_client import PromptTooLong
            raise PromptTooLong(3000, num_ctx, "too long")
        user = json.loads(messages[1]["content"])
        attempt = 2 if len(messages) == 3 else 1
        self.calls.append({"messages": messages, "fmt": fmt, "attempt": attempt})
        return self.respond(user["windows"][0]["window_index"], attempt), {"prompt_eval_count": 1500,
                                                                           "eval_count": 60, "thoughts_count": 9}

    def resident(self):
        return []

    def unload(self, model):
        return True


def ctx_for(tmp_path, client, api=True):
    return h.RunContext(settings=load_settings(), client=client, cache=h.ReplyCache(tmp_path / "cache"),
                        translations=None, lease=lambda p: nullcontext(),
                        sampler=xr.NullSampler())


def test_e1_v1_self_relation_dropped_retry_carries_errors_and_cache_reused(tmp_path):
    cfg = load_xi_config()
    arm = cfg.arm("E1-gemini")
    prompts, frozen = xr.load_arm_prompts(load_settings(), cfg, arm, allow_draft=False)

    def respond(i, attempt):
        if i == 1:  # valid, plus a self-relation: dropped (production rule), not a window error
            return json.dumps({"windows": [record(1, [{"label": "overfitting", "aliases": []}],
                                                  [{"head": "overfitting", "type": "part_of", "tail": "overfitting"}])]})
        if attempt == 1:  # duplicate concept names: a v1 validator error, so the retry is sent with the error
            return json.dumps({"windows": [record(2, [{"label": "regularisation", "aliases": []},
                                                      {"label": "Regularisation", "aliases": []}])]})
        return json.dumps({"windows": [record(2, [{"label": "regularisation", "aliases": []}])]})

    fake = Fake(respond)
    doc, run, d2 = xr.run_xi_arm(ctx_for(tmp_path, fake), cfg, arm, prompts, frozen, "lec", WINDOWS, [1, 2])
    assert d2 is None and len(doc["windows"]) == 2 and run["totals"]["invalid_windows"] == 0
    assert run["totals"]["dropped_self_relations"] == 1 and run["totals"]["retried_windows"] == 1
    retry = next(c for c in fake.calls if c["attempt"] == 2)
    assert "is also a name of concept 'regularisation' (after normalisation)" in retry["messages"][2]["content"]
    assert retry["messages"][:2] == fake.calls[1]["messages"][:2]  # same unit: the first attempt's messages + errors
    assert run["truncate_self_test"]["skipped"] and run["xi"]["provider"] == "gemini"
    assert run["arm"]["schema"] == 1 and run["prompt_sha256"] == load_settings().extract.prompt_sha256
    n = len(fake.calls)
    xr.run_xi_arm(ctx_for(tmp_path, fake), cfg, arm, prompts, frozen, "lec", WINDOWS, [1, 2])
    assert len(fake.calls) == n  # second run: every reply from the cache, no API call


def test_e2_v2_schema_with_draft_prompt(tmp_path):
    cfg = load_xi_config()
    arm = cfg.arm("E2-v5")
    assert cfg.prompt_v5.sha256 == "521afb25bc117e5adc3985b677c04c4f2a83f6048bfeeca4796871f6e7818892"  # frozen
    draft = cfg.model_copy(update={"prompt_v5": cfg.prompt_v5.model_copy(update={"sha256": None})})
    with pytest.raises(xr.XiError, match="draft"):
        xr.load_arm_prompts(load_settings(), draft, arm, allow_draft=False)
    prompts, frozen = xr.load_arm_prompts(load_settings(), cfg, arm, allow_draft=False)
    assert frozen and "EVIDENCE" in prompts.extraction.text

    def respond(i, attempt):
        return json.dumps({"windows": [record(i, [
            {"label": "overfitting", "aliases": [], "evidence": TEXTS[i].split(".")[0][:60]},
            {"label": "neural network", "aliases": [], "evidence": "a neural network has many layers"}])]})

    fake = Fake(respond, api=False)
    doc, run, d2 = xr.run_xi_arm(ctx_for(tmp_path, fake, api=False), cfg, arm, prompts, frozen, "lec", WINDOWS, [1, 2])
    assert run["truncate_self_test"]["refused"] is True  # the Ollama self-test runs for a local arm
    assert run["totals"]["dropped_unquoted"] == 2 and d2["schema_version"] == 2
    assert all("evidence" in c for w in d2["windows"] for c in w["concepts"])
    assert all("evidence" not in c for w in doc["windows"] for c in w["concepts"])
    assert "evidence" in json.dumps(fake.calls[0]["fmt"])


def test_api_arm_never_fresh_and_unset_arm_refused():
    cfg, s = load_xi_config(), load_settings()
    with pytest.raises(xr.XiError, match="fresh"):
        xr.make_context(s, cfg, cfg.arm("E1-gemini"), Fake(lambda i, a: ""), fresh=True)
    e3 = cfg.arm("E3-context")
    assert (e3.prompt, e3.schema_, e3.context) == ("v2", 1, "previous")  # on A (E2 not adopted)
    with pytest.raises(xr.XiError, match="unset"):
        xr.load_arm_prompts(s, cfg, e3.model_copy(update={"prompt": None}), allow_draft=True)


def test_scored_run_refused_until_adr_accepted(capsys, monkeypatch):
    import insightex.extract.xi.__main__ as cli
    cfg = load_xi_config()
    assert cfg.adr_accepted is True and cfg.gemini.model == "gemini-3.6-flash"
    monkeypatch.setattr(cli, "load_xi_config", lambda: cfg.model_copy(update={"adr_accepted": False}))
    assert xi_main(["run", "--arm", "E1-gemini", "--lecture", "yt-YyXP7yCfOIU"]) == 2
    assert "not accepted" in capsys.readouterr().err


def test_production_and_harness_untouched_by_xi():
    """The frozen prompt v2 and the harness version are unchanged (ADR-0060 decision 3)."""
    assert h.HARNESS_VERSION == 8
    assert load_settings().extract.prompt_sha256 == "c7e061fce838d935c7335b01746fbec8c708f2d1f3845720c8e5728ac7154648"
