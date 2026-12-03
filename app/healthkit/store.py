"""Apple Health swims, found by HealthKit's workout id."""

from uuid import UUID

from sqlmodel import Session, select

from app.models.user.swim_session import SwimSession


def find_imported(session: Session, profile_id: UUID, healthkit_uuid: UUID) -> SwimSession | None:
    return session.exec(
        select(SwimSession).where(
            SwimSession.profile_id == profile_id,
            SwimSession.healthkit_uuid == healthkit_uuid,
        )
    ).first()


def get_swim(session: Session, swim_id: UUID) -> SwimSession | None:
    return session.get(SwimSession, swim_id)
