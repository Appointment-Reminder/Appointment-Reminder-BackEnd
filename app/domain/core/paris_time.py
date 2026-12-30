"""The business runs on Paris time. The hosted columns are `timestamptz` (read back aware), while dates from
the clock, a form or the sheet are naive Paris time: compare them through `paris_wall_clock`."""
from datetime import date, datetime
from zoneinfo import ZoneInfo

PARIS = ZoneInfo("Europe/Paris")


def paris_wall_clock(moment: datetime) -> datetime:
    """The wall-clock time in Paris. A naive datetime is already read as Paris time."""
    if moment.tzinfo is None:
        return moment
    return moment.astimezone(PARIS).replace(tzinfo=None)


def paris_today() -> date:
    return datetime.now(PARIS).date()
