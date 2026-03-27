"""
Shared keyword / topic extraction utilities.

Tries multiple patterns in priority order so the same function works across
WordPress, OJS, eScholarship, Wix, and custom platforms.

Usage:
    from law_review_scraper.core.keywords import extract_keywords
    topics = extract_keywords(soup)          # returns list[str], max 8 items
"""
from __future__ import annotations

import re
from bs4 import BeautifulSoup, Tag

# Words that are structural labels rather than subject keywords
_SKIP = {
    "keywords", "keyword", "tags", "tag", "topics", "topic",
    "subject", "subjects", "categories", "category",
    "areas of law", "area of law",
}

# Category/tag values that are navigation/meta, not subject keywords
_META_VALUES = {
    "uncategorized", "featured", "recent", "current volume",
    "current issue", "online", "print", "articles", "notes",
    "comments", "essays", "symposium", "forum", "featured articles",
    "recent publications", "leave a comment",
}

_MAX = 8
_MIN_LEN = 2
_MAX_LEN = 80


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().strip(".,;:")


def _keep(kw: str) -> bool:
    lw = kw.lower()
    return (
        _MIN_LEN <= len(kw) <= _MAX_LEN
        and lw not in _SKIP
        and lw not in _META_VALUES
        and not kw.isdigit()
    )


def extract_keywords(soup: BeautifulSoup | Tag, max_kw: int = _MAX) -> list[str]:
    """
    Extract subject keywords from an article page soup.

    Tries in order:
      1. <meta name="citation_keywords">        (OJS, eScholarship, DC)
      2. <meta name="keywords">                 (generic HTML meta)
      3. .item.keywords / #keywords / section.keywords  (OJS)
      4. <a rel="tag"> / .tags a / .post-tags a (WordPress)
      5. .post-categories a                     (WordPress categories)
      6. [class*="keyword"] text nodes
    """
    found: list[str] = []
    seen: set[str] = set()

    def add(kw: str) -> None:
        kw = _clean(kw)
        low = kw.lower()
        if kw and _keep(kw) and low not in seen:
            seen.add(low)
            found.append(kw)

    # ── 1. citation_keywords meta ─────────────────────────────────────
    for meta in soup.find_all("meta", attrs={"name": re.compile(r"citation_keywords", re.I)}):
        content = meta.get("content", "")
        for kw in re.split(r"[,;|]", content):
            add(kw)
        if found:
            return found[:max_kw]

    # ── 2. generic keywords meta ──────────────────────────────────────
    meta_kw = soup.find("meta", attrs={"name": re.compile(r"^keywords$", re.I)})
    if meta_kw:
        content = meta_kw.get("content", "")
        for kw in re.split(r"[,;|]", content):
            add(kw)
        if found:
            return found[:max_kw]

    # ── 3. OJS keyword section ────────────────────────────────────────
    # <section class="item keywords"> or <div id="keywords"> etc.
    for sel in [
        {"class": re.compile(r"\bkeywords?\b", re.I)},
        {"id": re.compile(r"\bkeywords?\b", re.I)},
    ]:
        kw_block = soup.find(True, sel)
        if kw_block:
            # OJS: <ul class="value"><li>kw</li>…</ul>
            for li in kw_block.find_all("li"):
                add(li.get_text(strip=True))
            # Plain text: "Keywords: foo, bar"
            if not found:
                raw = kw_block.get_text(" ", strip=True)
                raw = re.sub(r"^keywords?\s*:?\s*", "", raw, flags=re.I)
                for kw in re.split(r"[,;|]", raw):
                    add(kw)
            if found:
                return found[:max_kw]

    # ── 4. WordPress tag links ────────────────────────────────────────
    for a in soup.select("a[rel='tag'], .tags a, .post-tags a, .entry-tags a, .tag-links a"):
        add(a.get_text(strip=True))

    # ── 5. WordPress category links (only if no tags found) ───────────
    if not found:
        for a in soup.select(".post-categories a, .entry-categories a, .cat-links a, .categories a"):
            add(a.get_text(strip=True))

    # ── 6. Any element with "keyword" in its class name ───────────────
    if not found:
        for el in soup.find_all(True, class_=re.compile(r"keyword", re.I)):
            txt = el.get_text(strip=True)
            if 2 < len(txt) < 80 and "\n" not in txt:
                add(txt)

    return found[:max_kw]
