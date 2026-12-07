# omoikane-bench

A benchmark of two local memories for AI coding agents, [Omoikane](https://github.com/marcmayol/omoikane) 1.2.0 and [engram](https://github.com/Gentleman-Programming/engram) 3.6.0, that anyone can run with one command and get the same tables.

It also runs [Omoikane](https://github.com/marcmayol/omoikane), [mnem](https://github.com/uranid/mnem) and [MemPalace](https://github.com/MemPalace/mempalace) on the public LongMemEval and LoCoMo benchmarks with the same model, EmbeddingGemma 300M. Omoikane ties on LongMemEval and is ahead on LoCoMo; against engram, on 250 questions written blind, the right memory comes first for 78 % of answerable questions, against 50 %. Tables: [PUBLIC_BENCHMARKS.md](PUBLIC_BENCHMARKS.md#the-same-embedder-for-everyone) and [RESULTS.md](RESULTS.md).

**Who wrote this.** The author of Omoikane built this harness. That is the reason everything here is public and pinned: the corpus, the commits it comes from, the questions, the code that calls each system, and every raw result. If something below tilts the numbers, it can be seen and changed.

It replaces the comparison in Omoikane's `BENCHMARK.md`, which had four problems: the author ran it, on one person's private notes, mostly in Spanish, and against versions that are now old. Here:

| Before | Now |
|---|---|
| 127 private notes, mostly Spanish | 3,000 notes from public English documentation, with licenses (`corpus/`) |
| Questions written for the author | Questions written blind by someone else, who sees only the corpus (`questions/INSTRUCCIONES.md`) |
| Not reproducible | `python run.py` downloads both from their Releases, checks the SHA-256 and runs everything |
| Medians only | P50 and P95, a new process per call, interleaved |
| — | Scale: 3,000, 10,000 and 100,000 memories, with load time and RAM |
| — | Tokens Omoikane's recall adds to each message |

**Status.** The 250 blind questions are in `questions/blind-1.tsv`, written by an AI agent that saw only the corpus and the instructions (who, how and what it saw: `questions/AUTOR.md`). The first full run is from 2026-10-31, on Windows: every table is in [RESULTS.md](RESULTS.md) and the raw answers in `results/`.

**Public memory benchmarks.** Omoikane 1.18 and 1.19 on LongMemEval (500 questions) and LoCoMo (1,986), retrieval R@1/R@5/R@10 scored as mnem and MemPalace publish it, next to mnem and MemPalace run here under the same harness, first with their own MiniLM (their published numbers come out) and then with EmbeddingGemma, Omoikane's model: [PUBLIC_BENCHMARKS.md](PUBLIC_BENCHMARKS.md) (`public_benchmarks.py`, `public_tables.py`, raw results in `results/public/`).

## Results so far

250 blind questions, Windows desktop with NVMe. Top-1 is the share of answerable questions where the right note comes first. engram is measured three ways (default, `--match any`, and the question reduced to keywords, `engram_clean`, its best); the tables show the best one. Every table is in [RESULTS.md](RESULTS.md).

**Omoikane 1.3.0** (2026-11-02; measured with a build of the release candidate, same code as the v1.3.0 tag except docs) is as accurate as 1.2 and a third of its cost. The meaning model turns on by itself from 1,000 memories, and recall asks it only to keep quiet:

| Memories | | Omoikane 1.3 | 1.3, words only | engram 3.6 (best) |
|---|---|---|---|---|
| 3,000 | recall P50 / P95 | **32 / 69 ms** | 27 / 32 ms | – |
| | search P50 / P95 | **64 / 112 ms** | 31 / 57 ms | 236 / 311 ms |
| | top-1 paraphrases / natural | 0.55 / 0.89 | 0.09 / 0.85 | 0.06 / 0.71 |
| | recall injects something on a question with no answer | **7.5 %** | 40 % | – |
| 10,000 | recall P50 / P95 | **54 / 74 ms** | 31 / 37 ms | – |
| | search P50 / P95 | **64 / 77 ms** | 34 / 42 ms | 347 / 387 ms |
| | top-1 paraphrases / natural | 0.53 / 0.88 | 0.08 / 0.84 | 0.04 / 0.71 |
| | recall injects something on a question with no answer | **15 %** | 70 % | – |

Indexing the meaning vectors: 453 s for 3,000 and 1,827 s for 10,000 (1.2: 730 and 2,437). What 1.3 gave up: recall no longer adds a memory by meaning alone, so paraphrases in recall drop from 0.29 to 0.09-0.11 (search still finds them).

**Omoikane 1.2.0** (2026-11-01; measured with a build of commit `25c38eb`, the same search and recall code as the v1.2.0 tag) adds a meaning model, EmbeddingGemma 300M. `omoikane_words` is the same binary with it turned off, which searches as 1.1 did:

| Memories | | Omoikane 1.2 | 1.2, words only | engram 3.6 (best) |
|---|---|---|---|---|
| 3,000 | top-1, all answerable | **0.78** | 0.58 | 0.50 |
| | top-1, paraphrases | **0.55** | 0.09 | 0.06 |
| | top-1, natural questions | **0.89** | 0.85 | 0.71 |
| | search P50 / P95 | 101 / 124 ms | 37 / 60 ms | 205 / 236 ms |
| | recall injects something on a question with no answer | **7.5 %** | 40 % | – |
| 10,000 | top-1, all answerable | **0.76** | 0.57 | 0.49 |
| | top-1, paraphrases | **0.53** | 0.08 | 0.04 |
| | search P50 / P95 | 126 / 150 ms | 45 / 71 ms | 337 / 384 ms |
| | recall injects something on a question with no answer | **15 %** | 70 % | – |

The meaning model costs about 60 ms per search and per recall, ~450 MB on disk, and computing each memory's vector once (730 s for 3,000, 2,437 s for 10,000 on 8 CPU threads). 100,000 was not run with it: indexing would take about 8 hours.

**Omoikane 1.0.0** (2026-10-31):

| Memories | Omoikane top-1 | engram top-1 (best) | Omoikane search P50 / P95 | engram P50 / P95 |
|---|---|---|---|---|
| 3,000 | **0.58** | 0.50 | 57 / 75 ms | 209 / 233 ms |
| 10,000 | **0.57** | 0.49 | 108 / 135 ms | 341 / 396 ms |
| 100,000 | **0.57** | 0.48 | 791 / 1,047 ms | 2,262 / 2,652 ms |

At 100,000 Omoikane loads faster (125 s vs 512 s) and uses more RAM while loading (808 MB vs 348 MB). The bad parts of 1.0, which 1.2 went after: paraphrases (0.09 for Omoikane, 0.06 for engram) and recall noise on questions with no answer (40 % at 3,000, 80 % at 100,000).

## Run it

You need Python 3.9 or newer (standard library only, no `pip install`), internet access the first time, and about 1 GB free (binaries and model ~350 MB, source tarballs ~550 MB for the scale runs). Windows, Linux and macOS.

```
git clone https://github.com/marcmayol/omoikane-bench && cd omoikane-bench
python run.py --quick        # 3,000 and 10,000 memories, 2 timing rounds
python run.py                # 3,000, 10,000 and 100,000 memories, 3 timing rounds
python run.py --label laptop # how this machine is named in the results (default: the OS)
```

On an 8-thread desktop with an NVMe SSD, with 250 questions, `--quick` takes about 15 minutes and the full run about two and a half hours: at 100,000 memories loading takes ~10 minutes and each engram search ~2 s.

| Option | What it does |
|---|---|
| `--quick` | 3,000 and 10,000 memories only, 2 timing rounds |
| `--scales 3000,100000` | choose the sizes |
| `--reps N` | timing rounds over the questions |
| `--questions FILE...` | question files (default: every `questions/*.tsv` except `smoke.tsv`; if there are none, the smoke test) |
| `--work DIR` | where the databases go. **Use an SSD.** On a hard disk both systems are several times slower and the numbers measure the disk (one Windows test: Omoikane's search 210 ms on an HDD, 51 ms on an NVMe SSD) |
| `--check` | only validate the question files |
| `--report` | only rebuild `RESULTS.md` from `results/*.json` |
| `--keep` | keep the databases at the end |

It writes `results/<date>-<machine>.json` (every number, plus the rank each system gave every question) and rebuilds `RESULTS.md`.

Two variables for measuring a version before it is published: `OMOIKANE_BENCH_OMOI=<path to omoi>` uses that binary instead of the pinned Release (the results say "local build" and record its SHA-256), and `OMOIKANE_BENCH_SEMANTIC_FROM=<folder>` installs the meaning model from a folder instead of downloading it.

## What it touches

Nothing outside this folder (and `--work`, if given):

- `tools/`: the two release archives, checked against `SHA256SUMS` (Omoikane) and `checksums.txt` (engram) from the same Release, and Omoikane's embedding model (`omoi model install`, ~150 MB from Hugging Face).
- `work/`: one folder per scale, deleted at the end. Omoikane runs with `OMOIKANE_DB`, `OMOIKANE_HOME` and `OMOIKANE_MODELS` pointing there, and `OMOIKANE_AUTO_UPDATE=0`, `OMOIKANE_SYNC_AUTO=0`, `OMOIKANE_BACKUPS=0`. engram runs with `ENGRAM_DATA_DIR` there and `ENGRAM_NO_UPDATE_CHECK=1` (otherwise it calls GitHub on every command).
- `cache/`: the source tarballs of the corpus.

Nothing is installed, no agent is configured, and `~/.omoikane` and `~/.engram` are not read or written. The run records their modification times before and after and says in `RESULTS.md` that they did not change.

## Layout

```
run.py                the harness
build_corpus.py       downloads the sources and makes the notes, deterministically
corpus/notes.jsonl    the 3,000 notes (id, source, path, title, content)
corpus/SOURCES.md     every source: repository, commit, license, files, notes taken
corpus/LICENSES.txt   the license texts of the sources whose text is in notes.jsonl
questions/            INSTRUCCIONES.md for the blind writer, smoke.tsv, and the question files
results/              one JSON per run
RESULTS.md            the tables, generated
```

## The corpus

3,000 notes cut from the documentation of 15 open source projects: The Rust Book, Rust by Example, Cargo, ripgrep, fd, bat, fzf, Tokio, Poetry, pip, FastAPI, Prometheus, Vite, pnpm and Jujutsu. Licenses: MIT, Apache-2.0 and Unlicense (each source's is in `corpus/SOURCES.md`, texts in `corpus/LICENSES.txt`).

A note is 1-3 consecutive paragraphs under the same heading (median ~430 characters), with the title `<project>: <nearest heading>`, the kind of note an agent saves. Code blocks, tables and markup are removed; changelogs are left out. Each source gets an equal share of the 3,000 (small ones give all they have), chosen by the hash of the note id rather than by position. `python build_corpus.py` rebuilds it from the pinned commits and gives the same file (its SHA-256 goes into every result).

**Scale.** 10,000 and 100,000 add notes from *other* projects that no question is about: tldr pages, Deno, React, Traefik, Svelte, uv and Kubernetes (MIT, CC-BY-4.0). There are 31,435 of those real notes; to reach 100,000, 65,565 synthetic ones are added, each a real title from those projects with 2-4 sentences taken from 2-3 of their other notes (fixed seed, ids `syn-…`). They are built only from the distractor projects, so no answer gets a second copy. 100,000 is therefore two thirds filler: it tests how each system copes with size and noise, not with 100,000 real memories.

## The questions

`questions/INSTRUCCIONES.md` is the brief for the person or agent who writes them: 50 short (keywords), 80 natural, 80 paraphrases that avoid the note's words, and 40 with no answer in the corpus, in English, written seeing only the corpus and never Omoikane, engram or any result. Each one names the note that answers it. They are committed before the first run, and every result stores the repository commit and the SHA-256 of each question file, so a later edit shows.

## What is measured

All searches ask for 10 results, as agents get them. A question counts as found at rank *k* if the note that answers it is at position *k*.

**Search quality.** top-1, top-3, top-5 and MRR (over the top 10) per question type. For the questions with no answer, how often each system returns something anyway (neither has a "nothing relevant" answer in search; a lower number is not automatically better, see below).

**Latency.** Wall time of `omoi search` and `engram search`, a new process per call (that is how hooks and CLI agents call them), measured from Python with `subprocess`. The systems are interleaved question by question and the one that goes first rotates. Three calls of each are made first and discarded, so a cold disk cache is not counted. P50 and P95 over all calls. The machine (CPU, threads, RAM, OS, disk kind) is recorded.

**Omoikane's recall.** Omoikane's hook injects related memories into each message on its own; engram has nothing equivalent (its hooks remind the agent to save and load recent context, but don't inject memories per message), so this is Omoikane only and is not a comparison. Each question is sent as a message, `omoi recall` reading the hook's JSON on stdin, on a copy of the database and a new session per message. Reported: how many messages get something, how many get the right note, memories per message, and the tokens it adds, **approximated as characters / 4** of the injected text (no tokenizer; real counts depend on the model).

**Scale and loading.** All of the above at 3,000, 10,000 and 100,000 memories. Each system loads the same file with its own importer (`omoi import`, `engram import`; it is engram's export format, which Omoikane also reads), into an empty store. Wall time, peak resident memory of the import process (Windows: `PeakWorkingSetSize`; Linux/macOS: `ru_maxrss`) and size on disk.

## Being fair to engram, and what is still debatable

- **How engram is called.** engram's search is SQLite FTS5. By default every word must match, which finds nothing for most questions typed as sentences. The earlier comparisons found it does well when given keywords, so engram is run three ways and all three are reported: its default, `--match any` with the question as typed, and `--match any` with the question reduced to keywords (lowercase, stopwords and words under 4 letters removed; the list is in `run.py`). The last one is what a careful agent does and is the one to compare with. Omoikane gets the question as typed, with no help.
- **Same data, same conditions.** Both load the same notes from the same file with their own importer, same project, same timestamps, and are asked for the same 10 results. Neither is tuned on these questions.
- **Command line, not MCP.** Agents usually talk to both over MCP, where the process is already running and the model loaded. A new process per call adds start-up time to both, more to whichever does more at start-up. These numbers are the hook and CLI case.
- **Only retrieval.** engram does much more than this measures: TUI, HTTP API, cloud sync, conflict review, integrations with 14 agents. So does Omoikane (sync, spaces, review). This compares finding the right memory, speed and size.
- **Questions with no answer.** Returning something for them costs little in search (the agent reads and discards), so that row is information, not a score. It matters more for recall, where whatever is injected lands in the agent's context: there, injecting less on these is better.
- **Recall has no rival here.** Its numbers can be compared only with themselves, between versions or settings.
- **Tokens are an estimate** (characters / 4).
- **Synthetic notes at 100,000** are realistic in vocabulary but not in structure. Results there say how each system degrades with noise. A few of them (about 10 in 100,000) are changed by Omoikane's secret redaction on import and share their title with others, so they can't be mapped back; they are distractors, never answers, and the run logs them.
- **One corpus, one language.** English technical documentation is a fair middle ground (it's what both systems are mostly used with), but a different corpus (conversation-style notes, code, other languages) may give different results. Omoikane's model is multilingual and engram has no semantic search; English documentation favours neither on that count.
- **The writer of the questions** chooses what to ask. Instructions ask for a spread across sources and details from the whole note, but a different writer will give somewhat different numbers. More sets from more writers make it better.
- **The harness author maintains one of the two systems.** Review `run.py` (it is short) and send corrections.

## Licenses

The code (`run.py`, `build_corpus.py`) is MIT, see [LICENSE](LICENSE). The notes keep the license of their source: MIT, Apache-2.0 or Unlicense for `corpus/notes.jsonl` (details and texts in `corpus/SOURCES.md` and `corpus/LICENSES.txt`); MIT and CC-BY-4.0 for the distractor sources, which are downloaded but not redistributed here.
