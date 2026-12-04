# Omoikane on LongMemEval and LoCoMo

**Who wrote this.** The author of Omoikane built this harness and ran it. Everything needed to check it is here: the harness (`public_benchmarks.py`), the table script (`public_tables.py`), every per-question result (`results/public/*.jsonl`) and the exact datasets (hashes below).

**What it measures.** Retrieval only: is the session that holds the answer among the first K results of Omoikane's own `search`? Not whether an LLM then answers correctly. This is the number [mnem](https://github.com/uranid/mnem/tree/main/benchmarks) and [MemPalace](https://github.com/MemPalace/mempalace/tree/main/benchmarks) publish as R@5 / R@10, scored the same way, so the rows below can sit next to theirs. Where the setup is not the same, the [differences](#what-is-not-the-same) section says so.

Omoikane **1.18.0** (master, commit `7f3adbf`), built locally, used as a black box through its CLI: `omoi import` of each haystack into a new throwaway database, `omoi search --json` with the question as written. No LLM, no reranking, no query rewriting. Measured on 2026-12-03, Windows 11, Intel i7-9700K (8 threads), 64 GB RAM, NVMe. Omoikane **1.19.0** returns the same top 10 on every question checked (the first 50 of LongMemEval in words mode, the first 20 in meaning mode), so these rows stand for 1.19 too.

**Same embedder for everyone.** The first tables below put Omoikane next to the numbers mnem and MemPalace publish with all-MiniLM-L6-v2, a model about 14 times smaller than the one Omoikane uses. That compares more than the systems. So mnem and MemPalace were also installed on the same PC and run under this harness, first with their own MiniLM (their published numbers come out, list for list) and then with EmbeddingGemma 300M, Omoikane's model: [the same embedder for everyone](#the-same-embedder-for-everyone).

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
| MemPalace, session, no rerank (published) | session | fraction | – | – | 0.603 |
| random order, same conversations | | any / fraction | 0.048 / 0.039 | 0.224 / 0.187 | 0.423 / 0.372 |

All the Omoikane rows, both scorings:

| memory per | mode | R@1 any | R@5 any | R@10 any | R@1 frac | R@5 frac | R@10 frac | search P50 |
|---|---|---|---|---|---|---|---|---|
| turn | words | 0.634 | 0.880 | 0.933 | 0.588 | 0.832 | 0.897 | 549 ms |
| turn | meaning | 0.716 | 0.925 | 0.969 | 0.662 | 0.889 | 0.945 | 62 ms |
| session | words | 0.654 | 0.890 | 0.954 | 0.605 | 0.842 | 0.917 | 204 ms |
| session | meaning | 0.637 | 0.892 | 0.958 | 0.582 | 0.850 | 0.930 | 53 ms |

An earlier version of this table, and mnem's own comparison table, gave MemPalace 0.508 at R@5. That figure is MemPalace's session baseline scored *any* (is one evidence session in the top 5), not by fraction: run here, MemPalace with MiniLM gives 0.507 any and 0.462 fraction at R@5, and 0.603 fraction at R@10, its published number. MemPalace publishes only the R@10.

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
- **The gap with mnem and MemPalace on LoCoMo is large (+0.20 to +0.33), and most of it is probably not "Omoikane is smarter".** LoCoMo questions name people, places and things that are in the evidence turn ("What did Caroline research?"), which is where words do well, and Omoikane's words-only mode alone is already at 0.880 / 0.933 (any) and 0.842 / 0.917 (fraction). The dense baselines use all-MiniLM-L6-v2, which reads at most 256 word pieces: a whole LoCoMo session is several times that, so in MemPalace's session mode most of each session is never embedded. That is a limit of the embedder they chose, not of the method, and MemPalace's own hybrid modes (keywords added, still no LLM) reach 0.889 at R@10, near Omoikane. The next section measures this: with EmbeddingGemma the gap shrinks to a few points on turns and stays at 0.10-0.16 (R@1, R@5) on whole sessions.
- **The meaning model helps on LoCoMo turns and barely on whole sessions.** Over sessions, its 2,048-token window still cuts the longest ones, and R@1 even drops a little (0.605 → 0.582, fraction).

## The same embedder for everyone

