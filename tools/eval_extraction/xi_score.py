"""Pooled scoring for the extraction-improvement experiments (ADR-0060 decisions 5 to 7). Standalone tool: it never
imports backend/; it reuses tools/label_concepts (matching, scoring, extraction_schema) and reads
config/xi_experiments.yaml for the adoption thresholds and the lenient rule.

  score     --name ARM --run LECTURE=RUN_DIR (three times, one per dev lecture) [--lenient] [--out FILE]
            Primary: the ADR-0048 string rule (one-to-one), micro concept P/R/F1 pooled over the 108 dev windows,
            with a per-lecture breakdown; concepts per window (model and gold); validity per lecture (every gold
            window valid after one retry). No adjudication. `--lenient` adds the secondary score and is refused
            until `lenient_rule.approved` is true and its threshold is set.
  compare   --current SCORE.json --candidate SCORE.json [--out FILE]
            The adoption rule (decision 7). Prints "PROPOSED, not approved" until `adoption.approved` is true.
  calibrate [--out FILE]
            Gold-only evidence for the lenient rule (L1 lexical counts, L2 cosine distribution): BGE-M3 cosine of same-concept name pairs (a gold label and
            its gold aliases) and of different-concept label pairs within each lecture's gold. Reads no model output.

A run directory holds `extraction.json` (schema v1) and `run.json` (run_version 1), as the M7 harness, the xi runner
and the fresh-lecture baseline adapter write them. Shell output is counts and scores only, no labels.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import unicodedata
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools" / "label_concepts"))

import yaml
from matching import WindowScore, f1, match_window, micro, ratio
from scoring import arm_validity, load_arm_run, load_gold

LABELS = REPO / "tools" / "label_concepts" / "labels"
CONFIG = REPO / "config" / "xi_experiments.yaml"
# the three frozen dev golds (ADR-0060 decision 5): lecture -> (gold file, frozen sha256, short name)
DEV_SET = {
    "sha256-de27cb67c2acbedebd0c2c7416932b8a": (
        "gold_v2_1.json", "53248bbb4187c84737dc1fd48867d96eec5ef39c55fd887a2fbc0b6310ea7d2c", "day4"),
    "yt-5vqk6HnITko": (
        "gold.json", "8c92dd27706ec4d7e19514f7d2653515ff0a683342df8d34deed03ff11fe23f7", "heldout"),
    "yt-YyXP7yCfOIU": (
        "gold.json", "fa801e4e88e75cef898d6a0066274a18ee723d940a82b7c9f7bee34bfa298ffe", "fresh"),
}
SCORE_VERSION = 1
LENIENT_TEXT_VERSION = 1


def load_config() -> dict[str, Any]:
    return yaml.safe_load(CONFIG.read_text(encoding="utf-8"))


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def load_dev_gold(lecture_id: str, labels_dir: Path = LABELS, check_hash: bool = True) -> dict[str, Any]:
    name, frozen, _ = DEV_SET[lecture_id]
    path = labels_dir / lecture_id / name
    if check_hash and sha256_file(path) != frozen:
        raise SystemExit(f"{path}: sha256 is not the frozen {frozen[:12]}…; frozen gold must not change")
    return load_gold(path, lecture_id)


# -- lenient rule (secondary, ADR-0060 decision 6) ------------------------------------------------------------------


def embed_text(name: str) -> str:
    """Text embedded for a name: NFKC, case-folded, whitespace collapsed (punctuation kept; the model reads it)."""
    return " ".join(unicodedata.normalize("NFKC", name).casefold().split())


LEXICAL_VERSION = 1
LEXICAL_STOP = frozenset({"a", "an", "the", "of"})


def lexical_tokens(name: str) -> tuple[str, ...]:
    """Lexical lenient key (rule L1): NFKC, case-fold, every punctuation/symbol character a space; drop the tokens
    a, an, the, of; a token of 4+ letters ending in a single "s" (not "ss") loses it; tokens sorted (word order
    ignored)."""
    chars = []
    for ch in unicodedata.normalize("NFKC", name).casefold():
        chars.append(" " if unicodedata.category(ch)[0] in ("P", "S", "Z") or ch.isspace() else ch)
    toks = []
    for t in "".join(chars).split():
        if t in LEXICAL_STOP:
            continue
        if len(t) >= 4 and t.endswith("s") and not t.endswith("ss"):
            t = t[:-1]
        toks.append(t)
    return tuple(sorted(toks))


def acronym_of(name: str) -> str | None:
    """Initials of a name of 2+ tokens (before sorting, stop words dropped), e.g. "support vector machine" -> "svm"."""
    chars = [" " if unicodedata.category(ch)[0] in ("P", "S", "Z") or ch.isspace() else ch
             for ch in unicodedata.normalize("NFKC", name).casefold()]
    toks = [t for t in "".join(chars).split() if t not in LEXICAL_STOP]
    return "".join(t[0] for t in toks) if len(toks) >= 2 else None


def lexical_match(a_names: list[str], b_names: list[str]) -> bool:
    """L1: some name of one concept equals some name of the other by `lexical_tokens`, or one side's single-token
    name of 2-6 Latin letters is the other side's `acronym_of`."""
    ka = {lexical_tokens(n) for n in a_names}
    kb = {lexical_tokens(n) for n in b_names}
    if (ka & kb) - {()}:
        return True
    for xs, ys in ((a_names, b_names), (b_names, a_names)):
        singles = {k[0] for k in (lexical_tokens(n) for n in xs) if len(k) == 1 and k[0].isascii()
                   and k[0].isalpha() and 2 <= len(k[0]) <= 6}
        if singles & {acronym_of(n) for n in ys}:
            return True
    return False


