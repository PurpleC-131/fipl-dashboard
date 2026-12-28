from datetime import datetime, timedelta
from typing import Optional

from sqlmodel import Session, col, or_, select

from app.models import Equipment, Permit, PermitType, Plant, Unit
from app.timeutil import from_form, now

DEPARTMENTS = ["Operations", "Mechanical", "Electrical", "I&C", "HSE", "Civil", "Contractor"]
STATUSES = ["raised", "isolated", "issued", "active", "suspended", "handback", "closed", "cancelled"]
DONE = ("closed", "cancelled")


def active_types(session: Session):
    return session.exec(
        select(PermitType).where(PermitType.active == True).order_by(PermitType.sort)  # noqa: E712
    ).all()


def get_type(session: Session, code: str) -> Optional[PermitType]:
    if not code:
        return None
    return session.exec(select(PermitType).where(PermitType.code == code)).first()


def all_equipment(session: Session):
    return session.exec(select(Equipment).order_by(Equipment.tag)).all()


def is_overdue(permit: Permit, current: Optional[datetime] = None) -> bool:
    current = current or now()
    return permit.valid_until is not None and permit.valid_until < current and permit.status not in DONE


def filter_permits(session: Session, plant: str = "", status: str = "", q: str = ""):
    stmt = (
        select(Permit)
        .join(Plant, Permit.plant_id == Plant.id)
        .join(Equipment, Permit.equipment_id == Equipment.id, isouter=True)
    )
    if plant:
        stmt = stmt.where(Plant.code == plant)
    if status == "open":
        stmt = stmt.where(col(Permit.status).not_in(DONE))
    elif status == "overdue":
        stmt = stmt.where(col(Permit.status).not_in(DONE),
                          col(Permit.valid_until).is_not(None),
                          col(Permit.valid_until) < now())
    elif status:
        stmt = stmt.where(Permit.status == status)
    if q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(
            col(Permit.job).ilike(like), col(Permit.code).ilike(like), col(Permit.tag).ilike(like),
            col(Permit.holder).ilike(like), col(Permit.issuer).ilike(like), col(Permit.location).ilike(like),
            col(Equipment.tag).ilike(like), col(Equipment.description).ilike(like),
        ))
    return session.exec(stmt.order_by(col(Permit.opened_at).desc())).all()


def equipment_history(session: Session, permit: Permit, limit: int = 5):
    """Earlier permits on the same piece of equipment."""
    if not permit.equipment_id:
        return []
    return session.exec(
        select(Permit)
        .where(Permit.equipment_id == permit.equipment_id, Permit.id != permit.id)
        .order_by(col(Permit.opened_at).desc())
        .limit(limit)
    ).all()


def permit_stats(session: Session) -> dict:
    rows = session.exec(select(Permit)).all()
    current = now()
    return {
        "open": sum(p.status not in DONE for p in rows),
        "active": sum(p.status == "active" for p in rows),
        "suspended": sum(p.status == "suspended" for p in rows),
        "overdue": sum(is_overdue(p, current) for p in rows),
    }


def to_int(value) -> Optional[int]:
    return int(value) if value and str(value).isdigit() else None


def read_form(form) -> dict:
    """Converts the raw form (all text) into proper Python types."""
    text = lambda name: str(form.get(name) or "").strip()
    return {
        "job": text("job"),
        "type": text("type"),
        "department": text("department"),
        "plant_id": to_int(form.get("plant_id")),
        "unit_id": to_int(form.get("unit_id")),
        "equipment_id": to_int(form.get("equipment_id")),
        "location": text("location"),
        "tag": text("tag"),
        "holder": text("holder"),
        "issuer": text("issuer"),
        "remark": text("remark"),
        "opened_at": from_form(form.get("opened_at")) or now(),
        "valid_until": from_form(form.get("valid_until")),
        "needs_unit_down": form.get("needs_unit_down") == "on",
        "gas_test_required": form.get("gas_test_required") == "on",
        "co2_inhibited": form.get("co2_inhibited") == "on",
        "releases_gas": form.get("releases_gas") == "on",
        "status": text("status") or None,
    }


def validate_permit(session: Session, data: dict) -> dict:
    """Returns {field: message}. Empty means valid."""
    errors = {}
    if len(data["job"]) < 5:
        errors["job"] = "Describe the job in a few words."

    ptype = get_type(session, data["type"])
    if ptype is None or not ptype.active:
        errors["type"] = "Choose a permit type."

    if data["department"] not in DEPARTMENTS:
        errors["department"] = "Choose a department."

    plant = session.get(Plant, data["plant_id"]) if data["plant_id"] else None
    if plant is None:
        errors["plant_id"] = "Choose a plant."

    unit = session.get(Unit, data["unit_id"]) if data["unit_id"] else None
    if data["unit_id"] and (unit is None or (plant and unit.plant_id != plant.id)):
        errors["unit_id"] = "That unit is not at the chosen plant."

    if data["equipment_id"]:
        eq = session.get(Equipment, data["equipment_id"])
        if eq is None or (plant and eq.plant_id != plant.id):
            errors["equipment_id"] = "That equipment is not at the chosen plant."
        elif unit and eq.unit_id and eq.unit_id != unit.id:
            errors["equipment_id"] = "That equipment belongs to a different unit."

    if data["valid_until"] and data["valid_until"] <= data["opened_at"]:
        errors["valid_until"] = "Must be after the opening time."

    if data["status"] and data["status"] not in STATUSES:
        errors["status"] = "Unknown status."
    return errors


def apply_rules(session: Session, data: dict) -> dict:
    """After validation: fill in what the plant's rules decide."""
    ptype = get_type(session, data["type"])
    if ptype.gas_test_required:
        data["gas_test_required"] = True
    if data["valid_until"] is None:
        data["valid_until"] = data["opened_at"] + timedelta(hours=ptype.validity_hours)
    if data["equipment_id"] and not data["unit_id"]:
        data["unit_id"] = session.get(Equipment, data["equipment_id"]).unit_id
    # Purge, vent or blowdown in the job description: the permit must record how much gas went out
    from app.services.emissions import mentions_release
    if mentions_release(data.get("job", "")):
        data["releases_gas"] = True
    return data
