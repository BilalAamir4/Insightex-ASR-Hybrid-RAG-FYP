"""M8 canonicalisation (ADR-0059 decisions 1, 4 and 6; note of 2026-12-13): items, the merge arms and node names.

Pure functions, no I/O and no model calls: the embedding vectors (arms B and C) and the LLM confirmations (arm C) are
passed in, so the same code runs in `insightex graph-eval`, in the `graph` stage and in tests on synthetic input.

- **Items** (decision 1): the distinct raw concept labels of one lecture's extraction after NFC normalisation and
  trimming, in first-appearance order (window index, then position in the window). Model aliases are not items;
  each item keeps the aliases recorded on its records.
- **Units**: the arm A clusters. Arms B and C merge units, never split them.
- **Arm 0**: one node per item. **Arm A**: equal keys merge; an item also merges with an item that has a recorded
  model alias (at most `alias_max_tokens` tokens) with the same key. **Arm B**: complete linkage over the units'
  cosine similarity at or above tau. **Arm C**: candidate pairs (cosine at or above tau_low, plus initials pairs)
  confirmed by the LLM, complete linkage over "confirmed".
- **Names** (decision 6): the node label is a raw label (Latin script first, then most windows, then earliest), a
  short label takes a long form that expands it, and the aliases are every other name deduplicated by key. An alias
  key claimed by two nodes is dropped from both and counted (note of 2026-12-13).

Two readings of decision 4, recorded in the ADR-0059 note of 2026-12-15:
- "an item whose key is 3 characters or shorter never merges by embedding" applies to the unit's embedded key (the
  key of its first item), spaces not counted, in arm B and to arm C's cosine candidates; arm C's initials candidates
  are exempt, because pairing a short key with its expansion is what they are for;
- an empty key (a label of punctuation only) never merges by rule and is never an alias.

Nothing here prints or logs a label.
"""

from __future__ import annotations

import unicodedata
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

from insightex.graph.graph_schema import arm_a_key, is_latin_script

Position = tuple[int, int]  # (window index, position of the concept in the window)


@dataclass
class Alias:
    text: str
    first: Position


@dataclass
class Item:
    label: str
    key: str
    first: Position
    windows: set[int] = field(default_factory=set)
    aliases: list[Alias] = field(default_factory=list)  # distinct (NFC-trimmed) model aliases, first appearance order

    @property
    def n_windows(self) -> int:
        return len(self.windows)


@dataclass
class Lecture:
    items: list[Item]
    records: int  # concept records read
    windows: list[int]  # window indices with a record
    model_relations: list[tuple[int, str, str, str]]  # (window index, head label, relation, tail label)


def nfc_strip(text: str) -> str:
    return unicodedata.normalize("NFC", text).strip()


def build_items(extraction: dict[str, Any]) -> Lecture:
    """Items of a schema v1 extraction document (the production stage's `extraction.json`)."""
    by_label: dict[str, Item] = {}
    records = 0
    windows: list[int] = []
    relations: list[tuple[int, str, str, str]] = []
    for rec in sorted(extraction["windows"], key=lambda r: int(r["window"]["window_index"])):
        idx = int(rec["window"]["window_index"])
        windows.append(idx)
        for pos, concept in enumerate(rec.get("concepts") or []):
            records += 1
            label = nfc_strip(concept["label"])
            if not label:
                continue
            item = by_label.get(label)
            if item is None:
                item = by_label[label] = Item(label=label, key=arm_a_key(label), first=(idx, pos))
            item.windows.add(idx)
            for alias in concept.get("aliases") or []:
                text = nfc_strip(alias)
                if text and text != label and all(a.text != text for a in item.aliases):
                    item.aliases.append(Alias(text, (idx, pos)))
        for r in rec.get("relations") or []:
            relations.append((idx, nfc_strip(r["head"]), r["type"], nfc_strip(r["tail"])))
    return Lecture(items=list(by_label.values()), records=records, windows=windows, model_relations=relations)


