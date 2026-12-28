"""Emissions ledger: record releases against permits, see totals, export for reporting."""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from sqlmodel import Session, select

from app.auth import can_edit, can_view
from app.db import get_session
from app.models import EmissionEvent, Equipment, Plant, User
from app.routes.permits import changed, detail_drawer, get_permit
from app.services import emissions as em
from app.services.audit import append_event
from app.templating import templates
from app.timeutil import from_form, now

router = APIRouter(tags=["emissions"])

RECORDABLE = ("issued", "active", "suspended", "handback", "closed")


@router.get("/emissions")
def ledger(request: Request, plant: str = "", user: User = Depends(can_view),
           session: Session = Depends(get_session)):
    plants = session.exec(select(Plant).order_by(Plant.name)).all()
    pid = int(plant) if plant.isdigit() else None
    current = session.get(Plant, pid) if pid else None
    if current is None:
        plant, pid = "", None
    return templates.TemplateResponse(request, "emissions/index.html", {
        "title": "Emissions | FIPL Dashboard", "s": em.summary(session, pid), "plants": plants,
        "plant": plant, "current": current, "awaiting": em.awaiting(session, pid), "sources": em.SOURCES,
        "disposals": em.DISPOSALS, "methods": em.METHODS, "gwp": em.GWP_CH4,
    })


@router.get("/emissions/export.csv")
def export(plant: str = "", start: str = "", end: str = "", user: User = Depends(can_view),
           session: Session = Depends(get_session)):
    pid = int(plant) if plant.isdigit() else None
    rows = em.summary(session, pid)["rows"]
    if start:
        rows = [r for r in rows if em.month_key(r.released_at) >= start[:7]]
    if end:
        rows = [r for r in rows if em.month_key(r.released_at) <= end[:7]]
    name = f"fipl-emissions-{now().strftime('%Y%m%d')}.csv"
    return Response(em.to_csv(sorted(rows, key=lambda r: r.released_at)), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.post("/permits/{permit_id}/emissions/preview")
async def preview(permit_id: int, request: Request, user: User = Depends(can_edit)):
    values, problems = em.compute(await request.form())
    return templates.TemplateResponse(request, "emissions/_preview.html",
                                      {"v": values, "problems": problems})


@router.post("/permits/{permit_id}/emissions")
async def record(permit_id: int, request: Request, user: User = Depends(can_edit),
                 session: Session = Depends(get_session)):
    permit = get_permit(session, permit_id)
    form = await request.form()
    if permit.status not in RECORDABLE:
        return detail_drawer(request, session, permit, user,
                             ("bad", "Releases are recorded once the permit is issued and work has started."))
    values, problems = em.compute(form)
    released = from_form(form.get("released_at", "")) or now()
    if released > now():
        problems.append("The release time cannot be in the future.")
    eq_id = form.get("equipment_id", "")
    eq = session.get(Equipment, int(eq_id)) if eq_id.isdigit() else permit.equipment
    if eq is not None and eq.plant_id != permit.plant_id:
        problems.append("That equipment is at a different plant.")
    if problems:
        return detail_drawer(request, session, permit, user, ("bad", "Not recorded. " + " ".join(problems)))

    e = EmissionEvent(permit_id=permit.id, plant_id=permit.plant_id, unit_id=permit.unit_id,
                      equipment_id=eq.id if eq else None, released_at=released.replace(microsecond=0),
                      evidence=(form.get("evidence") or "").strip()[:300], recorded_by=user.id, **values)
    session.add(e)
    session.flush()
    if e.source == "none":
        text = "Declared no gas release"
    else:
        text = (f"{em.SOURCES[e.source]}, {e.disposal}: {e.volume_sm3:.1f} Sm3, {e.ch4_kg:.1f} kg CH4, "
                f"{e.co2e_kg:.0f} kg CO2e ({e.method})")
    append_event(session, permit.id, user.id, permit.status, "emission recorded", text)   # sealed in the chain
    session.commit()
    return changed(detail_drawer(request, session, permit, user, ("ok", "Recorded in the emissions ledger.")))
