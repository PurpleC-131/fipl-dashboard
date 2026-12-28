"""SAMPLE unit counters, mode history and overrides, so the Live page has a story to show.

Everything is marked "(sample)". Counters are illustrative, not FIPL records.
Run:  python -m scripts.seed_units          Undo:  python -m scripts.seed_units --remove
"""
import sys
from datetime import timedelta

from sqlmodel import Session, col, delete, select

from app.db import engine
from app.models import Override, Unit, UnitEvent, User
from app.timeutil import now

TAG = "(sample)"
# key: (fired hours, starts, next inspection, at hours, at starts)
COUNTERS = {
    "AF1": (41250, 612, "HGPI", 48000, 1200),
    "OM-GT1": (61200, 1490, "CI", 64000, 1600), "OM-GT2": (63950, 1584, "CI", 64000, 1600),
    "OM-GT3": (58800, 1320, "CI", 64000, 1600), "OM-GT4": (55100, 1210, "CI", 56000, 1400),
    "OM-GT5": (49700, 1105, "CI", 56000, 1400), "OM-GT6": (47300, 990, "CI", 56000, 1400),
    "TA-GT4": (71000, 2010, "MI", 80000, 2400), "TA-GT5": (69400, 1960, "MI", 80000, 2400),
    "TA-GT6": (66850, 1872, "HGPI", 72000, 2000), "TA-GT7": (64100, 1799, "HGPI", 72000, 2000),
}
# key: [(hours ago, from, to, note)]
STORY = {
    "OM-GT2": [(30, "Running", "Outage", "Planned outage: combustion inspection due")],
    "OM-GT5": [(8, "Running", "Standby", "Gas curtailment: supply pressure low at the metering station")],
    "TA-GT5": [(50, "Running", "Trip", "Trip, first-out: loss of flame (flame detector FD-2)"),
               (46, "Trip", "Running", "Restarted after flame detector lens cleaned")],
    "TA-GT7": [(20, "Running", "Standby", "Reserve shutdown: grid demand low")],
}


def main():
    with Session(engine) as s:
        if "--remove" in sys.argv:
            a = s.exec(delete(UnitEvent).where(col(UnitEvent.note).contains(TAG))).rowcount
            b = s.exec(delete(Override).where(col(Override.reason).contains(TAG))).rowcount
            s.commit()
            print(f"Removed {a} sample mode change(s) and {b} sample override(s). Counters left as they are.")
            return
        if s.exec(select(UnitEvent).where(col(UnitEvent.note).contains(TAG))).first():
            print("Sample data already present. Run with --remove first to start again.")
            return
        units = {u.key: u for u in s.exec(select(Unit)).all()}
        t0 = now().replace(microsecond=0)
        for key, u in units.items():
            fh, st, kind, ih, ist = COUNTERS.get(key, (40000, 900, "CI", 48000, 1200))
            u.fired_hours, u.starts, u.next_insp_type, u.next_insp_hours, u.next_insp_starts = fh, st, kind, ih, ist
            start = t0 - timedelta(days=10)
            s.add(UnitEvent(unit_id=u.id, at=start, from_mode="Not reported", to_mode="Running",
                            note=f"Fleet status at start of records {TAG}"))
            u.mode, u.mode_since = "Running", start
            for hours_ago, frm, to, note in STORY.get(key, []):
                at = t0 - timedelta(hours=hours_ago)
                s.add(UnitEvent(unit_id=u.id, at=at, from_mode=frm, to_mode=to, note=f"{note} {TAG}"))
                if to == "Running":
                    u.starts += 1
                u.mode, u.mode_since = to, at
            s.add(u)
        admin = s.exec(select(User).where(User.role == "admin")).first()
        other = s.exec(select(User).where(User.role.in_(("lead", "admin")), User.id != (admin.id if admin else 0))).first()
        if admin and "OM-GT3" in units and "TA-GT5" in units:
            s.add(Override(unit_id=units["OM-GT3"].id, plant_id=units["OM-GT3"].plant_id, system="Alarm inhibit",
                           tag="TT-104", reason=f"Exhaust thermocouple TT-104 reading open circuit, replacement on order {TAG}",
                           requested_by=admin.id, requested_at=t0 - timedelta(hours=5),
                           approved_by=(other or admin).id, approved_at=t0 - timedelta(hours=5),
                           expires_at=t0 + timedelta(hours=19)))
            s.add(Override(unit_id=units["TA-GT5"].id, plant_id=units["TA-GT5"].plant_id, system="Fire and gas inhibit",
                           tag="GD-3", reason=f"Gas detector GD-3 inhibited for calibration {TAG}",
                           requested_by=admin.id, requested_at=t0 - timedelta(hours=14),
                           approved_by=(other or admin).id, approved_at=t0 - timedelta(hours=14),
                           expires_at=t0 - timedelta(hours=2)))
        s.commit()
    print("Sample counters, mode history and 2 overrides added, all marked (sample).")


if __name__ == "__main__":
    main()
