## LongMemEval (500 questions)

| Omoikane mode | n | R@1 | R@5 | R@10 | search P50 / P95 | EmbeddingGemma in the search |
|---|---|---|---|---|---|---|
| words | 500 | 0.852 | 0.958 | 0.976 | 206 / 329 ms | – |
| meaning | 500 | 0.916 | 0.984 | 0.990 | 74 / 101 ms | 500/500 |
| random order | 500 | 0.040 | 0.189 | 0.351 | | |

By question type (R@1 / R@5 / R@10):

| type | n | words | meaning |
|---|---|---|---|
| knowledge-update | 78 | 0.936 / 1.000 / 1.000 | 0.962 / 1.000 / 1.000 |
| multi-session | 133 | 0.872 / 0.970 / 0.977 | 0.932 / 0.992 / 0.992 |
| single-session-assistant | 56 | 0.911 / 0.964 / 0.964 | 0.929 / 0.946 / 0.964 |
| single-session-preference | 30 | 0.400 / 0.767 / 0.867 | 0.767 / 0.967 / 1.000 |
| single-session-user | 70 | 0.943 / 0.986 / 1.000 | 0.986 / 1.000 / 1.000 |
| temporal-reasoning | 133 | 0.812 / 0.947 / 0.977 | 0.865 / 0.977 / 0.985 |

Of these, the 30 abstention questions (`_abs`, the answer is not in the haystack; the gold session is the one where it comes closest): words R@5 0.933, meaning R@5 1.000.
Meaning vectors: 9.2 s per question on average (1.3 h for the 500), on the CPU.

## LoCoMo (1,986 questions, 10 conversations)

hit = any evidence session in the top K (mnem's scoring); frac = share of the evidence sessions in the top K, 1.0 when a question has no evidence (MemPalace's scoring).

| memory per | Omoikane mode | how a turn becomes a session | R@1 hit | R@5 hit | R@10 hit | R@1 frac | R@5 frac | R@10 frac | search P50 |
|---|---|---|---|---|---|---|---|---|---|
| turn | words (1986) | MAX over its turns (mnem) | 0.634 | 0.880 | 0.933 | 0.588 | 0.832 | 0.897 | 549 ms |
| turn | meaning (1986) | MAX over its turns (mnem) | 0.716 | 0.925 | 0.969 | 0.662 | 0.889 | 0.945 | 62 ms |
| session | words (1986) | one memory per session (MemPalace) | 0.654 | 0.890 | 0.954 | 0.605 | 0.842 | 0.917 | 204 ms |
| session | meaning (1986) | one memory per session (MemPalace) | 0.637 | 0.892 | 0.958 | 0.582 | 0.850 | 0.930 | 53 ms |
| | random order | | 0.048 | 0.224 | 0.423 | 0.039 | 0.187 | 0.372 | |

Turn level, words (is an evidence turn itself in the top K turns; the strict one): R@1 0.318, R@5 0.543, R@10 0.622.

Turn level, meaning (is an evidence turn itself in the top K turns; the strict one): R@1 0.431, R@5 0.718, R@10 0.794.

By category (R@10 hit, turn memories, words / meaning; R@10 frac, session memories, words / meaning):

| category | n | turn, hit | session, frac |
|---|---|---|---|
| 1 | 282 | 0.915 / 0.975 | 0.743 / 0.819 |
| 2 | 321 | 0.894 / 0.963 | 0.906 / 0.928 |
| 3 | 96 | 0.698 / 0.833 | 0.669 / 0.756 |
| 4 | 841 | 0.968 / 0.982 | 0.975 / 0.961 |
| 5 | 446 | 0.957 / 0.975 | 0.980 / 0.982 |

4 questions have no evidence session: a miss for hit, 1.0 for frac.

## Everyone with the same embedder

Every row run here, with the same harness, data and scoring. R@1 / R@5 / R@10.

### LongMemEval (500)

| system | embedder | n | R@1 | R@5 | R@10 | search P50 |
|---|---|---|---|---|---|---|
| Omoikane, meaning | EmbeddingGemma 300M, its own build (768 d), retrieval prompts; + words | 500 | 0.916 | 0.984 | 0.990 | 74 ms |
| mnem | EmbeddingGemma 300M, reference build (768 d), retrieval prompts | 500 | 0.896 | 0.986 | 0.994 | 113 ms |
| MemPalace, raw | EmbeddingGemma 300M, reference build (768 d), retrieval prompts | 500 | 0.896 | 0.986 | 0.994 | 795 ms |
| mnem | EmbeddingGemma 300M, reference build (768 d), no prompt | 500 | 0.836 | 0.972 | 0.986 | 113 ms |
| MemPalace, raw | EmbeddingGemma 300M, reference build (768 d), no prompt | 500 | 0.836 | 0.970 | 0.986 | 98 ms |
| MemPalace, raw | EmbeddingGemma 300M, MemPalace's own (ONNX q8, 384 d, similarity prompt) | 500 | 0.894 | 0.984 | 0.992 | 367 ms |
| Omoikane, words | none: BM25 + model2vec | 500 | 0.852 | 0.958 | 0.976 | 206 ms |
| mnem | all-MiniLM-L6-v2 (its default) | 500 | 0.806 | 0.966 | 0.982 | 400 ms |
| MemPalace, raw | all-MiniLM-L6-v2 (ChromaDB default) | 500 | 0.806 | 0.966 | 0.982 | 396 ms |

