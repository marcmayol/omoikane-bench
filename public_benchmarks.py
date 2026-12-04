"""Omoikane on the public memory benchmarks: LongMemEval (500 questions) and LoCoMo (1,986).

Retrieval only, measured the way mnem (github.com/uranid/mnem, benchmarks/) and MemPalace publish
it, so the numbers sit next to theirs: is the gold session among the first K results?

  LongMemEval  longmemeval_s_cleaned.json (xiaowu0162/longmemeval-cleaned). A fresh memory per
               question with its ~50 haystack sessions, one memory per session, user turns only
               (cut to 16,000 characters, as mnem). Hit@K if any answer session is in the top K.
  LoCoMo       locomo10.json (snap-research/LoCoMo). A fresh memory per conversation. Two ways:
               --unit turn     one memory per turn ("speaker: text"), the ranked turns folded to
                               their session by MAX (the first turn of each session that shows up),
                               hit if any evidence session is in the top K. This is mnem's method,
                               the permissive one.
               --unit session  one memory per session ('speaker said, "text"' per line), and two
                               scores: hit (any evidence session in the top K, like mnem) and
                               MemPalace's fractional recall (share of the evidence sessions in the
                               top K; a question with no evidence counts 1.0).
               Questions with no evidence count as a miss for hit@K, as in mnem.

Omoikane is a black box: its own `omoi` binary (OMOIKANE_BENCH_OMOI or --omoi), its own importer
and its own `search`, on throwaway databases under --work. Never the user's ~/.omoikane.

  --mode words    meaning model off (OMOIKANE_SEMANTIC=0). This is what Omoikane does by itself on
                  these memories, which are all under the 1,000 at which the meaning model turns on.
  --mode meaning  meaning model on (OMOIKANE_SEMANTIC=1, EmbeddingGemma 300M, CPU), vectors computed
                  before searching (`omoi model index-semantic`) and the meaning service running.

Each memory's title is an opaque label ("s007", "t0412") so that the only text searched is the
dataset's. Results go to a JSONL, one line per question, written as it goes: a run that stops picks
up where it was. Standard library only.

  python public_benchmarks.py lme --data D:/omoikane-bench-data --mode words --limit 50
  python public_benchmarks.py locomo --unit turn --mode meaning
"""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
KS = (1, 5, 10)
LME_CHAR_CAP = 16000  # mnem's --session-char-cap
LOCOMO_TURN_CAP = 2000  # mnem's --summary-char-cap
TS = "2026-01-01 00:00:00"


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def free_ram_mb() -> int | None:
    if os.name == "nt":
        class MS(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
        m = MS()
        m.dwLength = ctypes.sizeof(MS)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
        return m.ullAvailPhys // 2**20
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemAvailable:"):
                return int(line.split()[1]) // 1024
    except OSError:
        pass
    return None


def wait_for_ram(min_mb: int):
    """Waits while the machine is short of RAM instead of pushing it over."""
    while True:
        free = free_ram_mb()
        if free is None or free >= min_mb:
            return
        log(f"  only {free} MB of RAM free (want {min_mb}); waiting 30 s")
        time.sleep(30)


# ---------------------------------------------------------------- Omoikane as a black box

class Omoi:
    def __init__(self, binary: Path, work: Path, models: Path, mode: str):
        self.bin, self.work, self.models, self.mode = binary, work, models, mode
        self.service = None
        self.home = None
        self.meaning_used = None

    def env(self, db: Path) -> dict:
        e = dict(os.environ)
        for k in list(e):
            if k.startswith("OMOIKANE_"):
                del e[k]
        e.update({
            "OMOIKANE_HOME": str(self.home),
            "OMOIKANE_DB": str(db),
            "OMOIKANE_MODELS": str(self.models),
            "OMOIKANE_NONINTERACTIVE": "1",
            "OMOIKANE_AUTO_UPDATE": "0",
            "OMOIKANE_SYNC_AUTO": "0",
            "OMOIKANE_BACKUPS": "0",
            "OMOIKANE_LANG": "en",
            "OMOIKANE_SEMANTIC": "1" if self.mode == "meaning" else "0",
        })
        return e

    def start_batch(self, name: str):
        """A home (and, with meaning, a meaning service) shared by a batch of throwaway databases."""
        self.stop_batch()
        self.home = self.work / name / "home"
        self.home.mkdir(parents=True, exist_ok=True)
        if self.mode == "meaning":
            self.service = subprocess.Popen([str(self.bin), "model", "serve-semantic"], env=self.env(self.work / name / "none.db"),
                                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            reg = self.home / "significado.json"
            for _ in range(600):
                if reg.exists():
                    return
                time.sleep(0.2)
            raise RuntimeError("the meaning service did not start")

    def stop_batch(self):
        if self.service:
            self.service.kill()
            self.service.wait()
            self.service = None

    def load(self, folder: Path, docs: list[tuple[str, str]]) -> tuple[dict, float, float | None]:
        """Imports (label, text) pairs into a new database; returns memory id -> label and timings."""
        proj = folder / "project"
        proj.mkdir(parents=True, exist_ok=True)
        db = folder / "omoikane.db"
        data = folder / "memories.json"
        doc = {
            "version": "0.2.0", "exported_at": TS,
            "sessions": [{"id": "bench", "project": "bench", "directory": str(proj), "started_at": TS}],
            "observations": [
                {"id": i + 1, "sync_id": f"obs-{i + 1:06d}", "session_id": "bench", "type": "manual",
                 "title": label, "content": text, "project": "bench", "scope": "project",
                 "created_at": TS, "updated_at": TS, "pinned": False}
                for i, (label, text) in enumerate(docs)
            ],
            "prompts": [],
        }
        data.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
        env = self.env(db)
        t0 = time.perf_counter()
        r = subprocess.run([str(self.bin), "--dir", str(proj), "import", str(data), "--force"], env=env, cwd=proj, capture_output=True)
        if r.returncode != 0:
            raise RuntimeError(f"omoi import failed: {r.stdout!r} {r.stderr!r}")
        t_import = time.perf_counter() - t0
        data.unlink()
        exp = subprocess.run([str(self.bin), "--dir", str(proj), "export", "--all"], env=env, cwd=proj, capture_output=True)
        ids = {}
        for line in exp.stdout.decode("utf-8").split("\n"):
            if not line.strip():
                continue
            m = json.loads(line)
            if m.get("type") == "memory":
                ids[m["id"]] = m["title"]
        if len(ids) != len(docs):
            log(f"  warning: {len(docs)} imported, {len(ids)} stored in {folder.name}")
        t_index = None
        if self.mode == "meaning":
            t0 = time.perf_counter()
            r = subprocess.run([str(self.bin), "--dir", str(proj), "model", "index-semantic"], env=env, cwd=proj, capture_output=True)
            if r.returncode != 0:
                raise RuntimeError(f"omoi model index-semantic failed: {r.stdout!r} {r.stderr!r}")
            t_index = time.perf_counter() - t0
        return ids, t_import, t_index

    def search(self, folder: Path, q: str, limit: int) -> tuple[list[str], float]:
        """With meaning on, a search waits 1.5 s for the meaning service and then goes on with words
        only (a busy CPU). The two leave different scores: with EmbeddingGemma a result scores its
        cosine plus a little for words (0.3 and up for anything it brings), without it a reciprocal
        rank fusion of words and the light model2vec vector (always under 0.1). So a best score under
        0.1 means the meaning model was not in it: it is asked again, up to three times, and the row
        says whether it was in the end (`meaning_used`; `None` in words mode)."""
        proj = folder / "project"
        for attempt in range(3 if self.mode == "meaning" else 1):
            t0 = time.perf_counter()
            r = subprocess.run([str(self.bin), "--dir", str(proj), "--json", "search", "--limit", str(limit), "--", q],
                               env=self.env(folder / "omoikane.db"), cwd=proj, capture_output=True)
            ms = (time.perf_counter() - t0) * 1000
            if r.returncode != 0:
                raise RuntimeError(f"omoi search failed: {r.stderr.decode('utf-8', 'replace')}")
            res = json.loads(r.stdout.decode("utf-8"))
            if self.mode != "meaning":
                self.meaning_used = None
                break
            self.meaning_used = bool(res) and max(m.get("score", 0.0) for m in res) >= 0.1
            if self.meaning_used or not res:
                break
        return [m["id"] for m in res], ms


def remove(path: Path):
    for _ in range(20):
        try:
            shutil.rmtree(path)
            return
        except FileNotFoundError:
            return
        except OSError:
            time.sleep(0.5)
    log(f"  could not delete {path}")


def done_keys(out: Path, key: str) -> set:
    if not out.exists():
        return set()
    keys = set()
    for line in out.read_text(encoding="utf-8").split("\n"):
        try:
            keys.add(json.loads(line)[key])
        except (ValueError, KeyError):
            pass
    return keys


# ---------------------------------------------------------------- LongMemEval

def lme_render(turns: list[dict]) -> str:
    s = "\n".join((t.get("content") or "").strip() for t in turns if t.get("role") == "user" and (t.get("content") or "").strip())
    return s[:LME_CHAR_CAP]


def run_lme(a, omoi: Omoi, out: Path):
    data = json.loads((a.data / "longmemeval" / "longmemeval_s_cleaned.json").read_text(encoding="utf-8"))
    if a.limit:
        data = data[: a.limit]
    done = done_keys(out, "qid")
    todo = [r for r in data if r["question_id"] not in done]
    log(f"LongMemEval, {a.mode}: {len(data)} questions, {len(done)} already done, {len(todo)} to go")
    batch = None
    with out.open("a", encoding="utf-8") as f:
        for n, rec in enumerate(todo):
            if n % a.batch == 0:
                if batch:
                    omoi.stop_batch()
                    remove(omoi.work / batch)
                batch = f"lme-{a.mode}-{n // a.batch:04d}"
                remove(omoi.work / batch)
                omoi.start_batch(batch)
            wait_for_ram(a.min_ram)
            qid = rec["question_id"]
            folder = omoi.work / batch / re.sub(r"[^A-Za-z0-9_-]", "_", qid)
            docs, label_sid = [], {}
            for sid, turns in zip(rec["haystack_session_ids"], rec["haystack_sessions"]):
                text = lme_render(turns)
                if not text:
                    continue
                label = f"s{len(docs):03d}"
                docs.append((label, text))
                label_sid[label] = sid
            ids, t_import, t_index = omoi.load(folder, docs)
            got, ms = omoi.search(folder, rec["question"], max(KS))
            ranked = [label_sid[ids[i]] for i in got if i in ids]
            gold = set(rec.get("answer_session_ids") or [])
            row = {"qid": qid, "qtype": rec.get("question_type"), "abstention": qid.endswith("_abs"),
                   "n_sessions": len(docs), "gold": sorted(gold), "ranked": ranked[: max(KS)],
                   **{f"hit@{k}": any(s in gold for s in ranked[:k]) for k in KS},
                   "search_ms": round(ms, 1), "meaning_used": omoi.meaning_used, "import_s": round(t_import, 2),
                   "index_s": round(t_index, 2) if t_index is not None else None}
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
            f.flush()
            if (len(done) + n + 1) % 10 == 0:
                log(f"  {len(done) + n + 1}/{len(data)}  last: {qid} hit@5={row['hit@5']} search {ms:.0f} ms"
                    + (f" index {t_index:.1f} s" if t_index else "") + f"  free RAM {free_ram_mb()} MB")
    omoi.stop_batch()
    if batch:
        remove(omoi.work / batch)


# ---------------------------------------------------------------- LoCoMo

def locomo_sessions(conv: dict):
    i = 1
    while f"session_{i}" in conv:
        yield f"session_{i}", conv[f"session_{i}"] or []
        i += 1


def session_of(dia_id: str) -> str | None:
    m = re.match(r"^D(\d+):", dia_id or "")
    return f"session_{m.group(1)}" if m else None


def run_locomo(a, omoi: Omoi, out: Path):
    data = json.loads((a.data / "locomo" / "locomo10.json").read_text(encoding="utf-8"))
    if a.limit:
        data = data[: a.limit]
    done = done_keys(out, "sample_id")
    log(f"LoCoMo, unit {a.unit}, {a.mode}: {len(data)} conversations, {len(done)} already done")
    # Turns: ask for many so that ten different sessions come out of them (mnem asks for 500 turns).
    limit = a.turn_pool if a.unit == "turn" else max(KS)
    with out.open("a", encoding="utf-8") as f:
        for ci, rec in enumerate(data):
            sample_id = rec.get("sample_id", f"conv_{ci}")
            if sample_id in done:
                continue
            wait_for_ram(a.min_ram)
            batch = f"locomo-{a.unit}-{a.mode}-{sample_id}"
            remove(omoi.work / batch)
            omoi.start_batch(batch)
            folder = omoi.work / batch / "db"
            docs, label_to = [], {}
            for skey, turns in locomo_sessions(rec["conversation"]):
                if a.unit == "turn":
                    for t in turns:
                        text = f"{t.get('speaker', '?')}: {(t.get('text') or '').strip()}"[:LOCOMO_TURN_CAP]
                        label = f"t{len(docs):04d}"
                        docs.append((label, text))
                        label_to[label] = (t.get("dia_id"), skey)
                else:
                    text = "\n".join(f'{t.get("speaker", "?")} said, "{t.get("text", "")}"' for t in turns)
                    if text:
                        label = f"s{len(docs):03d}"
                        docs.append((label, text))
                        label_to[label] = (None, skey)
            ids, t_import, t_index = omoi.load(folder, docs)
            log(f"  {sample_id}: {len(docs)} memories, import {t_import:.1f} s" + (f", vectors {t_index:.0f} s" if t_index else ""))
            rows = []
            for qi, q in enumerate(rec.get("qa") or []):
                got, ms = omoi.search(folder, q.get("question") or "", limit)
                hits = [label_to[ids[i]] for i in got if i in ids]
                sessions = list(dict.fromkeys(s for _, s in hits))  # MAX per session = first appearance
                dias = [d for d, _ in hits if d]
                evidence = [e for e in (q.get("evidence") or []) if isinstance(e, str)]
                ev_sess = {session_of(e) for e in evidence if session_of(e)}
                row = {"sample_id": sample_id, "q": qi, "category": q.get("category"),
                       "evidence": evidence, "ranked_sessions": sessions[: max(KS)], "search_ms": round(ms, 1), "meaning_used": omoi.meaning_used,
                       **{f"hit@{k}": bool(ev_sess) and any(s in ev_sess for s in sessions[:k]) for k in KS},
                       **{f"frac@{k}": (sum(1 for s in ev_sess if s in sessions[:k]) / len(ev_sess)) if ev_sess else 1.0 for k in KS}}
                if a.unit == "turn":
                    ev = set(evidence)
                    row.update({f"turn_hit@{k}": bool(ev) and any(d in ev for d in dias[:k]) for k in KS})
                rows.append(row)
            for row in rows:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
            f.flush()
            omoi.stop_batch()
            remove(omoi.work / batch)
            n = len(rows)
            log(f"  {sample_id}: {n} questions, hit@5 {sum(r['hit@5'] for r in rows) / max(n, 1):.3f}, free RAM {free_ram_mb()} MB")


# ---------------------------------------------------------------- summary

LOCOMO_CATS = {1: "multi-hop", 2: "temporal", 3: "open-domain", 4: "single-hop", 5: "adversarial"}


def summarize(out: Path) -> dict:
    rows = [json.loads(x) for x in out.read_text(encoding="utf-8").split("\n") if x.strip()]
    def agg(rs, key):
        return round(sum(1.0 if r[key] is True else (r[key] or 0.0) for r in rs) / len(rs), 4) if rs else None
    keys = [k for k in rows[0] if re.match(r"^(hit|frac|turn_hit)@\d+$", k)] if rows else []
    s = {"n": len(rows), "overall": {k: agg(rows, k) for k in keys}}
    group = "qtype" if rows and "qtype" in rows[0] else "category"
    s["by_" + group] = {}
    for g in sorted({str(r[group]) for r in rows}):
        rs = [r for r in rows if str(r[group]) == g]
        s["by_" + group][g] = {"n": len(rs), **{k: agg(rs, k) for k in keys}}
    ms = sorted(r["search_ms"] for r in rows)
    s["search_ms_p50"] = ms[len(ms) // 2] if ms else None
    s["search_ms_p95"] = ms[int(len(ms) * 0.95)] if ms else None
    s["meaning_used"] = sum(1 for r in rows if r.get("meaning_used"))
    idx = [r["index_s"] for r in rows if r.get("index_s") is not None]
    if idx:
        s["index_s_total"] = round(sum(idx), 1)
    return s


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("bench", choices=["lme", "locomo"])
    ap.add_argument("--data", type=Path, default=Path(os.environ.get("OMOIKANE_BENCH_DATA", ROOT.parent / "omoikane-bench-data")))
    ap.add_argument("--omoi", type=Path, default=os.environ.get("OMOIKANE_BENCH_OMOI"))
    ap.add_argument("--models", type=Path, default=None, help="Omoikane's models folder (default: <data>/models)")
    ap.add_argument("--work", type=Path, default=None, help="where the throwaway databases go (default: <data>/work)")
    ap.add_argument("--mode", choices=["words", "meaning"], default="words")
    ap.add_argument("--unit", choices=["turn", "session"], default="turn", help="LoCoMo: one memory per turn or per session")
    ap.add_argument("--turn-pool", type=int, default=200, help="LoCoMo turns: how many turns to ask for")
    ap.add_argument("--limit", type=int, default=None, help="first N questions (LongMemEval) or conversations (LoCoMo)")
    ap.add_argument("--batch", type=int, default=25, help="LongMemEval: databases per meaning service")
    ap.add_argument("--min-ram", type=int, default=3000, help="MB of free RAM to wait for before each database")
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--summary-only", action="store_true")
    a = ap.parse_args()
    if not a.omoi:
        sys.exit("say which omoi to measure: --omoi or OMOIKANE_BENCH_OMOI")
    name = f"lme-{a.mode}" if a.bench == "lme" else f"locomo-{a.unit}-{a.mode}"
    if a.limit:
        name += f"-first{a.limit}"
    out = a.out or ROOT / "results" / "public" / f"{name}.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    if not a.summary_only:
        work = a.work or a.data / "work"
        work.mkdir(parents=True, exist_ok=True)
        omoi = Omoi(a.omoi.resolve(), work.resolve(), (a.models or a.data / "models").resolve(), a.mode)
        try:
            (run_lme if a.bench == "lme" else run_locomo)(a, omoi, out)
        finally:
            omoi.stop_batch()
    s = summarize(out)
    s["omoikane"] = subprocess.run([str(a.omoi), "--version"], capture_output=True, text=True).stdout.strip() if a.omoi else None
    out.with_suffix(".summary.json").write_text(json.dumps(s, indent=2), encoding="utf-8")
    print(json.dumps({"n": s["n"], "overall": s["overall"], "p50_ms": s["search_ms_p50"]}, indent=1))


if __name__ == "__main__":
    main()
