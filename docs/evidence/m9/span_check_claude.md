# M9 span check by Claude from the transcript (ADR-0061 Amendment 4)

Date: 2026-12-23. Checker: Claude (Claude Code), reading `transcript.json` of each lecture (L3 asr key `72e46a8a988b11ef`, L4 asr key `e6dd82e385cf6027`). No transcript text is quoted here.

Rules: Amendment 4 (edges of writer-set spans only; estimated ends set to the last segment still answering, at most 90 s after the start; starts moved only if the answer begins more than 10 s away; no new spans). Times are transcript segment boundaries, in seconds. Twins copy their partner's final spans (rule 6) and are not listed.

| id | old | new | result | reason |
|---|---|---|---|---|
| L3-G01 | 118–180 | 118–180 | agreed | start kept: answer begins within 10 s |
| L3-G02 | 600–610 | 600–610 | agreed | start kept: squaring of residuals begins 9.4 s earlier, within 10 s |
| L3-G03 | 1408–1434 | 1408–1434 | agreed | start kept |
| L3-G04 | 1694–1736 | 1694–1736 | agreed | start kept |
| L3-G05 | 1744–1797 | 1744–1797 | agreed | start kept |
| L3-G06 | 1806–1830 | 1806–1830 | agreed | start kept |
| L3-G07 | 129–159 | 129–135.6 | revised | end set: the slope, intercept and line equation are found by here; what follows uses the line to predict; start kept (answer begins 3-9 s earlier, within 10 s) |
| L3-G08 | 453–483 | 453–542.7 | revised | end set at the 90 s cap: the splitting procedure continues past it; start kept |
| L3-G09 | 1536–1566 | 1536–1625.9 | revised | end set at the 90 s cap: explanation and demo continue to about 1630.6; start kept |
| L3-G10 | 1729–1759 | 1729–1735.9 | revised | end set: the effect of raising/lowering the value ends here; start kept |
| L3-O01 | 1440–1470 | 1440–1451.6 | revised | end set: the effect of the random splitter ends here, then max depth starts; start kept (answer begins 4.5 s earlier) |
| L3-O02 | 1645–1675 | 1634.8–1692.8 | revised | start moved 10.2 s earlier: min samples leaf is defined from 1634.8, before the writer's example at 1645; end set where both leaf parameters are summed up |
| L4-G01 | 305–321, 836–965 | 305–321, 836–965 | agreed | starts of both spans kept |
| L4-G02 | 323–333 | 323–333 | agreed | start kept |
| L4-G03 | 336–347 | 336–347 | agreed | start kept |
| L4-G04 | 380–463 | 380–463 | agreed | start kept |
| L4-G05 | 495–568 | 495–568 | agreed | start kept |
| L4-G06 | 568–588 | 568–588 | agreed | start kept |
| L4-G07 | 600–656 | 600–656 | agreed | start kept |
| L4-G08 | 696–788 | 696–788 | agreed | start kept |
| L4-G09 | 110–140 | 65.7–154.3 | revised | start moved 44.3 s earlier: the formal definition of feature engineering starts at 65.7; end set at the 90 s cap from the new start (the explanation continues to about 199.5) |
| L4-G10 | 200–230 | 200–229.2 | revised | end set: the pipeline description ends here; start kept |
| L4-G11 | 649–679 | 649–656.5 | revised | end set: the line after outlier removal is described by here; start kept |
| L4-O01 | 101–131 | 88.8–102.9 | revised | start moved 12.2 s earlier: the reason (data cannot be given directly, it must be prepared) starts at 88.8; end set where the good results that preparation brings are stated |
| L4-O02 | 408–438 | 408–414 | revised | end set: the library and what it does not accept are named by here; start kept |
| L4-O03 | 418–448 | 418–434.6 | revised | end set: remove or fill missing values, filling first; start kept |
| L4-O04 | 453–483 | 453–468.4 | revised | end set: the filling methods end where the name imputation is given; start kept |
| L4-O05 | 577–607 | 577–587.5 | revised | end set: the age ranges end where the name binning is given; start kept |
| L4-O06 | 626–656 | 626–641.3 | revised | end set: how the regression line is drawn, including through the outliers; start kept |
| L4-O07 | 1049–1079 | 1049–1062.4 | revised | end set: the pixel count is given by here; start kept |
| L4-O08 | 1075–1105 | 1075–1124.3 | revised | end set: the conversion into tabular data is described by here; start not changed (Amendment 4 rule 4) |
| L4-O09 | 1135–1165 | 1135–1137.2 | revised | end set: each pixel is a feature; start kept |
| L4-O10 | 1358–1388 | 1358–1365.9 | revised | end set: the direct answer ends here, before the passage names PCA; start kept |

## Notes for Bilal (judge by watching; Claude changed nothing for these beyond the table)

