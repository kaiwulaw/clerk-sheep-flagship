"""
Semantic theme classification for law review articles.

Classifies articles into broad legal/policy themes using a layered approach:
  1. Rule-based engine with rich synonym/phrase expansion (always runs, free)
  2. Optional Claude API refinement for ambiguous cases (requires --api-key)

Themes are stored as `semantic_tags` on each Article and exported to CSV/HTML.
They appear as coloured badges in the Clerksheep UI and support one-click filtering.

Usage:
    from law_review_scraper.core.themes import classify_themes
    tags = classify_themes(title, abstract, topics)   # returns list[str]
"""
from __future__ import annotations

import re
import logging
from typing import Optional

log = logging.getLogger("lrs2026")

# ── Theme definitions ─────────────────────────────────────────────────────────
# Each theme: (display_label, [phrases/patterns that signal this theme])
# Phrases are matched case-insensitively against title + abstract + topics.
# Longer/more-specific phrases take priority; ordering within list doesn't matter.

THEMES: list[tuple[str, list[str]]] = [
    ("Patent & IP", [
        "patent", "patents", "patentability", "patent claim", "patent troll",
        "trademark", "trade mark", "trade secret", "copyright", "copyrights",
        "intellectual property", "IP law", "TRIPS", "patent pool",
        "pharmaceutical patent", "standard-essential patent", "SEP",
        "patent licensing", "patent infringement", "utility model",
        "trade dress", "right of publicity", "moral rights", "fair use",
        "WIPO", "Paris Convention", "Berne Convention",
    ]),
    ("China & Chinese Law", [
        "China", "Chinese", "PRC", "People's Republic",
        "Chinese court", "Chinese law", "Chinese regulation",
        "China Judgment", "China Securities", "CSRC", "SAMR",
        "Baowu", "SOE", "state-owned enterprise", "Belt and Road",
        "Hong Kong", "Taiwan", "Mainland China", "Sino-",
        "CIETAC", "China International", "Anti-Monopoly Law",
        "China Food", "China banking", "PBOC", "RMB",
        "Chinese Communist", "CCP", "Xi Jinping",
    ]),
    ("WTO & Trade", [
        "WTO", "GATT", "World Trade Organization",
        "Appellate Body", "DSB", "dispute settlement",
        "trade remedy", "anti-dumping", "countervailing duty",
        "safeguard", "import tariff", "export subsidy",
        "most-favoured nation", "MFN", "national treatment",
        "trade liberalisation", "trade liberalization",
        "free trade agreement", "FTA", "USMCA", "NAFTA", "CPTPP",
        "RCEP", "trade war", "trade dispute", "trade sanction",
        "export control", "economic sanction", "Section 301",
        "trade in services", "GATS", "TBT Agreement", "SPS Agreement",
        "trade facilitation", "rules of origin",
    ]),
    ("AI & Technology", [
        "artificial intelligence", "AI", "machine learning",
        "deep learning", "large language model", "LLM", "ChatGPT",
        "generative AI", "algorithm", "algorithmic",
        "automated decision", "autonomous vehicle", "self-driving",
        "robot", "robotics", "facial recognition", "biometric",
        "blockchain", "cryptocurrency", "smart contract",
        "internet of things", "IoT", "digital platform",
        "platform liability", "content moderation",
        "social media", "search engine", "recommendation algorithm",
        "RegTech", "LegalTech", "FinTech", "InsurTech",
        "software patent", "computer-implemented invention",
    ]),
    ("Data & Privacy", [
        "data privacy", "data protection", "privacy law",
        "GDPR", "CCPA", "personal data", "data subject",
        "right to be forgotten", "data breach", "cybersecurity",
        "surveillance", "wiretapping", "encryption",
        "location data", "health data", "biometric data",
        "consent", "data minimisation", "data minimization",
        "privacy policy", "information security",
        "Electronic Communications", "ECPA", "CFAA",
    ]),
    ("Corporate & Finance", [
        "corporate governance", "securities", "SEC",
        "shareholder", "fiduciary duty", "M&A", "merger",
        "acquisition", "hostile takeover", "proxy fight",
        "Delaware", "corporate law", "company law",
        "initial public offering", "IPO", "capital market",
        "investment fund", "hedge fund", "private equity",
        "venture capital", "financial regulation",
        "banking law", "bank regulation", "Basel",
        "Dodd-Frank", "Sarbanes-Oxley", "SOX",
        "insider trading", "securities fraud", "market manipulation",
        "asset management", "investment adviser",
    ]),
    ("International Law", [
        "international law", "public international law",
        "customary international law", "jus cogens",
        "treaty", "international treaty", "bilateral investment treaty", "BIT",
        "investor-state", "ISDS", "ICSID", "arbitration",
        "international arbitration", "ICC arbitration",
        "state responsibility", "diplomatic protection",
        "sovereign immunity", "act of state",
        "international human rights", "ICJ", "ICC",
        "United Nations", "UN Security Council",
        "international humanitarian law", "law of war",
        "jurisdiction", "extraterritorial",
    ]),
    ("Competition & Antitrust", [
        "antitrust", "competition law", "monopoly",
        "Sherman Act", "Clayton Act", "FTC Act",
        "market power", "dominant position", "abuse of dominance",
        "cartel", "price fixing", "bid rigging", "market allocation",
        "merger review", "merger control", "HSR",
        "platform competition", "Big Tech", "GAFA",
        "predatory pricing", "tying", "bundling",
        "vertical restraint", "resale price maintenance",
        "EU competition", "Article 101", "Article 102",
    ]),
    ("Environment & Climate", [
        "environment", "environmental law", "climate change",
        "climate regulation", "carbon", "emissions trading",
        "Paris Agreement", "net zero", "greenhouse gas",
        "renewable energy", "clean energy", "fossil fuel",
        "pollution", "toxic", "hazardous waste",
        "biodiversity", "species protection", "conservation",
        "ESG", "sustainability", "green finance",
        "NEPA", "Clean Air Act", "Clean Water Act",
        "environmental justice", "carbon border",
    ]),
    ("Animal Law", [
        "animal law", "animal rights", "animal welfare",
        "animal cruelty", "animal testing", "vivisection",
        "factory farming", "industrial agriculture",
        "wildlife", "endangered species", "species protection",
        "zoonosis", "zoonotic", "One Health",
        "companion animal", "pet", "livestock",
        "hunting", "animal sanctuary", "plant-based",
        "veganism", "speciesism", "sentience",
        "Animal Welfare Act", "CITES",
    ]),
    ("Human Rights & Constitutional", [
        "human rights", "fundamental rights", "civil rights",
        "constitutional law", "First Amendment", "free speech",
        "freedom of expression", "freedom of religion",
        "due process", "equal protection", "discrimination",
        "LGBTQ", "gender equality", "racial justice",
        "refugee", "asylum", "immigration",
        "torture", "cruel treatment", "detention",
        "ECHR", "European Court of Human Rights",
        "Universal Declaration", "ICCPR", "ICESCR",
    ]),
    ("Health & Bioethics", [
        "health law", "medical law", "bioethics",
        "pharmaceutical", "drug approval", "FDA",
        "clinical trial", "informed consent",
        "genetic", "genome", "CRISPR", "gene editing",
        "reproductive rights", "abortion",
        "public health", "pandemic", "COVID", "vaccine",
        "health insurance", "ACA", "Medicare", "Medicaid",
        "medical device", "malpractice", "telemedicine",
    ]),
]

