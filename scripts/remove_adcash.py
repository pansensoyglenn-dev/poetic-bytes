import re
from pathlib import Path

BLOCK = re.compile(r"<!-- adcash:start -->.*?<!-- adcash:end -->\n?", re.S)
LOOSE = re.compile(r"<script[^>]*acscdn[^>]*></script>\n?")

fixed = 0

for path in Path(".").rglob("*.html"):
    text = path.read_text(encoding="utf-8")
    new = BLOCK.sub("", text)
    new = LOOSE.sub("", new)

    if new != text:
        path.write_text(new, encoding="utf-8")
        print("fixed:", path)
        fixed += 1

print(f"done, {fixed} file(s) changed")
