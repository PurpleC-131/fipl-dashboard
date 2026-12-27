"""Seals or upgrades the audit trail.

- Events with no seal yet (written before Phase 5) are sealed.
- Events sealed in Phase 5 (plain SHA-256) are first CHECKED with the old method. Only if the
  whole chain is intact is it re-sealed with the signed (HMAC) method. A chain that is already
  broken is left alone and reported, so an upgrade can never hide tampering.

Safe to run more than once.  Run:  python -m scripts.seal_audit
"""
import hmac

from sqlmodel import Session, select

from app.db import engine
from app.models import Permit
from app.services.audit import PREFIX, digest, legacy_digest, verify_chain


def legacy_intact(events) -> bool:
    prev = None
    for e in events:
        if e.hash is None or e.hash.startswith(PREFIX):
            return True          # reached unsealed or already-upgraded events
        if e.prev_hash != prev or not hmac.compare_digest(legacy_digest(prev, e), e.hash):
            return False
        prev = e.hash
    return True


def main():
    resealed, refused = 0, []
    with Session(engine) as session:
        for permit in session.exec(select(Permit)).all():
            events = sorted(permit.events, key=lambda x: x.id)
            if not events or verify_chain(events)["ok"] and all(e.hash for e in events):
                continue
            if not legacy_intact(events):
                refused.append(permit.code)
                continue
            prev = None
            for e in events:
                e.at = e.at.replace(microsecond=0)
                e.prev_hash = prev
                e.hash = digest(prev, e)
                session.add(e)
                prev = e.hash
                resealed += 1
        session.commit()
        broken = [p.code for p in session.exec(select(Permit)).all() if not verify_chain(p.events)["ok"]]
    print(f"Sealed or upgraded {resealed} event(s).")
    if refused:
        print("NOT upgraded, old chain already broken:", ", ".join(refused))
    print("All chains intact." if not broken else f"Broken: {', '.join(broken)}")


if __name__ == "__main__":
    main()
