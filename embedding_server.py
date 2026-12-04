"""EmbeddingGemma 300M behind an OpenAI-compatible `/v1/embeddings`, for public_benchmarks.py.

The reference implementation (sentence-transformers, google/embeddinggemma-300m, float32), on the
GPU if there is one, cut at 2,048 tokens like Omoikane's. It adds no prompt: whatever the client
sends is what gets embedded (public_benchmarks.py --prompts puts EmbeddingGemma's retrieval
prompts in the text itself). Vectors are L2-normalized, 768 dims.

mnem reaches it through its `openai` embed provider and MemPalace through its OpenAI-compatible
embedding function, so both embed with exactly the same model and code.

  python embedding_server.py --port 11500
"""

from __future__ import annotations

import argparse
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import torch
from sentence_transformers import SentenceTransformer


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=11500)
    ap.add_argument("--model", default="google/embeddinggemma-300m")
    ap.add_argument("--max-tokens", type=int, default=2048)
    a = ap.parse_args()
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model = SentenceTransformer(a.model, device=device, model_kwargs={"torch_dtype": torch.float32})
    model.max_seq_length = a.max_tokens
    lock = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        disable_nagle_algorithm = True  # one small answer per request: without this Windows waits ~200 ms

        def log_message(self, *args):
            pass

        def do_GET(self):
            self.send_response(200)
            self.send_header("content-type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"model": a.model, "device": device}).encode())

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers.get("content-length", 0))))
            texts = body.get("input")
            if isinstance(texts, str):
                texts = [texts]
            with lock, torch.inference_mode():
                vecs = model.encode(texts, batch_size=8, normalize_embeddings=True, convert_to_numpy=True)
            out = {"object": "list", "model": body.get("model", a.model),
                   "data": [{"object": "embedding", "index": i, "embedding": v.tolist()} for i, v in enumerate(vecs)],
                   "usage": {"prompt_tokens": 0, "total_tokens": 0}}
            data = json.dumps(out).encode()
            self.send_response(200)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    print(f"EmbeddingGemma on {device}, http://127.0.0.1:{a.port}/v1/embeddings", flush=True)
    ThreadingHTTPServer(("127.0.0.1", a.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
