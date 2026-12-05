"""Words of a text and of an identifier — the one tokenizer every part of boyan uses.

The same rules as the experiments it came from (simrgl exp16.3 / exp16.4 `code2w.words`): an
identifier is split into its parts (snake_case, CamelCase, dotted; parts of >= 3 letters) and kept
whole too; other words as they stand, lower-case. STOP holds English function words and the
keywords / builtin type names of common programming languages — words of the language, never words
of a project (the method keeps no project-made stop list: simrgl exp17, the author's rule).
"""
from __future__ import annotations

import re

TOKEN = re.compile(r"[A-Za-z][A-Za-z0-9_]*")
STOP = frozenset("""a an the to be should when are is was were it its this that these those of in on at by for
from with without as or and not no but if then than so we i you he she they them our your my me do does
did done have has had can could would will shall may might must make sure like one way stick out least
all any some each every there here which what who how why where also just only very too more most
into about after before over under up down get got use used using want need needs new same other
def self return import none true false class elif else try except finally raise pass lambda yield
while assert del global nonlocal async await str int bool list dict tuple set optional any cls
args kwargs param params returns type types typing""".split())


def parts(name):
    """snake_case / CamelCase / dotted -> its lower-case parts of >= 3 letters (no numbers)."""
    out = []
    for p in re.split(r"[_.]+", name):
        out += re.findall(r"[A-Z]+(?=[A-Z][a-z]|\d|$)|[A-Z]?[a-z]+|[A-Z]+|\d+", p)
    return [x.lower() for x in out if len(x) >= 3 and not x.isdigit()]


def words(text):
    """A text -> its lower-case words in order; an identifier gives its parts and itself."""
    out = []
    for t in TOKEN.findall(text or ""):
        lo = t.lower()
        if "_" in t or re.search(r"[a-z][A-Z]", t):
            out += [p for p in parts(t) if p not in STOP]
            out.append(lo)
        elif len(lo) >= 2 and lo not in STOP:
            out.append(lo)
    return out


def path_words(path):
    """The words of a file's path, without its extension (a format, not a word) and numbers."""
    base = path.rsplit("/", 1)[-1]
    if "." in base:
        path = path[: len(path) - len(base)] + base.rsplit(".", 1)[0]
    return [w for w in words(" ".join(re.split(r"[/._-]", path))) if not w.isdigit()]