def n_tokens(text: str) -> int:
    return len(text.split())


def compact_len(key: str) -> int:
    return len(key.replace(" ", ""))


# ---------- arm 0 and arm A ----------


def arm_zero(items: Sequence[Item]) -> list[list[int]]:
    return [[i] for i in range(len(items))]


class _UnionFind:
    def __init__(self, n: int) -> None:
        self.parent = list(range(n))

    def find(self, x: int) -> int:
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[max(ra, rb)] = min(ra, rb)

    def groups(self) -> list[list[int]]:
        out: dict[int, list[int]] = {}
        for i in range(len(self.parent)):
            out.setdefault(self.find(i), []).append(i)
        return sorted(out.values(), key=lambda g: g[0])


def arm_a(items: Sequence[Item], alias_max_tokens: int) -> list[list[int]]:
    """Equal non-empty keys merge; an item also merges with an item whose recorded model alias (at most
    `alias_max_tokens` tokens) has the item's key. Clusters in first-appearance order, members ascending."""
    uf = _UnionFind(len(items))
    by_key: dict[str, int] = {}
    for i, it in enumerate(items):
        if not it.key:
            continue
        if it.key in by_key:
            uf.union(by_key[it.key], i)
        else:
            by_key[it.key] = i
    for i, it in enumerate(items):
        for alias in it.aliases:
            if n_tokens(alias.text) > alias_max_tokens:
                continue
            key = arm_a_key(alias.text)
            if key and key in by_key:
                uf.union(i, by_key[key])
    return uf.groups()


# ---------- arms B and C ----------


def unit_text(items: Sequence[Item], unit: Sequence[int]) -> str:
    """Decision 4: the text embedded for a unit is the arm A key of its first item."""
    return items[unit[0]].key


def embeddable(items: Sequence[Item], units: Sequence[Sequence[int]], min_chars: int) -> list[bool]:
    return [compact_len(unit_text(items, u)) >= min_chars for u in units]


def complete_linkage(n: int, linkage: Callable[[int, int], float | None], threshold: float,
                     allowed: Sequence[bool]) -> list[list[int]]:
    """Agglomerative clustering of n units, complete linkage: two clusters merge only if every cross pair has
    linkage >= threshold (None counts as never). At each step the pair with the highest cluster linkage merges; ties
    go to the pair with the smallest (first, second) cluster index. Units not `allowed` stay alone."""
    clusters: list[list[int]] = [[u] for u in range(n)]
    alive = [allowed[u] for u in range(n)]
    link: dict[tuple[int, int], float | None] = {}
    for a in range(n):
        for b in range(a + 1, n):
            if alive[a] and alive[b]:
                link[(a, b)] = linkage(a, b)
    while True:
        best: tuple[float, int, int] | None = None
        for (a, b), v in link.items():
            if v is None or v < threshold:
                continue
            if best is None or v > best[0] or (v == best[0] and (a, b) < (best[1], best[2])):
                best = (v, a, b)
        if best is None:
            break
        _, a, b = best
        clusters[a] = sorted(clusters[a] + clusters[b])
        clusters[b] = []
        alive[b] = False
        for k in range(n):
            if k in (a, b) or not alive[k]:
                continue
            ka, kb = (min(k, a), max(k, a)), (min(k, b), max(k, b))
            va, vb = link.get(ka), link.get(kb)
            link[ka] = None if va is None or vb is None else min(va, vb)
        link = {p: v for p, v in link.items() if b not in p}
    return [c for c in clusters if c]


def arm_b(items: Sequence[Item], units: Sequence[Sequence[int]], sim: Any, tau: float,
          min_chars: int) -> list[list[int]]:
    """Units (arm A clusters) merged by complete linkage over cosine similarity `sim[i][j]` >= tau."""
    ok = embeddable(items, units, min_chars)
    groups = complete_linkage(len(units), lambda a, b: float(sim[a][b]), tau, ok)
    return _expand(units, groups)


