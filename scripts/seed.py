from sqlmodel import Session, select

from app.db import engine
from app.models import Equipment, PermitType, Plant, Unit

PLANTS = [
    {
        "code": "AFM", "name": "Afam I", "location": "Oyigbo LGA", "installed_mw": 180,
        "technology": "GE GT13E2", "gas_source": "Shell Okoloma, Accugas top-up",
        "units": [("AF1", 180)],
    },
    {
        "code": "OMK", "name": "Omoku", "location": "Obrikom, ONELGA", "installed_mw": 150,
        "technology": "GE Nuovo Pignone, 6 x 25 MW", "gas_source": "NAOC Obrikom",
        "units": [(f"OM-GT{n}", 25) for n in range(1, 7)],
    },
    {
        "code": "TAM", "name": "Trans Amadi", "location": "Port Harcourt", "installed_mw": 100,
        "technology": "Nuovo Pignone, 4 x 25 MW", "gas_source": "Shell, Accugas top-up",
        "units": [(f"TA-GT{n}", 25) for n in range(4, 8)],
    },
]

# Starting defaults. Change them to match FIPL's written PTW procedure.
# code, label, validity hours, gas test required, isolation required, hot work
PERMIT_TYPES = [
    ("HW", "Hot work", 12, True, False, True),
    ("CW", "Cold work", 12, False, False, False),
    ("EL", "Electrical isolation", 12, False, True, False),
    ("CS", "Confined space entry", 8, True, True, False),
    ("WH", "Work at height", 12, False, False, False),
    ("EX", "Excavation", 12, False, False, False),
]

# Sample equipment per unit, so the register works now.
# Replace with the real plant equipment list before the pilot.
SAMPLE_EQUIPMENT = [
    ("FG-ESV", "Fuel gas emergency shut-off valve", "Fuel gas", "Valve"),
    ("FG-FLT", "Fuel gas filter", "Fuel gas", "Filter"),
    ("LO-PMP", "Main lube oil pump", "Lube oil", "Pump"),
    ("CO2", "CO2 fire protection system", "Fire protection", "System"),
    ("GCB", "Generator circuit breaker", "Electrical", "Breaker"),
]


def run():
    with Session(engine) as session:
        for data in PLANTS:
            plant = session.exec(select(Plant).where(Plant.code == data["code"])).first()
            if plant is None:
                plant = Plant(**{k: v for k, v in data.items() if k != "units"})
                session.add(plant)
                session.flush()
                print(f"Added plant {plant.name}")
            for key, mw in data["units"]:
                if session.exec(select(Unit).where(Unit.key == key)).first() is None:
                    session.add(Unit(key=key, plant_id=plant.id, rated_mw=mw))
                    print(f"  Added unit {key}")
        session.flush()

        for i, (code, label, hours, gas, iso, hot) in enumerate(PERMIT_TYPES):
            if session.exec(select(PermitType).where(PermitType.code == code)).first() is None:
                session.add(PermitType(code=code, label=label, validity_hours=hours,
                                       gas_test_required=gas, isolation_required=iso,
                                       hot_work=hot, sort=i))
                print(f"Added permit type {code} {label}")

        added = 0
        for unit in session.exec(select(Unit)).all():
            for suffix, desc, system, kind in SAMPLE_EQUIPMENT:
                tag = f"{unit.key}-{suffix}"
                if session.exec(select(Equipment).where(Equipment.tag == tag)).first() is None:
                    session.add(Equipment(tag=tag, description=f"{desc} (sample)",
                                          plant_id=unit.plant_id, unit_id=unit.id,
                                          system=system, kind=kind))
                    added += 1
        if added:
            print(f"Added {added} sample equipment items")

        session.commit()
    print("Seed complete")


if __name__ == "__main__":
    run()
