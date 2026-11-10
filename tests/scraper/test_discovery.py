from app.scraper.discovery import SyncPlan, TargetState, plan_sync
from app.scraper.seeds import SeedPool


def seed(slug: str, name: str | None = None) -> SeedPool:
    return SeedPool(source_id=slug, url=f"https://montreal.ca/en/places/{slug}", name=name or slug)


def state(slug: str, name: str | None = None, active: bool = True) -> TargetState:
    return TargetState(
        source_id=slug,
        url=f"https://montreal.ca/en/places/{slug}",
        listing_title=name or slug,
        is_active=active,
    )


def apply(existing: list[TargetState], plan: SyncPlan) -> list[TargetState]:
    """What the targets look like after a plan is written (mirrors store.apply_sync)."""
    result = {t.source_id: t for t in existing}
    for s in plan.to_add + plan.to_update + plan.to_reactivate:
        result[s.source_id] = TargetState(s.source_id, s.url, s.name, True)
    for source_id in plan.to_deactivate:
        t = result[source_id]
        result[source_id] = TargetState(t.source_id, t.url, t.listing_title, False)
    return list(result.values())


def test_first_run_adds_every_seed():
    plan = plan_sync([], [seed("a"), seed("b")])

    assert [s.source_id for s in plan.to_add] == ["a", "b"]
    assert plan.summary() == {
        "added": 2,
        "updated": 0,
        "reactivated": 0,
        "deactivated": 0,
        "unchanged": 0,
    }


def test_matching_targets_are_left_alone():
    plan = plan_sync([state("a")], [seed("a")])

    assert not plan.has_changes
    assert plan.unchanged == 1


def test_renamed_pool_is_updated():
    plan = plan_sync([state("a", name="Old name")], [seed("a", name="New name")])

    assert [s.name for s in plan.to_update] == ["New name"]


def test_pool_removed_from_seeds_is_deactivated_not_deleted():
    plan = plan_sync([state("a"), state("gone")], [seed("a")])

    assert plan.to_deactivate == ["gone"]
    assert not plan.to_add


def test_inactive_target_back_in_the_seeds_is_reactivated():
    plan = plan_sync([state("a", active=False)], [seed("a")])

    assert [s.source_id for s in plan.to_reactivate] == ["a"]


def test_inactive_target_not_in_the_seeds_stays_inactive():
    plan = plan_sync([state("old", active=False)], [seed("a")])

    assert plan.to_deactivate == []


def test_second_run_changes_nothing():
    existing = [
        state("kept"),
        state("renamed", name="Old"),
        state("gone"),
        state("back", active=False),
    ]
    seeds = [seed("kept"), seed("renamed", name="New"), seed("back"), seed("new")]

    after_first_run = apply(existing, plan_sync(existing, seeds))

    assert not plan_sync(after_first_run, seeds).has_changes
