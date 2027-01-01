#!/usr/bin/env python3
"""
AdSense Readiness Audit
-----------------------
Crawls your site and checks the most common reasons Google AdSense rejects
a site ("Low value content", "Site navigation", "Policy violation", etc.).

Usage:
    python adsense_audit.py https://poetic-bytes.vercel.app
    python adsense_audit.py https://poetic-bytes.vercel.app --max-pages 60

Only the Python standard library is used (no installs needed).
Writes a full report to adsense_audit_report.md
"""

import argparse
import hashlib
import re
import sys
import time
from collections import Counter, deque
from html.parser import HTMLParser
from urllib.error import HTTPError, URLError
from urllib.parse import urldefrag, urljoin, urlparse
from urllib.request import Request, urlopen
from urllib.robotparser import RobotFileParser

UA = "Mozilla/5.0 (compatible; AdSenseAudit/1.0)"
PLACEHOLDER_PHRASES = [
    "coming soon", "under construction", "lorem ipsum", "page not found",
    "work in progress", "stay tuned", "no content yet",
]
POLICY_KEYS = {
    "privacy": ["privacy"],
    "about": ["about"],
    "contact": ["contact"],
    "terms": ["terms", "disclaimer"],
}
MIN_WORDS_THIN = 150      # below this a page is "thin"
MIN_WORDS_GOOD = 400      # AdSense reviewers like substantial pages


class Finding:
    def __init__(self, level, area, msg, fix=""):
        self.level, self.area, self.msg, self.fix = level, area, msg, fix


FINDINGS = []


def add(level, area, msg, fix=""):
    FINDINGS.append(Finding(level, area, msg, fix))


# ---------------------------------------------------------------- fetching
def fetch(url, timeout=15):
    req = Request(url, headers={"User-Agent": UA, "Accept": "text/html,*/*"})
    try:
        with urlopen(req, timeout=timeout) as r:
            raw = r.read(2_000_000)
            charset = r.headers.get_content_charset() or "utf-8"
            return r.status, dict(r.headers), raw.decode(charset, "replace"), r.geturl()
    except HTTPError as e:
        return e.code, dict(e.headers or {}), "", url
    except (URLError, TimeoutError, OSError) as e:
        return 0, {}, "", f"{url} ({e})"


# ---------------------------------------------------------------- parsing
class PageParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title = ""
        self._in_title = False
        self._skip = 0
        self.meta = {}
        self.links = []          # (href, text)
        self._cur_link = None
        self.h1 = 0
        self.imgs = 0
        self.imgs_no_alt = 0
        self.text_parts = []
        self.prose_parts = []    # text outside code samples
        self._code = 0
        self.has_adcode = False
        self.lang = None
        self.has_viewport = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("pre", "code", "textarea"):
            self._code += 1
        if tag == "html":
            self.lang = a.get("lang")
        elif tag == "title":
            self._in_title = True
        elif tag in ("script", "style", "noscript"):
            self._skip += 1
            src = (a.get("src") or "") + (a.get("data-ad-client") or "")
            if "adsbygoogle" in src or "pagead2" in src:
                self.has_adcode = True
        elif tag == "meta":
            name = (a.get("name") or a.get("property") or "").lower()
            if name:
                self.meta[name] = a.get("content", "")
            if name == "viewport":
                self.has_viewport = True
            if name == "google-adsense-account":
                self.has_adcode = True
        elif tag == "a" and a.get("href"):
            self._cur_link = [a["href"], ""]
        elif tag == "h1":
            self.h1 += 1
        elif tag == "img":
            self.imgs += 1
            if not (a.get("alt") or "").strip():
                self.imgs_no_alt += 1
        elif tag == "ins" and "adsbygoogle" in (a.get("class") or ""):
            self.has_adcode = True

    def handle_endtag(self, tag):
        if tag in ("pre", "code", "textarea"):
            self._code = max(0, self._code - 1)
        if tag == "title":
            self._in_title = False
        elif tag in ("script", "style", "noscript"):
            self._skip = max(0, self._skip - 1)
        elif tag == "a" and self._cur_link:
            self.links.append(tuple(self._cur_link))
            self._cur_link = None

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        if self._skip:
            if "adsbygoogle" in data or "pagead2" in data:
                self.has_adcode = True
            return
        if self._cur_link is not None:
            self._cur_link[1] += data
        self.text_parts.append(data)
        if not self._code:
            self.prose_parts.append(data)

    @property
    def text(self):
        return re.sub(r"\s+", " ", " ".join(self.text_parts)).strip()


