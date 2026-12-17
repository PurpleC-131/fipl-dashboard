from sqlmodel import Session, select

from app.db import engine
from app.models import Plant, Unit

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


def run():
    with Session(engine) as session:
        for data in PLANTS:
            plant = session.exec(select(Plant).where(Plant.code == data["code"])).first()
            if plant is None:
                fields = {k: v for k, v in data.items() if k != "units"}
                plant = Plant(**fields)
                session.add(plant)
                session.flush()
                print(f"Added plant {plant.name}")

            for key, mw in data["units"]:
                exists = session.exec(select(Unit).where(Unit.key == key)).first()
                if exists is None:
                    session.add(Unit(key=key, plant_id=plant.id, rated_mw=mw))
                    print(f"  Added unit {key}")

        session.commit()
    print("Seed complete")


if __name__ == "__main__":
    run()
