# Omoikane on LongMemEval and LoCoMo

**Who wrote this.** The author of Omoikane built this harness and ran it. Everything needed to check it is here: the harness (`public_benchmarks.py`), the table script (`public_tables.py`), every per-question result (`results/public/*.jsonl`) and the exact datasets (hashes below).

**What it measures.** Retrieval only: is the session that holds the answer among the first K results of Omoikane's own `search`? Not whether an LLM then answers correctly. This is the number [mnem](https://github.com/uranid/mnem/tree/main/benchmarks) and [MemPalace](https://github.com/MemPalace/mempalace/tree/main/benchmarks) publish as R@5 / R@10, scored the same way, so the rows below can sit next to theirs. Where the setup is not the same, the [differences](#what-is-not-the-same) section says so.

Omoikane **1.18.0** (master, commit `7f3adbf`), built locally, used as a black box through its CLI: `omoi import` of each haystack into a new throwaway database, `omoi search --json` with the question as written. No LLM, no reranking, no query rewriting. Measured on 2026-12-03, Windows 11, Intel i7-9700K (8 threads), 64 GB RAM, NVMe.

## Results

Omoikane runs in two ways here:

- **words**: what Omoikane does by itself on memories this size. SQLite FTS5 (BM25 with coverage) fused with its light static vector (model2vec, potion-multilingual-128M). The meaning model only turns on by itself from 1,000 memories, and each haystack here is 19 to 600 memories.
- **meaning**: the same with the meaning model forced on (`OMOIKANE_SEMANTIC=1`): EmbeddingGemma 300M on the CPU, combined with words as Omoikane does from 1,000 memories. Every one of the 500 + 1,986 + 1,986 searches was checked to have actually used it (a search that waits more than 1.5 s for the model falls back to words; none counted here did).

### LongMemEval, 500 questions, R@K by session

| System | R@1 | R@5 | R@10 | Embedder |
|---|---|---|---|---|
| **Omoikane 1.18, meaning** | **0.916** | **0.984** | **0.990** | EmbeddingGemma 300M + words |
| Omoikane 1.18, words (its default at this size) | 0.852 | 0.958 | 0.976 | none (BM25 + model2vec) |
| mnem v0.1.0 (published) | – | 0.966 | 0.982 | all-MiniLM-L6-v2 |
| MemPalace, raw (published) | – | 0.966 | 0.982 | all-MiniLM-L6-v2 (ChromaDB default) |
| random order, same haystacks | 0.040 | 0.189 | 0.351 | |

By question type, R@1 / R@5 / R@10:

| type | n | words | meaning | MemPalace raw R@5 / R@10 (published) |
|---|---|---|---|---|
| knowledge-update | 78 | 0.936 / 1.000 / 1.000 | 0.962 / 1.000 / 1.000 | |
| multi-session | 133 | 0.872 / 0.970 / 0.977 | 0.932 / 0.992 / 0.992 | 0.985 / 1.000 |
| single-session-assistant | 56 | 0.911 / 0.964 / 0.964 | 0.929 / 0.946 / 0.964 | 0.929 / 0.964 |
| single-session-preference | 30 | 0.400 / 0.767 / 0.867 | 0.767 / 0.967 / 1.000 | 0.933 / 0.967 |
| single-session-user | 70 | 0.943 / 0.986 / 1.000 | 0.986 / 1.000 / 1.000 | 0.957 / 0.971 |
| temporal-reasoning | 133 | 0.812 / 0.947 / 0.977 | 0.865 / 0.977 / 0.985 | |

What this says: with the meaning model on, Omoikane finds the session about as well as the dense baselines, a little above them at R@5 (0.984 vs 0.966) and R@10 (0.990 vs 0.982), and puts it first 92 % of the time. With words only it is slightly below them (0.958 vs 0.966 at R@5), and its weak spot is preference questions ("can you recommend…"), which share few words with the session where the preference was stated: R@1 0.40 with words, 0.77 with the model.

Single-session-assistant is the same for everyone (0.946-0.964): as in mnem and MemPalace, only the user's turns are stored, so questions about what the assistant said can only be found through the user's side of the session.

### LoCoMo, 1,986 questions, R@K by session

Two ways of turning results into sessions, measured both because they give different numbers:

