from fastapi import Depends, FastAPI, Request
from fastapi.responses import RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from sqlmodel import Session, select
from starlette.middleware.sessions import SessionMiddleware

from app.auth import LoginRequired, NotAllowed, PendingApproval, can_view
from app.config import HTTPS_ONLY, SECRET_KEY, SESSION_HOURS
from app.db import get_session
from app.models import Plant, User
from app.routes import audit, auth, emissions, live, ml, people, permits
from app.security import CSRFError, add_security_headers, csrf_protect, log_event
from app.templating import templates
from app.timeutil import now

if SECRET_KEY in ("change-me", "change-me-later") or len(SECRET_KEY) < 32:
    print("WARNING: SECRET_KEY in .env is weak. Generate a long random one before anyone else uses this app.")

# csrf_protect runs before every route: any POST without the page's secret token is refused.
app = FastAPI(title="FIPL Dashboard", dependencies=[Depends(csrf_protect)])


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    add_security_headers(request, response)
    return response

app.add_middleware(
    SessionMiddleware,
    secret_key=SECRET_KEY,
    session_cookie="fipl_session",
    max_age=SESSION_HOURS * 3600,     # signed out after one shift
    same_site="lax",                  # cookie not sent on cross-site form posts
    https_only=HTTPS_ONLY,
)
app.mount("/static", StaticFiles(directory="app/static"), name="static")
app.include_router(auth.router)
app.include_router(audit.router)
app.include_router(people.router)
app.include_router(ml.router)          # before permits, so /permits/suggest is matched first
app.include_router(emissions.router)
app.include_router(live.router)
app.include_router(permits.router)


def redirect(request: Request, url: str) -> Response:
    """HTMX requests need an HX-Redirect header; normal requests get a normal redirect."""
    if request.headers.get("HX-Request"):
        return Response(status_code=204, headers={"HX-Redirect": url})
    return RedirectResponse(url, status_code=303)


@app.exception_handler(LoginRequired)
async def on_login_required(request: Request, exc: LoginRequired):
    return redirect(request, "/login")


@app.exception_handler(CSRFError)
async def on_csrf(request: Request, exc: CSRFError):
    # Exception handlers cannot use Depends, so open a session the same way the routes do
    sessions = app.dependency_overrides.get(get_session, get_session)()
    try:
        log_event(next(sessions), request, "csrf_block", detail=f"{request.method} {request.url.path}")
    finally:
        sessions.close()
    msg = "This page is out of date or the request did not come from this app. Reload the page and try again."
    if request.headers.get("HX-Request"):
        return Response(msg, status_code=403)
    return templates.TemplateResponse(request, "forbidden.html",
                                      {"title": "Request blocked | FIPL Dashboard", "message": msg}, status_code=403)


@app.exception_handler(PendingApproval)
async def on_pending(request: Request, exc: PendingApproval):
    return redirect(request, "/pending")


@app.exception_handler(NotAllowed)
async def on_not_allowed(request: Request, exc: NotAllowed):
    if request.headers.get("HX-Request"):
        return Response("Your role does not allow this.", status_code=403)
    return templates.TemplateResponse(request, "forbidden.html", {"title": "Not allowed | FIPL Dashboard"},
                                      status_code=403)


@app.get("/")
def home(request: Request, user: User = Depends(can_view)):
    return templates.TemplateResponse(request, "home.html", {"title": "FIPL Dashboard"})


@app.get("/clock")
def clock(request: Request, user: User = Depends(can_view)):
    return templates.TemplateResponse(request, "partials/clock.html", {"now": now()})


@app.get("/plants")
def plants(request: Request, user: User = Depends(can_view), session: Session = Depends(get_session)):
    rows = session.exec(select(Plant).order_by(Plant.installed_mw.desc())).all()
    total = sum(p.installed_mw for p in rows)
    unit_count = sum(len(p.units) for p in rows)
    return templates.TemplateResponse(
        request, "partials/plants.html",
        {"plants": rows, "total": total, "unit_count": unit_count},
    )
