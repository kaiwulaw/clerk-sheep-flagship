"""Columbia Law Review (COLR) scraper.

Site: https://columbialawreview.org   (WordPress)

Listing pages
-------------
  /          → homepage
  /articles/ → Articles archive (paginated)
  /essays/   → Essays archive (paginated)
  /responses/→ Responses (paginated)

Article URL pattern
-------------------
  https://columbialawreview.org/content/slug/
  https://columbialawreview.org/YYYY/MM/slug/

Strategy
--------
1. Walk each listing page (up to 5 paginated pages).
2. Filter by date (from URL or <time> tag).
3. Fetch each article page for full metadata.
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

_BASE = "https://columbialawreview.org"

_DATE_URL_RE = re.compile(r"/(\d{4})/(\d{2})/[^/?#]+/?$")
_CONTENT_RE  = re.compile(r"/content/[^/?#]+/?$", re.I)

_SKIP_RE = re.compile(
    r"/(about|submissions?|masthead|contact|subscribe|search|tag"
    r"|author|category|wp-content|wp-admin|feed|page/\d+|staff)(/|$)",
    re.I,
)

_TYPE_MAP = {
    "article":   "Article",
    "articles":  "Article",
    "essay":     "Essay",
    "essays":    "Essay",
    "response":  "Response",
    "responses": "Response",
    "note":      "Student Note",
    "notes":     "Student Note",
    "comment":   "Comment",
    "forum":     "Forum Essay",
    "book review":"Book Review",
}

_LISTINGS = [
    (_BASE + "/",          "print",  "Article",  True),
    (_BASE + "/articles/", "print",  "Article",  True),
    (_BASE + "/essays/",   "online", "Essay",    True),
    (_BASE + "/responses/","online", "Response", True),
]


def _url_date_ok(url: str) -> bool:
    m = _DATE_URL_RE.search(url)
    if not m:
        return False
    try:
        from datetime import date
        return date(int(m.group(1)), int(m.group(2)), 1) >= CUTOFF
    except ValueError:
        return False


def _is_article_url(url: str) -> bool:
    if _SKIP_RE.search(url):
        return False
    if _BASE not in url:
        return False
    if _CONTENT_RE.search(url):
        return True
    return bool(_DATE_URL_RE.search(url))


def _collect_links(session: Session, start_url: str,
                   paginated: bool, max_pages: int = 5) -> list[str]:
    links: list[str] = []
    seen: set[str] = set()
    page = 1
    while page <= max_pages:
        url = start_url if page == 1 else f"{start_url}page/{page}/"
        soup = session.get(url)
        if not soup:
            break
        found_new = False
        for a_tag in soup.find_all("a", href=True):
            href = a_tag["href"]
            link = href if href.startswith("http") else urljoin(_BASE, href)
            if link in seen:
                continue
            if not _is_article_url(link):
                continue
            # Filter date-URL articles by cutoff
            if _DATE_URL_RE.search(link) and not _url_date_ok(link):
                continue
            seen.add(link)
            links.append(link)
            found_new = True
        if not paginated or not found_new:
            break
        next_pg = soup.find("a", class_=re.compile(r"next", re.I))
        if not next_pg:
            break
        page += 1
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
            or soup.find("div", class_=re.compile(r"entry-content|post-content|article-body", re.I))
            or soup.find("body"))

    # ── Content type ──────────────────────────────────────────────────────────
    content_type = default_type
    for tag in soup.select(".entry-category, .category, .article-type, [class*='type'], [class*='category']"):
        raw = tag.get_text(strip=True).lower().strip()
        if raw in _TYPE_MAP:
            content_type = _TYPE_MAP[raw]
            break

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
    for sel in [".author-name", ".byline", "[class*='author']",
                "a[rel='author']", ".entry-author", ".post-author"]:
        for tag in soup.select(sel):
            name = tag.get_text(" ", strip=True)
            if name and 3 < len(name) < 80 and name not in authors:
                authors.append(name)
    if not authors:
        # Try structured meta
        for meta in soup.find_all("meta", {"name": "author"}):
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
        meta = soup.find("meta", {"property": "article:published_time"})
        if meta:
            pub_date = (meta.get("content") or "")[:10]
    if not pub_date:
        m = _DATE_URL_RE.search(url)
        if m:
            pub_date = f"{m.group(1)}-{m.group(2)}-01"
    if pub_date and before_cutoff(pub_date):
        return None

    # ── Volume / Issue ────────────────────────────────────────────────────────
    vol, iss = "", ""
    text = soup.get_text(" ")
    vm = re.search(r"(\d{3})\s+Colum(?:bia)?\.?\s*L\.?\s*Rev", text, re.I)
    if vm:
        vol = vm.group(1)
    vm2 = re.search(r"Vol(?:ume)?\.?\s*(\d+)[,\s]+(?:No\.?\s*)?(\d+)", text, re.I)
    if vm2:
        vol = vol or vm2.group(1)
        iss = vm2.group(2)

    # ── Abstract ──────────────────────────────────────────────────────────────
    abstract = ""
    if not no_abstracts:
        ab = (soup.find(class_=re.compile(r"\babstract\b", re.I)) or
              soup.find("div", {"id": re.compile(r"abstract", re.I)}))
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
                if len(txt) > 120:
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
    for a_tag in soup.find_all("a", href=re.compile(r"\.pdf$", re.I)):
        href = a_tag["href"]
        pdf_url = href if href.startswith("http") else urljoin(_BASE, href)
        break

    topics = extract_keywords(soup)

    return Article(
        journal="COLR", title=title, url=url, authors=authors,
        volume=vol, issue=iss, pub_date=pub_date,
        channel=channel, content_type=content_type,
        abstract=abstract, pdf_url=pdf_url, topics=topics,
    )


class ColrScraper(BaseScraper):
    journal_id    = "colr"
    journal_name  = "Columbia Law Review"
    bluebook_abbr = "Colum. L. Rev."

    def scrape(self) -> list[Article]:
        articles: list[Article] = []
        seen: set[str] = set()

        for start_url, channel, ctype, paginated in _LISTINGS:
            log.info(f"COLR listing  {start_url}")
            links = _collect_links(self.session, start_url, paginated)
            log.info(f"  {len(links)} link(s)")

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

        log.info(f"COLR TOTAL: {len(articles)}")
        return articles
