import io
import json

import pytest

from boyan import index, masks, text, vocab
from boyan.search import open_index


def test_words_and_parts():
    assert text.parts("max_alias_length") == ["max", "alias", "length"]
    assert text.parts("AliasLengthRule") == ["alias", "length", "rule"]
    w = text.words("Warn when the max_alias_length is exceeded")
    assert "max_alias_length" in w and "alias" in w and "the" not in w
    assert text.path_words("src/rules/alias_length.py") == ["src", "rules", "alias", "length"]


def test_greedy_vocabulary_explains_tasks():
    files = ["a/x.py", "a/y.py", "b/z.py", "b/w.py", "c/v.py", "c/u.py", "d/1.py", "d/2.py", "e/3.py", "e/4.py"]
    defines = {"a/x.py": {"alias"}, "a/y.py": {"alias"}, "b/z.py": {"lexer"}, "b/w.py": {"lexer"}}
    tasks = [("t1", "alias bug", {"a/x.py", "a/y.py"}), ("t2", "alias again", {"a/x.py"}),
             ("t3", "lexer bug", {"b/z.py", "b/w.py"})]
    v = vocab.build(files, defines, tasks)
    names = {n["name"]: n for n in v["names"]}
    assert set(names) >= {"alias", "lexer"}
    assert names["alias"]["files"] == ["a/x.py", "a/y.py"] and names["alias"]["explains"] == 2
    assert names["alias"]["examples"][0]["dice"] == 1.0


def test_build_and_search_without_masks(project):
    d = index.build(project["repo"], str(project["db"]), no_masks=True, log=lambda *a: None)
    assert d == project["repo"] / ".boyan" / "proj"
    meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
    assert meta["files"] == 29 and meta["masks"] is False and meta["neighbours"] == {"kind": "bm25"}
    assert meta["texts_cleaned"] is True
    assert index.registry()["proj"]["dir"] == str(d)          # under BOYAN_HOME
    assert index.find(project["repo"]) == d
    ix = open_index(d)
    assert "lexer" in [n["name"] for n in ix.vocabulary["names"]]
    r = ix.search("the alias is too long")
    assert r["names"] and "src/rules/alias_length.py" in ix.files[r["names"][0]["name"]]
    assert r["files"][0]["file"] == "src/rules/alias_length.py" and r["words"] == []
    assert ix.search("lexer quotes")["names"][0]["name"] == "lexer"
    with pytest.raises(ValueError):
        ix.search("   ")


def test_fuse_votes_first_then_turns():
    from boyan.search import fuse
    assert fuse([["a", "b", "c", "d"], ["x", "c", "b", "y"]], 5) == ["b", "c", "a", "x", "d"]   # both lists first (equal mean rank: the order found), then turns
    assert fuse([["a"], []], 3) == ["a"] and fuse([[], []], 3) == []


def test_rm3_and_vote_without_masks(project):
    d = index.build(project["repo"], str(project["db"]), no_masks=True, log=lambda *a: None)
    ix = open_index(d)
    q = "the alias is too long"
    r = ix.rm3(q, 10)
    assert r and not set(r) & set(text.words(q)) and all(len(w) >= 3 for w in r)
    assert ix.expand(q, 10, "vote") == r                     # no D-masks model: RM3's words alone
    assert ix.search(q, words_mode="vote")["words"] == ix.rm3(q, 20)
    with pytest.raises(ValueError):
        ix.expand(q, 10, "nonsense")
    plain = ix.rm3(q, 50, idf=False)
    assert set(ix.rm3(q, 5)) <= set(plain)                                      # the same candidates, ordered by rarity
    assert all(v >= 0 for v in ix.idf.values()) and ix.idf                      # log(N / df) over tasks.db
    import shutil
    shutil.move(str(d / "tasks.db"), str(d / "tasks.db.off"))
    try:
        ix2 = open_index(d).__class__(d)
        assert ix2.rm3(q, 10) == [] and ix2.vote(q, 20) == []                   # no tasks.db: D-masks only (none here)
        assert not (d / "tasks.db").exists()                                    # nothing created by asking
    finally:
        shutil.move(str(d / "tasks.db.off"), str(d / "tasks.db"))


