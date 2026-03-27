"""Harvard Law Review (HLR) scraper.

Site: https://harvardlawreview.org   (WordPress)

Channels scraped
----------------
  print   /category/articles/        → scholarly Articles (Vol. 139+)
  print   /category/recent-things/   → student Recent Developments
  online  /forum/                    → Forum Responses / Essays / Book Reviews
  online  /blog/YYYY/MM/slug/        → Blog posts (not indexed — skipped)

Article URL pattern
-------------------
  https://harvardlawreview.org/YYYY/MM/slug/
  https://harvardlawreview.org/print/vol-NNN-no-N/slug/

Strategy
--------
1. Walk paginated listing pages (?paged=N) for each channel.
2. Collect hrefs matching the date-in-URL pattern on or after CUTOFF.
3. Fetch each article page to extract title, authors, abstract, content type,
   volume/issue, and PDF link.
"""
from __future__ import annotations

import logging
import re
from datetime import date
from urllib.parse import urljoin, urlparse

from law_review_scraper.config import CUTOFF
from law_review_scraper.core.ai import ai_summarise
from law_review_scraper.core.article import Article
from law_review_scraper.core.date_utils import before_cutoff, parse_date
from law_review_scraper.core.keywords import extract_keywords
from law_review_scraper.core.session import Session
from law_review_scraper.journals.base import BaseScraper

log = logging.getLogger("flagship")

_BASE = "https://harvardlawreview.org"

# Article URLs embed the publish date: /YYYY/MM/slug or /print/vol-NNN-no-N/slug
_DATE_URL_RE  = re.compile(r"/(\d{4})/(\d{2})/[^/?#]+/?$")
_PRINT_URL_RE = re.compile(r"/print/vol-(\d+)-no-(\d+)/", re.I)

# Listing pages: (path, channel, default_content_type, paginated?)
_LISTINGS = [
    ("/category/articles/",       "print",  "Article",            True),
    ("/category/recent-things/",  "print",  "Recent Development", True),
    ("/forum/",                   "online", "Forum Essay",        True),
]

_SKIP_RE = re.compile(
    r"/(about|submissions?|masthead|contact|subscribe|donate|search"
    r"|fellowship|tag|author|wp-content|wp-admin|feed|page/\d+)(/|$)",
    re.I,
)

# Content-type labels that appear as a small element above the article <h1>
_TYPE_MAP = {
    "article":            "Article",
    "articles":           "Article",
    "essay":              "Essay",
    "essays":             "Essay",
    "book review":        "Book Review",
    "book reviews":       "Book Review",
    "response":           "Response",
    "responses":          "Response",
    "tribute":            "Tribute",
    "tributes":           "Tribute",
    "recent development": "Recent Development",
    "recent developments":"Recent Development",
    "comment":            "Comment",
    "foreword":           "Foreword",
    "in memoriam":        "Tribute",
    "note":               "Student Note",
}


def _url_date(url: str) -> date | None:
    m = _DATE_URL_RE.search(url)
    if m:
        try:
            return date(int(m.group(1)), int(m.group(2)), 1)
        except ValueError:
            pass
    return None


def _url_date_ok(url: str) -> bool:
    d = _url_date(url)
    return d is not None and d >= CUTOFF


def _is_article_url(url: str) -> bool:
    """True if URL looks like an individual article (not a listing/admin page)."""
    if _SKIP_RE.search(url):
        return False
    if _DATE_URL_RE.search(url):
        return True
    if _PRINT_URL_RE.search(url):
        return True
    return False


def _collect_links(session: Session, base_url: str, paginated: bool) -> list[str]:
    """Walk a listing page (and subsequent ?paged=N pages) collecting article URLs."""
    links: list[str] = []
    seen: set[str] = set()
    page = 1
    while True:
        url = base_url if page == 1 else f"{base_url}?paged={page}"
        soup = session.get(url)
        if not soup:
            break

        found_any_new = False
        for a_tag in soup.find_all("a", href=True):
            href = a_tag["href"]
            link = href if href.startswith("http") else urljoin(_BASE, href)
            if link in seen:
                continue
            if _BASE not in link:
                continue
            if not _is_article_url(link):
                continue
            seen.add(link)
            if _url_date_ok(link):
                links.append(link)
                found_any_new = True

        # Stop paginating if no new valid links on this page or not paginated
        if not paginated or not found_any_new:
            break

        # Also stop if WordPress signals no more pages (no next-page link)
        next_link = soup.find("a", class_=re.compile(r"next", re.I))
        if not next_link:
            break
        page += 1
        if page > 20:    # safety cap
            break

    return links