class Encoder:
    """BGE-M3 dense, CPU fp32, L2-normalised, from the offline HF cache at the pinned revision; memoised by text."""

    def __init__(self, repo: str, revision: str) -> None:
        from sentence_transformers import SentenceTransformer

        self.model = SentenceTransformer(repo, revision=revision, device="cpu", local_files_only=True)
        self.memo: dict[str, Any] = {}

    def vectors(self, texts: list[str]) -> list[Any]:
        todo = [t for t in dict.fromkeys(texts) if t not in self.memo]
        if todo:
            for t, v in zip(todo, self.model.encode(todo, batch_size=32, normalize_embeddings=True,
                                                    show_progress_bar=False), strict=True):
                self.memo[t] = v
        return [self.memo[t] for t in texts]


def names(concept: dict[str, Any]) -> list[str]:
    return [embed_text(n) for n in [concept["label"], *concept.get("aliases", [])] if embed_text(n)]


def lenient_extra(score: WindowScore, similarity, threshold: float) -> list[tuple[str, str, float]]:
    """Extra one-to-one pairs among the concepts the string rule left unmatched in one window. `similarity(p, r)`
    scores a (model concept, gold concept) pair; pairs at or above `threshold` are taken greedily, highest first,
    ties by model order then gold order."""
    preds, refs = score.unmatched_pred, score.unmatched_ref
    cands = []
    for i, p in enumerate(preds):
        for j, r in enumerate(refs):
            sim = similarity(p, r)
            if sim >= threshold:
                cands.append((-sim, i, j))
    cands.sort()
    used_p, used_r, out = set(), set(), []
    for neg, i, j in cands:
        if i in used_p or j in used_r:
            continue
        used_p.add(i)
        used_r.add(j)
        out.append((preds[i]["label"], refs[j]["label"], -neg))
    return out


def lexical_similarity(p: dict[str, Any], r: dict[str, Any]) -> float:
    raw = lambda c: [c["label"], *c.get("aliases", [])]
    return 1.0 if lexical_match(raw(p), raw(r)) else 0.0


def cosine_similarity_fn(encode):
    """L2 (alternative, not recommended): highest BGE-M3 cosine over (model name) x (gold name)."""
    def sim(p: dict[str, Any], r: dict[str, Any]) -> float:
        return max(float(a @ b) for a in encode(names(p)) for b in encode(names(r)))
    return sim


