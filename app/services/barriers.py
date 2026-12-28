"""The barrier board: every safety barrier that is weakened right now, in one list.

Major accident investigations keep finding the same thing: the information existed, but in
different places (a permit here, a bypass there, an alarm on another screen). This module
pulls it together. Each item says how bad (red or amber), where, what, since when, and links
to the record behind it.

Sources:
1. Overrides and bypasses of safety systems (active, overdue, or awaiting approval)
2. CO2 fire protection inhibited for open permits
3. A unit running while an open permit needs it down
4. A unit tripped while work is live on it
5. Gas retests overdue on active work
6. SIMOPS: hot work alongside other open permits on the same unit
7. Live readings beyond their alarm limits (from the historian)
"""
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Optional

from sqlmodel import Session, col, select

from app.models import Override, Permit, Unit, User
from app.services import gas as gasmod
from app.services import historian
from app.services.units import aware
from app.timeutil import now

DONE = ("closed", "cancelled")
WORK_OPEN = ("issued", "active", "suspended")
OVERRIDE_SYSTEMS = ("Trip bypass", "Alarm inhibit", "Fire and gas inhibit", "ESD bypass",
                    "Interlock override", "Protection relay blocked", "Other")
MAX_OVERRIDE_HOURS = 72
RANK = {"red": 0, "amber": 1, "info": 2}


@dataclass
class Item:
    level: str                       # red, amber, info
    category: str
    unit_key: str
    text: str
    since: Optional[object] = None
    permit_id: Optional[int] = None
    override_id: Optional[int] = None
    unit_id: Optional[int] = None
    plant_id: Optional[int] = None


# ---------------------------------------------------------------- overrides

def override_state(o: Override) -> str:
    if o.removed_at:
        return "removed"
    if not o.approved_at:
        return "requested"
    return "overdue" if aware(o.expires_at) < now() else "active"


def request_override(session, user: User, unit: Unit, system: str, tag: str, reason: str,
                     hours: float, permit_id=None) -> list:
    problems = []
    if system not in OVERRIDE_SYSTEMS:
        problems.append("Choose which safety system is being overridden.")
    if len(reason.strip()) < 10:
        problems.append("Give the reason (at least 10 characters).")
    if not (0.5 <= hours <= MAX_OVERRIDE_HOURS):
        problems.append(f"Duration must be between 0.5 and {MAX_OVERRIDE_HOURS} hours.")
    if problems:
        return problems
    session.add(Override(unit_id=unit.id, plant_id=unit.plant_id, permit_id=permit_id, system=system,
                         tag=tag.strip()[:80], reason=reason.strip()[:300], requested_by=user.id,
                         requested_at=now().replace(microsecond=0),
                         expires_at=now().replace(microsecond=0) + timedelta(hours=hours)))
    return []


def approve_override(session, user: User, o: Override) -> list:
    if override_state(o) != "requested":
        return ["Only a requested override can be approved."]
    if o.requested_by == user.id:
        return ["The person who requested an override cannot approve it. A second person must."]
    o.approved_by, o.approved_at = user.id, now().replace(microsecond=0)
    session.add(o)
    return []


def remove_override(session, user: User, o: Override) -> list:
    if o.removed_at:
        return ["Already removed."]
    o.removed_by, o.removed_at = user.id, now().replace(microsecond=0)
    session.add(o)
    return []


# ---------------------------------------------------------------- the board