Here mnem and MemPalace were installed on this PC and run under the same harness as Omoikane, on the same haystacks, with the same questions and the same scoring. Measured on 2026-12-04.

- **mnem 0.1.7**, the Windows build from its GitHub release, run the way its own benchmark adapters run it: `mnem http --in-memory` with `MNEM_BENCH=1`, one label per haystack, `POST /v1/nodes/bulk` with the text as the node summary, `POST /v1/retrieve` with the question, limit 500 and `vector_cap` 10,000.
- **MemPalace 3.12.0** from PyPI (ChromaDB 1.5.9), run the way its "raw" benchmark mode runs it (`longmemeval_bench.py`, `locomo_bench.py`): a fresh ChromaDB collection per haystack, `add`, then `query` with the question ([`mempalace_worker.py`](mempalace_worker.py)). Its 96.6 % and 60.3 % come from this mode. Its shipping search is hybrid (BM25 plus vectors) and its benchmark has hybrid modes too; those were not run here.

### First: do their published numbers come out here?

Yes, with their default all-MiniLM-L6-v2, down to the lists:

| | published | here |
|---|---|---|
| LongMemEval, mnem | R@5 0.966, R@10 0.982 | 0.966 / 0.982 (R@1 0.806); the top 5 of all 500 questions is the same as in mnem's per-question file |
| LongMemEval, MemPalace raw | R@5 0.966, R@10 0.982 | 0.966 / 0.982; the top 10 of all 500 is the same as in MemPalace's per-question file |
| LoCoMo, mnem (turns, MAX, any) | R@5 0.727, R@10 0.857 (1,977 questions) | 0.726 / 0.855 (1,986). mnem's file has 3 questions fewer in each of conv-26, conv-49 and conv-50 (probably another revision of `locomo10.json`); on the other 7 conversations, 1,386 of 1,387 top-5 lists are the same |
| LoCoMo, MemPalace (sessions, fraction) | R@10 0.603 | 0.603; the top 10 of all 1,986 questions is the same as in MemPalace's file |

mnem and MemPalace raw return the same ranking as each other on every question with MiniLM, and on almost every one with EmbeddingGemma: the same top 10 on 489 to 494 of the 500 LongMemEval questions and on 1,884 to 1,986 of the 1,986 LoCoMo ones, the rest swapping near-ties, so every R@K is within 0.002. Both are a plain cosine top K over the same vectors, so with the same embedder they are, for this measure, the same system. The tables show both where both were run.

### Then: EmbeddingGemma for them too

EmbeddingGemma 300M was given to mnem and MemPalace in three ways:

| | how | prompts |
|---|---|---|
| reference, prompts | `google/embeddinggemma-300m` with sentence-transformers, float32 on the GPU, cut at 2,048 tokens like Omoikane's, behind an OpenAI-compatible `/v1/embeddings` ([`embedding_server.py`](embedding_server.py)). mnem reaches it through its `openai` provider, MemPalace through its own OpenAI-compatible embedding function | the harness puts EmbeddingGemma's retrieval prompts, the ones Omoikane uses, in the text itself (`title: none \| text: ` before each stored text, `task: search result \| query: ` before each question), so they embed what Omoikane's model embeds |
| reference, no prompt | the same | none: what a user who points either tool at an EmbeddingGemma endpoint gets |
| MemPalace's own | MemPalace's built-in `embedding_model: embeddinggemma` (ONNX, int8, cut to 384 dims), on the GPU with its `[dml]` extra | its own (`task: sentence similarity \| query: ` on both sides) |

Omoikane's row is its own build of the same weights (768 dims, 2,048 tokens, the retrieval prompts) combined with its words lane, as it ships. Omoikane has no vector-only switch, so its row is the system against their systems, with the model now held fixed.

The first plan was Ollama's `embeddinggemma`. It works (on 325 LongMemEval questions it gives the same R@5 as the reference build, with small reorderings lower down), but here it was slow and stopped twice under four clients, so the reference build ran everything. Two things found on the way are in [notes](#notes-from-installing-them).

#### LongMemEval, 500 questions