def test_server_words_mode(project, monkeypatch):
    from boyan import server
    index.build(project["repo"], str(project["db"]), no_masks=True, log=lambda *a: None)
    monkeypatch.setattr(server, "_start", str(project["tmp"]))
    c = server.create_app().test_client()
    r = c.post("/api/search", json={"project": "proj", "text": "the alias is too long", "words_mode": "vote", "top_words": 5})
    assert r.status_code == 200 and 0 < len(r.get_json()["words"]) <= 5
    assert c.post("/api/search", json={"project": "proj", "text": "x", "words_mode": "nope"}).status_code >= 400


def test_nested_names(project):
    d = index.build(project["repo"], str(project["db"]), no_masks=True, log=lambda *a: None)
    ix = open_index(d)
    for n in ix.vocabulary["names"]:
        if n["parent"]:
            mine, up = set(n["files"]), set(ix.names[n["parent"]]["files"])
            assert len(up) > len(mine) and len(mine & up) >= 0.8 * len(mine)
    seen = []                                                   # the tree holds every name once

    def walk(n):
        seen.append(n["name"])
        for c in n["children"]:
            walk(c)
    for n in ix.tree():
        walk(n)
    assert sorted(seen) == sorted(ix.names)


def test_groups_in_search_and_graph(project):
    """A query word that is a group shows the group (for people); the graph says which names a group holds."""
    d = index.build(project["repo"], str(project["db"]), no_masks=True, log=lambda *a: None)
    ix = open_index(d)
    held = [n["name"] for n in ix.vocabulary["names"]][:2]
    ix.groups["parsing"] = {"name": "parsing", "files": ["a", "b", "c"], "names": held + ["gone"], "titles": 7}
    r = ix.search("parsing the alias is too long")
    assert r["groups"] == [{"name": "parsing", "files": 3, "names": 3, "titles": 7}]
    assert ix.search("the alias is too long")["groups"] == []
    g = ix.graph()
    assert g["members"]["parsing"] == {"names": held, "files": 3, "parent": None}   # only names on the map


@pytest.mark.skipif(not masks.available(), reason="gensim not installed")
def test_masks_guess_words_of_the_code(project):
    d = index.build(project["repo"], str(project["db"]), project="m", log=lambda *a: None)
    ix = open_index(d)
    assert ix.meta["masks"] is True and (d / "masks.model").is_file()
    w = ix.expand("alias too long warning")
    assert w and all(x in ix.code_words for x in w) and "alias" not in w   # never a query word back
    for q in ("alias too long warning", "parse the select statement", "rule"):     # the matrix way = gensim's own
        assert masks.expand(ix.model, q, ix.code_words, 15) == masks.expand_slow(ix.model, q, ix.code_words, 15)


