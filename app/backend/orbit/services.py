"""Small shared helpers: audit trail, alerts, outbox, change signalling."""
from __future__ import annotations

import threading
from datetime import datetime, time

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .models import Alert, AuditLog, Outbox
from .timeutil import now

# Bumped on every data change; the UI polls it and Excel sync watches it.
_change = {"n": 0}
_change_lock = threading.Lock()


def touch() -> int:
    with _change_lock:
        _change["n"] += 1
        return _change["n"]


def change_counter() -> int:
    return _change["n"]


def audit(db: Session, action: str, *, user: str = "system", ref_type: str = "", ref_id: int | None = None, detail: str = "") -> None:
    db.add(AuditLog(username=user, action=action, ref_type=ref_type, ref_id=ref_id, detail=detail[:2000]))


def add_alert(db: Session, *, kind: str, title: str, message: str = "", severity: str = "info",
              ref_type: str = "", ref_id: int | None = None, dedupe_key: str | None = None,
              at: datetime | None = None) -> Alert | None:
    """Create an alert once. Returns None when this dedupe_key already fired."""
    if dedupe_key and db.query(Alert.id).filter(Alert.dedupe_key == dedupe_key).first():
        return None
    a = Alert(kind=kind, title=title[:300], message=message, severity=severity, ref_type=ref_type,
              ref_id=ref_id, dedupe_key=dedupe_key, created_at=at or now())
    try:
        with db.begin_nested():  # savepoint: a duplicate never undoes other pending work
            db.add(a)
    except IntegrityError:
        return None
    touch()
    return a


def _hhmm(v: str) -> time:
    h, m = v.split(":")
    return time(int(h), int(m))


def in_work_hours(settings: dict, at: datetime | None = None) -> bool:
    at = at or now()
    if at.weekday() not in settings.get("work_days", [0, 1, 2, 3, 4]):
        return False
    return _hhmm(settings.get("work_start", "09:00")) <= at.time() < _hhmm(settings.get("work_end", "17:00"))


def queue_email(db: Session, settings: dict, *, kind: str, to: list[str], subject: str, body: str,
                cc: list[str] | None = None, ref_type: str = "", ref_id: int | None = None,
                dedupe_key: str | None = None) -> Outbox | None:
    """Put an outgoing mail in the outbox according to the e-mail mode.
    in_app -> nothing is mailed; draft -> waits for a person to press Send;
    send -> queued and sent by the mailer (inside work hours if configured)."""
    mode = settings.get("email_mode", "draft")
    to = [t for t in dict.fromkeys(a.strip().lower() for a in to if a and "@" in a)]
    cc = [c for c in dict.fromkeys(a.strip().lower() for a in (cc or []) if a and "@" in a) if c not in to]
    if mode == "in_app" or not to:
        return None
    if dedupe_key and db.query(Outbox.id).filter(Outbox.dedupe_key == dedupe_key).first():
        return None
    o = Outbox(kind=kind, to_addrs=to, cc_addrs=cc, subject=subject[:500], body=body, ref_type=ref_type,
               ref_id=ref_id, status="draft" if mode == "draft" else "queued", dedupe_key=dedupe_key)
    try:
        with db.begin_nested():
            db.add(o)
    except IntegrityError:
        return None
    touch()
    return o


def fmt_dt(dt: datetime | None, with_time: bool = True) -> str:
    if not dt:
        return "—"
    s = dt.strftime("%a %d %b %Y")
    if with_time:
        s += dt.strftime(", %I:%M %p").replace(" 0", " ")
    return s
