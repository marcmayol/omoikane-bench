"""Tables for PUBLIC_BENCHMARKS.md from the JSONL that public_benchmarks.py writes.

Adds what a bare R@K hides: what a random order would score with the same number of sessions per
question (LoCoMo has only 19 to 32 sessions per conversation, so R@10 is a third of the haystack).

  python public_tables.py [--data D:/omoikane-bench-data]
"""

from __future__ import annotations

import argparse
import json
import os
import re
from math import comb
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RES = ROOT / "results" / "public"
KS = (1, 5, 10)


def rows(name: str) -> list[dict]:
    p = RES / f"{name}.jsonl"
    if not p.exists():
        return []
    return [json.loads(x) for x in p.read_text(encoding="utf-8").split("\n") if x.strip()]


def random_hit(n: int, g: int, k: int) -> float:
    if g <= 0:
        return 0.0
    k = min(k, n)
    return 1.0 - comb(n - g, k) / comb(n, k)


def pct(x):
    return "–" if x is None else f"{x:.3f}"


def mean(xs):
    xs = list(xs)
    return sum(xs) / len(xs) if xs else None


def p(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(len(xs) * q))] if xs else None


# ---------------------------------------------------------------- the same embedder for everyone

SYSTEMS = [  # (file tag, system, embedder)
    ("meaning", "Omoikane, meaning", "EmbeddingGemma 300M, its own build (768 d), retrieval prompts; + words"),
    ("mnem-gemma-prompted", "mnem", "EmbeddingGemma 300M, reference build (768 d), retrieval prompts"),
    ("mempalace-gemma-prompted", "MemPalace, raw", "EmbeddingGemma 300M, reference build (768 d), retrieval prompts"),
    ("mnem-gemma", "mnem", "EmbeddingGemma 300M, reference build (768 d), no prompt"),
    ("mempalace-gemma", "MemPalace, raw", "EmbeddingGemma 300M, reference build (768 d), no prompt"),
    ("mempalace-gemma-mempalace", "MemPalace, raw", "EmbeddingGemma 300M, MemPalace's own (ONNX q8, 384 d, similarity prompt)"),
    ("words", "Omoikane, words", "none: BM25 + model2vec"),
    ("mnem-minilm", "mnem", "all-MiniLM-L6-v2 (its default)"),
    ("mempalace-minilm", "MemPalace, raw", "all-MiniLM-L6-v2 (ChromaDB default)"),
]


