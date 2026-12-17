from fastapi import Depends, FastAPI, Request
from fastapi.staticfiles import StaticFiles
from sqlmodel import Session, select

from app.db import get_session
from app.models import Plant
from app.routes import permits
from app.templating import templates
from app.timeutil import now

app = FastAPI(title="FIPL Dashboard")
app.mount("/static", StaticFiles(directory="app/static"), name="static")
app.include_router(permits.router)


@app.get("/")
def home(request: Request):
    return templates.TemplateResponse(request, "home.html", {"title": "FIPL Dashboard"})


@app.get("/clock")
def clock(request: Request):
    return templates.TemplateResponse(request, "partials/clock.html", {"now": now()})


@app.get("/plants")
def plants(request: Request, session: Session = Depends(get_session)):
    rows = session.exec(select(Plant).order_by(Plant.installed_mw.desc())).all()
    total = sum(p.installed_mw for p in rows)
    unit_count = sum(len(p.units) for p in rows)
    return templates.TemplateResponse(
        request, "partials/plants.html",
        {"plants": rows, "total": total, "unit_count": unit_count},
    )
