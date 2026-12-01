#!/usr/bin/env python3
"""Add or repair the AdSense code on every HTML page of Poetic Bytes.

Run it inside your site folder (the one with index.html).

  python3 add_adsense.py --id ca-pub-1234567890123456            # preview only
  python3 add_adsense.py --id ca-pub-1234567890123456 --apply    # write changes

What it does
  1. Finds every .html file (skips contact/cookie/privacy/terms/sitemap by default).
  2. Replaces any other ca-pub-XXXX ID with the one you chose.
  3. Adds the AdSense script before </head> when a page does not have it.
  4. Creates or fixes ads.txt so it matches your publisher ID.
Nothing is written unless you pass --apply. A .bak copy is not needed because
GitHub keeps history, but --backup writes one anyway.
"""
import argparse
import re
import shutil
import sys
from pathlib import Path

DEFAULT_SKIP = {"contact.html", "cookie-policy.html", "cookies.html", "privacy.html",
                "privacy-policy.html", "terms.html", "terms-of-service.html", "sitemap.html"}
ID_RE = re.compile(r"ca-pub-\d{10,20}")


def script_tag(pub):
    return ('<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js'
            f'?client={pub}" crossorigin="anonymous"></script>')


def process(text, pub):
    """Return (new_text, list_of_changes)."""
    changes = []
    found = set(ID_RE.findall(text))
    if found - {pub}:
        text = ID_RE.sub(pub, text)
        changes.append("changed ID " + ", ".join(sorted(found - {pub})) + " -> " + pub)
    has_loader = "adsbygoogle.js" in text
    if not has_loader:
        m = re.search(r"</head\s*>", text, re.I)
        if not m:
            changes.append("NO </head> FOUND - skipped")
            return text, changes
        text = text[:m.start()] + "  " + script_tag(pub) + "\n" + text[m.start():]
        changes.append("added AdSense script")
    return text, changes


def fix_ads_txt(root, pub, apply):
    line = f"google.com, {pub.replace('ca-pub-', 'pub-')}, DIRECT, f08c47fec0942fa0"
    path = root / "ads.txt"
    current = path.read_text(encoding="utf-8") if path.exists() else ""
    lines = [l.strip() for l in current.splitlines() if l.strip()]
    kept = [l for l in lines if not (l.lower().startswith("google.com,") and "f08c47fec0942fa0" in l)]
    new = kept + [line]
    if lines == new:
        print("ads.txt: already correct")
        return
    print(f"ads.txt: will contain -> {line}")
    if apply:
        path.write_text("\n".join(new) + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder", nargs="?", default=".")
    ap.add_argument("--id", required=True, help="publisher ID, e.g. ca-pub-1234567890123456")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--backup", action="store_true")
    ap.add_argument("--include-legal", action="store_true", help="also touch contact/privacy/terms pages")
    args = ap.parse_args()

    pub = args.id.strip()
    if not re.fullmatch(r"ca-pub-\d{10,20}", pub):
        sys.exit("The ID must look like ca-pub-1234567890123456")
    root = Path(args.folder)
    skip = set() if args.include_legal else DEFAULT_SKIP
    touched = 0
    for path in sorted(root.rglob("*.html")):
        if path.name in skip or any(part.startswith(".") for part in path.parts):
            continue
        original = path.read_text(encoding="utf-8", errors="replace")
        new, changes = process(original, pub)
        if not changes:
            continue
        touched += 1
        print(f"{path.relative_to(root)}: " + "; ".join(changes))
        if args.apply and new != original:
            if args.backup:
                shutil.copy2(path, path.with_suffix(".html.bak"))
            path.write_text(new, encoding="utf-8")
    fix_ads_txt(root, pub, args.apply)
    print(f"\n{touched} page(s) {'updated' if args.apply else 'need changes (preview only; add --apply to write)'}")


if __name__ == "__main__":
    main()
