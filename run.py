#!/usr/bin/env python3
"""Omoikane vs engram: a reproducible benchmark.

    python run.py                 # everything: 3,000, 10,000 and 100,000 memories
    python run.py --quick         # a short pass: 3,000 and 10,000, fewer timing rounds
    python run.py --report        # only rebuild RESULTS.md from results/*.json

It downloads Omoikane and engram from their GitHub Releases into tools/ (checking their SHA-256),
keeps every database and setting inside work/, and writes results/<date>-<machine>.json and
RESULTS.md. Standard library only; Windows, Linux and macOS.
"""
from __future__ import annotations

import argparse
import ctypes
import datetime as dt
import hashlib
import io
import json
import math
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path

import build_corpus

ROOT = Path(__file__).resolve().parent
TOOLS = ROOT / "tools"
WORK = ROOT / "work"
LABEL = {"Windows": "windows", "Darwin": "macos"}.get(platform.system(), platform.system().lower())
RESULTS = ROOT / "results"
QUESTIONS = ROOT / "questions"

OMOI_VERSION = "1.2.0"
ENGRAM_VERSION = "3.6.0"
OMOI_REPO = "marcmayol/omoikane"
ENGRAM_REPO = "Gentleman-Programming/engram"
PROJECT = "bench"
LIMIT = 10  # results asked of each search, as agents get them
TYPES = ["short", "natural", "paraphrase", "none"]
IS_WIN = os.name == "nt"
EXE = ".exe" if IS_WIN else ""

# engram ranks with SQLite FTS5; its default needs every word to match. The fairest way to call it
# (what a careful agent does, and what the earlier comparisons used) is --match any with the
# question reduced to keywords: no stopwords and nothing under 4 letters.
SYSTEMS = {
    "omoikane": "Omoikane (question as typed)",
    "omoikane_words": "Omoikane, words only (meaning model off, as before 1.2)",
    "engram_clean": "engram --match any, keywords",
    "engram_any": "engram --match any, as typed",
    "engram_default": "engram default, as typed",
}
STOPWORDS = set("""
a about above after again against all also am an and any are aren as at be because been before being below
between both but by can cannot could did do does doing don down during each else even ever every few for from
further get gets getting got had has have having he her here hers herself him himself his how however i if in
into is isn it its itself just let lets like make makes me more most much must my myself need needs no nor not
now of off on once one only or other ought our ours ourselves out over own really same see she should so some
such than that the their theirs them themselves then there these they this those through to too under until up
upon us use used uses using very via want was way we were what whats when where whether which while who whom
whose why will with within without would yes yet you your yours yourself yourselves
""".split())


# ---------------------------------------------------------------- utilities

def log(*a):
    print(*a, file=sys.stderr, flush=True)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def download(url: str, dest: Path):
    if dest.exists():
        return
    log(f"  downloading {url}")
    tmp = dest.with_suffix(dest.suffix + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": "omoikane-bench"})
    with urllib.request.urlopen(req, timeout=600) as r, open(tmp, "wb") as f:
        shutil.copyfileobj(r, f, 1 << 20)
    tmp.replace(dest)


def percentile(xs: list[float], p: float) -> float | None:
    """Nearest-rank percentile."""
    if not xs:
        return None
    s = sorted(xs)
    return s[max(0, math.ceil(p / 100 * len(s)) - 1)]


def dir_size(path: Path) -> int:
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file()) if path.exists() else 0


# ---------------------------------------------------------------- machine

def machine() -> dict:
    info = {
        # A label, not the hostname: results get published and a hostname says more than needed.
        "label": LABEL,
        "os": platform.platform(),
        "arch": platform.machine(),
        "python": platform.python_version(),
        "cpus": os.cpu_count(),
        "cpu": platform.processor(),
        "ram_gb": None,
    }
    try:
        if IS_WIN:
            import winreg
            k = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0")
            info["cpu"] = winreg.QueryValueEx(k, "ProcessorNameString")[0].strip()

            class MS(ctypes.Structure):
                _fields_ = [("len", ctypes.c_ulong), ("load", ctypes.c_ulong), ("total", ctypes.c_ulonglong),
                            ("avail", ctypes.c_ulonglong), ("tp", ctypes.c_ulonglong), ("ap", ctypes.c_ulonglong),
                            ("tv", ctypes.c_ulonglong), ("av", ctypes.c_ulonglong), ("ae", ctypes.c_ulonglong)]
            m = MS()
            m.len = ctypes.sizeof(MS)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
            info["ram_gb"] = round(m.total / 2**30, 1)
        elif Path("/proc/cpuinfo").exists():
            for line in open("/proc/cpuinfo"):
                if line.startswith("model name"):
                    info["cpu"] = line.split(":", 1)[1].strip()
                    break
            for line in open("/proc/meminfo"):
                if line.startswith("MemTotal"):
                    info["ram_gb"] = round(int(line.split()[1]) / 2**20, 1)
        elif sys.platform == "darwin":
            info["cpu"] = subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True).stdout.strip()
            info["ram_gb"] = round(int(subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True, text=True).stdout) / 2**30, 1)
    except Exception as e:  # machine info is nice to have, never a reason to stop
        info["note"] = f"partial machine info: {e}"
    return info


# ---------------------------------------------------------------- install

