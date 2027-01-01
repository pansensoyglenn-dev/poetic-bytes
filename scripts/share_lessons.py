#!/usr/bin/env python3
"""Share Poetic Bytes lessons to a Facebook Page, one or a few per run.

Reads sitemap.xml, picks lessons that were never shared, builds a short post
from each page's own title and description, and posts it with the page link.
Remembers what it shared in scripts/shared_state.json so nothing repeats.

Environment variables
  FB_TARGETS_JSON             optional secret: {"fb_01": {"page_id": "...", "token": "..."}, ...}
                              used with scripts/targets.json (only targets with "enabled": true)
  FB_PAGE_ID, FB_PAGE_TOKEN   single Page fallback when no targets are enabled
  SITE_URL                    default https://poetic-bytes.pages.dev
  POSTS_PER_RUN               default 1
  DRY_RUN                     "1" = print only, post nothing, save nothing
"""
import json
import os
import random
import re
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path

SITE = os.environ.get("SITE_URL", "https://poetic-bytes.pages.dev").rstrip("/")
STATE = Path(os.environ.get("STATE_FILE", "scripts/shared_state.json"))
PER_RUN = int(os.environ.get("POSTS_PER_RUN", "1"))
DRY = os.environ.get("DRY_RUN", "") == "1"
SKIP = {"/", "/index.html", "/contact.html", "/cookie.html", "/privacy.html", "/terms.html",
        "/disclaimer.html", "/about.html", "/sitemap.html", "/accessibility.html", "/daily-submit.html"}
UA = {"User-Agent": "PoeticBytesSharer/1.0"}

OPENERS = [
    "New on Poetic Bytes, free and explained line by line:",
    "A Python lesson you can run right in your browser:",
    "Learning Python? Try this one:",
    "Today's free Python lesson:",
]
TAGS = "#Python #LearnPython #Coding #Programming #PoeticBytes"


def get(url, timeout=30):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


class Meta(HTMLParser):
    def __init__(self):
        super().__init__()
        self.title, self.desc, self._in_title = "", "", False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "title":
            self._in_title = True
        elif tag == "meta" and (a.get("name") or "").lower() == "description":
            self.desc = a.get("content") or ""

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False

    def handle_data(self, data):
        if self._in_title:
            self.title += data


def sitemap_urls():
    root = ET.fromstring(get(f"{SITE}/sitemap.xml"))
    urls = [e.text.strip() for e in root.iter() if e.tag.endswith("loc") and e.text]
    keep = []
    for u in urls:
        # Cloudflare Pages lists lessons without ".html", so compare page names.
        name = urllib.parse.urlparse(u).path.strip("/").removesuffix(".html")
        if name and f"/{name}.html" not in SKIP and not name.startswith("google"):
            keep.append(u)
    return keep


def build_post(url):
    m = Meta()
    m.feed(get(url))
    title = re.sub(r"\s*[|–-]\s*Poetic Bytes.*$", "", m.title.strip()) or url
    desc = re.sub(r"\s+", " ", m.desc).strip()
    if len(desc) > 220:
        desc = desc[:217].rsplit(" ", 1)[0] + "..."
    lines = [random.choice(OPENERS), "", title]
    if desc:
        lines += ["", desc]
    lines += ["", url, "", TAGS]
    return title, "\n".join(lines)


def post_facebook(message, link, page, token):
    data = urllib.parse.urlencode({"message": message, "link": link, "access_token": token}).encode()
    req = urllib.request.Request(f"https://graph.facebook.com/v21.0/{page}/feed", data=data, headers=UA)
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode()).get("id", "posted")


def load_targets():
    """Enabled Facebook targets with credentials; falls back to one Page from env."""
    secrets = {}
    try:
        secrets = json.loads(os.environ.get("FB_TARGETS_JSON", "") or "{}")
    except ValueError:
        print("Warning: FB_TARGETS_JSON is not valid JSON")
    found = []
    tfile = Path(os.environ.get("TARGETS_FILE", "scripts/targets.json"))
    if tfile.exists():
        for t in json.loads(tfile.read_text()).get("facebook_targets", []):
            if not t.get("enabled"):
                continue
            c = secrets.get(t.get("target_id"), {})
            if c.get("page_id") and c.get("token"):
                found.append({"id": t["target_id"], "label": t.get("label", t["target_id"]),
                              "page": c["page_id"], "token": c["token"],
                              "per_run": int(t.get("posts_per_run", PER_RUN))})
    if not found and os.environ.get("FB_PAGE_ID") and os.environ.get("FB_PAGE_TOKEN"):
        found.append({"id": "fb_default", "label": "Default Page", "page": os.environ["FB_PAGE_ID"],
                      "token": os.environ["FB_PAGE_TOKEN"], "per_run": PER_RUN})
    return found


def main():
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    state.setdefault("by_target", {})
    for old_url, info in state.pop("shared", {}).items():      # migrate older state
        state["by_target"].setdefault("fb_default", {})[old_url] = info
    urls = sitemap_urls()
    targets = load_targets() or ([{"id": "preview", "label": "Preview", "page": "", "token": "", "per_run": PER_RUN}] if DRY else [])
    if not targets:
        print("No Facebook target is set up yet, so nothing was posted. Enable one in scripts/targets.json and add FB_TARGETS_JSON, "
                 "or set FB_PAGE_ID and FB_PAGE_TOKEN. Use DRY_RUN=1 to preview.")
        return
    used = set()                      # a different lesson for every target in one run
    done = 0
    for t in targets:
        sent = state["by_target"].setdefault(t["id"], {})
        todo = [u for u in urls if u not in sent and u not in used]
        random.shuffle(todo)
        print(f"[{t['label']}] {len(todo)} lesson(s) not shared yet")
        for url in todo[:t["per_run"]]:
            used.add(url)
            title, message = build_post(url)
            print("-" * 40 + "\n" + message)
            if DRY:
                continue
            try:
                sent[url] = {"post": post_facebook(message, url, t["page"], t["token"]), "title": title,
                             "at": datetime.now(timezone.utc).isoformat()}
                done += 1
                time.sleep(3)
            except Exception as e:
                print(f"[{t['label']}] FAILED {url}: {e}")
    if not DRY:
        STATE.parent.mkdir(parents=True, exist_ok=True)
        STATE.write_text(json.dumps(state, indent=2))
    print(f"\nShared {done} post(s)." if not DRY else "\nDry run - nothing posted.")


if __name__ == "__main__":
    main()
