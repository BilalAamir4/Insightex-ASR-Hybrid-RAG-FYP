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

Quote normalisation `quote_normalise` (applied to both the quote and the window text; the quote must then be a
substring of the window, and have at least `min_words` words):
  1. Unicode NFKC, then case-fold;
  2. Arabic-script letter variants folded to the Urdu forms Whisper writes: U+064A and U+0649 -> U+06CC (yeh),
     U+0643 -> U+06A9 (keheh);
  3. removed: Arabic diacritics (U+0610-U+061A, U+064B-U+065F, U+0670, U+06D6-U+06ED) and format characters (Cf,
     e.g. the zero-width non-joiner);
  4. every punctuation (P*) and symbol (S*) character becomes a space;
  5. whitespace runs collapse to one space; leading and trailing space is removed.
Words are the space-separated tokens after step 5. A quote longer than `max_chars` (before normalisation) or with no
words fails too.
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
QUOTE_NORMALISATION_VERSION = 1
_ARABIC_FOLD = {"ي": "ی", "ى": "ی", "ك": "ک"}
_ARABIC_MARKS = [(0x0610, 0x061A), (0x064B, 0x065F), (0x0670, 0x0670), (0x06D6, 0x06ED)]


def _is_arabic_mark(ch: str) -> bool:
    o = ord(ch)
    return any(a <= o <= b for a, b in _ARABIC_MARKS)


def quote_normalise(text: str) -> str:
    out = []
    for ch in unicodedata.normalize("NFKC", text).casefold():
        ch = _ARABIC_FOLD.get(ch, ch)
        cat = unicodedata.category(ch)
        if cat == "Cf" or _is_arabic_mark(ch):
            continue
        out.append(" " if cat[0] in ("P", "S") or ch.isspace() else ch)
    return " ".join("".join(out).split())


def check_quote(quote: str, window_text: str, min_words: int, max_chars: int) -> str | None:
    """None when the quote passes; otherwise the reason it fails."""
    if len(quote) > max_chars:
        return f"quote longer than {max_chars} characters"
    q = quote_normalise(quote)
    n = len(q.split())
    if n < min_words:
        return f"quote has {n} word(s), fewer than {min_words}"
    if q not in quote_normalise(window_text):
        return "quote not found in the window text"
    return None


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
    quote_failures: list[dict[str, str]] = field(default_factory=list)  # {label, reason}; no quote text


def _evidence_errors(item: dict[str, Any], where: str) -> list[str]:
    errors = []
    for i, c in enumerate(item.get("concepts") or []):
        if isinstance(c, dict) and not isinstance(c.get(EVIDENCE), str):
            errors.append(f"{where}.concepts[{i}]: `{EVIDENCE}` must be a string (one quote from the window)")
    return errors


def parse_reply_v2(content: str | None, error: str | None, plan: CallPlan, lecture_id: str,
                   grid: dict[int, WindowText], min_words: int, max_chars: int) -> dict[int, XiWindowOutcome]:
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
        unquoted, failures = 0, []
        if not structural and isinstance(item.get("concepts"), list):
            kept = []
            for c in item["concepts"]:
                reason = (check_quote(c[EVIDENCE], w.text, min_words, max_chars)
                          if isinstance(c, dict) else None)
                if reason is None:
                    kept.append(c)
                else:
                    unquoted += 1
                    failures.append({"label": str(c.get("label")), "reason": reason})
            item["concepts"] = kept
        dropped = drop_dangling(item)
        dropped_self = drop_self_relations(item)
        rec = {"window": {"lecture_id": lecture_id, "window_index": t, "start_s": w.start_s, "end_s": w.end_s}, **item}
        errors = structural + check_window_record(to_v1(rec), f"window {t}")
        out[t] = XiWindowOutcome(rec, errors, dropped, dropped_self, category="schema_invalid" if errors else None,
                                 dropped_unquoted=unquoted, quote_failures=failures)
    return out
