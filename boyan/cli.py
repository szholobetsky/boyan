"""boyan index | search | expand | terms | detail | gaps | names | list | ui"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time


STEPS = {"search": 4, "terms": 5, "detail": 4, "expand": 3}   # with a D-masks model; fewer without one


def _log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def _end():
    from . import progress
    progress.done()                                  # the steps end before the answer is printed


def _index(a):
    from . import progress
    from .index import find
    progress.start(STEPS.get(a.cmd), flag=getattr(a, "progress", None))
    progress.step("loading the index")
    d = find(a.root, a.project)
    if d is None:
        sys.exit("boyan: no index here (.boyan/<project>) - build one: boyan index <repo> --db <mokosh db>")
    from .search import open_index
    return open_index(d)


def cmd_index(a):
    from .index import build
    store, project = a.simargl, None
    if store and os.path.isfile(os.path.join(store, "meta.json")):        # <store>/<index> given
        store, project = os.path.dirname(os.path.abspath(store)), os.path.basename(os.path.abspath(store))
    try:
        build(a.repo, a.db, a.project, a.map, store, project, a.no_masks, log=_log)
    except (ValueError, RuntimeError) as e:
        sys.exit(f"boyan: {e}")


def cmd_search(a):
    ix = _index(a)
    r = ix.search(a.query, k=max(a.top, 1), with_words=not a.no_words, words_mode=a.words_mode,
                  top_words=a.n_words)
    _end()
    if a.format == "json":
        print(json.dumps(r, ensure_ascii=False, indent=1))
        return
    if a.format == "paths":
        print("\n".join(x["file"] for x in r["files"][:a.top]))
        return
    print("names: " + (", ".join(f"{n['name']} ({n['files']} files)" for n in r["names"]) or "none"))
    if r.get("groups"):
        print("groups: " + ", ".join(f"{g['name']} ({g['files']} files, {g['names']} names)" for g in r["groups"]))
    if r["words"]:
        print("words: " + ", ".join(r["words"]))
    elif not r["masks"]:
        print("words: - (no D-masks model in this index)")
    for i, x in enumerate(r["files"][:a.top], 1):
        print(f"{i:3}. {x['file']}  [{x['why']}]")
    print(f"(neighbours: {r['neighbours']})")


def cmd_expand(a):
    ix = _index(a)
    if not ix.meta.get("masks") and a.words_mode == "masks":
        sys.exit("boyan: this index has no D-masks model (gensim missing when it was built)")
    w = ix.expand(a.query, a.n_words or a.top, a.words_mode)
    _end()
    print(" ".join(w))


def cmd_terms(a):
    from .detail import terms
    r = terms(_index(a), a.query, a.names, a.words)
    _end()
    if a.format == "json":
        print(json.dumps(r, ensure_ascii=False, indent=1))
        return
    print("TERMS: " + (" ".join(r["terms"]) or "none"))
    if r["groups"]:
        print("GROUPS: " + " ".join(r["groups"]))


def cmd_gaps(a):
    """Only the GAP rules again (gaps.json); the rest of the index as it is."""
    from . import corpus, gaps
    ix = _index(a)
    root, db = ix.meta.get("root") or "", ix.meta.get("db") or ""
    try:
        now = corpus.renames(root) if os.path.exists(os.path.join(root, ".git")) else (lambda p: p)
        g = gaps.learn(db, now, root)
        gaps.save(str(ix.dir / "gaps.json"), g)
        info = gaps.summary(g)
    except Exception as e:
        info = {"error": str(e)[:300]}
    meta = dict(ix.meta, gaps=info)
    (ix.dir / "meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    if "error" in info:
        sys.exit(f"boyan: gaps not computed: {info['error']}")
    print(f"gaps: {info['rules']} rules from {info['tasks']} tasks ({info['source']}) -> {ix.dir / 'gaps.json'}")


def cmd_detail(a):
    from .detail import as_text, detail
    ix = _index(a)
    d = detail(ix, [t for x in a.terms for t in x.replace(",", " ").split()], leaf=a.leaf, query=a.query)
    _end()
    if d["leaf"] and d["files"] and not ix.gap_rules:          # on stderr: not into a model's prompt
        why = (ix.meta.get("gaps") or {}).get("error") or "no gaps.json in this index"
        print(f"boyan: WARNING no GAP lines - {why}; `boyan gaps` computes them", file=sys.stderr)
    if a.format == "json":
        print(json.dumps(d, ensure_ascii=False, indent=1))
        return
    print(as_text(d))


def cmd_names(a):
    ix = _index(a)
    if a.tree:
        def show(n, d):
            if n.get("kind") == "group":
                print("  " * d + f"[{n['name']}]  (group: {n['names']} names, {n['files']} files)")
            else:
                print("  " * d + f"{n['name']}  ({n['files']} files, explains {n['explains']})")
            for c in n["children"]:
                show(c, d + 1)
        for n in ix.tree():
            show(n, 0)
        return
    for n in ix.vocabulary["names"][: a.top or None]:
        print(f"{n['rank']:4}. {n['name']:30} {len(n['files']):5} files  explains {n['explains']:4}"
              + (f"  < {n['parent']}" if n.get("parent") else ""))


def cmd_list(a):
    from .index import projects
    for p in projects():
        m = p["meta"]
        print(f"{p['project']:20} {m.get('names', 0):4} names  {m.get('files', 0):6} files  "
              f"masks {'yes' if m.get('masks') else 'no '}  {m.get('built', '')}  {p['dir']}")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="boyan", description="the project's own vocabulary, from its files and tasks")
    ap.add_argument("--progress", dest="progress", action="store_const", const=True, default=None,
                    help="the steps and their seconds on stderr (default: only at a terminal; BOYAN_PROGRESS=1)")
    ap.add_argument("--quiet", dest="progress", action="store_const", const=False, help="no steps")
    sub = ap.add_subparsers(dest="cmd", required=True)
    pi = sub.add_parser("index", help="build the vocabulary and the D-masks model of a repository")
    pi.add_argument("repo", help="the git repository (today's code)")
    pi.add_argument("--db", required=True, help="its mokosh task database (mokosh ingest; mokosh clean)")
    pi.add_argument("--project", help="the index name (default: the folder's name)")
    pi.add_argument("--map", help="its svitovyd map (default: <repo>/.svitovyd/<name>/map.txt)")
    pi.add_argument("--simargl", help="simargl's store of past tasks for the neighbours: <store dir>[/<index>] "
                                      "(as measured); default: boyan's own word index")
    pi.add_argument("--no-masks", action="store_true", help="the vocabulary only, no word2vec")
    for name, hlp in (("search", "a query -> the names it asks about, their files, the D-masks words"),
                      ("expand", "a query -> its D-masks words only")):
        p = sub.add_parser(name, help=hlp)
        p.add_argument("query")
        p.add_argument("--root", default=".")
        p.add_argument("--project")
        p.add_argument("--top", type=int, default=10)
        p.add_argument("--words-mode", choices=("masks", "vote"), default="masks",
                       help="masks: the D-masks guesses (default); vote: the D-masks guesses and RM3's rare words of "
                            "the nearest past tasks voted together, 20 words (what magura asks for; simrgl exp17.16)")
        p.add_argument("--n-words", type=int, default=None, help="how many words (search: 10 masks, 20 vote; expand: --top)")
        if name == "search":
            p.add_argument("--format", choices=("text", "json", "paths"), default="text")
            p.add_argument("--no-words", action="store_true", help="skip the D-masks words")
    pt = sub.add_parser("terms", help="a query -> the project's words for it (names + D-masks words), to choose from")
    pt.add_argument("query")
    pt.add_argument("--root", default=".")
    pt.add_argument("--project")
    pt.add_argument("--names", type=int, default=5)
    pt.add_argument("--words", type=int, default=10)
    pt.add_argument("--format", choices=("text", "json"), default="text")
    pd = sub.add_parser("detail", help="chosen terms -> narrower terms, or (few files) the files and their words")
    pd.add_argument("terms", nargs="+", help="names, groups or words of the project (several: their common files)")
    pd.add_argument("--root", default=".")
    pd.add_argument("--project")
    pd.add_argument("--leaf", type=int, default=12, help="this many files or fewer: the files, not narrower terms")
    pd.add_argument("--query", help="the task: a GAP line's name comes from it (else from the terms)")
    pd.add_argument("--format", choices=("text", "json"), default="text")
    pg = sub.add_parser("gaps", help="(re)learn where new files go (gaps.json) for an index built before GAP")
    pg.add_argument("--root", default=".")
    pg.add_argument("--project")
    pn = sub.add_parser("names", help="the vocabulary: its names in the order chosen, or nested (--tree)")
    pn.add_argument("--root", default=".")
    pn.add_argument("--project")
    pn.add_argument("--tree", action="store_true")
    pn.add_argument("--top", type=int, default=0)
    sub.add_parser("list", help="the registered indexes")
    pu = sub.add_parser("ui", help="the web UI (Flask)")
    pu.add_argument("--port", type=int, default=8094)
    pu.add_argument("--root", default=".")
    pu.add_argument("--bind", dest="bind", default=None, metavar="ADDR",
                    help="where to listen: 127.0.0.1 = this computer only (default), 0.0.0.0 = the network; else \"bind\" in ~/.boyan/config.json")
    a = ap.parse_args(argv)
    for s in (sys.stdout, sys.stderr):      # a Windows console (cp1251) must not stop the output; a pipe
        try:                                 # (an agent, 1bcoder's /flow boyan) gets UTF-8, not the code page
            s.reconfigure(errors="replace") if s.isatty() else s.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    if a.cmd == "ui":
        from .server import serve
        serve(a.root, a.bind, a.port)
        return
    {"index": cmd_index, "search": cmd_search, "expand": cmd_expand, "terms": cmd_terms, "detail": cmd_detail, "gaps": cmd_gaps,
     "names": cmd_names, "list": cmd_list}[a.cmd](a)
    from . import progress
    progress.done()


if __name__ == "__main__":
    main()
