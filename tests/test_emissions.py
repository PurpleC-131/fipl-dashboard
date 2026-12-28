"""Emissions ledger tests: the physics, the close gate, recording, export and permissions."""
import pytest
from sqlmodel import Session, select

from app.models import EmissionEvent, Permit, PermitEvent
from app.services.audit import verify_chain
from app.services.emissions import compute, mass_balance, mentions_release, pipe_volume_sm3
from tests.test_phase5 import act, env, login  # noqa: F401  (env is a fixture)


# ---------- physics ----------

def test_pipe_volume_matches_hand_calculation():
    # 150 mm x 100 m at 25 barg, 30 C, Z=1: 1.767 m3 x 25.67 x 0.9505 = 43.1 Sm3
    v, _ = pipe_volume_sm3(150, 100, 25, 30, 1.0)
    assert v == pytest.approx(43.1, abs=0.1)


def test_lower_z_gives_more_gas():
    assert pipe_volume_sm3(150, 100, 50, 30, 0.9)[0] > pipe_volume_sm3(150, 100, 50, 30, 1.0)[0]


def test_vented_methane_and_co2e():
    mb = mass_balance(100, 0.9, "vented")
    assert mb["ch4_kg"] == pytest.approx(100 * 0.9 * 0.6785)
    assert mb["co2_kg"] == 0
    assert mb["co2e_kg"] == pytest.approx(mb["ch4_kg"] * 29.8)


def test_flaring_cuts_co2e_about_nine_times():
    vented = mass_balance(100, 0.9, "vented")["co2e_kg"]
    flared = mass_balance(100, 0.9, "flared")["co2e_kg"]
    assert 8 < vented / flared < 10


def test_bad_inputs_are_refused():
    _, problems = compute({"source": "purge", "method": "calculated", "diameter_mm": "abc", "length_m": "10", "pressure_barg": "5"})
    assert problems
    _, problems = compute({"source": "purge", "method": "measured", "volume_sm3": "-3"})
    assert problems
    _, problems = compute({"source": "purge", "method": "measured", "volume_sm3": "10", "ch4_pct": "150"})
    assert problems


def test_release_words_flag_the_permit():
    assert mentions_release("Purge fuel gas filter FG-201 before element change")
    assert mentions_release("Depressurise and vent metering skid")
    assert not mentions_release("Replace lube oil cooler gasket")


# ---------- workflow ----------

def raise_purge(c):
    r = c.post("/permits", data={"job": "Purge fuel gas line to GT3 before filter change", "type": "CW",
                                 "department": "Mechanical", "plant_id": "1", "unit_id": "1"})
    assert r.status_code == 200
    return 1


def get(env, pid=1):
    return Session(env["engine"]).get(Permit, pid)


def test_purge_job_is_flagged_automatically(env):
    raise_purge(login("ada@t.com"))
    assert get(env).releases_gas


def test_cannot_close_until_release_recorded(env):
    ada, bayo = login("ada@t.com"), login("bayo@t.com")
    raise_purge(ada)
    act(ada, 1, "issue"); act(bayo, 1, "accept"); act(bayo, 1, "handback")
    r = act(ada, 1, "close")
    assert "emissions ledger" in r.text and get(env).status == "handback"
    r = ada.post("/permits/1/emissions", data={"source": "purge", "disposal": "vented", "method": "calculated",
                                               "diameter_mm": "100", "length_m": "12", "pressure_barg": "25"})
    assert "Recorded in the emissions ledger" in r.text
    act(ada, 1, "close")
    assert get(env).status == "closed"


def test_no_release_declaration_satisfies_gate(env):
    ada, bayo = login("ada@t.com"), login("bayo@t.com")
    raise_purge(ada)
    act(ada, 1, "issue"); act(bayo, 1, "accept"); act(bayo, 1, "handback")
    ada.post("/permits/1/emissions", data={"source": "none"})
    act(ada, 1, "close")
    assert get(env).status == "closed"
    with Session(env["engine"]) as s:
        e = s.exec(select(EmissionEvent)).one()
        assert e.co2e_kg == 0 and e.method == "none"


def test_record_is_sealed_in_audit_chain(env):
    ada = login("ada@t.com")
    raise_purge(ada)
    act(ada, 1, "issue")
    ada.post("/permits/1/emissions", data={"source": "blowdown", "disposal": "flared", "method": "measured",
                                           "volume_sm3": "80", "evidence": "FQI-101 totaliser"})
    with Session(env["engine"]) as s:
        events = s.exec(select(PermitEvent)).all()
        assert any(e.sign == "emission recorded" and "flared" in e.remark for e in events)
        assert verify_chain(events)["ok"]


def test_not_recorded_before_issue(env):
    ada = login("ada@t.com")
    raise_purge(ada)
    r = ada.post("/permits/1/emissions", data={"source": "purge", "method": "measured", "volume_sm3": "5"})
    assert "once the permit is issued" in r.text


def test_viewer_cannot_record(env):
    ada, chi = login("ada@t.com"), login("chi@t.com")
    raise_purge(ada)
    act(ada, 1, "issue")
    chi.post("/permits/1/emissions", data={"source": "purge", "method": "measured", "volume_sm3": "5"})
    with Session(env["engine"]) as s:
        assert s.exec(select(EmissionEvent)).first() is None


def test_preview_shows_figures(env):
    ada = login("ada@t.com")
    raise_purge(ada)
    r = ada.post("/permits/1/emissions/preview", data={"source": "purge", "disposal": "vented", "method": "calculated",
                                                       "diameter_mm": "150", "length_m": "100", "pressure_barg": "25"})
    assert "43.1" in r.text and "CO₂e" in r.text


def test_ledger_page_and_csv_export(env):
    ada = login("ada@t.com")
    raise_purge(ada)
    act(ada, 1, "issue")
    ada.post("/permits/1/emissions", data={"source": "vent", "method": "measured", "volume_sm3": "10"})
    assert "Emissions ledger" in login("chi@t.com").get("/emissions").text      # viewers can see it
    r = ada.get("/emissions/export.csv")
    assert r.headers["content-type"].startswith("text/csv")
    lines = r.text.strip().splitlines()
    assert lines[1].startswith("record_id,release_date_utc,site")
    assert "UT-OMK-CW" in lines[2] and ",vent," in lines[2]
