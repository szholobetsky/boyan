"""The project's vocabulary: the smallest set of names that explains which files its tasks change.

A name is a word together with the files the code points it to — an "anchor" (simrgl exp17.5): a word
of past task titles (the people's word in the tracker) that is also in the code — a word of a file's
path or a name a file defines (svitovyd map), or a part of one. Its files are the files whose path
holds it or that define it. A name holding over MAX_SHARE of the files or fewer than 2 explains nothing.

A name explains a task by the Dice coefficient (= F1) of their file sets — high only when the name
covers the task's files and little else; a vocabulary by its best name. The names are chosen greedily
on the past tasks (<= MAX_TASK_FILES files): each step adds the name that raises the sum of every
task's best Dice most — facility location, submodular, so the greedy choice is within 1 - 1/e of the
best and lazy evaluation (an old gain is an upper bound of the new one) keeps it fast. It stops at
BUDGET names or when a name adds less than MIN_GAIN.

The names are nested where they nest: a name's parent is the smallest broader name of the vocabulary
holding >= NEST of its files (node / node.4 / node.4.2); most names have none.

Groups (simrgl exp17.11) — for people, not for search: a broad word the greedy choice never takes (postgres:
374 files, Dice ~0.02 with a 4-file task) that is a folder's name, that past task titles use
(>= GROUP_MIN_TITLES) and that holds whole chosen names (>= NEST of a name's files, >= GROUP_MIN_KIDS
names): postgres = psql, domain, publication, pgvector, postgis, …  The map's top level; a name's group is
the narrowest that holds it. On sqlfluff 34 groups hold 217 of 352 names (62 %). They do not change what
boyan gives magura: in the fusion the group's names added nothing (the other sources read the group
word themselves — exp17.11 step 2), and a group used as a filter lost files.

Measured (exp17.5, sqlfluff): on 100 future tasks the best name's Dice 0.50 against folders 0.11 and
the clustered trees' nodes 0.20–0.27; the curve flattens at ~150–300 names.
"""
from __future__ import annotations

import heapq
from collections import Counter, defaultdict

from .text import path_words, words

MAX_SHARE = 0.3
MAX_TASK_FILES = 40
BUDGET = 400
MIN_GAIN = 0.5
NEST = 0.8
EXAMPLES = 5
GROUP_MIN_TITLES = 5
GROUP_MIN_KIDS = 2


def find_groups(cand, chosen, titles, folders, min_titles=GROUP_MIN_TITLES, min_kids=GROUP_MIN_KIDS):
    """cand: {word: set of files}; chosen: {name: set of files}; titles: Counter of words in past task
    titles; folders: the folder names of the project (lower case).
    -> {group: {"files": set, "names": [chosen names inside, broad first], "parent": group | None,
    "titles": n}}, and {name: its narrowest group}."""
    out = {}
    for w, s in cand.items():
        if w in chosen or w not in folders or titles.get(w, 0) < min_titles:
            continue
        kids = [n for n, fs in chosen.items() if fs and len(fs) < len(s) and len(fs & s) >= NEST * len(fs)]
        if len(kids) >= min_kids:
            out[w] = {"files": s, "names": sorted(kids, key=lambda n: (-len(chosen[n]), n)), "titles": titles[w]}
    for w, g in out.items():                      # a group inside a broader one
        ups = [u for u, h in out.items() if len(h["files"]) > len(g["files"]) and len(h["files"] & g["files"]) >= NEST * len(g["files"])]
        g["parent"] = min(ups, key=lambda u: (len(out[u]["files"]), u)) if ups else None
    home = {}
    for w, g in sorted(out.items(), key=lambda x: (len(x[1]["files"]), x[0])):
        for n in g["names"]:
            home.setdefault(n, w)                 # the narrowest group first
    return out, home


def candidates(files, defines, tasks):
    """{word: set of file indexes} — the anchors. files: [path]; defines: {path: {names}};
    tasks: [(title, {file index})]."""
    n = len(files)
    by_word = defaultdict(set)
    for i, f in enumerate(files):
        for w in set(path_words(f)) | defines.get(f, set()):
            by_word[w].add(i)
    talked = {w for title, _ in tasks for w in words(title)}
    return {w: s for w in talked if 2 <= len(s := by_word.get(w, set())) <= MAX_SHARE * n}


