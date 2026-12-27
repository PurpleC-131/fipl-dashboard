"""Audit page (admin only): chain health for every permit, anchors, and the security log."""
from fastapi import APIRouter, Depends, Form, Request
from sqlmodel import Session, col, select

from app.auth import admin_only
from app.db import get_session
from app.models import Permit, SecurityEvent, User
from app.services.audit import check_anchor, make_anchor, verify_chain
from app.templating import templates

router = APIRouter(prefix="/audit", tags=["audit"])


def page(request, session, anchor=None, check=None, pasted=""):
    permits = session.exec(select(Permit).order_by(col(Permit.id).desc())).all()
    chains = [(p, verify_chain(p.events)) for p in permits]
    broken = [(p, c) for p, c in chains if not c["ok"]]
    events = session.exec(select(SecurityEvent).order_by(col(SecurityEvent.id).desc()).limit(50)).all()
    fails = sum(1 for e in events if e.kind in ("login_fail", "lockout", "locked_attempt", "csrf_block"))
    return templates.TemplateResponse(request, "audit.html", {
        "title": "Audit | FIPL Dashboard", "chains": chains, "broken": broken,
        "sealed": sum(c["sealed"] for _, c in chains), "events": events, "fails": fails,
        "anchor": anchor, "check": check, "pasted": pasted,
    })


@router.get("")
def audit_page(request: Request, user: User = Depends(admin_only), session: Session = Depends(get_session)):
    return page(request, session)


@router.post("/anchor")
def new_anchor(request: Request, user: User = Depends(admin_only), session: Session = Depends(get_session)):
    return page(request, session, anchor=make_anchor(session))


@router.post("/check")
def verify_anchor(request: Request, line: str = Form(""), user: User = Depends(admin_only),
                  session: Session = Depends(get_session)):
    return page(request, session, check=check_anchor(session, line), pasted=line.strip())
