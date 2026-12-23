# M9 test-lecture questions (ADR-0061)

One folder per test lecture: `roles.json` (role, writer, span checker, the freeze tag) and `questions.json` (the questions and gold spans). Writers (ADR-0061 Amendment 2): Bilal writes the graph-shaped questions and their twins, Fatima the ordinary questions and their twins; span checks are crossed (Fatima checks Bilal's, Bilal checks Fatima's). All stay blind to the lecture's model labels and graph and run no search or ask on it (decision 6). Claude does not open a `questions.json` before tag `m9-router-frozen`; tools print counts only.

## `questions.json`, format `m9-questions-v1`

Top level: `format`, `lecture_id`, `name`, `status` (`draft` until the freeze), `rules`, `minimums`, `questions`, `removed`.

Each entry in `questions` (the `gold_spans.json` fields plus `shape`, `pair_of` and `span_check`):

| Field | Value |
|---|---|
| `id` | `L3-G01`, … for graph-shaped, `L3-O01`, … for ordinary (`L4-…` for L4); a Roman Urdu twin is its partner's id + `r` (`L3-O03r`) |
| `writer` | `bilal` (graph-shaped and their twins) or `fatima` (ordinary and their twins) |
| `question` | the question as a student would ask it; not copied from or generated from the transcript |
| `set` | `en` (English or mostly English) or `roman` (Roman Urdu) |
| `shape` | `graph-shaped` (names a concept the lecture teaches) or `ordinary` (names none); a twin has its partner's shape |
| `pair_of` | on a twin only: the partner's id; otherwise omit or `null` |
| `spans` | gold spans in seconds, `[[start, end], …]`, from watching the video; a twin carries its partner's spans |
| `verified_by` | how the times were fixed: `watching`, or `watching+transcript` if checked against transcript times |
| `span_check` | filled by the other person: `{"by": "fatima" \| "bilal", "result": "agreed" \| "revised", "note": "…"}`; a revision and its resolution are written here |
| `note` | optional, the writer's own note |

`removed`: questions taken out before the freeze, each `{"id", "reason"}` (for example a break of Amendment 1 point 6). Twins (entries with `pair_of`) never count in the router or reranker gates.

Minimums (decision 6, Amendment 2): per lecture at least 6 graph-shaped and 10 ordinary independent questions, plus 10 Roman Urdu twin pairs (at least 4 graph-shaped, at least 4 ordinary); at least 20 graph-shaped pooled over the frozen test lectures.

Freeze: validate, then tag `m9-<lecture_id>-questions-frozen`.
