"""magura finds a folder's .boyan index and fuses it as the fifth source (simrgl exp17.8, D1)."""
import pytest

from boyan import index

magura = pytest.importorskip("magura.triangulate")


def test_magura_takes_boyan_from_the_folder(project):
    index.build(project["repo"], str(project["db"]), no_masks=True, log=lambda *a: None)
    src = magura.find_sources(project["repo"])
    assert src["boyan"] and src["boyan"].endswith("proj")
    r = magura.triangulate("lexer fails on quotes", project["repo"], tools=["svitovyd", "boyan"])
    assert "boyan" in r["used"] and not r["errors"], r["errors"]
    assert r["boyan"]["names"][0]["name"] == "lexer"
    # no D-masks model, but tasks.db: magura asks for the vote, so RM3's rare words go into the query
    assert r["boyan"]["used_words"] is True and r["boyan"]["words"]
    assert r["fused"][0]["file"].startswith("src/parser/lexer")
    r = magura.triangulate("lexer", project["repo"], tools=["svitovyd"])
    assert "boyan" not in r["used"] and r["boyan"] is None                                    # not asked for