def test_server(project, monkeypatch):
    from boyan import server
    d = index.build(project["repo"], str(project["db"]), no_masks=True, log=lambda *a: None)
    monkeypatch.setattr(server, "_start", str(project["tmp"]))
    c = server.create_app().test_client()
    p = c.get("/api/projects").get_json()
    assert [x["project"] for x in p["projects"]] == ["proj"] and p["projects"][0]["meta"]["names"] >= 2
    r = c.post("/api/search", json={"project": "proj", "text": "alias too long", "k": 5}).get_json()
    assert r["names"] and len(r["files"]) <= 5
    v = c.get("/api/vocabulary?project=proj").get_json()
    assert v["names"] and v["tree"]
    g = c.get("/api/graph?project=proj").get_json()
    assert {x["name"] for x in g["nodes"]} == {x["name"] for x in v["names"]}
    assert all(l["kind"] in ("parent", "shared") and l["a"] != l["b"] for l in g["links"])
    assert sum(n for _, n in g["areas"]) == len(g["nodes"])
    n = c.get("/api/name?project=proj&name=lexer").get_json()
    assert "src/parser/lexer.py" in n["files"] and n["examples"]
    assert c.get("/api/name?project=proj&name=nope").status_code == 404
    assert c.post("/api/expand", json={"project": "proj", "text": "x"}).status_code == 400   # no model
    # building: only inside the start folder
    r = c.post("/api/index", json={"repo": "C:/Windows" if __import__("os").name == "nt" else "/etc", "db": "x.db"})
    assert r.status_code == 400
    # export -> import under another name
    z = c.get("/api/download?project=proj")
    assert z.status_code == 200
    r = c.post("/api/transfer/import", data={"file": (io.BytesIO(z.data), "proj.boyan.zip"), "name": "copy"},
               content_type="multipart/form-data").get_json()
    assert r.get("ok"), r
    assert (project["tmp"] / ".boyan" / "copy" / "vocabulary.json").is_file()
    assert index.registry()["copy"]
    again = c.post("/api/transfer/import", data={"file": (io.BytesIO(z.data), "proj.boyan.zip"), "name": "copy"},
                   content_type="multipart/form-data")
    assert again.status_code == 400
    assert d.is_dir()


def test_cli(project, capsys):
    from boyan.cli import main
    main(["index", str(project["repo"]), "--db", str(project["db"]), "--no-masks"])
    main(["search", "alias too long", "--root", str(project["repo"]), "--format", "paths", "--top", "2"])
    out = capsys.readouterr().out.strip().splitlines()
    assert out[-2] == "src/rules/alias_length.py"
    main(["names", "--root", str(project["repo"]), "--tree"])
    assert "lexer" in capsys.readouterr().out


def test_no_dot_paths(project):
    """.github/..., .pre-commit-config.yaml: left out by every tool (AGENTS.md, Working Conventions)."""
    from boyan import corpus
    assert corpus.hidden(".github/workflows/x.yml") and corpus.hidden("a/.b") and not corpus.hidden("./src/a.py")
    files = corpus.code_files(str(project["repo"]))
    assert files and not any(corpus.hidden(f) for f in files)


def test_groups_hold_whole_names():
    """A folder word the greedy choice left out, used in titles, holding >= 2 whole names = a group."""
    from collections import Counter
    from boyan.vocab import find_groups
    cand = {"postgres": {1, 2, 3, 4, 5, 6, 7, 8}, "pg": {1, 2}, "postgis": {3, 4}, "fix": {1, 3, 9, 10},
            "other": {9, 10}, "shop": {1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12}}
    chosen = {"pg": {1, 2}, "postgis": {3, 4}, "other": {9, 10}}
    titles = Counter({"postgres": 9, "fix": 50, "shop": 9})
    groups, home = find_groups(cand, chosen, titles, folders={"postgres", "shop"})
    assert set(groups) == {"postgres", "shop"}                      # "fix" is not a folder
    assert groups["postgres"]["names"] == ["pg", "postgis"] and groups["postgres"]["parent"] == "shop"
    assert home == {"pg": "postgres", "postgis": "postgres", "other": "shop"}   # the narrowest
    few, _ = find_groups(cand, chosen, Counter({"postgres": 2}), folders={"postgres"})
    assert not few                                                  # too few titles


def test_tree_and_card_with_groups(project):
    from boyan import search
    d = index.build(project["repo"], str(project["db"]), no_masks=True, log=lambda *a: None)
    ix = search.Index(d)
    ix.groups = {"src": {"name": "src", "files": ["src/rules/alias_length.py"], "names": [ix.vocabulary["names"][0]["name"]],
                         "parent": None, "titles": 9}}
    ix.vocabulary["names"][0]["group"] = "src"
    ix.vocabulary["names"][0]["parent"] = None
    top = ix.tree()
    assert top[0]["kind"] == "group" and top[0]["children"][0]["name"] == ix.vocabulary["names"][0]["name"]
    assert ix.group("src")["names"] == [ix.vocabulary["names"][0]["name"]]


