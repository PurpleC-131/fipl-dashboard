from fastapi import Request
from fastapi.templating import Jinja2Templates

from app.security import csrf_token
from app.services.authz import auth_state
from app.services.permits import is_overdue
from app.timeutil import to_plant


def flash(request: Request, text: str, kind: str = "ok") -> None:
    """Leaves a one-time message for the next full page (after a redirect)."""
    request.session["flash"] = {"text": text, "kind": kind}


def page_context(request: Request) -> dict:
    """Added to every template: who is signed in, and a way to show one-time messages."""
    def pop_flash():
        return request.session.pop("flash", None) if "session" in request.scope else None
    return {"user": getattr(request.state, "user", None), "pop_flash": pop_flash,
            "csrf_token": lambda: csrf_token(request)}


templates = Jinja2Templates(directory="app/templates", context_processors=[page_context])


def fmt_dt(value):
    return to_plant(value).strftime("%d %b %H:%M") if value else "-"


def fmt_dtlocal(value):
    return to_plant(value).strftime("%Y-%m-%dT%H:%M") if value else ""


def fmt_date(value):
    return value.strftime("%d %b %Y") if value else "-"


templates.env.filters["dt"] = fmt_dt
templates.env.filters["dtlocal"] = fmt_dtlocal
templates.env.filters["date"] = fmt_date
templates.env.globals["is_overdue"] = is_overdue
templates.env.globals["auth_state"] = auth_state
