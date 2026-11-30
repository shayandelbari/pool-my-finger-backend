"""Calendar shapes. The refresh token is never sent."""

from datetime import datetime

from pydantic import BaseModel

from app.models.user.calendar_connection import CalendarStatus


class ConnectIn(BaseModel):
    code: str


class ConnectionOut(BaseModel):
    google_account_email: str
    status: CalendarStatus
    connected_at: datetime
    last_synced_at: datetime | None


class BusyOut(BaseModel):
    start: datetime
    end: datetime