def platform_names() -> tuple[str, str]:
    m = platform.machine().lower()
    arm = m in ("arm64", "aarch64")
    if IS_WIN:
        return "omoi-x86_64-pc-windows-msvc.zip", f"engram_{ENGRAM_VERSION}_windows_{'arm64' if arm else 'amd64'}.zip"
    if sys.platform == "darwin":
        t = "aarch64" if arm else "x86_64"
        return f"omoi-{t}-apple-darwin.tar.gz", f"engram_{ENGRAM_VERSION}_darwin_{'arm64' if arm else 'amd64'}.tar.gz"
    t = "aarch64" if arm else "x86_64"
    return f"omoi-{t}-unknown-linux-gnu.tar.gz", f"engram_{ENGRAM_VERSION}_linux_{'arm64' if arm else 'amd64'}.tar.gz"


def checked_download(repo: str, tag: str, asset: str, sums_name: str, folder: Path) -> Path:
    base = f"https://github.com/{repo}/releases/download/{tag}"
    folder.mkdir(parents=True, exist_ok=True)
    sums = folder / sums_name
    download(f"{base}/{sums_name}", sums)
    want = None
    for line in sums.read_text().splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[1].lstrip("*") == asset:
            want = parts[0].lower()
    if not want:
        sys.exit(f"{asset} is not listed in {sums_name} of {repo} {tag}")
    path = folder / asset
    download(f"{base}/{asset}", path)
    got = sha256(path)
    if got != want:
        path.unlink()
        sys.exit(f"SHA-256 mismatch for {asset}: expected {want}, got {got}. Deleted; run again.")
    log(f"  {asset}: SHA-256 ok")
    return path


def extract(archive: Path, dest: Path):
    if archive.name.endswith(".zip"):
        with zipfile.ZipFile(archive) as z:
            z.extractall(dest)
    else:
        with tarfile.open(archive) as t:
            if hasattr(tarfile, "data_filter"):  # refuses links and paths outside dest
                t.extractall(dest, filter="data")
            else:
                t.extractall(dest)


def find_binary(folder: Path, name: str) -> Path:
    for p in folder.rglob(name + EXE):
        if p.is_file():
            if not IS_WIN:
                p.chmod(0o755)
            return p
    sys.exit(f"{name} not found in {folder}")


def install() -> dict:
    omoi_asset, engram_asset = platform_names()
    od = TOOLS / f"omoikane-{OMOI_VERSION}"
    ed = TOOLS / f"engram-{ENGRAM_VERSION}"
    b = checked_download(ENGRAM_REPO, f"v{ENGRAM_VERSION}", engram_asset, "checksums.txt", ed)
    if not list(ed.rglob("engram" + EXE)):
        extract(b, ed / "bin")
    engram = find_binary(ed / "bin", "engram")
    # OMOIKANE_BENCH_OMOI: a local omoi instead of the pinned Release (to measure a version before
    # publishing it). The results say so: the binary's SHA-256 and "local build" as its asset.
    local = os.environ.get("OMOIKANE_BENCH_OMOI")
    if local:
        omoi = Path(local).resolve()
        a, omoi_asset = omoi, "local build"
    else:
        a = checked_download(OMOI_REPO, f"v{OMOI_VERSION}", omoi_asset, "SHA256SUMS", od)
        if not list(od.rglob("omoi" + EXE)):
            extract(a, od / "bin")
        omoi = find_binary(od / "bin", "omoi")
    models = TOOLS / "models"
    if not (models / "actual").exists():
        log("  Omoikane's embedding model (~150 MB, once) into tools/models")
        r = subprocess.run([str(omoi), "model", "install"], env=omoi_env(WORK / "model-install"), capture_output=True, text=True)
        if r.returncode != 0:
            sys.exit(f"omoi model install failed:\n{r.stdout}\n{r.stderr}")
    # From 1.2, the meaning model (EmbeddingGemma 300M, ~450 MB once). OMOIKANE_BENCH_SEMANTIC_FROM: a
    # folder with it, instead of downloading it.
    ayuda = subprocess.run([str(omoi), "model", "install", "--help"], capture_output=True, text=True).stdout
    semantic = "--semantic" in ayuda
    if semantic and not (models / "embeddinggemma-300m").exists():
        log("  Omoikane's meaning model (~450 MB, once) into tools/models")
        cmd = [str(omoi), "model", "install", "--semantic"]
        if os.environ.get("OMOIKANE_BENCH_SEMANTIC_FROM"):
            cmd += ["--from", os.environ["OMOIKANE_BENCH_SEMANTIC_FROM"]]
        r = subprocess.run(cmd, env=omoi_env(WORK / "model-install"), capture_output=True, text=True)
        if r.returncode != 0:
            sys.exit(f"omoi model install --semantic failed:\n{r.stdout}\n{r.stderr}")
    versions = {
        "omoikane": subprocess.run([str(omoi), "--version"], capture_output=True, text=True).stdout.strip(),
        "engram": subprocess.run([str(engram), "version"], capture_output=True, text=True, env=engram_env(WORK / "version")).stdout.strip(),
        "omoikane_asset": omoi_asset, "omoikane_sha256": sha256(a),
        "engram_asset": engram_asset, "engram_sha256": sha256(b),
        "omoikane_model": (models / "actual").read_text().strip() if (models / "actual").exists() else None,
        "omoikane_semantic_model": "embeddinggemma-300m" if semantic else None,
    }
    return {"omoi": omoi, "engram": engram, "versions": versions, "semantic": semantic}


