"""The ranking rules, without a database."""

from uuid import UUID

from app.leaderboards.ranking import Standing, ranked

ADA = UUID("60000000-0000-0000-0000-000000000001")
BEN = UUID("60000000-0000-0000-0000-000000000002")
CARA = UUID("60000000-0000-0000-0000-000000000003")
DAN = UUID("60000000-0000-0000-0000-000000000004")


def test_equal_distances_share_a_rank_and_the_next_rank_skips():
    rows = ranked(
        [
            Standing(DAN, "dan", 500),
            Standing(BEN, "ben", 1000),
            Standing(CARA, "cara", 2000),
            Standing(ADA, "Ada", 1000),
        ]
    )

    assert [(row.rank, row.standing.name) for row in rows] == [
        (1, "cara"),
        (2, "Ada"),
        (2, "ben"),
        (4, "dan"),
    ]


def test_nobody_at_zero_is_listed():
    rows = ranked([Standing(ADA, "ada", 0), Standing(BEN, "ben", 25)])

    assert [row.standing.name for row in rows] == ["ben"]
    assert rows[0].rank == 1


def test_an_empty_board_has_no_rows():
    assert ranked([]) == []
