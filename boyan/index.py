"""Building and finding boyan's index of a project.

An index lives next to what it describes: <repo>/.boyan/<project>/
  meta.json        what it was built from and when; how the neighbours are found
  vocabulary.json  the names (vocab.py): word, files, parent, depth, examples
  tasks.json       {past task: [today's files]} (tasks <= MAX_TASK_FILES files) — the neighbours' votes
  tasks.db         the past tasks' words (FTS5) — the bm25 neighbours
  masks.model      the D-masks word2vec model (+ its .npy files), when gensim is installed
  gaps.json        where new files go: "a changed file -> (folder, extension) of the files created with it"
                   (gaps.py; GAP lines of `boyan detail`)
  code_words.txt   the words a guess may be: the code's names (svitovyd map) or, without a map, the
                   code's words
~/.boyan/projects.json registers where ({project: {"dir", "root"}}; $BOYAN_HOME for the tests).
Built from the repository, its mokosh database and its svitovyd map — boyan writes nowhere else.
"""
from __future__ import annotations

import json
import os
import shutil
import time
from pathlib import Path

from . import __version__, corpus, gaps, masks, neighbours, progress, vocab

INDEX_DIR = ".boyan"


def home():
    return Path(os.environ.get("BOYAN_HOME") or Path.home() / ".boyan")


def registry():
    try:
        data = json.loads((home() / "projects.json").read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def register(project, d, root):
    data = registry()
    data[project] = {"dir": str(d), "root": str(root)}
    home().mkdir(parents=True, exist_ok=True)
    p = home() / "projects.json"
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, p)


def unregister(project):
    data = registry()
    if data.pop(project, None) is not None:
        (home() / "projects.json").write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def find(root=".", project=None):
    """The index directory of a folder (or a registered project by name); None when there is none."""
    if project and project in registry() and (Path(registry()[project]["dir"]) / "meta.json").is_file():
        if not root or root == ".":
            return Path(registry()[project]["dir"])
    base = Path(root or ".").resolve() / INDEX_DIR
    if base.is_dir():
        found = sorted(d for d in base.iterdir() if (d / "meta.json").is_file())
        if project:
            found = [d for d in found if d.name == project]
        if found:
            return found[0]
    if project and project in registry():
        d = Path(registry()[project]["dir"])
        if (d / "meta.json").is_file():
            return d
    return None


def projects():
    """[{"project", "dir", "root", "meta"}] of every registered index that is still there."""
    out = []
    for name, info in sorted(registry().items()):
        d = Path(info.get("dir", ""))
        try:
            meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        out.append({"project": name, "dir": str(d), "root": info.get("root", ""), "meta": meta})
    return out


def _safe(name):
    name = (name or "").strip()
    if not name or len(name) > 80 or any(c in name for c in "/\\:") or name.startswith("."):
        raise ValueError("a project name: letters, digits, . _ - (no / \\ :)")
    return name