# -- score ----------------------------------------------------------------------------------------------------------


EMPTY = {"concepts": [], "relations": [], "important": False, "cue": None}


def score_lecture(run_dir: Path, lecture_id: str, gold: dict[str, Any], similarity=None,
                  threshold: float | None = None) -> dict[str, Any]:
    arm = load_arm_run(DEV_SET[lecture_id][2], run_dir)
    validity = arm_validity(arm, gold)
    records = {r["window"]["window_index"]: r for r in arm.doc["windows"]} if not validity["schema_errors"] else {}
    scores = [match_window(records.get(g["window"]["window_index"], EMPTY), g, g["window"]["window_index"], None)
              for g in gold["windows"]]
    m = micro(scores)["concept"]
    out = {"lecture_id": lecture_id, "run_dir": str(run_dir), "extraction_sha256": arm.doc_sha256,
           "run_sha256": arm.run_sha256, "valid": validity["valid"],
           "invalid_windows": len(validity["invalid_windows"]) + len(validity["missing_windows"]),
           "retried_windows": len(validity["retried_windows"]), "windows": len(scores),
           "string_rule": m,
           "concepts_per_window": {"model": ratio(m["pred"], len(scores)), "gold": ratio(m["ref"], len(scores))},
           "per_window": [{"window_index": s.window_index, "tp": s.concept_tp, "pred": s.concept_pred,
                           "ref": s.concept_ref} for s in scores]}
    if similarity is not None:
        extra = sum(len(lenient_extra(s, similarity, threshold)) for s in scores)
        tp = m["tp"] + extra
        out["lenient"] = {"tp": tp, "pred": m["pred"], "ref": m["ref"], "extra_over_string_rule": extra,
                          "precision": ratio(tp, m["pred"]), "recall": ratio(tp, m["ref"]),
                          "f1": f1(tp, m["pred"], m["ref"])}
    return out


def pool(per: list[dict[str, Any]], key: str) -> dict[str, Any]:
    tp = sum(p[key]["tp"] for p in per)
    pred = sum(p[key]["pred"] for p in per)
    ref = sum(p[key]["ref"] for p in per)
    return {"tp": tp, "pred": pred, "ref": ref, "precision": ratio(tp, pred), "recall": ratio(tp, ref),
            "f1": f1(tp, pred, ref)}


def cmd_score(args: argparse.Namespace) -> int:
    runs = dict(_pair(s) for s in args.run)
    if set(runs) != set(DEV_SET):
        raise SystemExit(f"--run is needed once for each dev lecture: {sorted(DEV_SET)}")
    similarity = threshold = None
    lenient_cfg = load_config()["lenient_rule"]
    if args.lenient:
        if not lenient_cfg["approved"]:
            raise SystemExit("the lenient rule is not approved (config/xi_experiments.yaml lenient_rule): no lenient "
                             "score may be computed on any arm before Bilal fixes it (ADR-0060 decision 6)")
        if lenient_cfg["method"] == "lexical":
            similarity, threshold = lexical_similarity, 1.0
        else:
            if lenient_cfg["threshold"] is None:
                raise SystemExit("lenient_rule.method cosine needs a threshold")
            enc = Encoder(lenient_cfg["model_repo"], lenient_cfg["model_revision"])
            similarity, threshold = cosine_similarity_fn(enc.vectors), float(lenient_cfg["threshold"])
    per = [score_lecture(Path(runs[lec]), lec, load_dev_gold(lec), similarity, threshold) for lec in DEV_SET]
    windows = sum(p["windows"] for p in per)
    pooled = pool(per, "string_rule")
    result = {"score_version": SCORE_VERSION, "name": args.name, "rule": "ADR-0048 string rule, one-to-one, no "
              "adjudication; micro over the pooled dev windows (ADR-0060 decision 5)",
              "valid": all(p["valid"] for p in per), "windows": windows, "pooled": pooled,
              "concepts_per_window": {"model": ratio(pooled["pred"], windows), "gold": ratio(pooled["ref"], windows)},
              "lectures": {DEV_SET[p["lecture_id"]][2]: p for p in per}}
    if similarity is not None:
        result["pooled_lenient"] = pool(per, "lenient")
        result["lenient_rule"] = ({"method": "lexical", "version": LEXICAL_VERSION} if lenient_cfg["method"] == "lexical"
                                  else {"method": "cosine", "threshold": threshold, "text_version": LENIENT_TEXT_VERSION,
                                        "model": f"{lenient_cfg['model_repo']}@{lenient_cfg['model_revision'][:12]}"})
    _write(result, args.out)
    brief = {"name": args.name, "valid": result["valid"], "pooled": _brief(pooled),
             "concepts_per_window": result["concepts_per_window"],
             "lectures": {k: {**_brief(v["string_rule"]), "valid": v["valid"]} for k, v in result["lectures"].items()}}
    if similarity is not None:
        brief["pooled_lenient"] = _brief(result["pooled_lenient"])
    print(json.dumps(brief, indent=1))
    return 0


