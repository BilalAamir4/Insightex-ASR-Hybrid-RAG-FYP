# Fresh lecture `yt-YyXP7yCfOIU`: labelling record

Rules: ADR-0048 Amendment 12; procedure: `LABELLING_RUNBOOK.md`. Never write window text, transcript text or labels here: indices, dates and general descriptions only.

Sample: `tools/label_concepts/labels/yt-YyXP7yCfOIU/sample.json`, census of 48 windows, seed 20261126, shared windows 3, 7, 9, 18, 19, 26, 30, 34, 40, 43 (Fatima), sha256 `1307741c2f97c64b4c8f89bfe2abeeb417e11aad2c5a7c5111a44be2c9c1e6fd`, created 26 Nov 2026 before any labelling.

## Who labelled what, when

Bilal's statements, recorded 27 Nov 2026 as given:

- Bilal labelled all 48 windows on 2026-11-27, from about 15:40 to 17:08.
- Fatima labelled her 10 shared windows on 2026-11-27, from about 16:30 to 17:20, on Bilal's machine.
- Order: they labelled at the same time. Fatima labelled before freeze A, which differs from runbook section 5. Bilal states: "I was still labelling my remaining windows when Fatima started at 16:30 and finished at 17:08. After she started, I did not go back and change any window I had already labelled, and nothing I saw or heard from her session influenced my labels."
- Neither saw the other's screen or file, and they did not discuss any window.
- Priming disclosure: before labelling, Bilal did not read the no-speech and code-only window indices given in Claude Code's reply of 2026-11-26.

File fact, recorded by Claude Code: `bilal.json` was last modified at 17:08:13 and `fatima.json` at 17:20:44 (+0500). Both freezes were run on 27 Nov 2026 after both files were complete (commits `902edaf` and `9f40623`).

## Self-containment (Bilal)

YES (Amendment 12, decision 2). Reason: he introduces clustering and k-means from scratch and doesn't depend on earlier tutorials.

## Guide-rule questions to Claude

None during labelling.

## Unusable-text windows

## Video not playing

Fatima's notes are in `labelling_fatima.md` (she does not open this file).

## Review and gold (29 Nov 2026)

**Review sheet.** After the agreement (`agreement.md`), Bilal reviewed the 5 shared disagreement windows (3, 18, 19, 40, 43) on the blind sheet `review_sheet.md`. The sheet showed the labels as Labeller A and Labeller B, by seed 20261127, and the key was kept outside the repository. The marks were committed (`13407fd`) before the key was revealed.

- Bilal's side was marked "breaks a guide rule" in 6 differences: 3.1, 18.1, 18.2, 19.1, 19.2 and 43.1.
- Window 40, where Bilal was Labeller B, was marked "no guide rule broken" for his label, so it was not corrected.
- The marks on Fatima's side are recorded on the sheet and change nothing.

**Disclosure (Bilal's statement, 29 Nov 2026).** "I pasted the review sheet with window text into a Claude chat, only to turn my notes into ticks; no label or judgement was suggested."

- The chat was claude.ai, not this repository's Claude Code session.
- It happened after both freezes and the agreement run, and before the key was revealed.
- The sheet's file times: the first save, at 19:28 (+0500), had Bilal's notes in Labeller A's blanks only, with no box ticked. The second save, at 19:31, added the ticks and the rule names in parentheses.
- This departs from the guide ("Do not paste a window into an LLM", `m7_concepts.md` line 5) and from Amendment 12 decision 8, under which window text is not pasted into Claude.
- The corrections were judged and made by Bilal in `serve`.

**Corrections.** Logged with `log-correction` in `corrections_bilal.json`, sha256 `8270aa80b8c225c6fd1e2c40b565b28d63089d4198a1352f4d8a7dca4f4ec08d`. There are 4 entries, one per window; each logs the window's full state before and after. Each entry's `amendment` field reads 3 (the shared-window rule), and its reason names Amendment 12 and the guide rule.

| Window | Difference | Field changed | Guide rule (Bilal) |
|---|---|---|---|
| 3 | 3.1 | concepts: 1 → 0 (window now empty) | Concepts: explained or used substantively |
| 18 | 18.1 | concepts: 1 → 0 | Concepts: explained or used substantively |
| 18 | 18.2 | important: false → true, with a cue | Importance: the teacher says it is important |
| 19 | 19.1 | concepts: 1 → 0 (window now empty) | Concepts: explained or used substantively |
| 19 | 19.2 | important: true → false, cue cleared | Importance: only an explicit teacher signal in this window |
| 43 | 43.1 | concept label renamed, aliases unchanged | Canonical label |

The other shared windows (7, 9, 26, 30, 34, 40) and all non-shared windows are unchanged; `validate` compares the file with `bilal_pre_review.json`. The inter-annotator figure (0.400) is not recomputed.

**Gold.** `merge` wrote `gold.json` from the reviewed `bilal.json` alone (Amendment 12 decision 7; Fatima's labels are never gold).

- sha256 `fa801e4e88e75cef898d6a0066274a18ee723d940a82b7c9f7bee34bfa298ffe`.
- Contents: 48 windows, 19 concepts in 19 windows (7 distinct labels), 0 relations, 2 important windows.
- Decision 5's support minimums are **not met**: 0 relations against 10, and 2 important windows against 3. The relation and importance parts of (e) stay open on this lecture, and their P/R/F1 is reported only.
- Merged before any model output for this lecture exists; the extraction hold is still set.
