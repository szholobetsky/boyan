"""What boyan learns from: the files of a repository, the tasks of a mokosh database, a svitovyd map.

  code_files(repo)        {path: words} of every tracked, non-binary file (git ls-files; no extension
                          list, no size limit — simrgl exp17's rerun: a 300 KB limit had dropped a
                          dialect's whole code)
  renames(repo)           old path -> today's path, through every rename git recorded
  read_tasks(db, now)     {task: Task(title, text, files)} — files as today's paths; the text is
                          TITLE + DESCRIPTION_CLEAN (mokosh clean) or DESCRIPTION when not cleaned
  read_map(path)          (defines {file: {name, parts}}, vocabulary {the code's names})
"""
from __future__ import annotations

import os
import re
import sqlite3
import subprocess
from collections import defaultdict
from dataclasses import dataclass, field

from .text import parts, words

MAX_WORDS_PER_FILE = 200_000      # a generated megabyte file would only repeat itself


@dataclass
class Task:
    title: str
    text: str
    files: set = field(default_factory=set)


def _git(repo, *args):
    r = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        raise RuntimeError(f"git {' '.join(args[:2])} failed in {repo}: {r.stderr.strip()[:300]}")
    return r.stdout


def hidden(path):
    """A path with a part starting with a dot (.github/workflows/x.yml, .pre-commit-config.yaml):
    left out by every tool of the pantheon — a dot means "not the project's content"."""
    return any(p.startswith(".") and p not in (".", "..") for p in str(path).replace("\\", "/").split("/"))


def tracked(repo):
    return [f for f in _git(repo, "ls-files").splitlines() if f and not hidden(f)]


def code_files(repo, log=None):
    files = {}
    for f in tracked(repo):
        p = os.path.join(repo, f)
        if not os.path.isfile(p):
            continue
        try:
            with open(p, "rb") as fh:
                data = fh.read()
        except OSError:
            continue
        if b"\x00" in data[:8192]:
            continue
        text = data.decode("utf-8", "replace")
        files[f] = words(" ".join(re.split(r"[/._-]", f)) + "\n" + text)[:MAX_WORDS_PER_FILE]
    if log:
        log(f"code: {len(files)} text files")
    return files


def renames(repo):
    try:
        out = _git(repo, "log", "-M", "--diff-filter=R", "--name-status", "--format=", "--reverse", "HEAD")
    except RuntimeError:
        out = ""
    nxt = {}
    for ln in out.splitlines():
        p = ln.split("\t")
        if len(p) == 3 and p[0].startswith("R"):
            nxt[p[1]] = p[2]

    def now(path):
        seen = set()
        while path in nxt and path not in seen:
            seen.add(path)
            path = nxt[path]
        return path
    return now


def read_tasks(db_path, now=lambda p: p):
    from mokosh.schema import tables
    db = sqlite3.connect(db_path)
    try:
        task_t, commit_t = tables(db)
        cols = {r[1].upper() for r in db.execute(f"PRAGMA table_info({task_t})")}
        desc = "DESCRIPTION_CLEAN" if "DESCRIPTION_CLEAN" in cols else "DESCRIPTION"
        tasks = {str(n): Task(t or "", f"{t or ''}\n{d or ''}") for n, t, d in
                 db.execute(f"SELECT NAME, TITLE, {desc} FROM {task_t}")}
        for name, path in db.execute(f"SELECT DISTINCT TASK_NAME, PATH FROM {commit_t} "
                                     "WHERE TASK_NAME IS NOT NULL AND TASK_NAME != ''"):
            t = tasks.get(str(name))
            if t is not None and path and not hidden(path):
                t.files.add(now(str(path).replace("\\", "/")))
        cleaned = desc == "DESCRIPTION_CLEAN"
    finally:
        db.close()
    return tasks, cleaned


def read_map(path):
    """A svitovyd map -> ({file: {defined names and their parts}}, {every defined name, part, file stem})."""
    defines, vocab = defaultdict(set), set()
    if not path or not os.path.isfile(path):
        return defines, vocab
    cur = None
    with open(path, encoding="utf-8", errors="replace") as fh:
        for ln in fh:
            if ln and not ln[0].isspace() and ln.strip() and not ln.startswith("#"):
                cur = ln.strip().replace("\\", "/")
                vocab.add(os.path.splitext(os.path.basename(cur))[0].lower())
            elif cur and ln.strip().startswith("defines"):
                for n in re.findall(r"([A-Za-z_][A-Za-z0-9_.]*)\(ln:", ln):
                    vocab.add(n.lower())
                    vocab.update(parts(n))
                for n in re.findall(r"([A-Za-z_][A-Za-z0-9_]*)\(ln:", ln):   # a dotted name: its last part
                    defines[cur].add(n.lower())
                    defines[cur].update(parts(n))
    return defines, vocab


def find_map(root="."):
    """The svitovyd map of a folder: <root>/.svitovyd/<name>/map.txt — the one named like the folder, else
    the first by name; a map written before the .<tool>/<name>/ rule (.svitovyd/map.txt) still read.
    (A copy of svitovyd.layout.find_map: this tool does not import svitovyd for it.) None when there is none."""
    import os as _os
    import re as _re
    d = _os.path.join(_os.path.abspath(root), ".svitovyd")
    if not _os.path.isdir(d):
        return None
    found = [_os.path.join(d, n, "map.txt") for n in sorted(_os.listdir(d)) if _os.path.isfile(_os.path.join(d, n, "map.txt"))]
    own = _re.sub(r"[^A-Za-z0-9._-]", "_", _os.path.basename(_os.path.abspath(root))).strip("._-")
    for p in found:
        if _os.path.basename(_os.path.dirname(p)) == own:
            return p
    if found:
        return found[0]
    old = _os.path.join(d, "map.txt")
    return old if _os.path.isfile(old) else None
