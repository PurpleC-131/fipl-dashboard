"""Phase 6 tests: historian physics, unit counters, overrides and the barrier board."""
from datetime import timedelta
from types import SimpleNamespace as N

import pytest
from sqlmodel import Session, select

from app.models import Override, Permit, Unit, UnitEvent, User
from app.services import barriers, historian, units as unitsvc
from app.timeutil import now
from tests.test_phase5 import act, env, good_gas, login  # noqa: F401


# ---------- historian ----------

def test_hot_afternoon_lowers_output():
    u = N(key="OM-GT3", rated_mw=25)
    t = now().replace(minute=0, second=0, microsecond=0)
    morning, afternoon = t.replace(hour=6), t.replace(hour=15)
    assert historian.ambient(afternoon) > historian.ambient(morning)
    avg = lambda h: sum(historian.value(u, "MW", h + timedelta(minutes=m), "Running") for m in range(0, 60, 5)) / 12
    assert avg(afternoon) < avg(morning)


def test_stopped_unit_makes_nothing():
    u = N(key="OM-GT3", rated_mw=25)
    assert historian.value(u, "MW", now(), "Outage") == 0
    assert historian.value(u, "EXH_SPREAD", now(), "Trip") == 0
    assert historian.value(u, "FG_P", now(), "Outage") < 1


def test_readings_are_repeatable():
    u = N(key="OM-GT3", rated_mw=25)
    t = now().replace(second=0, microsecond=0)
    assert historian.value(u, "EXH_T_AVG", t, "Running") == historian.value(u, "EXH_T_AVG", t, "Running")


def test_simulated_fault_rises():
    u = N(key="OM-GT4", rated_mw=25)
    t = now()
    assert historian.value(u, "EXH_SPREAD", t, "Running") > historian.value(u, "EXH_SPREAD", t - timedelta(days=4), "Running") + 5


def test_alarm_levels():
    assert historian.level("VIB_BRG1", 3) == "ok"
    assert historian.level("VIB_BRG1", 7.5) == "high"
    assert historian.level("VIB_BRG1", 12) == "highhigh"
    assert historian.level("FG_P", 15) == "low"


def test_sparkline_has_limit_line():
    pts = [(i, v) for i, v in enumerate([10, 12, 11, 15])]
    s = historian.sparkline(pts, limit=30)
    assert s["d"].startswith("M") and s["limit_y"] is not None and s["last"] == 15


# ---------- counters ----------

def unit(env) -> tuple:
    s = Session(env["engine"])
    return s, s.exec(select(Unit)).first(), s.exec(select(User).where(User.email == "ada@t.com")).one()


def test_start_counts_and_fired_hours_accrue(env):
    s, u, ada = unit(env)
    u.mode, u.fired_hours, u.starts = "Outage", 100, 5
    s.add(u); s.commit()
    unitsvc.set_mode(s, u, "Running", ada)
    assert u.starts == 6
    u.mode_since = now() - timedelta(hours=3)                 # pretend it ran for 3 hours
    unitsvc.set_mode(s, u, "Standby", ada)
    assert u.fired_hours == 103
    assert [e.to_mode for e in s.exec(select(UnitEvent)).all()] == ["Running", "Standby"]


def test_same_mode_does_nothing(env):
    s, u, ada = unit(env)
    assert unitsvc.set_mode(s, u, u.mode, ada) is None


def test_inspection_due_by_whichever_first(env):
    s, u, _ = unit(env)
    u.fired_hours, u.starts, u.next_insp_hours, u.next_insp_starts = 1000, 95, 8000, 100
    insp = unitsvc.inspection(u)
    assert insp["due_by"] == "starts" and insp["starts_left"] == 5


def test_trip_needs_a_note(env):
    ada = login("ada@t.com")
    ada.post("/live/unit/OM-GT3/mode", data={"mode": "Trip", "note": ""})
    s, u, _ = unit(env)
    assert u.mode == "Running"
    ada.post("/live/unit/OM-GT3/mode", data={"mode": "Trip", "note": "First-out: high exhaust spread"})
    s, u, _ = unit(env)
    assert u.mode == "Trip"


def test_viewer_cannot_change_mode(env):
    login("chi@t.com").post("/live/unit/OM-GT3/mode", data={"mode": "Outage"})
    s, u, _ = unit(env)
    assert u.mode == "Running"


