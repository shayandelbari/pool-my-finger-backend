"""Tables the API writes for a signed-in user.

Profile is the Supabase Auth user. Around it: Swim Buddy connections, planned swims
(with weekly repeats and buddy invites), logged swims and their workouts, weekly goals
and C.Flo scores. UserSchedule is the one schedule a profile owns.
"""

from app.models.user.cflo import CFlo, CFloPublic
from app.models.user.goal import Goal, GoalPublic, GoalType
from app.models.user.profile import Profile, ProfileCreate, ProfilePublic, ProfileUpdate
from app.models.user.scheduled_swim import ScheduledSwim, ScheduledSwimPublic, ScheduledSwimStatus
from app.models.user.scheduled_swim_invite import (
    InviteStatus,
    ScheduledSwimInvite,
    ScheduledSwimInvitePublic,
)
from app.models.user.scheduled_swim_series import ScheduledSwimSeries, ScheduledSwimSeriesPublic
from app.models.user.swim_buddy import BuddyStatus, SwimBuddy, SwimBuddyPublic
from app.models.user.swim_exercise import Stroke, SwimExercise, SwimExercisePublic
from app.models.user.swim_session import SwimSession, SwimSessionPublic
from app.models.user.swim_set import SwimSet, SwimSetPublic
from app.models.user.swim_set_rest import SwimSetRest, SwimSetRestPublic
from app.models.user.user_schedule import UserSchedule, UserSchedulePublic

__all__ = [
    "BuddyStatus",
    "CFlo",
    "CFloPublic",
    "Goal",
    "GoalPublic",
    "GoalType",
    "InviteStatus",
    "Profile",
    "ProfileCreate",
    "ProfilePublic",
    "ProfileUpdate",
    "ScheduledSwim",
    "ScheduledSwimInvite",
    "ScheduledSwimInvitePublic",
    "ScheduledSwimPublic",
    "ScheduledSwimSeries",
    "ScheduledSwimSeriesPublic",
    "ScheduledSwimStatus",
    "Stroke",
    "SwimBuddy",
    "SwimBuddyPublic",
    "SwimExercise",
    "SwimExercisePublic",
    "SwimSession",
    "SwimSessionPublic",
    "SwimSet",
    "SwimSetPublic",
    "SwimSetRest",
    "SwimSetRestPublic",
    "UserSchedule",
    "UserSchedulePublic",
]