# Minimum number of signal matches to assign a theme
_MIN_SIGNALS = 1

# ── Compiled pattern cache ────────────────────────────────────────────────────
_COMPILED: dict[str, list[re.Pattern]] = {}

def _get_patterns(theme_label: str, signals: list[str]) -> list[re.Pattern]:
    if theme_label not in _COMPILED:
        _COMPILED[theme_label] = [
            re.compile(r'\b' + re.escape(s) + r'\b', re.I)
            for s in signals
        ]
    return _COMPILED[theme_label]


def classify_themes(
    title: str,
    abstract: str,
    topics: list[str],
    api_key: Optional[str] = None,
) -> list[str]:
    """
    Return a list of theme labels that apply to this article.

    Parameters
    ----------
    title    : article title
    abstract : article abstract (may be empty)
    topics   : scraped keyword/topic tags
    api_key  : optional Anthropic API key for AI-assisted classification
    """
    # Combine text — title counts double (prepend twice for weighting)
    corpus = f"{title} {title} {abstract} {' '.join(topics)}".strip()
    if not corpus:
        return []

    matched: list[str] = []

    for label, signals in THEMES:
        patterns = _get_patterns(label, signals)
        hits = sum(1 for p in patterns if p.search(corpus))
        if hits >= _MIN_SIGNALS:
            matched.append(label)

    # Optional: use Claude API for borderline cases or unclassified articles
    if api_key and not matched and abstract:
        matched = _ai_classify(title, abstract, api_key)

    return matched


def _ai_classify(title: str, abstract: str, api_key: str) -> list[str]:
    """
    Fallback: ask Claude to classify an article that rule-engine couldn't tag.
    Returns list of theme labels from THEMES.
    """
    try:
        import requests as req
        from law_review_scraper.config import ANTHROPIC_API, CLAUDE_MODEL

        theme_list = ", ".join(f'"{t}"' for t, _ in THEMES)
        prompt = (
            f"You are classifying law review articles into thematic categories.\n\n"
            f"Article title: {title}\n"
            f"Abstract: {abstract[:1000]}\n\n"
            f"Available themes: {theme_list}\n\n"
            f"Which of these themes apply to this article? "
            f"Reply with ONLY a comma-separated list of matching theme names, "
            f"or 'none' if none apply. No explanation."
        )
        resp = req.post(
            ANTHROPIC_API,
            headers={
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "Content-Type": "application/json",
            },
            json={
                "model": CLAUDE_MODEL,
                "max_tokens": 100,
                "messages": [{"role": "user", "content": prompt}],
            },
            timeout=20,
        )
        resp.raise_for_status()
        raw = resp.json()["content"][0]["text"].strip()
        if raw.lower() == "none":
            return []
        valid = {t for t, _ in THEMES}
        return [t.strip() for t in raw.split(",") if t.strip() in valid]
    except Exception as e:
        log.debug(f"AI theme classification failed: {e}")
        return []
