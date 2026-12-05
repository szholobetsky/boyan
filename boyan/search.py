"""A query in the project's own words: the vocabulary's names it asks about, their files, and the
D-masks words — boyan's answer to magura and to people.

  names   the K past tasks nearest to the query vote: every name gets
          sum over the neighbours of  similarity x Dice(name's files, the neighbour's files);
          the TOP_NAMES best (simrgl exp17.6: the oracle's name first in 45 / 38 / 31 of 100 queries —
          developers / a newcomer / a small model's paraphrases)
  files   the files of those names, ranked by the neighbours' votes (similarity of each neighbour
          task that changed the file) — magura's fifth source
  words   the D-masks guesses for the query (masks.py) — magura appends them to the query it gives
          the other sources (exp16.5); the names are chosen from the query as is (exp17.8: D1 >= D2)
"""
from __future__ import annotations

import json
import os
import threading
from collections import Counter, defaultdict
from pathlib import Path

from . import masks, neighbours, progress, text
from .vocab import dice

TOP_NAMES = 3
MAX_FILES = 50
_cache, _lock = {}, threading.Lock()


class Index:
    def __init__(self, d):
        d = Path(d)
        self.dir = d
        self.meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
        v = json.loads((d / "vocabulary.json").read_text(encoding="utf-8"))
        self.vocabulary = v
        self.names = {n["name"]: n for n in v["names"]}
        self.files = {n["name"]: set(n["files"]) for n in v["names"]}
        self.groups = {g["name"]: g for g in v.get("groups", [])}       # indexes before 2026-11-05: none
        self.tasks = {k: set(fs) for k, fs in json.loads((d / "tasks.json").read_text(encoding="utf-8")).items()}
        self.code_words = set((d / "code_words.txt").read_text(encoding="utf-8").split())
        self._model = None
        self._gaps = None

    @property
    def gap_rules(self):
        """gaps.json's rules (an index before 2026-11-05: none — no GAP lines)."""
        if self._gaps is None:
            from . import gaps
            self._gaps = gaps.load(str(self.dir / "gaps.json"))
        return self._gaps

    @property
    def model(self):
        if self._model is None and self.meta.get("masks") and (self.dir / "masks.model").is_file():
            progress.step("loading the D-masks model (gensim)")
            self._model = masks.load(str(self.dir / "masks.model"))
        return self._model

    def neighbours(self, query, k=neighbours.K):
        nb = self.meta.get("neighbours") or {}
        if nb.get("kind") == "simargl" and os.path.isdir(nb.get("store") or ""):   # an imported index: not here
            progress.step("similar past tasks (simargl: embedding the query)")
            try:
                return neighbours.simargl(nb["store"], nb.get("project") or "default", query, k), "simargl"
            except ImportError:
                pass                                     # simargl not on this machine: the word index
        progress.step("similar past tasks (bm25)")
        return neighbours.bm25(str(self.dir / "tasks.db"), query, k), "bm25"

    def translate(self, query, top=TOP_NAMES):
        """-> ([(name, score)], {file: votes}, how the neighbours were found)."""
        near, how = self.neighbours(query)
        score, votes = Counter(), Counter()
        for t, sim in near:
            fs = self.tasks.get(t)
            if not fs:
                continue
            for name, nf in self.files.items():
                d = dice(nf, fs)
                if d:
                    score[name] += sim * d
            for f in fs:
                votes[f] += sim
        return [(n, round(s, 4)) for n, s in score.most_common(top)], votes, how

    def expand(self, query, top=masks.TOP):
        m = self.model
        if m is None:
            return []
        progress.step("guessing the project's words (D-masks)")
        return masks.expand(m, query, self.code_words, top)

    def search(self, query, k=MAX_FILES, top_names=TOP_NAMES, with_words=True):
        q = (query or "").strip()
        if not q:
            raise ValueError("type a query: a task, a question, a few words")
        names, votes, how = self.translate(q, top_names)
        said = set(text.words(q))
        groups = [{"name": g, "files": len(self.groups[g]["files"]), "names": len(self.groups[g]["names"]),
                   "titles": self.groups[g].get("titles", 0)} for g in sorted(said & set(self.groups))]
        pool = {}
        for n, _ in names:
            for f in self.files[n]:
                pool.setdefault(f, []).append(n)
        ranked = sorted(pool, key=lambda f: (-votes.get(f, 0), f))[:k]
        files = [{"file": f, "score": round(votes.get(f, 0), 4), "why": ", ".join(pool[f])} for f in ranked]
        return {"files": files, "names": [{"name": n, "score": s, "files": len(self.files[n]),
                                           "parent": self.names[n].get("parent"),
                                           "group": self.names[n].get("group")} for n, s in names],
                "groups": groups,           # the query's own words that are groups (for people: the map)
                "words": self.expand(q) if with_words else [], "neighbours": how,
                "masks": bool(self.meta.get("masks")), "project": self.meta.get("project")}

    def tree(self):
        """The groups and the nested names as a tree, broad first: a group holds its narrower groups and the
        names whose narrowest group it is (a name with a parent name stays under it); then the names of no
        group. [{name, kind: group|name, files, explains | titles, children: [...]}]"""
        kids, in_group = {}, {}
        for n in self.vocabulary["names"]:
            if n.get("parent"):
                kids.setdefault(n["parent"], []).append(n)
            else:
                in_group.setdefault(n.get("group"), []).append(n)
        order = lambda x: (-len(x["files"]), x["name"])

        def node(n):
            return {"name": n["name"], "kind": "name", "rank": n["rank"], "files": len(n["files"]),
                    "explains": n["explains"], "children": [node(c) for c in sorted(kids.get(n["name"], []), key=order)]}

        def group(g):
            subs = [group(h) for h in sorted(self.groups.values(), key=order) if h.get("parent") == g["name"]]
            return {"name": g["name"], "kind": "group", "files": len(g["files"]), "titles": g["titles"],
                    "names": len(g["names"]), "children": subs + [node(n) for n in sorted(in_group.get(g["name"], []), key=order)]}
        top = [group(g) for g in sorted(self.groups.values(), key=order) if not g.get("parent")]
        return top + [node(n) for n in sorted(in_group.get(None, []), key=order)]

    def group(self, name):
        """A group's card: its files, the names it holds, its broader and narrower groups."""
        g = self.groups[name]
        chain, p = [], g.get("parent")
        while p:
            chain.insert(0, p)
            p = self.groups[p].get("parent")
        subs = sorted(h["name"] for h in self.groups.values() if h.get("parent") == name)
        return {"name": name, "kind": "group", "files": g["files"], "names": g["names"], "titles": g["titles"],
                "chain": chain, "groups": subs}


    def graph(self, min_dice=0.2, per_node=4):
        """The vocabulary as a diagram: a node per name (its files, the past tasks it explains, its parent,
        its area = the folder most of its files lie in, cut to 3 levels) and the links between names —
        parent -> child, and the names that share files (Dice >= min_dice, each name's per_node
        strongest; nothing new is learned, it is read from the names' files).
        Returns {"nodes": [...], "links": [{a, b, dice, kind: parent|shared}], "areas": [[area, names]],
        "groups": [[group, names]], "members": {group: {names, files, parent}}} (a node's group: the
        narrowest group holding it, vocab.find_groups; members: every name a group holds — the circles
        drawn around them when the map shows groups)."""
        names = self.vocabulary["names"]

        def area(fs):
            c = Counter("/".join(f.split("/")[:-1][:3]) or "." for f in fs)
            return c.most_common(1)[0][0] if c else "."
        nodes = [{"name": n["name"], "rank": n["rank"], "files": len(n["files"]), "explains": n["explains"],
                  "parent": n.get("parent"), "area": area(n["files"]), "group": n.get("group")} for n in names]
        holders = defaultdict(list)
        for i, n in enumerate(names):
            for f in n["files"]:
                holders[f].append(i)
        shared = Counter()
        for ids in holders.values():
            for x in range(len(ids)):
                for y in range(x + 1, len(ids)):
                    shared[ids[x], ids[y]] += 1
        best = defaultdict(list)
        for (i, j), c in shared.items():
            d = 2 * c / (len(names[i]["files"]) + len(names[j]["files"]))
            if d >= min_dice:
                best[i].append((d, j))
                best[j].append((d, i))
        keep = {}
        for i, lst in best.items():
            for d, j in sorted(lst, reverse=True)[:per_node]:
                keep[min(i, j), max(i, j)] = d
        idx = {n["name"]: i for i, n in enumerate(names)}
        links = [{"a": n["parent"], "b": n["name"], "kind": "parent",
                  "dice": round(keep.pop((min(i, idx[n["parent"]]), max(i, idx[n["parent"]])), 0), 3)}
                 for i, n in enumerate(names) if n.get("parent") in idx]
        links += [{"a": names[i]["name"], "b": names[j]["name"], "kind": "shared", "dice": round(d, 3)}
                  for (i, j), d in sorted(keep.items())]
        areas = Counter(x["area"] for x in nodes).most_common()
        groups = Counter(x["group"] for x in nodes if x["group"]).most_common()
        members = {g: {"names": [x for x in v["names"] if x in idx], "files": len(v["files"]), "parent": v.get("parent")}
                   for g, v in self.groups.items()}
        return {"nodes": nodes, "links": links, "areas": [list(a) for a in areas], "groups": [list(g) for g in groups],
                "members": members}


def open_index(d):
    """A loaded index, kept while its meta.json is unchanged."""
    d = Path(d).resolve()
    key = str(d)
    mtime = os.path.getmtime(d / "meta.json")
    with _lock:
        hit = _cache.get(key)
        if hit and hit[0] == mtime:
            return hit[1]
        ix = Index(d)
        _cache[key] = (mtime, ix)
        if len(_cache) > 6:
            _cache.pop(next(iter(_cache)))
        return ix
