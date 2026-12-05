"""GAP — the right place, no file yet: where a task's NEW file would go, and a name for it.

A file a task creates cannot be found — it is not there. Its place can be (simrgl exp13.2, exp17.15: the
folder among 3 for 87-88 % of the created files of 100 future sqlfluff tasks, the extension 91-94 %): in
the past, a change to dialect_duckdb.py came with new test/fixtures/dialects/duckdb/<x>.sql + .yml.

  learn(db, now, repo)   rules "a changed file -> (folder, extension) of the files created with it" from the
                         task db mokosh writes — COMMIT.CHANGE_TYPE (A = created, M = modified) per (commit,
                         file), grouped by TASK_NAME: whatever the version control was. A db made before
                         CHANGE_TYPE (`mokosh fixdiff` fills it): git's own view of the commits when the
                         repository is git, else GapsError. conf = tasks(m, slot) / tasks(m), a rule seen in
                         >= MIN_SUPPORT tasks -> gaps.json {"rules": {file: {"folder\\x00.ext": conf}}, "source"}
  propose(rules, anchors, query, exists)
                         the slots the anchors (ranked files) point to, weight 1 / rank; per folder its
                         extensions; a name from the query (CAPITAL runs first — CHECKPOINT, EXECUTE
                         IMMEDIATE -> execute_immediate —, then runs of 1-3 content words) that no file of
                         the folder has; the folder's own files as the pattern to follow

The exact name is rarely the developer's (4-9 %), but one that says what the task is about mostly is
(exp17.15: shares a word 49 % first / 68 % among 3 from the developers' text) — "checkpoint" is worth saying.
"""
from __future__ import annotations

import json
import os
import posixpath
import re
import sqlite3
import subprocess
from collections import Counter, defaultdict

from .corpus import hidden
from .text import STOP

MIN_SUPPORT = 2
MIN_SCORE = 0.15     # below this the anchors hardly ever came with a new file there
FOLDERS = 2
NAMES = 3
LIKE = 3
SEP = "\x00"


def _history(repo):
    """sha -> {"A": set, "M": set}: git's own view of every commit (first parent, no rename detection)."""
    try:
        out = subprocess.run(["git", "-C", str(repo), "log", "--no-renames", "--name-status",
                              "--diff-merges=first-parent", "--format=@@%H", "HEAD"], capture_output=True,
                             text=True, encoding="utf-8", errors="replace").stdout
    except OSError:
        return {}
    commits, sha = {}, None
    for line in out.splitlines():
        if line.startswith("@@"):
            sha = line[2:].strip()
            commits[sha] = {"A": set(), "M": set()}
        elif line.strip() and sha:
            st, _, path = line.partition("\t")
            path = path.strip()
            if st[:1] in "AM" and path and not hidden(path):
                commits[sha][st[:1]].add(path)
    return commits


class GapsError(Exception):
    pass


def _from_db(con, c):
    """task -> {"A", "M"} from COMMIT.CHANGE_TYPE; None when the db has no such column (or it is empty)."""
    cols = {r[1].upper() for r in con.execute(f"PRAGMA table_info({c})")}
    if "CHANGE_TYPE" not in cols:
        return None
    by_task = defaultdict(lambda: {"A": set(), "M": set()})
    n = 0
    for task, path, kind in con.execute(f"SELECT DISTINCT TASK_NAME, PATH, CHANGE_TYPE FROM {c} WHERE TASK_NAME "
                                        "IS NOT NULL AND TASK_NAME <> '' AND CHANGE_TYPE IN ('A', 'M')"):
        p = str(path or "").replace("\\", "/")
        if p and not hidden(p):
            by_task[str(task)][kind].add(p)
            n += 1
    return by_task if n else None


