"""Leaderboard shapes."""

from datetime import date
from enum import StrEnum

from pydantic import BaseModel


class Board(StrEnum):
    BUDDIES = "buddies"
    PUBLIC = "public"


class LeaderboardRow(BaseModel):
    rank: int
    # Buddies board: the display name, or the username. Public board: the username.
    name: str
    # Buddies board: every logged swim. Public board: Apple Health swims only.
    distance_meters: int
    # The part of `distance_meters` from Apple Health swims. Equal to it on the public
    # board; on the buddies board the app marks the row verified when they're equal.
    health_kit_meters: int
    is_me: bool


class LeaderboardOut(BaseModel):
    board: Board
    # The Monday this week's board started, Montréal time. The same for everyone.
    week_start: date
    entries: list[LeaderboardRow]
    # Your own row when it isn't in `entries` (public board, below the top rows).
    # Null when it is in `entries`, and when you have no distance yet this week.
    me: LeaderboardRow | None
