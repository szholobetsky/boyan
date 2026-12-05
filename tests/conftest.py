"""A small project: a git repository, its mokosh database, its svitovyd map."""
import sqlite3
import subprocess

import pytest

FILES = {
    "src/rules/alias_length.py": "class AliasLengthRule:\n    max_alias_length = 10\n    def check_alias(self): pass\n",
    "src/rules/alias_case.py": "class AliasCaseRule:\n    def check_alias_case(self): pass\n",
    "src/parser/lexer.py": "def lex(text):\n    return tokens(text)\n",
    "src/parser/lexer_unicode.py": "def lex_unicode(text): pass\n",
    "src/parser/grammar.py": "class Grammar:\n    def parse_select(self): pass\n",
    "src/cli/commands.py": "def lint_command(): pass\ndef fix_command(): pass\n",
    "test/fixtures/alias/long.sql": "select a as very_long_alias from t\n",
    "docs/rules.md": "Alias rules: alias length, alias case.\n",
    "README.md": "A linter.\n",
    ".github/workflows/lexer.yml": "lexer: run the lexer tests\n",     # a dot path: no tool reads it
}
FILES.update({f"src/misc/helper{i}.py": f"def helper{i}(): return {i}\n" for i in range(20)})   # a name may hold <= 30 %
# name, title, description, files
TASKS = [
    ("T1", "alias too long", "a long alias should warn", ["src/rules/alias_length.py", "test/fixtures/alias/long.sql"]),
    ("T2", "alias length config", "max alias length option", ["src/rules/alias_length.py"]),
    ("T3", "alias case rule", "alias case mixed", ["src/rules/alias_case.py"]),
    ("T4", "lexer crash", "lexer fails on quotes", ["src/parser/lexer.py"]),
    ("T5", "grammar select", "parse select with join", ["src/parser/grammar.py", "src/parser/lexer.py"]),
    ("T6", "lexer unicode", "lexer and unicode", ["src/parser/lexer.py", "src/parser/lexer_unicode.py"]),
    ("T10", "lexer quotes again", "lexer quotes", ["src/parser/lexer.py", "src/parser/lexer_unicode.py"]),
    ("T7", "command fix", "fix command exit code", ["src/cli/commands.py"]),
    ("T8", "command lint output", "lint command output", ["src/cli/commands.py"]),
    ("T9", "alias rules docs", "document alias rules", ["docs/rules.md", "src/rules/alias_case.py"]),
]


def _git(repo, *args):
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.setenv("BOYAN_HOME", str(tmp_path / "home"))
    repo = tmp_path / "proj"
    for f, text in FILES.items():
        p = repo / f
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    (repo / "bin.dat").write_bytes(b"\x00\x01binary")
    _git(repo, "init", "-q")
    _git(repo, "add", "-A")
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")
    db = tmp_path / "proj" / ".mokosh" / "proj" / "units.db"           # mokosh's layout: .mokosh/<name>/
    db.parent.mkdir(parents=True)
    con = sqlite3.connect(db)
    con.execute('CREATE TABLE "TASK" (NAME TEXT, TITLE TEXT, DESCRIPTION TEXT, DESCRIPTION_CLEAN TEXT)')
    con.execute('CREATE TABLE "COMMIT" (SHA TEXT, TASK_NAME TEXT, PATH TEXT, CMT_DATE TEXT)')
    for n, t, d, fs in TASKS:
        con.execute('INSERT INTO "TASK" VALUES (?, ?, ?, ?)', (n, t, d, d))
        for f in fs:
            con.execute('INSERT INTO "COMMIT" VALUES (?, ?, ?, ?)', ("s" + n, n, f, "2024-01-01"))
    con.commit()
    con.close()
    mp = repo / ".svitovyd" / "proj" / "map.txt"                     # svitovyd: .svitovyd/<name>/map.txt
    mp.parent.mkdir(parents=True)
    mp.write_text("# svitovyd map\n"
                  "src/rules/alias_length.py\n  defines: AliasLengthRule(ln:1), max_alias_length(ln:2), check_alias(ln:3)\n"
                  "src/rules/alias_case.py\n  defines: AliasCaseRule(ln:1), check_alias_case(ln:2)\n"
                  "src/parser/lexer.py\n  defines: lex(ln:1)\n"
                  "src/parser/grammar.py\n  defines: Grammar(ln:1), parse_select(ln:2)\n"
                  "src/cli/commands.py\n  defines: lint_command(ln:1), fix_command(ln:2)\n", encoding="utf-8")
    return {"repo": repo, "db": db, "map": mp, "tmp": tmp_path}
