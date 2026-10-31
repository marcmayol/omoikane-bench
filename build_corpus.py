#!/usr/bin/env python3
"""Build the benchmark corpus from public documentation, deterministically.

    python build_corpus.py              # corpus/notes.jsonl (the ~3,000 notes questions are about)
    python build_corpus.py --extra      # also cache/extra.jsonl (real docs used only as distractors),
                                        # corpus/SOURCES.md and corpus/LICENSES.txt

Every source is pinned to a commit and downloaded as a tarball from codeload.github.com into
cache/ (not committed). The same commits give the same bytes, and the chunking below has no
randomness, so the output is identical on every machine. Only the Python standard library is used.

Two disjoint groups of sources:
  core   the notes questions are written about (corpus/notes.jsonl, committed).
  extra  other projects' docs, loaded only at 10,000 and 100,000 memories as distractors.
         No question points at them, and no core project appears in them, so a bigger store
         never adds a second copy of the right answer.
Beyond the real extra notes, scale_notes() pads with synthetic notes (ids "syn-..."), each one
sentences recombined from extra notes. They are marked in the data and never hold an answer.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import random
import re
import sys
import tarfile
import urllib.request
from fnmatch import fnmatch
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / "cache"
CORE_OUT = ROOT / "corpus" / "notes.jsonl"
EXTRA_OUT = CACHE / "extra.jsonl"
CORE_SIZE = 3000

# name, project label (goes in the title), repo, commit, license, role, include globs, exclude globs
SOURCES = [
    # ---- core: questions are written about these ----
    ("rust-book", "The Rust Book", "rust-lang/book", "2771df165f092a4fbb9f46b5b2e7450f19010adb", "MIT OR Apache-2.0", "core",
     ["src/ch*.md"], []),
    ("rust-by-example", "Rust by Example", "rust-lang/rust-by-example", "dcc14f912bf8790792a2df082eddc82ab2539229", "MIT OR Apache-2.0", "core",
     ["src/**.md"], ["src/SUMMARY.md"]),
    ("cargo", "Cargo", "rust-lang/cargo", "809bcc525b6169903fc41aa861a2029ab7388381", "MIT OR Apache-2.0", "core",
     ["doc/book/src/**.md"], ["doc/book/src/SUMMARY.md"]),
    ("ripgrep", "ripgrep", "BurntSushi/ripgrep", "91f5d22ef48bde459d90a8c7dbeab416e97d0f2b", "Unlicense OR MIT", "core",
     ["README.md", "GUIDE.md", "FAQ.md"], []),
    ("fd", "fd", "sharkdp/fd", "8b14e8dc5f1bd8c2656d735e80f1e6335b335bbf", "MIT OR Apache-2.0", "core",
     ["README.md"], []),
    ("bat", "bat", "sharkdp/bat", "8f5727ea3869a71c65c0f4f4a42ed18bdb26ae7b", "MIT OR Apache-2.0", "core",
     ["README.md"], []),
    ("fzf", "fzf", "junegunn/fzf", "26ff936df038b6a62ec42cf18db27b2ea2bb8ec3", "MIT", "core",
     ["README.md", "ADVANCED.md"], []),
    ("tokio", "Tokio", "tokio-rs/website", "71cdb3858fbb943843e8cf0e8baf547fe22180f7", "MIT", "core",
     ["content/**.md"], []),
    ("poetry", "Poetry", "python-poetry/poetry", "906ba21dff6f08c0df7d381a5e7879e12f6102e0", "MIT", "core",
     ["docs/*.md"], []),
    ("pip", "pip", "pypa/pip", "ec43c48b2f2de7bfaac32bee85ee33a9e496db07", "MIT", "core",
     ["docs/html/**.md"], ["docs/html/ux-research-design/**"]),
    ("fastapi", "FastAPI", "fastapi/fastapi", "45cb2252c737906f37544f5ba6bee0295fb81468", "MIT", "core",
     ["docs/en/docs/**.md"], ["docs/en/docs/release-notes.md", "docs/en/docs/_llm-test.md", "docs/en/docs/management*.md"]),
    ("prometheus", "Prometheus", "prometheus/docs", "bf977977d5f8d90923929577842d6d0c13bb5295", "Apache-2.0", "core",
     ["docs/**.md"], []),
    ("vite", "Vite", "vitejs/vite", "90bc034a97e7eccd0f3cbc69904fffa625a4c34d", "MIT", "core",
     ["docs/guide/**.md", "docs/config/**.md"], []),
    ("pnpm", "pnpm", "pnpm/pnpm.io", "33eb5be7cdda22b7906fb0482b6968ef56dff942", "MIT", "core",
     ["docs/**.md"], []),
    ("jj", "Jujutsu (jj)", "jj-vcs/jj", "f5b5be1f408b8772d5025d25afdf5127186931c4", "Apache-2.0", "core",
     ["docs/*.md", "docs/design/*.md"], ["docs/code-of-conduct.md", "docs/governance/**"]),
    # ---- extra: real distractors for 10,000 and 100,000 memories (no questions) ----
    ("tldr", "tldr", "tldr-pages/tldr", "aa58737e8910c4c586c7c6d4fecf579e5eb9f5cb", "CC-BY-4.0", "extra",
     ["pages/*/*.md"], []),
    ("deno", "Deno", "denoland/docs", "74beb7585f7e798fe0bc8d867295bff23fc2e38e", "MIT", "extra",
     ["**.md", "**.mdx"], ["404/**", "README.md"]),
    ("react", "React", "reactjs/react.dev", "0821e7d9428a6c58c922765b891bbffba9ed6249", "CC-BY-4.0", "extra",
     ["src/content/**.md"], []),
    ("traefik", "Traefik", "traefik/traefik", "38d53dd06c53c7e9bd08e57b217e72686d823610", "MIT", "extra",
     ["docs/content/**.md"], []),
    ("svelte", "Svelte", "sveltejs/svelte", "fe21fce019e7797a9eeb5066211ff42e4e7cca8d", "MIT", "extra",
     ["documentation/docs/**.md"], []),
    ("uv", "uv", "astral-sh/uv", "564a2074b02eb9de5aaaa9491ed74357ade0332f", "MIT OR Apache-2.0", "extra",
     ["docs/**.md"], []),
    ("kubernetes", "Kubernetes", "kubernetes/website", "15f1bc1e507902614d5b66703e2aa106b1f5d8ea", "CC-BY-4.0", "extra",
     ["content/en/docs/**.md", "content/en/blog/**.md"], []),
]


# ---------------------------------------------------------------- download

def tarball(repo: str, commit: str) -> Path:
    CACHE.mkdir(exist_ok=True)
    path = CACHE / f"{repo.replace('/', '_')}-{commit[:12]}.tar.gz"
    if not path.exists():
        url = f"https://codeload.github.com/{repo}/tar.gz/{commit}"
        print(f"  downloading {url}", file=sys.stderr)
        tmp = path.with_suffix(".part")
        with urllib.request.urlopen(url, timeout=600) as r, open(tmp, "wb") as f:
            while chunk := r.read(1 << 20):
                f.write(chunk)
        tmp.replace(path)
    return path


def matches(rel: str, globs: list[str]) -> bool:
    # "**" crosses folders, "*" does not (fnmatch's "*" crosses them, so check depth for "*").
    for g in globs:
        if "**" in g:
            if fnmatch(rel, g.replace("**", "*")):
                return True
        elif fnmatch(rel, g) and rel.count("/") == g.count("/"):
            return True
    return False


def files(src) -> list[tuple[str, str]]:
    name, _, repo, commit, _, _, inc, exc = src
    out = []
    with tarfile.open(tarball(repo, commit), "r:gz") as t:
        for m in t:
            if not m.isfile() or "/" not in m.name:
                continue
            rel = m.name.split("/", 1)[1]
            # Changelogs are lists of PR titles, not notes anyone would keep.
            if re.search(r"changelog|release-notes|releases?/", rel, re.I):
                continue
            if matches(rel, inc) and not matches(rel, exc):
                data = t.extractfile(m).read().decode("utf-8", "replace")
                out.append((rel, data))
    out.sort()
    return out


# ---------------------------------------------------------------- markdown -> notes

FENCE = re.compile(r"^\s*(```|~~~)")
HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
LINK = re.compile(r"!?\[([^\]]*)\]\([^)]*\)")
REFLINK = re.compile(r"\[([^\]]+)\]\[[^\]]*\]")
REFDEF = re.compile(r"^\s*\[[^\]]+\]:\s*\S+")
TAG = re.compile(r"</?[A-Za-z][^>]*>")
GLOSSARY = re.compile(r"\{\{<\s*glossary_tooltip[^>]*?text=\"([^\"]*)\"[^>]*>\}\}")
SHORTCODE = re.compile(r"\{\{[<%].*?[%>]\}\}|\{%.*?%\}|\{\{#.*?\}\}|\{\*.*?\*\}")
ANCHOR = re.compile(r"\s*\{\s*#[^}]*\}")
SENTENCE = re.compile(r"(?<=[.!?])\s+(?=[A-Z`\"'(])")


def clean_inline(s: str) -> str:
    s = GLOSSARY.sub(r"\1", s)
    s = SHORTCODE.sub("", s)
    s = LINK.sub(r"\1", s)
    s = REFLINK.sub(r"\1", s)
    # HTML/JSX tags go, but not inside `code` (where `<name>` is a placeholder).
    s = "`".join(part if i % 2 else TAG.sub("", part) for i, part in enumerate(s.split("`")))
    s = re.sub(r"\{[a-z]+\}`", "`", s)  # MyST/Sphinx roles: {pypi}`keyring`
    s = s.replace("**", "").replace("__", "")
    s = re.sub(r"\s+", " ", s).strip()
    return s


def heading_text(s: str) -> str:
    return clean_inline(ANCHOR.sub("", s)).strip("`* ").strip()


def prose(p: str) -> bool:
    words = p.split()
    letters = sum(c.isalpha() for c in p)
    # A "word" of 100+ characters is an encoded blob (a diagram link, a key), not prose.
    return len(p) >= 80 and len(words) >= 12 and letters >= 0.6 * len(p) and max(map(len, words)) < 100


def blocks(text: str):
    """Yields (heading_path, paragraph) for every prose paragraph, skipping code, tables and markup."""
    lines = text.replace("\r\n", "\n").split("\n")
    title = None
    if lines and lines[0].strip() == "---":  # front matter
        for i in range(1, len(lines)):
            m = re.match(r"^title:\s*['\"]?(.*?)['\"]?\s*$", lines[i])
            if m:
                title = m.group(1)
            if lines[i].strip() == "---":
                lines = lines[i + 1:]
                break
    path: list[tuple[int, str]] = [(0, heading_text(title))] if title else []
    para: list[str] = []
    in_code = False

    def flush():
        if para:
            p = clean_inline(" ".join(para))
            para.clear()
            if prose(p):
                return p
        para.clear()
        return None

    for i, raw in enumerate(lines):
        line = raw.rstrip()
        if FENCE.match(line):
            in_code = not in_code
            if (p := flush()):
                yield [h for _, h in path], p
            continue
        if in_code:
            continue
        s = line.strip()
        nxt = lines[i + 1].strip() if i + 1 < len(lines) else ""
        m = HEADING.match(s)
        setext = s and not s.startswith(("-", "*", "|", ">")) and re.fullmatch(r"=+|-{3,}", nxt or "x") is not None
        if m or setext:
            if (p := flush()):
                yield [h for _, h in path], p
            level, txt = (len(m.group(1)), m.group(2)) if m else (1 if nxt.startswith("=") else 2, s)
            path = [(lv, h) for lv, h in path if lv < level] + [(level, heading_text(txt))]
            continue
        if re.fullmatch(r"=+|-{3,}|\*{3,}", s):
            continue
        skip = (
            not s
            or s.startswith(("|", "<", "import ", "export ", "{{", "{%", "{*", ":::", "///", "!!!", "???", "[!", "$ ", "> [!"))
            or REFDEF.match(s)
            or line.startswith("    ")  # indented code
        )
        if skip:
            if (p := flush()):
                yield [h for _, h in path], p
            continue
        s = re.sub(r"^>\s?", "", s)
        para.append(s)
    if (p := flush()):
        yield [h for _, h in path], p


def cap(p: str, limit: int = 1200) -> str:
    if len(p) <= limit:
        return p
    out = ""
    for sent in SENTENCE.split(p):
        if len(out) + len(sent) + 1 > limit:
            break
        out = f"{out} {sent}".strip()
    return out or p[:limit]


def title_for(label: str, hpath: list[str], rel: str) -> str:
    hs = [h for h in hpath if h]
    if not hs:
        hs = [Path(rel).stem.replace("-", " ").replace("_", " ")]
    near = hs[-1]
    if len(near.split()) <= 2 and len(hs) > 1:
        near = f"{hs[-2]} / {near}"
    return f"{label}: {near}"[:180]


def note_id(name: str, rel: str, title: str, content: str) -> str:
    h = hashlib.sha1(f"{rel}\n{title}\n{content}".encode()).hexdigest()[:10]
    return f"{name}-{h}"


def chunk(src, rel: str, text: str) -> list[dict]:
    """Groups consecutive paragraphs under the same heading into notes of 1-3 paragraphs."""
    name, label = src[0], src[1]
    notes, cur, cur_h = [], [], None

    def emit():
        if cur:
            content = "\n\n".join(cur)
            if len(content) >= 120:
                title = title_for(label, cur_h, rel)
                notes.append({"id": note_id(name, rel, title, content), "source": name, "path": rel, "title": title, "content": content})
        cur.clear()

    for hpath, p in blocks(text):
        p = cap(p)
        if hpath != cur_h or len(cur) >= 3 or sum(map(len, cur)) + len(p) > 900:
            emit()
            cur_h = hpath
        cur.append(p)
    emit()
    return notes


def tldr_note(src, rel: str, text: str) -> list[dict]:
    """A tldr page is already a short note: description plus examples."""
    lang_dir = rel.split("/")[1]
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    if not lines or not lines[0].startswith("#"):
        return []
    cmd = lines[0].lstrip("# ").strip()
    desc = [clean_inline(l[1:].strip()) for l in lines if l.startswith(">") and "More information" not in l]
    ex, out = None, []
    for l in lines:
        if l.startswith("- "):
            ex = clean_inline(l[2:].rstrip(":"))
        elif l.startswith("`") and ex:
            out.append(f"{ex}: {l.strip('`')}")
            ex = None
    content = " ".join(desc) + ("\n\n" + "\n".join(out) if out else "")
    title = f"tldr: {cmd} ({lang_dir})"
    if len(content) < 120:
        return []
    return [{"id": note_id("tldr", rel, title, content), "source": "tldr", "path": rel, "title": title, "content": content}]


def notes_of(src) -> list[dict]:
    out, seen = [], set()
    for rel, text in files(src):
        for n in (tldr_note if src[0] == "tldr" else chunk)(src, rel, text):
            key = n["content"]
            if key not in seen:
                seen.add(key)
                out.append(n)
    return out


def rank(n: dict) -> str:
    return hashlib.sha1(n["id"].encode()).hexdigest()


def pick_core(per_source: dict[str, list[dict]], total: int) -> list[dict]:
    """Equal share per source; what a small source can't use goes to the others. Within a source,
    notes are taken in the order of the hash of their id (deterministic, not by position)."""
    quota = {k: 0 for k in per_source}
    left = total
    while left > 0:
        open_ = [k for k in per_source if quota[k] < len(per_source[k])]
        if not open_:
            break
        share = max(1, left // len(open_))
        for k in sorted(open_):
            take = min(share, len(per_source[k]) - quota[k], left)
            quota[k] += take
            left -= take
            if left == 0:
                break
    chosen = []
    for k in sorted(per_source):
        chosen += sorted(per_source[k], key=rank)[: quota[k]]
    return sorted(chosen, key=lambda n: (n["source"], n["path"], n["id"]))


def write_jsonl(path: Path, notes: list[dict]):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for n in notes:
            f.write(json.dumps(n, ensure_ascii=False) + "\n")


def read_jsonl(path: Path) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def build_core():
    per = {}
    for src in SOURCES:
        if src[5] == "core":
            per[src[0]] = notes_of(src)
            print(f"  {src[0]:16} {len(per[src[0]]):6} candidate notes", file=sys.stderr)
    core = pick_core(per, CORE_SIZE)
    write_jsonl(CORE_OUT, core)
    print(f"{len(core)} notes -> {CORE_OUT.relative_to(ROOT)}", file=sys.stderr)


def build_extra():
    extra = []
    for src in SOURCES:
        if src[5] == "extra":
            ns = notes_of(src)
            print(f"  {src[0]:16} {len(ns):6} notes", file=sys.stderr)
            extra += ns
    extra.sort(key=lambda n: (n["source"], n["path"], n["id"]))
    write_jsonl(EXTRA_OUT, extra)
    print(f"{len(extra)} extra notes -> {EXTRA_OUT.relative_to(ROOT)}", file=sys.stderr)


def synthetic(extra: list[dict], count: int, seed: int = 20261031) -> list[dict]:
    """Padding: each note takes the title of one extra note and 2-4 sentences from 2-3 others.
    Built only from extra (distractor) notes, never from core notes, so it holds no answer."""
    rng = random.Random(seed)
    sents = [[s for s in SENTENCE.split(n["content"].replace("\n", " ")) if len(s) > 30] for n in extra]
    usable = [i for i, s in enumerate(sents) if s]
    out = []
    for k in range(count):
        base = extra[rng.choice(usable)]
        parts = []
        for _ in range(rng.randint(2, 3)):
            pool = sents[rng.choice(usable)]
            start = rng.randrange(len(pool))
            parts += pool[start: start + rng.randint(1, 2)]
        out.append({"id": f"syn-{k:06d}", "source": "synthetic", "path": "", "title": base["title"], "content": " ".join(parts), "synthetic": True})
    return out


def scale_notes(n: int) -> list[dict]:
    """The core notes plus distractors up to n: real extra notes first (in hash order), then synthetic."""
    core = read_jsonl(CORE_OUT)
    if n <= len(core):
        return core[:n]
    if not EXTRA_OUT.exists():
        build_extra()
    extra = sorted(read_jsonl(EXTRA_OUT), key=rank)
    need = n - len(core)
    real = extra[:need]
    return core + real + synthetic(extra, need - len(real))


LICENSE_FILE = re.compile(r"^(LICEN[CS]E|COPYING|COPYRIGHT|UNLICENSE|NOTICE)([-.][A-Za-z0-9.-]*)?$", re.I)


def license_texts(src) -> list[tuple[str, str]]:
    """The license files at the root of a source's tarball (redistributing their text needs them)."""
    _, _, repo, commit, *_ = src
    out = []
    with tarfile.open(tarball(repo, commit), "r:gz") as t:
        for m in t:
            parts = m.name.split("/")
            if m.isfile() and len(parts) == 2 and LICENSE_FILE.match(parts[1]):
                out.append((parts[1], t.extractfile(m).read().decode("utf-8", "replace")))
    return sorted(out)


