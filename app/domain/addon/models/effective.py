from datetime import date, datetime, time
from typing import Iterable, Optional, Protocol, TypeVar

from app.domain.core.paris_time import wall_clock


class Versioned(Protocol):
    @property
    def effective_from(self) -> datetime: ...


V = TypeVar("V", bound=Versioned)


def latest_in_effect(versions: Iterable[V], at: datetime) -> Optional[V]:
    """The version with the latest `effective_from` that has passed; None when none has."""
    at = wall_clock(at)
    started = [v for v in versions if wall_clock(v.effective_from) <= at]
    return max(started, key=lambda v: wall_clock(v.effective_from), default=None)


def in_effect_or_earliest(versions: Iterable[V], at: datetime) -> Optional[V]:
    """For a past booking: the version in effect at `at`, else the earliest one; None without any."""
    versions = list(versions)
    return latest_in_effect(versions, at) or min(
        versions, key=lambda v: wall_clock(v.effective_from), default=None)


def in_effect_on(versions: Iterable[V], day: date) -> Optional[V]:
    """The version in effect on `day`, one taking effect during it included, else the earliest; None without any."""
    return in_effect_or_earliest(versions, datetime.combine(day, time.max))


def session_day(appointment_date: datetime) -> date:
    """The day of the session in Paris, whose rates an Add-on takes."""
    return wall_clock(appointment_date).date()
