"""Shared HTTP session with polite crawl delay and browser-like headers."""
from __future__ import annotations

import logging
import time

import requests
from bs4 import BeautifulSoup

from law_review_scraper.config import CRAWL_DELAY, HEADERS

log = logging.getLogger("lrs2026")

# Use lxml if available (faster), otherwise fall back to built-in html.parser
try:
    import lxml  # noqa: F401
    _PARSER = "lxml"
except ImportError:
    _PARSER = "html.parser"
    log.debug("lxml not installed — using html.parser (pip install lxml for faster parsing)")


class Session:
    def __init__(self, delay: float = CRAWL_DELAY):
        self.delay = delay
        self._s = requests.Session()
        self._s.headers.update(HEADERS)

    def get(self, url: str, binary: bool = False, _retries: int = 3):
        """
        Fetch a URL.  Returns:
          - bytes           if binary=True
          - BeautifulSoup   otherwise
          - None            on any HTTP or network error

        Automatically retries on HTTP 429 (Too Many Requests) using the
        Retry-After header if present, otherwise exponential back-off.
        """
        try:
            time.sleep(self.delay)
            r = self._s.get(url, timeout=20, allow_redirects=True)
            if r.status_code == 429 and _retries > 0:
                wait = int(r.headers.get("Retry-After", 0)) or (2 ** (4 - _retries) * 5)
                log.warning(f"HTTP 429 (rate limited) — waiting {wait}s then retrying: {url}")
                time.sleep(wait)
                return self.get(url, binary=binary, _retries=_retries - 1)
            r.raise_for_status()
            log.debug(f"  200 OK  {url}")
            return r.content if binary else BeautifulSoup(r.text, _PARSER)
        except requests.HTTPError as e:
            log.warning(f"HTTP {e.response.status_code}: {url}")
        except requests.RequestException as e:
            log.warning(f"Request error ({e.__class__.__name__}): {url}")
        return None

    def get_soup(self, url: str):
        """Alias for get() returning BeautifulSoup (for readability)."""
        return self.get(url)

    def get_json(self, url: str):
        """Fetch a URL and return parsed JSON, or None on error."""
        try:
            time.sleep(self.delay)
            r = self._s.get(url, timeout=20, allow_redirects=True)
            r.raise_for_status()
            log.debug(f"  200 OK  {url}")
            return r.json()
        except requests.HTTPError as e:
            log.warning(f"HTTP {e.response.status_code}: {url}")
        except requests.RequestException as e:
            log.warning(f"Request error ({e.__class__.__name__}): {url}")
        except Exception as e:
            log.warning(f"JSON parse error: {url} — {e}")
        return None
