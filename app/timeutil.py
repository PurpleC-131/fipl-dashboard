"""One place for time. All plants run on West Africa Time (UTC+1, no daylight saving).

The database stores every time in UTC with its time zone attached.
The app shows every time in plant time.
"""
from datetime import datetime, timedelta, timezone
from typing import Optional

PLANT_TZ = timezone(timedelta(hours=1), "WAT")


def now() -> datetime:
    """Current time, time-zone aware, in plant time."""
    return datetime.now(PLANT_TZ)


def to_plant(value: Optional[datetime]) -> Optional[datetime]:
    """Any stored time converted to plant time for display."""
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(PLANT_TZ)


def from_form(value) -> Optional[datetime]:
    """A date-time box value like '2026-12-17T21:35' read as plant time."""
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=PLANT_TZ)
