"""Seal index.html after editing it.

The page is one self-contained file. Its Content-Security-Policy allows exactly its own
<style> and <script>, by SHA-256, so each edit must refresh those two hashes. This also
copies the page into the Python package, which serves the same file from the local engine.

    python scripts/seal_page.py          # rewrite hashes and the packaged copy
    python scripts/seal_page.py --check  # exit 1 if either is out of date
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from warlike_i3d.page import seal  # noqa: E402

def main():
    source, packaged = ROOT / "index.html", ROOT / "warlike_i3d" / "ui" / "index.html"
    sealed = seal(source.read_text(encoding="utf-8"))
    current = packaged.read_text(encoding="utf-8") if packaged.is_file() else None
    if "--check" in sys.argv:
        if sealed != source.read_text(encoding="utf-8") or sealed != current:
            sys.exit("index.html is not sealed: run python scripts/seal_page.py")
        return
    source.write_text(sealed, encoding="utf-8")
    packaged.write_text(sealed, encoding="utf-8")
    print("index.html sealed and copied to warlike_i3d/ui/index.html")

if __name__ == "__main__":
    main()