def _fetch_article(
    session: Session, url: str,
    channel: str, default_type: str,
    api_key: str | None, no_abstracts: bool,
) -> Article | None:
    soup = session.get(url)
    if not soup:
        return None

    main = (soup.find("main") or soup.find("article")
            or soup.find("div", class_=re.compile(r"entry-content|post-content", re.I))
            or soup.find("body"))

    # ── Content type ──────────────────────────────────────────────────────────
    content_type = default_type
    for tag in soup.select(".category, .post-category, .entry-category, "
                           ".type-label, .article-type, [class*='category']"):
        raw = tag.get_text(strip=True).lower()
        if raw in _TYPE_MAP:
            content_type = _TYPE_MAP[raw]
            break

    # ── Title ─────────────────────────────────────────────────────────────────
    h1 = soup.find("h1")
    title = h1.get_text(" ", strip=True) if h1 else ""
    if not title or len(title) < 5:
        # Fallback: og:title
        og = soup.find("meta", {"property": "og:title"})
        title = (og.get("content") or "").strip() if og else ""
    if not title:
        return None

    # ── Authors ───────────────────────────────────────────────────────────────
    authors: list[str] = []
    for sel in [".author-name", ".byline", "[class*='author']",
                ".entry-author", "a[rel='author']"]:
        for tag in soup.select(sel):
            name = tag.get_text(" ", strip=True)
            if name and 3 < len(name) < 80 and name not in authors:
                authors.append(name)
    if not authors:
        # og:article:author meta tags
        for meta in soup.find_all("meta", {"property": "article:author"}):
            name = (meta.get("content") or "").strip()
            if name and name not in authors:
                authors.append(name)

    # ── Date ──────────────────────────────────────────────────────────────────
    pub_date = ""
    for tag in soup.select("time[datetime]"):
        t = tag.get("datetime", "")
        if parse_date(t):
            pub_date = t[:10]
            break
    if not pub_date:
        d = _url_date(url)
        if d:
            pub_date = d.isoformat()
    if pub_date and before_cutoff(pub_date):
        return None

    # ── Volume / Issue ────────────────────────────────────────────────────────
    vol, iss = "", ""
    m = _PRINT_URL_RE.search(url)
    if m:
        vol, iss = m.group(1), m.group(2)
    else:
        # Look for "Vol. NNN, No. N" pattern in page text
        text = soup.get_text(" ")
        vm = re.search(r"Vol\.?\s*(\d+),?\s*No\.?\s*(\d+)", text, re.I)
        if vm:
            vol, iss = vm.group(1), vm.group(2)

    # ── Abstract ──────────────────────────────────────────────────────────────
    abstract = ""
    if not no_abstracts:
        # 1) Dedicated abstract div
        ab = (soup.find(class_=re.compile(r"\babstract\b", re.I)) or
              soup.find("div", {"id": re.compile(r"abstract", re.I)}))
        if ab:
            abstract = ab.get_text(" ", strip=True)[:900]

        # 2) og:description
        if not abstract:
            meta = (soup.find("meta", {"property": "og:description"}) or
                    soup.find("meta", {"name": "description"}))
            if meta:
                abstract = (meta.get("content") or "").strip()

        # 3) First substantive paragraphs in body
        if not abstract and main:
            paras = []
            for p in main.find_all("p"):
                txt = p.get_text(" ", strip=True)
                if (len(txt) > 120 and
                        not re.search(r"(footnote|\[\d+\]|©|copyright|all rights)", txt, re.I)):
                    paras.append(txt)
                    if len(paras) >= 2:
                        break
            abstract = " ".join(paras)[:900]

        # 4) AI fallback
        if not abstract and api_key and main:
            abstract = ai_summarise(
                main.get_text(" ", strip=True)[:5000], api_key, title
            )

    # ── PDF ───────────────────────────────────────────────────────────────────
    pdf_url = None
    for a_tag in soup.find_all("a", href=re.compile(r"\.pdf$", re.I)):
        pdf_url = a_tag["href"]
        if not pdf_url.startswith("http"):
            pdf_url = urljoin(_BASE, pdf_url)
        break

    topics = extract_keywords(soup)

    return Article(
        journal="HLR", title=title, url=url, authors=authors,
        volume=vol, issue=iss, pub_date=pub_date,
        channel=channel, content_type=content_type,
        abstract=abstract, pdf_url=pdf_url, topics=topics,
    )


class HlrFlagshipScraper(BaseScraper):
    journal_id    = "hlr"
    journal_name  = "Harvard Law Review"
    bluebook_abbr = "Harv. L. Rev."

    def scrape(self) -> list[Article]:
        articles: list[Article] = []
        seen: set[str] = set()

        for path, channel, ctype, paginated in _LISTINGS:
            url = _BASE + path
            log.info(f"HLR  listing  {url}")
            links = _collect_links(self.session, url, paginated)
            log.info(f"  {len(links)} link(s) within cutoff")

            for link in links:
                if link in seen:
                    continue
                seen.add(link)
                art = _fetch_article(
                    self.session, link, channel, ctype,
                    self.api_key, self.no_abstracts,
                )
                if art:
                    articles.append(art)
                    log.info(f"  + [{channel}] {art.title[:70]}")

        log.info(f"HLR  TOTAL: {len(articles)}")
        return articles
