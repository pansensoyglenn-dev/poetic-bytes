#!/usr/bin/env python3
"""
inject_adcash.py - add the Adcash Autotag snippet to every HTML file in a folder.

Usage (run from the root of your repo):
    python inject_adcash.py --dry-run     # preview only, changes nothing
    python inject_adcash.py               # inject into all pages
    python inject_adcash.py --remove      # undo (strip the snippet again)

Safe to run repeatedly: pages that already have the snippet are skipped.
"""

import argparse
import re
import sys
from pathlib import Path

ZONE_ID = "mwpgopgbz2"

MARKER_START = "<!-- adcash:start -->"
MARKER_END = "<!-- adcash:end -->"

SNIPPET = (
    f"{MARKER_START}\n"
    '<script id="aclib" type="text/javascript" src="//acscdn.com/script/aclib.js"></script>\n'
    '<script type="text/javascript">\n'
    "    aclib.runAutoTag({\n"
    f"        zoneId: '{ZONE_ID}',\n"
    "    });\n"
    "</script>\n"
    f"{MARKER_END}\n"
)

# Pages that should NOT carry ads (policy pages, verification files, etc.)
DEFAULT_SKIP = {
    "privacy.html",
    "terms.html",
    "disclaimer.html",
    "contact.html",
    "cookie.html",
    "404.html",
}
SKIP_PREFIXES = ("google",)  # google0cf0da0571a5....html verification file

SKIP_DIRS = {".git", "node_modules", ".vercel", "__pycache__"}

HEAD_RE = re.compile(r"<head(\s[^>]*)?>", re.IGNORECASE)
BLOCK_RE = re.compile(
    re.escape(MARKER_START) + r".*?" + re.escape(MARKER_END) + r"\r?\n?",
    re.DOTALL,
)


def should_skip(path: Path, extra_skip: set) -> bool:
    name = path.name.lower()
    return (
        name in DEFAULT_SKIP
        or name in extra_skip
        or name.startswith(SKIP_PREFIXES)
    )


def already_tagged(text: str) -> bool:
    # Covers our own marker AND a manually pasted copy of the snippet
    return MARKER_START in text or "aclib.runAutoTag" in text or "acscdn.com/script/aclib.js" in text


def inject(text: str):
    m = HEAD_RE.search(text)
    if not m:
        return None
    newline = "\r\n" if "\r\n" in text else "\n"
    snippet = SNIPPET.replace("\n", newline)
    pos = m.end()
    return text[:pos] + newline + snippet + text[pos:]


def main():
    ap = argparse.ArgumentParser(description="Inject Adcash Autotag into HTML files.")
    ap.add_argument("root", nargs="?", default=".", help="folder to scan (default: current)")
    ap.add_argument("--dry-run", action="store_true", help="show what would change, write nothing")
    ap.add_argument("--remove", action="store_true", help="remove the snippet instead of adding it")
    ap.add_argument("--skip", nargs="*", default=[], help="extra file names to skip")
    ap.add_argument("--all", action="store_true", help="also tag policy pages (privacy, terms, ...)")
    args = ap.parse_args()

    root = Path(args.root)
    if not root.is_dir():
        sys.exit(f"Not a folder: {root}")

    extra_skip = {s.lower() for s in args.skip}
    if args.all:
        DEFAULT_SKIP.clear()

    changed = skipped = nohead = 0

    for path in sorted(root.rglob("*.html")):
        if any(part in SKIP_DIRS for part in path.parts):
            continue

        if not args.remove and should_skip(path, extra_skip):
            print(f"skip (excluded)   {path}")
            skipped += 1
            continue

        try:
            with open(path, "r", encoding="utf-8", newline="") as f:
                text = f.read()
        except UnicodeDecodeError:
            print(f"skip (not utf-8)  {path}")
            skipped += 1
            continue

        if args.remove:
            new, n = BLOCK_RE.subn("", text)
            if n == 0:
                continue
            action = "removed"
        else:
            if already_tagged(text):
                print(f"skip (has tag)    {path}")
                skipped += 1
                continue
            new = inject(text)
            if new is None:
                print(f"skip (no <head>)  {path}")
                nohead += 1
                continue
            action = "injected"

        if not args.dry_run:
            with open(path, "w", encoding="utf-8", newline="") as f:
                f.write(new)
        print(f"{action:<17} {path}")
        changed += 1

    label = "would change" if args.dry_run else "changed"
    print(f"\nDone: {label} {changed}, skipped {skipped}, no <head> {nohead}")


if __name__ == "__main__":
    main()