def _initials(key: str) -> str:
    return "".join(t[0] for t in key.split())


def initials_pairs(items: Sequence[Item], units: Sequence[Sequence[int]]) -> dict[tuple[int, int], tuple[int, int]]:
    """Unit pairs where a 2-to-5-letter single-token key of one unit equals the initials of a multi-word key of the
    other (decision 4). Value: (item of the short key, item of the long key), the first such pair found."""
    out: dict[tuple[int, int], tuple[int, int]] = {}
    for ua, unit_a in enumerate(units):
        for ub, unit_b in enumerate(units):
            if ua == ub:
                continue
            for i in unit_a:
                short = items[i].key
                if not (short.isalpha() and 2 <= len(short) <= 5):
                    continue
                for j in unit_b:
                    long_key = items[j].key
                    if n_tokens(long_key) >= 2 and _initials(long_key) == short:
                        pair = (min(ua, ub), max(ua, ub))
                        out.setdefault(pair, (i, j))
    return out


@dataclass(frozen=True)
class Candidate:
    units: tuple[int, int]  # (smaller, larger) unit index
    cosine: float
    initials: bool
    names: tuple[str, str]  # the raw labels shown to the LLM, first-appearing unit first


def arm_c_candidates(items: Sequence[Item], units: Sequence[Sequence[int]], sim: Any, tau_low: float,
                     min_chars: int) -> list[Candidate]:
    """Candidate unit pairs: cosine >= tau_low between embeddable units, plus every initials pair. Sorted by cosine
    (highest first), then unit indices. Names: the units' first items' labels, or the matching labels of an
    initials pair."""
    ok = embeddable(items, units, min_chars)
    init = initials_pairs(items, units)
    out: list[Candidate] = []
    for a in range(len(units)):
        for b in range(a + 1, len(units)):
            cos = float(sim[a][b])
            by_cos = ok[a] and ok[b] and cos >= tau_low
            if not by_cos and (a, b) not in init:
                continue
            if (a, b) in init:
                i, j = init[(a, b)]
                names = (items[i].label, items[j].label) if items[i].first <= items[j].first else \
                    (items[j].label, items[i].label)
            else:
                names = (items[units[a][0]].label, items[units[b][0]].label)
            out.append(Candidate((a, b), cos, (a, b) in init, names))
    return sorted(out, key=lambda c: (-c.cosine, c.units))


def arm_c(units: Sequence[Sequence[int]], candidates: Sequence[Candidate], confirmed: set[tuple[int, int]]
          ) -> list[list[int]]:
    """Complete linkage over "confirmed": candidates are taken in order, and two clusters merge only if every cross
    pair of their units is a confirmed candidate."""
    n = len(units)
    cluster_of = list(range(n))
    members: dict[int, list[int]] = {u: [u] for u in range(n)}
    for c in candidates:
        if c.units not in confirmed:
            continue
        p, q = cluster_of[c.units[0]], cluster_of[c.units[1]]
        if p == q:
            continue
        if all((min(x, y), max(x, y)) in confirmed for x in members[p] for y in members[q]):
            keep, gone = min(p, q), max(p, q)
            members[keep] = sorted(members[keep] + members.pop(gone))
            for u in members[keep]:
                cluster_of[u] = keep
    return _expand(units, sorted(members.values(), key=lambda g: g[0]))


def _expand(units: Sequence[Sequence[int]], groups: Sequence[Sequence[int]]) -> list[list[int]]:
    """Unit groups -> item clusters, ordered by first item."""
    return sorted((sorted(i for u in g for i in units[u]) for g in groups), key=lambda c: c[0])


# ---------- names (decision 6) ----------


@dataclass
class Name:
    text: str
    key: str
    latin: bool
    n_windows: int
    first: Position
    is_alias: bool


@dataclass
class Node:
    items: list[int]
    label: str
    aliases: list[str]
    windows: list[int]
    first: Position


