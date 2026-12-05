"""Settings of the extraction-improvement experiments, read from config/xi_experiments.yaml (ADR-0060).

A separate file (like config/m7_arms.yaml) so this round changes neither core/config.py nor the production `extract:`
keys. Relative paths are under the repo root; null cache paths fall under `paths.data_dir`.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field

from insightex.core.config import Settings, repo_root

DEFAULT_FILE = "config/xi_experiments.yaml"


class _S(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class GeminiCfg(_S):
    model: str
    base_url: str
    api_key_env: str
    thinking_level: str
    thinking_token_allowance: int
    request_timeout_s: float
    transport_retries: int
    backoff_initial_s: float
    backoff_max_s: float
    min_interval_s: float


class PathsCfg(_S):
    cache_dir: Path | None
    usage_log: Path | None
    evidence_dir: Path


class PromptV5Cfg(_S):
    file: Path
    sha256: str | None


class QuoteCfg(_S):
    min_token_share: float
    min_tokens: int
    min_tokens_outside_name: int
    stopwords: list[str]
    max_chars: int


class LenientCfg(_S):
    approved: bool
    method: Literal["lexical", "cosine"]
    model_repo: str
    model_revision: str
    threshold: float | None


class AdoptionCfg(_S):
    approved: bool
    min_pooled_f1_gain: float
    max_lecture_tp_loss: int
    max_pooled_recall_drop: float | None
    require_all_valid: bool


class XiArm(_S):
    """One arm. The harness's `_run_record` reads `comparison`, `model`, `input` and `model_dump()` from it."""
    name: str
    experiment: Literal["A", "E1", "E2", "E3"]
    provider: Literal["ollama", "gemini"]
    model: str | None
    prompt: Literal["v2", "v5"] | None
    schema_: Literal[1, 2] | None = Field(alias="schema")
    context: Literal["none", "previous"]
    input: Literal["original"] = "original"
    batch_k: int = 1

    @property
    def comparison(self) -> str:
        return self.experiment

    def missing(self) -> list[str]:
        return [k for k, v in (("prompt", self.prompt), ("schema", self.schema_)) if v is None]


class XiConfig(_S):
    adr_accepted: bool
    gemini: GeminiCfg
    paths: PathsCfg
    prompt_v5: PromptV5Cfg
    evidence_quote: QuoteCfg
    lenient_rule: LenientCfg
    adoption: AdoptionCfg
    arms: list[XiArm]

    def arm(self, name: str) -> XiArm:
        found = [a for a in self.arms if a.name == name]
        if not found:
            raise ValueError(f"no arm {name!r}; arms: {[a.name for a in self.arms]}")
        a = found[0]
        return a.model_copy(update={"model": self.gemini.model}) if a.provider == "gemini" and a.model is None else a

    def cache_dir(self, settings: Settings) -> Path:
        return _abs(self.paths.cache_dir) if self.paths.cache_dir else settings.paths.data_dir / "eval_cache" / "xi"

    def usage_log(self, settings: Settings) -> Path:
        return _abs(self.paths.usage_log) if self.paths.usage_log else self.cache_dir(settings) / "gemini_usage.jsonl"

    def evidence_dir(self) -> Path:
        return _abs(self.paths.evidence_dir)

    def prompt_v5_file(self) -> Path:
        return _abs(self.prompt_v5.file)


def _abs(p: Path) -> Path:
    p = Path(p)
    return p if p.is_absolute() else repo_root() / p


def load_xi_config(path: Path | None = None) -> XiConfig:
    path = path or repo_root() / DEFAULT_FILE
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    cfg = XiConfig.model_validate(data)
    for p in (cfg.paths.cache_dir, cfg.paths.usage_log):
        if p is not None and str(_abs(p)).startswith("/mnt/"):
            raise ValueError(f"{p}: xi caches must not live under /mnt/ (CLAUDE.md)")
    return cfg