- **turn, MAX (mnem's method)**: one memory per turn (`speaker: text`); the ranked turns are folded into their sessions, each session at the position of its best turn; a hit if *any* evidence session is in the top K. mnem says itself that this is the more permissive scoring: a session counts as soon as any of its turns ranks.
- **session, fraction (MemPalace's method)**: one memory per session (`speaker said, "text"` per line); the score is the *share* of the evidence sessions in the top K (a question that needs three sessions and gets two scores 0.67), and a question with no evidence counts 1.0.

The `hit` columns of the session rows and the `frac` columns of the turn rows are the cross-checks: the same retrieval scored the other way.

| System | memory per | scoring | R@1 | R@5 | R@10 |
|---|---|---|---|---|---|
| **Omoikane 1.18, meaning** | turn | any, MAX (mnem) | 0.716 | **0.925** | **0.969** |
| Omoikane 1.18, words | turn | any, MAX (mnem) | 0.634 | 0.880 | 0.933 |
| mnem v0.1.0 (published) | turn | any, MAX | – | 0.726 | 0.855 |
| **Omoikane 1.18, meaning** | session | fraction (MemPalace) | 0.582 | **0.850** | **0.930** |
| Omoikane 1.18, words | session | fraction (MemPalace) | 0.605 | 0.842 | 0.917 |
| MemPalace, session, no rerank (published) | session | fraction | – | 0.508 | 0.603 |
| random order, same conversations | | any / fraction | 0.048 / 0.039 | 0.224 / 0.187 | 0.423 / 0.372 |

All the Omoikane rows, both scorings:

| memory per | mode | R@1 any | R@5 any | R@10 any | R@1 frac | R@5 frac | R@10 frac | search P50 |
|---|---|---|---|---|---|---|---|---|
| turn | words | 0.634 | 0.880 | 0.933 | 0.588 | 0.832 | 0.897 | 549 ms |
| turn | meaning | 0.716 | 0.925 | 0.969 | 0.662 | 0.889 | 0.945 | 62 ms |
| session | words | 0.654 | 0.890 | 0.954 | 0.605 | 0.842 | 0.917 | 204 ms |
| session | meaning | 0.637 | 0.892 | 0.958 | 0.582 | 0.850 | 0.930 | 53 ms |

The strict one, turn level (is an evidence *turn* itself among the first K turns, any): words R@1 0.318, R@5 0.543, R@10 0.622; meaning 0.431, 0.718, 0.794. MemPalace publishes 0.480 at R@10 for its dialog-level baseline, but as a fraction of the evidence turns, so it is not the same number.

By LoCoMo category number (R@10; turn memories scored any, session memories scored by fraction; words / meaning). The names differ between the LoCoMo paper and the harnesses (MemPalace and mnem call 1 single-hop, 2 temporal, 3 temporal-inference, 4 open-domain, 5 adversarial), so only the numbers are given:

| category | n | turn, any | session, fraction |
|---|---|---|---|
| 1 | 282 | 0.915 / 0.975 | 0.743 / 0.819 |
| 2 | 321 | 0.894 / 0.963 | 0.906 / 0.928 |
| 3 | 96 | 0.698 / 0.833 | 0.669 / 0.756 |
| 4 | 841 | 0.968 / 0.982 | 0.975 / 0.961 |
| 5 | 446 | 0.957 / 0.975 | 0.980 / 0.982 |

Read this with care:

- **LoCoMo's haystacks are small.** A conversation has 19 to 32 sessions, so the top 10 is a third to a half of all of them: a random order already gets 0.42 at R@10 (any). R@1 and R@5 say more than R@10 here.
- **The gap with mnem and MemPalace on LoCoMo is large (+0.20 to +0.33), and most of it is probably not "Omoikane is smarter".** LoCoMo questions name people, places and things that are in the evidence turn ("What did Caroline research?"), which is where words do well, and Omoikane's words-only mode alone is already at 0.880 / 0.933 (any) and 0.842 / 0.917 (fraction). The dense baselines use all-MiniLM-L6-v2, which reads at most 256 word pieces: a whole LoCoMo session is several times that, so in MemPalace's session mode most of each session is never embedded. That is a limit of the embedder they chose, not of the method, and MemPalace's own hybrid modes (keywords added, still no LLM) reach 0.889 at R@10, near Omoikane.
- **The meaning model helps on LoCoMo turns and barely on whole sessions.** Over sessions, its 2,048-token window still cuts the longest ones, and R@1 even drops a little (0.605 → 0.582, fraction).

## What is not the same

Compared with mnem's and MemPalace's published runs:

| | mnem / MemPalace | here |
|---|---|---|
| Embedder | all-MiniLM-L6-v2 for every system (mnem's "same weights" pledge) | Omoikane's own: none in words mode, EmbeddingGemma 300M (768 dims, 2,048 tokens, ~14× MiniLM's size) in meaning mode. Omoikane can't be given MiniLM, so this compares *systems*, not retrieval methods with the embedder held fixed |
| Retrieval | dense only (vector top-K) | Omoikane's search as it ships: words (FTS5) plus vector; it is hybrid by design |
| LongMemEval memory | one per session, user turns only, 16,000-char cap | the same |
| LoCoMo memory | mnem: one per turn, `speaker: text`, 2,000-char cap; MemPalace: one per session, `speaker said, "text"` | the same, both |
| Memory title | none (only text is embedded) | Omoikane needs a title, so each memory gets an opaque label (`s007`, `t0412`) that no question contains |
| Candidates for MAX | mnem asks for 500 turns | 200 turns (always enough for 10 sessions: a conversation has at most 32) |
| Questions with no evidence (LoCoMo, 4) | mnem: miss; MemPalace: 1.0 | the same, in each scoring |
| Runs | one each | one each; a fresh database per question (LongMemEval) and per conversation (LoCoMo), as theirs |
| Latency | 4 pinned cores, Linux | Windows desktop shared with other jobs; the words runs overlapped other work, so their latencies are higher than the meaning ones for that reason. Treat the milliseconds as rough |

**mem0** publishes no R@K on either dataset. Its numbers are answer accuracy after an LLM reads what it retrieved: self-reported 92.5 on LoCoMo (1,540 questions) and 94.4 on LongMemEval ("Mem0 Score", [mem0.ai/research](https://mem0.ai/research), December 2026), and 66.9 % on LoCoMo in its 2025 paper (LLM judge). Those measure retrieval plus extraction plus an LLM, so they don't go in the tables above. mnem's README compares with mem0 only on FinanceBench.

**What R@K does not prove** (mnem says the same): that an agent then answers right. Omoikane's job in an agent is to hand the right memories over; the answer is the model's.

## Cost

- Loading: `omoi import` of ~48 sessions takes 1-4 s; a LoCoMo conversation, 0.3-1 s (19-32 sessions) or a few seconds (~600 turns).
- Meaning vectors (EmbeddingGemma on the CPU, `omoi model index-semantic`): 9.2 s per LongMemEval question on average, 1.3 h for the 500.
- Search, median: 74 ms with the meaning model on LongMemEval (P95 101 ms), 53-62 ms on LoCoMo. Words-only medians (204-549 ms) were measured while other jobs shared the CPU and are not a fair figure for words mode; omoikane-bench's own `run.py` measures it properly (31-34 ms at 3,000-10,000 memories).

## Reproduce

Datasets, from their authors only (not in this repository):

| dataset | source | SHA-256 |
|---|---|---|
| `longmemeval_s_cleaned.json` | [xiaowu0162/longmemeval-cleaned](https://huggingface.co/datasets/xiaowu0162/longmemeval-cleaned), revision `98d7416c24c778c2fee6e6f3006e7a073259d48f` | `d6f21ea9d60a0d56f34a05b609c79c88a451d2ae03597821ea3d5a9678c3a442` |
| `locomo10.json` | [snap-research/locomo](https://github.com/snap-research/locomo), `data/locomo10.json` at `3eb6f2c` | `79fa87e90f04081343b8c8debecb80a9a6842b76a7aa537dc9fdf651ea698ff4` |

Put them in `<data>/longmemeval/` and `<data>/locomo/`, and Omoikane's models (`omoi model install` and `omoi model install --semantic`, or a copy of `~/.omoikane/models`) in `<data>/models/`. Then, with Python 3.9+ and nothing else:

```
python public_benchmarks.py lme --data <data> --omoi <path to omoi> --mode words --limit 20   # quick check
python public_benchmarks.py lme --data <data> --omoi <omoi> --mode words
python public_benchmarks.py lme --data <data> --omoi <omoi> --mode meaning
python public_benchmarks.py locomo --unit turn --data <data> --omoi <omoi> --mode words
python public_benchmarks.py locomo --unit session --data <data> --omoi <omoi> --mode meaning
python public_tables.py --data <data>
```

Every database is thrown away after its question (or conversation); the user's `~/.omoikane` is never opened (`OMOIKANE_HOME`, `OMOIKANE_DB` and `OMOIKANE_MODELS` point inside `<data>`). A run that stops picks up where it was, and before each database it waits if the machine has less than 3 GB of RAM free. On this machine words mode took about an hour for everything, and meaning mode about 1.5 hours for LongMemEval and under an hour for LoCoMo.
