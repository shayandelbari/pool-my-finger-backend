from datetime import date, time

import sqlalchemy as sa

from app.models._columns import utc_now
from app.models.pool import (
    Access,
    Audience,
    DayOfWeek,
    NoteKind,
    OpeningHours,
    Pool,
    PoolImport,
    PoolNote,
    PoolPublic,
    PoolType,
    Region,
    SlotSource,
    SwimPeriod,
    SwimPeriodPublic,
    SwimSlot,
    SwimSlotPublic,
)


def make_pool() -> Pool:
    return Pool(
        source_id="pool-centre-du-plateau",
        source_url="https://montreal.ca/en/places/pool-centre-du-plateau",
        name="Centre du Plateau",
        region_id=1,
        pool_type_id=1,
        street_address="1 rue Example",
        postal_code="H2X 1Y4",
        latitude=45.52,
        longitude=-73.58,
        access=Access.FREE,
        last_verified_at=utc_now(),
        source_snapshot_id=1,
    )


def make_period() -> SwimPeriod:
    return SwimPeriod(
        pool_id=1,
        activity="free swim",
        label="Winter",
        valid_from=date(2026, 1, 1),
        source_snapshot_id=1,
    )


def make_slot() -> SwimSlot:
    return SwimSlot(
        period_id=1,
        weekday=DayOfWeek.SUNDAY,
        start_time=time(9, 0),
        end_time=time(10, 0),
        audience=Audience.EVERYONE,
        audience_label="Free swim",
        source=SlotSource.PAGE,
    )


def make_hours() -> OpeningHours:
    return OpeningHours(
        pool_id=1,
        opens=time(8, 0),
        closes=time(21, 0),
        source_snapshot_id=1,
    )


def make_note() -> PoolNote:
    return PoolNote(
        pool_id=1,
        kind=NoteKind.GENERAL,
        text="Open as usual",
        language="en",
        llm_job_id=1,
    )


def foreign_key(model: type, column: str) -> sa.ForeignKey:
    (key,) = model.__table__.c[column].foreign_keys  # type: ignore[attr-defined]
    return key


def test_catalog_enums_are_stored_as_their_values():
    expected = {
        (Pool, "access"): ["free", "paid", "unknown"],
        (Pool, "closure_source"): ["page_alert", "description"],
        (SwimSlot, "weekday"): [
            "sunday",
            "monday",
            "tuesday",
            "wednesday",
            "thursday",
            "friday",
            "saturday",
        ],
        (OpeningHours, "weekday"): [
            "sunday",
            "monday",
            "tuesday",
            "wednesday",
            "thursday",
            "friday",
            "saturday",
        ],
        (SwimSlot, "audience"): [
            "everyone",
            "adults",
            "families",
            "children",
            "lane_swimming",
            "seniors",
            "other",
        ],
        (SwimSlot, "source"): ["page", "llm"],
        (PoolNote, "kind"): [
            "closure",
            "partial_closure",
            "lanes",
            "access",
            "hours",
            "general",
        ],  # fmt: skip,
    }

    for (model, name), values in expected.items():
        column_type = model.__table__.c[name].type  # type: ignore[attr-defined]
        assert isinstance(column_type, sa.Enum)
        assert column_type.native_enum is False
        assert column_type.enums == values


def test_children_are_deleted_with_their_parent():
    deleted_with_parent = [
        (SwimPeriod, "pool_id", "pool.id"),
        (SwimSlot, "period_id", "swim_period.id"),
        (OpeningHours, "pool_id", "pool.id"),
        (PoolNote, "pool_id", "pool.id"),
    ]

    for model, column, target in deleted_with_parent:
        key = foreign_key(model, column)
        assert key.target_fullname == target
        assert key.ondelete == "CASCADE"


