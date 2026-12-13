![boyan](https://raw.githubusercontent.com/szholobetsky/simrgl/main/images/logo/boyan.png)

# boyan

**The project's own vocabulary.** From a repository's files and its task history, boyan learns the
names a project uses for its parts. It also learns a translator from anyone's words (a newcomer, a
user, a small model) to those names, and from the names to the files.

Boyan is the bard of the *Lay of Igor's Campaign*, "Veles's grandson". He sings the old words to the
new listeners.

boyan is part of the SIMARGL pantheon (simargl, gamayun, svitovyd, mokosh, magura). It reads what
mokosh and svitovyd write and writes only its own index. magura uses it as a fifth, independent source.

## What it builds

`boyan index <repo> --db <mokosh db>` writes `<repo>/.boyan/<project>/` (a few minutes for
thousands of files):

- **The vocabulary.** A *name* is a word that the tracker uses (in past task titles) and that the
  code points to files: a word of a file's path, or a name a file defines (from the svitovyd map), or
  a part of such a name.
  - A name explains a past task by the Dice coefficient of their file sets.
  - The names are chosen greedily (facility location) until a new name adds little. This gives the
    smallest set that explains the most tasks.
  - Names nest where they nest: a name's parent holds ≥ 80 % of its files.
- **The D-masks model.** word2vec (CBOW) trained on the code together with "bags" that join a task's
  words with the characteristic words of each file the task changed.
  - Each word of a query is hidden in turn, and the other words guess it.
  - The best guesses that are names of today's code are the query's *project words*.
- **RM3 and the vote** (`--words-mode vote`, what magura asks for). The words of the 10 past tasks nearest
  by bm25, each weighed by how rare it is among the past tasks (else `support`, `add`, `fix`, `test`
  win), voted with the D-masks guesses: the words both give first, then each list's best in turns.
  `--n-words` sets how many (10, 20, 50…; the web UI's Search tab has both). The default mode stays
  `masks`, 10 words.
- **The neighbours.** These are the past tasks nearest to a query. They vote for the names:
  similarity × Dice.
  - By default, boyan's own word index (SQLite FTS5).
  - With `--simargl <store>/<index>`, simargl's semantic index of past tasks. This is how it was
    measured.

Nothing is hand-made: there are no project word lists and no rules about the layout. The only stop
list is English function words and programming keywords. No index uses the user's language: queries
are only read.

## Use

```
pip install -e .[masks]              # [masks] = gensim; without it: the vocabulary only
svitovyd index <repo>                # the map: the code's defined names (recommended)
mokosh clean <db>                    # the task texts without GitHub / Jira noise (recommended)
boyan index <repo> --db <db> [--simargl <repo>/.simargl/default]
boyan search "warning for very long alias names"   # names, their files, the project's words
boyan expand "..."                   # the project's words only
boyan terms "long alias names should warn"   # the project's words for a query, to choose from
boyan detail length alias            # chosen words -> narrower words, or (<= 12 files) the files + their own words
boyan detail duckdb dialect --query "DuckDB: support CHECKPOINT"   # ... + GAP: where a new file would go
boyan gaps                           # recompute only gaps.json (from the db's CHANGE_TYPE)
boyan names [--tree]                 # the vocabulary
boyan ui [--port 8094]               # Search · Concepts (the map of names) · Build · Export
```

**terms and detail** (`boyan/detail.py`) are for a model that narrows a task down step by step — 1bcoder's
`/flow boyan` ("you give it a word, it gives you ten"):

- `terms` = the vocabulary's names for the query (as `search`), the query's own words the project knows
  (rarest first) and the D-masks words;
- `detail` = the files the chosen words lead to (a name → its files, a group → its files, any other word →
  the files whose path holds it or that define a name holding it, one stem: alias / aliases / aliasing; a
  word unknown as a whole → its parts together), narrowed to the files every word leads to;
- many files → `TERMS:` the words that pick out a part of them and little else; few files (≤ 12) →
  `FILES` and `WORDS:` — the names defined in them that few other files define, those holding a chosen
  word first (`length alias` → `min_alias_length max_alias_length`; `alias long` → `AL06.yml`,
  `test_fail_alias_too_long`).

- GAP (`gaps.py`): with few files, the folder a new file of such a task went to in the past (rules
  "a changed file -> (folder, extension) of the files created with it", learned at index time into
  `gaps.json`) and a name from `--query` the folder does not have yet:
  `GAP: test/fixtures/dialects/duckdb/<checkpoint | …>.sql + .yml  (like: anti_semi_join, asof_join)`.
  The place is predictable (simrgl exp17.15: the folder among 3 for 87 % of created files), the exact
  name rarely — the name says what the file is about.

No model inside boyan: the choosing is the caller's. Why a choice and not an expansion: adding every narrower
word (exp17.11) or ten guessed words (exp17.12) to the query did not help the search — a poor query has to be
understood (pgvector or postgis?).

**magura** (`magura triangulate`, its web UI; also `simargl triangulate` and 1bcoder's `/search_code`
through magura) finds `<folder>/.boyan/` by itself. boyan answers first:

- its files are the fifth list of the fusion;
- its project words are appended to the query the other sources get — the vote, 20 words (an index
  without `tasks.db`: the 10 D-masks words).

On magura's Remote tab, boyan is a source like the others (port 8094, the index name).

**Groups** (simrgl exp17.11): a broad word of the project that the vocabulary never takes as a name — a
folder's name, used in ≥ 5 past task titles, that holds ≥ 2 whole names (≥ 80 % of each name's files):
postgres = psql, domain, publication, pgvector, postgis, owned, pg, variadic. On sqlfluff 33 groups hold 213
of 348 names (61 %): the dialects, `rules`, `templater`, `parser`, `cli`, `reflow`… They are for people — the
top level of the map, a group's card, "group: postgres" beside a name in the answer, colour and filter in the
bubbles. Search does not unfold them: in magura's fusion the group's names added nothing (the other tools
read the word themselves), and a group used as a filter lost files. Indexes built before 2026-11-05 have no
groups until rebuilt.

