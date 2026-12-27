"""Phase 5 tests: the sign-off chain, its safety gates and the sealed audit trail.

Each test gets a fresh, empty database in a temp folder, so your real fipl.db is never touched.
Run:  pytest -q
"""
from datetime import date, timedelta

import re

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, SQLModel, create_engine, select

from app.auth import hash_password
from app.db import get_session
from app.main import app
from app.models import Authorisation, Permit, PermitEvent, PermitType, Plant, Unit, User
from app.services.audit import verify_chain

PW = "correcthorse1"
TOKEN = re.compile(r'name="csrf_token" value="([^"]+)"')


def token_from(c, url="/login"):
    return TOKEN.search(c.get(url).text).group(1)


def login(email, password=PW):
    """Signs in like a browser: read the form's CSRF token, post it, then use the new session's token."""
    c = TestClient(app)
    r = c.post("/login", data={"email": email, "password": password, "csrf_token": token_from(c)},
               follow_redirects=False)
    assert r.status_code == 303, r.text[:300]
    c.headers["X-CSRF-Token"] = token_from(c, "/permits")    # what htmx sends on every request
    return c


@pytest.fixture()
def env(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}", connect_args={"check_same_thread": False})
    SQLModel.metadata.create_all(engine)

    def override():
        with Session(engine) as s:
            yield s
    app.dependency_overrides[get_session] = override

    with Session(engine) as s:
        plant = Plant(code="OMK", name="Omoku", location="Rivers", installed_mw=150, technology="GT", gas_source="x")
        s.add(plant); s.flush()
        s.add(Unit(key="OM-GT3", plant_id=plant.id, rated_mw=25, mode="Running"))
        s.add(PermitType(code="HW", label="Hot work", validity_hours=12, gas_test_required=True, hot_work=True))
        s.add(PermitType(code="EL", label="Electrical", validity_hours=12, isolation_required=True))
        s.add(PermitType(code="CW", label="Cold work", validity_hours=12))
        for name, email, role in [("Ada Issuer", "ada@t.com", "admin"), ("Bayo Acceptor", "bayo@t.com", "lead"),
                                  ("Chi Viewer", "chi@t.com", "viewer")]:
            s.add(User(full_name=name, email=email, role=role, password_hash=hash_password(PW)))
        s.commit()
        ids = {u.email: u.id for u in s.exec(select(User)).all()}
        until = date.today() + timedelta(days=365)
        for code in ("HW", "EL", "CW"):
            s.add(Authorisation(user_id=ids["ada@t.com"], type_code=code, capability="issue", valid_until=until))
            s.add(Authorisation(user_id=ids["ada@t.com"], type_code=code, capability="accept", valid_until=until))
            s.add(Authorisation(user_id=ids["bayo@t.com"], type_code=code, capability="accept", valid_until=until))
        s.commit()

    def client(email):
        return login(email)

    from app.security import reset_throttle
    reset_throttle()
    yield {"engine": engine, "client": client}
    app.dependency_overrides.clear()


def raise_permit(c, ptype, unit_down=False):
    data = {"job": "Test job on the unit", "type": ptype, "department": "Mechanical", "plant_id": "1", "unit_id": "1"}
    if unit_down:
        data["needs_unit_down"] = "on"
    r = c.post("/permits", data=data)
    assert r.status_code == 200 and "UT-OMK" in r.text, r.text[:400]
    return 1 if ptype else None


def permit(env, pid=1) -> Permit:
    s = Session(env["engine"])
    return s.get(Permit, pid)


def act(c, pid, key, remark=""):
    return c.post(f"/permits/{pid}/action/{key}", data={"remark": remark})


def good_gas(c, pid):
    return c.post(f"/permits/{pid}/gas-tests", data={"o2": "20.9", "lel": "0", "h2s": "0", "co": "0"})


# ---------- gates ----------

def test_hot_work_needs_gas_test_before_issue(env):
    ada = env["client"]("ada@t.com")
    raise_permit(ada, "HW")
    r = act(ada, 1, "issue")
    assert "Not done" in r.text and "gas test" in r.text.lower()
    assert permit(env).status == "raised"
    good_gas(ada, 1)
    act(ada, 1, "issue")
    assert permit(env).status == "issued"
    assert permit(env).issuer == "Ada Issuer"


def test_hot_work_any_lel_fails(env):
    ada = env["client"]("ada@t.com")
    raise_permit(ada, "HW")
    r = ada.post("/permits/1/gas-tests", data={"o2": "20.9", "lel": "3", "h2s": "0", "co": "0"})
    assert "FAILED" in r.text
    assert act(ada, 1, "issue").text.count("Not done") == 1


def test_issuer_cannot_accept_own_permit(env):
    ada, bayo = env["client"]("ada@t.com"), env["client"]("bayo@t.com")
    raise_permit(ada, "CW")
    act(ada, 1, "issue")
    r = act(ada, 1, "accept")
    assert "different person" in r.text and permit(env).status == "issued"
    act(bayo, 1, "accept")
    assert permit(env).status == "active"


