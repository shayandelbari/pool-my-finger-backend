"""Tables the API writes for a signed-in user.

Profile is the Supabase Auth user. Around it: Swim Buddy connections, planned swims
(with weekly repeats, groups and buddy invites), logged swims (some imported from Apple
Health), weekly goal changes, C.Flo scores, in-app notices, and the Google Calendar
connection.
"""

from app.models.user.calendar_connection import CalendarConnection, CalendarStatus
from app.models.user.calendar_outbox import CalendarAction, CalendarOutbox
from app.models.user.cflo import CFlo, CFloPublic
from app.models.user.goal import Goal, GoalPublic, GoalType
from app.models.user.idempotency import IdempotencyKey
from app.models.user.notification import Notification
from app.models.user.profile import Profile, ProfileCreate, ProfilePublic, ProfileUpdate
from app.models.user.scheduled_swim import CalendarState, ScheduledSwim, ScheduledSwimPublic
from app.models.user.scheduled_swim_invite import (
    InviteStatus,
    ScheduledSwimInvite,
    ScheduledSwimInvitePublic,
)
from app.models.user.scheduled_swim_part import ScheduledSwimPart
from app.models.user.scheduled_swim_series import ScheduledSwimSeries, ScheduledSwimSeriesPublic
from app.models.user.scheduled_swim_series_part import ScheduledSwimSeriesPart
from app.models.user.swim_buddy import BuddyStatus, SwimBuddy, SwimBuddyPublic
from app.models.user.swim_group import SwimGroup
from app.models.user.swim_session import SwimSession, SwimSessionPublic

__all__ = [
    "BuddyStatus",
    "CFlo",
    "CFloPublic",
    "CalendarAction",
    "CalendarConnection",
    "CalendarOutbox",
    "CalendarState",
    "CalendarStatus",
    "Goal",
    "GoalPublic",
    "GoalType",
    "IdempotencyKey",
    "InviteStatus",
    "Notification",
    "Profile",
    "ProfileCreate",
    "ProfilePublic",
    "ProfileUpdate",
    "ScheduledSwim",
    "ScheduledSwimInvite",
    "ScheduledSwimInvitePublic",
    "ScheduledSwimPart",
    "ScheduledSwimPublic",
    "ScheduledSwimSeries",
    "ScheduledSwimSeriesPart",
    "ScheduledSwimSeriesPublic",
    "SwimBuddy",
    "SwimBuddyPublic",
    "SwimGroup",
    "SwimSession",
    "SwimSessionPublic",
]
