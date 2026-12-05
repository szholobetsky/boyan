"""Terms and details — boyan for a model that narrows a task down step by step (1bcoder's /flow boyan).

  terms(query)        the project's words for a query: the vocabulary's names it asks about (as search),
                      the query's own words the project knows (folder names, names and groups first —
                      duckdb, postgres —, then the rest in the query's order, >= 2 files each) and the D-masks words —
                      a short list to choose from
  detail(terms)       what the chosen terms mean in this project: the files they lead to (a name -> its
                      files, a group -> its files, any other word -> the files whose path holds it or that
                      define a name holding it — the svitovyd map), narrowed to the files every term leads
                      to (else the files most of them do); then
                        many files   the narrower terms inside them — words and names that pick out a part
                                     of those files and little else (to choose from again)
                        few files    the files themselves and their own words: the names defined in
                                     them that few other files define (max_alias_length), and GAP —
                                     the folder a new file of such a task goes to, with a name from
                                     the query (gaps.py, exp17.15)

No model here: the choosing is the caller's (an LLM, a person). "You give it a word, it gives you ten."
"""
from __future__ import annotations

import math
import os
from collections import Counter, defaultdict

from . import corpus, gaps, progress
from .text import STOP, parts, path_words
from .text import words as qwords

LEAF = 12            # this many files or fewer: the files and their words, not narrower terms
TOP_TERMS = 12
TOP_WORDS = 15
TOP_FILES = 10
QUERY_WORDS = 10    # the query's own words that are words of the project, in terms()
MIN_FILES = 2       # ... leading to at least this many files (one file: a test's name, an accident)


class Words:
    """word -> the files it leads to, from the index's svitovyd map and the files' paths (built once)."""

    def __init__(self, ix):
        self.ix = ix
        m = ix.meta.get("map")
        root = ix.meta.get("root") or ""
        path = m if (m and os.path.isabs(m)) else (os.path.join(root, m) if m else None)
        defines, _ = corpus.read_map(path) if path else ({}, set())
        self.defines = defines
        inv = defaultdict(set)
        files = set(defines)
        for fs in ix.files.values():
            files |= fs
        for f in files:
            if corpus.hidden(f):
                continue
            for w in set(path_words(f)) | defines.get(f, set()):
                if len(w) >= 3 and w not in STOP:
                    inv[w].add(f)
        self.inv = inv
        self.keys = sorted(inv)
        longer = defaultdict(list)                   # stem -> the words 1-3 letters longer (kin, both >= 4)
        for w in self.keys:
            for k in (1, 2, 3):
                if len(w) - k >= 4:
                    longer[w[:-k]].append(w)
        self.longer = longer
        self.folders = {p.lower() for f in files for p in f.split("/")[:-1]}   # duckdb, postgres, aliasing
        self.root = root
        self.in_folder = defaultdict(list)
        for f in files:
            self.in_folder[f.rsplit("/", 1)[0] if "/" in f else ""].append(f)
        self.n = max(len(files), 1)
        touched = Counter(f for fs in ix.tasks.values() for f in fs)
        self.touched = touched                       # how many past tasks changed a file: the order of ties

    def folder_files(self, d):
        """The files of a folder now: on disk when the repository is there, else as the index saw them."""
        p = os.path.join(self.root, d) if self.root else ""
        if p and os.path.isdir(p):
            return [f"{d}/{n}" if d else n for n in os.listdir(p) if not n.startswith(".") and os.path.isfile(os.path.join(p, n))]
        return list(self.in_folder.get(d, ()))

    def files_of(self, term):
        t = term.strip().lower()
        if t in self.ix.files:
            return set(self.ix.files[t]), "name"
        if t in self.ix.groups:
            return set(self.ix.groups[t]["files"]), "group"
        out = self._word(t)
        if not out and ("_" in t or len(parts(t)) > 1):  # table_alias, unknown as a whole: its parts together
            sets = [self._word(p) for p in parts(t)]
            sets = [x for x in sets if x]
            if sets:
                both = set.intersection(*sets)
                out = both or set.union(*sets)
        return out, "word"

    def _word(self, t):
        out = set(self.inv.get(t, ()))
        for w in self.kin(t):                        # alias -> aliases, aliasing (AL06's folder)
            out |= self.inv[w]
        return out

    def kin(self, t):
        """The words of the project of one stem with t: one is the other + at most 3 letters (>= 4 each).
        Looked up, not scanned: t's 1-3 letters shorter prefixes, and the words registered under t as
        their stem (a scan of every word with t's first 4 letters took 3.7 s for `detail rules` on sqlfluff)."""
        if len(t) < 4:
            return []
        out = [w for w in self.longer.get(t, ()) if w != t]
        out += [t[:-k] for k in (1, 2, 3) if len(t) - k >= 4 and t[:-k] in self.inv]
        return sorted(out)


_cache = {}


def words_of(ix):
    w = _cache.get(id(ix))
    if w is None or w.ix is not ix:
        progress.step("the project's words (svitovyd map + paths)")
        w = _cache[id(ix)] = Words(ix)
    return w


