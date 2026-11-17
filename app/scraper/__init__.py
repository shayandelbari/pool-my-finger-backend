"""The scraper: keeps the pool catalog in sync with montreal.ca (see ARCHITECTURE.md).

Layout:
    seeds.py      the seed list file: format, validation, building it from listing pages (pure)
    discovery.py  deciding how scrape targets must change to match the seeds (pure)
    status.py     health rules for the scraper (pure)
    store.py      every database read and write the scraper does
    service.py    entry points shared by the CLI, the API and (later) an admin panel
    __main__.py   the command line: `uv run python -m app.scraper --help`
"""
