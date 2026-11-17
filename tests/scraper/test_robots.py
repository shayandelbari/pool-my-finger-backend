from pathlib import Path

from app.scraper.robots import RobotsRules

UA = "PoolMyFinger/0.1 (+https://example.org)"
# montreal.ca's robots.txt as of November 2026.
MONTREAL = RobotsRules.parse(
    (Path(__file__).parents[1] / "fixtures" / "montreal" / "robots.txt").read_text("utf-8")
)


def test_pool_pages_are_allowed_on_montreal_ca():
    assert MONTREAL.allows(UA, "https://montreal.ca/en/places/piscine-pere-marquette")
    assert MONTREAL.allows(UA, "https://montreal.ca/robots.txt")


def test_the_filtered_listing_is_disallowed_on_montreal_ca():
    listing = "https://montreal.ca/en/places?mtl_content.lieux.type.code=PISI%2CPIEX&page=2"

    assert not MONTREAL.allows(UA, listing)
    assert not MONTREAL.allows(UA, "https://montreal.ca/en/search?q=pool")
    assert not MONTREAL.allows(UA, "https://montreal.ca/en/alerts/123")


def test_commented_out_rules_are_ignored():
    assert MONTREAL.allows(UA, "https://montreal.ca/en/places?arrondissement=VRD")


def test_wildcard_matches_any_run_of_characters():
    rules = RobotsRules.parse("User-agent: *\nDisallow: /*.pdf$")

    assert not rules.allows(UA, "https://x.org/files/a.pdf")
    assert rules.allows(UA, "https://x.org/files/a.pdf?download=1")  # $ anchors the end


def test_longest_rule_wins_and_allow_wins_a_tie():
    rules = RobotsRules.parse("User-agent: *\nDisallow: /private\nAllow: /private/open\n")

    assert not rules.allows(UA, "https://x.org/private/secret")
    assert rules.allows(UA, "https://x.org/private/open/page")
    assert RobotsRules.parse("User-agent: *\nDisallow: /a\nAllow: /a").allows(UA, "https://x.org/a")


def test_a_group_naming_our_bot_replaces_the_default_group():
    text = "User-agent: *\nDisallow: /\n\nUser-agent: PoolMyFinger\nDisallow: /admin\n"
    rules = RobotsRules.parse(text)

    assert rules.allows(UA, "https://x.org/en/places/a")
    assert not rules.allows(UA, "https://x.org/admin")
    assert not rules.allows("OtherBot/1.0", "https://x.org/en/places/a")


def test_several_user_agents_can_share_one_group():
    rules = RobotsRules.parse("User-agent: a\nUser-agent: poolmyfinger\nDisallow: /x\n")

    assert not rules.allows(UA, "https://x.org/x")


def test_empty_file_and_empty_disallow_allow_everything():
    assert RobotsRules.allow_all().allows(UA, "https://x.org/anything?mtl_=1")
    assert RobotsRules.parse("User-agent: *\nDisallow:\n").allows(UA, "https://x.org/a")
