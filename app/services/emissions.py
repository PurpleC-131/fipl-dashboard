"""Emissions ledger: how much gas each job released, in methane and CO2-equivalent.

The physics, step by step (every number is shown in calc_note so an auditor can redo it):

1. Volume of gas trapped in the pipe section at site conditions
       V_pipe = pi/4 x diameter^2 x length                         (m3)
2. Convert to standard conditions (15 C, 101.325 kPa) with the gas law
       V_std = V_pipe x (P_abs / P_std) x (T_std / T_site) / Z
   P_abs = gauge pressure + 1.01325 bar. Z is the compressibility factor (1.0 = ideal gas;
   real natural gas at 30-70 barg is about 0.85-0.93, so a lower Z gives a bigger, safer estimate).
3. Methane mass = V_std x methane fraction x 0.6785 kg/Sm3 (density of methane at 15 C)
4. If vented: all that methane reaches the air.
   If flared: 98% is burned (destruction efficiency), 2% slips through unburned.
   Burned methane becomes CO2: 44.01 / 16.04 = 2.744 kg CO2 per kg CH4.
5. CO2-equivalent = methane x GWP + CO2.  GWP100 of fossil methane = 29.8 (IPCC AR6).
   Methane traps about 30 times more heat than CO2 over 100 years, which is why venting
   matters so much more than flaring.

Simplifications (stated in every export): other hydrocarbons (ethane, propane) are not counted,
and CO2 already in the gas is not added. Both make the figure slightly low.
"""
import csv
import io
import math
from collections import defaultdict
from datetime import datetime, timezone

from sqlmodel import Session, col, select

from app.models import EmissionEvent, Permit
from app.timeutil import now, to_plant

P_STD_BAR = 1.01325
T_STD_K = 288.15
CH4_DENSITY = 0.6785        # kg per standard m3 at 15 C
CO2_PER_CH4 = 44.01 / 16.04
FLARE_EFFICIENCY = 0.98
GWP_CH4 = 29.8
DEFAULT_CH4_FRACTION = 0.90

SOURCES = {"purge": "Purge", "vent": "Vent", "blowdown": "Blowdown", "depressurise": "Depressurise",
           "leak": "Leak found", "none": "No release occurred"}
DISPOSALS = {"vented": "Vented to air", "flared": "Flared"}
METHODS = {"calculated": "Calculated from pipe size", "measured": "Measured (meter or flow)", "none": "None"}
RELEASE_WORDS = ("purg", "vent", "blowdown", "blow down", "blow-down", "depressur", "degas", "de-gas", "bleed")


def mentions_release(text: str) -> bool:
    t = (text or "").lower()
    return any(w in t for w in RELEASE_WORDS)


def pipe_volume_sm3(diameter_mm: float, length_m: float, pressure_barg: float,
                    temp_c: float = 30.0, z: float = 1.0) -> tuple[float, str]:
    d = diameter_mm / 1000
    v_pipe = math.pi / 4 * d * d * length_m
    p_abs = pressure_barg + P_STD_BAR
    t_site = temp_c + 273.15
    v_std = v_pipe * (p_abs / P_STD_BAR) * (T_STD_K / t_site) / z
    note = (f"Pipe {diameter_mm:g} mm x {length_m:g} m = {v_pipe:.3f} m3; "
            f"x ({p_abs:.2f}/{P_STD_BAR} bar) x ({T_STD_K}/{t_site:.2f} K) / Z {z:g} = {v_std:.1f} Sm3")
    return v_std, note


