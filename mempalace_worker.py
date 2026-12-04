"""MemPalace's retrieval for public_benchmarks.py, run inside MemPalace's own Python environment.

This is what MemPalace's published LongMemEval and LoCoMo "raw" numbers measure
(benchmarks/longmemeval_bench.py `build_palace_and_retrieve`, benchmarks/locomo_bench.py raw
mode): one ChromaDB collection per haystack, `collection.add` of the documents, `collection.query`
with the question, nothing else. ChromaDB is the version MemPalace pins.

  --embedder minilm         ChromaDB's default embedding function (all-MiniLM-L6-v2), as published.
  --embedder gemma          EmbeddingGemma 300M from embedding_server.py (768 dims), with
                            MemPalace's own OpenAI-compatible embedding function.
  --embedder gemma-ollama   EmbeddingGemma 300M through Ollama (`embeddinggemma`, 768 dims), with
                            MemPalace's own OpenAI-compatible embedding function.
  --embedder gemma-mempalace  MemPalace's built-in EmbeddingGemma (`embedding_model: embeddinggemma`:
                            ONNX q8, cut to 384 dims, its "sentence similarity" prompt).

Talks JSON lines on stdin / stdout:
  {"op": "load", "docs": [[label, text], ...]}   -> {"n": stored, "s": seconds}
  {"op": "search", "q": "...", "limit": 10}       -> {"labels": [...], "ms": milliseconds}
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time

import chromadb


def embedding_function(name: str, ollama: str, url: str):
    if name == "minilm":
        return None  # ChromaDB's default, as MemPalace's benchmark leaves it
    from mempalace import embedding
    if name == "gemma":
        # EmbeddingGemma from embedding_server.py, through MemPalace's own OpenAI-compatible
        # embedding function (its default batch of 64), as mnem gets it.
        embedding._EF_API_TIMEOUT = 900
        return embedding.OpenAICompatEmbeddingFunction(url.rstrip("/") + "/v1", "embeddinggemma")
    if name == "gemma-ollama":
        # Only how long to wait for Ollama (120 s by default): with other runs sharing it, a batch
        # of 64 long sessions can take longer. It changes no vector.
        embedding._EF_API_TIMEOUT = 900
        # One text per request, as mnem sends them: Ollama (0.23) answers a batch that holds a text
        # longer than the model's 2,048 tokens with a 400 after minutes, where it cuts a single one.
        embedding._EF_API_BATCH = 1
        return embedding.OpenAICompatEmbeddingFunction(ollama.rstrip("/") + "/v1", "embeddinggemma")
    if name == "gemma-mempalace":
        # What `embedding_model: embeddinggemma` gives; MEMPALACE_EMBEDDING_DEVICE picks the
        # ONNX Runtime provider (cpu, or dml with MemPalace's [dml] extra), as in MemPalace.
        return embedding.get_embedding_function(device=os.environ.get("MEMPALACE_EMBEDDING_DEVICE", "cpu"), model="embeddinggemma")
    raise SystemExit(f"unknown embedder {name}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--embedder", required=True)
    ap.add_argument("--ollama", default="http://127.0.0.1:11434")
    ap.add_argument("--url", default="http://127.0.0.1:11500", help="embedding_server.py")
    a = ap.parse_args()
    ef = embedding_function(a.embedder, a.ollama, a.url)
    client = chromadb.EphemeralClient()
    col = None
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    out = sys.stdout
    for line in sys.stdin:
        if not line.strip():
            continue
        req = json.loads(line)
        if req["op"] == "load":
            try:
                client.delete_collection("bench")
            except Exception:
                pass
            if ef is None:
                col = client.create_collection("bench")
            else:
                col = client.create_collection("bench", embedding_function=ef, metadata={"hnsw:space": "cosine"})
            docs = req["docs"]
            t0 = time.perf_counter()
            for i in range(0, len(docs), 100):
                part = docs[i:i + 100]
                col.add(documents=[t for _, t in part], ids=[lab for lab, _ in part])
            out.write(json.dumps({"n": col.count(), "s": time.perf_counter() - t0}) + "\n")
        elif req["op"] == "search":
            t0 = time.perf_counter()
            n = min(int(req["limit"]), col.count())
            res = col.query(query_texts=[req["q"]], n_results=n, include=["distances"])
            out.write(json.dumps({"labels": res["ids"][0], "ms": (time.perf_counter() - t0) * 1000}) + "\n")
        out.flush()


if __name__ == "__main__":
    main()