| system | embedder | R@1 | R@5 | R@10 |
|---|---|---|---|---|
| **Omoikane 1.18, meaning** | EmbeddingGemma, its own build, retrieval prompts; + words | **0.916** | 0.984 | 0.990 |
| MemPalace raw | EmbeddingGemma, reference, retrieval prompts | 0.896 | **0.986** | **0.994** |
| mnem | EmbeddingGemma, reference, retrieval prompts | 0.896 | **0.986** | **0.994** |
| MemPalace raw | EmbeddingGemma, MemPalace's own | 0.894 | 0.984 | 0.992 |
| MemPalace raw | EmbeddingGemma, reference, no prompt | 0.836 | 0.970 | 0.986 |
| mnem | EmbeddingGemma, reference, no prompt | 0.836 | 0.972 | 0.986 |
| Omoikane 1.18, words | none (BM25 + model2vec) | 0.852 | 0.958 | 0.976 |
| mnem / MemPalace raw | all-MiniLM-L6-v2 (their default) | 0.806 | 0.966 | 0.982 |

With the same model, LongMemEval is a tie: Omoikane puts the right session first more often (+0.020 at R@1, 10 questions), and mnem and MemPalace have it in the top 5 and top 10 one and two questions more often. The prompts matter more than the system: without them EmbeddingGemma barely beats MiniLM at R@5 (0.970 against 0.966).

#### LoCoMo, 1,986 questions

