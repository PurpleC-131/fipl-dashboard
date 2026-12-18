from datetime import date

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlmodel import Session, func, select

from app.auth import ROLE_HELP, ROLES, admin_only
from app.db import get_session
from app.models import Authorisation, Plant, User
from app.services.authz import CAPABILITIES
from app.services.permits import active_types, get_type
from app.templating import flash, templates
from app.timeutil import now

router = APIRouter(prefix="/people", tags=["people"])


def go(url: str = "/people") -> RedirectResponse:
    return RedirectResponse(url, status_code=303)


@router.get("")
def people(request: Request, admin: User = Depends(admin_only), session: Session = Depends(get_session)):
    users = session.exec(select(User)).all()
    pending_first = sorted(users, key=lambda u: (u.role != "pending", u.full_name.lower()))
    return templates.TemplateResponse(request, "people/index.html", {
        "title": "People | FIPL Dashboard",
        "people": pending_first, "roles": ROLES, "role_help": ROLE_HELP,
        "types": active_types(session), "plants": session.exec(select(Plant).order_by(Plant.name)).all(),
        "capabilities": CAPABILITIES, "today": now().date(),
    })


@router.post("/{user_id}/role")
def set_role(user_id: int, request: Request, role: str = Form(...),
             admin: User = Depends(admin_only), session: Session = Depends(get_session)):
    person = session.get(User, user_id)
    if person is None:
        raise HTTPException(404)
    if role not in ROLES:
        flash(request, "Unknown role.", "bad")
        return go()
    if person.role == "admin" and role != "admin":
        admins = session.exec(select(func.count()).select_from(User).where(User.role == "admin")).one()
        if admins <= 1:
            flash(request, "There must always be at least one admin. Make someone else admin first.", "bad")
            return go()
    old = person.role
    person.role = role
    session.add(person)
    session.commit()
    flash(request, f"{person.full_name}: {old} to {role}.")
    return go()


@router.post("/{user_id}/authorise")
def add_authorisation(user_id: int, request: Request,
                      type_code: str = Form(""), capability: str = Form(""),
                      plant_id: str = Form(""), valid_until: str = Form(""),
                      admin: User = Depends(admin_only), session: Session = Depends(get_session)):
    person = session.get(User, user_id)
    if person is None:
        raise HTTPException(404)
    try:
        expiry = date.fromisoformat(valid_until)
    except ValueError:
        expiry = None
    plant = session.get(Plant, int(plant_id)) if plant_id.isdigit() else None
    problem = None
    if get_type(session, type_code) is None:
        problem = "Choose a permit type."
    elif capability not in CAPABILITIES:
        problem = "Choose issue or accept."
    elif plant_id and plant is None:
        problem = "Unknown plant."
    elif expiry is None or expiry <= now().date():
        problem = "The expiry date must be in the future."
    if problem:
        flash(request, f"Authorisation not added: {problem}", "bad")
        return go()

    session.add(Authorisation(user_id=person.id, type_code=type_code, capability=capability,
                              plant_id=plant.id if plant else None, valid_until=expiry,
                              granted_by=admin.id))
    session.commit()
    flash(request, f"{person.full_name} may now {capability} {get_type(session, type_code).label.lower()} "
                   f"permits{' at ' + plant.name if plant else ' at all plants'} until {expiry:%d %b %Y}.")
    return go()


@router.post("/authorisations/{auth_id}/revoke")
def revoke(auth_id: int, request: Request,
           admin: User = Depends(admin_only), session: Session = Depends(get_session)):
    a = session.get(Authorisation, auth_id)
    if a is None:
        raise HTTPException(404)
    a.revoked_at = now()          # kept, not deleted: the record of who was authorised stays auditable
    session.add(a)
    session.commit()
    flash(request, "Authorisation revoked.")
    return go()