def test_lookup_and_source_rows_are_not_deleted_from_a_child():
    kept = [
        (Pool, "region_id", "region.id"),
        (Pool, "pool_type_id", "pool_type.id"),
        (Pool, "source_snapshot_id", "page_snapshot.id"),
        (SwimPeriod, "source_snapshot_id", "page_snapshot.id"),
        (OpeningHours, "source_snapshot_id", "page_snapshot.id"),
        (PoolNote, "llm_job_id", "llm_job.id"),
    ]

    for model, column, target in kept:
        key = foreign_key(model, column)
        assert key.target_fullname == target
        assert key.ondelete == "RESTRICT"


def test_id_and_source_columns_use_the_matching_integer_width():
    small = [(PoolType, "id"), (Pool, "pool_type_id")]
    plain = [
        (Pool, "source_snapshot_id"),
        (SwimPeriod, "source_snapshot_id"),
        (OpeningHours, "source_snapshot_id"),
        (PoolNote, "llm_job_id"),
    ]
    wide = [
        (Region, "id"),
        (Pool, "id"),
        (SwimPeriod, "id"),
        (SwimSlot, "id"),
        (OpeningHours, "id"),
        (PoolNote, "id"),
    ]

    for model, column in small:
        assert type(model.__table__.c[column].type) is sa.SmallInteger  # type: ignore[attr-defined]
    for model, column in plain:
        assert type(model.__table__.c[column].type) is sa.Integer  # type: ignore[attr-defined]
    for model, column in wide:
        assert type(model.__table__.c[column].type) is sa.BigInteger  # type: ignore[attr-defined]


def test_names_and_coordinates_use_text_and_double_precision():
    for model, column in ((Region, "code"), (Region, "name"), (SwimPeriod, "activity")):
        assert type(model.__table__.c[column].type) is sa.Text  # type: ignore[attr-defined]
    assert type(Pool.__table__.c.latitude.type) is sa.Double  # type: ignore[attr-defined]


def test_new_catalog_rows_start_unset_where_the_page_may_omit_them():
    pool = make_pool()
    period = make_period()
    slot = make_slot()
    hours = make_hours()
    note = make_note()

    assert pool.phone is None
    assert pool.closure_source is None
    assert Pool.__table__.c.postal_code.nullable is True  # type: ignore[attr-defined]
    assert pool.model_copy(update={"postal_code": None}).postal_code is None
    assert period.valid_until is None
    assert slot.is_cancelled is False
    assert hours.weekday is None
    assert note.needs_review is False
    assert note.created_at.tzinfo is not None


def test_public_pool_hides_scraper_ids_and_import_keeps_them():
    assert "id" in PoolPublic.model_fields
    assert "source_id" not in PoolPublic.model_fields
    assert "source_snapshot_id" not in PoolPublic.model_fields
    assert "source_id" in PoolImport.model_fields
    assert "source_snapshot_id" in PoolImport.model_fields


def unique_keys(model: type) -> dict[str, list[str]]:
    table = model.__table__  # type: ignore[attr-defined]
    return {
        c.name: [col.name for col in c.columns]
        for c in table.constraints
        if isinstance(c, sa.UniqueConstraint)
    }


def test_periods_and_slots_have_the_natural_key_the_import_matches_on():
    assert unique_keys(SwimPeriod) == {
        "uq_swim_period_key": ["pool_id", "activity", "label", "valid_from"]
    }
    assert unique_keys(SwimSlot) == {
        "uq_swim_slot_key": [
            "period_id", "weekday", "start_time", "end_time", "audience_label", "source",
        ]
    }  # fmt: skip


def test_periods_and_slots_are_marked_removed_not_deleted():
    for model in (SwimPeriod, SwimSlot):
        column = model.__table__.c.removed_at  # type: ignore[attr-defined]
        assert column.nullable is True and column.type.timezone is True
    assert make_period().removed_at is None and make_slot().removed_at is None
    # Bookkeeping: the API filters on it rather than serving it.
    assert "removed_at" not in SwimPeriodPublic.model_fields
    assert "removed_at" not in SwimSlotPublic.model_fields
