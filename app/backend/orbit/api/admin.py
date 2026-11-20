"""Settings, departments, users, audit log, mailbox control, exports, demo."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .. import config, engine, excel, services
from ..connectors import ConnectorError, get_connector
from ..db import get_db
from ..models import AuditLog, Department, InputResponse, Task, User
from ..security import current_user, hash_password, password_problem, require
from ..settings_store import get_settings, public_settings, save_settings
from ..timeutil import iso, now
from . import serial

router = APIRouter(prefix="/api")


# ------------------------------------------------------------------ settings
@router.get("/settings")
def read_settings(user: User = Depends(require("manager")), db: Session = Depends(get_db)):
    return public_settings(get_settings(db))


@router.put("/settings")
def write_settings(body: dict, user: User = Depends(require("admin")), db: Session = Depends(get_db)):
    if config.DEMO_MODE and any(k in body for k in ("mail_source", "excel_path", "folder_path", "imap", "claude_api_key")):
        body = {k: v for k, v in body.items() if k not in ("mail_source", "excel_path", "folder_path", "imap", "claude_api_key")}
    with engine.write_lock:
        try:
            values = save_settings(db, body)
        except (ValueError, TypeError) as e:
            raise HTTPException(400, str(e))
        services.audit(db, "settings.changed", user=user.username, detail=", ".join(sorted(body.keys()))[:500])
        db.commit()
        services.touch()
        return public_settings(values)


# ------------------------------------------------------------------ mailbox
@router.post("/mailbox/test")
def mailbox_test(user: User = Depends(require("admin")), db: Session = Depends(get_db)):
    try:
        return {"ok": True, "message": get_connector(get_settings(db)).test()}
    except ConnectorError as e:
        return {"ok": False, "message": str(e)}
    except Exception as e:  # COM/IMAP libraries raise many types
        return {"ok": False, "message": f"{type(e).__name__}: {e}"}


@router.post("/mailbox/sync")
def mailbox_sync(user: User = Depends(require("manager"))):
    r = engine.sync_mailbox(manual=True)
    rem = engine.run_reminders()
    return {**r, "reminders": rem}


@router.post("/engine/run")
def engine_run(user: User = Depends(require("manager"))):
    rem = engine.run_reminders()
    sent = engine.send_queued()
    engine.excel_tick(force=True)
    return {"reminders": rem, "sent": sent}


# ------------------------------------------------------------------ departments
class DeptIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    code: str = Field(default="", max_length=20)
    head: str = Field(default="", max_length=120)
    email: str = Field(default="", max_length=200)
    aliases: list[str] = Field(default_factory=list)


@router.get("/departments")
def list_departments(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [serial.department(d) for d in db.query(Department).order_by(Department.name)]


def _check_dept(body: DeptIn) -> None:
    if body.email and ("@" not in body.email or " " in body.email.strip()):
        raise HTTPException(400, "Enter a valid e-mail address")


@router.post("/departments")
def add_department(body: DeptIn, user: User = Depends(require("admin")), db: Session = Depends(get_db)):
    _check_dept(body)
    with engine.write_lock:
        if db.query(Department).filter(Department.name == body.name.strip()).first():
            raise HTTPException(409, "A department with this name exists")
        d = Department(name=body.name.strip(), code=body.code.strip(), head=body.head.strip(),
                       email=body.email.strip().lower(), aliases=[a.strip() for a in body.aliases if a.strip()])
        db.add(d)
        db.flush()
        services.audit(db, "department.added", user=user.username, detail=d.name)
        db.commit()
        services.touch()
        return serial.department(d)


@router.put("/departments/{did}")
def edit_department(did: int, body: DeptIn, user: User = Depends(require("admin")), db: Session = Depends(get_db)):
    _check_dept(body)
    with engine.write_lock:
        d = db.get(Department, did)
        if not d:
            raise HTTPException(404, "Not found")
        clash = db.query(Department).filter(Department.name == body.name.strip(), Department.id != did).first()
        if clash:
            raise HTTPException(409, "A department with this name exists")
        old_name, old_email = d.name, d.email
        d.name, d.code, d.head = body.name.strip(), body.code.strip(), body.head.strip()
        d.email = body.email.strip().lower()
        d.aliases = [a.strip() for a in body.aliases if a.strip()]
        # keep open trackers and tasks pointing at the right name/address
        for x in db.query(InputResponse).filter(InputResponse.department == old_name):
            x.department = d.name
            if x.status == "pending" and (not x.contact_email or x.contact_email == old_email):
                x.contact_email = d.email
        for t in db.query(Task).filter(Task.department == old_name):
            t.department = d.name
            if t.status == "open" and t.owner_email == old_email:
                t.owner_email = d.email
            if t.owner_name == old_name:
                t.owner_name = d.name
        services.audit(db, "department.edited", user=user.username, detail=d.name)
        db.commit()
        services.touch()
        return serial.department(d)


@router.delete("/departments/{did}")
def delete_department(did: int, user: User = Depends(require("admin")), db: Session = Depends(get_db)):
    with engine.write_lock:
        d = db.get(Department, did)
        if not d:
            raise HTTPException(404, "Not found")
        pending = db.query(InputResponse).filter(InputResponse.department == d.name, InputResponse.status == "pending").count()
        if pending:
            raise HTTPException(409, f"{d.name} still has {pending} pending input request(s). Close or waive them first.")
        services.audit(db, "department.deleted", user=user.username, detail=d.name)
        db.delete(d)
        db.commit()
        services.touch()
        return {"ok": True}


# ------------------------------------------------------------------ users
class UserIn(BaseModel):
    username: str = Field(min_length=3, max_length=64, pattern=r"^[a-zA-Z0-9._-]+$")
    full_name: str = Field(default="", max_length=120)
    email: str = Field(default="", max_length=200)
    role: str = "viewer"
    password: str = Field(min_length=8, max_length=128)


class UserEdit(BaseModel):
    full_name: str | None = Field(default=None, max_length=120)
    email: str | None = Field(default=None, max_length=200)
    role: str | None = None
    active: bool | None = None


class ResetIn(BaseModel):
    password: str = Field(min_length=8, max_length=128)


def _no_demo():
    if config.DEMO_MODE:
        raise HTTPException(400, "User accounts are fixed in the demo")


@router.get("/users")
def list_users(user: User = Depends(require("admin")), db: Session = Depends(get_db)):
    return [serial.user(u) for u in db.query(User).order_by(User.username)]


@router.post("/users")
def add_user(body: UserIn, user: User = Depends(require("admin")), db: Session = Depends(get_db)):
    _no_demo()
    if body.role not in ("admin", "manager", "viewer"):
        raise HTTPException(400, "Bad role")
    prob = password_problem(body.password)
    if prob:
        raise HTTPException(400, prob)
    uname = body.username.lower()
    if db.query(User).filter(User.username == uname).first():
        raise HTTPException(409, "Username taken")
    u = User(username=uname, full_name=body.full_name, email=body.email.lower(), role=body.role,
             password_hash=hash_password(body.password), must_change_password=True)
    db.add(u)
    services.audit(db, "user.added", user=user.username, detail=f"{uname} ({body.role})")
    db.commit()
    return serial.user(u)


def _would_remove_last_admin(db: Session, target: User, role: str | None, active: bool | None) -> bool:
    if target.role != "admin":
        return False
    loses = (role is not None and role != "admin") or active is False
    others = db.query(User).filter(User.role == "admin", User.active.is_(True), User.id != target.id).count()
    return loses and others == 0


@router.patch("/users/{uid}")
def edit_user(uid: int, body: UserEdit, user: User = Depends(require("admin")), db: Session = Depends(get_db)):
    _no_demo()
    u = db.get(User, uid)
    if not u:
        raise HTTPException(404, "Not found")
    if body.role is not None and body.role not in ("admin", "manager", "viewer"):
        raise HTTPException(400, "Bad role")
    if _would_remove_last_admin(db, u, body.role, body.active):
        raise HTTPException(409, "There must be at least one active admin")
    d = body.model_dump(exclude_unset=True)
    for k, v in d.items():
        setattr(u, k, v)
    if "role" in d or d.get("active") is False:
        u.token_version += 1  # takes effect immediately
    services.audit(db, "user.edited", user=user.username, detail=f"{u.username}: {', '.join(d)}")
    db.commit()
    return serial.user(u)


@router.post("/users/{uid}/reset-password")
def reset_password(uid: int, body: ResetIn, user: User = Depends(require("admin")), db: Session = Depends(get_db)):
    _no_demo()
    u = db.get(User, uid)
    if not u:
        raise HTTPException(404, "Not found")
    prob = password_problem(body.password)
    if prob:
        raise HTTPException(400, prob)
    u.password_hash = hash_password(body.password)
    u.must_change_password = u.id != user.id
    u.token_version += 1
    services.audit(db, "user.password_reset", user=user.username, detail=u.username)
    db.commit()
    return serial.user(u)


# ------------------------------------------------------------------ audit & export
@router.get("/audit")
def audit_log(limit: int = Query(300, le=2000), user: User = Depends(require("admin")), db: Session = Depends(get_db)):
    return [{"id": a.id, "at": iso(a.at), "user": a.username, "action": a.action, "ref_type": a.ref_type,
             "ref_id": a.ref_id, "detail": a.detail}
            for a in db.query(AuditLog).order_by(AuditLog.at.desc(), AuditLog.id.desc()).limit(limit)]


@router.get("/export/excel")
def export_excel(user: User = Depends(current_user), db: Session = Depends(get_db)):
    data = excel.workbook_bytes(db, get_settings(db).get("org_name", ""))
    return Response(data, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="ORBIT_Log_{now():%Y-%m-%d}.xlsx"'})


@router.post("/excel/write")
def excel_write(user: User = Depends(require("manager"))):
    engine.excel_tick(force=True)
    return {"pending": excel.state["pending"], "error": excel.state["error"], "last_written": iso(excel.state["last_written"]),
            "path": excel.state["path"]}


# ------------------------------------------------------------------ demo
@router.post("/demo/load")
def demo_load(user: User = Depends(require("admin")), db: Session = Depends(get_db)):
    """Desktop build: fill an empty install with the sample mailbox for evaluation."""
    from ..models import Email
    from ..seed import load_demo

    if db.query(Email).count():
        raise HTTPException(409, "Sample data can only be loaded into an empty ORBIT")
    with engine.write_lock:
        return load_demo(db)


@router.post("/demo/reset")
def demo_reset(user: User = Depends(require("admin")), db: Session = Depends(get_db)):
    if not config.DEMO_MODE:
        raise HTTPException(400, "Only available in the demo")
    from ..seed import reset_demo

    with engine.write_lock:
        r = reset_demo(db)
    return r
