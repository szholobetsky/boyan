"""boyan web UI — Flask API + static pages (boyan/webui, no build step), as the rest of the pantheon:
8 themes, 6 languages, runs on a phone.

Start:  boyan ui [--port 8094] [--root FOLDER] [--bind 127.0.0.1]

  GET  /api/projects                         the indexes: registered (~/.boyan/projects.json) and under the start folder
  POST /api/search   {project, text, k, words_mode?, top_words?}   names, their files, the project's words (masks | vote; magura's Remote source calls this)
  POST /api/expand   {project, text}         the D-masks words only
  GET  /api/vocabulary?project=              the names in the order chosen + the nested tree + how it was built
  GET  /api/graph?project=                   the names as a diagram: nodes (files, area), parent and shared-file links
  GET  /api/name?project=&name=              one name: files, parent, children, the past tasks it explains best;
                                             a group: its files, its names, broader / narrower groups
  POST /api/index    {repo, db, project, map, simargl, no_masks}   build (a job; repo and db inside the start folder)
  GET  /api/job/<id>?since=N                 a job's log lines from N, and whether it ended
Export tab (transfer.py): an index as a zip; a zip back as <start>/.boyan/<name>.
"""
from __future__ import annotations

import os
import threading
import time
import uuid
from pathlib import Path

from flask import Flask, jsonify, request, send_file, send_from_directory

from . import index as ix
from . import transfer
from .netguard import Guard
from .search import open_index

UI_DIR = Path(__file__).parent / "webui"
_start = "."
_jobs = {}


def _all_projects():
    """{name: dir} — the registered indexes and those under the start folder (two levels down)."""
    out = {p["project"]: p["dir"] for p in ix.projects()}
    start = Path(_start).resolve()
    for base in [start, *[d for d in start.iterdir() if d.is_dir() and not d.name.startswith(".")]] if start.is_dir() else []:
        b = base / ix.INDEX_DIR
        if b.is_dir():
            for d in sorted(b.iterdir()):
                if (d / "meta.json").is_file():
                    out.setdefault(d.name, str(d))
    return out


def _index_of(name):
    name = (name or "").strip()
    projects = _all_projects()
    if not name and len(projects) == 1:
        name = next(iter(projects))
    if name not in projects:
        raise FileNotFoundError(f"no boyan index '{name}'" if name else "name the project")
    return open_index(projects[name])