By question type, R@5:

| type | n | Omoikane, meaning (meaning) | mnem (mnem-gemma-prompted) | MemPalace, raw (mempalace-gemma-prompted) | mnem (mnem-gemma) | MemPalace, raw (mempalace-gemma) | MemPalace, raw (mempalace-gemma-mempalace) | Omoikane, words (words) | mnem (mnem-minilm) | MemPalace, raw (mempalace-minilm) |
|---|---|---|---|---|---|---|---|---|---|---|
| knowledge-update | 78 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| multi-session | 133 | 0.992 | 0.992 | 0.992 | 0.977 | 0.970 | 1.000 | 0.970 | 0.992 | 0.992 |
| single-session-assistant | 56 | 0.946 | 0.964 | 0.964 | 0.964 | 0.964 | 0.946 | 0.964 | 0.964 | 0.964 |
| single-session-preference | 30 | 0.967 | 0.967 | 0.967 | 0.967 | 0.967 | 1.000 | 0.767 | 0.967 | 0.967 |
| single-session-user | 70 | 1.000 | 0.971 | 0.971 | 0.957 | 0.957 | 0.971 | 0.986 | 0.914 | 0.914 |
| temporal-reasoning | 133 | 0.977 | 0.992 | 0.992 | 0.962 | 0.962 | 0.977 | 0.947 | 0.947 | 0.947 |

### LoCoMo (1,986), one memory per turn, turns folded into sessions by MAX (mnem's method)

| system | embedder | n | R@1 any | R@5 any | R@10 any | R@1 frac | R@5 frac | R@10 frac |
|---|---|---|---|---|---|---|---|---|
| Omoikane, meaning | EmbeddingGemma 300M, its own build (768 d), retrieval prompts; + words | 1986 | 0.716 | 0.925 | 0.969 | 0.662 | 0.889 | 0.945 |
| mnem | EmbeddingGemma 300M, reference build (768 d), retrieval prompts | 1986 | 0.673 | 0.916 | 0.965 | 0.619 | 0.878 | 0.941 |
| MemPalace, raw | EmbeddingGemma 300M, reference build (768 d), retrieval prompts | 1986 | 0.672 | 0.915 | 0.965 | 0.619 | 0.877 | 0.941 |
| mnem | EmbeddingGemma 300M, reference build (768 d), no prompt | 1986 | 0.580 | 0.863 | 0.937 | 0.536 | 0.818 | 0.904 |
| MemPalace, raw | EmbeddingGemma 300M, reference build (768 d), no prompt | 1986 | 0.580 | 0.863 | 0.937 | 0.536 | 0.818 | 0.904 |
| MemPalace, raw | EmbeddingGemma 300M, MemPalace's own (ONNX q8, 384 d, similarity prompt) | 1986 | 0.616 | 0.880 | 0.951 | 0.574 | 0.830 | 0.919 |
| Omoikane, words | none: BM25 + model2vec | 1986 | 0.634 | 0.880 | 0.933 | 0.588 | 0.832 | 0.897 |
| mnem | all-MiniLM-L6-v2 (its default) | 1986 | 0.411 | 0.726 | 0.855 | 0.378 | 0.677 | 0.818 |
| MemPalace, raw | all-MiniLM-L6-v2 (ChromaDB default) | 1986 | 0.411 | 0.726 | 0.855 | 0.378 | 0.677 | 0.818 |

### LoCoMo (1,986), one memory per session (MemPalace's method)

| system | embedder | n | R@1 any | R@5 any | R@10 any | R@1 frac | R@5 frac | R@10 frac |
|---|---|---|---|---|---|---|---|---|
| Omoikane, meaning | EmbeddingGemma 300M, its own build (768 d), retrieval prompts; + words | 1986 | 0.637 | 0.892 | 0.958 | 0.582 | 0.850 | 0.930 |
| mnem | EmbeddingGemma 300M, reference build (768 d), retrieval prompts | 1986 | 0.470 | 0.798 | 0.913 | 0.425 | 0.753 | 0.885 |
| MemPalace, raw | EmbeddingGemma 300M, reference build (768 d), retrieval prompts | 1986 | 0.470 | 0.799 | 0.913 | 0.425 | 0.754 | 0.885 |
| mnem | EmbeddingGemma 300M, reference build (768 d), no prompt | 1986 | 0.482 | 0.803 | 0.919 | 0.435 | 0.754 | 0.888 |
| MemPalace, raw | EmbeddingGemma 300M, reference build (768 d), no prompt | 1986 | 0.482 | 0.803 | 0.919 | 0.435 | 0.754 | 0.888 |
| MemPalace, raw | EmbeddingGemma 300M, MemPalace's own (ONNX q8, 384 d, similarity prompt) | 1986 | 0.452 | 0.768 | 0.904 | 0.406 | 0.721 | 0.870 |
| Omoikane, words | none: BM25 + model2vec | 1986 | 0.654 | 0.890 | 0.954 | 0.605 | 0.842 | 0.917 |
| mnem | all-MiniLM-L6-v2 (its default) | 1986 | 0.264 | 0.507 | 0.648 | 0.236 | 0.462 | 0.603 |
| MemPalace, raw | all-MiniLM-L6-v2 (ChromaDB default) | 1986 | 0.264 | 0.507 | 0.648 | 0.236 | 0.462 | 0.603 |
