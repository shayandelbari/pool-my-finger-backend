"""Deciding how the scrape targets must change to match the seed list. Pure code.

The seed list is the source of truth for which pages to watch:

- a seed with no target         → add it (due right away)
- a seed whose target is inactive → reactivate it
- a seed whose URL or name changed → update it
- an active target with no seed → deactivate it (never delete: its snapshots are history)

A page that later returns 404 is marked inactive by the fetch step; the health check then
reports the mismatch until someone removes that pool from the seed list.
"""

from collections.abc import Iterable
from dataclasses import dataclass, field

from app.scraper.seeds import SeedPool


@dataclass(frozen=True)
class TargetState:
    """What discovery needs to know about an existing scrape target."""

    source_id: str
    url: str
    listing_title: str | None
    is_active: bool


@dataclass
class SyncPlan:
    to_add: list[SeedPool] = field(default_factory=list)
    to_update: list[SeedPool] = field(default_factory=list)
    to_reactivate: list[SeedPool] = field(default_factory=list)
    to_deactivate: list[str] = field(default_factory=list)  # source_ids
    unchanged: int = 0

    @property
    def has_changes(self) -> bool:
        return bool(self.to_add or self.to_update or self.to_reactivate or self.to_deactivate)

    def summary(self) -> dict[str, int]:
        return {
            "added": len(self.to_add),
            "updated": len(self.to_update),
            "reactivated": len(self.to_reactivate),
            "deactivated": len(self.to_deactivate),
            "unchanged": self.unchanged,
        }


def plan_sync(existing: Iterable[TargetState], seeds: Iterable[SeedPool]) -> SyncPlan:
    current = {target.source_id: target for target in existing}
    plan = SyncPlan()
    seed_ids: set[str] = set()
    for seed in seeds:
        seed_ids.add(seed.source_id)
        target = current.get(seed.source_id)
        if target is None:
            plan.to_add.append(seed)
        elif not target.is_active:
            plan.to_reactivate.append(seed)
        elif (target.url, target.listing_title) != (seed.url, seed.name):
            plan.to_update.append(seed)
        else:
            plan.unchanged += 1
    plan.to_deactivate = sorted(
        source_id
        for source_id, target in current.items()
        if target.is_active and source_id not in seed_ids
    )
    return plan
