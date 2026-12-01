"""Split the PDF manuals into page-tagged chunks.

Every chunk remembers its PDF file and page number, so answers can cite
"[haas_mill_2023.pdf p.95]" and the eval can check the page.

Usage: python download_manuals.py, then python ingest_pdf.py
"""
import json
import re
from collections import Counter
from pathlib import Path

import pymupdf

BASE = Path(__file__).parent
PDF_DIR = BASE / "data" / "pdfs"
CHUNK_FILE = BASE / "data" / "chunks.jsonl"

# shown at the start of every chunk, so the model knows which machine it is about
TITLES = {
    "haas_mill_2023.pdf": "Haas CNC Mill Operator's Manual (2023)",
    "moldmasters_svg.pdf": "Mold-Masters SVG Valve Gate Controller User Manual (injection molding)",
}

CHUNK_SIZE = 800  # characters; English text needs about twice the characters of Chinese
OVERLAP = 160
MIN_PAGE_CHARS = 80  # skip blank pages and pages that are only a picture


def load_pages(path):
    """One dict per PDF page: {"source", "page", "text"}. Page numbers start at 1."""
    doc = pymupdf.open(path)
    pages = []
    # TODO(zzh) fill the 3 blanks:
    #   1. a built-in that gives (number, item) pairs while looping
    #   2. the PyMuPDF page method that returns the page's plain text
    #   3. the page number for this page
    for i, page in enumerate(doc, start=1):
        text = page.get_text()
        pages.append({"source": path.name, "page": i, "text": text})
    return pages


def drop_repeated_lines(pages, ratio=0.3):
    """Remove running headers/footers: lines that appear on more than `ratio` of the pages.

    Digits are masked first, so "Manual | 95" and "Manual | 96" count as the same line.
    """
    def key(line):
        return re.sub(r"\d+", "#", line.strip())

    counts = Counter()
    for p in pages:
        counts.update({key(line) for line in p["text"].splitlines()})
    repeated = {k for k, n in counts.items() if n > ratio * len(pages)}
    for p in pages:
        lines = [line.strip() for line in p["text"].splitlines()]
        lines = [l for l in lines if l and key(l) not in repeated and not re.fullmatch(r"[\d|\s-]+", l)]
        p["text"] = re.sub(r"\s+", " ", " ".join(lines)).strip()
    return pages


def split_long(text, size=CHUNK_SIZE, overlap=OVERLAP):
    """Sliding window over one page, preferring to end a piece at a sentence end."""
    if len(text) <= size:
        return [text]
    pieces = []
    start = 0
    while True:
        end = min(start + size, len(text))
        if end < len(text):
            cut = max(text.rfind(". ", start + size // 2, end), text.rfind("。", start + size // 2, end))
            if cut != -1:
                end = cut + 1
        pieces.append(text[start:end].strip())
        if end >= len(text):
            break
        start = end - overlap
    return pieces


def make_chunks(size=CHUNK_SIZE, overlap=OVERLAP, verbose=False):
    """All PDFs -> list of chunks. run_pdf_experiments.py calls this with other sizes."""
    chunks = []
    for path in sorted(PDF_DIR.glob("*.pdf")):
        pages = drop_repeated_lines(load_pages(path))
        kept = [p for p in pages if len(p["text"]) >= MIN_PAGE_CHARS]
        if verbose:
            print(f"{path.name}: {len(pages)} pages, {len(kept)} with text")
        title = TITLES.get(path.name, path.stem)
        for p in kept:
            for i, piece in enumerate(split_long(p["text"], size, overlap), start=1):
                chunks.append({
                    "chunk_id": f"{path.stem}-p{p['page']}-{i}",
                    "source": p["source"],
                    "page": p["page"],
                    "section": f"p.{p['page']}",  # rag.py prints source · section
                    "text": f"{title} > p.{p['page']}\n{piece}",
                })
    return chunks


def main():
    chunks = make_chunks(verbose=True)
    with CHUNK_FILE.open("w", encoding="utf-8") as f:
        for c in chunks:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    lengths = [len(c["text"]) for c in chunks]
    print(f"{len(chunks)} chunks, length min {min(lengths)} / avg {sum(lengths) / len(lengths):.0f} / max {max(lengths)}")


if __name__ == "__main__":
    main()
