"""Weekly leaderboards."""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.auth import CurrentUserDep
from app.core.db import SessionDep
from app.leaderboards.service import read_board
from app.leaderboards.wire import Board, LeaderboardOut

router = APIRouter(prefix="/me/leaderboards", tags=["leaderboards"])


def leaderboard_now() -> datetime:
    """The clock that decides which week a board shows. Tests override this."""
    return datetime.now(UTC)


@router.get("/{board}", response_model=LeaderboardOut)
def get_board(
    board: Board,
    user: CurrentUserDep,
    session: SessionDep,
    now: Annotated[datetime, Depends(leaderboard_now)],
) -> LeaderboardOut:
    """This week's board of Apple Health distance. 409 not_on_board until the user opts in.

    Buddies: you and your accepted Swim Buddies who opted in, everyone above 0 m. Public:
    everyone who opted in, the top rows plus your own row when it is lower.
    """
    return read_board(session, user, board, now=now)
