"""Wiring: importing this module registers every producer's job kinds with the worker.

`app.llm` never imports a producer (it doesn't know pools or plans exist). Instead each
producer registers its kinds when its module is imported, and this file is the list of
those modules. Add a line here when a new producer defines a kind.
"""

import app.scraper.notes  # noqa: F401  (extract_pool_notes)
