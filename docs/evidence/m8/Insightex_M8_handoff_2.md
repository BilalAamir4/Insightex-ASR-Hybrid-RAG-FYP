# Insightex M8 handoff 2 (12 Dec 2026): extraction round closed, M8 ready to resume

This handoff follows handoff 1 (`Insightex_M8_handoff_1.md`, 3 Dec 2026), which stays the record of M8 step 1. Like handoff 1, it holds counts, hashes and decisions only: no labels, no model output and no transcript text.

## 1. What changed while M8 was on hold

- **The extraction-improvement round (ADR-0060) is closed. No change was adopted.** M8 resumes with **configuration A**, the unchanged production M7 setup (Gemma 4 E4B, frozen prompt v2 `c7e061fc…`, schema v1, original-language transcript, one window per call, no context, reload per call, extract stage v2). Report: `docs/reports/Extraction_improvement_round1_report.md`.
  - E2 (evidence quotes) +0.0304 pooled F1 but 107/108 valid: keep A. E3 (previous-window context) −0.021: keep A. E1 (Gemini, diagnostic) 0.183, never adopted.
  - Extraction tuning stops here (Bilal, 2026-12-12).
- **Extraction did not change, so handoff 1's inputs stand.** Checked 2026-12-12:

| Lecture | Production extraction key | Current key (today's config) | Status for M8 |
|---|---|---|---|
| Day 4 `sha256-de27cb67c2acbedebd0c2c7416932b8a` | `a92d9cabba3b68fe` | `a92d9cabba3b68fe` | dev; export `items.json` `8c3bf064…ea70` stands |
| Fresh `yt-YyXP7yCfOIU` | `1087b3195fc94410` | `1087b3195fc94410` | **now extraction dev data** (ADR-0060 decision 5); no longer M8's test lecture |
| Held-out `yt-5vqk6HnITko` | none (held) | — | never used by M8 (tool refuses it) |

- ADR-0059's on-hold condition ("if extraction changes, revisit decision 5's inputs and the Day 4 export") **did not trigger**.

## 2. Resume point: state of ADR-0059

- **Status: Proposed**, with the "On hold (2026-12-03)" note. ADR-0019 stays Proposed (superseded only when ADR-0059 is accepted).
- **Pending Bilal's review (unchanged since handoff 1, section 3):** the four additions of 29 Nov 2026 (aliases hidden from the grouper; non-Latin label fallback and limitation 7; W ≤ 0.05 meaning zero wrong merges on Day 4; pairwise F1 as the second-clustering agreement figure).
- **Open (unchanged):** whether `yt-B7TQYJLfYZQ` (key `4ae313af114e2305`) is also clustered for τ / τ_low tuning.
- **New: Amendment 1 (Proposed, 2026-12-12)**, appended to ADR-0059, moves the second duplicate-node measurement to a new lecture (section 3).
- **Day 4 is still not clustered;** tag `m8-day4-clusters-frozen` does not exist. No canonicaliser, scorer, graph stage or `graph.schema.json` exists.
- On acceptance of ADR-0059 and its amendment, the hold note's status line is the only line changed in the ADR text above the amendment (repo rule: the ADR is not rewritten beyond its status).

## 3. The new lecture for the duplicate-node rate (ADR-0059 Amendment 1, Proposed)

- **Why:** the fresh lecture's gold, model labels and three experimental extractions were produced and scored in the extraction round. It can no longer be measured once by a grouper who has seen no model output for it.
- **L2 must be:** not a dev lecture; in the tested language (Hindi → `ur`); extracted by the production stage under configuration A; and **nobody reads its model labels** before its reference clustering is frozen.
- **L2 needs no concept gold, only the grouping exercise.** The reference is the hand clustering of L2's items (ADR-0059 decision 2); concept gold is needed only for an extraction-quality claim, which M8 does not make. Grouper: Fatima if available (she has seen no arm output), else Bilal as a recorded limitation.
- **Candidates (not chosen, not checked for topic or language):** `yt-0zFfcEr1e9U`, `yt-z-CuYiSJEyQ` (both fetched and normalised only), or a new lecture. `yt-B7TQYJLfYZQ` has an extraction already, and whether anyone has read its labels is not verified; it is also the τ-tuning candidate, so it should not be both.
- **The fresh lecture in M8:** no role by default; it may be clustered as extra τ / τ_low tuning data (undecided, Amendment 1 point 5).
- **Tool change at M8 step 2:** `tools/cluster_concepts` moves its fresh-lecture guard to L2.

## 4. Options for making M8 robust to noisy concepts (options only; to decide when M8 resumes)

The noise M8 receives (dev set, configuration A): about 1.9 model concepts per window against 0.7 in gold, and about 1 in 10 model concepts matches gold by the string rule.

1. **Canonicalisation merging (already planned: ADR-0059 arms A, B, C).** Reduces duplicate nodes; does not remove noise concepts.
2. **Support filter: keep only concepts seen in ≥ 2 windows.** A what-if on A's dev output (`docs/evidence/xi/session2/scripts/support_filter.py`, support counted over the scored windows only):

   | Kept concepts | Matched / model / gold | F1 | Day 4 / held-out / fresh matched |
   |---|---|---|---|
   | all (A) | 22 / 207 / 78 | 0.154 | 8 / 11 / 3 |
   | in ≥ 2 windows | 17 / 149 / 78 | 0.150 | 4 / 11 / 2 |
   | in ≥ 3 windows | 16 / 131 / 78 | 0.153 | 4 / 11 / 1 |

   It removes noise and real concepts about equally (Day 4 loses half its matches), so as a hard filter it does not help on this evidence. It could still serve as a ranking signal (option 4).
3. **Quote-backed concepts.** E2's evidence quote did cut noise without losing matches, but it needs the v5 prompt in production, which was not adopted. Variants: a later, separately decided extraction change (with the duplicate-name dedupe that kept E2 out), or the quote as a flag rather than a filter. Not available to M8 as things stand.
4. **Keep every node, record its support.** Add a per-concept window count to `graph.json` (no pruning in the graph, as ADR-0059's Consequences already say); consumers (router, F5, F9) decide what to trust or show. Needs a schema field and an ADR-0059 amendment.
5. **Router: graph-first only on a confident match, otherwise vector.** Use the graph route only when the question names a node label or alias exactly (optionally with support ≥ k); otherwise use the vector path of ADR-0046 (or merge both by RRF). The graph never becomes the only source of a citation. This is M9's router decision; M8 only has to expose labels, aliases and `mentioned_in` edges (already planned).
6. **F9 display threshold.** Show the concept map's nodes ranked by support, top N, with the rest behind a "show all". A UI decision for F9, not M8.
7. **Duplicate-name dedupe at extraction (future).** Removes the only cause of invalid windows in the round; it is an extraction change and needs its own decision and evaluation.

## 5. Open decisions on resume

1. Review ADR-0059 and its four pending additions (section 2).
2. Accept, change or reject Amendment 1 (section 3), and choose L2.
3. The τ-tuning data: `yt-B7TQYJLfYZQ`, the fresh lecture, both or neither.
4. Which noise-robustness options (section 4), if any, enter M8; options 4 and 5 touch the graph schema and M9.

## 6. Next commands on resume

Handoff 1, section 5, still applies unchanged: Bilal reviews ADR-0059, confirms the Day 4 extraction is `a92d9cabba3b68fe` (confirmed 2026-12-12), then clusters Day 4 before any arm output exists (`template`, fill `bilal.json`, `validate`, `freeze`, tag `m8-day4-clusters-frozen`).

For L2, once chosen (counts only; nobody reads its labels):

```bash
cd ~/insightex
# ingest with the tested language, then let the worker run asr, index and extract (configuration A)
bash scripts/run_in_env.sh insightex ingest-file <path> --confirm-rights --language hindi --wait   # or the link API (language "hindi")
# record its extraction key and extraction.json sha256 in ADR-0059 Amendment 1 before the canonicaliser freeze
```

Then M8 step 2 under ADR-0059: the arms, the D/W scorer, the graph stage and `graph.schema.json`.
