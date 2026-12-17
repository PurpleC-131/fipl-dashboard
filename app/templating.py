from fastapi.templating import Jinja2Templates

from app.services.permits import is_overdue
from app.timeutil import to_plant

templates = Jinja2Templates(directory="app/templates")


def fmt_dt(value):
    return to_plant(value).strftime("%d %b %H:%M") if value else "-"


def fmt_dtlocal(value):
    return to_plant(value).strftime("%Y-%m-%dT%H:%M") if value else ""


templates.env.filters["dt"] = fmt_dt
templates.env.filters["dtlocal"] = fmt_dtlocal
templates.env.globals["is_overdue"] = is_overdue
