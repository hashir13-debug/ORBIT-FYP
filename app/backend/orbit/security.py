"""Authentication & role checks (enforced on the server for every route).

Roles: admin (everything incl. users & settings) > manager (work with records,
send follow-ups) > viewer (read only). Session = signed JWT in an HttpOnly
cookie. Every state-changing request must also carry the X-ORBIT header,
which a foreign site cannot add (CSRF protection)."""
from __future__ import annotations

import threading
import time
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from . import config
from .db import get_db
from .models import User

COOKIE = "orbit_session"
ROLE_RANK = {"viewer": 1, "manager": 2, "admin": 3}


def hash_password(pw: str) -> str:
    return bcrypt.hashpw(pw.encode()[:72], bcrypt.gensalt(rounds=10)).decode()


def verify_password(pw: str, h: str) -> bool:
    try:
        return bcrypt.checkpw(pw.encode()[:72], h.encode())
    except ValueError:
        return False


def password_problem(pw: str) -> str | None:
    if len(pw) < 8:
        return "Password must be at least 8 characters"
    if pw.isdigit() or pw.isalpha():
        return "Use letters and numbers"
    return None


def make_token(user: User) -> str:
    payload = {"sub": str(user.id), "tv": user.token_version,
               "exp": datetime.now(timezone.utc) + timedelta(hours=config.TOKEN_HOURS)}
    return jwt.encode(payload, config.SECRET_KEY, algorithm="HS256")


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    tok = request.cookies.get(COOKIE)
    if not tok:
        raise HTTPException(401, "Please sign in")
    try:
        data = jwt.decode(tok, config.SECRET_KEY, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(401, "Session expired — please sign in again")
    user = db.get(User, int(data["sub"]))
    if not user or not user.active or user.token_version != data.get("tv"):
        raise HTTPException(401, "Session ended — please sign in again")
    if request.method not in ("GET", "HEAD", "OPTIONS") and request.headers.get("x-orbit") != "1":
        raise HTTPException(403, "Missing request header")
    if user.must_change_password and not request.url.path.startswith(("/api/auth/", "/api/me", "/api/session")):
        raise HTTPException(428, "Please change your password first")
    return user


def require(role: str):
    need = ROLE_RANK[role]

    def dep(user: User = Depends(current_user)) -> User:
        if ROLE_RANK.get(user.role, 0) < need:
            raise HTTPException(403, f"This needs {role} access")
        return user

    return dep


# --- brute-force protection: 5 bad tries -> 5 minute lock per username+IP
_fail: dict[str, list[float]] = {}
_fail_lock = threading.Lock()


def check_throttle(key: str) -> None:
    with _fail_lock:
        tries = [t for t in _fail.get(key, []) if time.time() - t < 300]
        _fail[key] = tries
        if len(tries) >= 5:
            raise HTTPException(429, "Too many attempts. Try again in 5 minutes.")


def record_failure(key: str) -> None:
    with _fail_lock:
        _fail.setdefault(key, []).append(time.time())


def clear_failures(key: str) -> None:
    with _fail_lock:
        _fail.pop(key, None)
