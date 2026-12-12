"""Dry pass of the E1 arm on one lecture: every reply comes from the cache; the first uncached call is reported
(window, attempt) instead of being sent. Counts only."""
import json, sys
from insightex.core.config import load_settings
from insightex.extract import harness as h
from insightex.extract.cli import lecture_windows
from insightex.extract.xi.config import load_xi_config
from insightex.extract.xi import runner as xr

class Need(Exception):
    pass

class NoCalls:
    def digest(self, m): return f"gemini-api:{m}"
    def version(self): return "gemini-api v1beta client 1"
    def chat(self, model, messages, fmt, num_ctx, num_predict):
        user = json.loads(messages[1]["content"])
        raise Need({"window": user["windows"][0]["window_index"], "attempt": 2 if len(messages) == 3 else 1})
    def resident(self): return []
    def unload(self, m): return True

lec = sys.argv[1]
s, cfg = load_settings(), load_xi_config()
arm = cfg.arm("E1-gemini")
prompts, frozen = xr.load_arm_prompts(s, cfg, arm, allow_draft=False)
windows = lecture_windows(s, lec, None)
grid = {w.window_index: w for w in windows}
targets = h.load_targets(h.repo_labels_dir() / lec / "sample.json", grid)
ctx = xr.make_context(s, cfg, arm, NoCalls(), fresh=False)
try:
    xr.run_xi_arm(ctx, cfg, arm, prompts, frozen, lec, windows, targets)
    print(json.dumps({"lecture": lec, "complete": True}))
except Need as e:
    order = list(targets)
    w = e.args[0]["window"]
    print(json.dumps({"lecture": lec, "next_call": e.args[0], "windows_before_it": order.index(w), "targets": len(order)}))
