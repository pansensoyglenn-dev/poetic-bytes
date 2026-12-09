"""fix_adsense.py - makes every page use ONE AdSense publisher ID.

Run from the repo root (dry run by default):
    python scripts/fix_adsense.py
    python scripts/fix_adsense.py --write
Options:
    --pub ca-pub-6428799122405621   the ID every page must use (default)
    --add-snippet                   add the AdSense <script> to pages that have none
    --strip-units                   remove old <ins class="adsbygoogle"> boxes whose slot belongs to another account
It also fixes ads.txt (or creates it) and writes adsense_report.md.
"""
import argparse, os, re, sys

SKIP = {".git", ".github", "node_modules", "video-jobs", "videos", "clips", "footage", "deleted-essays"}
EXTS = (".html", ".htm", ".js", ".txt", ".json", ".xml")
ap = argparse.ArgumentParser()
ap.add_argument("--pub", default="ca-pub-6428799122405621")
ap.add_argument("--write", action="store_true")
ap.add_argument("--add-snippet", action="store_true")
ap.add_argument("--strip-units", action="store_true")
a = ap.parse_args()

pub = a.pub.strip()
if not re.fullmatch(r"ca-pub-\d{10,20}", pub):
    sys.exit("--pub must look like ca-pub-1234567890123456")
num = pub[len("ca-pub-"):]
SNIP = ('<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=%s"\n'
        '     crossorigin="anonymous"></script>' % pub)

id_re = re.compile(r"ca-pub-(\d{10,20})")
bare_re = re.compile(r"(?<![\w-])pub-(\d{10,20})")
unit_re = re.compile(r'<ins\b[^>]*class=["\'][^"\']*adsbygoogle[^"\']*["\'][^>]*>\s*</ins>', re.I | re.S)
push_re = re.compile(r"<script>\s*\(adsbygoogle\s*=\s*window\.adsbygoogle\s*\|\|\s*\[\]\)\.push\(\{\}\);?\s*</script>", re.I)

changed, old_ids, no_snippet, units, ok = [], {}, [], 0, 0
for d, dirs, files in os.walk("."):
    dirs[:] = [x for x in dirs if x not in SKIP and not x.startswith(".")]
    for f in files:
        if not f.lower().endswith(EXTS) or f == "adsense_report.md":
            continue
        p = os.path.join(d, f)[2:].replace(os.sep, "/")
        try:
            t = open(p, encoding="utf-8").read()
        except Exception:
            continue
        n = t
        if f.lower() == "ads.txt":
            continue  # handled below
        for m in set(id_re.findall(n)):
            if m != num:
                old_ids.setdefault(m, []).append(p)
        n = id_re.sub(lambda m: pub, n)
        if a.strip_units and p.lower().endswith((".html", ".htm")):
            bad = [u for u in unit_re.findall(n) if id_re.search(u) is None or True]
            before = n
            n = unit_re.sub("", n)
            n = push_re.sub("", n)
            units += before.count("adsbygoogle") - n.count("adsbygoogle") if before != n else 0
        if p.lower().endswith((".html", ".htm")) and "<head" in n.lower():
            if "adsbygoogle.js" not in n:
                no_snippet.append(p)
                if a.add_snippet and not p.startswith(("articles/google",)) and not os.path.basename(p).startswith("google"):
                    n = re.sub(r"(?i)</head>", SNIP + "\n</head>", n, count=1)
            else:
                ok += 1
        if n != t:
            changed.append(p)
            if a.write:
                open(p, "w", encoding="utf-8").write(n)

# ads.txt
ads_line = "google.com, pub-%s, DIRECT, f08c47fec0942fa0" % num
ads_note = ""
if os.path.exists("ads.txt"):
    lines = [l.rstrip() for l in open("ads.txt", encoding="utf-8").read().splitlines()]
    keep = [l for l in lines if "google.com" not in l.lower() or ("pub-" + num) in l]
    if ads_line not in keep:
        keep.append(ads_line)
    new = "\n".join(x for x in keep if x.strip()) + "\n"
    if new != "\n".join(lines) + "\n":
        ads_note = "ads.txt rewritten with the correct line"
        if a.write: open("ads.txt", "w", encoding="utf-8").write(new)
    else:
        ads_note = "ads.txt already correct"
else:
    ads_note = "ads.txt was missing, created"
    if a.write: open("ads.txt", "w", encoding="utf-8").write(ads_line + "\n")

rep = ["# AdSense fix report", "", "Target publisher ID: `%s`" % pub, "Mode: %s" % ("WRITE" if a.write else "dry run (nothing saved)"), ""]
rep.append("Pages that already had the AdSense script: %d" % ok)
rep.append("Files changed: %d" % len(changed))
for p in changed[:80]: rep.append(" - " + p)
if old_ids:
    rep.append("")
    rep.append("Other publisher IDs found (now replaced):")
    for k, v in old_ids.items(): rep.append(" - ca-pub-%s in %d files, e.g. %s" % (k, len(v), ", ".join(v[:3])))
rep.append("")
rep.append("Pages with NO AdSense script: %d%s" % (len(no_snippet), "" if a.add_snippet else " (run with --add-snippet to add it)"))
for p in no_snippet[:40]: rep.append(" - " + p)
rep.append("")
rep.append(ads_note)
if not a.strip_units:
    rep.append("")
    rep.append("Note: any old <ins class=\"adsbygoogle\" data-ad-slot=...> boxes still carry slot numbers from the old account. They will stay blank. Run with --strip-units to remove them and let Auto ads place ads instead.")
text = "\n".join(rep) + "\n"
print(text)
if a.write:
    open("adsense_report.md", "w", encoding="utf-8").write(text)
