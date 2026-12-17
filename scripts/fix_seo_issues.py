import argparse
import re
from pathlib import Path
import xml.etree.ElementTree as ET

BASE_URL = "https://poetic-bytes.vercel.app"

# Pages whose canonical pointed elsewhere in the audit report
SKIP_SITEMAP_SLUGS = {
    "automation.html",
    "flask-app.html",
}

# Off-topic pages relative to the core Python site (set INCLUDE_OFF_TOPIC = True to keep them)
OFF_TOPIC_SLUGS = {
    "portal-chain-that-binds.html",
    "visayan-origins.html",
}
INCLUDE_OFF_TOPIC = False

# Pages flagged with 0-11 internal links in the audit report
LOW_LINK_SLUGS = {
    "linear-equation.html",
    "portal-chain-that-binds.html",
    "python-letters-to-my-future-self-app.html",
    "python-sibugay-buyers-gui.html",
    "python-tkinter-temperature-converter.html",
    "playground.html",
    "quadratic-equation.html",
    "visayan-origins.html",
    "flower.html",
}

HUB_LINKS = [
    ("Home", "/"),
    ("Python for Beginners", "/beginners.html"),
    ("Python Basics", "/python-basics.html"),
    ("Python Functions", "/python-functions.html"),
    ("Python Classes & OOP", "/python-classes.html"),
    ("All Lessons (Sitemap)", "/sitemap.html"),
]


def clean_title_text(title: str) -> str:
    # Collapse repeated "in Python" phrases such as "Automation in Python in Python"
    cleaned = re.sub(
        r"\b(in Python)(?:\s+\1\b)+",
        r"\1",
        title,
        flags=re.IGNORECASE,
    )
    return re.sub(r"\s{2,}", " ", cleaned).strip()


def ensure_meta_and_canonical(html: str, filename: str) -> tuple[str, bool]:
    changed = False
    canonical_url = "/" if filename == "index.html" else f"/{filename}"
    full_canonical = f"{BASE_URL}{canonical_url}"

    has_meta_robots = re.search(
        r'<meta\s+[^>]*name=["\']robots["\'][^>]*>',
        html,
        flags=re.IGNORECASE,
    ) is not None

    has_canonical = re.search(
        r'<link\s+[^>]*rel=["\']canonical["\'][^>]*>',
        html,
        flags=re.IGNORECASE,
    ) is not None

    insertions = []
    if not has_meta_robots:
        insertions.append('  <meta name="robots" content="index, follow">')
    if not has_canonical:
        insertions.append(f'  <link rel="canonical" href="{full_canonical}">')

    if insertions:
        block = "\n".join(insertions) + "\n"
        if re.search(r"</head>", html, flags=re.IGNORECASE):
            html = re.sub(r"</head>", f"{block}</head>", html, count=1, flags=re.IGNORECASE)
            changed = True

    return html, changed


def fix_title_tag(html: str) -> tuple[str, bool]:
    def _replace(match: re.Match) -> str:
        open_tag, inner, close_tag = match.group(1), match.group(2), match.group(3)
        fixed = clean_title_text(inner)
        return f"{open_tag}{fixed}{close_tag}"

    new_html, count = re.subn(
        r"(<title[^>]*>)(.*?)(</title>)",
        _replace,
        html,
        count=1,
        flags=re.IGNORECASE | re.DOTALL,
    )
    return new_html, count > 0 and new_html != html


def ensure_navigation_links(html: str, filename: str) -> tuple[str, bool]:
    if filename not in LOW_LINK_SLUGS:
        return html, False
    if 'id="poetic-bytes-nav-links"' in html:
        return html, False

    links_html = " · ".join(
        f'<a href="{href}">{label}</a>' for label, href in HUB_LINKS
    )
    nav_block = (
        '\n<nav id="poetic-bytes-nav-links" aria-label="Site navigation" '
        'style="margin:2rem 0;padding:1rem;border-top:1px solid #e5e7eb;">'
        f"<p><strong>Explore Poetic Bytes:</strong> {links_html}</p>"
        "</nav>\n"
    )

    if re.search(r"</body>", html, flags=re.IGNORECASE):
        new_html = re.sub(
            r"</body>",
            f"{nav_block}</body>",
            html,
            count=1,
            flags=re.IGNORECASE,
        )
        return new_html, True
    return html, False


def should_exclude_from_sitemap(loc_url: str) -> bool:
    slug = loc_url.rstrip("/").split("/")[-1]
    if not slug:
        slug = "index.html"
    if slug in SKIP_SITEMAP_SLUGS:
        return True
    if not INCLUDE_OFF_TOPIC and slug in OFF_TOPIC_SLUGS:
        return True
    return False


def clean_sitemap(sitemap_path: Path, dry_run: bool) -> int:
    if not sitemap_path.exists():
        print(f"Sitemap not found at {sitemap_path}, skipping sitemap cleanup.")
        return 0

    raw = sitemap_path.read_text(encoding="utf-8")
    ns_match = re.match(r'<urlset[^>]*xmlns="([^"]+)"', raw.strip())
    ns_uri = ns_match.group(1) if ns_match else "http://www.sitemaps.org/schemas/sitemap/0.9"
    ET.register_namespace("", ns_uri)

    tree = ET.parse(sitemap_path)
    root = tree.getroot()
    removed = 0

    for url_elem in list(root):
        if url_elem.tag.endswith("url"):
            loc_elem = next((c for c in url_elem if c.tag.endswith("loc")), None)
            if loc_elem is not None and loc_elem.text:
                if should_exclude_from_sitemap(loc_elem.text.strip()):
                    root.remove(url_elem)
                    removed += 1

    if removed and not dry_run:
        tree.write(sitemap_path, encoding="utf-8", xml_declaration=True)

    return removed


def main() -> None:
    parser = argparse.ArgumentParser(description="Fix common HTML SEO and sitemap issues.")
    parser.add_argument("--root", default=".", help="Repository root directory")
    parser.add_argument("--sitemap", default="sitemap.xml", help="Path to sitemap.xml")
    parser.add_argument("--dry-run", action="store_true", help="Preview changes without writing files")
    args = parser.parse_args()

    root_dir = Path(args.root).resolve()
    html_files = sorted(
        p for p in root_dir.rglob("*.html")
        if ".git" not in p.parts and "node_modules" not in p.parts
    )

    updated_files = 0
    for path in html_files:
        original = path.read_text(encoding="utf-8", errors="replace")
        updated = original
        file_changed = False

        updated, c1 = ensure_meta_and_canonical(updated, path.name)
        updated, c2 = fix_title_tag(updated)
        updated, c3 = ensure_navigation_links(updated, path.name)
        file_changed = c1 or c2 or c3

        if file_changed:
            updated_files += 1
            if not args.dry_run:
                path.write_text(updated, encoding="utf-8")
            print(f"[{'DRY-RUN' if args.dry_run else 'UPDATED'}] {path.relative_to(root_dir)}")

    removed_urls = clean_sitemap(root_dir / args.sitemap, args.dry_run)
    print(
        f"Done. HTML files updated: {updated_files} | "
        f"Sitemap URLs removed: {removed_urls} | Dry-run: {args.dry_run}"
    )


if __name__ == "__main__":
    main()