def create_app():
    app = Flask(__name__, static_folder=None)
    Guard("boyan", ix.home).install(app)

    @app.errorhandler(Exception)
    def _err(e):
        code = getattr(e, "code", None)
        if isinstance(code, int) and 300 <= code < 500 and not isinstance(e, (ValueError, FileNotFoundError)):
            return jsonify({"error": str(e)}), code
        status = 404 if isinstance(e, FileNotFoundError) else 400 if isinstance(e, (ValueError, KeyError)) else 500
        return jsonify({"error": str(e) if status != 500 else f"{type(e).__name__}: {e}"}), status

    @app.get("/")
    def page():
        return send_from_directory(UI_DIR, "index.html")

    @app.get("/ui/<path:p>")
    def ui(p):
        return send_from_directory(UI_DIR, p)

    def _gap_status(d, meta):
        """{"error": why} when GAP lines are off (the build's gaps step failed, an index before GAP)."""
        g = meta.get("gaps") or {}
        if g.get("error"):
            return g
        return g or {"rules": None} if os.path.isfile(os.path.join(d, "gaps.json")) else {"error": "no gaps.json in this index"}

    @app.get("/api/projects")
    def projects():
        out = []
        for name, d in sorted(_all_projects().items()):
            try:
                meta = open_index(d).meta
            except Exception as e:                      # a half-copied index: listed with its error
                meta = {"error": str(e)}
            out.append({"project": name, "dir": d, "meta": {k: meta.get(k) for k in (
                "root", "built", "files", "tasks", "names", "files_reachable", "mean_best_dice", "masks",
                "texts_cleaned", "error")} | {"neighbours": (meta.get("neighbours") or {}).get("kind"),
                "gaps": _gap_status(d, meta)}})
        return jsonify({"projects": out, "start": os.path.abspath(_start)})

    @app.post("/api/search")
    def search():
        d = request.get_json(force=True) or {}
        k = max(1, min(int(d.get("k") or d.get("top") or 50), 200))
        n = int(d.get("top_words") or 0)
        mode = d.get("words_mode") or "masks"
        if mode not in ("masks", "vote"):
            raise ValueError("words_mode: masks or vote")
        return jsonify(_index_of(d.get("project")).search(d.get("text") or d.get("query") or "", k=k,
                                                          with_words=d.get("words", True) is not False,
                                                          words_mode=mode, top_words=max(1, min(n, 200)) if n else None))

    @app.post("/api/expand")
    def expand():
        d = request.get_json(force=True) or {}
        i = _index_of(d.get("project"))
        mode = d.get("words_mode") or "masks"
        if not i.meta.get("masks") and mode == "masks":
            raise ValueError("this index has no D-masks model (gensim was not installed when it was built)")
        return jsonify({"words": i.expand(d.get("text") or "", int(d.get("top") or (20 if mode == "vote" else 10)), mode)})

    @app.get("/api/vocabulary")
    def vocabulary():
        i = _index_of(request.args.get("project"))
        names = [{k: n[k] for k in ("name", "rank", "parent", "depth", "explains")} | {"files": len(n["files"])}
                 for n in i.vocabulary["names"]]
        v = i.vocabulary
        return jsonify({"names": names, "tree": i.tree(), "meta": i.meta,
                        "curve": v.get("curve"), "candidates": v.get("candidates"), "past_tasks": v.get("past_tasks")})

    @app.get("/api/graph")
    def graph():
        return jsonify(_index_of(request.args.get("project")).graph())

    @app.get("/api/name")
    def name():
        i = _index_of(request.args.get("project"))
        if request.args.get("name", "") in i.groups:               # a group (vocab.find_groups)
            return jsonify(i.group(request.args["name"]))
        n = i.names.get(request.args.get("name", ""))
        if not n:
            raise FileNotFoundError("no such name in the vocabulary")
        children = sorted((c["name"] for c in i.vocabulary["names"] if c.get("parent") == n["name"]))
        chain, p = [], n.get("parent")
        while p:
            chain.insert(0, p)
            p = i.names[p].get("parent")
        return jsonify(n | {"children": children, "chain": chain})

    # ── building, as a job with its log ──────────────────────────────────────
    @app.post("/api/index")
    def build():
        d = request.get_json(force=True) or {}
        repo = transfer.inside(_start, (d.get("repo") or "").strip() or ".")
        db = transfer.inside(_start, (d.get("db") or "").strip())
        mp = transfer.inside(_start, d["map"].strip()) if (d.get("map") or "").strip() else None
        store, sproj = None, None
        if (d.get("simargl") or "").strip():
            store = transfer.inside(_start, d["simargl"].strip())
            if os.path.isfile(os.path.join(store, "meta.json")):
                store, sproj = os.path.dirname(store), os.path.basename(store)
        if any(j["running"] for j in _jobs.values()):
            raise ValueError("an index is being built already - wait for it")
        jid = uuid.uuid4().hex[:10]
        job = _jobs[jid] = {"lines": [], "running": True, "ok": None}

        def log(*a):
            job["lines"].append(time.strftime("%H:%M:%S ") + " ".join(str(x) for x in a))

        def run():
            try:
                ix.build(repo, db, (d.get("project") or "").strip() or None, mp, store, sproj, bool(d.get("no_masks")), log=log)
                job["ok"] = True
            except Exception as e:
                log(f"error: {e}")
                job["ok"] = False
            job["running"] = False
        threading.Thread(target=run, daemon=True).start()
        return jsonify({"job": jid})

    @app.get("/api/job/<jid>")
    def job(jid):
        j = _jobs.get(jid)
        if not j:
            raise FileNotFoundError("no such job")
        since = int(request.args.get("since") or 0)
        return jsonify({"lines": j["lines"][since:], "next": len(j["lines"]), "running": j["running"], "ok": j["ok"]})

    # ── Export tab (transfer.py) ─────────────────────────────────────────────
    @app.get("/api/download")
    def download():
        name = transfer.safe_name(request.args.get("project", ""), "project name")
        d = _all_projects().get(name)
        if not d:
            raise FileNotFoundError(f"no boyan index '{name}'")
        buf = transfer.zip_folder(d, name)
        return send_file(buf, as_attachment=True, download_name=f"{name}.boyan.zip", mimetype="application/zip")

    def _transfer_list():
        items = [{"label": name, "detail": d, "url": f"/api/download?project={name}"}
                 for name, d in sorted(_all_projects().items())]
        return {"items": items, "targets": [{"value": "start",
                                             "label": f"{os.path.abspath(_start)}{os.sep}{ix.INDEX_DIR}{os.sep}<name>"}]}

    def _transfer_import(data, filename, target, name):
        top = transfer.top_folder(data)
        if not top:
            raise ValueError("the zip should hold one index folder (as Export makes it)")
        name = transfer.safe_name(name or top, "project name")
        if name in _all_projects():
            raise ValueError(f"an index '{name}' already exists here - give the import another name")
        root = Path(_start).resolve()                    # the index beside the others: <start>/.boyan/<name>
        dest = root / ix.INDEX_DIR / name
        transfer.unpack(data, dest, strip_top=top, require=("meta.json", "vocabulary.json"))
        ix.register(name, dest, root)
        return {"path": str(dest), "project": name}

    transfer.install(app, "boyan", _transfer_list, _transfer_import)
    return app


def serve(root=".", host=None, port=8094):
    """host: --bind; None = "bind" in ~/.boyan/config.json, else 127.0.0.1."""
    global _start
    host = Guard("boyan", ix.home).bind(host)
    _start = root
    from waitress import serve as waitress_serve
    print(f"boyan ui: http://{host}:{port}/  (start folder: {os.path.abspath(root)})", flush=True)
    app = create_app()
    app.config["NETGUARD_BIND"] = host
    Guard("boyan", ix.home).startup_note(host, port)
    waitress_serve(app, host=host, port=port, threads=8)
