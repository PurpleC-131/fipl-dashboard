"""Tamper-evident audit trail, signed.

Each permit event stores a seal: HMAC-SHA256 of its own contents plus the previous event's seal.
- Change any past event (even one letter) and its seal no longer matches: the chain breaks.
- HMAC needs AUDIT_KEY. Someone who can edit the database but does not have the key cannot
  produce valid seals, so they cannot quietly rebuild the whole chain either.
- Anchors close the last gap (someone who has BOTH the database and the key): once a day the
  app prints one short fingerprint of every chain head. Keep that line outside the system
  (WhatsApp it to yourself, email it, print it). Later, pasting it back proves nothing written
  before that moment was changed.

Seals look like "h1:<64 hex>". "h1" is the method version, so it can be upgraded later.
"""
import hashlib
import hmac
import json
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlmodel import Session, col, select

from app.config import AUDIT_KEY
from app.models import PermitEvent
from app.timeutil import now

PREFIX = "h1:"


def _utc_text(dt) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _payload(prev_hash: Optional[str], e: PermitEvent) -> bytes:
    return json.dumps({
        "permit": e.permit_id, "user": e.user_id, "at": _utc_text(e.at),
        "status": e.status, "sign": e.sign, "remark": e.remark, "prev": prev_hash or "",
    }, sort_keys=True, ensure_ascii=False).encode("utf-8")


def digest(prev_hash: Optional[str], e: PermitEvent) -> str:
    mac = hmac.new(AUDIT_KEY.encode("utf-8"), _payload(prev_hash, e), hashlib.sha256).hexdigest()
    return PREFIX + mac


def legacy_digest(prev_hash: Optional[str], e: PermitEvent) -> str:
    """Phase 5 seals (plain SHA-256, no key). Only used once, by the upgrade script."""
    return hashlib.sha256(_payload(prev_hash, e)).hexdigest()


def append_event(session: Session, permit_id: int, user_id: Optional[int], status: str,
                 sign: str, remark: str = "") -> PermitEvent:
    """The only way events should be written: links each new event to the one before it."""
    last = session.exec(
        select(PermitEvent)
        .where(PermitEvent.permit_id == permit_id, col(PermitEvent.hash).is_not(None))
        .order_by(col(PermitEvent.id).desc())
    ).first()
    event = PermitEvent(permit_id=permit_id, user_id=user_id, status=status, sign=sign,
                        remark=remark[:500], at=now().replace(microsecond=0))
    event.prev_hash = last.hash if last else None
    event.hash = digest(event.prev_hash, event)
    session.add(event)
    session.flush()
    return event


def verify_chain(events: list) -> dict:
    """Recomputes every seal with the key. Returns {ok, sealed, total, broken_at}."""
    prev = None
    sealed = 0
    for e in sorted(events, key=lambda x: x.id or 0):
        if e.hash is None:
            continue
        good = e.prev_hash == prev and hmac.compare_digest(digest(prev, e), e.hash)
        if not good:
            return {"ok": False, "sealed": sealed, "total": len(events), "broken_at": e}
        prev = e.hash
        sealed += 1
    return {"ok": True, "sealed": sealed, "total": len(events), "broken_at": None}


# ---------------------------------------------------------------- anchors

def _sealed_before(session: Session, cutoff: datetime) -> list[str]:
    """Every sealed entry written up to the cutoff, as "id:seal" lines in order."""
    rows = session.exec(select(PermitEvent).where(col(PermitEvent.hash).is_not(None))
                        .order_by(PermitEvent.id)).all()
    out = []
    for e in rows:
        at = e.at if e.at.tzinfo else e.at.replace(tzinfo=timezone.utc)
        if at <= cutoff:
            out.append(f"{e.id}:{e.hash}")
    return out


def _fingerprint(lines: list[str]) -> str:
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()


def make_anchor(session: Session) -> str:
    """One line that fingerprints every sealed entry so far. Keep it outside the system."""
    cutoff = now().replace(microsecond=0) - timedelta(seconds=1)
    lines = _sealed_before(session, cutoff)
    return f"FIPL-ANCHOR {_utc_text(cutoff)} {len(lines)} {_fingerprint(lines)}"


def check_anchor(session: Session, line: str) -> tuple[bool, str]:
    """Re-computes the fingerprint for the anchor's time and compares."""
    parts = line.strip().split()
    if len(parts) != 4 or parts[0] != "FIPL-ANCHOR":
        return False, "That does not look like an anchor line (FIPL-ANCHOR <time> <count> <fingerprint>)."
    try:
        cutoff = datetime.strptime(parts[1], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        return False, "The time in the anchor is not valid."
    lines = _sealed_before(session, cutoff)
    if str(len(lines)) == parts[2] and hmac.compare_digest(_fingerprint(lines), parts[3]):
        return True, f"Match. All {len(lines)} entries written before {parts[1]} (UTC) are exactly as they were."
    return False, (f"NO MATCH. Entries written before {parts[1]} (UTC) have been changed, added or removed "
                   f"({len(lines)} now, {parts[2]} at the time).")