**The Concepts tab** shows the vocabulary three ways: nested (a name inside a broader one), in the order the
greedy choice took them, and as **bubbles** (`/api/graph`, `webui/bubbles.js`):

- a circle per name, its area ~ the name's files;
- its colour = the folder most of its files lie in (3 levels; the ten most common, the rest grey);
- a dark line = parent -> child, a light line = two names that share files (Dice >= 0.2, each name's 4 strongest);
- laid out in the page by a small force simulation (no library, no network: it works on a phone);
- wheel or pinch = zoom, drag = move, a click opens the name's card and lights its lines.
- a folder in the legend = only its names; a circle = only it and the names it has a line with (its card opens; a neighbour moves the focus on). The shown names are laid out again to fill the picture, and every circle large enough on the screen gets its name (all of them when 60 or fewer are shown), so zooming names the small ones too. Esc or "show all" brings back the rest.

Names that share no files with any other (on sqlfluff 126 of 352: mostly a dialect's own word, `flink`,
`grant`) drift to the rim; the connected core sits in the middle.

## Open it to the network

By default `boyan ui` listens on `127.0.0.1`: only this computer can open http://127.0.0.1:8094/.
To let other devices open it (a phone, a teammate's laptop):

```bash
boyan ui --bind 0.0.0.0
```

or once for every start, by hand in `~/.boyan/config.json`:

```json
{"bind": "0.0.0.0"}
```

`--bind` wins over the file. No page can write `bind` — only a person editing the file. Then open
`http://<this machine's IP>:8094/` on the other device. With no password every page warns where
it is visible: set one with the lock button in the corner (HTTP Basic auth, kept in the same file
as `auth_user` / `auth_pass`), or mark the network as private there.

Whatever the address, requests are checked:

- a `Host` that is not this machine gets 421 (the guard against DNS rebinding). An IP, `localhost`,
  a name without a dot (`minipc`), `.local` / `.lan` and this computer's own name pass; a name of
  yours with dots (a domain behind a proxy) goes into `"allowed_hosts": ["tools.example.org"]` in
  the same file;
- a browser request from another site gets 403; curl and the other tools pass.

`--host` is never where a pantheon tool listens: where a tool has `--host`, it is the Ollama address.

## Evidence (simrgl, sqlfluff, a time split: everything built before the 100 tasks it is tested on)

| query | plain magura | + boyan | per task |
|---|---|---|---|
| the developers' own task text | 141 | 145 | 11 better / 7 worse (n.s.) |
| a newcomer's paraphrases | 119 | **144** | 21 / 5, p = 0.002 |
| a small model's paraphrases | 94 | **109** | 13 / 2, p = 0.007 |

The numbers are gold files in the fused top 10, summed over 100 tasks (exp17.8, the experiments' own code). The
package itself (exp17.9): developers 141 → 155, newcomer 119 → 133 (17 / 6, p = 0.035), small model 94 → 107 with
its default bm25 neighbours (simargl's are not better); the newcomer gain is smaller than exp17.8's because the
D-masks model is trained on every file (half the guessed words differ) — an ablation on the corpus is next. The vocabulary
The vote with rare RM3 words (exp17.16, the same stand): 20 words give 157 / 137 / 108 gold files against
153 / 131 / 109 with the 10 D-masks words (402 vs 393; not significant); 10 voted words give 393 — the gain
is the rare RM3 words added, not the vote. The vocabulary
explains a future task's files far better than folders or clustered module trees (exp17.5): the best
name's Dice is 0.50, against 0.11 for folders and 0.20–0.27 for tree nodes. The package's own rerun
is exp17.9.

## Web UI and safety

`boyan ui` listens on 127.0.0.1 by default. It has the pantheon's netguard: a password, a network
warning and trusted addresses, kept in `~/.boyan/config.json`. It also has the shared Export tab:
an index as a zip, and a zip back as `<start>/.boyan/<name>`. The Build tab builds only from
paths inside the folder boyan was started in. `~/.boyan/projects.json` registers the indexes
(`$BOYAN_HOME` for the tests).

## Tests

`pytest` — 24 tests: a small git project with a mokosh database and a map, plus the shared netguard
and transfer tests and magura's use of boyan.

---

## Part of the SIMARGL toolkit

boyan is one of fifteen tools that together form an **intellectual development support system**:

| Tool | Role |
|---|---|
| **[simargl](https://github.com/szholobetsky/simargl)** | Task-to-code retrieval — given a task description, finds which files and modules are likely affected, using semantic similarity over git history |
| **[svitovyd](https://github.com/szholobetsky/svitovyd)** | Project map — scans any codebase and produces a structural map of definitions and cross-file dependencies; queried from the CLI, a web UI with a layered map, or an MCP server |
| **[1bcoder](https://github.com/szholobetsky/1bcoder)** | AI coding assistant for small local models — surgical context management, agents, parallel inference, proc scripts |
| **[yasna](https://github.com/szholobetsky/yasna)** | Session memory — indexes conversations from all AI agents so you can find what was discussed, when, and where |
| **[radogast](https://github.com/szholobetsky/radogast)** | Context drift monitor — measures how far an AI agent's conversation has drifted from the original task |
| **[vyrii](https://github.com/szholobetsky/vyrii)** | Local AI web UI — chat, translate, web research, RAG and file management in the browser (Flask); powered by Ollama or any OpenAI-compatible backend |
| **[syryn](https://github.com/szholobetsky/syryn)** | Bluetooth identity beacon for headless devices — the device's IP is its Bluetooth name; hostname, mDNS and network interfaces on request |
| **[alkonost](https://github.com/szholobetsky/alkonost)** | Browser cockpit for 1bcoder's flows — the `deepagent_*` spec pipeline (plan tree → specs → task board) and the glossary (build, browse, search), tuned for small local models |
| **[gamayun](https://github.com/szholobetsky/gamayun)** | Statistical ontology without an LLM — builds triples of terms, identifiers, files and modules from task history or a folder of documents and code; every triple carries its significance test |
| **[mokosh](https://github.com/szholobetsky/mokosh)** | Dataset gathering — commits of a git repository and the tasks of its tracker (Jira, GitHub, GitLab, YouTrack) in one SQLite database that the other tools read |
| **[magura](https://github.com/szholobetsky/magura)** | The image of a term across the code, without a build — glossary term → code names → files; triangulation of simargl, gamayun, svitovyd, the glossary and boyan with each source's singles; a field traced through the layers |
| **[boyan](https://github.com/szholobetsky/boyan)** | The project's own vocabulary — the names a project uses for its parts, learned from its files and task history without an LLM, and a translator (word2vec on the project) from anyone's words to those names and their files; magura's fifth, independent source |
| **[khors](https://github.com/szholobetsky/khors)** | Markdown document editor inside vyrii and alkonost — write beside the chat, a small local model rewrites the selection or writes at the cursor (shown as a diff to accept), Save as md / ODT / ODP in a theme with formulas and diagrams as LibreOffice objects |
| **[chur](https://github.com/szholobetsky/chur)** | Projects as folders of md files — a table of your projects with their fields (sort, filter, saved views), a full-text search that shows the place, the values used in each field, and the same words in the other tools' records (yasna, 1bcoder, alkonost, vyrii); no database, the files are the only truth |
| **[panteon](https://github.com/szholobetsky/panteon)** | The pantheon in one install — `pip install panteon` (Linux: `pipx install --include-deps panteon`) brings every tool; `panteon status` / `update` find every copy on the computer and update each the way it was installed; `panteon doctor` checks Python, PATH, Ollama's models by class and the autostart of vyrii and syryn |

- **simargl** finds the code related to a task by vector search over the task history (embeddings).
- **svitovyd** answers: *how is the code structured and what depends on what?*
- **1bcoder** answers: *how do I work with local models efficiently?*
- **yasna** answers: *where did I already discuss this?*
- **radogast** answers: *is the AI agent still on track toward the goal?*
- **vyrii** answers: *how do I access all of this through a browser?*
- **syryn** answers: *what is the address of this headless device?*
- **alkonost** answers: *how do I turn one task description into a reviewed, working plan — and see the project's glossary — without a big model or a big context window?*
- **gamayun** finds the code related to a task through an ontology of significant links between words, files and modules (no LLM).
- **mokosh** prepares the initial dataset from version control and the issue tracker.
- **magura** answers: *where does this business term live in the code, and which files do all the tools point to?*
- **boyan** answers: *what does this project call the thing I am describing, and where does it live?*
- **khors** answers: *how do I turn a chat, a plan or my notes into a document I can hand over — a text or slides — with a small model's help?*
- **chur** answers: *what am I working on, what did I decide in each project, and where did I write it down?*
- **panteon** answers: *how do I install, update and check all of this in one go?*

Together they cover the full development loop: gather the history, understand the codebase, find relevant history, work with AI locally, remember what was decided, and verify the context stays on target.

The name comes from Slavic mythology. Boyan (Боян) is the bard of the *Lay of Igor's Campaign*, "Veles's grandson", who sang the old words to new listeners. A fitting name for a tool that keeps the project's own words and passes them on to anyone who comes to the project.

---

## License

MIT. See [LICENSE](LICENSE).

## About

(c) 2026 Stanislav Zholobetskyi, Oleh Andriichuk  
Institute for Information Recording, National Academy of Sciences of Ukraine, Kyiv  
PhD research: «Intelligent Technology for Software Development and Maintenance Support»
