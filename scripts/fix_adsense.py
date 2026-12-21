import re
from pathlib import Path

PUB_ID = "pub-6428799122405621"

ADCASH_BLOCK = re.compile(r"[ \t]*<!--\s*adcash:start\s*-->.*?<!--\s*adcash:end\s*-->[ \t]*\n?", re.S)
ADCASH_TAG = re.compile(r"[ \t]*<script[^>]*acscdn[^>]*>\s*</script>[ \t]*\n?", re.S)
ADCASH_CALL = re.compile(r"[ \t]*<script[^>]*>(?:(?!</script>).)*aclib\.(?:(?!</script>).)*</script>[ \t]*\n?", re.S)

PRIVACY_MARKER = "<!-- adsense-disclosure -->"
PRIVACY_BLOCK = """
<!-- adsense-disclosure -->
<section id="advertising">
  <h2>Advertising and Personalized Ads</h2>
  <p>This site uses Google AdSense to show ads. Google and its partners, including third-party vendors,
  use cookies to serve ads based on your previous visits to this and other websites.</p>
  <p>Google's use of advertising cookies enables it and its partners to serve ads to you based on
  your visit to this site and/or other sites on the Internet.</p>
  <p>You can opt out of personalized advertising by visiting
  <a href="https://adssettings.google.com" rel="noopener" target="_blank">Google Ads Settings</a>.
  You can also opt out of some third-party vendors' use of cookies for personalized advertising at
  <a href="https://www.aboutads.info" rel="noopener" target="_blank">aboutads.info</a>.</p>
</section>
"""


def read(path):
    return path.read_text(encoding="utf-8", errors="ignore")


def remove_adcash(files):
    changed = []
    for f in files:
        text = read(f)
        new = ADCASH_BLOCK.sub("", text)
        new = ADCASH_TAG.sub("", new)
        new = ADCASH_CALL.sub("", new)
        if new != text:
            f.write_text(new, encoding="utf-8")
            changed.append(f)
    return changed


SUB_SECTION = re.compile(
    r"[ \t]*<section(?:(?!</section>).)*?id=\"subscribeForm\"(?:(?!</section>).)*?</section>[ \t]*\n?", re.S)


def cut_subscribe_js(text):
    start = text.find("var subForm = document.getElementById('subscribeForm');")
    if start == -1:
        return text
    if_pos = text.find("if (subForm) {", start)
    if if_pos == -1:
        return text
    i = text.index("{", if_pos)
    depth = 0
    while i < len(text):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                break
        i += 1
    line_start = text.rfind("\n", 0, start) + 1
    return text[:line_start] + text[i + 1:].lstrip(" \t").lstrip("\n")


def remove_fake_subscribe(files):
    changed = []
    for f in files:
        text = read(f)
        new = cut_subscribe_js(SUB_SECTION.sub("", text))
        if new != text:
            f.write_text(new, encoding="utf-8")
            changed.append(f)
    return changed


def make_ads_txt():
    ads = Path("ads.txt")
    line = f"google.com, {PUB_ID}, DIRECT, f08c47fec0942fa0\n"
    if ads.exists() and PUB_ID in read(ads):
        return False
    with ads.open("a", encoding="utf-8") as fh:
        fh.write(line)
    return True


def patch_privacy():
    p = Path("privacy.html")
    if not p.exists():
        return "privacy.html not found, skipped"
    text = read(p)
    if PRIVACY_MARKER in text:
        return "privacy.html already patched"
    for tag in ("</main>", "</article>", "</body>"):
        if tag in text:
            text = text.replace(tag, PRIVACY_BLOCK + tag, 1)
            p.write_text(text, encoding="utf-8")
            return "privacy.html patched"
    return "privacy.html has no place to insert, skipped"


def find_broken_links(files):
    broken = []
    pattern = re.compile(r'href="([^"#?:]+\.html)"')
    for f in files:
        for link in pattern.findall(read(f)):
            if link.startswith("//"):
                continue
            target = (f.parent / link).resolve() if not link.startswith("/") else (Path(".") / link.lstrip("/")).resolve()
            if not target.exists():
                broken.append((str(f), link))
    return broken


def main():
    files = [
        p for p in Path(".").rglob("*.html")
        if ".git" not in p.parts and "node_modules" not in p.parts
    ]

    cleaned = remove_adcash(files)
    print(f"Adcash removed from {len(cleaned)} file(s)")
    for f in cleaned:
        print("  fixed:", f)

    subs = remove_fake_subscribe(files)
    print(f"Fake subscribe form removed from {len(subs)} file(s)")
    for f in subs:
        print("  fixed:", f)

    print("ads.txt:", "created" if make_ads_txt() else "already OK")
    print(patch_privacy())

    left = [f for f in files if re.search(r"adcash|aclib|acscdn", read(f), re.I)]
    if left:
        print("\nAdcash still found in:")
        for f in left:
            print("  ", f)

    broken = find_broken_links(files)
    if broken:
        print(f"\nBroken internal links ({len(broken)}), fix or remove these by hand:")
        for src, link in sorted(set(broken)):
            print(f"  {src} -> {link}")
    else:
        print("\nNo broken internal .html links")


if __name__ == "__main__":
    main()