- **L3-G10:** Bilal to judge: the answer is that a high value overfits and a low value underfits (Amendment 1 point 6 names overfitting/underfitting as excluded concepts; the question names max leaf nodes).
- **L3-O01:** Bilal to judge: the answer is that random reduces overfitting (Amendment 1 point 6; the question names the random option).
- **L4-G01:** Bilal to judge: the feature-construction chapter runs to about 996.2 (writer's second span ends at 965); writer-set ends are not changed by Claude.
- **L4-G02:** Note only (Amendment 4 rule 4): a feature-selection chapter starts at 1000.2 and runs to about 1205.1 (MNIST example); Bilal judges by watching whether to add a span.
- **L4-G03:** Note only (Amendment 4 rule 4): a feature-extraction chapter starts at about 1207.4 and runs to about 1458.6; its part from about 1381.9 to 1449.9 is explicitly PCA (Amendment 1 point 6), so any added span must avoid it.
- **L4-O08:** Note only: the sentence answering the question begins at 1073.8, consistent with the writer's start 1075; Bilal confirms by watching.
- **L4-O10:** Bilal to judge: from 1381.9 the speaker says this axis example is the PCA example; the passage is a PCA example even though the question does not name PCA (Amendment 1 point 6, Amendment 3 point 6).

## Decisions on the notes (Bilal, 2026-12-23)

L4-O10, L3-G10 and L3-O01 kept (disclosed in Amendment 4); L4-G09's 90 s cap counts from the moved start; L4-G01, G02, G03 and O08 unchanged.

## Rule 8: spans longer than 60 s split into equal parts of at most 30 s

Hit rule (`tools/eval_retrieval/score.py` lines 11, 52–53): a single window must cover at least 50% of one span; windows are never combined. Window grids: L3 71 windows, L4 50 windows (`windows.json` of each lecture's index stage).

| id | original | stored as |
|---|---|---|
| L3-G01 | 118–180 | 118–138.667, 138.667–159.333, 159.333–180 |
| L3-G08 | 453–542.7 | 453–482.9, 482.9–512.8, 512.8–542.7 |
| L3-G09 | 1536–1625.9 | 1536–1565.97, 1565.97–1595.93, 1595.93–1625.9 |
| L4-G01 | 305–321, 836–965 | 305–321, 836–861.8, 861.8–887.6, 887.6–913.4, 913.4–939.2, 939.2–965 |
| L4-G04 | 380–463 | 380–407.667, 407.667–435.333, 435.333–463 |
| L4-G05 | 495–568 | 495–519.333, 519.333–543.667, 543.667–568 |
| L4-G08 | 696–788 | 696–719, 719–742, 742–765, 765–788 |
| L4-G09 | 65.7–154.3 | 65.7–95.233, 95.233–124.767, 124.767–154.3 |

Twins copy their partner's split spans (L3-G01r, L3-G08r, L4-G04r, L4-G05r, L4-G08r).

## Hittability after rule 8 (every question and twin)

| id | shape | spans | best single-window coverage | windows that could hit |
|---|---|---|---|---|
| L3-G01 | graph | 3 | 1.0 | 2 |
| L3-G01r | graph | 3 | 1.0 | 2 |
| L3-G02 | graph | 1 | 1.0 | 1 |
| L3-G02r | graph | 1 | 1.0 | 1 |
| L3-G03 | graph | 1 | 0.923 | 1 |
| L3-G03r | graph | 1 | 0.923 | 1 |
| L3-G04 | graph | 1 | 0.619 | 1 |
| L3-G04r | graph | 1 | 0.619 | 1 |
| L3-G05 | graph | 1 | 0.509 | 1 |
| L3-G05r | graph | 1 | 0.509 | 1 |
| L3-G06 | graph | 1 | 1.0 | 1 |
| L3-G06r | graph | 1 | 1.0 | 1 |
| L3-G07 | graph | 1 | 1.0 | 1 |
| L3-G08 | graph | 3 | 0.91 | 3 |
| L3-G08r | graph | 3 | 0.91 | 3 |
| L3-G09 | graph | 3 | 0.803 | 3 |
| L3-G10 | graph | 1 | 1.0 | 1 |
| L3-G10e | graph | 1 | 1.0 | 1 |
| L3-O01 | ordin | 1 | 1.0 | 1 |
| L3-O01e | ordin | 1 | 1.0 | 1 |
| L3-O02 | ordin | 1 | 0.517 | 1 |
| L3-O02e | ordin | 1 | 0.517 | 1 |
| L4-G01 | graph | 6 | 1.0 | 5 |
| L4-G02 | graph | 1 | 0.7 | 1 |
| L4-G03 | graph | 1 | 1.0 | 1 |
| L4-G04 | graph | 3 | 0.639 | 2 |
| L4-G04r | graph | 3 | 0.639 | 2 |
| L4-G05 | graph | 3 | 1.0 | 3 |
| L4-G05r | graph | 3 | 1.0 | 3 |
| L4-G06 | graph | 1 | 0.9 | 1 |
| L4-G07 | graph | 1 | 0.536 | 1 |
| L4-G07r | graph | 1 | 0.536 | 1 |
| L4-G08 | graph | 4 | 1.0 | 3 |
| L4-G08r | graph | 4 | 1.0 | 3 |
| L4-G09 | graph | 3 | 0.854 | 3 |
| L4-G10 | graph | 1 | 0.658 | 1 |
| L4-G11 | graph | 1 | 1.0 | 1 |
| L4-G11e | graph | 1 | 1.0 | 1 |
| L4-O01 | ordin | 1 | 0.915 | 1 |
| L4-O01r | ordin | 1 | 0.915 | 1 |
| L4-O02 | ordin | 1 | 1.0 | 1 |
| L4-O02e | ordin | 1 | 1.0 | 1 |
| L4-O03 | ordin | 1 | 0.88 | 1 |
| L4-O04 | ordin | 1 | 1.0 | 1 |
| L4-O04e | ordin | 1 | 1.0 | 1 |
| L4-O05 | ordin | 1 | 1.0 | 1 |
| L4-O06 | ordin | 1 | 0.739 | 1 |
| L4-O07 | ordin | 1 | 0.925 | 1 |
| L4-O08 | ordin | 1 | 0.609 | 1 |
| L4-O08e | ordin | 1 | 0.609 | 1 |
| L4-O09 | ordin | 1 | 1.0 | 1 |
| L4-O10 | ordin | 1 | 1.0 | 1 |
| L4-O10e | ordin | 1 | 1.0 | 1 |

Unhittable: 0 of 53.
