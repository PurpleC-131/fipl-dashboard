"""Simulated plant historian.

Real plants record every sensor every second in a historian (OSIsoft PI, GE Proficy and so on).
FIPL's is not connected, so this module stands in for it: it produces believable readings for
every unit, for any moment, from a few rules of gas turbine behaviour. Later, read_tag() is the
one function that changes to read the real historian through a one-way connection.

Rules used (simplified, clearly a simulation):
- Ambient temperature follows a Niger Delta day: about 27.5 C average, coolest near 06:00,
  hottest near 15:00, swing of about +/- 3.5 C.
- Gas turbines lose about 0.6% of output per degree C above 15 C (hot air is thinner).
- Exhaust temperature rises with load and with ambient.
- Readings carry small random noise, the same every time for the same minute (so trends are stable).
- Two SIMULATED FAULTS are built in for demonstration: a rising exhaust temperature spread on
  OM-GT4 (a combustion problem) and creeping bearing vibration on TA-GT6. Phase 7 will teach the
  system to spot these before they hit the alarm limit.
"""
import hashlib
import math
import random
from bisect import bisect_right
from datetime import timedelta

from app.timeutil import now, to_plant

TAGS = {
    #  key          label                          unit    high   high-high   low
    "MW":         ("Output",                       "MW",   None,  None,       None),
    "AMB_T":      ("Ambient temperature",          "°C",   None,  None,       None),
    "EXH_T_AVG":  ("Exhaust temperature, average", "°C",   560,   580,        None),
    "EXH_SPREAD": ("Exhaust temperature spread",   "°C",   30,    45,         None),
    "VIB_BRG1":   ("Bearing 1 vibration",          "mm/s", 7.1,   11.0,       None),
    "FG_P":       ("Fuel gas pressure",            "barg", None,  None,       18),
}
LIVE_TAGS = ("MW", "EXH_T_AVG", "EXH_SPREAD", "VIB_BRG1", "FG_P")

# (tag, days ago it started, increase per day). Moves with today, so the demo always looks recent.
FAULTS = {
    "OM-GT4": ("EXH_SPREAD", 4.0, 2.8),     # rising, just under the 30 C alarm: Phase 7 should catch it early
    "TA-GT6": ("VIB_BRG1", 6.0, 0.85),      # has just crossed the 7.1 mm/s alarm
}


def _noise(*key, scale=1.0) -> float:
    seed = int(hashlib.md5("|".join(map(str, key)).encode()).hexdigest()[:12], 16)
    return random.Random(seed).gauss(0, 1) * scale


def _profile(unit) -> dict:
    big = unit.rated_mw >= 100                      # Afam GT13E2 vs 25 MW Nuovo Pignone units
    return {"exh": 515 if big else 495, "fgp": 28.0 if big else 24.0,
            "load": 0.80 + (int(hashlib.md5(unit.key.encode()).hexdigest()[:4], 16) % 15) / 100}


def ambient(t) -> float:
    local = to_plant(t)
    h = local.hour + local.minute / 60
    return 27.5 + 3.5 * math.sin((h - 9) / 24 * 2 * math.pi) + _noise("amb", local.strftime("%Y%m%d%H"), scale=0.4)


def value(unit, tag: str, t, mode: str) -> float:
    minute = to_plant(t).strftime("%Y%m%d%H%M")
    amb = ambient(t)
    if tag == "AMB_T":
        return round(amb, 1)
    p = _profile(unit)
    running = mode == "Running"
    if tag == "MW":
        if not running:
            return 0.0
        wander = 0.04 * math.sin(t.timestamp() / 5400 + len(unit.key))   # slow dispatch changes
        derate = 1 - 0.006 * (amb - 15)
        return round(max(0.0, unit.rated_mw * min(1.0, p["load"] + wander) * derate + _noise(unit.key, tag, minute, scale=0.25)), 1)
    if tag == "FG_P":
        if mode == "Outage":
            return round(abs(_noise(unit.key, tag, minute, scale=0.05)), 2)
        return round(p["fgp"] + _noise(unit.key, tag, minute, scale=0.25), 2)
    if not running:
        return {"EXH_T_AVG": round(amb + 8, 1), "EXH_SPREAD": 0.0, "VIB_BRG1": round(abs(_noise(unit.key, tag, minute, scale=0.05)), 2)}[tag]

    base = {"EXH_T_AVG": p["exh"] + 0.6 * (amb - 27.5), "EXH_SPREAD": 16.0, "VIB_BRG1": 2.6}[tag]
    scale = {"EXH_T_AVG": 1.5, "EXH_SPREAD": 1.2, "VIB_BRG1": 0.18}[tag]
    fault = FAULTS.get(unit.key)
    if fault and fault[0] == tag:
        started = now() - timedelta(days=fault[1])
        days = (t - started).total_seconds() / 86400
        if days > 0:
            base += fault[2] * days
    v = base + _noise(unit.key, tag, minute, scale=scale)
    return round(max(0.0, v), 2 if tag == "VIB_BRG1" else 1)


def _mode_at(timeline, t) -> str:
    times = [x[0] for x in timeline]
    i = bisect_right(times, t) - 1
    return timeline[max(i, 0)][1]


def read_tag(unit, tag: str, t=None, mode=None) -> float:
    """THE function to replace with a real historian read later."""
    return value(unit, tag, t or now(), mode or unit.mode)


def snapshot(unit) -> dict:
    t = now()
    return {tag: read_tag(unit, tag, t) for tag in ("AMB_T",) + LIVE_TAGS}


def series(unit, tag: str, timeline, hours: int = 24, step_min: int = 10) -> list:
    """[(time, value)] over the last `hours`, using the unit's real mode history."""
    end = now().replace(second=0, microsecond=0)
    start = end - timedelta(hours=hours)
    out = []
    t = start
    while t <= end:
        out.append((t, value(unit, tag, t, _mode_at(timeline, t))))
        t += timedelta(minutes=step_min)
    return out


def level(tag: str, v: float) -> str:
    """ok, high, highhigh or low against the alarm limits."""
    _l, _u, hi, hh, lo = TAGS[tag]
    if hh is not None and v >= hh:
        return "highhigh"
    if hi is not None and v >= hi:
        return "high"
    if lo is not None and v <= lo:
        return "low"
    return "ok"


def sparkline(points: list, width=220, height=44, limit=None, pad=3) -> dict:
    """SVG path data for a small trend line (drawn server-side: no chart library needed)."""
    if not points:
        return {"d": "", "w": width, "h": height, "limit_y": None}
    vals = [v for _, v in points]
    lo, hi = min(vals), max(vals)
    if limit is not None:
        hi = max(hi, limit)
    span = (hi - lo) or 1
    n = len(points) - 1 or 1

    def y(v):
        return round(height - pad - (v - lo) / span * (height - 2 * pad), 1)

    d = " ".join(f"{'M' if i == 0 else 'L'}{round(i / n * width, 1)},{y(v)}" for i, (_, v) in enumerate(points))
    return {"d": d, "w": width, "h": height, "limit_y": y(limit) if limit is not None else None,
            "min": lo, "max": max(vals), "last": vals[-1]}