# ---------------------------------------------------------------- isolated environments

def omoi_env(scale_dir: Path, db: Path | None = None) -> dict:
    e = dict(os.environ)
    e.update({
        "OMOIKANE_DB": str(db or scale_dir / "omoikane" / "omoikane.db"),
        "OMOIKANE_HOME": str(scale_dir / "omoikane-home"),
        "OMOIKANE_MODELS": str(TOOLS / "models"),
        "OMOIKANE_AUTO_UPDATE": "0",
        "OMOIKANE_SYNC_AUTO": "0",
        "OMOIKANE_BACKUPS": "0",
        "OMOIKANE_LANG": "en",
    })
    return e


def engram_env(scale_dir: Path) -> dict:
    e = dict(os.environ)
    e.update({"ENGRAM_DATA_DIR": str(scale_dir / "engram"), "ENGRAM_NO_UPDATE_CHECK": "1", "ENGRAM_PROJECT": PROJECT})
    return e


def disk_of(path: Path) -> str:
    """Best effort: what kind of disk a folder is on (SSD/HDD), because it changes every number."""
    try:
        if IS_WIN:
            letter = str(path.resolve())[0]
            ps = (f"$n=(Get-Partition -DriveLetter {letter}).DiskNumber; "
                  "$d=Get-PhysicalDisk | Where-Object DeviceId -eq $n; \"$($d.MediaType) $($d.BusType) $($d.FriendlyName)\"")
            r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=60)
            return f"{letter}: " + (r.stdout.strip() or "unknown disk")
        if sys.platform.startswith("linux"):
            src = subprocess.run(["df", "--output=source", str(path)], capture_output=True, text=True).stdout.split()[-1]
            parent = subprocess.run(["lsblk", "-no", "pkname", src], capture_output=True, text=True).stdout.strip() or Path(src).name
            rota, *model = subprocess.run(["lsblk", "-dno", "ROTA,MODEL", f"/dev/{parent}"], capture_output=True, text=True).stdout.split()
            return f"{src} ({'HDD, rotational' if rota == '1' else 'SSD'} {' '.join(model)})".strip()
    except Exception as e:
        return f"unknown ({e})"
    return "unknown"


def git_state() -> str:
    """The commit of this repo, and whether questions/ or corpus/ had uncommitted changes."""
    try:
        head = subprocess.run(["git", "rev-parse", "--short=12", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain", "--", "questions", "corpus", "run.py", "build_corpus.py"],
                               cwd=ROOT, capture_output=True, text=True).stdout.strip()
        return head + (" (with uncommitted changes in questions/, corpus/ or the scripts)" if dirty else "")
    except OSError:
        return "unknown (no git)"


def guard_files() -> dict:
    """The user's own stores, to show at the end that the benchmark did not touch them."""
    home = Path.home()
    out = {}
    for rel in [".omoikane/omoikane.db", ".engram/engram.db"]:
        p = home / rel
        out["~/" + rel] = p.stat().st_mtime_ns if p.exists() else None
    return out


# ---------------------------------------------------------------- running and measuring processes

def run_measured(cmd: list[str], env: dict, cwd: Path, stdin: bytes | None = None) -> dict:
    """Runs a command; returns wall time, peak resident memory of that process and its output."""
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err, tempfile.TemporaryFile() as inp:
        if stdin is not None:
            inp.write(stdin)
            inp.seek(0)
        t0 = time.perf_counter()
        p = subprocess.Popen(cmd, env=env, cwd=cwd, stdin=inp, stdout=out, stderr=err)
        peak = None
        if IS_WIN:
            p.wait()
            elapsed = time.perf_counter() - t0

            class PMC(ctypes.Structure):
                _fields_ = [("cb", ctypes.c_ulong), ("PageFaultCount", ctypes.c_ulong)] + [
                    (n, ctypes.c_size_t) for n in ("PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage",
                                                   "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage", "QuotaNonPagedPoolUsage",
                                                   "PagefileUsage", "PeakPagefileUsage")]
            c = PMC()
            c.cb = ctypes.sizeof(PMC)
            if ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(int(p._handle)), ctypes.byref(c), c.cb):
                peak = c.PeakWorkingSetSize
        else:
            _, status, ru = os.wait4(p.pid, 0)
            elapsed = time.perf_counter() - t0
            p.returncode = os.waitstatus_to_exitcode(status)
            peak = ru.ru_maxrss * (1 if sys.platform == "darwin" else 1024)
        out.seek(0)
        err.seek(0)
        return {"code": p.returncode, "seconds": elapsed, "peak_rss": peak,
                "stdout": out.read().decode("utf-8", "replace"), "stderr": err.read().decode("utf-8", "replace")}


def timed(cmd: list[str], env: dict, cwd: Path, stdin: bytes | None = None) -> tuple[float, subprocess.CompletedProcess]:
    t0 = time.perf_counter()
    r = subprocess.run(cmd, env=env, cwd=cwd, input=stdin, capture_output=True)
    return (time.perf_counter() - t0) * 1000, r


# ---------------------------------------------------------------- loading

