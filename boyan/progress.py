"""Where the time goes — steps with their seconds, for a person at a terminal.

  start(total, name)  begin a command's steps (cli.py); step(what) anywhere inside: the previous step ends
                      (its seconds printed), "boyan [2/4] guessing words (D-masks) ..." begins; done() ends
                      the last step and prints the total
  Build(log, total)   the same for `boyan index`, through its log (one line a step, then its seconds) — the
                      log goes to the terminal and to the web UI's Build job alike

The query commands print to stderr and only when stderr is a terminal (or BOYAN_PROGRESS=1; =0 never):
an agent reading boyan's answer (1bcoder's /flow boyan, pi's bash) must not get these lines in its prompt.
(One copy of this idea per tool: magura has its own progress.py — the tools share no library.)
"""
from __future__ import annotations

import os
import sys
import time

_active = None


def enabled(flag=None, var="BOYAN_PROGRESS"):
    if flag is not None:
        return bool(flag)
    v = os.environ.get(var)
    if v:
        return v.lower() not in ("0", "no", "off", "false")
    try:
        return sys.stderr.isatty()
    except (AttributeError, ValueError):
        return False


class Steps:
    def __init__(self, total=None, name="boyan", on=True, out=None):
        self.total, self.name, self.on = total, name, on
        self.out = out or sys.stderr
        self.i, self.open = 0, False
        self.t0 = self.t = time.time()

    def step(self, what):
        self._close()
        self.i += 1
        self.t = time.time()
        if self.on:
            n = f"{self.i}/{self.total}" if self.total and self.i <= self.total else str(self.i)
            print(f"{self.name} [{n}] {what} ...", end="", file=self.out, flush=True)
            self.open = True

    def _close(self):
        if self.open:
            print(f" {time.time() - self.t:.1f} s", file=self.out, flush=True)
            self.open = False

    def done(self):
        self._close()
        if self.on and self.i > 1:
            print(f"{self.name}: {time.time() - self.t0:.1f} s in all", file=self.out, flush=True)


def start(total=None, name="boyan", flag=None):
    global _active
    _active = Steps(total, name, enabled(flag))
    return _active


def step(what):
    if _active is not None:
        _active.step(what)


def done():
    global _active
    if _active is not None:
        _active.done()
    _active = None


class Build:
    """`boyan index`'s steps through its log: "[3/9] the vocabulary" ... "      [3/9] 41.2 s"."""

    def __init__(self, log, total):
        self.log, self.total, self.i, self.t, self.t0 = log, total, 0, None, time.time()

    def step(self, what):
        self.end()
        self.i += 1
        self.t = time.time()
        self.log(f"[{self.i}/{self.total}] {what}")

    def end(self):
        if self.t is not None:
            self.log(f"      [{self.i}/{self.total}] {time.time() - self.t:.1f} s")
            self.t = None
