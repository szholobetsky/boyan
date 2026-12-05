"""D-masks: word2vec (CBOW) on the code and the tasks together guesses the project's words for a query.

The model (simrgl exp16.4 "D"): the code in chunks of CHUNK words in their own order, plus "mixed
bags" — a task's words together with the TOP_CODE_WORDS most characteristic words (tf-idf over the
files) of a file it changed, shuffled, twice each. Tasks over MAX_TASK_FILES files are left out
(releases, mass refactors tie everything to everything); per file at most PER_FILE tasks, the most
specific first (fewest files); renames followed, so an old path's tasks reach today's file.

The guess ("masks", exp16.3): every word of the query (its first HEAD words) in turn is hidden and
the others guess it; the guesses are summed over the masks, and the TOP best that are names of
today's code (the svitovyd map's names, their parts and file names) and not already in the query
are the translation. Measured (exp16.5, 100 future sqlfluff tasks): magura's fused top 10 on a
newcomer's paraphrases 119 -> 136 gold files with these words added to the query; with the
vocabulary as a fifth source as well 144 (exp17.8).

Needs gensim (pip install boyan[masks]); without it boyan gives the vocabulary only.
"""
from __future__ import annotations

import math
import random
from collections import Counter

from .text import STOP, words

CHUNK = 100
MAX_TASK_FILES = 40
PER_FILE = 20
TOP_CODE_WORDS = 30
MAX_TASK_WORDS = 150
HEAD = 40
TOP = 10
PARAMS = dict(vector_size=100, window=10, min_count=2, sg=0, negative=10, epochs=10, seed=1)


def available():
    try:
        import gensim  # noqa: F401
        return True
    except ImportError:
        return False


def characteristic(files):
    df = Counter()
    for w in files.values():
        df.update(set(w))
    n = len(files)
    top = {}
    for f, w in files.items():
        tf = Counter(w)
        top[f] = [x for x, _ in sorted(tf.items(), key=lambda kv: (-kv[1] * math.log(n / df[kv[0]]), kv[0]))[:TOP_CODE_WORDS]]
    return top


def corpus(files, tasks):
    """files: {path: words}; tasks: {name: Task}. -> (sentences, how many mixed bags)."""
    rnd = random.Random(1)
    C = [w[i:i + CHUNK] for w in files.values() for i in range(0, len(w), CHUNK) if len(w[i:i + CHUNK]) >= 3]
    per_file = {}
    for name, t in tasks.items():
        if not t.files or len(t.files) > MAX_TASK_FILES:
            continue
        for f in t.files:
            if f in files:
                per_file.setdefault(f, []).append((len(t.files), name))
    top = characteristic(files)
    mixed = []
    for f in sorted(per_file):
        for _, name in sorted(per_file[f])[:PER_FILE]:
            tw = words(tasks[name].text)[:MAX_TASK_WORDS]
            for _ in range(2):
                b = tw + top[f]
                rnd.shuffle(b)
                mixed.append(b)
    D = C + mixed
    rnd.shuffle(D)
    return D, len(mixed)


def train(sentences, workers=4, log=None):
    from gensim.models import Word2Vec
    if not log:
        return Word2Vec(sentences, workers=workers, **PARAMS)
    from gensim.models.callbacks import CallbackAny2Vec
    import time

    class Epochs(CallbackAny2Vec):                       # where the training is: "epoch 3/10, 41 s"
        def __init__(self):
            self.n, self.t = 0, time.time()

        def on_epoch_end(self, model):
            self.n += 1
            log(f"masks: epoch {self.n}/{PARAMS['epochs']}, {time.time() - self.t:.0f} s")
    return Word2Vec(sentences, workers=workers, callbacks=[Epochs()], **PARAMS)


def load(path):
    from gensim.models import Word2Vec
    return Word2Vec.load(path)


def expand(model, query, vocab, top=TOP, head=HEAD):
    """The query's D-masks words: [word], the best first.

    The same sum as `expand_slow` (gensim's predict_output_word: the mean of the context's input vectors
    · syn1neg, softmax over the vocabulary, summed over the masks), computed as one matrix product —
    ~0.04 s instead of ~5-10 s a query (simrgl exp20 `fastmasks.py`: identical words on 8 of 8 sonar
    queries). A model without negative sampling falls back to the slow way."""
    if not getattr(model, "negative", 0) or not hasattr(model, "syn1neg"):
        return expand_slow(model, query, vocab, top, head)
    import numpy as np
    text = " ".join(words(query)[:head])
    k2i = model.wv.key_to_index
    qw = [w for w in words(text) if w in k2i]
    if not qw:
        return []
    contexts = [qw] if len(qw) == 1 else [qw[:i] + qw[i + 1:] for i in range(len(qw))]
    V = model.wv.vectors
    H = np.stack([V[[k2i[w] for w in c]].sum(axis=0) / (len(c) if model.cbow_mean else 1) for c in contexts])
    P = np.exp(H @ model.syn1neg.T)
    P /= P.sum(axis=1, keepdims=True)
    score = P.sum(axis=0)
    keys = model.wv.index_to_key
    out, seen = [], set(qw)
    for i in np.argsort(-score, kind="stable"):
        w = keys[i]
        if w in seen or (vocab and w not in vocab) or w in STOP:
            continue
        seen.add(w)
        out.append(w)
        if len(out) == top:
            break
    return out


def expand_slow(model, query, vocab, top=TOP, head=HEAD):
    """The first way (gensim's predict_output_word per mask, a Python list of the whole vocabulary each
    time): kept as the reference `expand` is checked against, and for a model without negative sampling."""
    text = " ".join(words(query)[:head])
    qw = [w for w in words(text) if w in model.wv.key_to_index]
    if not qw:
        return []
    score = Counter()
    contexts = [qw] if len(qw) == 1 else [qw[:i] + qw[i + 1:] for i in range(len(qw))]
    for ctx in contexts:
        for w, p in model.predict_output_word(ctx, topn=len(model.wv)) or []:
            score[w] += p
    out, seen = [], set(qw)
    for w, _ in score.most_common():
        if w in seen or (vocab and w not in vocab) or w in STOP:
            continue
        seen.add(w)
        out.append(w)
        if len(out) == top:
            break
    return out