def learn(db, now=lambda p: p, repo=None):
    from mokosh.schema import tables
    con = sqlite3.connect(db)
    try:
        _, c = tables(con)
        by_task, source = _from_db(con, c), "db"
        if by_task is None:                       # a db made before CHANGE_TYPE: git's own view, if it is git
            if not (repo and os.path.exists(os.path.join(str(repo), ".git"))):
                raise GapsError("the task db has no CHANGE_TYPE (created / modified) - run `mokosh fixdiff` "
                                "on it, then `boyan gaps`")
            commits, source = _history(repo), "git"
            by_task = defaultdict(lambda: {"A": set(), "M": set()})
            for sha, task in con.execute(f"SELECT DISTINCT SHA, TASK_NAME FROM {c} "
                                         "WHERE TASK_NAME IS NOT NULL AND TASK_NAME <> ''"):
                if sha in commits:
                    by_task[str(task)]["A"] |= commits[sha]["A"]
                    by_task[str(task)]["M"] |= commits[sha]["M"]
    finally:
        con.close()
    by_task = {t: {"A": {now(p) for p in v["A"]}, "M": {now(p) for p in v["M"]}} for t, v in by_task.items()}
    n_anchor, n_rule = Counter(), Counter()
    for t in by_task.values():
        slots = {(posixpath.dirname(a), posixpath.splitext(a)[1]) for a in t["A"]}
        for m in t["M"] - t["A"]:
            n_anchor[m] += 1
            for s in slots:
                n_rule[(m, s)] += 1
    rules = defaultdict(dict)
    for (m, (d, e)), k in n_rule.items():
        if k >= MIN_SUPPORT:
            rules[m][d + SEP + e] = round(k / n_anchor[m], 4)
    return {"rules": rules, "tasks": len(by_task), "source": source}


def summary(g):
    return {"rules": sum(len(v) for v in g["rules"].values()), "tasks": g["tasks"], "source": g["source"]}


def save(path, g):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(g, f, ensure_ascii=False)


def load(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f).get("rules", {})
    except (OSError, ValueError):
        return {}


def names_from(query):
    """Candidate names, best first: CAPITAL runs (longest first), then 1-3 content-word runs in order."""
    toks = re.findall(r"[A-Za-z][A-Za-z0-9_]*", query or "")
    caps, run = [], []
    for t in toks + ["."]:
        if len(t) >= 2 and t.isupper():
            run.append(t.lower())
        else:
            if run:
                caps += ["_".join(run[i:j]) for i in range(len(run)) for j in range(len(run), i, -1)]
            run = []
    caps = sorted(dict.fromkeys(caps), key=lambda n: -n.count("_"))
    ws = [t.lower() for t in toks if len(t) >= 3 and t.lower() not in STOP]
    grams = ["_".join(ws[i:i + n]) for i in range(len(ws)) for n in (1, 2, 3) if i + n <= len(ws)]
    return list(dict.fromkeys(caps + grams))


def stem(path):
    return posixpath.splitext(posixpath.basename(path))[0].lower()


def propose(rules, anchors, query, folder_files, folders=FOLDERS, names=NAMES, like=LIKE):
    """anchors: files best first; folder_files(folder) -> the files there now.
    -> [{"folder", "exts", "score", "names", "like"}]"""
    score = defaultdict(float)
    for r, f in enumerate(anchors, 1):
        for s, conf in rules.get(f, {}).items():
            score[s] += conf / r
    by_folder = defaultdict(lambda: [0.0, []])
    for s, v in sorted(score.items(), key=lambda x: -x[1]):
        d, e = s.split(SEP, 1)
        b = by_folder[d]
        b[0] = max(b[0], v)
        if v >= MIN_SCORE / 2 and e not in b[1]:
            b[1].append(e)
    cand = names_from(query)
    out = []
    for d, (v, exts) in sorted(by_folder.items(), key=lambda x: -x[1][0]):
        if v < MIN_SCORE or not exts:
            continue
        here = folder_files(d)
        taken = {stem(f) for f in here}
        own = {w for w in re.split(r"[/_.-]+", d.lower()) if w}
        ns = [n for n in cand if n not in taken and not set(n.split("_")) <= own][:names]
        out.append({"folder": d, "exts": exts, "score": round(v, 3), "names": ns,
                    "like": list(dict.fromkeys(stem(f) for f in sorted(here) if posixpath.splitext(f)[1] in exts))[:like]})
        if len(out) >= folders:
            break
    return out


def as_line(g):
    """GAP: test/fixtures/dialects/duckdb/<checkpoint | checkpoint_statement>.sql + .yml (like: anti_semi_join, asof_join)"""
    name = " | ".join(g["names"]) if g["names"] else "name"
    like = ", ".join(g["like"])
    return (f"GAP: {g['folder'] + '/' if g['folder'] else ''}<{name}>{' + '.join(g['exts'])}"
            + (f"  (like: {like})" if like else "") + "  - no such file yet; the task may create it")
