"""The permit sign-off chain and its safety gates.

raised -> (isolated) -> issued -> active <-> suspended -> handback -> closed
                                   cancel is possible before work starts.

Each action has gates (checks). The server refuses an action unless every gate passes,
whatever the browser shows. The same checks drive the gate panel on screen, so what
people see is exactly what the server enforces.
"""
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Optional

from sqlmodel import Session, col, select

from app.models import Isolation, Permit, PermitEvent, User
from app.services.audit import append_event
from app.services.authz import is_authorised
from app.services.gas import VALID_HOURS, latest_test, valid_until
from app.timeutil import now, to_plant

DONE = ("closed", "cancelled")
WORK_OPEN = ("issued", "active", "suspended")
UNIT_DOWN_MODES = ("Outage", "Standby")
REVALIDATE_WINDOW_HOURS = 12

ACTIONS = {
    #  key          label                    from statuses                      to           remark  style
    "isolate":    ("Confirm isolation",     ("raised",),                       "isolated",  False, "primary"),
    "issue":      ("Issue permit",          ("raised", "isolated"),            "issued",    False, "primary"),
    "accept":     ("Accept and start work", ("issued",),                       "active",    False, "primary"),
    "resume":     ("Resume work",           ("suspended",),                    "active",    False, "primary"),
    "handback":   ("Hand back",             ("active", "suspended"),           "handback",  False, "primary"),
    "close":      ("Close permit",          ("handback",),                     "closed",    False, "primary"),
    "suspend":    ("Suspend work",          ("active",),                       "suspended", True,  "ghost"),
    "revalidate": ("Revalidate",            ("issued", "active", "suspended"), None,        True,  "ghost"),
    "cancel":     ("Cancel permit",         ("raised", "isolated", "issued"),  "cancelled", True,  "danger"),
}


@dataclass
class Check:
    label: str
    ok: bool
    detail: str = ""


@dataclass
class Action:
    key: str
    label: str
    needs_remark: bool
    style: str
    checks: list = field(default_factory=list)

    @property
    def allowed(self) -> bool:
        return all(c.ok for c in self.checks)


def _hm(dt) -> str:
    return to_plant(dt).strftime("%d %b %H:%M") if dt else "-"


def issuer_of_record(permit: Permit) -> Optional[PermitEvent]:
    issued = [e for e in permit.events if e.sign == "issue"]
    return max(issued, key=lambda e: e.id) if issued else None


# ---------- individual gates ----------

def _authorised(session, user: User, permit: Permit, capability: str) -> Check:
    label = permit.ptype.label.lower() if permit.ptype else permit.type
    ok = is_authorised(session, user, permit.type, capability, permit.plant_id)
    who = "Issuer" if capability == "issue" else "Acceptor"
    return Check(f"{who} authorised for {label} at {permit.plant.name}", ok,
                 f"{user.full_name} holds a live authorisation" if ok
                 else f"{user.full_name} has no live {capability} authorisation. An admin adds it on the People page")


def _isolation_checks(permit: Permit) -> list:
    isos = permit.isolations
    if not isos:
        return [Check("Isolation points listed", False, "Add the isolation points below")]
    unapplied = [i.point for i in isos if not i.applied_at]
    unverified = [i.point for i in isos if not i.verified_at]
    removed = [i.point for i in isos if i.removed_at]
    return [
        Check(f"All {len(isos)} isolation point(s) applied and locked", not unapplied, ", ".join(unapplied)),
        Check("Each one verified by a second person", not unverified, ", ".join(unverified)),
        Check("None removed", not removed, ", ".join(removed)),
    ]


def _gas_check(permit: Permit) -> Check:
    label = f"Passing gas test in the last {VALID_HOURS} h"
    test = latest_test(permit)
    if test is None:
        return Check(label, False, "No gas test recorded")
    if not test.passed:
        return Check(label, False, f"Last test at {_hm(test.at)} failed")
    if now() > valid_until(test):
        return Check(label, False, f"Last pass at {_hm(test.at)} has expired")
    return Check(label, True, f"Passed at {_hm(test.at)}, valid to {_hm(valid_until(test))}")


def _unit_check(permit: Permit) -> Check:
    if permit.unit is None:
        return Check("Unit is down", False, "Permit needs the unit down but no unit is selected")
    mode = permit.unit.mode
    return Check(f"{permit.unit.key} is in Outage or Standby", mode in UNIT_DOWN_MODES, f"Now: {mode}")


def _validity_check(permit: Permit) -> Check:
    ok = permit.valid_until is None or permit.valid_until > now()
    return Check("Permit is within its validity", ok, "" if ok else f"Expired {_hm(permit.valid_until)}")