@dataclass
class Naming:
    nodes: list[Node]
    dropped_long_aliases: int
    dropped_shared_aliases: int
    non_latin_labels: int


def _rank(n: Name) -> tuple:
    return (not n.latin, -n.n_windows, n.first)


def _pick(names: Sequence[Name]) -> Name:
    return min(names, key=_rank)


def name_cluster(items: Sequence[Item], cluster: Sequence[int], alias_max_tokens: int,
                 short_max_chars: int) -> tuple[Name, list[Name], int]:
    """(label, every other name, long model aliases dropped) for one cluster."""
    raw = [Name(items[i].label, items[i].key, is_latin_script(items[i].label), items[i].n_windows, items[i].first,
                False) for i in cluster]
    aliases: list[Name] = []
    alias_owner_key: list[str] = []  # key of the item each alias is recorded on
    dropped = 0
    seen_long: set[str] = set()
    for i in cluster:
        for a in items[i].aliases:
            if n_tokens(a.text) > alias_max_tokens:
                if a.text not in seen_long:
                    seen_long.add(a.text)
                    dropped += 1
                continue
            # a model alias counts with the windows and first appearance of the item it is recorded on
            aliases.append(Name(a.text, arm_a_key(a.text), is_latin_script(a.text), items[i].n_windows,
                                items[i].first, True))
            alias_owner_key.append(items[i].key)
    latin_raw = [n for n in raw if n.latin]
    if latin_raw:
        label = _pick(latin_raw)
    else:
        latin_aliases = [n for n in aliases if n.latin]
        label = _pick(latin_aliases) if latin_aliases else _pick(raw)
    short = label.key.replace(" ", "")
    if short and len(short) <= short_max_chars:
        long_forms = [n for n in raw if compact_len(n.key) > short_max_chars and _initials(n.key) == short]
        long_forms += [n for n, owner in zip(aliases, alias_owner_key, strict=True)
                       if compact_len(n.key) > short_max_chars
                       and (_initials(n.key) == short or owner == label.key)]
        if long_forms:
            label = _pick(long_forms)
    others = [n for n in raw + aliases if n is not label]
    return label, others, dropped


def name_nodes(items: Sequence[Item], clusters: Sequence[Sequence[int]], alias_max_tokens: int,
               short_max_chars: int) -> Naming:
    """Nodes in first-appearance order with labels and aliases (decision 6, note of 2026-12-13)."""
    drafts: list[tuple[list[int], Name, list[Name]]] = []
    dropped_long = 0
    for cluster in sorted(clusters, key=lambda c: min(items[i].first for i in c)):
        label, others, dropped = name_cluster(items, sorted(cluster, key=lambda i: items[i].first), alias_max_tokens,
                                              short_max_chars)
        dropped_long += dropped
        drafts.append((list(cluster), label, others))
    # aliases deduplicated by key (first appearance kept), never with the label's key, never empty
    alias_sets: list[dict[str, str]] = []
    for _, label, others in drafts:
        kept: dict[str, str] = {}
        for n in sorted(others, key=lambda n: (n.first, n.is_alias)):
            if n.key and n.key != label.key and n.key not in kept:
                kept[n.key] = n.text
        alias_sets.append(kept)
    claims: dict[str, int] = {}
    for kept in alias_sets:
        for key in kept:
            claims[key] = claims.get(key, 0) + 1
    dropped_shared = 0
    nodes: list[Node] = []
    non_latin = 0
    for (cluster, label, _), kept in zip(drafts, alias_sets, strict=True):
        aliases = []
        for key, text in kept.items():
            if claims[key] > 1:
                dropped_shared += 1
            else:
                aliases.append(text)
        windows = sorted({w for i in cluster for w in items[i].windows})
        first = min(items[i].first for i in cluster)
        non_latin += not is_latin_script(label.text)
        nodes.append(Node(items=sorted(cluster), label=label.text, aliases=sorted(aliases), windows=windows,
                          first=first))
    return Naming(nodes, dropped_long, dropped_shared, non_latin)
