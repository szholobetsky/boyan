"""The past tasks nearest to a query — they vote for the vocabulary's names.

Two ways, chosen at index time:
  simargl   the semantic index of past tasks simargl built (a store + an index of task units); the
            way it was measured (simrgl exp17.6 / exp17.8: granite-embedding:30m, K = 30)
  bm25      boyan's own word index of the past tasks (SQLite FTS5, no model, no Ollama) — for a
            machine without simargl; not measured yet
Either returns [(task name, similarity in 0..1)].
"""
from __future__ import annotations

import sqlite3

from .text import STOP, words

K = 30


def build_bm25(path, tasks):
    """tasks: {name: text}."""
    db = sqlite3.connect(path)
    db.execute("DROP TABLE IF EXISTS t")
    db.execute("CREATE VIRTUAL TABLE t USING fts5(name UNINDEXED, d, tokenize='unicode61')")
    db.executemany("INSERT INTO t(name, d) VALUES (?, ?)", [(n, " ".join(words(x))) for n, x in tasks.items()])
    db.commit()
    db.close()


def bm25(path, query, k=K):
    terms = [w for w in dict.fromkeys(words(query)) if w not in STOP][:64]
    if not terms:
        return []
    db = sqlite3.connect(path)
    try:
        rows = db.execute("SELECT name, bm25(t) FROM t WHERE t MATCH ? ORDER BY bm25(t) LIMIT ?",
                          (" OR ".join(f'"{w}"' for w in terms), k)).fetchall()
    finally:
        db.close()
    if not rows:
        return []
    top = -rows[0][1] or 1.0
    return [(str(n), max(0.0, -s / top)) for n, s in rows]


def bm25_docs(path, query, k=10):
    """The k past tasks nearest by bm25 with their score (> 0, larger = nearer) and their words as indexed:
    [(task name, score, [word])] — the feedback documents of RM3 (search.Index.rm3)."""
    terms = [w for w in dict.fromkeys(words(query)) if w not in STOP][:64]
    if not terms:
        return []
    db = sqlite3.connect(path)
    try:
        rows = db.execute("SELECT name, bm25(t), d FROM t WHERE t MATCH ? ORDER BY bm25(t) LIMIT ?",
                          (" OR ".join(f'"{w}"' for w in terms), k)).fetchall()
    finally:
        db.close()
    return [(str(n), -s, d.split()) for n, s, d in rows if s < 0]


def simargl(store, project, query, k=K):
    from simargl.searcher import search
    res = search(query, mode="task", top_k=k, top_n=50, project_id=project, store_dir=store)
    return [(str(u["unit_id"]), float(u.get("similarity") or 0)) for u in res.get("units", [])]
