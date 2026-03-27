#!/usr/bin/env python3
"""
Clerk Sheep Flagship — Law Review Scraper
==========================================
Scrapes flagship T14 law journals for articles published on or after
config.CUTOFF (default: 2026-01-01).

Usage
-----
  python run.py                          # all journals
  python run.py --journals hlr ylj      # subset
  python run.py --html index.html       # generate shareable digest
  python run.py --api-key sk-ant-...    # enable AI abstracts
  python run.py --no-abstracts          # fastest run

Journals
--------
  hlr   Harvard Law Review
  ylj   Yale Law Journal
  slr   Stanford Law Review
  colr  Columbia Law Review
"""
from __future__ import annotations

import argparse
import logging

from law_review_scraper.config import CRAWL_DELAY
from law_review_scraper.core.article import Article
from law_review_scraper.core.output import save, export_html, print_summary
from law_review_scraper.core.themes import classify_themes
from law_review_scraper.core.session import Session
from law_review_scraper.journals import REGISTRY

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("flagship")

ALL_JOURNALS = list(REGISTRY.keys())


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Scrape flagship law journals.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Journals available:
  hlr   Harvard Law Review       (Vol 139, 2025-2026)
  ylj   Yale Law Journal         (Vol 135, 2025-2026)
  slr   Stanford Law Review      (Vol 78, 2025-2026)
  colr  Columbia Law Review      (Vol 126, 2025-2026)

Examples:
  python run.py                           # all journals
  python run.py --journals hlr ylj        # subset
  python run.py --html index.html         # generate digest website
  python run.py --api-key sk-ant-...      # AI abstracts
  python run.py --no-abstracts            # skip abstracts (fast)
        """,
    )
    p.add_argument(
        "--journals", nargs="+", default=ALL_JOURNALS,
        choices=ALL_JOURNALS, metavar="JOURNAL",
        help=f"Journals to scrape (default: all). Choices: {' '.join(ALL_JOURNALS)}",
    )
    p.add_argument("--output",  default="flagship_2026.csv",
                   help="Output file (.csv / .json / .txt). Default: flagship_2026.csv")
    p.add_argument("--delay",   type=float, default=CRAWL_DELAY,
                   help=f"Seconds between HTTP requests (default: {CRAWL_DELAY})")
    p.add_argument("--api-key", metavar="SK-ANT-...",
                   help="Anthropic API key — enables AI abstract generation")
    p.add_argument("--no-abstracts", action="store_true",
                   help="Skip all abstract fetching (fastest run)")
    p.add_argument("--verbose", action="store_true",
                   help="Show DEBUG-level logs")
    p.add_argument(
        "--html", metavar="PATH",
        help="Export a self-contained index.html (push to GitHub Pages to share)",
    )
    p.add_argument(
        "--html-template", metavar="PATH",
        help="Path to the HTML template (default: brooks_digest.html next to run.py)",
    )
    return p


def main() -> None:
    args    = build_parser().parse_args()
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    journals = [j.lower() for j in args.journals]
    session  = Session(delay=args.delay)

    log.info("Clerk Sheep Flagship — starting")
    log.info(f"Journals : {', '.join(j.upper() for j in journals)}")
    log.info(f"Output   : {args.output}")

    all_articles: list[Article] = []

    for journal_id in journals:
        scraper_cls = REGISTRY[journal_id]
        log.info(f"\n-- {scraper_cls.journal_name} ({journal_id.upper()}) " + "-" * 30)
        scraper = scraper_cls(
            session, api_key=args.api_key, no_abstracts=args.no_abstracts
        )
        all_articles += scraper.scrape()

    # Semantic theme classification
    log.info("\nClassifying themes...")
    for art in all_articles:
        art.semantic_tags = classify_themes(
            art.title, art.abstract, art.topics, api_key=args.api_key
        )

    print_summary(all_articles)
    save(all_articles, args.output)

    if args.html:
        export_html(
            all_articles, args.html,
            template_path=getattr(args, "html_template", None),
        )


if __name__ == "__main__":
    main()
