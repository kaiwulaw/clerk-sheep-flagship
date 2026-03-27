"""Article dataclass — the single shared data model for all journals."""
from __future__ import annotations

from dataclasses import dataclass, asdict, field
from typing import Optional

from law_review_scraper.config import BLUEBOOK_ABBR


@dataclass
class Article:
    journal:      str
    title:        str
    url:          str
    authors:      list[str]     = field(default_factory=list)
    volume:       str           = ""
    issue:        str           = ""
    pub_date:     str           = ""
    channel:      str           = ""
    content_type: str           = ""
    topics:         list[str]     = field(default_factory=list)
    semantic_tags:  list[str]     = field(default_factory=list)
    abstract:     str           = ""
    pdf_url:      Optional[str] = None
    pages:        str           = ""

    # ── Bluebook citation ─────────────────────────────────────────────────────

    def bluebook(self) -> str:
        abbr  = BLUEBOOK_ABBR.get(self.journal, self.journal)
        parts = []
        if self.volume:
            parts.append(self.volume)
        parts.append(abbr)
        if self.pages:
            parts.append(self.pages)
        if self.pub_date:
            parts.append(f"({self.pub_date})")
        return " ".join(parts)

    # ── Serialisation ─────────────────────────────────────────────────────────

    def to_dict(self) -> dict:
        d = asdict(self)
        d["authors"]  = "; ".join(self.authors)
        d["topics"]        = "; ".join(self.topics)
        d["semantic_tags"] = "; ".join(self.semantic_tags)
        d["bluebook"] = self.bluebook()
        return d

    def to_text(self) -> str:
        lines = [
            f"  [{self.journal}] {self.title}",
            f"  Authors  : {', '.join(self.authors) or 'unknown'}",
            f"  Citation : {self.bluebook()}",
            f"  Type     : {self.content_type or 'unknown'}  |  Channel: {self.channel}",
            f"  URL      : {self.url}",
        ]
        if self.topics:
            lines.append(f"  Topics   : {', '.join(self.topics)}")
        if self.abstract:
            snip = self.abstract[:280]
            lines.append(f"  Abstract : {snip}{'...' if len(self.abstract) > 280 else ''}")
        return "\n".join(lines)