def mass_balance(volume_sm3: float, ch4_fraction: float, disposal: str) -> dict:
    ch4_total = volume_sm3 * ch4_fraction * CH4_DENSITY
    if disposal == "flared":
        ch4 = ch4_total * (1 - FLARE_EFFICIENCY)
        co2 = ch4_total * FLARE_EFFICIENCY * CO2_PER_CH4
        note = (f"{volume_sm3:.1f} Sm3 x {ch4_fraction:.0%} CH4 x {CH4_DENSITY} = {ch4_total:.1f} kg CH4; "
                f"flared at {FLARE_EFFICIENCY:.0%}: {ch4:.2f} kg CH4 slips, {co2:.1f} kg CO2 formed")
    else:
        ch4, co2 = ch4_total, 0.0
        note = f"{volume_sm3:.1f} Sm3 x {ch4_fraction:.0%} CH4 x {CH4_DENSITY} = {ch4:.1f} kg CH4 vented"
    co2e = ch4 * GWP_CH4 + co2
    note += f"; CO2e = {ch4:.2f} x {GWP_CH4} + {co2:.1f} = {co2e:.1f} kg"
    return {"ch4_kg": ch4, "co2_kg": co2, "co2e_kg": co2e, "note": note}


def _num(form, key, default=None):
    raw = (form.get(key) or "").strip()
    if raw == "":
        return default
    try:
        return float(raw)
    except ValueError:
        return "bad"


def compute(form) -> tuple[dict, list]:
    """Reads the release form and works out the figures. Returns (values, problems)."""
    problems = []
    source = form.get("source", "purge")
    disposal = form.get("disposal", "vented")
    method = form.get("method", "calculated")
    if source not in SOURCES:
        problems.append("Choose what kind of release it was.")
    if disposal not in DISPOSALS:
        problems.append("Choose vented or flared.")
    frac = _num(form, "ch4_pct", DEFAULT_CH4_FRACTION * 100)
    if frac == "bad" or not (1 <= frac <= 100):
        problems.append("Methane content must be a percentage between 1 and 100.")
        frac = DEFAULT_CH4_FRACTION * 100
    frac = frac / 100

    if source == "none":
        return {"source": "none", "disposal": "vented", "method": "none", "volume_sm3": 0.0,
                "ch4_fraction": frac, "ch4_kg": 0.0, "co2_kg": 0.0, "co2e_kg": 0.0,
                "calc_note": "Declared: no gas was released by this work."}, problems

    if method == "measured":
        vol = _num(form, "volume_sm3")
        if vol in (None, "bad") or vol <= 0:
            problems.append("Enter the measured volume in standard m3.")
            vol = 0.0
        calc = f"Measured volume {vol:g} Sm3"
    elif method == "calculated":
        d, length, p = _num(form, "diameter_mm"), _num(form, "length_m"), _num(form, "pressure_barg")
        t = _num(form, "temp_c", 30.0)
        z = _num(form, "z", 1.0)
        bad = [n for n, v in (("diameter", d), ("length", length), ("pressure", p)) if v in (None, "bad") or v < 0]
        if bad or not d or not length:
            problems.append("Enter pipe inside diameter (mm), length (m) and pressure (barg).")
            return {}, problems
        if t == "bad" or not (-20 <= t <= 300):
            problems.append("Gas temperature looks wrong (use degrees C).")
            t = 30.0
        if z == "bad" or not (0.5 <= z <= 1.1):
            problems.append("Z (compressibility) should be between 0.5 and 1.1. Use 1.0 if unsure.")
            z = 1.0
        if d > 2000 or length > 50000 or p > 300:
            problems.append("Those pipe figures look too large. Check the units (mm, m, barg).")
        vol, calc = pipe_volume_sm3(d, length, p, t, z)
    else:
        problems.append("Choose how the volume was found.")
        return {}, problems

    mb = mass_balance(vol, frac, disposal)
    return {"source": source, "disposal": disposal, "method": method, "volume_sm3": vol,
            "ch4_fraction": frac, "ch4_kg": mb["ch4_kg"], "co2_kg": mb["co2_kg"], "co2e_kg": mb["co2e_kg"],
            "calc_note": f"{calc}. {mb['note']}"}, problems


def needs_record(permit: Permit) -> bool:
    return permit.releases_gas and not permit.emissions


