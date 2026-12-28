from fastapi import APIRouter, Depends, Form, HTTPException, Request
from sqlmodel import Session, select

from app.auth import can_edit, can_view
from app.db import get_session
from app.models import Equipment, GasTest, Isolation, Permit, Plant, User
from app.services import emissions as em
from app.services import gas
from app.services.audit import append_event, verify_chain
from app.services.codes import next_code
from app.services.permits import (
    DEPARTMENTS, STATUSES, active_types, all_equipment, apply_rules,
    equipment_history, filter_permits, permit_stats, read_form, validate_permit,
)
from app.services.workflow import UNIT_DOWN_MODES, available_actions, perform, warnings
from app.templating import templates
from app.timeutil import now

router = APIRouter(prefix="/permits", tags=["permits"])

EDITABLE = ("raised", "isolated")             # details are frozen once a permit is issued
ISOLATION_EDIT = ("raised", "isolated")       # points are added, applied and verified before issue
ISOLATION_REMOVE = ("raised", "isolated", "handback", "cancelled")   # never while work is live
GAS_TEST_OPEN = ("raised", "isolated", "issued", "active", "suspended")
UNIT_MODES = ("Running", "Standby", "Outage", "Trip", "Not reported")


def is_htmx_swap(request: Request) -> bool:
    return bool(request.headers.get("HX-Request")) and not request.headers.get("HX-History-Restore-Request")


def all_plants(session: Session):
    return session.exec(select(Plant).order_by(Plant.name)).all()


def get_permit(session: Session, permit_id: int) -> Permit:
    permit = session.get(Permit, permit_id)
    if permit is None:
        raise HTTPException(status_code=404, detail="Permit not found")
    return permit


def get_isolation(session: Session, permit: Permit, iso_id: int) -> Isolation:
    iso = session.get(Isolation, iso_id)
    if iso is None or iso.permit_id != permit.id:
        raise HTTPException(status_code=404, detail="Isolation not found")
    return iso


def form_drawer(request, session, values, errors=None, permit=None):
    return templates.TemplateResponse(request, "permits/_form.html", {
        "plants": all_plants(session), "types": active_types(session),
        "equipment": all_equipment(session), "departments": DEPARTMENTS, "statuses": STATUSES,
        "v": values, "errors": errors or {}, "permit": permit,
    })


def detail_drawer(request, session, permit, user, notice=None):
    session.refresh(permit)
    plant_equipment = [e for e in all_equipment(session) if e.plant_id == permit.plant_id]
    return templates.TemplateResponse(request, "permits/_detail.html", {
        "p": permit, "history": equipment_history(session, permit),
        "actions": available_actions(session, permit, user) if user.role in ("admin", "lead") else [],
        "warnings": warnings(session, permit),
        "chain": verify_chain(permit.events),
        "gas_latest": gas.latest_test(permit), "gas_valid_until": gas.valid_until,
        "limits": gas, "now": now(),
        "editable": permit.status in EDITABLE,
        "iso_edit": permit.status in ISOLATION_EDIT,
        "iso_remove": permit.status in ISOLATION_REMOVE,
        "gas_open": permit.status in GAS_TEST_OPEN,
        "unit_modes": UNIT_MODES, "unit_down_modes": UNIT_DOWN_MODES,
        "plant_equipment": plant_equipment, "notice": notice,
        "em": em, "em_open": permit.status in ("issued", "active", "suspended", "handback", "closed"),
    })


def changed(response):
    response.headers["HX-Trigger"] = "permitsChanged"
    return response


# ---------- register ----------

@router.get("")
def permit_list(request: Request, plant: str = "", status: str = "", q: str = "", open: str = "",
                user: User = Depends(can_view), session: Session = Depends(get_session)):
    ctx = {"permits": filter_permits(session, plant, status, q), "plant": plant, "status": status, "q": q}
    if is_htmx_swap(request):
        return templates.TemplateResponse(request, "permits/_rows.html", ctx)
    ctx.update(open_id=int(open) if open.isdigit() else None)     # /permits?open=12 opens that drawer
    ctx.update(title="Permits | FIPL Dashboard", plants=all_plants(session),
               statuses=STATUSES, stats=permit_stats(session))
    return templates.TemplateResponse(request, "permits/index.html", ctx)


@router.get("/tiles")
def tiles(request: Request, user: User = Depends(can_view), session: Session = Depends(get_session)):
    return templates.TemplateResponse(request, "permits/_tiles.html", {"stats": permit_stats(session)})


@router.get("/new")
def new_permit(request: Request, user: User = Depends(can_edit), session: Session = Depends(get_session)):
    return form_drawer(request, session, {"opened_at": now().replace(second=0, microsecond=0)})


