# Insightex M8 handoff 1 (3 Dec 2026): step 1 done, M8 on hold

This handoff is the resume point for M8 (concept canonicalisation and graph build). It holds counts, hashes and decisions only: no labels, no model output and no transcript text.

## 1. Why M8 is on hold

On 3 Dec 2026 Bilal paused M8 to work on improving concept extraction first. Nothing is decided yet about the extraction changes. ADR-0059's method (decisions 1 to 10) still stands. It assumes the current frozen extractions:

| Lecture | Extraction key | `extraction.json` sha256 |
|---|---|---|
| Day 4 `sha256-de27cb67c2acbedebd0c2c7416932b8a` | `a92d9cabba3b68fe` | `7a2b02a48d956b5ef1f4ad61adfd3561a9ba5cfc7c1b3dec22f51a1d0d92413e` |
| Fresh `yt-YyXP7yCfOIU` | `1087b3195fc94410` | `30214199e052fe1f34035702c7a80036355e9eea25dcad618bfabd61de06313d` |

If extraction changes, decision 5's inputs and the Day 4 export must be revisited before ADR-0059 is accepted.

## 2. What step 1 delivered

**Commit `99b1421` (29 Nov 2026):**

- **ADR-0059** `docs/adr/0059-m8-canonicalisation-and-graph.md`.
  - Status: Proposed, with an "On hold (2026-12-03)" note and a "Review state (2026-12-03)" section (added in the hold commit).
  - It supersedes ADR-0019 only on acceptance, so **ADR-0019 stays Proposed**.
- **Grouping guide:** `docs/labelling/m8_duplicate_clusters.md`.
- **Tool:** `tools/cluster_concepts/` (standalone; tests in `tools/cluster_concepts/tests`, added to `testpaths`).
  - Commands: `record-roles`, `export`, `template`, `validate`, `freeze`.
  - It always refuses the held-out lecture `yt-5vqk6HnITko`.
  - It refuses the fresh lecture until tag `m8-canonicaliser-frozen` exists and the lecture's `roles.json` is recorded.
  - `roles.json`, `items.json` and `frozen/<labeller>.json` are never rewritten.
  - The shell prints counts and hashes only.
- **Day 4 files** in `tools/cluster_concepts/labels/sha256-de27cb67c2acbedebd0c2c7416932b8a/`:
  - `roles.json`: reference Bilal, no second clustering. sha256 `cb10167268e575c7133d5c83a7564e6128be45c2cc30d4bf96824b5bd2e012ff`.
  - `items.json`: sha256 `8c3bf0644566db428de67f14b44df655767ea56a8fc6afc80a164370c36dea70`.
    - It is tied to extraction `7a2b02a4…413e` (key `a92d9cabba3b68fe`) and windows `abdf37162fa6248adb9a7fdbb8236c29fce4dbe1b5a59494201b8a1e780ef9cd` (index key `9421be0f0144e186`).
    - Counts: 36 concept records, **17 items** (distinct labels after NFC normalisation and trimming), 6 items in more than one window, 23 of 23 windows with a record.
- **Docs:** `docs/BUILD_ORDER.md` (M8 step 1, pending-decision note, M20 removal list), `docs/adr/README.md` (row 0059).
- **Tests at `99b1421`:** full suite 1092 passed, 7 deselected (6 new tool tests); ruff clean on the new tool.

**Not done:**
- **Day 4 has not been clustered.** No `bilal.json` working file exists, and tag `m8-day4-clusters-frozen` does not exist.
- No canonicaliser, scorer, agreement figure, graph stage or `graph.schema.json` exists.
- No arm has run on any lecture.
- The fresh lecture's items have not been exported or counted.

**If extraction changes,** a new Day 4 export replaces `items.json` as a new file; the committed file is never rewritten. A matching `roles.json` decision is recorded again if needed.

## 3. Pending review (not yet reviewed by Bilal)

These four points were added to Bilal's ADR-0059 draft on 29 Nov 2026:

1. **Aliases hidden from the grouper:** the export leaves out model aliases (decision 2, guide rule 6).
2. **The non-Latin label fallback** (decision 6) and limitation 7.
3. **W ≤ 0.05 means zero wrong merges on Day 4** (decision 3; at most 17 nodes, and one wrong merge gives 1/17 = 0.059).
4. **Pairwise F1 over same-cluster item pairs** as the fresh-lecture agreement figure (decision 2).

## 4. Open decisions

- **τ tuning data (undecided):** whether to amend ADR-0059 decision 4 so that `yt-B7TQYJLfYZQ` (extraction key `4ae313af114e2305`, not an evaluation lecture) is also clustered, giving τ and τ_low tuning more than 17 items.
- **The fresh lecture's role (for the extraction work):** does `yt-YyXP7yCfOIU` stay reserved for M8's duplicate-node rate (on extraction `30214199…313d`), or become the extraction test lecture? In the second case, M8 needs another lecture for its second measurement.
- **Rule for any extraction quality claim:** it needs a lecture labelled before any model output for it is seen. Day 4 is dev data only, and the held-out lecture stays used up.

## 5. Next commands on resume

First, Bilal reviews ADR-0059 and the four additions in section 3, decides the τ-tuning question, and confirms that the Day 4 extraction is still `a92d9cabba3b68fe`. If it is not, re-export first (section 2). Then cluster Day 4 before any arm output exists:

```bash
cd ~/insightex
CC="bash scripts/run_in_env.sh python tools/cluster_concepts/cluster_concepts.py"
DAY4=sha256-de27cb67c2acbedebd0c2c7416932b8a

$CC template --lecture $DAY4 --labeller bilal   # writes the working file with every cluster empty
# Bilal fills "cluster" for every entry in tools/cluster_concepts/labels/$DAY4/bilal.json
#   (rules: docs/labelling/m8_duplicate_clusters.md)
$CC validate --lecture $DAY4 --labeller bilal   # counts only; exit 0 when complete and valid
$CC freeze   --lecture $DAY4 --labeller bilal   # writes frozen/bilal.json, never rewritten
git add tools/cluster_concepts/labels/$DAY4
git commit -m "M8 Day 4 duplicate reference frozen"
git tag m8-day4-clusters-frozen
```

Then M8 step 2: the arms (0, A, B, C), the D/W scorer, the graph stage and `graph.schema.json` (with its tool copy and equality test), all under ADR-0059.
