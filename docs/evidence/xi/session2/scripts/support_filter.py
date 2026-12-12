"""What-if on the dev set (counts only): drop A's model concepts whose normalised label occurs in fewer than k of the
lecture's scored windows. String-rule matching per window, as xi_score. Support is counted over the scored (gold)
windows only, an approximation (held-out has 8 unscored windows; Day 4 3)."""
import json, sys
from collections import Counter
sys.path.insert(0, "tools/label_concepts")
from matching import match_window, f1
from extraction_schema import normalise
RUNS = {"day4": ("docs/evidence/m7/sha256-de27cb67c2acbedebd0c2c7416932b8a/C1/C1-gemma4-e4b/extraction.json", "tools/label_concepts/labels/sha256-de27cb67c2acbedebd0c2c7416932b8a/gold_v2_1.json"),
        "heldout": ("docs/evidence/m7/yt-5vqk6HnITko/heldout/final/extraction.json", "tools/label_concepts/labels/yt-5vqk6HnITko/gold.json"),
        "fresh": ("docs/evidence/m7/fresh_lecture/baseline/armA/extraction.json", "tools/label_concepts/labels/yt-YyXP7yCfOIU/gold.json")}
def idx(w): return w["window"]["window_index"]
for k in (1, 2, 3):
    tot = Counter()
    per = {}
    for lec, (pp, gp) in RUNS.items():
        pred = {idx(w): w for w in json.load(open(pp))["windows"]}
        gold = {idx(w): w for w in json.load(open(gp))["windows"]}
        support = Counter(normalise(c["label"]) for i in gold for c in pred.get(i, {"concepts": []})["concepts"])
        c = Counter()
        for i, g in gold.items():
            p = dict(pred.get(i) or {"concepts": [], "relations": [], "important": False})
            p["concepts"] = [x for x in p["concepts"] if support[normalise(x["label"])] >= k]
            p["relations"] = []
            s = match_window(p, {**g, "relations": []}, i)
            c["tp"] += s.concept_tp; c["pred"] += s.concept_pred; c["ref"] += s.concept_ref
        per[lec] = f"{c['tp']}/{c['pred']}/{c['ref']} F1 {f1(c['tp'], c['pred'], c['ref']):.3f}"
        tot.update(c)
    print(f"support >= {k}: pooled {tot['tp']}/{tot['pred']}/{tot['ref']} P {tot['tp']/tot['pred']:.3f} R {tot['tp']/tot['ref']:.3f} F1 {f1(tot['tp'], tot['pred'], tot['ref']):.3f} |", per)
