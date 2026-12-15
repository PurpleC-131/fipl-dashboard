import asyncio
from datetime import datetime

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

app = FastAPI(title="FIPL Dashboard")
app.mount("/static", StaticFiles(directory="app/static"), name="static")
templates = Jinja2Templates(directory="app/templates")

PLANTS = [
    {
        "code": "AFM", "name": "Afam I", "location": "Oyigbo LGA", "mw": 180,
        "tech": "GE GT13E2", "gas": "Shell Okoloma, Accugas top-up",
        "units": ["AF1"],
    },
    {
        "code": "OMK", "name": "Omoku", "location": "Obrikom, ONELGA", "mw": 150,
        "tech": "GE Nuovo Pignone, 6 x 25 MW", "gas": "NAOC Obrikom",
        "units": ["OM-GT1", "OM-GT2", "OM-GT3", "OM-GT4", "OM-GT5", "OM-GT6"],
    },
    {
        "code": "TAM", "name": "Trans Amadi", "location": "Port Harcourt", "mw": 100,
        "tech": "Nuovo Pignone, 4 x 25 MW", "gas": "Shell, Accugas top-up",
        "units": ["TA-GT4", "TA-GT5", "TA-GT6", "TA-GT7"],
    },
]


@app.get("/")
def home(request: Request):
    return templates.TemplateResponse(request, "home.html", {"title": "FIPL Dashboard"})


@app.get("/clock")
def clock(request: Request):
    return templates.TemplateResponse(request, "partials/clock.html", {"now": datetime.now()})


@app.get("/plants")
async def plants(request: Request):
    await asyncio.sleep(0.6)  # demo only: lets you see the loading shimmer. Delete in Phase 2.
    total = sum(p["mw"] for p in PLANTS)
    unit_count = sum(len(p["units"]) for p in PLANTS)
    return templates.TemplateResponse(
        request, "partials/plants.html",
        {"plants": PLANTS, "total": total, "unit_count": unit_count},
    )