def same_embedder(a) -> list[str]:
    out = ["", "## Everyone with the same embedder", "",
           "Every row run here, with the same harness, data and scoring. R@1 / R@5 / R@10.", "",
           "### LongMemEval (500)", "", "| system | embedder | n | R@1 | R@5 | R@10 | search P50 |", "|---|---|---|---|---|---|---|"]
    for tag, name, emb in SYSTEMS:
        rs = rows(f"lme-{tag}")
        if rs:
            out.append(f"| {name} | {emb} | {len(rs)} | " + " | ".join(pct(mean(r[f'hit@{k}'] for r in rs)) for k in KS)
                       + f" | {p([r['search_ms'] for r in rs], .5):.0f} ms |")
    out += ["", "By question type, R@5:", ""]
    lme = json.loads((a.data / "longmemeval" / "longmemeval_s_cleaned.json").read_text(encoding="utf-8"))
    have = [(t, n) for t, n, _ in SYSTEMS if rows(f"lme-{t}")]
    out += ["| type | n | " + " | ".join(f"{n} ({t})" for t, n in have) + " |", "|---|---|" + "---|" * len(have)]
    for qt in sorted({r["question_type"] for r in lme}):
        cells = []
        for t, _ in have:
            rs = [r for r in rows(f"lme-{t}") if r["qtype"] == qt]
            cells.append(pct(mean(r["hit@5"] for r in rs)))
        out.append(f"| {qt} | {sum(1 for r in lme if r['question_type'] == qt)} | " + " | ".join(cells) + " |")
    for unit, how in (("turn", "one memory per turn, turns folded into sessions by MAX (mnem's method)"),
                      ("session", "one memory per session (MemPalace's method)")):
        out += ["", f"### LoCoMo (1,986), {how}", "",
                "| system | embedder | n | R@1 any | R@5 any | R@10 any | R@1 frac | R@5 frac | R@10 frac |", "|---|---|---|---|---|---|---|---|---|"]
        for tag, name, emb in SYSTEMS:
            rs = rows(f"locomo-{unit}-{tag}")
            if rs:
                out.append(f"| {name} | {emb} | {len(rs)} | " + " | ".join(pct(mean(r[f'hit@{k}'] for r in rs)) for k in KS) + " | "
                           + " | ".join(pct(mean(r[f'frac@{k}'] for r in rs)) for k in KS) + " |")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, default=Path(os.environ.get("OMOIKANE_BENCH_DATA", ROOT.parent / "omoikane-bench-data")))
    a = ap.parse_args()
    out = []

    # LongMemEval
    lme = json.loads((a.data / "longmemeval" / "longmemeval_s_cleaned.json").read_text(encoding="utf-8"))
    by_q = {r["question_id"]: r for r in lme}
    rnd = {k: mean(random_hit(len(r["haystack_session_ids"]), len(set(r["answer_session_ids"]) & set(r["haystack_session_ids"])), k) for r in lme) for k in KS}
    out += ["## LongMemEval (500 questions)", "", "| Omoikane mode | n | R@1 | R@5 | R@10 | search P50 / P95 | EmbeddingGemma in the search |", "|---|---|---|---|---|---|---|"]
    for mode in ("words", "meaning"):
        rs = rows(f"lme-{mode}")
        if not rs:
            continue
        used = "–" if mode == "words" else f"{sum(1 for r in rs if r.get('meaning_used'))}/{len(rs)}"
        out.append(f"| {mode} | {len(rs)} | " + " | ".join(pct(mean(r[f'hit@{k}'] for r in rs)) for k in KS)
                   + f" | {p([r['search_ms'] for r in rs], .5):.0f} / {p([r['search_ms'] for r in rs], .95):.0f} ms | {used} |")
    out.append("| random order | 500 | " + " | ".join(pct(rnd[k]) for k in KS) + " | | |")
    out += ["", "By question type (R@1 / R@5 / R@10):", ""]
    types = sorted({r["question_type"] for r in lme})
    modes = [m for m in ("words", "meaning") if rows(f"lme-{m}")]
    out += ["| type | n | " + " | ".join(modes) + " |", "|---|---|" + "---|" * len(modes)]
    for t in types:
        cells = []
        for m in modes:
            rs = [r for r in rows(f"lme-{m}") if r["qtype"] == t]
            cells.append(" / ".join(pct(mean(r[f'hit@{k}'] for r in rs)) for k in KS))
        out.append(f"| {t} | {sum(1 for r in lme if r['question_type'] == t)} | " + " | ".join(cells) + " |")
    ab = {m: [r for r in rows(f"lme-{m}") if r["abstention"]] for m in modes}
    out += ["", "Of these, the 30 abstention questions (`_abs`, the answer is not in the haystack; the gold session is the one where it comes closest): "
            + ", ".join(f"{m} R@5 {pct(mean(r['hit@5'] for r in ab[m]))}" for m in modes) + "."]
    idx = [r["index_s"] for r in rows("lme-meaning") if r.get("index_s") is not None]
    if idx:
        out.append(f"Meaning vectors: {mean(idx):.1f} s per question on average ({sum(idx) / 3600:.1f} h for the 500), on the CPU.")

    # LoCoMo
    loc = json.loads((a.data / "locomo" / "locomo10.json").read_text(encoding="utf-8"))
    nsess = {c["sample_id"]: sum(1 for k in c["conversation"] if re.fullmatch(r"session_\d+", k)) for c in loc}

    def ev_sess(r):
        return {f"session_{m.group(1)}" for e in r["evidence"] for m in [re.match(r"^D(\d+):", e)] if m}

    out += ["", "## LoCoMo (1,986 questions, 10 conversations)", "",
            "hit = any evidence session in the top K (mnem's scoring); frac = share of the evidence sessions in the top K, 1.0 when a question has no evidence (MemPalace's scoring).", "",
            "| memory per | Omoikane mode | how a turn becomes a session | R@1 hit | R@5 hit | R@10 hit | R@1 frac | R@5 frac | R@10 frac | search P50 |",
            "|---|---|---|---|---|---|---|---|---|---|"]
    for unit in ("turn", "session"):
        for mode in ("words", "meaning"):
            rs = rows(f"locomo-{unit}-{mode}")
            if not rs:
                continue
            how = "MAX over its turns (mnem)" if unit == "turn" else "one memory per session (MemPalace)"
            out.append(f"| {unit} | {mode} ({len(rs)}) | {how} | " + " | ".join(pct(mean(r[f'hit@{k}'] for r in rs)) for k in KS) + " | "
                       + " | ".join(pct(mean(r[f'frac@{k}'] for r in rs)) for k in KS) + f" | {p([r['search_ms'] for r in rs], .5):.0f} ms |")
    base = rows("locomo-session-words") or rows("locomo-turn-words")
    if base:
        rh = {k: mean(random_hit(nsess[r["sample_id"]], len(ev_sess(r)), k) for r in base) for k in KS}
        rf = {k: mean(min(k, nsess[r["sample_id"]]) / nsess[r["sample_id"]] if ev_sess(r) else 1.0 for r in base) for k in KS}
        out.append("| | random order | | " + " | ".join(pct(rh[k]) for k in KS) + " | " + " | ".join(pct(rf[k]) for k in KS) + " | |")
    for mode in ("words", "meaning"):
        rs = rows(f"locomo-turn-{mode}")
        if rs and "turn_hit@1" in rs[0]:
            out.append(f"\nTurn level, {mode} (is an evidence turn itself in the top K turns; the strict one): "
                       + ", ".join(f"R@{k} {pct(mean(r[f'turn_hit@{k}'] for r in rs))}" for k in KS) + ".")
    out += ["", "By category (R@10 hit, turn memories, words / meaning; R@10 frac, session memories, words / meaning):", "",
            "| category | n | turn, hit | session, frac |", "|---|---|---|---|"]
    for c in range(1, 6):
        def cell(name, key):
            vals = []
            for m in ("words", "meaning"):
                rs = [r for r in rows(f"locomo-{name}-{m}") if r["category"] == c]
                vals.append(pct(mean(r[key] for r in rs)) if rs else "–")
            return " / ".join(vals)
        n = sum(1 for r in base if r["category"] == c)
        out.append(f"| {c} | {n} | {cell('turn', 'hit@10')} | {cell('session', 'frac@10')} |")
    noev = sum(1 for r in base if not ev_sess(r))
    out.append(f"\n{noev} questions have no evidence session: a miss for hit, 1.0 for frac.")
    out += same_embedder(a)
    print("\n".join(out))


if __name__ == "__main__":
    main()