@router.post("")
async def create_permit(request: Request, user: User = Depends(can_edit), session: Session = Depends(get_session)):
    data = read_form(await request.form())
    errors = validate_permit(session, data)
    if errors:
        return form_drawer(request, session, data, errors)

    data = apply_rules(session, data)
    data.pop("status", None)
    plant = session.get(Plant, data["plant_id"])
    permit = Permit(**data, code=next_code(session, plant.code, data["type"]), created_by=user.id)
    session.add(permit)
    session.flush()
    append_event(session, permit.id, user.id, permit.status, "raise", "Permit raised")
    session.commit()
    return changed(detail_drawer(request, session, permit, user))


@router.get("/{permit_id}")
def permit_detail(permit_id: int, request: Request, user: User = Depends(can_view),
                  session: Session = Depends(get_session)):
    return detail_drawer(request, session, get_permit(session, permit_id), user)


@router.get("/{permit_id}/edit")
def edit_permit(permit_id: int, request: Request, user: User = Depends(can_edit),
                session: Session = Depends(get_session)):
    permit = get_permit(session, permit_id)
    if permit.status not in EDITABLE:
        return detail_drawer(request, session, permit, user,
                             ("bad", "Details are frozen once a permit is issued. Use the remark on an action instead."))
    return form_drawer(request, session, permit.model_dump(), permit=permit)


@router.post("/{permit_id}")
async def update_permit(permit_id: int, request: Request, user: User = Depends(can_edit),
                        session: Session = Depends(get_session)):
    permit = get_permit(session, permit_id)
    if permit.status not in EDITABLE:
        return detail_drawer(request, session, permit, user,
                             ("bad", "Details are frozen once a permit is issued."))
    data = read_form(await request.form())
    data["plant_id"], data["type"] = permit.plant_id, permit.type
    errors = validate_permit(session, data)
    if errors:
        return form_drawer(request, session, data, errors, permit)
    data = apply_rules(session, data)
    data.pop("status", None)                  # status only changes through the sign-off chain
    for key, value in data.items():
        setattr(permit, key, value)
    session.add(permit)
    append_event(session, permit.id, user.id, permit.status, "edit", "Details edited")
    session.commit()
    return changed(detail_drawer(request, session, permit, user, ("ok", "Details saved.")))


# ---------- sign-off chain ----------

@router.post("/{permit_id}/action/{key}")
def do_action(permit_id: int, key: str, request: Request, remark: str = Form(""),
              user: User = Depends(can_edit), session: Session = Depends(get_session)):
    permit = get_permit(session, permit_id)
    refused = perform(session, permit, user, key, remark)
    if refused:
        session.rollback()
        return detail_drawer(request, session, permit, user, ("bad", "Not done. " + "; ".join(refused)))
    session.commit()
    return changed(detail_drawer(request, session, permit, user, ("ok", f"Done: {key}.")))


# ---------- isolations (LOTO) ----------

@router.post("/{permit_id}/isolations")
def add_isolation(permit_id: int, request: Request, point: str = Form(""), lock_no: str = Form(""),
                  equipment_id: str = Form(""), user: User = Depends(can_edit),
                  session: Session = Depends(get_session)):
    permit = get_permit(session, permit_id)
    point, lock_no = point.strip(), lock_no.strip()
    eq = session.get(Equipment, int(equipment_id)) if equipment_id.isdigit() else None
    problem = None
    if permit.status not in ISOLATION_EDIT:
        problem = "Isolation points can only be added before the permit is issued."
    elif eq is not None and eq.plant_id != permit.plant_id:
        problem = "That equipment is at a different plant."
    elif len(point) < 3 and eq is None:
        problem = "Describe the isolation point or pick the equipment."
    elif not lock_no:
        problem = "Enter the lock number."
    if problem:
        return detail_drawer(request, session, permit, user, ("bad", problem))
    if not point:
        point = f"{eq.tag} ({eq.description.replace(' (sample)', '')})"
    session.add(Isolation(permit_id=permit.id, equipment_id=eq.id if eq else None, point=point, lock_no=lock_no))
    append_event(session, permit.id, user.id, permit.status, "isolation added", f"{point}, lock {lock_no}")
    session.commit()
    return changed(detail_drawer(request, session, permit, user))