def test_terms_and_detail(project, capsys):
    """You give it a word, it gives you ten: terms to choose from, then the files and their own words."""
    from boyan import cli, detail, search
    d = index.build(project["repo"], str(project["db"]), no_masks=True, log=lambda *a: None)
    ix = search.Index(d)
    t = detail.terms(ix, "alias too long")
    assert "alias" in t["own"] and t["terms"]                        # the query's own project words
    one = detail.detail(ix, ["alias"])
    assert {"src/rules/alias_length.py", "src/rules/alias_case.py"} <= set(one["files"])
    two = detail.detail(ix, ["alias", "length"])                     # their common files: few -> the files
    assert two["leaf"] and two["how"] == "all" and "src/rules/alias_length.py" in two["files"]
    assert "max_alias_length" in two["words"]
    assert "src/rules/alias_length.py" in detail.detail(ix, ["max_alias"])["files"]   # unknown whole: its parts
    assert detail.detail(ix, ["aliases"])["files"]                   # one stem: alias / aliases
    none = detail.detail(ix, ["zzzz"])
    assert none["unknown"] == ["zzzz"] and not none["files"]
    assert "FILES: none" in detail.as_text(none)
    cli.main(["detail", "alias", "length", "--root", str(project["repo"])])
    out = capsys.readouterr().out
    assert "FILES (" in out and "src/rules/alias_length.py" in out


def test_gap_proposes_the_place_and_a_name(project):
    """GAP: the folder a new file of such a task goes to (rules from the past), a name from the task."""
    from boyan import gaps
    assert gaps.names_from("DuckDB: support EXECUTE IMMEDIATE")[:3] == ["execute_immediate", "execute", "immediate"]
    rules = {"src/dialect_duckdb.py": {"test/duckdb" + gaps.SEP + ".sql": 0.6, "test/duckdb" + gaps.SEP + ".yml": 0.6},
             "src/other.py": {"docs" + gaps.SEP + ".md": 0.1}}
    here = {"test/duckdb": ["test/duckdb/set.sql", "test/duckdb/set.yml", "test/duckdb/checkpoint_old.sql"]}
    g = gaps.propose(rules, ["src/dialect_duckdb.py", "src/other.py"], "duckdb set CHECKPOINT",
                     lambda d: here.get(d, []))
    assert len(g) == 1 and g[0]["folder"] == "test/duckdb" and g[0]["exts"] == [".sql", ".yml"]
    assert g[0]["names"][0] == "checkpoint" and "set" not in g[0]["names"] and "duckdb" not in g[0]["names"]
    line = gaps.as_line(g[0])
    assert line.startswith("GAP: test/duckdb/<checkpoint") and ".sql + .yml" in line and "set" in line
    assert gaps.propose({}, ["src/x.py"], "q", lambda d: []) == []
    d = index.build(project["repo"], str(project["db"]), no_masks=True, log=lambda *a: None)
    assert (d / "gaps.json").is_file()
    from boyan import transfer
    import zipfile
    names = zipfile.ZipFile(transfer.zip_folder(d, "x")).namelist()
    assert "x/gaps.json" in names                                     # Export carries it, Import unpacks it


