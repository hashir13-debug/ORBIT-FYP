from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import config, services
from ..db import get_db
from ..models import User
from ..security import (COOKIE, check_throttle, clear_failures, current_user, hash_password, make_token,
                        password_problem, record_failure, verify_password)
from ..settings_store import get_settings
from ..timeutil import now
from . import serial

router = APIRouter(prefix="/api")


class LoginIn(BaseModel):
    username: str
    password: str


class PwIn(BaseModel):
    current_password: str
    new_password: str


def _set_cookie(resp: Response, request: Request, token: str) -> None:
    resp.set_cookie(COOKIE, token, httponly=True, samesite="lax", secure=request.url.scheme == "https",
                    max_age=config.TOKEN_HOURS * 3600, path="/")


@router.get("/public")
def public_info(db: Session = Depends(get_db)):
    s = get_settings(db)
    return {"app": config.APP_NAME, "version": config.APP_VERSION, "org_name": s.get("org_name"),
            "demo": config.DEMO_MODE,
            "demo_accounts": [{"username": "admin", "role": "Admin"}, {"username": "manager", "role": "Project Manager"},
                              {"username": "viewer", "role": "Viewer"}] if config.DEMO_MODE else [],
            "demo_password": "Demo@2026" if config.DEMO_MODE else None}


@router.post("/auth/login")
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    uname = body.username.strip().lower()
    key = f"{uname}|{request.client.host if request.client else ''}"
    check_throttle(key)
    u = db.query(User).filter(User.username == uname).first()
    if not u or not u.active or not verify_password(body.password, u.password_hash):
        record_failure(key)
        raise HTTPException(401, "Wrong username or password")
    clear_failures(key)
    u.last_login = now()
    services.audit(db, "auth.login", user=u.username)
    db.commit()
    _set_cookie(response, request, make_token(u))
    return serial.user(u)


@router.post("/auth/logout")
def logout(response: Response):
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@router.get("/session")
def session(request: Request, db: Session = Depends(get_db)):
    """Like /me but never 401 — lets the app check for a session quietly."""
    try:
        u = current_user(request, db)
    except Exception:
        return {"user": None}
    return {"user": serial.user(u)}


@router.get("/me")
def me(user: User = Depends(current_user)):
    return serial.user(user)


@router.post("/auth/change-password")
def change_password(body: PwIn, request: Request, response: Response, user: User = Depends(current_user),
                    db: Session = Depends(get_db)):
    if config.DEMO_MODE:
        raise HTTPException(400, "Passwords cannot be changed in the demo")
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(400, "Current password is wrong")
    prob = password_problem(body.new_password)
    if prob:
        raise HTTPException(400, prob)
    if body.new_password == body.current_password:
        raise HTTPException(400, "Choose a new password")
    user.password_hash = hash_password(body.new_password)
    user.must_change_password = False
    user.token_version += 1  # signs out other sessions
    services.audit(db, "auth.password_changed", user=user.username)
    db.commit()
    _set_cookie(response, request, make_token(user))
    return serial.user(user)
