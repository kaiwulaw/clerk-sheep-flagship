"""Date parsing and cutoff filtering utilities."""
from __future__ import annotations

import re
from datetime import date
from typing import Optional

from law_review_scraper.config import CUTOFF

_MONTH_MAP = {m: i for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june",
     "july", "august", "september", "october", "november", "december"], 1)}

# Add 3-letter abbreviations: jan→1, feb→2, … dec→12
_MONTH_MAP.update({k[:3]: v for k, v in _MONTH_MAP.items()})


def parse_date(text: str) -> Optional[date]:
    """Try to parse a date string into a date object. Returns None on failure."""
    if not text:
        return None
    text = text.strip()

    # ISO: 2026-03-01
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", text)
    if m:
        try:
            return date(int(m[1]), int(m[2]), int(m[3]))
        except ValueError:
            pass

    # "March 1, 2026" or "March 2026"
    m = re.match(r"([A-Za-z]+)\s+(\d{1,2}),?\s+(\d{4})", text, re.I)
    if m:
        mon = _MONTH_MAP.get(m[1].lower())
        if mon:
            try:
                return date(int(m[3]), mon, int(m[2]))
            except ValueError:
                pass

    # "1 March 2026"
    m = re.match(r"(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})", text, re.I)
    if m:
        mon = _MONTH_MAP.get(m[2].lower())
        if mon:
            try:
                return date(int(m[3]), mon, int(m[1]))
            except ValueError:
                pass

    # "March 2026" → treat as first of month
    m = re.match(r"([A-Za-z]+)\s+(\d{4})", text, re.I)
    if m:
        mon = _MONTH_MAP.get(m[1].lower())
        if mon:
            try:
                return date(int(m[2]), mon, 1)
            except ValueError:
                pass

    # Bare year "2026" → Jan 1
    m = re.match(r"^(\d{4})$", text)
    if m:
        try:
            return date(int(m[1]), 1, 1)
        except ValueError:
            pass

    return None


def after_cutoff(date_str: str) -> bool:
    """True if date_str parses to a date >= CUTOFF."""
    d = parse_date(date_str)
    return d is not None and d >= CUTOFF


def before_cutoff(date_str: str) -> bool:
    """True if date_str parses to a date < CUTOFF."""
    d = parse_date(date_str)
    return d is not None and d < CUTOFF
