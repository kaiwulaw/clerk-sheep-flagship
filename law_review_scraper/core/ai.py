"""AI-powered abstract generation via the Anthropic API."""
from __future__ import annotations

import logging

import requests

from law_review_scraper.config import ANTHROPIC_API, CLAUDE_MODEL

log = logging.getLogger("lrs2026")


def ai_summarise(text: str, api_key: str, title: str = "") -> str:
    """
    Call Claude to generate a ~200-word academic abstract for a law review article.
    Returns an empty string on any failure.
    """
    prompt = (
        f"The following is the full text (or an excerpt) of a law review article"
        f"{f' titled \"{title}\"' if title else ''}.\n\n"
        "Please write a concise academic abstract of approximately 200 words that "
        "summarises the article's main argument, methodology, and key conclusions. "
        "Write in the third person, present tense. Do not include any preamble.\n\n"
        f"---\n{text[:6000]}\n---"
    )
    try:
        resp = requests.post(
            ANTHROPIC_API,
            headers={
                "x-api-key":         api_key,
                "anthropic-version": "2023-06-01",
                "Content-Type":      "application/json",
            },
            json={
                "model":    CLAUDE_MODEL,
                "max_tokens": 400,
                "messages": [{"role": "user", "content": prompt}],
            },
            timeout=40,
        )
        resp.raise_for_status()
        return resp.json()["content"][0]["text"].strip()
    except Exception as e:
        log.warning(f"AI abstract failed: {e}")
        return ""
