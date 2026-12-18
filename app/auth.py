"""Who is signed in, and what they may do.

Rule: hiding a button is for convenience. These checks on the server are what actually protect the data.
"""
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Depends, Request
from sqlmodel import Session

from app.db import get_session
from app.models import User

ROLES = ("admin", "lead", "viewer", "pending")
ROLE_HELP = {
    "admin": "Everything, plus people, roles and authorisations",
    "lead": "Raise and update permits",
    "viewer": "Read only",
    "pending": "Waiting for approval",
}

_hasher = PasswordHasher()   # Argon2id: the current recommended password hash


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(stored_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(stored_hash, password)
    except (VerificationError, InvalidHashError):
        return False


class LoginRequired(Exception):
    """No valid session: send them to the login page."""


class PendingApproval(Exception):
    """Signed up but not yet approved by an admin."""


class NotAllowed(Exception):
    """Signed in, but their role does not allow this."""


def current_user(request: Request, session: Session = Depends(get_session)) -> User:
    uid = request.session.get("uid")
    user = session.get(User, uid) if uid else None
    if user is None:
        request.session.clear()
        raise LoginRequired()
    if user.role == "pending":
        raise PendingApproval()
    request.state.user = user          # lets every template show who is signed in
    return user


def require(*roles: str):
    """Builds a dependency that only lets the given roles through."""
    def checker(user: User = Depends(current_user)) -> User:
        if user.role not in roles:
            raise NotAllowed()
        return user
    return checker


can_view = require("admin", "lead", "viewer")
can_edit = require("admin", "lead")
admin_only = require("admin")