def write_sources():
    """corpus/SOURCES.md (what comes from where, under which license) and corpus/LICENSES.txt."""
    core = read_jsonl(CORE_OUT)
    extra = read_jsonl(EXTRA_OUT) if EXTRA_OUT.exists() else []
    count = {}
    for n in core + extra:
        count[n["source"]] = count.get(n["source"], 0) + 1
    rows = []
    for name, label, repo, commit, lic, role, inc, exc in SOURCES:
        files = ", ".join(f"`{g}`" for g in inc) + (" except " + ", ".join(f"`{g}`" for g in exc) if exc else "")
        rows.append(f"| {role} | {label} | [{repo}](https://github.com/{repo}) | [`{commit[:12]}`](https://github.com/{repo}/tree/{commit}) "
                    f"| {lic} | {files} | {count.get(name, '–') if role == 'core' or extra else '(run `--extra`)'} |")
    md = f"""# Corpus sources

Generated by `python build_corpus.py`. Every note in `notes.jsonl` (and in the scale runs) comes from one of
these repositories, at the commit given, under its license. The text was changed only to make notes:
Markdown markup, code blocks, tables and HTML removed, links reduced to their text, paragraphs grouped by
heading into notes of 1-3 paragraphs (long paragraphs cut at a sentence), and a title made of the project
name and the nearest heading. Changelogs and release notes were left out. Each note keeps the path of the
file it came from (`path`).

- **core**: the {len(core):,} notes in `notes.jsonl`, the only ones questions are written about. Picked
  with an equal share per source (a small source gives all it has), in the order of the hash of the
  note id, so the choice does not depend on position in the docs.
- **extra**: real documentation of *other* projects, loaded only at 10,000 and 100,000 memories as
  distractors. Not committed (`cache/extra.jsonl`, rebuilt from the same commits). No core project
  appears in it, so a bigger store never holds a second copy of the right answer.
- **synthetic** (100,000 only): ids `syn-…`, `"synthetic": true`. Each one takes the title of an extra
  note and 2-4 sentences from 2-3 other extra notes, with a fixed seed. Never built from core notes.

| Role | Project | Repository | Commit | License | Files | Notes |
|---|---|---|---|---|---|---|
""" + "\n".join(rows) + """

The license texts of the core sources (the ones whose text is in this repository) are in
[`LICENSES.txt`](LICENSES.txt). The code of this benchmark is MIT ([`../LICENSE`](../LICENSE)); the
notes keep the license of their source.
"""
    (ROOT / "corpus" / "SOURCES.md").write_text(md, encoding="utf-8", newline="\n")
    parts = []
    for src in SOURCES:
        if src[5] != "core":
            continue
        for fname, text in license_texts(src):
            rule = "=" * 78
            parts.append(f"{rule}\n{src[1]} ({src[2]} @ {src[3][:12]}): {fname}\n{rule}\n\n{text.strip()}\n")
    (ROOT / "corpus" / "LICENSES.txt").write_text("\n".join(parts), encoding="utf-8", newline="\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--extra", action="store_true", help="also build cache/extra.jsonl (distractors for the scale runs)")
    ap.add_argument("--stats", action="store_true", help="print how many notes of each kind each scale has")
    a = ap.parse_args()
    build_core()
    if a.extra or a.stats:
        build_extra()
    if EXTRA_OUT.exists():  # SOURCES.md lists the notes of every source, extra included
        write_sources()
    if a.stats:
        for n in (3000, 10000, 100000):
            ns = scale_notes(n)
            syn = sum(1 for x in ns if x.get("synthetic"))
            print(f"  {n:>7}: {CORE_SIZE} core, {n - CORE_SIZE - syn} real extra, {syn} synthetic", file=sys.stderr)


if __name__ == "__main__":
    main()
