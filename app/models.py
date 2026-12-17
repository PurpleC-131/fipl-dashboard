from typing import Optional

from sqlmodel import Field, Relationship, SQLModel


class Plant(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    code: str = Field(index=True, unique=True, max_length=3)
    name: str
    location: str
    installed_mw: int
    technology: str
    gas_source: str

    units: list["Unit"] = Relationship(back_populates="plant")


class Unit(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    key: str = Field(index=True, unique=True)
    plant_id: int = Field(foreign_key="plant.id")
    rated_mw: int
    mode: str = "Not reported"

    plant: Optional[Plant] = Relationship(back_populates="units")
