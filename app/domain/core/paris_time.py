from datetime import datetime
from zoneinfo import ZoneInfo

PARIS = ZoneInfo("Europe/Paris")


def paris_wall_clock(moment: datetime) -> datetime:
    """The wall-clock time in Paris. A naive datetime is already read as Paris time."""
    if moment.tzinfo is None:
        return moment
    return moment.astimezone(PARIS).replace(tzinfo=None)
