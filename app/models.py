from datetime import datetime
from typing import Optional

from sqlmodel import Field, Relationship, SQLModel


# ---------- Plants and units ----------

class Plant(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    code: str = Field(index=True, unique=True, max_length=3)   # AFM, OMK, TAM
    name: str
    location: str
    installed_mw: int
    technology: str
    gas_source: str

    units: list["Unit"] = Relationship(back_populates="plant")
    permits: list["Permit"] = Relationship(back_populates="plant")


class Unit(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    key: str = Field(index=True, unique=True)                   # AF1, OM-GT3
    plant_id: int = Field(foreign_key="plant.id")
    label: str = ""
    technology: str = ""
    rated_mw: int
    mode: str = "Not reported"                                  # Running, Standby, Outage, Trip
    mode_note: str = ""
    fired_hours: int = 0
    starts: int = 0
    next_insp_type: str = ""                                    # CI, HGPI, MI
    next_insp_hours: Optional[int] = None
    next_insp_starts: Optional[int] = None

    plant: Optional[Plant] = Relationship(back_populates="units")
    permits: list["Permit"] = Relationship(back_populates="unit")


# ---------- People ----------

class User(SQLModel, table=True):
    __tablename__ = "users"                                     # "user" is reserved in PostgreSQL

    id: Optional[int] = Field(default=None, primary_key=True)
    email: str = Field(index=True, unique=True)
    full_name: str
    password_hash: str
    role: str = "pending"                                       # admin, lead, viewer, pending
    created_at: datetime = Field(default_factory=datetime.now)


# ---------- Permits and everything attached to them ----------

class Permit(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    code: str = Field(index=True, unique=True)                  # UT-OMK-HW-2612-001
    plant_id: int = Field(foreign_key="plant.id", index=True)
    unit_id: Optional[int] = Field(default=None, foreign_key="unit.id")

    job: str
    type: str                                                   # Hot work, Cold work, Electrical...
    department: str
    location: str = ""
    tag: str = ""
    holder: str = ""
    issuer: str = ""

    status: str = Field(default="raised", index=True)
    opened_at: datetime = Field(default_factory=datetime.now)
    valid_until: Optional[datetime] = None
    closed_at: Optional[datetime] = None

    needs_unit_down: bool = False
    gas_test_required: bool = False
    co2_inhibited: bool = False
    remark: str = ""
    created_by: Optional[int] = Field(default=None, foreign_key="users.id")

    plant: Optional[Plant] = Relationship(back_populates="permits")
    unit: Optional[Unit] = Relationship(back_populates="permits")
    events: list["PermitEvent"] = Relationship(back_populates="permit")
    isolations: list["Isolation"] = Relationship(back_populates="permit")
    gas_tests: list["GasTest"] = Relationship(back_populates="permit")
    photos: list["Photo"] = Relationship(back_populates="permit")


class PermitEvent(SQLModel, table=True):
    """Every status change and signature: the permit's audit trail."""
    __tablename__ = "permit_event"

    id: Optional[int] = Field(default=None, primary_key=True)
    permit_id: int = Field(foreign_key="permit.id", index=True)
    user_id: Optional[int] = Field(default=None, foreign_key="users.id")
    at: datetime = Field(default_factory=datetime.now)
    status: str                                                 # status after this event
    sign: str = ""                                              # raise, isolate, issue, accept, handback, close...
    remark: str = ""

    permit: Optional[Permit] = Relationship(back_populates="events")


class Isolation(SQLModel, table=True):
    """LOTO register: applied, verified by a second person, removed."""
    id: Optional[int] = Field(default=None, primary_key=True)
    permit_id: int = Field(foreign_key="permit.id", index=True)
    point: str                                                  # e.g. "52-OM3 breaker, MCC-2"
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
    at: datetime = Field(default_factory=datetime.now)
    o2: float                                                   # % vol
    lel: float                                                  # % LEL
    h2s: float                                                  # ppm
    co: float                                                   # ppm
    test_point: str = ""
    instrument: str = ""
    passed: bool = False                                        # worked out by the server, never typed

    permit: Optional[Permit] = Relationship(back_populates="gas_tests")


class Photo(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    permit_id: int = Field(foreign_key="permit.id", index=True)
    user_id: Optional[int] = Field(default=None, foreign_key="users.id")
    at: datetime = Field(default_factory=datetime.now)
    kind: str = ""                                              # isolation, worksite, handback
    caption: str = ""
    file_path: str

    permit: Optional[Permit] = Relationship(back_populates="photos")


# ---------- Plant-level records ----------

class PlantStatus(SQLModel, table=True):
    """One row per status update, so history builds itself."""
    __tablename__ = "plant_status"

    id: Optional[int] = Field(default=None, primary_key=True)
    plant_id: int = Field(foreign_key="plant.id", index=True)
    user_id: Optional[int] = Field(default=None, foreign_key="users.id")
    at: datetime = Field(default_factory=datetime.now, index=True)
    output_mw: Optional[float] = None
    gas_status: str = ""                                        # Normal, Low pressure, Curtailed, Off
    gas_mmscfd: Optional[float] = None
    grid_status: str = ""                                       # Normal, Constrained, Islanded
    sce_name: str = ""                                          # shift charge engineer
    note: str = ""


class SafetyEvent(SQLModel, table=True):
    __tablename__ = "safety_event"

    id: Optional[int] = Field(default=None, primary_key=True)
    plant_id: int = Field(foreign_key="plant.id", index=True)
    permit_id: Optional[int] = Field(default=None, foreign_key="permit.id")
    user_id: Optional[int] = Field(default=None, foreign_key="users.id")
    at: datetime = Field(default_factory=datetime.now)
    type: str                                                   # near miss, first aid, recordable...
    location: str = ""
    description: str
    action: str = ""
