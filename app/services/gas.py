"""Gas test limits and evaluation. The server decides pass or fail; people never tick a box for it."""
from datetime import timedelta
from typing import Optional

from app.models import GasTest, Permit

O2_MIN, O2_MAX = 19.5, 23.5        # % vol
LEL_MAX = 10.0                     # % LEL, general work
LEL_MAX_HOT = 0.0                  # % LEL, hot work: no flammable gas at all
H2S_MAX = 10.0                     # ppm
CO_MAX = 25.0                      # ppm
VALID_HOURS = 4                    # a passing test covers the next 4 hours


def problems(o2: float, lel: float, h2s: float, co: float, hot_work: bool) -> list[str]:
    out = []
    if not (O2_MIN <= o2 <= O2_MAX):
        out.append(f"O2 {o2:g}% outside {O2_MIN:g} to {O2_MAX:g}%")
    lel_max = LEL_MAX_HOT if hot_work else LEL_MAX
    if lel > lel_max:
        out.append(f"LEL {lel:g}% above {lel_max:g}%" + (" (hot work)" if hot_work else ""))
    if h2s > H2S_MAX:
        out.append(f"H2S {h2s:g} ppm above {H2S_MAX:g} ppm")
    if co > CO_MAX:
        out.append(f"CO {co:g} ppm above {CO_MAX:g} ppm")
    return out


def latest_test(permit: Permit) -> Optional[GasTest]:
    tests = sorted(permit.gas_tests, key=lambda t: t.id or 0)
    return tests[-1] if tests else None


def valid_until(test: GasTest):
    return test.at + timedelta(hours=VALID_HOURS)
