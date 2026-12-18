from datetime import date, timedelta
from typing import Optional

from sqlmodel import Session, col, or_, select

from app.models import Authorisation, User
from app.timeutil import now

CAPABILITIES = {"issue": "Issue", "accept": "Accept"}


def is_authorised(session: Session, user: User, type_code: str, capability: str,
                  plant_id: Optional[int], on: Optional[date] = None) -> bool:
    """True if the user holds a live authorisation for this permit type, capability and plant."""
    day = on or now().date()
    match = session.exec(
        select(Authorisation).where(
            Authorisation.user_id == user.id,
            Authorisation.type_code == type_code,
            Authorisation.capability == capability,
            col(Authorisation.revoked_at).is_(None),
            Authorisation.valid_until >= day,
            or_(col(Authorisation.plant_id).is_(None), Authorisation.plant_id == plant_id),
        )
    ).first()
    return match is not None


def auth_state(a: Authorisation, day: Optional[date] = None) -> str:
    """live, expiring (within 30 days), expired or revoked."""
    day = day or now().date()
    if a.revoked_at:
        return "revoked"
    if a.valid_until < day:
        return "expired"
    if a.valid_until <= day + timedelta(days=30):
        return "expiring"
    return "live"
