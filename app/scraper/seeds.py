"""The seed list: which montreal.ca pool pages the scraper watches.

montreal.ca's robots.txt forbids bots on the filtered listing (`Disallow: /*?*mtl_*`), so
the list is built from listing pages a person saved in a browser, and kept in the repo as
`seeds/pools.json`, where every change goes through review. Pure code: no network, no database.
"""

import json
import re
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from typing import Self

from pydantic import BaseModel, field_validator, model_validator

SEED_FILE = Path(__file__).parent / "seeds" / "pools.json"

LISTING_URL = "https://montreal.ca/en/places?mtl_content.lieux.type.code=PISI%2CPIEX"
REBUILD_NOTE = (
    "Built from listing pages saved in a browser (robots.txt disallows bots on the listing). "
    "Rebuild: uv run python -m app.scraper build-seeds tests/fixtures/montreal/listing/*.html"
)

# A pool page: https://montreal.ca/en/places/<slug>, with nothing after the slug.
PLACE_URL = re.compile(r"^https://montreal\.ca/en/places/(?P<slug>[a-z0-9]+(?:-[a-z0-9]+)*)$")


class SeedPool(BaseModel):
    """One pool page to watch, as the listing describes it."""

    source_id: str  # the slug, e.g. "bain-emard"
    url: str
    name: str
    borough: str | None = None

    @model_validator(mode="after")
    def url_matches_source_id(self) -> Self:
        match = PLACE_URL.match(self.url)
        if match is None or match["slug"] != self.source_id:
            raise ValueError(f"{self.url!r} is not the montreal.ca page for {self.source_id!r}")
        return self


class SeedFile(BaseModel):
    source: str
    note: str
    pools: list[SeedPool]

    @field_validator("pools")
    @classmethod
    def unique_and_not_empty(cls, pools: list[SeedPool]) -> list[SeedPool]:
        if not pools:
            raise ValueError("the seed list is empty")
        counts = Counter(p.source_id for p in pools)
        duplicates = {source_id for source_id, count in counts.items() if count > 1}
        if duplicates:
            raise ValueError(f"duplicate pools in the seed list: {sorted(duplicates)}")
        return pools


class _ListingParser(HTMLParser):
    """Collects the result cards of a montreal.ca places listing page.

    Each card is `<a class="card" href=...>` containing `div.card-title` and one
    `div.list-group-info-item` per detail line (address, then borough).
    """

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.cards: list[dict[str, object]] = []
        self._card: dict[str, object] | None = None
        self._field: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        classes = (attributes.get("class") or "").split()
        if tag == "a" and "card" in classes and attributes.get("href"):
            self._card = {"url": attributes["href"], "title": [], "infos": []}
        elif self._card is not None and tag == "div":
            if "card-title" in classes:
                self._field = self._card["title"]  # type: ignore[assignment]
            elif "list-group-info-item" in classes:
                self._field = []
                self._card["infos"].append(self._field)  # type: ignore[union-attr]

    def handle_endtag(self, tag: str) -> None:
        if tag == "div":
            self._field = None
        elif tag == "a" and self._card is not None:
            self.cards.append(self._card)
            self._card = None

    def handle_data(self, data: str) -> None:
        if self._field is not None:
            self._field.append(data)


def _clean(parts: list[str]) -> str:
    return " ".join("".join(parts).split())


def parse_listing_html(html: str) -> list[SeedPool]:
    """Every pool card on one saved listing page, in page order."""
    parser = _ListingParser()
    parser.feed(html)
    pools = []
    for card in parser.cards:
        url = str(card["url"]).rstrip("/")
        match = PLACE_URL.match(url)
        if match is None:
            continue  # not a place page (shouldn't happen on a places listing)
        infos = [_clean(info) for info in card["infos"]]  # type: ignore[union-attr]
        pools.append(
            SeedPool(
                source_id=match["slug"],
                url=url,
                name=_clean(card["title"]),  # type: ignore[arg-type]
                # Detail lines are address then borough; the borough is the last one.
                borough=infos[-1] if len(infos) >= 2 else None,
            )
        )
    return pools


def build_seed_file(listing_pages: list[str]) -> SeedFile:
    """Merge the cards of several listing pages into one seed list, sorted by slug.

    The same pool on two pages is fine if both cards agree; different details for the
    same slug mean the pages were saved at different times, so the build stops.
    """
    by_id: dict[str, SeedPool] = {}
    for html in listing_pages:
        for pool in parse_listing_html(html):
            known = by_id.setdefault(pool.source_id, pool)
            if known != pool:
                raise ValueError(f"listing pages disagree about {pool.source_id!r}: re-save them")
    pools = sorted(by_id.values(), key=lambda p: p.source_id)
    return SeedFile(source=LISTING_URL, note=REBUILD_NOTE, pools=pools)


def load_seed_file(path: Path = SEED_FILE) -> SeedFile:
    return SeedFile.model_validate_json(path.read_text(encoding="utf-8"))


def write_seed_file(seed_file: SeedFile, path: Path = SEED_FILE) -> None:
    # Pretty and stable (sorted pools, fixed key order), so `git diff` shows exactly
    # which pools were added or removed.
    text = json.dumps(seed_file.model_dump(), indent=2, ensure_ascii=False)
    path.write_text(text + "\n", encoding="utf-8")
