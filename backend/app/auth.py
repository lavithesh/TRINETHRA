import hashlib
import hmac
import secrets
from datetime import timedelta

import bcrypt
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import joinedload

from .database import database, now, settings
from .models import LoginSession, User
from .schemas import Login, Register

router = APIRouter(prefix="/auth")
COOKIE = "trinethra_session"
LIFETIME = timedelta(days=7)
DUMMY_HASH = bcrypt.hashpw(secrets.token_bytes(32), bcrypt.gensalt())


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def csrf_token(token):
    return hmac.new((settings.session_secret or token).encode(), ("csrf:" + token).encode(), "sha256").hexdigest()


def profile(user):
    return {key: getattr(user, key) for key in ("id", "name", "email", "phone", "role")}


def session_for(request, db):
    token = request.cookies.get(COOKIE)
    if token:
        return db.scalar(select(LoginSession).options(joinedload(LoginSession.user)).where(
            LoginSession.session_token_hash == digest(token), LoginSession.expires_at > now(),
        ))
    return None


def authenticated(request: Request, db=Depends(database)):
    session = session_for(request, db)
    if not session:
        raise HTTPException(401, "Sign in to continue.")
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        supplied = request.headers.get("X-CSRF-Token", "")
        if not hmac.compare_digest(csrf_token(request.cookies[COOKIE]), supplied):
            raise HTTPException(403, "Refresh the page and try again.")
    return session.user


def admin(user=Depends(authenticated)):
    if user.role != "ADMIN":
        raise HTTPException(403, "Admin access is required.")
    return user


def check_origin(request):
    if request.headers.get("origin") != settings.frontend_url.rstrip("/"):
        raise HTTPException(403, "Request origin is not allowed.")


def start_session(user, request, response, db):
    db.execute(delete(LoginSession).where(LoginSession.expires_at <= now()))
    previous = request.cookies.get(COOKIE)
    if previous:
        db.execute(delete(LoginSession).where(LoginSession.session_token_hash == digest(previous)))
    token = secrets.token_urlsafe(32)
    db.add(LoginSession(user_id=user.id, session_token_hash=digest(token), expires_at=now()+LIFETIME))
    db.commit()
    response.set_cookie(COOKIE, token, httponly=True, secure=settings.app_env == "production",
                        samesite="lax", max_age=int(LIFETIME.total_seconds()))
    return {"user": profile(user), "csrf": csrf_token(token)}


@router.post("/register", status_code=201)
def register(data: Register, request: Request, response: Response, db=Depends(database)):
    check_origin(request)
    user = User(name=data.name, email=data.email.lower(), phone=data.phone, role="USER",
                password_hash=bcrypt.hashpw(data.password.encode(), bcrypt.gensalt()).decode())
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "An account with this email already exists.")
    return start_session(user, request, response, db)


@router.post("/login")
def login(data: Login, request: Request, response: Response, db=Depends(database)):
    check_origin(request)
    user = db.scalar(select(User).where(User.email == data.email.lower()))
    password = data.password.encode()
    if len(password) > 72 or not bcrypt.checkpw(password, user.password_hash.encode() if user else DUMMY_HASH) or not user:
        raise HTTPException(401, "Email or password is incorrect.")
    if data.admin_only and user.role != "ADMIN":
        raise HTTPException(403, "Admin access is required.")
    return start_session(user, request, response, db)


@router.get("/me")
def me(request: Request, user=Depends(authenticated)):
    return {"user": profile(user), "csrf": csrf_token(request.cookies[COOKIE])}


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, user=Depends(authenticated), db=Depends(database)):
    db.execute(delete(LoginSession).where(LoginSession.session_token_hash == digest(request.cookies[COOKIE])))
    db.commit()
    response.delete_cookie(COOKIE, secure=settings.app_env == "production", httponly=True, samesite="lax")

