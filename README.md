# FIPL Dashboard

**One screen for permits, plant status and safety barriers. It sees the plant, predicts problems before they alarm, and keeps a tamper-evident record of every decision.**

Built for gas turbine power plants (Afam I, Omoku and Trans Amadi: 11 units, 430 MW), and designed to extend to oil and gas facilities.

> **Prototype.** This is an independent prototype by Jigsaw_Purple. It is not an official FIPL or Sahara Power Group system. All plant readings are **simulated** and all records shown are **sample data**. Nothing here comes from FIPL's control systems.

![Live board](docs/screenshots/live.png)

---

## Why it exists

Digital permit-to-work on its own is not new. Large vendors already sell it. The gap is everything **around** the permit. Major accident investigations (Piper Alpha, Texas City, Buncefield) keep finding the warning signs existed, but on different screens: a permit here, a bypassed alarm there, a shift log nobody read.

This project connects them:

| It... | How |
|---|---|
| **Sees** | Live status of every unit, plus a **barrier board** listing every weakened safety barrier right now: bypassed trips, inhibited fire and gas detection, overdue gas tests, units running while permits need them down |
| **Predicts** | Machine-learning health models learn each unit's normal and flag drift **before** the alarm, with days-to-alarm |
| **Enforces** | Permits cannot move forward unless the server checks pass: authorisation, isolations verified by a second person, gas tests, unit down |
| **Proves** | Every permit action is sealed in a signed hash chain. Editing history afterwards is detectable |
| **Accounts** | Gas released by maintenance (purges, vents, blowdowns) is recorded per permit, in methane and CO₂e, ready for MRV reporting |

---

## Features

### Permit to work
![Permit gates](docs/screenshots/permit-gates.png)

- Six permit types: hot work, cold work, electrical, confined space, work at height, excavation
- Full sign-off chain: raised, isolated, issued, active, suspended, handed back, closed
- **Gate panel:** every next step shows its checks (✓ or ✕). The server enforces exactly what the screen shows
  - Issuer and acceptor must hold a live **authorisation** for that permit type and plant
  - The acceptor cannot be the issuer
  - Every isolation is applied, then **verified by a different person**. Locks cannot come off while work is live
  - Gas tests are judged by the system (O₂, LEL, H₂S, CO limits; 0% LEL for hot work). A failed test during work **suspends the permit automatically**
  - Units that must be down are checked before issue
- Warnings for SIMOPS (hot work alongside other jobs) and shared lock numbers
- ML suggestion of the permit type from the job description

### Live
- Every unit: output, exhaust temperature and spread, bearing vibration, fuel gas pressure, against alarm limits. Refreshes every 15 seconds
- **Barrier board** of every weakened safety barrier, red or amber, with links to the record behind it
- **Overrides and bypasses register:** requested, approved by a second person, expiring. Past expiry it turns red
- Unit modes (running, standby, outage, trip) drive start and fired-hour counters and inspection tracking
- 24-hour trends on each unit page

### Predict
![Predict](docs/screenshots/predict.png)

- **Health models** (scikit-learn Ridge regression) for each unit and signal: learn normal for the ambient and load, measure the gap, fit the trend, project the alarm date
- Early warnings appear on the barrier board before the plant alarm fires
- **Capacity and lost generation:** ambient derate, units down, standby and running below capacity, valued in naira
- **Inspection forecast** from actual running hours and starts

### Emissions ledger
![Emissions](docs/screenshots/emissions.png)

- Permits that purge, vent or blow down gas are flagged automatically from the job description
- Release volume from pipe size, length and pressure (ideal gas law with Z factor) or a meter reading. Methane and CO₂e worked out with the full calculation stored
- Vented against flared: flaring cuts CO₂e about 9 times
- A gas-releasing permit cannot close until its release is recorded
- Monthly totals, biggest sources, CSV export for MRV reporting

### Security and audit
![Audit](docs/screenshots/audit.png)

