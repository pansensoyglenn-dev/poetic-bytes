#!/usr/bin/env python3
"""Point three Poetic Bytes pages' canonical (and matching share/schema) links back to themselves.

Preview only:   python scripts/fix_canonical.py
Write changes:  python scripts/fix_canonical.py --apply
"""
import re
import sys
from pathlib import Path

SITE = "https://poetic-bytes.vercel.app/"
# Only these pages are changed. automation.html is left alone on purpose:
# it points to python-automation.html, the main version of that lesson.
PAGES = ["e-commerce.html", "ledger.html", "python-variables.html"]
LINK = re.compile(r"<link\b[^>]*\brel\s*=\s*[\"']canonical[\"'][^>]*>", re.I)
HREF = re.compile(r"\bhref\s*=\s*[\"']([^\"']+)[\"']", re.I)


def fix(path: Path, apply: bool) -> str:
    if not path.is_file():
        raise ValueError("file not found")
    text = path.read_bytes().decode("utf-8")          # bytes keep the file's line endings
    tags = LINK.findall(text)
    if len(tags) != 1 or not HREF.search(tags[0]):
        raise ValueError(f"expected exactly one canonical link, found {len(tags)}")
    old, new = HREF.search(tags[0]).group(1), SITE + path.name
    if old == new:
        return "already correct"
    # replace the wrong address wherever it appears whole: canonical, og:url, schema and share buttons
    updated, count = re.subn(re.escape(old) + r"(?![\w\-./])", lambda _: new, text)
    if HREF.search(LINK.findall(updated)[0]).group(1) != new:
        raise ValueError("the canonical link could not be replaced")
    if apply:
        path.write_bytes(updated.encode("utf-8"))
    return f"{'changed' if apply else 'would change'} {count} link(s): {old} -> {new}"


def main() -> int:
    apply = "--apply" in sys.argv[1:]
    root = Path(__file__).resolve().parent.parent
    failed = False
    for name in PAGES:
        try:
            print(f"{name}: {fix(root / name, apply)}")
        except (ValueError, UnicodeDecodeError) as e:
            failed = True
            print(f"::error file={name}::{name}: {e}")

    print("\nCheck of every page in the root folder:")
    for page in sorted(root.glob("*.html")):
        tag = LINK.search(page.read_text(encoding="utf-8", errors="replace"))
        href = HREF.search(tag.group(0)) if tag else None
        if href and href.group(1).startswith(SITE):
            target = href.group(1)[len(SITE):].split("?")[0].split("#")[0] or "index.html"
            if not any((root / t).is_file() for t in (target, target + ".html", target.rstrip("/") + "/index.html")):
                print(f"  warning: {page.name} points to a missing page: {target}")
    if not apply:
        print("\nPreview only. Nothing was written.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
