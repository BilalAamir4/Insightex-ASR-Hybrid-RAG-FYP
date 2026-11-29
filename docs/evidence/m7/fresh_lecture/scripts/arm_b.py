import copy, hashlib, json, sys
from pathlib import Path
from insightex.extract.stop_list import apply_stop_list, load_stop_list
from insightex.extract.extraction_schema import check_window_record
R = Path.home() / "insightex"
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
assert sha(R / "backend/src/insightex/extract/stop_list.py") == "daf326368769e307f78fe70fd3c25b03a49682d96a739b45f817912d5b5e92fc"
assert sha(R / "config/m7_stop_list_v1.txt") == "8eab04a477e3fabc502387308032c59fad793223d0da08547c66a3454217877d"
src, out = Path(sys.argv[1]), Path(sys.argv[2])
a = json.loads(src.read_text(encoding="utf-8")); b = copy.deepcopy(a)
stop = load_stop_list(R / "config/m7_stop_list_v1.txt")
dc = dr = wins = 0
for w in b["windows"]:
    c, r = apply_stop_list(w, stop); dc += c; dr += r; wins += bool(c)
    assert check_window_record(w) == []
b["producer"] = dict(b["producer"], name=b["producer"]["name"] + " + stop_list v1 (ADR-0057, offline)")
out.write_text(json.dumps(b, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
ca = sum(len(w["concepts"]) for w in a["windows"]); ra = sum(len(w["relations"]) for w in a["windows"])
print(json.dumps({"arm_a": {"windows": len(a["windows"]), "concepts": ca, "relations": ra},
                  "arm_b": {"concepts": ca - dc, "relations": ra - dr},
                  "dropped_concepts": dc, "dropped_relations": dr, "windows_with_a_drop": wins,
                  "source_sha256": sha(src), "arm_b_sha256": sha(out)}))
