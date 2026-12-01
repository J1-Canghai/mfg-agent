"""Download the public equipment manuals into data/pdfs/.

The PDFs are copyrighted by their makers, so they are NOT committed to git
(data/pdfs/ is in .gitignore). Run this once after cloning:

    python download_manuals.py
"""
import hashlib
import urllib.request
from pathlib import Path

PDF_DIR = Path(__file__).parent / "data" / "pdfs"

# name -> (official URL, sha256 of the version used in the experiments; "" = not checked)
MANUALS = {
    "haas_mill_2023.pdf": (
        "https://www.haascnc.com/content/dam/haascnc/en/service/manual/operator/"
        "english_mill_interactive_manual_print_version_2023.pdf",
        "402f553b6b492e4c898e3a350f177d5067969c82fbf801fb2792015de4077b0c",
    ),
    "moldmasters_svg.pdf": (
        "https://www.moldmasters.com/sites/default/files/2025-11/ENG%20SVG%20UM.pdf",
        "4e4bbb1a0782c1856b0f3db9e52926b421593b13790a54e43996898395e1eb9a",
    ),
}


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    PDF_DIR.mkdir(parents=True, exist_ok=True)
    for name, (url, expected) in MANUALS.items():
        path = PDF_DIR / name
        if not path.exists():
            print(f"downloading {name} ...")
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=120) as r:
                path.write_bytes(r.read())
        digest = sha256(path)
        status = "ok" if not expected or digest == expected else "DIFFERENT VERSION"
        print(f"{name}: {path.stat().st_size / 1e6:.1f} MB  sha256 {digest[:12]}  {status}")


if __name__ == "__main__":
    main()