def engram_export_doc(notes: list[dict], proj: Path) -> dict:
    """One file both systems import: engram's own export format, which Omoikane's import reads too."""
    ts = "2026-01-01 00:00:00"
    return {
        "version": "0.2.0", "exported_at": ts,
        "sessions": [{"id": "bench-import", "project": PROJECT, "directory": str(proj), "started_at": ts}],
        "observations": [
            {"id": i + 1, "sync_id": f"obs-bench-{i + 1:06d}", "session_id": "bench-import", "type": "manual",
             "title": n["title"], "content": n["content"], "project": PROJECT, "scope": "project",
             "created_at": ts, "updated_at": ts, "pinned": False}
            for i, n in enumerate(notes)
        ],
        "prompts": [],
    }


def key(title: str, content: str) -> str:
    return hashlib.sha1((title.strip() + "\n" + " ".join(content.split())).encode()).hexdigest()


def load(tools: dict, notes: list[dict], sdir: Path, order: list[str]) -> dict:
    proj = sdir / "project"
    proj.mkdir(parents=True, exist_ok=True)
    data = sdir / "memories.json"
    data.write_text(json.dumps(engram_export_doc(notes, proj), ensure_ascii=False), encoding="utf-8")
    by_key = {key(n["title"], n["content"]): n["id"] for n in notes}
    # A stored memory can differ from what was imported (Omoikane redacts what looks like a secret):
    # then the title plus the start of the content identify it.
    by_title = {}
    for n in notes:
        by_title.setdefault(n["title"].strip(), []).append(n)

    def note_of(title: str, content: str):
        hit = by_key.get(key(title, content))
        if hit:
            return hit
        # Same title, and the longest run of equal words from the start of the content.
        words = content.split()
        best, best_len = None, 0
        for n in by_title.get(title.strip(), []):
            other = n["content"].split()
            k = next((i for i, (a, b) in enumerate(zip(words, other)) if a != b), min(len(words), len(other)))
            if k > best_len:
                best, best_len = n["id"], k
        if best_len >= 5:
            return best
        same = by_title.get(title.strip(), [])
        return same[0]["id"] if len(same) == 1 else None

    res = {}
    for system in order:
        if system == "omoikane":
            (sdir / "omoikane").mkdir(exist_ok=True)
            env = omoi_env(sdir)
            r = run_measured([str(tools["omoi"]), "--dir", str(proj), "import", str(data), "--force"], env, proj)
            if r["code"] != 0:
                sys.exit(f"omoi import failed:\n{r['stdout']}\n{r['stderr']}")
            exp = subprocess.run([str(tools["omoi"]), "--dir", str(proj), "export", "--all"], env=env, cwd=proj, capture_output=True)
            ids = {}
            for line in exp.stdout.decode("utf-8").splitlines():
                m = json.loads(line)
                if m.get("type") == "memory":
                    ids[m["id"]] = note_of(m["title"], m["content"])
            if tools.get("semantic"):
                # The meaning vectors: the background service does this by itself; here it is done
                # now, in one process, so searches don't run against a half-indexed database.
                t0 = time.perf_counter()
                ri = subprocess.run([str(tools["omoi"]), "--dir", str(proj), "model", "index-semantic"], env=env, cwd=proj, capture_output=True)
                if ri.returncode != 0:
                    sys.exit(f"omoi model index-semantic failed:\n{ri.stdout}\n{ri.stderr}")
                semantic_s = round(time.perf_counter() - t0, 1)
                log(f"    omoikane  meaning vectors in {semantic_s:.0f} s")
            size = dir_size(sdir / "omoikane")
        else:
            env = engram_env(sdir)
            r = run_measured([str(tools["engram"]), "import", str(data)], env, proj)
            if r["code"] != 0:
                sys.exit(f"engram import failed:\n{r['stdout']}\n{r['stderr']}")
            out = sdir / "engram-export.json"
            subprocess.run([str(tools["engram"]), "export", str(out), "--project", PROJECT], env=env, cwd=proj, capture_output=True)
            doc = json.loads(out.read_text(encoding="utf-8"))
            ids = {str(o["id"]): note_of(o["title"], o["content"]) for o in doc["observations"] if not o.get("deleted_at")}
            out.unlink()
            size = dir_size(sdir / "engram")
        mapped = sum(1 for v in ids.values() if v)
        for k, v in ids.items():
            if not v:
                log(f"    {system}: memory {k} does not match any note (changed on import)")
        res[system] = {"seconds": round(r["seconds"], 2), "peak_rss_mb": round(r["peak_rss"] / 2**20, 1) if r["peak_rss"] else None,
                       "stored": len(ids), "mapped": mapped, "disk_mb": round(size / 2**20, 1), "ids": ids}
        if system == "omoikane" and tools.get("semantic"):
            res[system]["semantic_index_seconds"] = semantic_s
        log(f"    {system:9} loaded {len(ids)} ({mapped} matched to notes) in {r['seconds']:.1f} s, peak {res[system]['peak_rss_mb']} MB")
    data.unlink()
    return res


# ---------------------------------------------------------------- queries

def clean_query(q: str) -> str:
    words = re.findall(r"[a-z0-9]+", q.lower())
    kept = [w for w in words if len(w) >= 4 and w not in STOPWORDS]
    if not kept:
        kept = [w for w in words if len(w) >= 3 and w not in STOPWORDS]
    return " ".join(dict.fromkeys(kept)) or q


