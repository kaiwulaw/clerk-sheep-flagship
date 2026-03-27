"""Global configuration for the Flagship Law Review Scraper."""
from datetime import date

CUTOFF       = date(2026, 1, 1)
CRAWL_DELAY  = 2.0          # slightly more polite for flagship sites
ANTHROPIC_API = "https://api.anthropic.com/v1/messages"
CLAUDE_MODEL  = "claude-sonnet-4-20250514"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/122.0.0.0 Safari/537.36"
    ),
    "Accept":          "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.5",
    "Accept-Encoding": "gzip, deflate, br",
    "Connection":      "keep-alive",
}

BLUEBOOK_ABBR: dict[str, str] = {
    "HLR":   "Harv. L. Rev.",
    "YLJ":   "Yale L.J.",
    "SLR":   "Stan. L. Rev.",
    "COLR":  "Colum. L. Rev.",
    "CLR":   "Cornell L. Rev.",
    "PLR":   "U. Pa. L. Rev.",
    "MLR":   "Mich. L. Rev.",
    "VLR":   "Va. L. Rev.",
    "DLJ":   "Duke L.J.",
    "UCLR":  "U. Chi. L. Rev.",
    "GLJ":   "Geo. L.J.",
    "NULR":  "Nw. U. L. Rev.",
    "VandLR":"Vand. L. Rev.",
    "NYULR": "N.Y.U. L. Rev.",
}

# School mapping (journal_id → school name for the website filter)
SCHOOL_MAP: dict[str, str] = {
    "HLR":   "Harvard",
    "YLJ":   "Yale",
    "SLR":   "Stanford",
    "COLR":  "Columbia",
    "CLR":   "Cornell",
    "PLR":   "Penn",
    "MLR":   "Michigan",
    "VLR":   "Virginia",
    "DLJ":   "Duke",
    "UCLR":  "Chicago",
    "GLJ":   "Georgetown",
    "NULR":  "Northwestern",
    "VandLR":"Vanderbilt",
    "NYULR": "NYU",
}

JOURNAL_ORDER = [
    "HLR", "YLJ", "SLR", "COLR",
    "PLR", "MLR", "UCLR", "VLR",
    "DLJ", "GLJ", "NULR", "NYULR",
    "VandLR", "CLR",
]
