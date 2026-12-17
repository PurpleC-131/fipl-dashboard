from datetime import datetime
from typing import Optional

from sqlmodel import Session, col, select

from app.models import Permit
from app.timeutil import now, to_plant


def next_code(session: Session, plant_code: str, type_code: str, when: Optional[datetime] = None) -> str:
    """UT-OMK-HW-2612-001: plant, type, year+month, then a running number."""
    when = to_plant(when) if when else now()
    prefix = f"UT-{plant_code}-{type_code}-{when:%y%m}-"
    existing = session.exec(select(Permit.code).where(col(Permit.code).startswith(prefix))).all()
    last = max((int(code.rsplit("-", 1)[1]) for code in existing), default=0)
    return f"{prefix}{last + 1:03d}"
