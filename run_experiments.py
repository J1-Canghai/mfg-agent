"""Retrieval comparison: chunk size x retrieval method, on data/eval_questions.jsonl.

For each chunk size the manuals are re-chunked and re-embedded (vectors are cached
in data/exp/), then every method retrieves top-K for every question.
Prints a markdown table and saves it to data/exp/results.md.

Methods: vector (cosine), bm25 (keywords), hybrid (both, merged with RRF).
bm25 and hybrid come from hybrid.py; they are skipped until it is written.

Usage: python run_experiments.py
"""
import hashlib
import json
from pathlib import Path

import numpy as np

from eval_rag import EVAL_FILE, rank_of_answer
from ingest import make_chunks
from rag import embed

BASE = Path(__file__).parent
EXP_DIR = BASE / "data" / "exp"
SIZES = [200, 400, 800]
OVERLAP_RATIO = 0.2  # 400 -> 80, same as ingest.py
K = 5
SHOW_MISSES = 400


def cached_embed(texts, name):
    """Embed texts once; the file name contains a hash of the texts, so edits re-embed."""
    digest = hashlib.md5("\n".join(texts).encode("utf-8")).hexdigest()[:8]
    path = EXP_DIR / f"{name}_{digest}.npy"
    if path.exists():
        return np.load(path)
    print(f"Embedding {len(texts)} texts for {name}...")
    V = embed(texts)
    np.save(path, V)
    return V


def vector_search(question, q_vec, chunks, vectors, k):
    scores = vectors @ q_vec
    return list(np.argsort(scores)[::-1][:k])


def load_methods():
    methods = {"vector": vector_search}
    try:
        from hybrid import BM25, hybrid_search, tokenize
    except ImportError as e:
        print(f"hybrid.py not ready ({e}); running vector only\n")
        return methods
    if tokenize("主轴过载") is None:
        print("hybrid.py is still the skeleton; running vector only\n")
        return methods

    def bm25_search(question, q_vec, chunks, vectors, k):
        bm25 = BM25([tokenize(c["text"]) for c in chunks])
        scores = bm25.scores(tokenize(question))
        return list(np.argsort(scores)[::-1][:k])

    methods["bm25"] = bm25_search
    methods["hybrid"] = hybrid_search
    return methods


def evaluate(ranks):
    n = len(ranks)
    hit1 = sum(r == 1 for r in ranks) / n
    hit3 = sum(r is not None and r <= 3 for r in ranks) / n
    mrr = sum(1 / r for r in ranks if r) / n
    return hit1, hit3, mrr


def main():
    EXP_DIR.mkdir(parents=True, exist_ok=True)
    with EVAL_FILE.open(encoding="utf-8") as f:
        items = [json.loads(line) for line in f]
    q_vecs = cached_embed([it["question"] for it in items], "questions")
    methods = load_methods()

    rows = []
    misses = {}
    for size in SIZES:
        chunks = make_chunks(size, int(size * OVERLAP_RATIO))
        vectors = cached_embed([c["text"] for c in chunks], f"chunks{size}")
        avg_len = sum(len(c["text"]) for c in chunks) / len(chunks)
        for name, search in methods.items():
            ranks = []
            for item, q_vec in zip(items, q_vecs):
                idx = search(item["question"], q_vec, chunks, vectors, K)
                rank = rank_of_answer([chunks[i] for i in idx], item)
                ranks.append(rank)
                if rank != 1:
                    misses.setdefault((size, name), []).append(item["question"])
            hit1, hit3, mrr = evaluate(ranks)
            rows.append(f"| {size} | {len(chunks)} | {avg_len:.0f} | {name} | {hit1:.0%} | {hit3:.0%} | {mrr:.2f} |")

    table = "\n".join([
        f"{len(items)} questions, top-{K}, answer = the labeled manual section",
        "",
        "| chunk size | chunks | avg len | method | hit@1 | hit@3 | MRR |",
        "|---|---|---|---|---|---|---|",
        *rows,
    ])
    print(table)
    # only the default size, otherwise the list gets very long
    print(f"\nNot ranked first at chunk size {SHOW_MISSES}:")
    for (size, name), qs in misses.items():
        if size == SHOW_MISSES:
            print(f"  [{name}] {len(qs)}: " + " | ".join(qs))
    (EXP_DIR / "results.md").write_text(table + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
