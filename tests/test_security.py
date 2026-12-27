"""Phase 5.5 tests: CSRF, login lockout, security headers, signed audit chain and anchors."""
from sqlmodel import Session, select

from app.models import PermitEvent, SecurityEvent
from app.services.audit import check_anchor, make_anchor, verify_chain
from tests.test_phase5 import PW, act, env, login, raise_permit, token_from  # noqa: F401  (env is a fixture)
from fastapi.testclient import TestClient
from app.main import app


def test_post_without_csrf_token_is_blocked(env):
    ada = login("ada@t.com")
    raise_permit(ada, "CW")
    del ada.headers["X-CSRF-Token"]                       # a forged request from another site
    r = ada.post("/permits/1/action/issue", data={})
    assert r.status_code == 403
    with Session(env["engine"]) as s:
        assert s.exec(select(SecurityEvent).where(SecurityEvent.kind == "csrf_block")).first()


def test_wrong_csrf_token_is_blocked(env):
    ada = login("ada@t.com")
    raise_permit(ada, "CW")
    ada.headers["X-CSRF-Token"] = "guessed-token"
    assert ada.post("/permits/1/action/issue").status_code == 403


def test_login_form_needs_token(env):
    c = TestClient(app)
    r = c.post("/login", data={"email": "ada@t.com", "password": PW}, follow_redirects=False)
    assert r.status_code == 403


def test_lockout_after_five_wrong_passwords(env):
    c = TestClient(app)
    for i in range(5):
        r = c.post("/login", data={"email": "ada@t.com", "password": "wrong-one", "csrf_token": token_from(c)})
    assert r.status_code == 429 and "locked" in r.text
    # Even the right password is refused while locked
    r = c.post("/login", data={"email": "ada@t.com", "password": PW, "csrf_token": token_from(c)})
    assert r.status_code == 429
    with Session(env["engine"]) as s:
        kinds = [e.kind for e in s.exec(select(SecurityEvent)).all()]
    assert kinds.count("login_fail") == 4 and "lockout" in kinds and "locked_attempt" in kinds


def test_security_headers_present(env):
    r = TestClient(app).get("/login")
    csp = r.headers["Content-Security-Policy"]
    assert "script-src 'self'" in csp and "unsafe-inline" not in csp.split("script-src")[1].split(";")[0]
    assert r.headers["X-Frame-Options"] == "DENY"
    assert r.headers["X-Content-Type-Options"] == "nosniff"


def test_no_inline_scripts_in_pages(env):
    ada = login("ada@t.com")
    raise_permit(ada, "CW")
    for url in ("/permits", "/permits/1", "/people", "/audit", "/"):
        html = ada.get(url).text
        assert "<script>" not in html and "onclick=" not in html, url


def test_seal_needs_the_key(env):
    """Someone with database access but not AUDIT_KEY cannot forge a valid seal."""
    import hashlib, json
    ada = login("ada@t.com")
    raise_permit(ada, "CW")
    with Session(env["engine"]) as s:
        e = s.exec(select(PermitEvent)).first()
        e.remark = "Forged remark"
        payload = json.dumps({"permit": e.permit_id, "user": e.user_id, "at": e.at.strftime("%Y-%m-%dT%H:%M:%SZ"),
                              "status": e.status, "sign": e.sign, "remark": e.remark, "prev": ""}, sort_keys=True)
        e.hash = "h1:" + hashlib.sha256(payload.encode()).hexdigest()    # best an attacker can do without the key
        s.add(e); s.commit()
        assert not verify_chain(s.exec(select(PermitEvent)).all())["ok"]


def test_anchor_detects_change_after_the_fact(env):
    ada, bayo = login("ada@t.com"), login("bayo@t.com")
    raise_permit(ada, "CW")
    act(ada, 1, "issue")
    import time; time.sleep(1.1)
    with Session(env["engine"]) as s:
        anchor = make_anchor(s)
        assert check_anchor(s, anchor)[0]
    act(bayo, 1, "accept")                                 # normal work after the anchor is fine
    with Session(env["engine"]) as s:
        assert check_anchor(s, anchor)[0]
        # Worst case: an insider with the database AND the key rewrites an old entry and re-seals
        # the whole chain, so the chain itself checks out again. Only the anchor can catch this.
        from app.services.audit import digest
        events = s.exec(select(PermitEvent).order_by(PermitEvent.id)).all()
        events[0].remark = "Rewritten later"
        prev = None
        for e in events:
            e.prev_hash = prev; e.hash = digest(prev, e); prev = e.hash; s.add(e)
        s.commit()
        assert verify_chain(s.exec(select(PermitEvent)).all())["ok"]     # chain fooled
        ok, msg = check_anchor(s, anchor)                                  # anchor is not
    assert not ok and "NO MATCH" in msg


def test_audit_page_admin_only(env):
    assert login("ada@t.com").get("/audit").status_code == 200
    assert login("bayo@t.com").get("/audit").status_code == 403
