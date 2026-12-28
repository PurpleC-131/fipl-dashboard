"""Unit modes and counters.

Every mode change is logged as a UnitEvent. From that log:
- starts      +1 each time a unit goes from not running to Running
- fired hours  time spent in Running, added when the unit leaves Running (and shown live while it runs)
- next inspection: whichever comes first, the fired-hours or the starts limit
"""
from datetime import timedelta, timezone
from typing import Optional

from sqlmodel import Session, col, select

from app.models import Unit, UnitEvent, User
from app.timeutil import now

MODES = ("Running", "Standby", "Outage", "Trip", "Not reported")
DOWN = ("Outage", "Standby")


def aware(dt):
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def running_hours_now(unit: Unit) -> float:
    """Hours in the current Running spell, not yet added to fired_hours."""
    if unit.mode != "Running" or unit.mode_since is None:
        return 0.0
    return max(0.0, (now() - aware(unit.mode_since)).total_seconds() / 3600)


def fired_hours(unit: Unit) -> float:
    return (unit.fired_hours or 0) + running_hours_now(unit)


def set_mode(session: Session, unit: Unit, mode: str, user: Optional[User], note: str = "", at=None) -> Optional[UnitEvent]:
    """Changes a unit's mode, updates counters, logs it. Returns None if nothing changed."""
    if mode not in MODES:
        raise ValueError(f"Unknown mode {mode}")
    if mode == unit.mode:
        return None
    at = at or now().replace(microsecond=0)
    if unit.mode == "Running":
        unit.fired_hours = int(round(fired_hours(unit)))
    if mode == "Running":
        unit.starts = (unit.starts or 0) + 1
    event = UnitEvent(unit_id=unit.id, at=at, from_mode=unit.mode, to_mode=mode,
                      user_id=user.id if user else None, note=note[:300])
    unit.mode, unit.mode_since = mode, at
    session.add(unit)
    session.add(event)
    session.flush()
    return event


def inspection(unit: Unit) -> dict:
    """Progress towards the next inspection, by hours and by starts."""
    hours = fired_hours(unit)
    out = {"type": unit.next_insp_type or "", "hours_left": None, "starts_left": None, "pct": 0.0, "due_by": ""}
    pcts = []
    if unit.next_insp_hours:
        out["hours_left"] = unit.next_insp_hours - hours
        pcts.append((hours / unit.next_insp_hours, "hours"))
    if unit.next_insp_starts:
        out["starts_left"] = unit.next_insp_starts - (unit.starts or 0)
        pcts.append(((unit.starts or 0) / unit.next_insp_starts, "starts"))
    if pcts:
        pct, by = max(pcts)
        out["pct"], out["due_by"] = pct, by
    return out


def mode_history(session: Session, unit_id: int, since=None) -> list:
    q = select(UnitEvent).where(UnitEvent.unit_id == unit_id).order_by(UnitEvent.at)
    rows = session.exec(q).all()
    if since is not None:
        rows = [e for e in rows if aware(e.at) >= since]
    return rows


def mode_timeline(session: Session, unit: Unit, start) -> list:
    """[(from_time, mode), ...] covering start..now, for the historian."""
    events = session.exec(select(UnitEvent).where(UnitEvent.unit_id == unit.id).order_by(UnitEvent.at)).all()
    before = [e for e in events if aware(e.at) <= start]
    first_mode = before[-1].to_mode if before else (events[0].from_mode if events else unit.mode) or unit.mode
    timeline = [(start, first_mode)]
    for e in events:
        if aware(e.at) > start:
            timeline.append((aware(e.at), e.to_mode))
    return timeline