def build(repo, db, project=None, map_path=None, simargl_store=None, simargl_project=None, no_masks=False,
          log=print, out_dir=None, do_register=True):
    """Build the index; returns its directory. simargl_store: the neighbours from simargl's index of
    past tasks (as measured); else boyan's own bm25."""
    t0 = time.time()
    repo = Path(repo).resolve()
    if not (repo / ".git").exists():
        raise ValueError(f"not a git repository: {repo}")
    if not os.path.isfile(db):
        raise ValueError(f"no database: {db}")
    project = _safe(project or repo.name)
    if map_path is None:
        map_path = corpus.find_map(repo)                       # <repo>/.svitovyd/<name>/map.txt
    if simargl_store and not simargl_project:
        simargl_project = "default"
    d = Path(out_dir) if out_dir else repo / INDEX_DIR / project
    tmp = d.with_name(d.name + ".building")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)

    want_masks = not no_masks and masks.available()
    st = progress.Build(log, 8 if want_masks else 7)
    st.step("reading the code (every tracked text file)")
    files = corpus.code_files(str(repo), log)
    st.step("renames and past tasks (the task db)")
    now = corpus.renames(str(repo))
    tasks, cleaned = corpus.read_tasks(db, now)
    with_files = {n: t for n, t in tasks.items() if t.files}
    log(f"tasks: {len(tasks)}, with files {len(with_files)}" + ("" if cleaned else
        " - texts not cleaned (run `mokosh clean` on the database for the GitHub / Jira noise out)"))
    st.step("the svitovyd map (defined names)")
    defines, code_vocab = corpus.read_map(map_path)
    if not map_path:
        log("no svitovyd map: names from the paths only, guesses among every word of the code "
            "(svitovyd index <repo> first for the defined names)")
        code_vocab = {w for ws in files.values() for w in ws}
    names = sorted(files)
    st.step("the vocabulary (names chosen greedily over past tasks)")
    v = vocab.build(names, defines, [(n, t.title, t.files) for n, t in with_files.items()], log=log)
    (tmp / "vocabulary.json").write_text(json.dumps(v, ensure_ascii=False), encoding="utf-8")
    small = {n: sorted(t.files) for n, t in with_files.items() if len(t.files) <= vocab.MAX_TASK_FILES}
    (tmp / "tasks.json").write_text(json.dumps(small, ensure_ascii=False), encoding="utf-8")
    st.step("the past tasks' word index (bm25 neighbours)")
    neighbours.build_bm25(str(tmp / "tasks.db"), {n: tasks[n].text for n in small})
    st.step("GAP rules (where new files go)")
    try:                                                    # GAP: where new files go - never stops the build
        g = gaps.learn(db, now, repo)
        gaps.save(str(tmp / "gaps.json"), g)
        gap_info = gaps.summary(g)
        log(f"gaps: {gap_info['rules']} rules from {gap_info['tasks']} tasks ({gap_info['source']})")
    except Exception as e:
        gap_info = {"error": str(e)[:300]}
        log(f"WARNING gaps not computed: {gap_info['error']} - no GAP lines until `boyan gaps` succeeds")
    (tmp / "code_words.txt").write_text("\n".join(sorted(code_vocab)), encoding="utf-8")
    model = False
    if no_masks:
        log("masks: skipped (--no-masks)")
    elif not masks.available():
        log("masks: gensim is not installed (pip install boyan[masks]) - the vocabulary only")
    else:
        st.step(f"the D-masks model (word2vec, {masks.PARAMS['epochs']} epochs)")
        t = time.time()
        sentences, bags = masks.corpus(files, with_files)
        log(f"masks: {len(sentences)} sentences ({bags} mixed bags) - training")
        m = masks.train(sentences, log=log)
        m.save(str(tmp / "masks.model"))
        model = True
        log(f"masks: {len(sentences)} sentences ({bags} mixed bags), {len(m.wv)} words, {time.time() - t:.0f} s")
    st.step("writing the index")
    meta = {"project": project, "root": str(repo), "db": os.path.abspath(db), "map": map_path,
            "built": time.strftime("%Y-%m-%d %H:%M:%S"), "seconds": round(time.time() - t0),
            "boyan": __version__, "files": len(names), "tasks": len(tasks), "tasks_with_files": len(with_files),
            "texts_cleaned": cleaned, "names": len(v["names"]), "files_reachable": v["files_reachable"],
            "mean_best_dice": v["mean_best_dice"], "masks": model, "gaps": gap_info,
            "neighbours": ({"kind": "simargl", "store": os.path.abspath(simargl_store), "project": simargl_project}
                           if simargl_store else {"kind": "bm25"})}
    (tmp / "meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    if d.exists():
        shutil.rmtree(d)
    os.replace(tmp, d)
    if do_register:
        register(project, d, repo)
    st.end()
    log(f"boyan index: {d} ({meta['seconds']} s)")
    return d
