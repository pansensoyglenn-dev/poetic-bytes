#!/usr/bin/env python3
"""Build step: copy the site to dist/ and strip HTML comments and generator tags.

Your source files are NOT touched, so markers such as <!--soon:...-->,
<!-- adcash:start --> and <!--fix-site-generated--> keep working for your
own scripts. Only the deployed copy is cleaned.

Usage:  python3 scripts/clean_html.py [source_dir] [output_dir]
"""
import re, shutil, sys
from pathlib import Path

SRC = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else "dist")
SKIP_DIRS = {".git", ".github", "node_modules", "dist", "scripts"}

# Blocks whose contents must never be edited (code samples, scripts, etc.)
PROTECT = re.compile(r"<(script|style|pre|textarea)\b.*?</\1>", re.S | re.I)
COMMENT = re.compile(r"<!--(?!\[if|<!\[endif).*?-->", re.S)
CSS_COMMENT = re.compile(r"/\*.*?\*/", re.S)
GENERATOR = re.compile(r'<meta\s+name=["\']generator["\'][^>]*>\s*', re.I)

def clean(html: str) -> str:
    held = []
    def hold(m):
        block = m.group(0)
        # CSS comments are safe to drop inside <style>
        if m.group(1).lower() == "style":
            block = CSS_COMMENT.sub("", block)
        held.append(block)
        return f"\x00{len(held) - 1}\x00"
    html = PROTECT.sub(hold, html)
    html = COMMENT.sub("", html)
    html = GENERATOR.sub("", html)
    html = re.sub(r"\n{3,}", "\n\n", html)
    return re.sub(r"\x00(\d+)\x00", lambda m: held[int(m.group(1))], html)

def main():
    if OUT.exists():
        shutil.rmtree(OUT)
    changed = 0
    for path in SRC.rglob("*"):
        rel = path.relative_to(SRC)
        if path.is_dir() or rel.parts[0] in SKIP_DIRS:
            continue
        dest = OUT / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        if path.suffix.lower() == ".html":
            text = path.read_text(encoding="utf-8")
            new = clean(text)
            dest.write_text(new, encoding="utf-8")
            changed += new != text
        else:
            shutil.copy2(path, dest)
    print(f"Done. Cleaned {changed} HTML file(s) into {OUT}/")

if __name__ == "__main__":
    main()
