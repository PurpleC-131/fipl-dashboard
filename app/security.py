"""Phase 5.5 security hardening.

1. CSRF tokens: every POST must carry a secret token that only our own pages know.
2. Security headers: tell the browser to run only our scripts, never frame us, never sniff types.
3. Login throttling: lock an email for 15 minutes after 5 wrong passwords in 15 minutes.
4. Security log: logins, failures, lockouts and blocked requests go into security_event.
"""
import hmac
import secrets
import time
from collections import defaultdict, deque

from fastapi import Request
from sqlmodel import Session

from app.config import HTTPS_ONLY
from app.models import SecurityEvent
from app.timeutil import now

# ---------------------------------------------------------------- CSRF
# CSRF = cross-site request forgery. A bad site makes YOUR browser post to our app while you are
# signed in (for example "issue permit 12"). Your cookie goes along, so without a token the server
# cannot tell the difference. The token lives in your session and in our pages only; another site
# cannot read our pages, so it cannot know the token.

SAFE_METHODS = ("GET", "HEAD", "OPTIONS")
CSRF_FIELD = "csrf_token"
CSRF_HEADER = "X-CSRF-Token"


class CSRFError(Exception):
    pass


def csrf_token(request: Request) -> str:
    token = request.session.get("csrf")
    if not token:
        token = secrets.token_urlsafe(32)
        request.session["csrf"] = token
    return token


async def csrf_protect(request: Request) -> None:
    """Runs before every route (added as an app-wide dependency in main.py)."""
    if request.method in SAFE_METHODS:
        return
    expected = request.session.get("csrf")
    sent = request.headers.get(CSRF_HEADER)
    if not sent and request.headers.get("content-type", "").startswith(
            ("application/x-www-form-urlencoded", "multipart/form-data")):
        form = await request.form()            # FastAPI caches this, so the route can still read it
        sent = form.get(CSRF_FIELD)
    if not expected or not sent or not hmac.compare_digest(str(sent), expected):
        raise CSRFError()


# ---------------------------------------------------------------- headers
# Content-Security-Policy: scripts only from our own server (no inline scripts, no other sites).
# If someone manages to inject <script> into a permit remark, the browser refuses to run it.
CSP = "; ".join([
    "default-src 'self'",
    "script-src 'self'",
    "style-src 'self' 'unsafe-inline'",      # a few style="--i:1" attributes; styles cannot run code
    "img-src 'self' data:",
    "font-src 'self'",
    "connect-src 'self'",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",                # nobody can put us in an invisible frame (clickjacking)
])


def add_security_headers(request: Request, response) -> None:
    h = response.headers
    h.setdefault("Content-Security-Policy", CSP)
    h.setdefault("X-Content-Type-Options", "nosniff")
    h.setdefault("X-Frame-Options", "DENY")
    h.setdefault("Referrer-Policy", "same-origin")
    h.setdefault("Permissions-Policy", "camera=(self), microphone=(self), geolocation=()")
    if not request.url.path.startswith("/static/"):
        h.setdefault("Cache-Control", "no-store")    # permit data is not left in shared caches
    if HTTPS_ONLY:
        h.setdefault("Strict-Transport-Security", "max-age=31536000")


# ---------------------------------------------------------------- login throttling
MAX_FAILURES = 5
WINDOW_SECONDS = 15 * 60
LOCK_SECONDS = 15 * 60

_failures: dict[str, deque] = defaultdict(deque)
_locked_until: dict[str, float] = {}


def lock_remaining(email: str) -> int:
    """Seconds left on a lock, or 0."""
    left = _locked_until.get(email, 0) - time.monotonic()
    return int(left) + 1 if left > 0 else 0


def record_failure(email: str) -> bool:
    """Returns True if this failure locks the account."""
    t = time.monotonic()
    q = _failures[email]
    q.append(t)
    while q and t - q[0] > WINDOW_SECONDS:
        q.popleft()
    if len(q) >= MAX_FAILURES:
        _locked_until[email] = t + LOCK_SECONDS
        q.clear()
        return True
    return False


def record_success(email: str) -> None:
    _failures.pop(email, None)
    _locked_until.pop(email, None)


def reset_throttle() -> None:          # used by tests
    _failures.clear()
    _locked_until.clear()


# ---------------------------------------------------------------- security log
def client_ip(request: Request) -> str:
    return request.client.host if request.client else "-"


def log_event(session: Session, request: Request, kind: str, email: str = "", detail: str = "") -> None:
    """kind: login_ok, login_fail, lockout, locked_attempt, csrf_block, signup."""
    via = request.headers.get("CF-Connecting-IP")        # set by Cloudflare when using the tunnel
    session.add(SecurityEvent(at=now(), kind=kind, email=email[:200], ip=client_ip(request),
                              detail=(detail + (f" via {via}" if via else ""))[:300]))
    session.commit()
