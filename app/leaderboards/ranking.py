"""Ranking rules for a board. Pure: no database, so they're tested on their own."""

from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True)
class Standing:
    """One person's total for the week, with the name the caller sees."""

    profile_id: UUID
    name: str
    distance_meters: int
    # The part of the distance from Apple Health swims (all of it on the public board).
    health_kit_meters: int = 0


@dataclass(frozen=True)
class Ranked:
    rank: int
    standing: Standing


def ranked(standings: list[Standing]) -> list[Ranked]:
    """Most distance first. Nobody at 0 m is listed.

    Equal distances share a rank, and the next rank skips (1, 2, 2, 4). People with the
    same distance are listed alphabetically by the name shown.
    """
    rows = sorted(
        (standing for standing in standings if standing.distance_meters > 0),
        key=lambda standing: (
            -standing.distance_meters,
            standing.name.casefold(),
            str(standing.profile_id),
        ),
    )
    result: list[Ranked] = []
    rank = 0
    for position, standing in enumerate(rows, start=1):
        if position == 1 or standing.distance_meters != rows[position - 2].distance_meters:
            rank = position
        result.append(Ranked(rank=rank, standing=standing))
    return result
