"""Builds data/train.csv for the permit-type model from three sources.

1. data/starter_permits.csv  Hand-written gas-turbine examples (labelled by hand).
2. data/raw/*.csv            Public data, e.g. OSHA Severe Injury Reports. Labelled automatically by
                             keyword rules (weak supervision). Only rows matching exactly ONE permit
                             type are kept, so unclear rows never teach the model the wrong thing.
3. The app database          Real permits raised in FIPL Dashboard, labelled by the person who raised them.

Run:  python -m scripts.build_dataset
"""
import csv
import random
import re
import sys
from collections import Counter
from pathlib import Path

DATA = Path("data")
RAW = DATA / "raw"
OUT = DATA / "train.csv"
PER_TYPE_CAP = 1500          # keeps one huge class from drowning the others
MIN_LEN = 30

# Keyword rules used to label public data. Order does not matter: a row is kept only if
# exactly one type matches. Words describe the TASK being done, which decides the permit.
RULES = {
    "CS": r"confined space|tank entry|entered (?:the |a )?(?:tank|vessel|silo|pit|manhole|sewer|vault)|"
          r"inside (?:the |a |an )?(?:tank|vessel|silo|boiler|vault|manhole)|manhole|silo|sewer line",
    "EX": r"trench|excavat|digging|dug a|backhoe|cave-in|cave in|shoring",
    "HW": r"weld|cutting torch|torch cut|oxy-?acetylene|grind|grinder|braz|solder|plasma cut|hot work",
    "EL": r"energi[sz]ed|electrocut|electrical shock|electric shock|arc flash|breaker|switchgear|"
          r"live wire|high voltage|\b\d{3,5} ?volts?\b|electrical panel|transformer",
    "WH": r"ladder|scaffold|roof|fell from|aerial lift|scissor lift|boom lift|elevated platform|"
          r"fell approximately \d+ (?:feet|ft)|fall protection|harness",
}
COMPILED = {code: re.compile(pattern, re.I) for code, pattern in RULES.items()}


def weak_label(text: str):
    hits = [code for code, rx in COMPILED.items() if rx.search(text)]
    return hits[0] if len(hits) == 1 else None


def read_csv_any(path: Path):
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            with path.open(newline="", encoding=enc) as f:
                return list(csv.DictReader(f))
        except UnicodeDecodeError:
            continue
    return []


def text_column(fieldnames):
    lowered = {name.lower(): name for name in fieldnames or []}
    for key in ("narrative", "description", "job", "text", "problem", "work"):
        for low, original in lowered.items():
            if key in low:
                return original
    return None


def load_starter():
    rows = read_csv_any(DATA / "starter_permits.csv")
    return [{"text": r["job"].strip(), "type": r["type"].strip(), "source": "starter"} for r in rows]


def load_public():
    out = []
    for path in sorted(RAW.glob("*.csv")):
        rows = read_csv_any(path)
        col = text_column(rows[0].keys()) if rows else None
        if not col:
            print(f"  skipped {path.name}: no narrative/description column found")
            continue
        kept = 0
        for r in rows:
            text = " ".join(str(r.get(col) or "").split())
            if len(text) < MIN_LEN:
                continue
            label = weak_label(text)
            if label:
                out.append({"text": text[:600], "type": label, "source": f"public:{path.stem}"})
                kept += 1
        print(f"  {path.name}: {len(rows)} rows read, {kept} labelled by rules (column '{col}')")
    return out


def load_app_permits():
    try:
        from sqlmodel import Session, select
        from app.db import engine
        from app.models import Permit
        with Session(engine) as s:
            return [{"text": p.job, "type": p.type, "source": "fipl"} for p in s.exec(select(Permit)).all()]
    except Exception as exc:                      # the database is optional at this stage
        print(f"  app permits skipped: {exc}")
        return []


def cap_per_type(rows, cap, seed=42):
    random.Random(seed).shuffle(rows)
    counts, kept = Counter(), []
    for r in rows:
        if counts[r["type"]] < cap:
            kept.append(r)
            counts[r["type"]] += 1
    return kept


def main():
    print("Building training data")
    starter = load_starter()
    public = cap_per_type(load_public(), PER_TYPE_CAP)
    fipl = load_app_permits()
    rows = starter + public + fipl
    if not rows:
        sys.exit("No data found. Is data/starter_permits.csv present?")
    with OUT.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["text", "type", "source"])
        w.writeheader()
        w.writerows(rows)
    by_source = Counter(r["source"].split(":")[0] for r in rows)
    by_type = Counter(r["type"] for r in rows)
    print(f"Wrote {len(rows)} rows to {OUT}")
    print("  by source:", dict(by_source))
    print("  by type:  ", dict(sorted(by_type.items())))


if __name__ == "__main__":
    main()
