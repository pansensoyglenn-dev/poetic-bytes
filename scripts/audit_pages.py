import argparse
import csv
import time
from urllib.parse import urlparse
import xml.etree.ElementTree as ET

from bs4 import BeautifulSoup
import requests

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; SiteAuditBot/1.0; +https://poetic-bytes.vercel.app)"
}


def fetch_sitemap_urls(sitemap_url: str) -> list[str]:
    resp = requests.get(sitemap_url, headers=HEADERS, timeout=20)
    resp.raise_for_status()

    root = ET.fromstring(resp.content)
    # Handle standard XML namespaces in sitemaps
    urls = []
    for elem in root.iter():
        if elem.tag.endswith("loc") and elem.text:
            urls.append(elem.text.strip())
    return urls


def audit_url(url: str) -> dict:
    try:
        resp = requests.get(url, headers=HEADERS, timeout=20, allow_redirects=True)
        x_robots = resp.headers.get("X-Robots-Tag", "")
        content_type = resp.headers.get("Content-Type", "")

        soup = BeautifulSoup(resp.text, "html.parser")
        title = (soup.title.string or "").strip() if soup.title else ""

        meta_robots_tag = soup.find("meta", attrs={"name": lambda v: v and v.lower() == "robots"})
        meta_robots = (meta_robots_tag.get("content") or "").strip() if meta_robots_tag else ""

        canonical_tag = soup.find("link", rel=lambda v: v and "canonical" in v.lower())
        canonical = (canonical_tag.get("href") or "").strip() if canonical_tag else ""

        # Count visible words in body
        body = soup.body
        text_words = body.get_text(" ", strip=True).split() if body else []
        word_count = len(text_words)

        # Count internal links
        domain = urlparse(url).netloc
        internal_links = 0
        for a in soup.find_all("a", href=True):
            href = a["href"].strip()
            parsed = urlparse(href)
            if not parsed.netloc or parsed.netloc == domain:
                internal_links += 1

        noindex = (
            "noindex" in x_robots.lower()
            or "noindex" in meta_robots.lower()
        )

        return {
            "url": url,
            "final_url": resp.url,
            "status_code": resp.status_code,
            "content_type": content_type.split(";")[0],
            "noindex": noindex,
            "meta_robots": meta_robots,
            "x_robots_tag": x_robots,
            "canonical": canonical,
            "title": title,
            "word_count": word_count,
            "internal_links": internal_links,
            "error": "",
        }
    except requests.RequestException as exc:
        return {
            "url": url,
            "final_url": "",
            "status_code": "",
            "content_type": "",
            "noindex": "",
            "meta_robots": "",
            "x_robots_tag": "",
            "canonical": "",
            "title": "",
            "word_count": 0,
            "internal_links": 0,
            "error": str(exc),
        }


def main() -> None:
    parser = argparse.ArgumentParser(description="Audit URLs for SEO and indexability signals.")
    parser.add_argument("--sitemap", required=True, help="Full URL to sitemap.xml")
    parser.add_argument("--output", default="audit_report.csv", help="Output CSV path")
    parser.add_argument("--delay", type=float, default=0.25, help="Delay between requests in seconds")
    args = parser.parse_args()

    urls = fetch_sitemap_urls(args.sitemap)
    print(f"Found {len(urls)} URLs in {args.sitemap}")

    fieldnames = [
        "url",
        "final_url",
        "status_code",
        "content_type",
        "noindex",
        "meta_robots",
        "x_robots_tag",
        "canonical",
        "title",
        "word_count",
        "internal_links",
        "error",
    ]

    with open(args.output, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()

        for i, url in enumerate(urls, start=1):
            row = audit_url(url)
            writer.writerow(row)
            print(f"[{i}/{len(urls)}] {url} -> status={row['status_code']} words={row['word_count']}")
            time.sleep(args.delay)

    print(f"Saved report to {args.output}")


if __name__ == "__main__":
    main()
