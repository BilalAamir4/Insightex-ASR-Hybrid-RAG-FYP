# M8 duplicate clusters: grouping guide

This guide is for the person who makes the M8 duplicate reference (ADR-0059 decision 2). You group a lecture's **items**: the distinct concept labels the production extraction wrote for that lecture. Items that name the same idea go in the same cluster. M8's canonicaliser is then scored against your clusters: how many duplicate nodes it leaves (duplicate-node rate D) and how many different ideas it wrongly joins (wrong-merge rate W).

The reference has to be made by a person. Do not paste items or windows into an LLM, and do not copy clusters from any machine-made source. If the reference comes from a model, D and W mean nothing.

## What you see and what you must not see

- **You see:** each item's label and the windows (index and time) where it appears. You may open those windows in the app and listen, or read their transcript text, to decide what the speaker meant.
- **You do not see the model's aliases.** The export leaves them out on purpose: they are merge evidence for the canonicaliser (ADR-0059 decision 4, arm A), and your clusters must not lean on them.
- **You must never see any canonicaliser output for the lecture** (any arm's nodes, merges or scores) until your clustering is frozen.
- **Fresh lecture (tuning data, ADR-0059 Amendment 2):** Bilal groups it and freezes it before any arm's output exists for it, as for Day 4.
- **L2 only (the test lecture, ADR-0059 Amendments 1 and 4):** L2's items are exported only after the canonicaliser is frozen (tag `m8-canonicaliser-frozen`). Before that freeze, nobody reads L2's model labels; after it, only the two recorded groupers read them, through the export. **Fatima (second grouper)** must see no arm output on any lecture (nodes, merges or scores), no L2 model labels before the freeze, and not Bilal's L2 clustering before hers is frozen. Bilal (reference) will have seen the arm output and the tuning; this is recorded as limitation 8. The tool refuses the L2 export before that tag exists (L2 is added to `tools/cluster_concepts/lectures.json` with role `test` when it is chosen).

## Rules

1. **Same cluster only if the items name the same idea at the same granularity.**
2. **These differences do not make two items different:** case, spelling, plural, word order, hyphenation, abbreviation (for example "TP" and "True Positive"), script (Latin, Urdu or Devanagari) and transliteration.
3. **A broader and a narrower idea are different.** X and "problem of X" are separate clusters. So are a whole and its part (a matrix and one of its cells).
4. **Noise still gets a cluster.** An item that is not a real concept (a filler word, a fragment) is clustered like any other item. It joins another item only if both name the same thing.
5. **Identical labels are already one item.** The export joins labels that are equal after Unicode NFC normalisation and trimming outer spaces, whichever windows they appear in (ADR-0059 decision 1). You cannot split them. If one item clearly means two different ideas in two windows, write that down in your notes; it is a recorded limitation, not something to fix.
6. **When unsure, keep items apart** and write a one-line note. A wrong merge in the reference hides a real duplicate; a wrong split counts a fake one. Neither is free, so decide on the idea, not on how alike the strings look.
7. **Every item gets exactly one cluster.** A cluster can have one item.

These rules do not depend on the textbook. Two items are not one cluster because a book treats them as related.

## Who groups which lecture

| Lecture | Reference grouper | Second clustering |
|---|---|---|
| Day 4 (`sha256-de27cb67c2acbedebd0c2c7416932b8a`) | Bilal (recorded in `roles.json`, 29 Nov 2026) | none |
| Fresh (`yt-YyXP7yCfOIU`), tuning data | Bilal (ADR-0059 Amendment 2) | none |
| L2 (`yt-HxdUBaCnBdE`, ADR-0059 Amendment 5), test lecture | Bilal (ADR-0059 Amendment 4, 13 Dec 2026; limitation 8) | Fatima, blind (decided 13 Dec 2026); agreement figure only (pairwise F1 with pair counts), never enters the reference |

Each lecture's roles are decided and recorded with `record-roles` **before** its export. The tool refuses an export without a `roles.json`.

## Procedure

Run from the repo root. The tool uses the standard library only.

```bash
CC="bash scripts/run_in_env.sh python tools/cluster_concepts/cluster_concepts.py"
DAY4=sha256-de27cb67c2acbedebd0c2c7416932b8a

# Done 29 Nov 2026: roles recorded and the 17 Day 4 items exported (items.json sha256 8c3bf064…ea70)
$CC template --lecture $DAY4 --labeller bilal     # writes labels/<id>/bilal.json with every cluster empty
# Fill in "cluster" for every entry in tools/cluster_concepts/labels/$DAY4/bilal.json (any short name; equal names = same idea)
$CC validate --lecture $DAY4 --labeller bilal     # counts only; exit 0 when complete and valid
$CC freeze   --lecture $DAY4 --labeller bilal     # writes frozen/bilal.json; never rewritten
git add tools/cluster_concepts/labels/$DAY4 && git commit -m "M8 Day 4 duplicate reference frozen"
git tag m8-day4-clusters-frozen
```

Fresh lecture (tuning data; the tool allows it since M8 Session 1, 13 Dec 2026), before any arm runs on it:

```bash
FRESH=yt-YyXP7yCfOIU
$CC record-roles --lecture $FRESH --reference bilal --note "tuning data, ADR-0059 Amendment 2"   # before the export
$CC export --lecture $FRESH --extraction <stages/extract/1087b3195fc94410/extraction.json> --windows <stages/index/<key>/windows.json>
$CC template / validate / freeze as above; commit; git tag m8-fresh-clusters-frozen
```

L2 (test lecture), only after `m8-canonicaliser-frozen` exists: `record-roles --reference bilal --second fatima`, `export`, `template` / `validate` / `freeze`, commit, tag `m8-l2-clusters-frozen`, all before the graph stage runs on it.

Order on Day 4 and the fresh lecture (ADR-0059 decision 2, Amendment 2): each reference is frozen and tagged **before any arm's output is shown on that lecture**.

## Files

`tools/cluster_concepts/labels/<lecture_id>/`:

- `roles.json`: who makes the reference and the optional second clustering, and when this was recorded;
- `items.json`: the export (item ids, labels, windows, and the extraction and windows sha256). It is never rewritten;
- `<labeller>.json`: your working file;
- `frozen/<labeller>.json`: the frozen clustering, with clusters renumbered `k01…` in item order. It is never rewritten.

These files hold model labels from the lecture. They are in the M20 list of lecture-derived text to remove before the repo is made final.

## Notes on the procedure

Record any departure from this guide (for example, items or windows shown to a chat model, a grouper who saw arm output, or a refreeze after a crash) in a dated note next to the labels, before any score is computed.

- **2026-12-13, Day 4 (`sha256-de27cb67c2acbedebd0c2c7416932b8a`), Bilal (reference):** before filling `bilal.json`, Bilal pasted the 17-item list into a chat with Claude (claude.ai) and asked how to group the items. As Bilal reports it, Claude declined to suggest any grouping and only explained the guide's general rules. All cluster decisions are Bilal's. No arm output existed at the time. Recorded before the Day 4 freeze and before any score. The chat transcript is not in the repo and was not checked.
- **2026-12-15, Day 4 (`sha256-de27cb67c2acbedebd0c2c7416932b8a`), Bilal (reference), tag mix-up:** Bilal first pushed the tag `m8-day4-clusters-frozen` on the wrong commit, before freezing (the working and frozen files were not yet added). He deleted the tag locally and on origin, then froze, committed (`52f6558`) and re-tagged that commit. Checked on 2026-12-15:
  - `m8-day4-clusters-frozen` points at `52f6558` both locally and on origin, and origin has only this one tag of that name;
  - the commit contains `frozen/bilal.json` (sha256 `b9fabdbf…c638`, `frozen_at` 2026-12-15T16:17:06Z) and the working `bilal.json` (sha256 `e63c69ac…bad7ac`, equal to the frozen file's `working_file_sha256`);
  - `items_sha256` is `8c3bf064…ea70`, equal to `items.json`;
  - `validate`: 17 items, 0 unfilled, 16 clusters, 0 errors.

  No arm output existed on Day 4 at any point. The wrong tag named a commit that held no clustering, so nothing could have been scored against it.
- **2026-12-20, L2 (`yt-HxdUBaCnBdE`), both groupers, recorded before any L2 score and before the L2 graph stage ran:** as Bilal reports it, Fatima did not run the tool herself. Bilal sent her the empty template, she filled it and returned it, and Bilal placed it as `fatima.json`, validated it and froze it under `--labeller fatima` **without opening it**. Both clusterings were frozen on 2026-12-16 and committed together (`d9b9cc1`); Bilal tagged that commit `m8-l2-clusters-frozen` on 2026-12-20. Checked on 2026-12-20 (counts and hashes only):
  - the tag points at `d9b9cc1` locally and on origin, and that commit holds `items.json`, `roles.json`, both working files and both frozen files;
  - `frozen/bilal.json` (`frozen_at` 2026-12-16T17:06:42Z, role reference) and `frozen/fatima.json` (`frozen_at` 2026-12-16T17:18:56Z, role second) both carry the `items.json` sha256 `90d94e20…b84d`, and each `working_file_sha256` equals its committed working file;
  - `items.json` was exported from extraction `1fe5b694b23b1c52` (sha256 `cac8fe64…611c`): 50 items from 81 records;
  - both validate with 0 unfilled and 0 errors.
  
  **Consequences:** Bilal's reference was frozen before Fatima's file was frozen. Fatima saw neither Bilal's clustering nor any arm output; the template she received holds only the exported items. What cannot be checked: that the file Bilal froze is byte-for-byte the one Fatima returned, and that Bilal did not see her groupings before his own freeze (his `frozen_at` is 12 minutes earlier than hers). The agreement figure rests on Bilal's account.
