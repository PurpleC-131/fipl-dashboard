from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse
from sqlmodel import Session, func, select

from app.auth import hash_password, verify_password
from app.db import get_session
from app.models import User
from app.templating import templates

router = APIRouter(tags=["auth"])


def go(url: str) -> RedirectResponse:
    # 303 tells the browser: follow with a normal GET (the Post/Redirect/Get pattern)
    return RedirectResponse(url, status_code=303)


def sign_in(request: Request, user: User) -> None:
    request.session.clear()            # fresh session on login stops session-fixation attacks
    request.session["uid"] = user.id


@router.get("/login")
def login_page(request: Request):
    if request.session.get("uid"):
        return go("/")
    return templates.TemplateResponse(request, "auth/login.html", {"title": "Sign in | FIPL Dashboard", "email": "", "error": None})


@router.post("/login")
def login(request: Request, email: str = Form(""), password: str = Form(""),
          session: Session = Depends(get_session)):
    email = email.strip().lower()
    user = session.exec(select(User).where(User.email == email)).first()
    if user is None or not verify_password(user.password_hash, password):
        # Same message either way, so nobody can test which emails exist
        return templates.TemplateResponse(request, "auth/login.html", {
            "title": "Sign in | FIPL Dashboard", "email": email,
            "error": "Email or password is incorrect.",
        }, status_code=400)
    sign_in(request, user)
    return go("/")


@router.get("/signup")
def signup_page(request: Request, session: Session = Depends(get_session)):
    first = session.exec(select(func.count()).select_from(User)).one() == 0
    return templates.TemplateResponse(request, "auth/signup.html", {
        "title": "Create account | FIPL Dashboard", "v": {}, "errors": {}, "first": first,
    })


@router.post("/signup")
def signup(request: Request, full_name: str = Form(""), email: str = Form(""),
           password: str = Form(""), confirm: str = Form(""),
           session: Session = Depends(get_session)):
    full_name, email = full_name.strip(), email.strip().lower()
    first = session.exec(select(func.count()).select_from(User)).one() == 0
    errors = {}
    if len(full_name) < 3:
        errors["full_name"] = "Enter your full name."
    if "@" not in email or "." not in email.split("@")[-1]:
        errors["email"] = "Enter a valid email address."
    elif session.exec(select(User).where(User.email == email)).first():
        errors["email"] = "An account with this email already exists."
    if len(password) < 10:
        errors["password"] = "Use at least 10 characters."
    elif password != confirm:
        errors["confirm"] = "Passwords do not match."
    if errors:
        return templates.TemplateResponse(request, "auth/signup.html", {
            "title": "Create account | FIPL Dashboard", "v": {"full_name": full_name, "email": email},
            "errors": errors, "first": first,
        }, status_code=400)

    user = User(full_name=full_name, email=email, password_hash=hash_password(password),
                role="admin" if first else "pending")
    session.add(user)
    session.commit()
    session.refresh(user)
    sign_in(request, user)
    return go("/")


@router.get("/pending")
def pending(request: Request, session: Session = Depends(get_session)):
    uid = request.session.get("uid")
    user = session.get(User, uid) if uid else None
    if user is None:
        return go("/login")
    if user.role != "pending":
        return go("/")
    return templates.TemplateResponse(request, "auth/pending.html", {"title": "Awaiting approval | FIPL Dashboard", "me": user})


@router.post("/logout")
def logout(request: Request):
    request.session.clear()
    return go("/login")
