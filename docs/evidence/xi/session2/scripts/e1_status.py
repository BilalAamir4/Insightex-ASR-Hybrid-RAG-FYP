"""Count E1 windows whose attempt-1 reply is in the xi reply cache (no API call). Counts only; no model text."""
import json
from insightex.core.config import load_settings
from insightex.extract import harness as h
from insightex.extract.cli import lecture_windows
from insightex.extract.prompts import extraction_format, extraction_messages
from insightex.extract.xi.config import load_xi_config
from insightex.extract.xi import runner as xr

s, cfg = load_settings(), load_xi_config()
arm = cfg.arm("E1-gemini")
prompts, _ = xr.load_arm_prompts(s, cfg, arm, allow_draft=False)
cache = h.ReplyCache(cfg.cache_dir(s))
digest = f"gemini-api:{arm.model}"
total = 0
out = {}
for lec in ("sha256-de27cb67c2acbedebd0c2c7416932b8a", "yt-5vqk6HnITko", "yt-YyXP7yCfOIU"):
    grid = {w.window_index: w for w in lecture_windows(s, lec, None)}
    targets = h.load_targets(h.repo_labels_dir() / lec / "sample.json", grid)
    done = []
    for t in targets:
        msgs = extraction_messages(prompts.extraction, None, [(t, grid[t].text)], [])
        req = {"model": arm.model, "model_digest": digest, "messages": msgs, "format": extraction_format([t]),
               "options": h._options(s, h.extraction_num_predict(s, 1))}
        if cache.get("extract", cache.key("extract", req, 1)) is not None:
            done.append(t)
    out[lec] = {"targets": len(targets), "attempt1_cached": len(done)}
    total += len(done)
print(json.dumps({"model": arm.model, "lectures": out, "attempt1_cached_total": total}))
