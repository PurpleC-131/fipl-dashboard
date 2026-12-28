"""Live: what is happening across the fleet right now (Phase 6, Sees)."""
from datetime import timedelta

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlmodel import Session, col, select

from app.auth import can_edit, can_view
from app.db import get_session
from app.models import Override, Permit, Plant, Unit, User
from app.services import barriers, historian, units as unitsvc
from app.templating import flash, templates
from app.timeutil import now

router = APIRouter(prefix="/live", tags=["live"])


def fleet(session: Session, plant_id=None):
    plants = session.exec(select(Plant).order_by(Plant.name)).all()
    items = barriers.board(session, plant_id=plant_id)
    worst = barriers.health(items)
    rows = []
    for pl in plants:
        if plant_id and pl.id != plant_id:
            continue
        cards = []
        for u in sorted(pl.units, key=lambda x: x.key):
            snap = historian.snapshot(u)
            cards.append({"u": u, "snap": snap, "levels": {t: historian.level(t, snap[t]) for t in historian.LIVE_TAGS},
                          "health": worst.get(u.id, "ok"), "n_items": sum(1 for i in items if i.unit_id == u.id and i.level != "info"),
                          "insp": unitsvc.inspection(u), "fired": unitsvc.fired_hours(u)})
        mw = sum(c["snap"]["MW"] for c in cards)
        rows.append({"plant": pl, "cards": cards, "mw": mw,
                     "running": sum(1 for c in cards if c["u"].mode == "Running")})
    total_mw = sum(r["mw"] for r in rows)
    installed = sum(r["plant"].installed_mw for r in rows)
    return {"rows": rows, "items": items, "plants": plants, "total_mw": total_mw, "installed": installed,
            "red": sum(1 for i in items if i.level == "red"), "amber": sum(1 for i in items if i.level == "amber"),
            "ambient": historian.ambient(now()), "tags": historian.TAGS, "now": now()}


@router.get("")
def live(request: Request, plant: str = "", user: User = Depends(can_view), session: Session = Depends(get_session)):
    pid = int(plant) if plant.isdigit() else None
    ctx = fleet(session, pid)
    ctx.update(title="Live | FIPL Dashboard", plant=plant if pid else "")
    if request.headers.get("HX-Request") and not request.headers.get("HX-History-Restore-Request"):
        return templates.TemplateResponse(request, "live/_body.html", ctx)     # the 15-second refresh
    return templates.TemplateResponse(request, "live/index.html", ctx)


def get_unit(session, key: str) -> Unit:
    u = session.exec(select(Unit).where(Unit.key == key)).first()
    if u is None:
        raise HTTPException(404, "Unit not found")
    return u


@router.get("/unit/{key}")
def unit_page(key: str, request: Request, user: User = Depends(can_view), session: Session = Depends(get_session)):
    u = get_unit(session, key)
    start = now() - timedelta(hours=24)
    timeline = unitsvc.mode_timeline(session, u, start)
    trends = []
    for tag in historian.LIVE_TAGS + ("AMB_T",):
        label, unit_txt, hi, hh, lo = historian.TAGS[tag]
        pts = historian.series(u, tag, timeline)
        trends.append({"tag": tag, "label": label, "unit": unit_txt, "hi": hi, "lo": lo,
                       "spark": historian.sparkline(pts, width=520, height=70, limit=hi if hi else lo),
                       "level": historian.level(tag, pts[-1][1]) if tag != "AMB_T" else "ok"})
    overrides = session.exec(select(Override).where(Override.unit_id == u.id)
                             .order_by(col(Override.id).desc()).limit(15)).all()
    permits = session.exec(select(Permit).where(Permit.unit_id == u.id, col(Permit.status).not_in(("closed", "cancelled")))
                           .order_by(col(Permit.id).desc())).all()
    return templates.TemplateResponse(request, "live/unit.html", {
        "title": f"{u.key} | FIPL Dashboard", "u": u, "trends": trends, "items": barriers.board(session, unit_id=u.id),
        "history": list(reversed(unitsvc.mode_history(session, u.id, now() - timedelta(days=14))))[:20],
        "overrides": overrides, "state": barriers.override_state, "systems": barriers.OVERRIDE_SYSTEMS,
        "max_hours": barriers.MAX_OVERRIDE_HOURS, "permits": permits, "modes": unitsvc.MODES,
        "insp": unitsvc.inspection(u), "fired": unitsvc.fired_hours(u), "snap": historian.snapshot(u),
    })


def back(u: Unit):
    return RedirectResponse(f"/live/unit/{u.key}", status_code=303)


@router.post("/unit/{key}/mode")
def change_mode(key: str, request: Request, mode: str = Form(""), note: str = Form(""),
                user: User = Depends(can_edit), session: Session = Depends(get_session)):
    u = get_unit(session, key)
    if mode not in unitsvc.MODES:
        flash(request, "Choose a mode.", "bad")
        return back(u)
    if mode == "Trip" and len(note.strip()) < 5:
        flash(request, "Say what tripped the unit (first-out alarm or cause).", "bad")
        return back(u)
    old = u.mode
    if unitsvc.set_mode(session, u, mode, user, note.strip()):
        session.commit()
        flash(request, f"{u.key}: {old} to {mode}.")
    return back(u)


@router.post("/unit/{key}/overrides")
def new_override(key: str, request: Request, system: str = Form(""), tag: str = Form(""), reason: str = Form(""),
                 hours: str = Form("8"), user: User = Depends(can_edit), session: Session = Depends(get_session)):
    u = get_unit(session, key)
    try:
        h = float(hours)
    except ValueError:
        h = -1
    problems = barriers.request_override(session, user, u, system, tag, reason, h)
    if problems:
        flash(request, "Not requested. " + " ".join(problems), "bad")
    else:
        session.commit()
        flash(request, "Override requested. A second person must approve it before it is applied.")
    return back(u)


@router.post("/overrides/{oid}/{step}")
def override_step(oid: int, step: str, request: Request, user: User = Depends(can_edit),
                  session: Session = Depends(get_session)):
    o = session.get(Override, oid)
    if o is None or step not in ("approve", "remove"):
        raise HTTPException(404)
    problems = (barriers.approve_override if step == "approve" else barriers.remove_override)(session, user, o)
    if problems:
        flash(request, " ".join(problems), "bad")
    else:
        session.commit()
        flash(request, "Override approved: it may now be applied." if step == "approve" else "Override removed: barrier restored.")
    return back(o.unit)
