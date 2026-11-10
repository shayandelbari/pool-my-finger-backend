from pathlib import Path

import pytest
from pydantic import ValidationError

from app.scraper.seeds import (
    SeedFile,
    SeedPool,
    build_seed_file,
    load_seed_file,
    parse_listing_html,
    write_seed_file,
)

LISTING = Path(__file__).parents[1] / "fixtures" / "montreal" / "listing"


def listing_pages() -> list[str]:
    return [p.read_text(encoding="utf-8") for p in sorted(LISTING.glob("page-*.html"))]


def test_listing_pages_hold_all_103_pools():
    page_1, page_2 = listing_pages()

    assert len(parse_listing_html(page_1)) == 100
    assert len(parse_listing_html(page_2)) == 3
    assert len(build_seed_file([page_1, page_2]).pools) == 103


def test_card_details_are_read_from_the_listing():
    pools = {p.source_id: p for p in parse_listing_html(listing_pages()[0])}

    assert pools["bain-emard"] == SeedPool(
        source_id="bain-emard",
        url="https://montreal.ca/en/places/bain-emard",
        name="Bain Émard",
        borough="Le Sud-Ouest",
    )


def test_committed_seed_file_matches_the_listing_fixtures():
    # Fails if someone edits pools.json by hand or updates the fixtures without rebuilding.
    assert load_seed_file() == build_seed_file(listing_pages())


def test_seed_file_round_trips(tmp_path: Path):
    seed_file = build_seed_file(listing_pages())
    path = tmp_path / "pools.json"

    write_seed_file(seed_file, path)

    assert load_seed_file(path) == seed_file


def test_seed_url_must_be_the_page_of_its_slug():
    with pytest.raises(ValidationError):
        SeedPool(source_id="bain-emard", url="https://montreal.ca/en/places/bain-morgan", name="x")
    with pytest.raises(ValidationError):  # the filtered listing is not a pool page
        SeedPool(source_id="places", url="https://montreal.ca/en/places?page=2", name="x")


def test_seed_file_rejects_duplicates_and_empty_lists():
    pool = SeedPool(
        source_id="bain-emard", url="https://montreal.ca/en/places/bain-emard", name="x"
    )

    with pytest.raises(ValidationError, match="duplicate"):
        SeedFile(source="s", note="n", pools=[pool, pool])
    with pytest.raises(ValidationError, match="empty"):
        SeedFile(source="s", note="n", pools=[])


def test_build_stops_when_pages_disagree_about_a_pool():
    page = (
        '<a class="card" href="https://montreal.ca/en/places/bain-emard">'
        '<div class="card-title">{}</div></a>'
    )

    with pytest.raises(ValueError, match="disagree"):
        build_seed_file([page.format("Bain Émard"), page.format("Bain Emard (renamed)")])


def test_non_pool_links_are_ignored():
    html = (
        '<a class="card" href="https://montreal.ca/en/news/something">'
        '<div class="card-title">News</div></a>'
    )

    assert parse_listing_html(html) == []