def test_gap_rules_from_the_task_db_any_version_control(tmp_path):
    """CHANGE_TYPE of mokosh's COMMIT table: no git needed (svn, a copy of the db). Without it and no git:
    an error the build and the UI report, never a stop."""
    import sqlite3
    from boyan import gaps
    db = tmp_path / "units.db"
    con = sqlite3.connect(db)
    con.execute('CREATE TABLE "TASK" (NAME TEXT, TITLE TEXT, DESCRIPTION TEXT)')
    con.execute('CREATE TABLE "COMMIT" (SHA TEXT, TASK_NAME TEXT, PATH TEXT, CHANGE_TYPE TEXT)')
    for t in ("T1", "T2", "T3"):
        con.execute('INSERT INTO "COMMIT" VALUES (?, ?, ?, ?)', ("s" + t, t, "src/dialect_duckdb.py", "M"))
        con.execute('INSERT INTO "COMMIT" VALUES (?, ?, ?, ?)', ("s" + t, t, f"test/duckdb/{t}.sql", "A"))
    con.execute('INSERT INTO "COMMIT" VALUES (?, ?, ?, ?)', ("x", "T3", ".github/ci.yml", "A"))   # a dot path: out
    con.commit()
    g = gaps.learn(str(db))
    assert g["source"] == "db" and g["rules"]["src/dialect_duckdb.py"] == {"test/duckdb" + gaps.SEP + ".sql": 1.0}
    con.execute('CREATE TABLE "OLD" (x)')
    con.execute('ALTER TABLE "COMMIT" RENAME TO "C2"')
    con.execute('CREATE TABLE "COMMIT" (SHA TEXT, TASK_NAME TEXT, PATH TEXT)')
    con.commit()
    con.close()
    try:
        gaps.learn(str(db), repo=str(tmp_path))
        raise AssertionError("no CHANGE_TYPE and no git: GapsError expected")
    except gaps.GapsError as e:
        assert "mokosh fixdiff" in str(e)


def test_progress_only_when_asked(capsys, monkeypatch):
    """Steps with their seconds on stderr — never into an agent's pipe (not a terminal, no env)."""
    from boyan import progress
    monkeypatch.delenv("BOYAN_PROGRESS", raising=False)
    progress.start(2, "boyan")
    progress.step("one")
    progress.done()
    assert capsys.readouterr().err == ""                 # pytest's stderr is not a terminal
    progress.start(2, "boyan", flag=True)
    progress.step("one")
    progress.step("two")
    progress.done()
    err = capsys.readouterr().err
    assert "boyan [1/2] one ..." in err and "boyan [2/2] two ..." in err and " s in all" in err


def test_console_texts_are_ascii():
    """What the tool prints to a console holds no exotic symbol (a Windows code page cannot show it):
    every string outside a docstring, except netguard / transfer (the web UI's own translations)."""
    import glob, io, os, tokenize
    import boyan
    bad = []
    for f in glob.glob(os.path.join(os.path.dirname(boyan.__file__), "**", "*.py"), recursive=True):
        if f.endswith(("netguard.py", "transfer.py")):
            continue
        src, prev = open(f, encoding="utf-8").read(), None
        for tk in tokenize.generate_tokens(io.StringIO(src).readline):
            if tk.type == tokenize.STRING or tk.type == getattr(tokenize, "FSTRING_MIDDLE", -1):
                doc = (tk.type == tokenize.STRING and tk.string.lstrip("rbuRBU").startswith(('"""', "'''"))
                       and prev in (tokenize.INDENT, tokenize.NEWLINE, tokenize.DEDENT, None))
                if not doc and any(ord(c) > 127 for c in tk.string):
                    bad.append(f"{os.path.basename(f)}:{tk.start[0]}")
            if tk.type not in (tokenize.COMMENT, tokenize.NL):
                prev = tk.type
    assert not bad, bad


def test_kin_finds_one_stem_both_ways():
    """kin(): a word 1-3 letters longer or shorter, both >= 4 letters, by lookup (was a prefix scan)."""
    from types import SimpleNamespace
    from boyan import detail
    files = {"aliasing": {"src/aliasing/a.py"}, "alias": {"src/alias.py"}, "aliases": {"src/aliases.py"},
             "alia": {"src/alia.py"}, "aliased_columns": {"src/aliased_columns.py"}}
    ix = SimpleNamespace(meta={}, files=files, tasks={}, groups={})
    W = detail.Words(ix)
    assert W.kin("alias") == ["alia", "aliased", "aliases", "aliasing"]   # aliased: a part of aliased_columns
    assert "aliased_columns" not in W.kin("alias")         # 10 letters longer: another word
    assert W.kin("ali") == []
