# M9 test-lecture questions (ADR-0061)

One folder per test lecture: `roles.json` (role, writer, span checker, the freeze tag) and `questions.json` (the questions and gold spans). Writers (ADR-0061 Amendment 3, replacing Amendment 2's roles): every question in L3 and L4 comes from Bilal's notes; twins marked [CT] were translated by Claude; spans are checked by Claude against the transcript (Amendment 4: edges only, no new spans). All stay blind to the lecture's model labels and graph and run no search or ask on it (decision 6). Claude does not open a `questions.json` before tag `m9-router-frozen`; tools print counts only.

## `questions.json`, format `m9-questions-v1`

Top level: `format`, `lecture_id`, `name`, `status` (`draft` until the freeze), `rules`, `minimums`, `questions`, `removed`.

Each entry in `questions` (the `gold_spans.json` fields plus `shape`, `pair_of` and `span_check`):

| Field | Value |
|---|---|
| `id` | `L3-G01`, … for graph-shaped, `L3-O01`, … for ordinary (`L4-…` for L4); a Roman Urdu twin of an English question is its partner's id + `r` (`L3-G01r`), an English twin of a Roman Urdu question its partner's id + `e` (`L3-O01e`) |
| `writer` | whose notes the question comes from (`bilal` for every L3 and L4 entry, Amendment 3) |
| `translated_by` | on a twin translated by Claude only: `claude` (Amendment 3 point 4) |
| `question` | the question as a student would ask it; not copied from or generated from the transcript |
| `set` | `en` (English or mostly English) or `roman` (Roman Urdu) |
| `shape` | `graph-shaped` (names a concept the lecture teaches) or `ordinary` (names none); a twin has its partner's shape |
| `pair_of` | on a twin only: the partner's id; otherwise omit or `null` |
| `spans` | gold spans in seconds, `[[start, end], …]`, from watching the video; a twin carries its partner's spans |
| `original_spans` | only where Amendment 4 rule 8 split a span longer than 60 s into equal parts of at most 30 s: the spans before splitting |
| `end_estimated` | `true` if the writer gave only a start and end = start + 30 s; the span checker sets the true end and makes it `false`; no freeze while any entry is `true` |
| `verified_by` | how the times were fixed: `watching`, or `watching+transcript` if checked against transcript times |
| `span_check` | filled by the span checker (Claude from the transcript, Amendment 4; log `docs/evidence/m9/span_check_claude.md`): `{"by": "claude-transcript", "result": "agreed" \| "revised", "note": "…"}`; a revision and its resolution are written here |
| `note` | optional, the writer's own note |

`removed`: questions taken out before the freeze, each `{"id", "reason"}` (for example a break of Amendment 1 point 6). Twins (entries with `pair_of`) never count in the router or reranker gates.

Minimums (decision 6, Amendments 2 and 3): per lecture at least 6 graph-shaped and 2 ordinary independent questions, plus 10 twin pairs (at least 4 graph-shaped, at least 4 ordinary; 2 ordinary for L3); pooled over the frozen test lectures at least 20 graph-shaped and 12 ordinary.

Freeze: validate, then tag `m9-<lecture_id>-questions-frozen`.
