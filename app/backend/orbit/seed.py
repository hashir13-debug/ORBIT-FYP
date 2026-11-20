"""First-run setup and the demo data loader."""
from __future__ import annotations

import logging

from sqlalchemy.orm import Session

from . import config, demo_data, reminders, services
from .ingest import ingest
from .models import (Alert, AuditLog, Department, Email, InputRequest, InputResponse, Meeting, Outbox, Setting,
                     Task, User)
from .security import hash_password
from .settings_store import cache, get_settings
from .timeutil import now, set_timezone

log = logging.getLogger("orbit.seed")

DEMO_PASSWORD = "Demo@2026"
DEMO_USERS = [
    ("admin", "System Administrator", "admin"),
    ("manager", "Project Manager", "manager"),
    ("viewer", "Director (read only)", "viewer"),
]


def ensure_first_run(db: Session) -> None:
    set_timezone(get_settings(db).get("timezone", "Asia/Karachi"))
    if db.query(User).count() == 0:
        if config.DEMO_MODE:
            for u, name, role in DEMO_USERS:
                db.add(User(username=u, full_name=name, role=role, password_hash=hash_password(DEMO_PASSWORD),
                            email=f"{u}@agency.example"))
        else:
            db.add(User(username="admin", full_name="Administrator", role="admin",
                        password_hash=hash_password("admin123"), must_change_password=True))
        db.commit()
    if config.DEMO_MODE and db.query(Email).count() == 0:
        load_demo(db)


def load_demo(db: Session) -> dict:
    if db.query(Department).count() == 0:
        for d in demo_data.DEPARTMENTS:
            db.add(Department(**d))
        db.flush()
    settings = get_settings(db)
    n = 0
    for raw in demo_data.emails(now()):
        if ingest(db, raw, source="demo"):
            n += 1
    db.flush()
    stats = reminders.run_cycle(db, settings)
    services.audit(db, "demo.loaded", detail=f"{n} e-mails")
    db.commit()
    services.touch()
    return {"emails": n, "alerts": stats["alerts"], "followups": stats["emails"]}


def reset_demo(db: Session) -> dict:
    for model in (InputResponse, InputRequest, Task, Meeting, Alert, Outbox, Email, AuditLog, Department):
        db.query(model).delete()
    db.query(Setting).delete()
    db.commit()
    cache.invalidate()
    return load_demo(db)
