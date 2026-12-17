from datetime import datetime

from fastapi import Depends, FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlmodel import Session, select

from app.db import get_session
from app.models import Plant

app = FastAPI(title="FIPL Dashboard")
app.mount("/static", StaticFiles(directory="app/static"), name="static")
templates = Jinja2Templates(directory="app/templates")


@app.get("/")
def home(request: Request):
    return templates.TemplateResponse(request, "home.html", {"title": "FIPL Dashboard"})


@app.get("/clock")
def clock(request: Request):
    return templates.TemplateResponse(request, "partials/clock.html", {"now": datetime.now()})


@app.get("/plants")
def plants(request: Request, session: Session = Depends(get_session)):
    rows = session.exec(select(Plant).order_by(Plant.installed_mw.desc())).all()
    total = sum(p.installed_mw for p in rows)
    unit_count = sum(len(p.units) for p in rows)
    return templates.TemplateResponse(
        request, "partials/plants.html",
        {"plants": rows, "total": total, "unit_count": unit_count},
    )