def _brief(m: dict[str, Any]) -> dict[str, Any]:
    return {k: (round(m[k], 4) if isinstance(m[k], float) else m[k]) for k in ("tp", "pred", "ref", "precision",
                                                                               "recall", "f1")}


# -- compare (adoption rule) ---------------------------------------------------------------------------------------


def adoption_decision(current: dict[str, Any], candidate: dict[str, Any], rule: dict[str, Any]) -> dict[str, Any]:
    gain = candidate["pooled"]["f1"] - current["pooled"]["f1"]
    drops = {k: current["lectures"][k]["string_rule"]["f1"] - candidate["lectures"][k]["string_rule"]["f1"]
             for k in current["lectures"]}
    tp_loss = {k: current["lectures"][k]["string_rule"]["tp"] - candidate["lectures"][k]["string_rule"]["tp"]
               for k in current["lectures"]}
    recall_drop = current["pooled"]["recall"] - candidate["pooled"]["recall"]
    checks = {
        "all_valid": (not rule["require_all_valid"]) or candidate["valid"],
        "pooled_f1_gain": gain >= rule["min_pooled_f1_gain"] - 1e-12,
        "no_lecture_loses_matches": all(n <= rule["max_lecture_tp_loss"] for n in tp_loss.values()),
        "pooled_recall": rule["max_pooled_recall_drop"] is None or recall_drop <= rule["max_pooled_recall_drop"] + 1e-12,
    }
    gemini = "gemini" in candidate["name"].lower() or candidate["name"].startswith("E1")
    adopt = all(checks.values()) and not gemini
    return {"rule": {k: rule[k] for k in ("min_pooled_f1_gain", "max_lecture_tp_loss", "max_pooled_recall_drop",
                                          "require_all_valid")},
            "rule_status": "approved" if rule["approved"] else "PROPOSED, not approved",
            "current": current["name"], "candidate": candidate["name"],
            "pooled_f1_gain": gain, "lecture_f1_drop": drops, "lecture_tp_loss": tp_loss,
            "pooled_recall_drop": recall_drop, "checks": checks,
            "decision": "adopt" if adopt else "keep_current",
            "reason": ("E1 (Gemini) is a diagnostic and is never adopted" if gemini else
                       "all checks pass" if adopt else
                       "tie or failed check: the simpler (current) configuration is kept")}


def cmd_compare(args: argparse.Namespace) -> int:
    current = json.loads(Path(args.current).read_text(encoding="utf-8"))
    candidate = json.loads(Path(args.candidate).read_text(encoding="utf-8"))
    out = adoption_decision(current, candidate, load_config()["adoption"])
    _write(out, args.out)
    print(json.dumps(out, indent=1))
    return 0


# -- calibrate (gold only) -----------------------------------------------------------------------------------------