- Argon2id passwords, roles (admin, lead, viewer), new accounts wait for approval
- CSRF tokens on every request, login lockout after 5 failures, strict Content-Security-Policy (no inline scripts)
- **Signed audit chain:** each permit event carries an HMAC-SHA256 seal linked to the one before
- **Daily anchors:** one line that fingerprints all history. Keep it outside the system, and later prove nothing was rewritten, even by someone with full server access
- Security log of sign-ins, failures, lockouts and blocked requests

---

## Tech stack

- **Backend:** Python 3.11, FastAPI, SQLModel, Alembic, SQLite
- **Frontend:** Jinja2 templates, HTMX, hand-written CSS ("Instrument" design system: neutral like ISA-101 control screens, colour only for status, dark and light themes). No JavaScript framework
- **ML:** scikit-learn, NumPy, pandas
- **Tests:** pytest (71 tests)

---

## Run it yourself (Windows PowerShell)

```powershell
git clone https://github.com/PurpleC-131/fipl-dashboard.git
cd fipl-dashboard
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Copy the settings template and fill in two secret keys:

```powershell
Copy-Item .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(48))"
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Paste the first into `SECRET_KEY` and the second into `AUDIT_KEY` in `.env`. Keep `AUDIT_KEY` safe: if it changes, permit histories will no longer verify.

Create the database and sample data:

```powershell
alembic upgrade head
python -m scripts.seed              # plants, units, permit types, sample equipment
python -m scripts.seed_units        # sample counters, mode history, overrides
python -m scripts.seed_emissions    # sample gas releases
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000 and sign up. **The first account becomes admin.** Everyone after that waits for an admin to approve them on the People page.

To try issue and accept, you need two accounts, each with an authorisation (People page). Sample data can be removed with `--remove` on `seed_units` and `seed_emissions`.

### Tests

```powershell
pytest -q
```

---

## Project layout

```
app/
  main.py              app setup, security headers, routers
  models.py            database tables
  security.py          CSRF, login lockout, security log
  auth.py              sign-in, roles
  services/
    workflow.py        the sign-off chain and its gates
    audit.py           signed hash chain and anchors
    gas.py             gas test limits
    emissions.py       release calculations and reporting
    historian.py       simulated plant historian (replace read_tag() to connect a real one)
    barriers.py        barrier board and overrides
    units.py           unit modes and counters
    predict.py         health models, capacity, inspection forecast
  routes/              pages and actions
  templates/           Jinja2 HTML
  static/              CSS and JS
scripts/               seeding, audit sealing and anchors, ML training
tests/                 pytest
docs/screenshots/
```

---

## Honest limits

- **Readings are simulated.** `services/historian.py` stands in for a plant historian (OSIsoft PI, GE Proficy). Connecting a real one means replacing `read_tag()` and reading through a **one-way** link out of the control network. The app never sends anything to plant equipment.
- **Health models learn from simulated data.** On real plant data they need a few weeks of clean history per unit.
- **Emissions** use default methane content (90%) and flare efficiency (98%), and leave out ethane and CO₂ in the feed gas. Real figures need FIPL gas analysis.
- **The naira value** of lost generation uses an example price. Set `ENERGY_PRICE_NGN_PER_MWH` in `.env`.
- **Login lockouts** are held in memory and reset when the server restarts.
- **SQLite** suits a prototype. Production would use Postgres with encrypted backups, MFA for issuers and admins, and HTTPS.

## Roadmap

- [x] Permit register, sign-off chain, gates, isolations, gas tests
- [x] Users, roles, authorisations matrix
- [x] Security hardening and signed audit trail
- [x] Emissions ledger
- [x] Live board, barrier board, overrides, simulated historian
- [x] Health models, capacity, inspection forecast
- [ ] Automation: trips suspend live permits, early warnings raise work requests, shift handover reports, WhatsApp and SMS alerts
- [ ] Click-to-isolate schematic
- [ ] Contractor competence passport
- [ ] Generic asset model for oil and gas sites
- [ ] Offline-first mobile use

---

## Licence

**All rights reserved.** You may view the code and run it on your own computer to evaluate it. Any other use (production, commercial, copying, modifying or redistributing) needs written permission. See [LICENSE](LICENSE). For permission, contact harrishart404@gmail.com.

Prototype by **Jigsaw_Purple** (Harris Hart).
