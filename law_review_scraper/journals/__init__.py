"""Flagship journal registry."""
from law_review_scraper.journals.hlr  import HlrFlagshipScraper
from law_review_scraper.journals.ylj  import YljScraper
from law_review_scraper.journals.slr  import SlrScraper
from law_review_scraper.journals.colr import ColrScraper

REGISTRY: dict[str, type] = {
    "hlr":  HlrFlagshipScraper,
    "ylj":  YljScraper,
    "slr":  SlrScraper,
    "colr": ColrScraper,
}
