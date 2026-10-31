# Who wrote `blind-1.tsv`

- **Author:** an AI agent (Claude, model `claude-opus-5-5`, run from Claude Code), not a person.
- **Date:** 2026-10-31.
- **What it saw:** only `questions/INSTRUCCIONES.md`, `corpus/notes.jsonl`, `corpus/SOURCES.md` and, for the column format, `questions/smoke.tsv`. It did not open `run.py` (it only ran `run.py --check`), `RESULTS.md`, `results/`, nor any code or documentation of Omoikane or engram, and it did not run any search engine or memory system.

## How the notes were chosen

1. Sorted the 3,000 note ids and took one of every 14 (offset 0): 215 notes, which follows the share of each source.
2. Read every picked note. When nothing concrete could be asked, or when another note answered the same thing just as well, it moved to the next id in order (id + 1, or + 2); about two dozen notes were swapped this way and a few were dropped with no swap.
3. One extra Rust Book note (taken from a second stride over that source) brought the total to 210 answerable questions. Result: one question per note, never two on the same one.

Per source: pnpm 19, Prometheus 19, Vite 19, FastAPI 18, jj 18, Poetry 18, Rust by Example 18, Tokio 18, Cargo 17, Rust Book 16, pip 12, ripgrep 8, bat 4, fd 3, fzf 3.

## Rules followed

- 50 `short`, 80 `natural`, 80 `paraphrase`, 40 `none`, in English.
- Questions ask about details anywhere in the note, not just its title.
- One best note per question: for each one, the key words of the answer were searched with plain regular expressions over `notes.jsonl` (no embeddings, no BM25) and the competing notes were read. When another note answered just as well, the question was changed or the note replaced.
- `paraphrase`: avoids the title and the note's own terms; a word-overlap check against each note was run and the ones sharing more than one meaningful word were rewritten (product and project names aside).
- `none`: 20 about the corpus projects (things their docs here do not cover) and 20 about neighbouring topics that do not appear. Each was searched with regular expressions over the corpus to confirm no note answers it.