Turns, folded into sessions by MAX (mnem's method):

| system | embedder | R@1 any | R@5 any | R@10 any | R@1 frac | R@5 frac | R@10 frac |
|---|---|---|---|---|---|---|---|
| **Omoikane 1.18, meaning** | EmbeddingGemma, its own build, prompts; + words | **0.716** | **0.925** | **0.969** | **0.662** | **0.889** | **0.945** |
| MemPalace raw | EmbeddingGemma, reference, prompts | 0.672 | 0.915 | 0.965 | 0.619 | 0.877 | 0.941 |
| mnem | EmbeddingGemma, reference, prompts | 0.673 | 0.916 | 0.965 | 0.619 | 0.878 | 0.941 |
| MemPalace raw | EmbeddingGemma, MemPalace's own | 0.616 | 0.880 | 0.951 | 0.574 | 0.830 | 0.919 |
| MemPalace raw | EmbeddingGemma, reference, no prompt | 0.580 | 0.863 | 0.937 | 0.536 | 0.818 | 0.904 |
| mnem | EmbeddingGemma, reference, no prompt | 0.580 | 0.863 | 0.937 | 0.536 | 0.818 | 0.904 |
| Omoikane 1.18, words | none | 0.634 | 0.880 | 0.933 | 0.588 | 0.832 | 0.897 |
| mnem / MemPalace raw | all-MiniLM-L6-v2 | 0.411 | 0.726 | 0.855 | 0.378 | 0.677 | 0.818 |

One memory per session (MemPalace's method):

| system | embedder | R@1 any | R@5 any | R@10 any | R@1 frac | R@5 frac | R@10 frac |
|---|---|---|---|---|---|---|---|
| **Omoikane 1.18, meaning** | EmbeddingGemma, its own build, prompts; + words | 0.637 | **0.892** | **0.958** | 0.582 | **0.850** | **0.930** |
| MemPalace raw | EmbeddingGemma, reference, prompts | 0.470 | 0.799 | 0.913 | 0.425 | 0.754 | 0.885 |
| mnem | EmbeddingGemma, reference, prompts | 0.470 | 0.798 | 0.913 | 0.425 | 0.753 | 0.885 |
| MemPalace raw | EmbeddingGemma, reference, no prompt | 0.482 | 0.803 | 0.919 | 0.435 | 0.754 | 0.888 |
| mnem | EmbeddingGemma, reference, no prompt | 0.482 | 0.803 | 0.919 | 0.435 | 0.754 | 0.888 |
| MemPalace raw | EmbeddingGemma, MemPalace's own | 0.452 | 0.768 | 0.904 | 0.406 | 0.721 | 0.870 |
| Omoikane 1.18, words | none | **0.654** | 0.890 | 0.954 | **0.605** | 0.842 | 0.917 |
| mnem / MemPalace raw | all-MiniLM-L6-v2 | 0.264 | 0.507 | 0.648 | 0.236 | 0.462 | 0.603 |

What this says:

- **Most of the old gap was the embedder.** With MiniLM, Omoikane was 0.11 to 0.39 ahead on LoCoMo. With EmbeddingGemma and the same prompts, on turns the gap is 0.04 at R@1 and at most 0.012 at R@5 and R@10.
- **On whole sessions Omoikane is still clearly ahead** (0.850 against 0.754 at R@5, fraction), and the reason is its words lane, not the model: Omoikane with words alone (0.842) beats every vector-only row. A session is long, any embedding of it is a blur, and the names in the question are still in the text.
- **On LongMemEval it is a tie.** Its questions are paraphrased far from the session's words, and there the model does the work for everyone.
- **The retrieval prompts are worth as much as the system.** EmbeddingGemma without them loses 0.06 to 0.09 at R@1. MemPalace's built-in option, with its symmetric similarity prompt and 384 dims, sits in between. On whole sessions the prompts make no difference.

Latency is not compared here: the reference model ran on the GPU, shared by up to five runs at once, while Omoikane's runs on the CPU.

### Notes from installing them

- `cargo binstall mnem-cli` doesn't find the binary in mnem 0.1.7's Windows zip (the paths inside it use backslashes) and falls back to compiling; the release zip works when unpacked by hand.
- `mnem http` ignores the `MNEM_EMBED_*` environment variables; the embedder has to go in the repository's `.mnem/config.toml`. Without `MNEM_BENCH=1` it also ignores the per-haystack labels, so every question would search everything loaded so far.
- mnem's `ollama` provider doesn't work with Ollama 0.23: it probes the model with an empty input, Ollama answers with no vector, and mnem then skips every node without an error. Its `openai` provider with `dim_override = 768` works against the same Ollama.
- Ollama 0.23 answers a batch that holds a text longer than the model's 2,048 tokens with a 400 after several minutes, where it cuts the same text sent alone. MemPalace's OpenAI-compatible function sends batches of 64 with a 120 s timeout, so on LongMemEval it fails; the harness sends one text at a time to Ollama.

## What is not the same

Compared with mnem's and MemPalace's published runs:

| | mnem / MemPalace | here |
|---|---|---|
| Embedder | all-MiniLM-L6-v2 for every system (mnem's "same weights" pledge) | Omoikane's own: none in words mode, EmbeddingGemma 300M (768 dims, 2,048 tokens, ~14× MiniLM's size) in meaning mode. Omoikane can't be given MiniLM, so these tables compare *systems*; [the same embedder for everyone](#the-same-embedder-for-everyone) gives mnem and MemPalace EmbeddingGemma instead |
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

mnem and MemPalace (see [the same embedder for everyone](#the-same-embedder-for-everyone)): mnem's release binary, MemPalace in its own virtual environment (`uv venv` and `uv pip install mempalace==3.12.0`), and for EmbeddingGemma a second environment with `sentence-transformers` and `torch` running `embedding_server.py` (the weights, `google/embeddinggemma-300m`, need accepting Google's terms on Hugging Face). Each run writes `results/public/<dataset>-<system>-<embedder>[-prompted].jsonl`:

```
python embedding_server.py --port 11500
python public_benchmarks.py lme --data <data> --system mnem --embedder minilm --mnem <mnem.exe>
python public_benchmarks.py lme --data <data> --system mnem --embedder gemma --prompts --mnem <mnem.exe>
python public_benchmarks.py locomo --unit session --data <data> --system mempalace --embedder gemma --prompts --mempalace-python <venv>/Scripts/python.exe
python public_benchmarks.py lme --data <data> --system mempalace --embedder gemma-mempalace --mempalace-python <venv>/Scripts/python.exe
```

mnem and MemPalace each get their own home directory inside `<data>/work`, so neither reads or writes the user's configuration.

Every database is thrown away after its question (or conversation); the user's `~/.omoikane` is never opened (`OMOIKANE_HOME`, `OMOIKANE_DB` and `OMOIKANE_MODELS` point inside `<data>`). A run that stops picks up where it was, and before each database it waits if the machine has less than 3 GB of RAM free. On this machine words mode took about an hour for everything, and meaning mode about 1.5 hours for LongMemEval and under an hour for LoCoMo.