def build(files, defines, tasks, budget=BUDGET, log=None):
    """files: [path] (today's); tasks: [(name, title, {path})]. -> {"names": [...], "curve": [...], ...}."""
    idx = {f: i for i, f in enumerate(files)}
    train = []
    for name, title, fs in tasks:
        ids = {idx[f] for f in fs if f in idx}
        if ids and len(fs) <= MAX_TASK_FILES:
            train.append((name, title, ids))
    cand = candidates(files, defines, [(t, ids) for _, t, ids in train])
    if log:
        log(f"vocabulary: {len(cand)} candidate names over {len(train)} past tasks")
    file_tasks = defaultdict(list)
    for j, (_, _, ids) in enumerate(train):
        for i in ids:
            file_tasks[i].append(j)
    tsize = [len(ids) for _, _, ids in train]
    keys = sorted(cand)
    dice = []                                     # per candidate: [(task, dice)]
    for w in keys:
        s = cand[w]
        cnt = Counter()
        for i in s:
            cnt.update(file_tasks.get(i, ()))
        dice.append([(j, 2 * c / (len(s) + tsize[j])) for j, c in cnt.items()])
    best = [0.0] * len(train)
    heap = [(-sum(d for _, d in row), k) for k, row in enumerate(dice) if row]
    heapq.heapify(heap)
    chosen, curve, total = [], [], 0.0
    while heap and len(chosen) < budget:
        neg, k = heapq.heappop(heap)
        gain = sum(max(0.0, d - best[j]) for j, d in dice[k])
        if heap and gain < -heap[0][0] - 1e-12:   # stale bound: put it back with the true gain
            heapq.heappush(heap, (-gain, k))
            continue
        if gain < MIN_GAIN:
            break
        chosen.append(k)
        for j, d in dice[k]:
            if d > best[j]:
                best[j] = d
        total += gain
        if len(chosen) in (10, 25, 50, 100, 150, 200, 300, 400):
            curve.append([len(chosen), round(total / max(len(train), 1), 4)])
    # which chosen name explains each past task best (the examples a name shows)
    owner = {}
    for k in chosen:
        for j, d in dice[k]:
            if d > 0 and (j not in owner or d > owner[j][1]):
                owner[j] = (k, d)
    examples = defaultdict(list)
    for j, (k, d) in owner.items():
        examples[k].append((d, train[j][0], train[j][1]))
    vset = {k: cand[keys[k]] for k in chosen}
    parent = {}
    for k in chosen:
        s = vset[k]
        ups = [u for u in chosen if len(vset[u]) > len(s) and len(s & vset[u]) >= NEST * len(s)]
        parent[k] = min(ups, key=lambda u: (len(vset[u]), keys[u])) if ups else None
    depth = {}

    def dep(k):
        if k not in depth:
            depth[k] = 0 if parent[k] is None else dep(parent[k]) + 1
        return depth[k]
    names = []
    for rank, k in enumerate(chosen, 1):
        ex = sorted(examples[k], reverse=True)
        names.append({"name": keys[k], "rank": rank, "files": [files[i] for i in sorted(vset[k])],
                      "parent": keys[parent[k]] if parent[k] is not None else None, "depth": dep(k),
                      "explains": len(ex),
                      "examples": [{"task": t, "title": ti, "dice": round(d, 3)} for d, t, ti in ex[:EXAMPLES]]})
    folders = {p.lower() for f in files for p in f.split("/")[:-1]}
    titles = Counter(w for _, t, _ in train for w in set(words(t)))
    groups, home = find_groups(cand, {keys[k]: vset[k] for k in chosen}, titles, folders)
    for n in names:
        n["group"] = home.get(n["name"])
    covered = len({i for k in chosen for i in vset[k]})
    if log:
        log(f"vocabulary: {len(names)} names, mean best Dice on the past tasks {total / max(len(train), 1):.3f}, "
            f"files reachable {covered} of {len(files)}; {len(groups)} groups hold {len(home)} names")
    return {"names": names, "curve": curve, "past_tasks": len(train), "candidates": len(cand),
            "files": len(files), "files_reachable": covered,
            "groups": [{"name": w, "files": [files[i] for i in sorted(g["files"])], "names": g["names"],
                        "parent": g["parent"], "titles": g["titles"]}
                       for w, g in sorted(groups.items(), key=lambda x: (-len(x[1]["files"]), x[0]))],
            "mean_best_dice": round(total / max(len(train), 1), 4)}


def dice(a, b):
    return 2 * len(a & b) / (len(a) + len(b)) if a and b else 0.0