def terms(ix, query, names=5, words=10):
    """-> {"names": [...], "words": [...], "terms": names + words (no repeats)}"""
    top, _, _ = ix.translate(query, names)
    ns = [n for n, _ in top]
    ws = ix.expand(query, words) if ix.meta.get("masks") else []
    W = words_of(ix)                                 # the query's own words the project knows, rarest first
    key = lambda w: w in W.folders or w in ix.files or w in ix.groups    # duckdb, postgres, a name, a group
    own = [w for w in dict.fromkeys(qwords(query)) if w not in STOP and len(w) >= 3
           and (key(w) or len(W.files_of(w)[0]) >= MIN_FILES)]   # a word of one file: an accident
    own = sorted(own, key=lambda w: not key(w))[:QUERY_WORDS]   # those first, then in the query's order
    seen, out = set(), []
    for t in ns + own + ws:
        if t not in seen:
            seen.add(t)
            out.append(t)
    return {"names": ns, "own": own, "words": ws, "terms": out,
            "groups": sorted({ix.names[n].get("group") for n in ns if ix.names[n].get("group")})}


def detail(ix, terms_, leaf=LEAF, top_terms=TOP_TERMS, top_words=TOP_WORDS, query=None):
    """-> {"terms": {term: (kind, files)}, "unknown": [...], "how": all|most, "files": [...ranked],
    "leaf": bool, "narrower": [{term, kind, files, inside}], "words": [...], "gaps": [...]}
    query: the task — the source of a GAP's name (else the terms themselves)"""
    W = words_of(ix)
    progress.step("the files the chosen words lead to")
    sets, unknown, kinds = {}, [], {}
    for t in terms_:
        fs, kind = W.files_of(t)
        if fs:
            sets[t.lower()] = fs
            kinds[t.lower()] = kind
        else:
            unknown.append(t)
    if not sets:
        return {"terms": {}, "unknown": unknown, "how": "none", "files": [], "leaf": True, "narrower": [], "words": [],
                "gaps": []}
    hits = Counter(f for fs in sets.values() for f in fs)
    best = max(hits.values())
    how = "all" if best == len(sets) else "most"
    pool = [f for f, c in hits.items() if c == best]
    pool.sort(key=lambda f: (-W.touched.get(f, 0), f))
    out = {"terms": {t: (kinds[t], len(fs)) for t, fs in sets.items()}, "unknown": unknown, "how": how,
           "files": pool, "leaf": len(pool) <= leaf}
    P = set(pool)
    if not out["leaf"]:
        cand = Counter()
        for f in pool:
            for w in set(path_words(f)) | W.defines.get(f, set()):
                cand[w] += 1
        for n, fs in ix.files.items():
            k = len(fs & P)
            if k:
                cand[n] = max(cand[n], k)
        scored = []
        for c, inside in cand.items():
            if c in sets or c in STOP or len(c) < 3 or c.isdigit():
                continue
            fs, kind = W.files_of(c)
            if not fs or inside < 2 or inside > 0.7 * len(P):
                continue
            prec = inside / len(fs)
            s = prec * math.log(1 + inside) * (1.5 if kind != "word" else 1.0)
            scored.append((s, c, kind, len(fs), inside))
        scored.sort(key=lambda x: (-x[0], x[1]))
        out["narrower"] = [{"term": c, "kind": k, "files": n, "inside": i} for _, c, k, n, i in scored[:top_terms]]
        out["words"] = []
    else:
        out["narrower"] = []
        cw = Counter()
        for f in pool:
            for w in W.defines.get(f, ()):
                if w not in sets and w not in STOP and len(w) >= 4:
                    cw[w] += 1
        stems = {k for t in sets for k in [t] + W.kin(t)}
        near = lambda w: sum(1 for x in stems if x in w)      # holds a chosen term (max_alias_length)
        ranked = sorted(cw, key=lambda w: (-near(w), w.startswith("test"),     # the code's own names before tests'
                                           -(cw[w] / len(W.inv.get(w, ())) if W.inv.get(w) else 0),
                                           -("_" in w), -cw[w], w))
        out["words"] = ranked[:top_words]
    if out["leaf"] and ix.gap_rules:
        progress.step("GAP: where a new file would go")
    out["gaps"] = (gaps.propose(ix.gap_rules, pool, query or " ".join(terms_), W.folder_files)
                   if out["leaf"] and ix.gap_rules else [])
    return out


def as_text(d, top_files=TOP_FILES):
    """The answer as a model reads it: TERMS (choose again) or FILES + WORDS (done)."""
    lines = []
    if d["unknown"]:
        lines.append("UNKNOWN: " + " ".join(d["unknown"]) + "  (not words of this project)")
    if not d["files"]:
        lines.append("FILES: none")
        return "\n".join(lines)
    if d["how"] == "most":
        lines.append("NOTE: no file has all the terms; the files most of them lead to")
    if d["leaf"]:
        lines.append(f"FILES ({len(d['files'])}):")
        lines += [f"  {f}" for f in d["files"]]
        if d["words"]:
            lines.append("WORDS: " + " ".join(d["words"]))
        lines += [gaps.as_line(g) for g in d.get("gaps", [])]
    else:
        lines.append("TERMS: " + " ".join(x["term"] for x in d["narrower"]))
        lines.append(f"FILES ({len(d['files'])}, the first {min(top_files, len(d['files']))}): "
                     + " ".join(d["files"][:top_files]))
    return "\n".join(lines)
