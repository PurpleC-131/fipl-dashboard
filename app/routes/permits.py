from fastapi import APIRouter, Depends, HTTPException, Request
from sqlmodel import Session, select

from app.auth import can_edit, can_view
from app.db import get_session
from app.models import Permit, PermitEvent, Plant, User
from app.services.codes import next_code
from app.services.permits import (
    DEPARTMENTS, DONE, STATUSES, active_types, all_equipment, apply_rules,
    equipment_history, filter_permits, permit_stats, read_form, validate_permit,
)
from app.templating import templates
from app.timeutil import now

router = APIRouter(prefix="/permits", tags=["permits"])


def is_htmx_swap(request: Request) -> bool:
    """True for HTMX partial requests; False for normal visits and back-button restores."""
    return bool(request.headers.get("HX-Request")) and not request.headers.get("HX-History-Restore-Request")


def all_plants(session: Session):
    return session.exec(select(Plant).order_by(Plant.name)).all()


def get_permit(session: Session, permit_id: int) -> Permit:
    permit = session.get(Permit, permit_id)
    if permit is None:
        raise HTTPException(status_code=404, detail="Permit not found")
    return permit


def form_drawer(request, session, values, errors=None, permit=None):
    return templates.TemplateResponse(request, "permits/_form.html", {
        "plants": all_plants(session), "types": active_types(session),
        "equipment": all_equipment(session), "departments": DEPARTMENTS, "statuses": STATUSES,
        "v": values, "errors": errors or {}, "permit": permit,
    })


def detail_drawer(request, session, permit):
    return templates.TemplateResponse(request, "permits/_detail.html", {
        "p": permit, "history": equipment_history(session, permit),
    })


def announce_change(response):
    """Tells the page 'permits changed' so the table and tiles refresh themselves."""
    response.headers["HX-Trigger"] = "permitsChanged"
    return response


@router.get("")
def permit_list(request: Request, plant: str = "", status: str = "", q: str = "",
                user: User = Depends(can_view), session: Session = Depends(get_session)):
    ctx = {"permits": filter_permits(session, plant, status, q), "plant": plant, "status": status, "q": q}
    if is_htmx_swap(request):
        return templates.TemplateResponse(request, "permits/_rows.html", ctx)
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
    session.add(PermitEvent(permit_id=permit.id, user_id=user.id, status=permit.status, sign="raise",
                            remark="Permit raised"))
    session.commit()
    session.refresh(permit)
    return announce_change(detail_drawer(request, session, permit))


@router.get("/{permit_id}")
def permit_detail(permit_id: int, request: Request, user: User = Depends(can_view),
                  session: Session = Depends(get_session)):
    return detail_drawer(request, session, get_permit(session, permit_id))


@router.get("/{permit_id}/edit")
def edit_permit(permit_id: int, request: Request, user: User = Depends(can_edit),
                session: Session = Depends(get_session)):
    permit = get_permit(session, permit_id)
    return form_drawer(request, session, permit.model_dump(), permit=permit)


@router.post("/{permit_id}")
async def update_permit(permit_id: int, request: Request, user: User = Depends(can_edit),
                        session: Session = Depends(get_session)):
    permit = get_permit(session, permit_id)
    data = read_form(await request.form())
    data["plant_id"], data["type"] = permit.plant_id, permit.type
    errors = validate_permit(session, data)
    if errors:
        return form_drawer(request, session, data, errors, permit)

    data = apply_rules(session, data)
    new_status = data.pop("status") or permit.status
    for key, value in data.items():
        setattr(permit, key, value)
    session.add(PermitEvent(permit_id=permit.id, user_id=user.id, status=permit.status, sign="edit",
                            remark="Details edited"))

    if new_status != permit.status:
        permit.status = new_status
        permit.closed_at = now() if new_status in DONE else None
        session.add(PermitEvent(permit_id=permit.id, user_id=user.id, status=new_status, sign=new_status,
                                remark="Status set manually"))

    session.add(permit)
    session.commit()
    session.refresh(permit)
    return announce_change(detail_drawer(request, session, permit))
