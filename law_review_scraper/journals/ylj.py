"""Yale Law Journal (YLJ) scraper.

Site: https://yalelawjournal.org   (Custom CMS)

Content types live at distinct URL prefixes — the type is IN the URL:
  /article/slug      → Article
  /note/slug         → Student Note
  /comment/slug      → Comment
  /essay/slug        → Essay
  /feature/slug      → Feature
  /forum/slug        → Forum Essay
  /review/slug       → Book Review
  /tribute/slug      → Tribute
  /introduction/slug → Introduction

Listing pages
-------------
  /                  → homepage, shows most recent across all types
  /explore           → sortable browse page with topic tags and dates

Strategy
--------
1. Fetch the homepage and /explore page.
2. Collect all hrefs matching the known content-type prefixes.
3. Filter by date (extracted from article page <time> or metadata).
4. Fetch each article page for full metadata.
"""
from __future__ import annotations

import logging
import re
from urllib.parse import urljoin

from law_review_scraper.config import CUTOFF
from law_review_scraper.core.ai import ai_summarise
from law_review_scraper.core.article import Article
from law_review_scraper.core.date_utils import before_cutoff, parse_date
from law_review_scraper.core.keywords import extract_keywords
from law_review_scraper.core.session import Session
from law_review_scraper.journals.base import BaseScraper

log = logging.getLogger("flagship")

_BASE = "https://yalelawjournal.org"

# Content type is encoded in the URL path segment
_TYPE_PATHS: dict[str, tuple[str, str]] = {
    "article":      ("Article",       "print"),
    "note":         ("Student Note",  "print"),
    "comment":      ("Comment",       "print"),
    "essay":        ("Essay",         "online"),
    "feature":      ("Feature",       "print"),
    "forum":        ("Forum Essay",   "online"),
    "review":       ("Book Review",   "online"),
    "tribute":      ("Tribute",       "online"),
    "introduction": ("Introduction",  "print"),
}

# Regex: URL path starts with one of the type segments
_ARTICLE_RE = re.compile(
    r"^/(article|note|comment|essay|feature|forum|review|tribute|introduction)/[^/?#]+$",
    re.I,
)

_LISTING_URLS = [
    f"{_BASE}/",
    f"{_BASE}/explore",
    f"{_BASE}/print",
]

_SKIP_RE = re.compile(
    r"/(about|submissions?|masthead|contact|subscribe|search"
    r"|by-topic|by-author|news|collections|files|pdf)(/|$)",
    re.I,
)


def _article_path(url: str) -> str | None:
    """Return the path segment if url is a YLJ article URL, else None."""
    try:
        from urllib.parse import urlparse
        p = urlparse(url)
        if p.netloc and "yalelawjournal" not in p.netloc:
            return None
        path = p.path.rstrip("/")
        if _ARTICLE_RE.match(path):
            return path
    except Exception:
        pass
    return None


