from datetime import date, datetime
from typing import Optional

from sqlmodel import Field, Relationship, SQLModel

from app.timeutil import now


# ---------- Plants, units, equipment ----------

class Plant(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    code: str = Field(index=True, unique=True, max_length=3)    # AFM, OMK, TAM
    name: str
    location: str
    installed_mw: int
    technology: str
    gas_source: str

    units: list["Unit"] = Relationship(back_populates="plant")
    permits: list["Permit"] = Relationship(back_populates="plant")


class Unit(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    key: str = Field(index=True, unique=True)                    # AF1, OM-GT3
    plant_id: int = Field(foreign_key="plant.id")
    label: str = ""
    technology: str = ""
    rated_mw: int
    mode: str = "Not reported"                                   # Running, Standby, Outage, Trip
    mode_note: str = ""
    fired_hours: int = 0
    starts: int = 0
    next_insp_type: str = ""                                     # CI, HGPI, MI
    next_insp_hours: Optional[int] = None
    next_insp_starts: Optional[int] = None
    mode_since: Optional[datetime] = None                        # when the current mode began (Phase 6)

    plant: Optional[Plant] = Relationship(back_populates="units")
    permits: list["Permit"] = Relationship(back_populates="unit")


class Equipment(SQLModel, table=True):
    """The equipment register: permits and isolations point here instead of free text."""
    id: Optional[int] = Field(default=None, primary_key=True)
    tag: str = Field(index=True, unique=True)                    # e.g. OM-GT3-FG-ESV
    description: str
    plant_id: int = Field(foreign_key="plant.id", index=True)
    unit_id: Optional[int] = Field(default=None, foreign_key="unit.id")
    system: str = ""                                             # Fuel gas, Lube oil, Electrical...
    kind: str = ""                                               # Valve, Pump, Breaker...

    plant: Optional[Plant] = Relationship()
    unit: Optional[Unit] = Relationship()


class PermitType(SQLModel, table=True):
    """Permit types are data, so each site can match its own PTW procedure without code changes."""
    __tablename__ = "permit_type"

    id: Optional[int] = Field(default=None, primary_key=True)
    code: str = Field(index=True, unique=True, max_length=4)    # HW, CW, EL...
    label: str
    validity_hours: int = 12
    gas_test_required: bool = False
    isolation_required: bool = False
    hot_work: bool = False                                       # used for SIMOPS conflict checks
    active: bool = True
    sort: int = 0


# ---------- People ----------

class User(SQLModel, table=True):
    __tablename__ = "users"                                      # "user" is reserved in PostgreSQL

    id: Optional[int] = Field(default=None, primary_key=True)
    email: str = Field(index=True, unique=True)
    full_name: str
    password_hash: str
    role: str = "pending"                                        # admin, lead, viewer, pending
    created_at: datetime = Field(default_factory=now)

    authorisations: list["Authorisation"] = Relationship(
        back_populates="user",
        sa_relationship_kwargs={"foreign_keys": "[Authorisation.user_id]"},
    )


class Authorisation(SQLModel, table=True):
    """Authorised-persons matrix: who may issue or accept which permit type, where, until when.

    A role (admin, lead, viewer) controls what someone can do in the software.
    An authorisation records what they are competent to sign on the plant. They are separate on purpose.
    """
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    type_code: str = Field(foreign_key="permit_type.code")
    capability: str                                              # issue, accept
    plant_id: Optional[int] = Field(default=None, foreign_key="plant.id")   # empty = all plants
    valid_until: date
    granted_by: Optional[int] = Field(default=None, foreign_key="users.id")
    granted_at: datetime = Field(default_factory=now)
    revoked_at: Optional[datetime] = None

    user: Optional[User] = Relationship(
        back_populates="authorisations",
        sa_relationship_kwargs={"foreign_keys": "[Authorisation.user_id]"},
    )
    ptype: Optional["PermitType"] = Relationship()
    plant: Optional["Plant"] = Relationship()


# ---------- Permits and everything attached to them ----------

class Permit(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    code: str = Field(index=True, unique=True)                   # UT-OMK-HW-2612-001
    plant_id: int = Field(foreign_key="plant.id", index=True)
    unit_id: Optional[int] = Field(default=None, foreign_key="unit.id")
    equipment_id: Optional[int] = Field(default=None, foreign_key="equipment.id", index=True)
    type: str = Field(foreign_key="permit_type.code", index=True)

    job: str
    department: str
    location: str = ""
    tag: str = ""                                                # only for equipment not yet in the register
    holder: str = ""
    issuer: str = ""

    status: str = Field(default="raised", index=True)
    opened_at: datetime = Field(default_factory=now)
    valid_until: Optional[datetime] = None
    closed_at: Optional[datetime] = None

    needs_unit_down: bool = False
    gas_test_required: bool = False
    co2_inhibited: bool = False
    releases_gas: bool = False                                   # work will purge, vent or blow down gas
    remark: str = ""
    created_by: Optional[int] = Field(default=None, foreign_key="users.id")

    creator: Optional[User] = Relationship()
    plant: Optional[Plant] = Relationship(back_populates="permits")
    unit: Optional[Unit] = Relationship(back_populates="permits")
    equipment: Optional[Equipment] = Relationship()
    ptype: Optional[PermitType] = Relationship()
    events: list["PermitEvent"] = Relationship(back_populates="permit")
    isolations: list["Isolation"] = Relationship(back_populates="permit")
    gas_tests: list["GasTest"] = Relationship(back_populates="permit")
    photos: list["Photo"] = Relationship(back_populates="permit")
    emissions: list["EmissionEvent"] = Relationship(back_populates="permit")


class PermitEvent(SQLModel, table=True):
    """Every status change and signature: the permit's audit trail."""
    __tablename__ = "permit_event"

    id: Optional[int] = Field(default=None, primary_key=True)
    permit_id: int = Field(foreign_key="permit.id", index=True)
    user_id: Optional[int] = Field(default=None, foreign_key="users.id")
    at: datetime = Field(default_factory=now)
    status: str
    sign: str = ""                                               # raise, isolate, issue, accept, handback, close, edit
    remark: str = ""
    prev_hash: Optional[str] = None                              # hash of the event before this one
    hash: Optional[str] = None                                   # seals this event and everything before it

    permit: Optional[Permit] = Relationship(back_populates="events")
    user: Optional[User] = Relationship()


class Isolation(SQLModel, table=True):
    """LOTO register: applied, verified by a second person, removed."""
    id: Optional[int] = Field(default=None, primary_key=True)
    permit_id: int = Field(foreign_key="permit.id", index=True)
    equipment_id: Optional[int] = Field(default=None, foreign_key="equipment.id")
    point: str
    lock_no: str
    applied_by: Optional[int] = Field(default=None, foreign_key="users.id")
    applied_at: Optional[datetime] = None
    verified_by: Optional[int] = Field(default=None, foreign_key="users.id")
    verified_at: Optional[datetime] = None
    removed_by: Optional[int] = Field(default=None, foreign_key="users.id")
    removed_at: Optional[datetime] = None

    permit: Optional[Permit] = Relationship(back_populates="isolations")


class GasTest(SQLModel, table=True):
    __tablename__ = "gas_test"

    id: Optional[int] = Field(default=None, primary_key=True)
    permit_id: int = Field(foreign_key="permit.id", index=True)
    user_id: Optional[int] = Field(default=None, foreign_key="users.id")
    at: datetime = Field(default_factory=now)
    o2: float
    lel: float
    h2s: float
    co: float
    test_point: str = ""
    instrument: str = ""
    passed: bool = False

    permit: Optional[Permit] = Relationship(back_populates="gas_tests")


class Photo(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    permit_id: int = Field(foreign_key="permit.id", index=True)
    user_id: Optional[int] = Field(default=None, foreign_key="users.id")
    at: datetime = Field(default_factory=now)
    kind: str = ""
    caption: str = ""
    file_path: str

    permit: Optional[Permit] = Relationship(back_populates="photos")


# ---------- Plant-level records ----------

class PlantStatus(SQLModel, table=True):
    __tablename__ = "plant_status"

    id: Optional[int] = Field(default=None, primary_key=True)
    plant_id: int = Field(foreign_key="plant.id", index=True)
    user_id: Optional[int] = Field(default=None, foreign_key="users.id")
    at: datetime = Field(default_factory=now, index=True)
    output_mw: Optional[float] = None
    gas_status: str = ""
    gas_mmscfd: Optional[float] = None
    grid_status: str = ""
    sce_name: str = ""
    note: str = ""


class SafetyEvent(SQLModel, table=True):
    __tablename__ = "safety_event"

    id: Optional[int] = Field(default=None, primary_key=True)
    plant_id: int = Field(foreign_key="plant.id", index=True)
    permit_id: Optional[int] = Field(default=None, foreign_key="permit.id")
    user_id: Optional[int] = Field(default=None, foreign_key="users.id")
    at: datetime = Field(default_factory=now)
    type: str
    location: str = ""
    description: str
    action: str = ""


class SecurityEvent(SQLModel, table=True):
    """Phase 5.5: sign-ins, failures, lockouts and blocked requests. Read on the Audit page."""
    __tablename__ = "security_event"
    id: Optional[int] = Field(default=None, primary_key=True)
    at: datetime = Field(default_factory=now, index=True)
    kind: str = Field(index=True)
    email: str = ""
    ip: str = ""
    detail: str = ""


class EmissionEvent(SQLModel, table=True):
    """One gas release: a purge, vent, blowdown or flare, usually caused by permitted work."""
    __tablename__ = "emission_event"
    id: Optional[int] = Field(default=None, primary_key=True)
    permit_id: Optional[int] = Field(default=None, foreign_key="permit.id", index=True)
    plant_id: int = Field(foreign_key="plant.id", index=True)
    unit_id: Optional[int] = Field(default=None, foreign_key="unit.id")
    equipment_id: Optional[int] = Field(default=None, foreign_key="equipment.id")

    released_at: datetime = Field(default_factory=now, index=True)
    source: str = "purge"              # purge, vent, blowdown, depressurise, leak, none
    disposal: str = "vented"           # vented (straight to air) or flared (burned)
    method: str = "calculated"         # measured, calculated, none

    volume_sm3: float = 0.0            # standard m3 (15 C, 101.325 kPa)
    ch4_fraction: float = 0.90         # methane share of the gas, by volume
    ch4_kg: float = 0.0
    co2_kg: float = 0.0                # from burning, if flared
    co2e_kg: float = 0.0
    calc_note: str = ""                # the working, so anyone can check it

    evidence: str = ""
    recorded_by: Optional[int] = Field(default=None, foreign_key="users.id")
    recorded_at: datetime = Field(default_factory=now)

    permit: Optional[Permit] = Relationship(back_populates="emissions")
    plant: Optional[Plant] = Relationship()
    unit: Optional[Unit] = Relationship()
    equipment: Optional[Equipment] = Relationship()
    recorder: Optional[User] = Relationship()


class UnitEvent(SQLModel, table=True):
    """Phase 6: every unit mode change (start, stop, trip). Drives the start and fired-hour counters."""
    __tablename__ = "unit_event"
    id: Optional[int] = Field(default=None, primary_key=True)
    unit_id: int = Field(foreign_key="unit.id", index=True)
    at: datetime = Field(default_factory=now, index=True)
    from_mode: str = ""
    to_mode: str
    user_id: Optional[int] = Field(default=None, foreign_key="users.id")
    note: str = ""

    unit: Optional[Unit] = Relationship()
    user: Optional[User] = Relationship()


class Override(SQLModel, table=True):
    """Phase 6: a safety system that is bypassed, inhibited or overridden. A degraded barrier.

    Flow: requested -> approved by a second person (active) -> removed. Past its expiry and still
    in place, it shows red on the barrier board.
    """
    __tablename__ = "override"
    id: Optional[int] = Field(default=None, primary_key=True)
    unit_id: Optional[int] = Field(default=None, foreign_key="unit.id", index=True)
    plant_id: int = Field(foreign_key="plant.id", index=True)
    permit_id: Optional[int] = Field(default=None, foreign_key="permit.id")
    system: str                         # Trip bypass, Alarm inhibit, Fire and gas inhibit, ...
    tag: str = ""                       # the instrument or loop, e.g. OM-GT3 TT-101
    reason: str
    requested_by: Optional[int] = Field(default=None, foreign_key="users.id")
    requested_at: datetime = Field(default_factory=now)
    approved_by: Optional[int] = Field(default=None, foreign_key="users.id")
    approved_at: Optional[datetime] = None
    expires_at: datetime
    removed_by: Optional[int] = Field(default=None, foreign_key="users.id")
    removed_at: Optional[datetime] = None

    unit: Optional[Unit] = Relationship()
    plant: Optional[Plant] = Relationship()
    permit: Optional[Permit] = Relationship()
    requester: Optional[User] = Relationship(sa_relationship_kwargs={"foreign_keys": "Override.requested_by"})
    approver: Optional[User] = Relationship(sa_relationship_kwargs={"foreign_keys": "Override.approved_by"})