# ---------- overrides ----------

def test_override_needs_second_person(env):
    ada, bayo = login("ada@t.com"), login("bayo@t.com")
    ada.post("/live/unit/OM-GT3/overrides", data={"system": "Trip bypass", "tag": "86G",
                                                   "reason": "Relay test during outage", "hours": "4"})
    with Session(env["engine"]) as s:
        o = s.exec(select(Override)).one()
        assert barriers.override_state(o) == "requested"
    ada.post(f"/live/overrides/{o.id}/approve")
    with Session(env["engine"]) as s:
        assert barriers.override_state(s.get(Override, o.id)) == "requested"     # same person refused
    bayo.post(f"/live/overrides/{o.id}/approve")
    with Session(env["engine"]) as s:
        assert barriers.override_state(s.get(Override, o.id)) == "active"
    bayo.post(f"/live/overrides/{o.id}/remove")
    with Session(env["engine"]) as s:
        assert barriers.override_state(s.get(Override, o.id)) == "removed"


def test_override_rules(env):
    ada = login("ada@t.com")
    ada.post("/live/unit/OM-GT3/overrides", data={"system": "Trip bypass", "reason": "short", "hours": "4"})
    ada.post("/live/unit/OM-GT3/overrides", data={"system": "Trip bypass", "reason": "Long enough reason", "hours": "500"})
    with Session(env["engine"]) as s:
        assert s.exec(select(Override)).first() is None


# ---------- barrier board ----------

def test_overdue_override_is_red(env):
    s, u, ada = unit(env)
    s.add(Override(unit_id=u.id, plant_id=u.plant_id, system="Fire and gas inhibit", reason="Calibration of detector",
                   requested_by=ada.id, approved_by=ada.id, approved_at=now() - timedelta(hours=5),
                   expires_at=now() - timedelta(hours=1)))
    s.commit()
    items = barriers.board(s, with_process=False)
    assert any(i.level == "red" and i.category == "Override overdue" for i in items)


def test_running_unit_with_unit_down_permit_is_red(env):
    ada = login("ada@t.com")
    ada.post("/permits", data={"job": "Replace igniter on GT3", "type": "CW", "department": "Mechanical",
                               "plant_id": "1", "unit_id": "1", "needs_unit_down": "on"})
    ada.post("/permits/1/unit-mode", data={"mode": "Outage"})
    act(ada, 1, "issue")
    ada.post("/live/unit/OM-GT3/mode", data={"mode": "Running"})       # someone starts the unit
    s, _, _ = unit(env)
    items = barriers.board(s, with_process=False)
    assert any(i.level == "red" and i.category == "Unit not down" for i in items)


def test_co2_inhibit_and_trip_with_live_work(env):
    ada, bayo = login("ada@t.com"), login("bayo@t.com")
    ada.post("/permits", data={"job": "Inspect enclosure", "type": "CW", "department": "Mechanical",
                               "plant_id": "1", "unit_id": "1", "co2_inhibited": "on"})
    act(ada, 1, "issue"); act(bayo, 1, "accept")
    ada.post("/live/unit/OM-GT3/mode", data={"mode": "Trip", "note": "Loss of flame"})
    s, _, _ = unit(env)
    cats = {i.category for i in barriers.board(s, with_process=False)}
    assert {"Fire protection inhibited", "Trip with work live"} <= cats


def test_live_pages_render(env):
    chi = login("chi@t.com")
    r = chi.get("/live")
    assert r.status_code == 200 and "Barrier board" in r.text and "OM-GT3" in r.text
    r = chi.get("/live/unit/OM-GT3")
    assert r.status_code == 200 and "Last 24 hours" in r.text and "<path d=\"M" in r.text
    assert "Request override" not in r.text                             # viewers see, cannot act
    assert chi.get("/live", headers={"HX-Request": "true"}).text.lstrip().startswith("<section class=\"kpis\"")


def test_permit_link_opens_drawer(env):
    ada = login("ada@t.com")
    ada.post("/permits", data={"job": "Inspect enclosure", "type": "CW", "department": "Mechanical", "plant_id": "1", "unit_id": "1"})
    assert 'hx-get="/permits/1"' in ada.get("/permits?open=1").text
