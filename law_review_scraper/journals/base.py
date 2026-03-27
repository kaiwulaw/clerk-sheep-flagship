"""Abstract base class for all journal scrapers."""
from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date

from law_review_scraper.config import CUTOFF
from law_review_scraper.core.article import Article
from law_review_scraper.core.session import Session


class BaseScraper(ABC):
    # ── Class-level metadata (override in each subclass) ──────────────────────
    journal_id    = ""   # e.g. "cblr"       — must match the key in REGISTRY
    journal_name  = ""   # e.g. "Columbia Business Law Review"
    bluebook_abbr = ""   # e.g. "Colum. Bus. L. Rev."  (also declared in config.py)
    min_delay     = 0.0  # extra per-request delay (seconds) for rate-sensitive sites

    def __init__(self, session: Session, api_key: str | None = None,
                 no_abstracts: bool = False):
        self.session      = session
        self.api_key      = api_key
        self.no_abstracts = no_abstracts
        self.cutoff: date = CUTOFF
        # Apply per-scraper minimum delay if higher than global setting
        if self.min_delay > self.session.delay:
            self._orig_delay      = self.session.delay
            self.session.delay    = self.min_delay
        else:
            self._orig_delay = None

    def __del__(self):
        # Restore global delay when scraper is done
        if self._orig_delay is not None:
            try:
                self.session.delay = self._orig_delay
            except Exception:
                pass

    @abstractmethod
    def scrape(self) -> list[Article]:
        """
        Run the full scrape for this journal and return all articles whose
        publication date is on or after config.CUTOFF.
        """
        ...
