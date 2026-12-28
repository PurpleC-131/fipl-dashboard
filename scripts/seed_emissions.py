"""Adds SAMPLE emission records over the last 6 months so the ledger has something to show.

Every record is marked "SAMPLE DATA" in its evidence, and none is linked to a permit.
Remove them any time with:  python -m scripts.seed_emissions --remove
Run:  python -m scripts.seed_emissions
"""
import random
import sys
from datetime import timedelta

from sqlmodel import Session, col, delete, select

from app.db import engine
from app.models import EmissionEvent, Equipment
from app.services.emissions import mass_balance, pipe_volume_sm3
from app.timeutil import now

TAG = "SAMPLE DATA"

# (words in equipment tag or description, source, pipe mm, length m, barg)
JOBS = [
    (("FG", "fuel gas", "filter"), "purge", 100, 12, 25),
    (("FG", "fuel gas"), "blowdown", 150, 60, 28),
    (("ESV", "valve"), "vent", 50, 4, 25),
    (("PRS", "regulat", "metering"), "depressurise", 200, 30, 35),
    (("FG", "fuel gas", "ESV", "PRS"), "leak", None, None, None),
]


def main():
    if "--remove" in sys.argv:
        with Session(engine) as s:
            n = s.exec(delete(EmissionEvent).where(col(EmissionEvent.evidence).contains(TAG))).rowcount
            s.commit()
        print(f"Removed {n} sample record(s).")
        return
    rng = random.Random(42)
    with Session(engine) as s:
        if s.exec(select(EmissionEvent).where(col(EmissionEvent.evidence).contains(TAG))).first():
            print("Sample records already exist. Use --remove first to start again.")
            return
        equipment = s.exec(select(Equipment)).all()
        added = 0
        for day in range(180, 0, -1):
            if rng.random() > 0.22:
                continue
            words, source, d, length, p = rng.choice(JOBS)
            # Only gas-carrying equipment: never lube oil, CO2 fire systems, breakers and so on
            pool = [e for e in equipment if any(w.lower() in (e.tag + " " + e.description).lower() for w in words)
                    and not any(x in e.tag for x in ("-LO-", "-CO2", "-GCB", "-GEN", "-TX"))]
            if not pool:
                continue
            eq = rng.choice(pool)
            disposal = "flared" if source in ("blowdown", "depressurise") and rng.random() < 0.4 else "vented"
            if source == "leak":
                vol, calc, method = round(rng.uniform(2, 25), 1), "Measured volume (leak survey estimate)", "measured"
            else:
                vol, calc = pipe_volume_sm3(d, length * rng.uniform(0.7, 1.3), p * rng.uniform(0.85, 1.05))
                method = "calculated"
            frac = 0.88
            mb = mass_balance(vol, frac, disposal)
            when = (now() - timedelta(days=day, hours=rng.randint(0, 20))).replace(microsecond=0)
            s.add(EmissionEvent(plant_id=eq.plant_id, unit_id=eq.unit_id, equipment_id=eq.id, released_at=when,
                                source=source, disposal=disposal, method=method, volume_sm3=vol, ch4_fraction=frac,
                                ch4_kg=mb["ch4_kg"], co2_kg=mb["co2_kg"], co2e_kg=mb["co2e_kg"],
                                calc_note=f"{calc}. {mb['note']}", evidence=TAG, recorded_at=when))
            added += 1
        s.commit()
    print(f"Added {added} sample emission record(s), marked '{TAG}'.")


if __name__ == "__main__":
    main()
