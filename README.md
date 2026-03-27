# Clerk Sheep Flagship

Scraper and digest for **flagship T14 law reviews** — Harvard, Yale, Stanford, Columbia (more coming).

Sister project: [clerk-sheep-radar](https://github.com/kaiwulaw/clerk-sheep-radar) (tech, IP, international specialty journals).

## Journals

| ID | Journal | Bluebook |
|----|---------|----------|
| `hlr` | Harvard Law Review | Harv. L. Rev. |
| `ylj` | Yale Law Journal | Yale L.J. |
| `slr` | Stanford Law Review | Stan. L. Rev. |
| `colr` | Columbia Law Review | Colum. L. Rev. |

## Quick Start

```bash
pip install -r requirements.txt
python run.py --html index.html
```

## GitHub Pages

Push `index.html` to this repo, enable Pages under Settings → Pages → `main` / root.

Live URL: `https://kaiwulaw.github.io/clerk-sheep-flagship/`

## Adding a Journal

1. Create `law_review_scraper/journals/newjournal.py` (inherit `BaseScraper`)
2. Add to `law_review_scraper/journals/__init__.py` → `REGISTRY`
3. Add Bluebook abbr and school to `config.py`