def awaiting(session: Session, plant_id=None) -> list:
    """Permits that vent gas, are handed back or closed, and still have no emission record."""
    q = select(Permit).where(Permit.releases_gas == True,  # noqa: E712
                             col(Permit.status).in_(("handback", "closed", "active", "suspended")))
    if plant_id:
        q = q.where(Permit.plant_id == plant_id)
    rows = session.exec(q).all()
    return [p for p in rows if not p.emissions]


# ---------------------------------------------------------------- reporting

def month_key(dt) -> str:
    return to_plant(dt).strftime("%Y-%m")


def summary(session: Session, plant_id=None) -> dict:
    q = select(EmissionEvent).order_by(col(EmissionEvent.released_at).desc())
    if plant_id:
        q = q.where(EmissionEvent.plant_id == plant_id)
    rows = session.exec(q).all()
    this_month = month_key(now())
    months = defaultdict(lambda: {"ch4": 0.0, "co2e": 0.0, "n": 0, "vented": 0.0, "flared": 0.0})
    by_source = defaultdict(float)
    by_equipment = defaultdict(lambda: {"co2e": 0.0, "n": 0, "label": ""})
    for e in rows:
        m = months[month_key(e.released_at)]
        m["ch4"] += e.ch4_kg
        m["co2e"] += e.co2e_kg
        m["n"] += 1 if e.source != "none" else 0
        m[e.disposal] += e.co2e_kg
        by_source[e.source] += e.co2e_kg
        if e.source != "none":
            key = e.equipment.tag if e.equipment else (e.unit.key if e.unit else e.plant.name)
            by_equipment[key]["co2e"] += e.co2e_kg
            by_equipment[key]["n"] += 1
    month_list = sorted(months.items(), reverse=True)[:12]
    peak = max((m["co2e"] for _, m in month_list), default=0) or 1
    top = sorted(by_equipment.items(), key=lambda kv: kv[1]["co2e"], reverse=True)[:8]
    cur = months.get(this_month, {"ch4": 0.0, "co2e": 0.0, "n": 0})
    total_co2e = sum(e.co2e_kg for e in rows)
    vented_share = (sum(e.co2e_kg for e in rows if e.disposal == "vented") / total_co2e) if total_co2e else 0
    return {"rows": rows, "months": month_list, "peak": peak, "top": top,
            "by_source": sorted(by_source.items(), key=lambda kv: kv[1], reverse=True),
            "this_month": cur, "vented_share": vented_share}


EXPORT_COLUMNS = ["record_id", "release_date_utc", "site", "unit", "equipment_tag", "source_type",
                  "permit_code", "disposal", "quantification_method", "volume_sm3", "ch4_mol_fraction",
                  "ch4_kg", "co2_kg", "co2e_kg", "gwp_ch4", "calculation", "evidence", "recorded_by",
                  "recorded_at_utc"]


def to_csv(rows) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["# FIPL Dashboard emissions ledger. Prototype data. Standard conditions 15 C, 101.325 kPa. "
                f"GWP100 CH4 = {GWP_CH4} (IPCC AR6). Flare destruction efficiency {FLARE_EFFICIENCY:.0%}. "
                "Ethane and heavier hydrocarbons and CO2 in the feed gas are not included."])
    w.writerow(EXPORT_COLUMNS)

    def utc(dt):
        return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M")

    for e in rows:
        w.writerow([e.id, utc(e.released_at), e.plant.name if e.plant else "", e.unit.key if e.unit else "",
                    e.equipment.tag if e.equipment else "", e.source, e.permit.code if e.permit else "",
                    e.disposal, e.method, f"{e.volume_sm3:.2f}", f"{e.ch4_fraction:.3f}", f"{e.ch4_kg:.3f}",
                    f"{e.co2_kg:.3f}", f"{e.co2e_kg:.2f}", GWP_CH4, e.calc_note, e.evidence,
                    e.recorder.full_name if e.recorder else "", utc(e.recorded_at)])
    return buf.getvalue()