def _fetch_article(
    session: Session, url: str,
    api_key: str | None, no_abstracts: bool,
) -> Article | None:
    path = _article_path(url)
    if not path:
        return None

    # Determine content type from URL
    seg = path.lstrip("/").split("/")[0].lower()
    content_type, channel = _TYPE_PATHS.get(seg, ("Article", "print"))

    soup = session.get(url)
    if not soup:
        return None

    main = soup.find("main") or soup.find("article") or soup.find("body")

    # ── Title ─────────────────────────────────────────────────────────────────
    h1 = soup.find("h1")
    title = h1.get_text(" ", strip=True) if h1 else ""
    if not title:
        og = soup.find("meta", {"property": "og:title"})
        title = (og.get("content") or "").strip() if og else ""
    if not title or len(title) < 5:
        return None

    # ── Authors ───────────────────────────────────────────────────────────────
    authors: list[str] = []
    # YLJ uses structured author elements
    for sel in [".author", ".authors", "[class*='author']",
                "a[href*='/by-author/']", ".byline"]:
        for tag in soup.select(sel):
            name = tag.get_text(" ", strip=True)
            if name and 3 < len(name) < 100 and name not in authors:
                # May contain "&" or "," separators
                for part in re.split(r"\s*[&,]\s*|\s+and\s+", name):
                    p = part.strip()
                    if p and p not in authors:
                        authors.append(p)

    # ── Date ──────────────────────────────────────────────────────────────────
    pub_date = ""
    for tag in soup.select("time[datetime], [class*='date']"):
        t = tag.get("datetime", "") or tag.get_text(strip=True)
        if parse_date(t):
            pub_date = t[:10]
            break
    if not pub_date:
        # Look for "Feb 28, 2026" style dates near the title
        text_near_title = ""
        if h1:
            sib = h1.find_next_sibling()
            if sib:
                text_near_title = sib.get_text(" ", strip=True)
        m = re.search(
            r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\w*\s+\d{1,2},?\s+(\d{4})\b",
            text_near_title, re.I
        )
        if m:
            pub_date = m.group(0)
    if pub_date and before_cutoff(pub_date):
        return None

    # ── Volume / Issue ────────────────────────────────────────────────────────
    vol, iss = "", ""
    text = soup.get_text(" ")
    vm = re.search(r"(\d{3})\s+Yale\s+L\.?J\.?\s+(\d+)", text)
    if vm:
        vol = vm.group(1)
    else:
        vm2 = re.search(r"Volume\s+(\d+)", text, re.I)
        if vm2:
            vol = vm2.group(1)

    # ── Abstract ──────────────────────────────────────────────────────────────
    abstract = ""
    if not no_abstracts:
        # YLJ has an "abstract." label followed by the abstract text
        ab = soup.find(class_=re.compile(r"\babstract\b", re.I))
        if ab:
            abstract = ab.get_text(" ", strip=True)[:900]

        if not abstract:
            meta = (soup.find("meta", {"property": "og:description"}) or
                    soup.find("meta", {"name": "description"}))
            if meta:
                abstract = (meta.get("content") or "").strip()

        if not abstract and main:
            paras = []
            for p in main.find_all("p"):
                txt = p.get_text(" ", strip=True)
                if (len(txt) > 100 and
                        not re.search(r"(\[\d+\]|footnote|©|all rights)", txt, re.I)):
                    paras.append(txt)
                    if len(paras) >= 2:
                        break
            abstract = " ".join(paras)[:900]

        if not abstract and api_key and main:
            abstract = ai_summarise(
                main.get_text(" ", strip=True)[:5000], api_key, title
            )

    # ── PDF ───────────────────────────────────────────────────────────────────
    pdf_url = None
    for a_tag in soup.find_all("a", href=re.compile(r"\.pdf$|download", re.I)):
        href = a_tag["href"]
        if not href.startswith("http"):
            href = urljoin(_BASE, href)
        pdf_url = href
        break

    # ── Topic tags ────────────────────────────────────────────────────────────
    # YLJ renders topic tags as links like /explore/topic-name
    topics_from_tags: list[str] = []
    for a_tag in soup.find_all("a", href=re.compile(r"/explore/", re.I)):
        label = a_tag.get_text(strip=True)
        if label and label not in topics_from_tags:
            topics_from_tags.append(label)
    topics = topics_from_tags or extract_keywords(soup)

    return Article(
        journal="YLJ", title=title, url=url, authors=authors,
        volume=vol, issue=iss, pub_date=pub_date,
        channel=channel, content_type=content_type,
        abstract=abstract, pdf_url=pdf_url, topics=topics,
    )


class YljScraper(BaseScraper):
    journal_id    = "ylj"
    journal_name  = "Yale Law Journal"
    bluebook_abbr = "Yale L.J."

    def scrape(self) -> list[Article]:
        articles: list[Article] = []
        seen: set[str] = set()

        for listing_url in _LISTING_URLS:
            log.info(f"YLJ  listing  {listing_url}")
            soup = self.session.get(listing_url)
            if not soup:
                continue

            for a_tag in soup.find_all("a", href=True):
                href = a_tag["href"]
                link = href if href.startswith("http") else urljoin(_BASE, href)
                if link in seen:
                    continue
                if "yalelawjournal" not in link:
                    continue
                if _SKIP_RE.search(link):
                    continue
                if not _article_path(link):
                    continue
                seen.add(link)

                art = _fetch_article(
                    self.session, link, self.api_key, self.no_abstracts
                )
                if art:
                    articles.append(art)
                    log.info(f"  + [{art.channel}] {art.title[:70]}")

        log.info(f"YLJ  TOTAL: {len(articles)}")
        return articles