def test_unauthorised_person_cannot_issue(env):
    bayo = env["client"]("bayo@t.com")        # Bayo can accept but holds no issue authorisation
    raise_permit(bayo, "CW")
    r = act(bayo, 1, "issue")
    assert "no live issue authorisation" in r.text and permit(env).status == "raised"


def test_isolation_needs_second_person_to_verify(env):
    ada, bayo = env["client"]("ada@t.com"), env["client"]("bayo@t.com")
    raise_permit(ada, "EL")
    assert "Not done" in act(ada, 1, "issue").text           # no isolation points yet
    ada.post("/permits/1/isolations", data={"point": "GT3 11 kV breaker racked out", "lock_no": "L-101"})
    ada.post("/permits/1/isolations/1/apply")
    r = ada.post("/permits/1/isolations/1/verify")
    assert "second person" in r.text.lower()
    bayo.post("/permits/1/isolations/1/verify")
    act(ada, 1, "issue")
    assert permit(env).status == "issued"


def test_isolation_cannot_be_removed_while_work_is_live(env):
    ada, bayo = env["client"]("ada@t.com"), env["client"]("bayo@t.com")
    raise_permit(ada, "EL")
    ada.post("/permits/1/isolations", data={"point": "Breaker out", "lock_no": "L-1"})
    ada.post("/permits/1/isolations/1/apply"); bayo.post("/permits/1/isolations/1/verify")
    act(ada, 1, "issue"); act(bayo, 1, "accept")
    r = ada.post("/permits/1/isolations/1/remove")
    assert "Hand back first" in r.text
    act(bayo, 1, "handback")
    assert "Not done" in act(ada, 1, "close").text             # lock still on
    ada.post("/permits/1/isolations/1/remove")
    act(ada, 1, "close")
    p = permit(env)
    assert p.status == "closed" and p.closed_at is not None


def test_unit_must_be_down(env):
    ada = env["client"]("ada@t.com")
    raise_permit(ada, "CW", unit_down=True)
    assert "Outage or Standby" in act(ada, 1, "issue").text
    ada.post("/permits/1/unit-mode", data={"mode": "Outage"})
    act(ada, 1, "issue")
    assert permit(env).status == "issued"


def test_failed_gas_test_during_work_suspends_automatically(env):
    ada, bayo = env["client"]("ada@t.com"), env["client"]("bayo@t.com")
    raise_permit(ada, "HW")
    good_gas(ada, 1); act(ada, 1, "issue"); act(bayo, 1, "accept")
    assert permit(env).status == "active"
    r = ada.post("/permits/1/gas-tests", data={"o2": "18.0", "lel": "0", "h2s": "0", "co": "0"})
    assert "suspended automatically" in r.text
    assert permit(env).status == "suspended"


def test_cancel_and_suspend_need_a_reason(env):
    ada = env["client"]("ada@t.com")
    raise_permit(ada, "CW")
    assert "reason" in act(ada, 1, "cancel").text.lower()
    act(ada, 1, "cancel", "Job moved to next outage")
    assert permit(env).status == "cancelled"


def test_status_cannot_be_forced_through_edit(env):
    ada = env["client"]("ada@t.com")
    raise_permit(ada, "CW")
    ada.post("/permits/1", data={"job": "Test job edited", "department": "Mechanical", "status": "closed"})
    assert permit(env).status == "raised"


def test_details_frozen_after_issue(env):
    ada = env["client"]("ada@t.com")
    raise_permit(ada, "CW")
    act(ada, 1, "issue")
    r = ada.post("/permits/1", data={"job": "Sneaky change", "department": "Mechanical"})
    assert "frozen" in r.text and permit(env).job == "Test job on the unit"


def test_viewer_cannot_act(env):
    ada, chi = env["client"]("ada@t.com"), env["client"]("chi@t.com")
    raise_permit(ada, "CW")
    r = act(chi, 1, "issue")
    assert r.status_code in (403, 200) and permit(env).status == "raised"


# ---------- audit trail ----------

def test_chain_is_sealed_and_detects_tampering(env):
    ada, bayo = env["client"]("ada@t.com"), env["client"]("bayo@t.com")
    raise_permit(ada, "CW")
    act(ada, 1, "issue"); act(bayo, 1, "accept"); act(bayo, 1, "handback"); act(ada, 1, "close")
    with Session(env["engine"]) as s:
        events = s.exec(select(PermitEvent).order_by(PermitEvent.id)).all()
        assert len(events) == 5 and all(e.hash for e in events)
        assert verify_chain(events)["ok"]
        events[1].remark = "Edited later by someone"        # tamper with one old entry
        s.add(events[1]); s.commit()
        result = verify_chain(s.exec(select(PermitEvent)).all())
        assert not result["ok"] and result["broken_at"].id == events[1].id
    assert "Chain broken" in ada.get("/permits/1").text