ENGRAM_HIT = re.compile(r"^\[\d+\]\s+#(\d+)\s", re.M)
RECALL_ID = re.compile(r"\(id ([0-9A-Za-z]{6,})\)")


def search(system: str, q: str, tools: dict, sdir: Path) -> tuple[float, list[str]]:
    proj = sdir / "project"
    if system in ("omoikane", "omoikane_words"):
        cmd = [str(tools["omoi"]), "--dir", str(proj), "--json", "search", "--limit", str(LIMIT), "--", q]
        env = omoi_env(sdir)
        if system == "omoikane_words":
            env["OMOIKANE_SEMANTIC"] = "0"
        ms, r = timed(cmd, env, proj)
        if r.returncode != 0:
            raise RuntimeError(r.stderr.decode("utf-8", "replace"))
        return ms, [m["id"] for m in json.loads(r.stdout.decode("utf-8"))]
    query = clean_query(q) if system == "engram_clean" else q
    cmd = [str(tools["engram"]), "search", query, "--project", PROJECT, "--limit", str(LIMIT)]
    if system in ("engram_clean", "engram_any"):
        cmd += ["--match", "any"]
    ms, r = timed(cmd, engram_env(sdir), proj)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.decode("utf-8", "replace"))
    return ms, ENGRAM_HIT.findall(r.stdout.decode("utf-8", "replace"))


def recall(q: str, i: int, tools: dict, sdir: Path, db: Path, words_only: bool = False) -> tuple[float, str]:
    proj = sdir / "project"
    sesion = f"bench-{i}" + ("-words" if words_only else "")
    payload = json.dumps({"session_id": sesion, "cwd": str(proj), "prompt": q, "hook_event_name": "UserPromptSubmit"}).encode()
    env = omoi_env(sdir, db)
    if words_only:
        env["OMOIKANE_SEMANTIC"] = "0"
    ms, r = timed([str(tools["omoi"]), "recall"], env, proj, payload)
    ctx = ""
    if r.stdout.strip():
        ctx = json.loads(r.stdout.decode("utf-8"))["hookSpecificOutput"]["additionalContext"]
    return ms, ctx


# ---------------------------------------------------------------- questions

def read_questions(paths: list[Path], core_ids: set[str]) -> list[dict]:
    qs = []
    for p in paths:
        for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip() or line.startswith("#"):
                continue
            parts = line.split("\t")
            if len(parts) != 3:
                sys.exit(f"{p.name}:{n}: expected 3 tab-separated fields (type, note id or -, question)")
            t, nid, text = (x.strip() for x in parts)
            if t not in TYPES:
                sys.exit(f"{p.name}:{n}: type must be one of {TYPES}")
            if t == "none" and nid != "-" or t != "none" and nid not in core_ids:
                sys.exit(f"{p.name}:{n}: note id {nid!r} {'should be -' if t == 'none' else 'is not in corpus/notes.jsonl'}")
            qs.append({"file": p.name, "type": t, "note": None if nid == "-" else nid, "q": text})
    return qs


# ---------------------------------------------------------------- one scale

def quality(ranks: list[dict]) -> dict:
    """ranks: [{type, rank (1-based or None), returned}]"""
    out = {}
    for t in TYPES + ["all"]:
        rows = [r for r in ranks if (t == "all" and r["type"] != "none") or r["type"] == t]
        if not rows:
            continue
        n = len(rows)
        if t == "none":
            out[t] = {"n": n, "returns_something": sum(r["returned"] > 0 for r in rows) / n,
                      "mean_results": sum(r["returned"] for r in rows) / n}
        else:
            hit = lambda k: sum(1 for r in rows if r["rank"] and r["rank"] <= k) / n
            out[t] = {"n": n, "top1": hit(1), "top3": hit(3), "top5": hit(5), "top10": hit(10),
                      "mrr": sum(1 / r["rank"] for r in rows if r["rank"]) / n,
                      "returns_nothing": sum(r["returned"] == 0 for r in rows) / n}
    return out


