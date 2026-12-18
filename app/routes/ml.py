from fastapi import APIRouter, Depends, Request

from app.auth import admin_only, can_edit
from app.db import get_session
from app.models import User
from app.services.ml import MIN_CONFIDENCE, model_info, suggest_type
from app.services.permits import active_types
from app.templating import templates

router = APIRouter(tags=["ml"])


@router.get("/permits/suggest")
def suggest(request: Request, job: str = "", user: User = Depends(can_edit), session=Depends(get_session)):
    labels = {t.code: t.label for t in active_types(session)}
    return templates.TemplateResponse(request, "permits/_suggest.html", {
        "s": suggest_type(job), "labels": labels, "has_model": model_info() is not None,
    })


@router.get("/model")
def model_page(request: Request, user: User = Depends(admin_only), session=Depends(get_session)):
    labels = {t.code: t.label for t in active_types(session)}
    return templates.TemplateResponse(request, "model.html", {
        "title": "Suggestion model | FIPL Dashboard", "m": model_info(), "labels": labels,
        "threshold": int(MIN_CONFIDENCE * 100),
    })