# ---------------------------------------------------------------- crawl
def normalize(url):
    """Drop #fragments and treat /index.html as /."""
    url = re.sub(r"/index\.html$", "/", urldefrag(url)[0])
    return url + "/" if urlparse(url).path == "" else url


def sitemap_urls(base):
    st, _, body, _ = fetch(base + "/sitemap.xml")
    if st != 200:
        return []
    host = urlparse(base).netloc
    urls = re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", body)
    return [normalize(u) for u in urls
            if urlparse(u).netloc == host and not u.endswith(".xml")]


def fmt(paths, n=8):
    shown = ", ".join(paths[:n])
    return shown + (f" ... (+{len(paths) - n} more)" if len(paths) > n else "")


def crawl(start, max_pages):
    host = urlparse(start).netloc
    base = f"{urlparse(start).scheme}://{host}"
    from_map = sitemap_urls(base)
    print(f"  Sitemap URLs to check: {len(from_map)}")
    seen, queue, pages = set(), deque([normalize(start)] + from_map), {}
    while queue and len(pages) < max_pages:
        url = normalize(queue.popleft())
        if url in seen:
            continue
        seen.add(url)
        status, headers, body, final = fetch(url)
        if "text/html" not in headers.get("Content-Type", "text/html") and status == 200:
            continue
        p = PageParser()
        if body:
            try:
                p.feed(body)
            except Exception:
                pass
        pages[url] = {"status": status, "parser": p, "body": body, "final": final}
        for href, _ in p.links:
            nxt = normalize(urljoin(url, href))
            u = urlparse(nxt)
            if u.scheme in ("http", "https") and u.netloc == host and nxt not in seen:
                if not re.search(r"\.(png|jpe?g|gif|svg|webp|pdf|zip|mp4|css|js|ico)$", u.path, re.I):
                    queue.append(nxt)
        time.sleep(0.2)
    return pages


# ---------------------------------------------------------------- checks
def check_site(start, pages):
    u = urlparse(start)
    base = f"{u.scheme}://{u.netloc}"

    # HTTPS
    if u.scheme != "https":
        add("HIGH", "Security", "Site is not served over HTTPS.", "Enable HTTPS (Vercel/Cloudflare do this by default).")

    # Free subdomain
    if re.search(r"\.(vercel\.app|pages\.dev|netlify\.app|github\.io|workers\.dev|onrender\.com)$", u.netloc):
        add("MEDIUM", "Domain",
            f"{u.netloc} is a free hosting subdomain. You don't own the root domain, "
            "and reviewers often treat these sites as lower trust.",
            "Buy a custom domain (e.g. poeticbytes.com) and point it at Vercel. "
            "Many publishers report approval is much easier on their own domain.")

    # robots.txt
    st, _, body, _ = fetch(base + "/robots.txt")
    if st == 200 and body:
        rp = RobotFileParser()
        rp.parse(body.splitlines())
        if not rp.can_fetch("Mediapartners-Google", base + "/"):
            add("HIGH", "Crawling", "robots.txt blocks Google's AdSense crawler (Mediapartners-Google).",
                "Remove the Disallow rule for Mediapartners-Google / or for '/'.")
        if not rp.can_fetch("Googlebot", base + "/"):
            add("HIGH", "Crawling", "robots.txt blocks Googlebot from the homepage.", "Fix robots.txt.")
    else:
        add("LOW", "Crawling", "No robots.txt found.", "Add one that allows crawling and lists your sitemap.")

    # sitemap
    st, _, body, _ = fetch(base + "/sitemap.xml")
    if st != 200:
        add("LOW", "Indexing", "No /sitemap.xml found.", "Create and submit a sitemap in Search Console.")
    else:
        n = len(re.findall(r"<loc>", body))
        print(f"  sitemap.xml lists {n} URLs")

    # ads.txt
    st, _, body, _ = fetch(base + "/ads.txt")
    if st != 200 or "google.com" not in body:
        add("LOW", "ads.txt", "No valid /ads.txt found (not required before approval, but needed after).",
            "After approval, add the exact line AdSense gives you to /ads.txt.")

    # policy pages
    all_links = []
    for url, d in pages.items():
        for href, text in d["parser"].links:
            all_links.append((urljoin(url, href).lower(), text.strip().lower()))
    for key, words in POLICY_KEYS.items():
        found = any(any(w in href or w in text for w in words) for href, text in all_links)
        if not found:
            lvl = "HIGH" if key in ("privacy", "about", "contact") else "LOW"
            add(lvl, "Required pages", f"No link to a '{key}' page was found anywhere on the site.",
                f"Create a real {key} page and link it from the footer of every page.")