def board(session: Session, plant_id=None, unit_id=None, with_process=True) -> list:
    items = []
    units = session.exec(select(Unit)).all()
    if plant_id:
        units = [u for u in units if u.plant_id == plant_id]
    if unit_id:
        units = [u for u in units if u.id == unit_id]
    unit_ids = {u.id for u in units}
    by_id = {u.id: u for u in units}

    # 1. overrides
    for o in session.exec(select(Override).where(col(Override.removed_at).is_(None))).all():
        if o.unit_id not in unit_ids:
            continue
        st = override_state(o)
        what = f"{o.system}{' on ' + o.tag if o.tag else ''}: {o.reason}"
        if st == "overdue":
            items.append(Item("red", "Override overdue", o.unit.key, what + " (past its expiry, still in place)",
                              o.approved_at, o.permit_id, o.id, o.unit_id, o.plant_id))
        elif st == "active":
            items.append(Item("amber", "Override active", o.unit.key, what, o.approved_at, o.permit_id, o.id,
                              o.unit_id, o.plant_id))
        else:
            items.append(Item("info", "Override awaiting approval", o.unit.key, what, o.requested_at,
                              o.permit_id, o.id, o.unit_id, o.plant_id))

    permits = session.exec(select(Permit).where(col(Permit.status).not_in(DONE))).all()
    permits = [p for p in permits if p.unit_id in unit_ids]
    for p in permits:
        u = by_id[p.unit_id]
        # 2. CO2 inhibited
        if p.co2_inhibited:
            items.append(Item("amber", "Fire protection inhibited", u.key,
                              f"CO2 system inhibited for permit {p.code}", p.opened_at, p.id, None, u.id, u.plant_id))
        # 3. running while it should be down
        if p.status in WORK_OPEN and p.needs_unit_down and u.mode == "Running":
            items.append(Item("red", "Unit not down", u.key,
                              f"{u.key} is Running while permit {p.code} needs it down", u.mode_since, p.id, None,
                              u.id, u.plant_id))
        # 4. trip with live work
        if p.status == "active" and u.mode == "Trip":
            items.append(Item("red", "Trip with work live", u.key,
                              f"{u.key} tripped while permit {p.code} is active. Check people are safe.",
                              u.mode_since, p.id, None, u.id, u.plant_id))
        # 5. gas retest overdue
        if p.status == "active" and p.gas_test_required:
            t = gasmod.latest_test(p)
            if t is None or not t.passed or now() > aware(gasmod.valid_until(t)):
                items.append(Item("red", "Gas retest overdue", u.key,
                                  f"Permit {p.code}: no valid gas test. Work should be suspended.",
                                  gasmod.valid_until(t) if t else p.opened_at, p.id, None, u.id, u.plant_id))
    # 6. SIMOPS
    for u in units:
        here = [p for p in permits if p.unit_id == u.id and p.status in WORK_OPEN]
        hot = [p for p in here if p.ptype and p.ptype.hot_work]
        if hot and len(here) > 1:
            items.append(Item("amber", "Simultaneous operations", u.key,
                              f"Hot work ({', '.join(p.code for p in hot)}) with {len(here) - len(hot)} other open "
                              f"permit(s) on {u.key}", None, hot[0].id, None, u.id, u.plant_id))
    # 7. live readings
    if with_process:
        for u in units:
            snap = historian.snapshot(u)
            for tag in historian.LIVE_TAGS:
                lv = historian.level(tag, snap[tag])
                if lv == "ok" or (tag == "FG_P" and u.mode == "Outage"):
                    continue
                label, unit_txt, hi, hh, lo = historian.TAGS[tag]
                limit = {"high": hi, "highhigh": hh, "low": lo}[lv]
                word = {"high": "above high alarm", "highhigh": "above HIGH-HIGH alarm", "low": "below low alarm"}[lv]
                items.append(Item("red" if lv == "highhigh" else "amber", "Process alarm", u.key,
                                  f"{label} {snap[tag]:.{2 if tag == 'VIB_BRG1' else 1}f} {unit_txt}, {word} ({limit:g})", None, None, None,
                                  u.id, u.plant_id))
    items.sort(key=lambda i: (RANK[i.level], i.unit_key))
    return items


def health(items: list) -> dict:
    """Worst level per unit id: red, amber or ok."""
    out = {}
    for i in items:
        if i.level == "info":
            continue
        cur = out.get(i.unit_id, "ok")
        if cur == "ok" or RANK[i.level] < RANK[cur]:
            out[i.unit_id] = i.level
    return out