def gold_pairs(golds: list[dict[str, Any]]) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    """Positive pairs: a gold label with each of its aliases (same concept, different surface form). Negative pairs:
    two distinct gold labels of the same lecture (different concepts, by the guide's one-label-per-concept rule)."""
    pos: set[tuple[str, str]] = set()
    neg: set[tuple[str, str]] = set()
    for gold in golds:
        labels = sorted({embed_text(c["label"]) for w in gold["windows"] for c in w["concepts"]})
        for w in gold["windows"]:
            for c in w["concepts"]:
                for a in c.get("aliases", []):
                    if embed_text(a) and embed_text(a) != embed_text(c["label"]):
                        pos.add((embed_text(c["label"]), embed_text(a)))
        for i, a in enumerate(labels):
            for b in labels[i + 1:]:
                neg.add((a, b))
    return sorted(pos), sorted(neg)


def cmd_calibrate(args: argparse.Namespace) -> int:
    cfg = load_config()["lenient_rule"]
    golds = [load_dev_gold(lec) for lec in DEV_SET]
    pos, neg = gold_pairs(golds)
    enc = Encoder(cfg["model_repo"], cfg["model_revision"])

    def sims(pairs: list[tuple[str, str]]) -> list[float]:
        va = enc.vectors([a for a, _ in pairs])
        vb = enc.vectors([b for _, b in pairs])
        return sorted(float(x @ y) for x, y in zip(va, vb, strict=True))

    sp, sn = sims(pos), sims(neg)
    max_neg = max(sn) if sn else None
    proposed = None if max_neg is None else (int(max_neg * 100) + 1) / 100  # smallest 0.01 step above every negative

    def q(v: list[float], p: float) -> float | None:
        return round(v[min(len(v) - 1, int(p * (len(v) - 1)))], 4) if v else None

    out = {"what": "BGE-M3 cosine on gold-only name pairs (no model output); ADR-0060 decision 6",
           "model": f"{cfg['model_repo']}@{cfg['model_revision']}", "text_version": LENIENT_TEXT_VERSION,
           "positive_pairs": len(sp), "negative_pairs": len(sn),
           "positive_quantiles": {p: q(sp, p) for p in (0.0, 0.1, 0.25, 0.5, 0.75, 1.0)},
           "negative_quantiles": {p: q(sn, p) for p in (0.0, 0.5, 0.9, 0.99, 1.0)},
           "proposed_threshold_rule": "the smallest 0.01 step above the highest different-concept cosine",
           "proposed_threshold": proposed,
           "positives_at_or_above_proposed": None if proposed is None else sum(1 for s in sp if s >= proposed)}
    out["lexical_rule_L1"] = {"positives_matched": sum(lexical_match([a], [b]) for a, b in pos),
                              "negatives_matched": sum(lexical_match([a], [b]) for a, b in neg)}
    _write(out, args.out)
    print(json.dumps(out, indent=1))
    return 0


# -- helpers ---------------------------------------------------------------------------------------------------------


def _pair(spec: str) -> tuple[str, str]:
    lec, sep, d = spec.partition("=")
    if not sep:
        raise SystemExit(f"--run takes LECTURE=RUN_DIR, got {spec!r}")
    short = {v[2]: k for k, v in DEV_SET.items()}
    lec = short.get(lec, lec)
    if lec not in DEV_SET:
        raise SystemExit(f"{lec!r} is not a dev lecture: {sorted(DEV_SET)} or {sorted(short)}")
    return lec, d


def _write(obj: Any, out: str | None) -> None:
    if out:
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_text(json.dumps(obj, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="xi_score", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("score")
    s.add_argument("--name", required=True)
    s.add_argument("--run", action="append", required=True, help="LECTURE=RUN_DIR (lecture id or day4/heldout/fresh)")
    s.add_argument("--lenient", action="store_true")
    s.add_argument("--out")
    c = sub.add_parser("compare")
    c.add_argument("--current", required=True)
    c.add_argument("--candidate", required=True)
    c.add_argument("--out")
    k = sub.add_parser("calibrate")
    k.add_argument("--out")
    args = p.parse_args(argv)
    return {"score": cmd_score, "compare": cmd_compare, "calibrate": cmd_calibrate}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
