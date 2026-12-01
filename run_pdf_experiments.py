"""Retrieval comparison on the real PDF manuals: chunk size x method x question language.

Questions are in data/eval_pdf_questions.jsonl. Each one is labeled with the PDF
and the page(s) that answer it; a retrieved chunk counts as correct if it comes
from one of those pages. Chinese questions ask about English manuals
(cross-lingual), English questions are the same-language control group.

Prints a markdown table and saves it to data/exp/pdf_results.md.

Usage: python ingest_pdf.py (once), then python run_pdf_experiments.py
"""
import json
from pathlib import Path

from ingest_pdf import make_chunks
from run_experiments import EXP_DIR, K, cached_embed, evaluate, load_methods

BASE = Path(__file__).parent
EVAL_FILE = BASE / "data" / "eval_pdf_questions.jsonl"
SIZES = [400, 800, 1600]  # characters; 800 is the default in ingest_pdf.py
OVERLAP_RATIO = 0.2
SHOW_MISSES = 800


def rank_of_page(hits, item):
    """1-based rank of the first hit from a labeled page, or None if no hit is."""
    for rank, h in enumerate(hits, start=1):
        # TODO(zzh) fill the blank: item["pages"] is a list such as [20, 86, 94]
        if h["source"] == item["source"] and h["page"] in item["pages"]:
            return rank
    return None


def main():
    EXP_DIR.mkdir(parents=True, exist_ok=True)
    with EVAL_FILE.open(encoding="utf-8") as f:
        items = [json.loads(line) for line in f]
    q_vecs = cached_embed([it["question"] for it in items], "pdf_questions")
    methods = load_methods()
    langs = sorted({it["lang"] for it in items}, reverse=True)  # zh first

    rows = []
    misses = {}
    for size in SIZES:
        chunks = make_chunks(size, int(size * OVERLAP_RATIO))
        vectors = cached_embed([c["text"] for c in chunks], f"pdf_chunks{size}")
        for name, search in methods.items():
            ranks = {lang: [] for lang in langs}
            for item, q_vec in zip(items, q_vecs):
                idx = search(item["question"], q_vec, chunks, vectors, K)
                rank = rank_of_page([chunks[i] for i in idx], item)
                ranks[item["lang"]].append(rank)
                if rank != 1 and size == SHOW_MISSES:
                    got = chunks[idx[0]]
                    misses.setdefault(name, []).append(
                        f"{item['id']} {item['question']}  (want p.{item['pages']}, got {got['source']} p.{got['page']})"
                    )
            for lang in langs:
                hit1, hit3, mrr = evaluate(ranks[lang])
                rows.append(f"| {size} | {len(chunks)} | {name} | {lang} ({len(ranks[lang])}) | {hit1:.0%} | {hit3:.0%} | {mrr:.2f} |")

    table = "\n".join([
        f"{len(items)} questions, top-{K}, answer = a labeled PDF page",
        "",
        "| chunk size | chunks | method | questions | hit@1 | hit@3 | MRR |",
        "|---|---|---|---|---|---|---|",
        *rows,
    ])
    print(table)
    print(f"\nNot ranked first at chunk size {SHOW_MISSES}:")
    for name, lines in misses.items():
        print(f"\n[{name}] {len(lines)}")
        for line in lines:
            print("  " + line)
    (EXP_DIR / "pdf_results.md").write_text(table + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