def check_pages(pages):
    titles, hashes = {}, {}
    agg = {k: [] for k in ("noindex", "viewport", "title", "desc", "h1", "lang")}
    word_counts = {}
    placeholder_pages, thin_pages, broken = [], [], []

    for url, d in pages.items():
        p, st = d["parser"], d["status"]
        path = urlparse(url).path or "/"
        if st == 0 or st >= 400:
            broken.append((url, st))
            continue
        # noindex pages are not reviewed; redirected addresses are counted at their destination
        if "noindex" in p.meta.get("robots", "").lower():
            continue
        if normalize(d["final"]) != url:
            continue
        text = p.text
        words = len(text.split())
        word_counts[url] = words
        titles.setdefault(p.title.strip(), []).append(path)
        if words >= 100:  # compare a middle chunk so shared headers/menus don't count
            mid = len(text) // 2
            key = hashlib.md5(text[mid:mid + 400].lower().encode()).hexdigest()
            hashes.setdefault(key, []).append(path)
        prose = re.sub(r"\s+", " ", " ".join(p.prose_parts)).strip()
        low = prose.lower()

        hits = [ph for ph in PLACEHOLDER_PHRASES if ph in low]
        if hits:
            i = low.find(hits[0])
            snippet = prose[max(0, i - 40): i + 60].replace("\n", " ")
            placeholder_pages.append((path, hits, snippet))
        if words < MIN_WORDS_THIN:
            thin_pages.append((path, words))

        if not p.has_viewport:
            agg["viewport"].append(path)
        if not p.title.strip():
            agg["title"].append(path)
        if not p.meta.get("description"):
            agg["desc"].append(path)
        if p.h1 == 0:
            agg["h1"].append(path)
        if not p.lang:
            agg["lang"].append(path)

    msgs = {
        "noindex": ("HIGH", "Indexing", "have a noindex tag", "Remove noindex from pages you want reviewed."),
        "viewport": ("MEDIUM", "Mobile", "have no viewport meta tag",
                     '<meta name="viewport" content="width=device-width, initial-scale=1">'),
        "title": ("MEDIUM", "SEO", "have no <title>", "Give every page a unique, descriptive title."),
        "desc": ("LOW", "SEO", "have no meta description", "Add a 120-155 character description."),
        "h1": ("LOW", "Structure", "have no <h1>", "Use exactly one H1 per page."),
        "lang": ("LOW", "Structure", "have no lang attribute on <html>", '<html lang="en">'),
    }
    for k, paths in agg.items():
        if paths:
            lvl, area, what, fix = msgs[k]
            add(lvl, area, f"{len(paths)} page(s) {what}: {fmt(paths)}", fix)

    if broken:
        bad = {u for u, _ in broken}
        sources = {}
        for url, d in pages.items():
            for href, _t in d["parser"].links:
                target = normalize(urljoin(url, href))
                if target in bad:
                    sources.setdefault(target, set()).add(urlparse(url).path or "/")
        lines = []
        for u, s in broken:
            src = sorted(sources.get(u, []))
            lines.append(f"\n  - {urlparse(u).path} ({s}) linked from: {fmt(src, 6) if src else 'sitemap only'}")
        add("HIGH", "Navigation", f"{len(broken)} broken internal URLs:" + "".join(lines),
            "Either build these pages or remove/hide the links pointing to them. "
            "Broken navigation is a common 'site not ready' cause.")

    if placeholder_pages:
        sample = " | ".join(f"{pth}: \"...{sn}...\"" for pth, h, sn in placeholder_pages[:6])
        add("HIGH", "Low-value content",
            f"{len(placeholder_pages)} page(s) contain placeholder text such as 'Coming soon' / 'Under construction': {sample}",
            "AdSense rejects sites that look unfinished. Hide, noindex, or remove unfinished "
            "lessons/cards until they are real pages.")

    if thin_pages:
        sample = ", ".join(f"{pth} ({w}w)" for pth, w in thin_pages[:8])
        add("HIGH" if len(thin_pages) > len(word_counts) / 2 else "MEDIUM", "Low-value content",
            f"{len(thin_pages)} of {len(word_counts)} pages have under {MIN_WORDS_THIN} words: {sample}",
            "Each lesson should have original explanatory text (aim for 500+ words), not just code + a runner.")

    for t, paths in titles.items():
        if t and len(paths) > 1:
            add("MEDIUM", "Duplicate content",
                f"Title '{t[:70]}' is used on {len(paths)} pages: {fmt(paths)}",
                "Give every page a unique title.")
    for paths in hashes.values():
        if len(paths) > 1:
            add("MEDIUM", "Duplicate content",
                f"Pages with identical body text: {fmt(paths)}", "Make each page's content unique.")

    if len(word_counts) < 15:
        add("HIGH", "Low-value content",
            f"Only {len(word_counts)} crawlable pages found. Sites with too few pages are often rejected as 'low value'.",
            "Publish at least 15-30 substantial, original pages before applying.")

    avg = sum(word_counts.values()) / max(1, len(word_counts))
    print(f"  Pages crawled: {len(pages)}  |  avg words/page: {avg:.0f}")
    if avg < MIN_WORDS_GOOD:
        add("MEDIUM", "Low-value content", f"Average page length is only {avg:.0f} words.",
            f"Aim for {MIN_WORDS_GOOD}+ words of original teaching text per lesson.")

    return word_counts