def checks_for(key: str, session: Session, permit: Permit, user: User) -> list:
    needs_isolation = bool(permit.isolations) or (permit.ptype and permit.ptype.isolation_required)
    if key == "isolate":
        return _isolation_checks(permit)
    if key == "issue":
        checks = [_authorised(session, user, permit, "issue")]
        if needs_isolation:
            checks += _isolation_checks(permit)
        if permit.gas_test_required:
            checks.append(_gas_check(permit))
        if permit.needs_unit_down:
            checks.append(_unit_check(permit))
        checks.append(_validity_check(permit))
        return checks
    if key == "accept":
        issuer = issuer_of_record(permit)
        different = issuer is None or issuer.user_id != user.id
        name = issuer.user.full_name if issuer and issuer.user else "the issuer"
        checks = [_authorised(session, user, permit, "accept"),
                  Check("Acceptor is a different person from the issuer", different,
                        "" if different else f"{name} issued this permit")]
        if permit.gas_test_required:
            checks.append(_gas_check(permit))
        checks.append(_validity_check(permit))
        return checks
    if key == "resume":
        checks = []
        if permit.gas_test_required:
            checks.append(_gas_check(permit))
        if permit.needs_unit_down:
            checks.append(_unit_check(permit))
        checks.append(_validity_check(permit))
        return checks
    if key == "close":
        still_on = [i.point for i in permit.isolations if i.applied_at and not i.removed_at]
        checks = [_authorised(session, user, permit, "issue"),
                  Check("All isolations removed and locks returned", not still_on, ", ".join(still_on))]
        if permit.releases_gas:
            ok = bool(permit.emissions)
            checks.append(Check("Gas released by this work is recorded in the emissions ledger", ok,
                                "" if ok else "Record the volume below, or declare that no release occurred"))
        return checks
    if key == "revalidate":
        window = permit.valid_until is None or permit.valid_until - now() <= timedelta(hours=REVALIDATE_WINDOW_HOURS)
        return [_authorised(session, user, permit, "issue"),
                Check(f"Within {REVALIDATE_WINDOW_HOURS} h of expiry", window,
                      "" if window else f"Valid until {_hm(permit.valid_until)}")]
    return []   # suspend, handback, cancel: anyone with edit rights; a remark is required where marked


def available_actions(session: Session, permit: Permit, user: User) -> list:
    out = []
    needs_isolation = bool(permit.isolations) or (permit.ptype and permit.ptype.isolation_required)
    for key, (label, frm, _to, remark, style) in ACTIONS.items():
        if key == "isolate" and not needs_isolation:
            continue          # nothing to isolate: go straight to issue
        if permit.status in frm:
            out.append(Action(key, label, remark, style, checks_for(key, session, permit, user)))
    return out


def warnings(session: Session, permit: Permit) -> list:
    """Things people must know about that do not block the next step on their own."""
    out = []
    if permit.status in DONE:
        return out
    if permit.unit_id:
        others = session.exec(
            select(Permit).where(Permit.unit_id == permit.unit_id, Permit.id != permit.id,
                                 col(Permit.status).in_(WORK_OPEN))
        ).all()
        hot_here = permit.ptype and permit.ptype.hot_work
        hot_others = [o for o in others if o.ptype and o.ptype.hot_work]
        if hot_here and others:
            out.append(("warn", f"SIMOPS: hot work with {len(others)} other open permit(s) on {permit.unit.key}: "
                                + ", ".join(o.code for o in others)))
        elif hot_others:
            out.append(("warn", f"SIMOPS: hot work permit {', '.join(o.code for o in hot_others)} "
                                f"is open on {permit.unit.key}"))
    for iso in permit.isolations:
        if iso.removed_at or not iso.lock_no:
            continue
        clash = session.exec(
            select(Isolation).join(Permit, Isolation.permit_id == Permit.id)
            .where(Isolation.lock_no == iso.lock_no, Isolation.id != iso.id,
                   col(Isolation.removed_at).is_(None), col(Permit.status).not_in(DONE))
        ).first()
        if clash:
            out.append(("warn", f"Lock {iso.lock_no} is also listed on permit {clash.permit.code}"))
    if permit.status in WORK_OPEN and permit.needs_unit_down and permit.unit and permit.unit.mode == "Running":
        out.append(("bad", f"{permit.unit.key} is Running while this permit needs it down"))
    if permit.status == "active" and permit.gas_test_required and not _gas_check(permit).ok:
        out.append(("bad", "Gas retest overdue: suspend work until a passing test is recorded"))
    if permit.co2_inhibited:
        out.append(("warn", "CO2 fire protection is inhibited: restore it before hand back"))
    return out


def perform(session: Session, permit: Permit, user: User, key: str, remark: str = "") -> list:
    """Carries out an action. Returns a list of reasons it was refused (empty list = done)."""
    if key not in ACTIONS:
        return ["Unknown action."]
    label, frm, to, needs_remark, _style = ACTIONS[key]
    if permit.status not in frm:
        return [f"Cannot {label.lower()} a permit that is {permit.status}."]
    failed = [f"{c.label}: {c.detail}" if c.detail else c.label
              for c in checks_for(key, session, permit, user) if not c.ok]
    remark = (remark or "").strip()
    if needs_remark and len(remark) < 5:
        failed.append("Give a reason in the remark")
    if failed:
        return failed

    if key == "revalidate":
        hours = permit.ptype.validity_hours if permit.ptype else 12
        permit.valid_until = now().replace(second=0, microsecond=0) + timedelta(hours=hours)
        remark = f"{remark} (new expiry {_hm(permit.valid_until)})"
    else:
        permit.status = to
        if to in DONE:
            permit.closed_at = now()
    if key == "issue":
        permit.issuer = user.full_name
    if key == "accept" and not permit.holder:
        permit.holder = user.full_name

    session.add(permit)
    append_event(session, permit.id, user.id, permit.status, key, remark)
    return []