def run_scale(n: int, tools: dict, qs: list[dict], reps: int, systems: list[str], idx: int) -> dict:
    sdir = WORK / str(n)
    if sdir.exists():
        shutil.rmtree(sdir)
    sdir.mkdir(parents=True)
    notes = build_corpus.scale_notes(n)
    syn = sum(1 for x in notes if x.get("synthetic"))
    log(f"\n== {n} memories ({len(notes) - syn} real, {syn} synthetic)")
    order = ["omoikane", "engram"] if idx % 2 == 0 else ["engram", "omoikane"]
    loaded = load(tools, notes, sdir, order)
    to_note = {"omoikane": loaded["omoikane"]["ids"], "engram": loaded["engram"]["ids"]}
    # Omoikane's meaning model lives in a service per user (here, per scale: its own OMOIKANE_HOME)
    # that keeps it loaded. It starts by itself on the first search, but that search doesn't wait for
    # it; here it is started first, as it would already be running in a working session.
    servicio = None
    if tools.get("semantic"):
        servicio = subprocess.Popen([str(tools["omoi"]), "model", "serve-semantic"], env=omoi_env(sdir),
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        registro = sdir / "omoikane-home" / "significado.json"
        for _ in range(300):
            if registro.exists():
                break
            time.sleep(0.2)
        else:
            sys.exit("the meaning service did not start")

    # Warm-up: the first calls after loading pay for a cold disk cache; not counted.
    for s in systems:
        for _ in range(3):
            search(s, "warm up the cache", tools, sdir)

    lat = {s: [] for s in systems}
    hits = {s: [] for s in systems}
    total = reps * len(qs)
    for rep in range(reps):
        for i, q in enumerate(qs):
            k = (rep * len(qs) + i) % len(systems)
            for s in systems[k:] + systems[:k]:  # interleaved, rotating who goes first
                ms, got = search(s, q["q"], tools, sdir)
                lat[s].append(ms)
                if rep == 0:
                    mapped = [to_note["omoikane" if s.startswith("omoikane") else "engram"].get(x) for x in got]
                    rank = mapped.index(q["note"]) + 1 if q["note"] in mapped else None
                    hits[s].append({"type": q["type"], "rank": rank, "returned": len(got), "q": q["q"], "top": mapped[:3]})
            done = rep * len(qs) + i + 1
            if done % 25 == 0 or done == total:
                log(f"    searches: {done}/{total}")

    # Recall on a copy: it records what it injected per session, and search should not see that.
    rdb = sdir / "recall" / "omoikane.db"
    rdb.parent.mkdir()
    for f in (sdir / "omoikane").glob("omoikane.db*"):
        shutil.copy2(f, rdb.parent / f.name)
    by_prefix = loaded["omoikane"]["ids"]

    def recall_run(words_only: bool) -> list[dict]:
        rec = []
        for i, q in enumerate(qs):
            ms, ctx = recall(q["q"], i, tools, sdir, rdb, words_only)
            ids = [next((v for k2, v in by_prefix.items() if k2.startswith(p)), None) for p in RECALL_ID.findall(ctx)]
            rec.append({"q": q["q"], "type": q["type"], "ms": round(ms, 1), "injected": len(ids), "right": q["note"] in ids if q["note"] else None,
                        "chars": len(ctx), "tokens": math.ceil(len(ctx) / 4)})
        return rec

    def recall_summary(rec: list[dict]) -> dict:
        stats = {}
        for t in TYPES + ["all"]:
            rows = [r for r in rec if t == "all" or r["type"] == t]
            if not rows:
                continue
            m = len(rows)
            inj = [r for r in rows if r["injected"]]
            stats[t] = {
                "n": m,
                "injected_something": len(inj) / m,
                "right_note_injected": (sum(1 for r in rows if r["right"]) / m) if t != "none" else None,
                "memories_per_message": sum(r["injected"] for r in rows) / m,
                "tokens_per_message": sum(r["tokens"] for r in rows) / m,
                "tokens_when_injected": (sum(r["tokens"] for r in inj) / len(inj)) if inj else 0,
                "tokens_p95": percentile([r["tokens"] for r in rows], 95),
            }
        if "all" in stats:  # "all" for recall means every message, answerable or not
            stats["all"]["right_note_injected"] = sum(1 for r in rec if r["right"]) / max(1, sum(1 for r in rec if r["type"] != "none"))
        return stats

    rec = recall_run(False)
    recall_stats = recall_summary(rec)
    extra = {}
    if tools.get("semantic"):
        rec_words = recall_run(True)
        extra = {"recall_words": recall_summary(rec_words),
                 "recall_words_latency_ms": {"p50": percentile([r["ms"] for r in rec_words], 50), "p95": percentile([r["ms"] for r in rec_words], 95)},
                 "recall_words_per_question": rec_words}
    if servicio:
        servicio.terminate()
        servicio.wait(timeout=30)

    for s in loaded.values():
        s.pop("ids")
    return {
        **extra,
        "memories": len(notes), "synthetic": syn,
        "load": loaded,
        "quality": {s: quality(hits[s]) for s in systems},
        "latency_ms": {s: {"n": len(lat[s]), "p50": percentile(lat[s], 50), "p95": percentile(lat[s], 95),
                           "mean": sum(lat[s]) / len(lat[s])} for s in systems},
        "recall": recall_stats,
        "recall_latency_ms": {"p50": percentile([r["ms"] for r in rec], 50), "p95": percentile([r["ms"] for r in rec], 95)},
        "per_question": {s: hits[s] for s in systems},
        "recall_per_question": rec,
    }


# ---------------------------------------------------------------- report

def pct(x):
    return "–" if x is None else f"{100 * x:.1f} %"


def render(results: list[dict]) -> str:
    out = ["# Results", "",
           "Generated by `python run.py` from the files in `results/`, newest first. What each number means and where",
           "it is unfair to one side is in the [README](README.md#what-is-measured).", ""]
    for r in results:
        m = r["machine"]
        out += [f"## {r['date']} · {m.get('label') or m.get('hostname')}", ""]
        if r.get("smoke_only"):
            out += ["> **Smoke test only.** These numbers come from `questions/smoke.tsv`, 10 questions written by the",
                    "> person who built the harness to check that it works. They are not the benchmark and say nothing",
                    "> about either system. The real questions are written blind (see `questions/INSTRUCCIONES.md`).", ""]
        out += [f"- Machine: {m['cpu']}, {m['cpus']} threads, {m['ram_gb']} GB RAM, {m['os']}; databases on {m.get('work_disk', '?')}",
                f"- Omoikane: `{r['versions']['omoikane']}` ({r['versions']['omoikane_asset']}, model `{r['versions']['omoikane_model']}`"
                + (f", meaning model `{r['versions']['omoikane_semantic_model']}`" if r['versions'].get('omoikane_semantic_model') else "") + ")",
                f"- engram: `{r['versions']['engram']}` ({r['versions']['engram_asset']})",
                f"- Questions: {', '.join(f'{k} {v}' for k, v in r['question_counts'].items())} "
                f"(files: {', '.join(r['question_files'])}); corpus `notes.jsonl` sha256 `{r['corpus_sha256'][:12]}`",
                f"- Options: {r['options']}; benchmark commit {r.get('git', '?')}; took {r.get('seconds', '?')} s", ""]
        for sc in r["scales"]:
            systems = list(sc["quality"])
            out += [f"### {sc['memories']:,} memories" + (f" ({sc['synthetic']:,} synthetic)" if sc["synthetic"] else ""), ""]
            out += ["Search quality (right note within the first k results; MRR over the top 10):", "",
                    "| Questions | " + " | ".join(SYSTEMS[s] for s in systems) + " |",
                    "|---|" + "---|" * len(systems)]
            for t in ["all"] + TYPES:
                if t not in sc["quality"][systems[0]]:
                    continue
                if t == "none":
                    cells = [pct(sc["quality"][s][t]["returns_something"]) for s in systems]
                else:
                    cells = [f"{pct(q['top1'])} / {pct(q['top3'])} / {pct(q['top5'])} · {q['mrr']:.3f}"
                             for q in (sc["quality"][s][t] for s in systems)]
                label = "all answerable" if t == "all" else t
                what = "returns anything at all" if t == "none" else "top-1 / top-3 / top-5 · MRR"
                out.append(f"| {label} ({sc['quality'][systems[0]][t]['n']}): {what} | " + " | ".join(cells) + " |")
            out += ["", "Search latency, a new process per call, interleaved:", "",
                    "| | " + " | ".join(SYSTEMS[s] for s in systems) + " |", "|---|" + "---|" * len(systems),
                    "| P50 | " + " | ".join(f"{sc['latency_ms'][s]['p50']:.0f} ms" for s in systems) + " |",
                    "| P95 | " + " | ".join(f"{sc['latency_ms'][s]['p95']:.0f} ms" for s in systems) + " |",
                    "| calls | " + " | ".join(str(sc['latency_ms'][s]['n']) for s in systems) + " |", ""]
            lo = sc["load"]
            out += ["Loading (each system's own importer, from the same file):", "",
                    "| | Omoikane | engram |", "|---|---|---|",
                    f"| time | {lo['omoikane']['seconds']} s | {lo['engram']['seconds']} s |",
                    f"| peak RAM of the import process | {lo['omoikane']['peak_rss_mb']} MB | {lo['engram']['peak_rss_mb']} MB |",
                    f"| on disk | {lo['omoikane']['disk_mb']} MB | {lo['engram']['disk_mb']} MB |",
                    f"| memories stored | {lo['omoikane']['stored']:,} | {lo['engram']['stored']:,} |"]
            if "semantic_index_seconds" in lo["omoikane"]:
                out.append(f"| meaning vectors (EmbeddingGemma, CPU) | {lo['omoikane']['semantic_index_seconds']} s | – |")
            out.append("")
            rc = sc["recall"]
            out += ["Omoikane's automatic recall (one message per question, `omoi recall` as the hook calls it; engram has no",
                    "equivalent). Tokens are approximated as characters / 4:", "",
                    "| Messages | something injected | right note injected | memories per message | tokens per message | tokens when injected |",
                    "|---|---|---|---|---|---|"]
            for t in TYPES + ["all"]:
                if t in rc:
                    x = rc[t]
                    label = "every message" if t == "all" else t
                    out.append(f"| {label} ({x['n']}) | {pct(x['injected_something'])} | {pct(x['right_note_injected'])} | "
                               f"{x['memories_per_message']:.2f} | {x['tokens_per_message']:.0f} | {x['tokens_when_injected']:.0f} |")
            rl = sc["recall_latency_ms"]
            out += ["", "(In «every message», the right note is counted over the answerable ones.)",
                    "", f"Recall latency: P50 {rl['p50']:.0f} ms, P95 {rl['p95']:.0f} ms.", ""]
            if "recall_words" in sc:
                rw, rwl = sc["recall_words"], sc["recall_words_latency_ms"]
                out += ["The same recall with the meaning model off (`OMOIKANE_SEMANTIC=0`, as before 1.2):", "",
                        "| Messages | something injected | right note injected | memories per message | tokens per message |",
                        "|---|---|---|---|---|"]
                for t in TYPES + ["all"]:
                    if t in rw:
                        x = rw[t]
                        label = "every message" if t == "all" else t
                        out.append(f"| {label} ({x['n']}) | {pct(x['injected_something'])} | {pct(x['right_note_injected'])} | "
                                   f"{x['memories_per_message']:.2f} | {x['tokens_per_message']:.0f} |")
                out += ["", f"Recall latency, meaning model off: P50 {rwl['p50']:.0f} ms, P95 {rwl['p95']:.0f} ms.", ""]
        if r.get("untouched", "").startswith("NO"):
            out += [f"The user's own stores changed during the run: {r['untouched']}. The benchmark points both systems at its own "
                    "folder (`OMOIKANE_DB`, `OMOIKANE_HOME`, `ENGRAM_DATA_DIR`), so this comes from something else writing to them at "
                    "the same time, such as an agent session with Omoikane open. Run with no agent open to get a clean check.", ""]
        elif r.get("untouched"):
            out += [f"The user's own stores were not touched: {r['untouched']}.", ""]
    return "\n".join(out) + "\n"


def write_report():
    files = sorted(RESULTS.glob("*.json"), reverse=True)
    results = [json.loads(f.read_text(encoding="utf-8")) for f in files]
    (ROOT / "RESULTS.md").write_text(render(results), encoding="utf-8", newline="\n")
    log(f"RESULTS.md from {len(files)} result file(s)")


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--label", help="a name for this machine in the results (default: the OS, e.g. windows or linux)")
    ap.add_argument("--quick", action="store_true", help="3,000 and 10,000 memories only, 2 timing rounds")
    ap.add_argument("--scales", help="comma-separated memory counts (default 3000,10000,100000)")
    ap.add_argument("--reps", type=int, help="timing rounds over the questions (default 3; quick 2)")
    ap.add_argument("--questions", nargs="*", type=Path, help="question files (default: questions/*.tsv except smoke.tsv)")
    ap.add_argument("--report", action="store_true", help="only rebuild RESULTS.md")
    ap.add_argument("--check", action="store_true", help="only check the question files (format and note ids)")
    ap.add_argument("--keep", action="store_true", help="keep the work folder (the databases) at the end")
    ap.add_argument("--work", type=Path, help="where the databases go (default: work/ here). Put it on an SSD: on a hard disk "
                    "both systems are several times slower and the numbers measure the disk")
    a = ap.parse_args()
    global WORK, LABEL
    if a.label:
        LABEL = a.label
    if a.work:
        WORK = a.work.resolve() / "omoikane-bench-work"
    if a.report:
        return write_report()

    scales = [int(x) for x in a.scales.split(",")] if a.scales else ([3000, 10000] if a.quick else [3000, 10000, 100000])
    reps = a.reps or (2 if a.quick else 3)
    if not build_corpus.CORE_OUT.exists():
        build_corpus.build_core()
    core = build_corpus.read_jsonl(build_corpus.CORE_OUT)
    paths = a.questions or sorted(p for p in QUESTIONS.glob("*.tsv") if p.name != "smoke.tsv")
    qs = read_questions(paths, {n["id"] for n in core})
    if a.check:
        counts = {t: sum(1 for q in qs if q["type"] == t) for t in TYPES}
        return log(f"{len(qs)} questions ok in {', '.join(p.name for p in paths) or 'no files'}: {counts}")
    smoke_only = not qs or all(p.name == "smoke.tsv" for p in paths)
    if not qs:
        log("No questions yet besides questions/smoke.tsv: running the smoke test (not a benchmark).")
        paths = [QUESTIONS / "smoke.tsv"]
        qs = read_questions(paths, {n["id"] for n in core})

    WORK.mkdir(parents=True, exist_ok=True)
    disk = disk_of(WORK)
    log(f"== work folder {WORK} on {disk}")
    if "hdd" in disk.lower() or "rotational" in disk.lower():
        log("   WARNING: a hard disk. Latency and load times will mostly measure the disk (see --work).")
    before = guard_files()
    log("== installing (tools/)")
    tools = install()
    log(f"  {tools['versions']['omoikane']} · {tools['versions']['engram']}")
    systems = [s for s in SYSTEMS if s != "omoikane_words" or tools.get("semantic")]
    started = dt.datetime.now()
    scales_out = [run_scale(n, tools, qs, reps, systems, i) for i, n in enumerate(scales)]
    after = guard_files()
    untouched = all(before[k] == after[k] for k in before)
    counts = {t: sum(1 for q in qs if q["type"] == t) for t in TYPES}
    result = {
        "date": started.strftime("%Y-%m-%d %H:%M"),
        "machine": {**machine(), "work_disk": disk},
        "versions": tools["versions"],
        "options": f"scales {scales}, {reps} timing round(s), top {LIMIT}" + (", --quick" if a.quick else ""),
        "question_files": [p.name for p in paths],
        "question_counts": counts,
        "smoke_only": smoke_only,
        "corpus_sha256": sha256(build_corpus.CORE_OUT),
        "questions_sha256": {p.name: sha256(p) for p in paths},
        "git": git_state(),
        "scales": scales_out,
        "untouched": "yes (" + ", ".join(k for k in before) + ")" if untouched else "NO: " + json.dumps({k: (before[k], after[k]) for k in before}),
        "seconds": round((dt.datetime.now() - started).total_seconds()),
    }
    RESULTS.mkdir(exist_ok=True)
    host = re.sub(r"[^A-Za-z0-9_-]+", "-", result["machine"]["label"]).lower()
    stem = f"{started:%Y-%m-%d}-{host}{'-smoke' if smoke_only else ''}"
    out, k = RESULTS / f"{stem}.json", 2
    while out.exists():  # several runs the same day keep their own file
        out, k = RESULTS / f"{stem}-{k}.json", k + 1
    out.write_text(json.dumps(result, indent=1, ensure_ascii=False), encoding="utf-8", newline="\n")
    log(f"\n-> {out.relative_to(ROOT)}")
    write_report()
    if not a.keep:
        shutil.rmtree(WORK, ignore_errors=True)


if __name__ == "__main__":
    main()