@router.post("/{permit_id}/isolations/{iso_id}/{step}")
def isolation_step(permit_id: int, iso_id: int, step: str, request: Request,
                   user: User = Depends(can_edit), session: Session = Depends(get_session)):
    permit = get_permit(session, permit_id)
    iso = get_isolation(session, permit, iso_id)
    problem = None
    if step == "apply":
        if permit.status not in ISOLATION_EDIT:
            problem = "Isolations are applied before the permit is issued."
        elif iso.applied_at:
            problem = "Already applied."
        else:
            iso.applied_by, iso.applied_at = user.id, now()
    elif step == "verify":
        if permit.status not in ISOLATION_EDIT:
            problem = "Isolations are verified before the permit is issued."
        elif not iso.applied_at:
            problem = "Apply the isolation before verifying it."
        elif iso.verified_at:
            problem = "Already verified."
        elif iso.applied_by == user.id:
            problem = "The person who applied an isolation cannot verify it. A second person must check it."
        else:
            iso.verified_by, iso.verified_at = user.id, now()
    elif step == "remove":
        if permit.status not in ISOLATION_REMOVE:
            problem = "Isolations cannot be removed while the permit is issued or work is in progress. Hand back first."
        elif not iso.applied_at:
            problem = "This point was never applied."
        elif iso.removed_at:
            problem = "Already removed."
        else:
            iso.removed_by, iso.removed_at = user.id, now()
    else:
        raise HTTPException(404)
    if problem:
        return detail_drawer(request, session, permit, user, ("bad", problem))
    session.add(iso)
    append_event(session, permit.id, user.id, permit.status, f"isolation {step}", f"{iso.point}, lock {iso.lock_no}")
    session.commit()
    return changed(detail_drawer(request, session, permit, user))


# ---------- gas tests ----------

def _num(value: str):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


@router.post("/{permit_id}/gas-tests")
def add_gas_test(permit_id: int, request: Request, o2: str = Form(""), lel: str = Form(""),
                 h2s: str = Form(""), co: str = Form(""), test_point: str = Form(""),
                 instrument: str = Form(""), user: User = Depends(can_edit),
                 session: Session = Depends(get_session)):
    permit = get_permit(session, permit_id)
    values = {"O2": _num(o2), "LEL": _num(lel), "H2S": _num(h2s), "CO": _num(co)}
    missing = [k for k, v in values.items() if v is None or v < 0]
    if permit.status not in GAS_TEST_OPEN:
        return detail_drawer(request, session, permit, user, ("bad", "Gas tests are not recorded on a permit in this state."))
    if missing:
        return detail_drawer(request, session, permit, user, ("bad", "Enter all four readings: " + ", ".join(missing)))
    if values["O2"] > 100 or values["LEL"] > 100:
        return detail_drawer(request, session, permit, user, ("bad", "O2 and LEL are percentages (0 to 100)."))

    hot = bool(permit.ptype and permit.ptype.hot_work)
    issues = gas.problems(values["O2"], values["LEL"], values["H2S"], values["CO"], hot)
    session.add(GasTest(permit_id=permit.id, user_id=user.id, at=now().replace(microsecond=0),
                        o2=values["O2"], lel=values["LEL"], h2s=values["H2S"], co=values["CO"],
                        test_point=test_point.strip(), instrument=instrument.strip(), passed=not issues))
    reading = f"O2 {values['O2']:g}%, LEL {values['LEL']:g}%, H2S {values['H2S']:g} ppm, CO {values['CO']:g} ppm"
    append_event(session, permit.id, user.id, permit.status, "gas test",
                 ("Passed: " if not issues else "FAILED: ") + reading + ("" if not issues else ". " + "; ".join(issues)))

    notice = ("ok", "Gas test passed.")
    if issues:
        notice = ("bad", "Gas test FAILED: " + "; ".join(issues) + ".")
        if permit.status == "active":
            # A failed test during work stops the work. The system does this, not a person's memory.
            permit.status = "suspended"
            session.add(permit)
            append_event(session, permit.id, user.id, "suspended", "suspend", "Automatic: gas test failed")
            notice = ("bad", "Gas test FAILED: " + "; ".join(issues) + ". Work has been suspended automatically.")
    session.commit()
    return changed(detail_drawer(request, session, permit, user, notice))


# ---------- unit mode (full plant status page comes in Phase 6) ----------

@router.post("/{permit_id}/unit-mode")
def set_unit_mode(permit_id: int, request: Request, mode: str = Form(""),
                  user: User = Depends(can_edit), session: Session = Depends(get_session)):
    permit = get_permit(session, permit_id)
    if permit.unit is None or mode not in UNIT_MODES:
        return detail_drawer(request, session, permit, user, ("bad", "Choose a unit mode."))
    old = permit.unit.mode
    from app.services.units import set_mode
    set_mode(session, permit.unit, mode, user, f"Set from permit {permit.code}")   # counts starts and fired hours
    append_event(session, permit.id, user.id, permit.status, "unit mode", f"{permit.unit.key}: {old} to {mode}")
    session.commit()
    return changed(detail_drawer(request, session, permit, user))