def check_ad_code(pages):
    ok_pages = {u: d for u, d in pages.items() if d["status"] == 200}
    legal = {"/contact.html", "/cookies.html", "/privacy.html", "/terms.html", "/disclaimer.html",
             "/sitemap.html", "/accessibility.html", "/portal.html"}
    missing = [(urlparse(u).path or "/") for u, d in ok_pages.items()
               if not d["parser"].has_adcode and (urlparse(u).path or "/") not in legal]
    n = len(ok_pages) - len(missing)
    if missing and n:
        add("LOW", "AdSense code",
            f"AdSense code missing on {len(missing)} of {len(ok_pages)} pages: {fmt(missing, 15)}",
            "Add the same AdSense <script> to the <head> of these pages.")
        return
    if n == 0:
        add("MEDIUM", "AdSense code",
            "AdSense verification code/meta tag not detected on any crawled page.",
            "Place the AdSense <script> (or meta google-adsense-account) in the <head> of every page, esp. index.html.")


# ---------------------------------------------------------------- report
def report(start):
    order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
    FINDINGS.sort(key=lambda f: order[f.level])
    lines = [f"# AdSense Readiness Report\n\nSite: {start}\n"]
    counts = Counter(f.level for f in FINDINGS)
    lines.append(f"**HIGH: {counts['HIGH']}  |  MEDIUM: {counts['MEDIUM']}  |  LOW: {counts['LOW']}**\n")
    if not FINDINGS:
        lines.append("No common problems detected. Check the AdSense policy center for manual-review reasons.\n")
    for f in FINDINGS:
        lines.append(f"### [{f.level}] {f.area}\n{f.msg}\n\n> Fix: {f.fix}\n")
    lines.append(
        "\n---\nNote: this script finds the *common* causes. Google makes the final decision "
        "and only shows the exact reason in your AdSense account (Sites / Policy center). "
        "Fix the HIGH items first, then press Resubmit.\n")
    text = "\n".join(lines)
    with open("adsense_audit_report.md", "w", encoding="utf-8") as fh:
        fh.write(text)
    return text


def main():
    ap = argparse.ArgumentParser(description="Audit a site for common AdSense rejection reasons.")
    ap.add_argument("url", nargs="?", default="https://poetic-bytes.vercel.app",
                    help="site to audit")
    ap.add_argument("--max-pages", type=int, default=150)
    args = ap.parse_args()
    start = args.url if args.url.startswith("http") else "https://" + args.url

    print(f"Crawling {start} (up to {args.max_pages} pages)...")
    pages = crawl(start, args.max_pages)
    if not pages or all(d["status"] != 200 for d in pages.values()):
        print("Could not load the site. Check the URL / your connection.")
        for u, d in list(pages.items())[:5]:
            print(f"  status={d['status']}  {d['final']}")
        print("  status=0 means no connection/timeout; 403/429 means the site blocked the crawler.")
        sys.exit(1)
    check_site(start, pages)
    check_pages(pages)
    check_ad_code(pages)
    print("\n" + report(start))
    print("Saved: adsense_audit_report.md")


if __name__ == "__main__":
    main()
