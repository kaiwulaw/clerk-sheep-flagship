"""Output helpers: save to CSV/JSON/TXT/HTML and print a run summary."""
from __future__ import annotations

import csv
import json
import logging
import textwrap
from collections import Counter
from pathlib import Path

from law_review_scraper.config import CUTOFF, JOURNAL_ORDER
from law_review_scraper.core.article import Article

log = logging.getLogger("lrs2026")


def save(articles: list[Article], path_str: str) -> None:
    """Write articles to CSV (default), JSON, or TXT based on file extension."""
    path   = Path(path_str)
    rows   = [a.to_dict() for a in articles]
    suffix = path.suffix.lower()

    if suffix == ".json":
        with open(path, "w", encoding="utf-8") as f:
            json.dump(rows, f, indent=2, ensure_ascii=False)

    elif suffix == ".txt":
        lines = [
            "=" * 70,
            "Law Review Scraper 2026 -- Combined Output",
            f"Date filter : on or after {CUTOFF}",
            f"Total       : {len(articles)} articles",
            "=" * 70,
        ]
        by_journal: dict[str, list[Article]] = {}
        for a in articles:
            by_journal.setdefault(a.journal, []).append(a)
        for jname in JOURNAL_ORDER:
            group = by_journal.get(jname, [])
            if not group:
                continue
            lines += ["", f"\n-- {jname}  ({len(group)} articles) " + "-" * 40]
            for a in group:
                lines += ["", a.to_text()]
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))

    else:  # CSV default
        if not rows:
            path.write_text("No articles found for the specified date range.\n")
            return
        with open(path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            writer.writeheader()
            writer.writerows(rows)

    log.info(f"Saved {len(articles)} articles -> {path}")


def export_html(articles: list[Article], html_out: str,
                template_path: str | None = None) -> None:
    """
    Generate a self-contained index.html by baking scraped articles into the
    Clerksheep Radar HTML template as window.BAKED_DATA.

    The output file can be pushed directly to a GitHub Pages repo and shared
    as a static link — no file upload needed by the recipient.

    Parameters
    ----------
    articles      : scraped Article list
    html_out      : destination path, e.g. "index.html" or "docs/index.html"
    template_path : path to the HTML template; if None, looks for
                    brooks_digest.html next to run.py, then in this package.
    """
    # ── Locate template ──────────────────────────────────────────────
    search_paths = []
    if template_path:
        search_paths.append(Path(template_path))

    # Next to run.py (top of project)
    here = Path(__file__).resolve().parent.parent.parent
    search_paths += [
        here / "brooks_digest.html",
        here / "index.html",
        Path("brooks_digest.html"),
        Path("index.html"),
    ]

    template = None
    for p in search_paths:
        if p.exists():
            template = p.read_text(encoding="utf-8")
            log.info(f"HTML template: {p}")
            break

    if template is None:
        raise FileNotFoundError(
            "Could not find brooks_digest.html template. "
            "Pass --html-template <path> or keep brooks_digest.html next to run.py."
        )

    # ── Serialise articles ───────────────────────────────────────────
    rows = [a.to_dict() for a in articles]
    # Authors and topics are already "; "-joined strings in to_dict()
    data_json = json.dumps(rows, ensure_ascii=False, indent=None)

    # ── Inject BEFORE the main <script> block so it's defined when checked ──
    injection = (
        f"\n<!-- Data baked by run.py --html on {__import__('datetime').date.today()} -->\n"
        f"<script>window.BAKED_DATA = {data_json};</script>\n"
    )

    if "<script>" in template:
        html = template.replace("<script>", injection + "<script>", 1)
    else:
        html = template.replace("</body>", injection + "</body>", 1) if "</body>" in template else template + injection

    # ── Write output ─────────────────────────────────────────────────
    out = Path(html_out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    log.info(f"HTML export  : {out}  ({len(articles)} articles baked in, "
             f"{out.stat().st_size // 1024} KB)")


def print_summary(articles: list[Article]) -> None:
    """Print a human-readable run summary to stdout."""
    print("\n" + "=" * 70)
    print(f"  Law Review Scraper 2026  --  {len(articles)} total articles")
    print(f"  Date filter: on or after {CUTOFF}")
    print("=" * 70)

    if not articles:
        print("\n  No articles found yet. Some issues may not yet be published.")
        print("  Expected: HBLR Vol16, SJIL Vol62, YJIA Spring 2026, YJIL Vol51/52.")
        print("=" * 70)
        return

    by_journal = Counter(a.journal for a in articles)
    print("\n  By journal:")
    for jname in JOURNAL_ORDER:
        n   = by_journal.get(jname, 0)
        bar = "+" * min(n, 40)
        print(f"    {jname:<6}  {n:>3}  {bar}")

    by_channel = Counter(a.channel for a in articles)
    print(f"\n  By channel:  " + "  |  ".join(f"{ch}: {n}" for ch, n in by_channel.most_common()))

    by_type = Counter(a.content_type for a in articles)
    print(f"  By type:     " + "  |  ".join(f"{t}: {n}" for t, n in by_type.most_common()))

    with_abstracts = sum(1 for a in articles if a.abstract)
    print(f"\n  Abstracts:   {with_abstracts}/{len(articles)} articles have abstracts")
    print("=" * 70 + "\n")
