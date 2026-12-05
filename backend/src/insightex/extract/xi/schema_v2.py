"""Extraction schema v2 DRAFT (ADR-0060 decision 4, experiment E2): one evidence quote per concept. Not frozen.

v2 = v1 with one more required concept field, `evidence`: a quote copied from the window that shows the window
explaining the concept. Everything else (labels, aliases, relations, importance, `is_recap`, the 10-item caps and
every v1 validator rule) is unchanged. The v1 validator and both of its byte-identical copies are not touched:

- v1 readers keep working: `to_v1` drops `evidence`, and the runner writes `extraction.json` as a v1 document (so the
  M7 scorer reads E2 like any run) next to `extraction_v2.json` (schema_version 2, with the quotes);
- the quote check is a reply-handling rule, like the dangling-relation drop: a concept whose quote fails it is
  dropped and counted (`dropped_unquoted`), not a window error. The order per window record is: evidence field
  structure (missing or not a string: a schema error, so the window gets the one retry) -> quote check (drop) ->
  dangling relations (drop; relations of dropped concepts end here) -> self-relations (drop, the production rule of
  ADR-0055) -> the v1 validator on the projection. Each dropped item is counted once, under the first rule.

Quote check (revised at ADR-0060 acceptance, 2026-12-05; version 2):
  normalisation `quote_tokens`, applied to the quote and to the window text: Unicode NFKC; case-fold; every
  punctuation character (Unicode P*) becomes a space; whitespace runs collapse; tokens are the space-separated
  pieces. The quote passes when the longest common subsequence of its tokens and the window's tokens covers at least
  `min_token_share` (0.8) of the quote's tokens ("at least 80% of the quote's tokens appear in order in the
  window"). A quote with no tokens, or longer than `max_chars` raw characters, fails. The 12-word limit is in the
  prompt only.
"""

from __future__ import annotations

import copy
import json
import unicodedata
from dataclasses import dataclass, field
from typing import Any

from insightex.extract.calls import (
    CallPlan,
    WindowOutcome,
    WindowText,
    drop_dangling,
    drop_self_relations,
)
from insightex.extract.extraction_schema import check_window_record
from insightex.extract.prompts import extraction_format

SCHEMA_V2_VERSION = 2
EVIDENCE = "evidence"
QUOTE_NORMALISATION_VERSION = 4  # 4: outside every name in the window; 3: outside own name; 2: share; 1: substring


def quote_tokens(text: str) -> list[str]:
    chars = []
    for ch in unicodedata.normalize("NFKC", text).casefold():
        chars.append(" " if unicodedata.category(ch)[0] == "P" else ch)
    return "".join(chars).split()


def in_order_matches(quote: list[str], window: list[str]) -> int:
    """Length of the longest common subsequence of two token lists (tokens that appear in the same order)."""
    prev = [0] * (len(window) + 1)
    for q in quote:
        cur = [0] * (len(window) + 1)
        for k, w in enumerate(window, 1):
            cur[k] = prev[k - 1] + 1 if q == w else max(prev[k], cur[k - 1])
        prev = cur
    return prev[-1]


@dataclass(frozen=True)
class QuoteRule:
    min_token_share: float  # share of the quote's tokens that must appear in order in the window
    max_chars: int  # a longer raw quote fails
    min_tokens: int  # the quote's token count must be at least this
    min_tokens_outside_name: int  # quote tokens outside every concept name/alias in the window, not stopwords
    stopwords: frozenset[str]  # normalised tokens ignored when counting tokens outside the name


def window_name_tokens(concepts: list[Any]) -> frozenset[str]:
    """Tokens of every label and alias of every concept the reply lists for the window (before any drop)."""
    names: set[str] = set()
    for c in concepts:
        if isinstance(c, dict):
            for n in [c.get("label"), *(c.get("aliases") or [])]:
                if isinstance(n, str):
                    names.update(quote_tokens(n))
    return frozenset(names)


def outside_name_tokens(quote: list[str], names: frozenset[str], stopwords: frozenset[str]) -> int:
    """Quote tokens (counted with repeats) that are not name tokens and not stopwords."""
    return sum(1 for t in quote if t not in names and t not in stopwords)


def check_quote(quote: str, names: frozenset[str], window_text: str, rule: QuoteRule) -> tuple[list[str], float]:
    """(every rule the quote fails, in order too_long, no_tokens, too_short, name_only, below_share, empty when it
    passes; the in-order share of its tokens in the window). `names` = `window_name_tokens` of the window's concepts
    (Bilal 2026-12-05: a phrase naming two concepts of the window is evidence for neither)."""
    if len(quote) > rule.max_chars:
        return ["too_long"], 0.0
    q = quote_tokens(quote)
    if not q:
        return ["no_tokens"], 0.0
    reasons = []
    if len(q) < rule.min_tokens:
        reasons.append("too_short")
    if outside_name_tokens(q, names, rule.stopwords) < rule.min_tokens_outside_name:
        reasons.append("name_only")
    share = in_order_matches(q, quote_tokens(window_text)) / len(q)
    if share + 1e-12 < rule.min_token_share:
        reasons.append("below_share")
    return reasons, share


def extraction_format_v2(target_indices: list[int], max_chars: int) -> dict[str, Any]:
    """The v1 `format` (prompts.extraction_format, unchanged) with `evidence` added to every concept."""
    fmt = copy.deepcopy(extraction_format(target_indices))
    concept = fmt["properties"]["windows"]["items"]["properties"]["concepts"]["items"]
    concept["required"] = [*concept["required"], EVIDENCE]
    concept["properties"][EVIDENCE] = {"type": "string", "minLength": 1, "maxLength": max_chars}
    return fmt


def to_v1(record: dict[str, Any]) -> dict[str, Any]:
    out = dict(record)
    out["concepts"] = [{k: v for k, v in c.items() if k != EVIDENCE} if isinstance(c, dict) else c
                       for c in record.get("concepts", [])]
    return out


def to_v1_document(doc: dict[str, Any]) -> dict[str, Any]:
    return {**doc, "schema_version": 1, "windows": [to_v1(w) for w in doc["windows"]]}


@dataclass
class XiWindowOutcome(WindowOutcome):
    dropped_unquoted: int = 0
    quote_failures: list[dict[str, Any]] = field(default_factory=list)  # {label, reason, share}; no quote text
    quote_shares: list[float] = field(default_factory=list)  # in-order share of every quote, kept or not


def _evidence_errors(item: dict[str, Any], where: str) -> list[str]:
    errors = []
    for i, c in enumerate(item.get("concepts") or []):
        if isinstance(c, dict) and not isinstance(c.get(EVIDENCE), str):
            errors.append(f"{where}.concepts[{i}]: `{EVIDENCE}` must be a string (one quote from the window)")
    return errors


def parse_reply_v2(content: str | None, error: str | None, plan: CallPlan, lecture_id: str,
                   grid: dict[int, WindowText], rule: QuoteRule) -> dict[int, XiWindowOutcome]:
    if content is None:
        return {t: XiWindowOutcome(None, [error or "no reply"]) for t in plan.targets}
    try:
        obj = json.loads(content)
    except ValueError as e:
        return {t: XiWindowOutcome(None, [f"reply is not JSON: {e}"], category="not_json") for t in plan.targets}
    items = obj.get("windows") if isinstance(obj, dict) else None
    if not isinstance(items, list):
        return {t: XiWindowOutcome(None, ["reply has no `windows` list"], category="missing_record")
                for t in plan.targets}
    by_index: dict[int, list[dict[str, Any]]] = {}
    for item in items:
        if isinstance(item, dict) and isinstance(item.get("window_index"), int):
            by_index.setdefault(item["window_index"], []).append(item)
    out = {}
    for t in plan.targets:
        found = by_index.get(t, [])
        if len(found) != 1:
            out[t] = XiWindowOutcome(None, [f"reply has {len(found)} records for window {t}"],
                                     category="missing_record")
            continue
        item = {k: v for k, v in found[0].items() if k != "window_index"}
        w = grid[t]
        structural = _evidence_errors(item, f"window {t}")
        unquoted, failures, shares = 0, [], []
        if not structural and isinstance(item.get("concepts"), list):
            kept = []
            names = window_name_tokens(item["concepts"])
            for c in item["concepts"]:
                if not isinstance(c, dict):
                    kept.append(c)
                    continue
                reasons, share = check_quote(c[EVIDENCE], names, w.text, rule)
                shares.append(round(share, 4))
                if not reasons:
                    kept.append(c)
                else:
                    unquoted += 1
                    failures.append({"label": str(c.get("label")), "reason": reasons[0], "reasons": reasons,
                                     "share": round(share, 4)})
            item["concepts"] = kept
        dropped = drop_dangling(item)
        dropped_self = drop_self_relations(item)
        rec = {"window": {"lecture_id": lecture_id, "window_index": t, "start_s": w.start_s, "end_s": w.end_s}, **item}
        errors = structural + check_window_record(to_v1(rec), f"window {t}")
        out[t] = XiWindowOutcome(rec, errors, dropped, dropped_self, category="schema_invalid" if errors else None,
                                 dropped_unquoted=unquoted, quote_failures=failures,
                                 quote_shares=shares)
    return out
