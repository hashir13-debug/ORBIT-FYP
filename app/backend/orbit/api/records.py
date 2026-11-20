"""Dashboard + the tracked records (e-mails, meetings, tasks, inputs, alerts,
outbox), search, calendar and analytics."""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import or_
from sqlalchemy.orm import Session

from .. import config, engine, excel, services
from ..db import get_db
from ..extractor import match_key
from ..ingest import approve_review, ingest, reprocess
from ..models import Alert, Department, Email, InputRequest, InputResponse, Meeting, Outbox, Task, User
from ..reminders import _sign
from ..security import current_user, require
from ..settings_store import get_settings
from ..timeutil import iso, now
from . import serial

router = APIRouter(prefix="/api")


def _dt(v: str | None) -> datetime | None:
    if not v:
        return None
    try:
        return datetime.fromisoformat(v)
    except ValueError:
        raise HTTPException(400, f"Bad date: {v}")


def _get(db: Session, model, id_: int):
    row = db.get(model, id_)
    if not row:
        raise HTTPException(404, "Not found")
    return row


# ================================================================ dashboard
@router.get("/changes")
def changes(user: User = Depends(current_user)):
    return {"n": services.change_counter()}


@router.get("/status")
def status(user: User = Depends(current_user), db: Session = Depends(get_db)):
    s = get_settings(db)
    return {
        "engine": {k: (iso(v) if isinstance(v, datetime) else v) for k, v in engine.status.items()},
        "mail_source": s["mail_source"], "email_mode": s["email_mode"], "ai_engine": s["ai_engine"],
        "excel": {"enabled": s["excel_enabled"], "path": s["excel_path"], "pending": excel.state["pending"],
                  "error": excel.state["error"], "last_written": iso(excel.state["last_written"])},
        "demo": config.DEMO_MODE, "now": iso(now()),
    }


@router.get("/dashboard")
def dashboard(user: User = Depends(current_user), db: Session = Depends(get_db)):
    t = now()
    today0 = t.replace(hour=0, minute=0, second=0)
    tomorrow0 = today0 + timedelta(days=1)
    week_end = today0 + timedelta(days=7)

    meetings = db.query(Meeting).filter(Meeting.status != "cancelled").all()
    tasks_open = db.query(Task).filter(Task.status == "open").all()
    inputs_open = db.query(InputRequest).filter(InputRequest.status == "open").all()

    upcoming = sorted([m for m in meetings if m.status == "scheduled" and m.start_at and m.start_at >= t], key=lambda m: m.start_at)
    mom_pending = sorted([m for m in meetings if m.status == "held" and m.mom_required and m.mom_status == "pending"],
                         key=lambda m: m.start_at or t)
    overdue = [x for x in tasks_open if x.due_at and x.due_at < t]
    due_week = [x for x in tasks_open if x.due_at and t <= x.due_at < week_end]

    today_items = []
    for m in meetings:
        if m.start_at and today0 <= m.start_at < tomorrow0:
            today_items.append({"type": "meeting", "id": m.id, "title": m.title, "at": iso(m.start_at),
                                "sub": m.venue, "status": m.status})
    for x in tasks_open:
        if x.due_at and today0 <= x.due_at < tomorrow0:
            today_items.append({"type": "task", "id": x.id, "title": x.title, "at": iso(x.due_at),
                                "sub": x.owner_name or "Me", "status": serial.task_state(x, t)})
    today_items.sort(key=lambda i: i["at"])

    workload = []
    for i in range(14):
        d0 = today0 + timedelta(days=i)
        d1 = d0 + timedelta(days=1)
        workload.append({"date": d0.date().isoformat(),
                         "meetings": sum(1 for m in meetings if m.start_at and d0 <= m.start_at < d1),
                         "deadlines": sum(1 for x in tasks_open if x.due_at and d0 <= x.due_at < d1)})

    dept = Counter()
    for r in inputs_open:
        for x in r.responses:
            if x.status == "pending":
                dept[x.department] += 1

    done = db.query(Task).filter(Task.status == "done", Task.due_at.isnot(None)).all()
    on_time = sum(1 for x in done if x.completed_at and x.completed_at <= x.due_at)

    return {
        "now": iso(t),
        "kpis": {
            "meetings_upcoming": len(upcoming),
            "meetings_today": sum(1 for i in today_items if i["type"] == "meeting"),
            "mom_pending": len(mom_pending),
            "tasks_open": len(tasks_open),
            "overdue": len(overdue),
            "due_week": len(due_week),
            "inputs_open": len(inputs_open),
            "depts_pending": sum(dept.values()),
            "review": db.query(Email).filter(Email.status == "review").count(),
            "unread_alerts": db.query(Alert).filter(Alert.read_at.is_(None)).count(),
            "drafts": db.query(Outbox).filter(Outbox.status.in_(["draft", "failed"])).count(),
            "emails_total": db.query(Email).count(),
            "on_time_rate": round(on_time / len(done) * 100) if done else None,
        },
        "today": today_items,
        "upcoming_meetings": [serial.meeting(m) for m in upcoming[:6]],
        "deadlines": [serial.task(x, t) for x in sorted([x for x in tasks_open if x.due_at], key=lambda x: x.due_at)[:8]],
        "mom_pending": [serial.meeting(m) for m in mom_pending[:6]],
        "inputs": [serial.input_req(r) for r in sorted(inputs_open, key=lambda r: r.due_at or t)[:6]],
        "dept_pending": [{"department": k, "pending": v} for k, v in dept.most_common(8)],
        "workload": workload,
        "alerts": [serial.alert(a) for a in db.query(Alert).order_by(Alert.created_at.desc(), Alert.id.desc()).limit(6)],
    }


# ================================================================ e-mails
class ApproveIn(BaseModel):
    extraction: dict[str, Any] = Field(default_factory=dict)


class SimulateIn(BaseModel):
    subject: str = Field(min_length=1, max_length=400)
    body: str = Field(default="", max_length=50000)
    sender_name: str = ""
    sender_email: str = ""
    attachments: list[str] = Field(default_factory=list)
    reply_to_email_id: int | None = None
    outgoing: bool = False


@router.get("/emails")
def list_emails(status: str | None = None, category: str | None = None, q: str | None = None,
                direction: str | None = None, page: int = Query(1, ge=1), size: int = Query(50, ge=1, le=200),
                user: User = Depends(current_user), db: Session = Depends(get_db)):
    qry = db.query(Email)
    if status:
        qry = qry.filter(Email.status == status)
    if category:
        qry = qry.filter(Email.category == category)
    if direction:
        qry = qry.filter(Email.direction == direction)
    if q:
        like = f"%{q.strip()}%"
        qry = qry.filter(or_(Email.subject.ilike(like), Email.body.ilike(like), Email.sender_name.ilike(like),
                             Email.sender_email.ilike(like)))
    total = qry.count()
    rows = qry.order_by(Email.received_at.desc(), Email.id.desc()).offset((page - 1) * size).limit(size).all()
    counts = dict(db.query(Email.status, services_count()).group_by(Email.status).all())
    return {"total": total, "items": [serial.email_brief(e) for e in rows], "counts": counts}


def services_count():
    from sqlalchemy import func

    return func.count(Email.id)


@router.get("/emails/{eid}")
def get_email(eid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    e = _get(db, Email, eid)
    out = serial.email_full(e)
    out["records"] = {
        "meetings": [serial.meeting(m) for m in db.query(Meeting).filter(Meeting.email_id == e.id)],
        "tasks": [serial.task(t) for t in db.query(Task).filter(Task.email_id == e.id)],
        "inputs": [serial.input_req(r) for r in db.query(InputRequest).filter(InputRequest.email_id == e.id)],
    }
    return out


@router.post("/emails/{eid}/approve")
def approve(eid: int, body: ApproveIn, user: User = Depends(require("manager")), db: Session = Depends(get_db)):
    with engine.write_lock:
        e = _get(db, Email, eid)
        if e.status == "processed" and e.links:
            raise HTTPException(409, "Already processed")
        x = body.extraction
        for k in ("meeting", "input_request"):
            if x.get(k) is not None and not isinstance(x[k], dict):
                raise HTTPException(400, f"Bad {k}")
        if x.get("tasks") is not None and not isinstance(x["tasks"], list):
            raise HTTPException(400, "Bad tasks")
        if x.get("meeting") and not x["meeting"].get("start_at"):
            raise HTTPException(400, "Meeting needs a date and time")
        links = approve_review(db, e, x, user=user.username)
        db.commit()
        return {"ok": True, "links": links}


@router.post("/emails/{eid}/ignore")
def ignore(eid: int, user: User = Depends(require("manager")), db: Session = Depends(get_db)):
    with engine.write_lock:
        e = _get(db, Email, eid)
        e.status = "ignored"
        services.audit(db, "email.ignored", user=user.username, ref_type="email", ref_id=e.id)
        db.commit()
        services.touch()
        return serial.email_brief(e)


@router.post("/emails/{eid}/reprocess")
def reproc(eid: int, user: User = Depends(require("manager")), db: Session = Depends(get_db)):
    with engine.write_lock:
        e = _get(db, Email, eid)
        if e.links:
            raise HTTPException(409, "This e-mail already created records. Edit those records instead.")
        reprocess(db, e, user=user.username)
        db.commit()
        return serial.email_full(e)


@router.post("/emails/simulate")
def simulate(body: SimulateIn, user: User = Depends(require("manager")), db: Session = Depends(get_db)):
    """Feed a pasted e-mail through the full pipeline (testing & demo)."""
    s = get_settings(db)
    raw: dict[str, Any] = {
        "subject": body.subject, "body": body.body,
        "sender_name": body.sender_name or ("Me" if body.outgoing else "Test Sender"),
        "sender_email": (s["my_email"] if body.outgoing else (body.sender_email or "sender@agency.example")),
        "to": [], "attachments": body.attachments, "received_at": now(),
        "message_id": f"<sim-{now():%Y%m%d%H%M%S}-{abs(hash(body.subject + body.body)) % 10**8}@orbit>",
        "folder": "Sent Items" if body.outgoing else "Inbox",
    }
    if body.reply_to_email_id:
        parent = _get(db, Email, body.reply_to_email_id)
        raw["in_reply_to"] = parent.message_id
        raw["conversation_id"] = parent.conversation_id or parent.message_id
        if not body.subject.lower().startswith("re:"):
            raw["subject"] = "RE: " + parent.subject
    with engine.write_lock:
        e = ingest(db, raw, source="manual", user=user.username)
        if e is None:
            raise HTTPException(409, "This exact e-mail was already processed")
        db.commit()
        return serial.email_full(e)


# ================================================================ meetings
class MeetingIn(BaseModel):
    title: str | None = Field(default=None, max_length=500)
    start_at: str | None = None
    end_at: str | None = None
    venue: str | None = None
    organizer_name: str | None = None
    organizer_email: str | None = None
    participants: list[dict] | None = None
    agenda: list[str] | None = None
    status: str | None = None
    mom_required: bool | None = None
    mom_status: str | None = None
    mom_owner_email: str | None = None
    notes: str | None = None


@router.get("/meetings")
def list_meetings(status: str | None = None, q: str | None = None, frm: str | None = Query(None, alias="from"),
                  to: str | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    qry = db.query(Meeting)
    if status == "mom_pending":
        qry = qry.filter(Meeting.status == "held", Meeting.mom_required.is_(True), Meeting.mom_status == "pending")
    elif status:
        qry = qry.filter(Meeting.status == status)
    if q:
        like = f"%{q}%"
        qry = qry.filter(or_(Meeting.title.ilike(like), Meeting.venue.ilike(like), Meeting.organizer_name.ilike(like)))
    if frm:
        qry = qry.filter(Meeting.start_at >= _dt(frm))
    if to:
        qry = qry.filter(Meeting.start_at < _dt(to))
    return [serial.meeting(m) for m in qry.order_by(Meeting.start_at.desc()).limit(500)]


@router.get("/meetings/{mid}")
def get_meeting(mid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    m = _get(db, Meeting, mid)
    out = serial.meeting(m)
    out["tasks"] = [serial.task(t) for t in db.query(Task).filter(Task.meeting_id == m.id)]
    out["email"] = serial.email_brief(db.get(Email, m.email_id)) if m.email_id and db.get(Email, m.email_id) else None
    out["mom_email"] = serial.email_brief(db.get(Email, m.mom_email_id)) if m.mom_email_id and db.get(Email, m.mom_email_id) else None
    out["outbox"] = [serial.outbox(o) for o in db.query(Outbox).filter(Outbox.ref_type == "meeting", Outbox.ref_id == m.id).order_by(Outbox.id.desc())]
    out["alerts"] = [serial.alert(a) for a in db.query(Alert).filter(Alert.ref_type == "meeting", Alert.ref_id == m.id).order_by(Alert.id.desc()).limit(20)]
    return out


def _apply_meeting(m: Meeting, body: MeetingIn) -> None:
    d = body.model_dump(exclude_unset=True)
    if "status" in d and d["status"] not in ("scheduled", "held", "cancelled"):
        raise HTTPException(400, "Bad status")
    if "mom_status" in d and d["mom_status"] not in ("pending", "received", "not_required"):
        raise HTTPException(400, "Bad MoM status")
    for k in ("start_at", "end_at"):
        if k in d:
            d[k] = _dt(d[k])
    for k, v in d.items():
        if k == "title" and not (v or "").strip():
            raise HTTPException(400, "Title is required")
        setattr(m, k, v.strip() if isinstance(v, str) and k not in ("notes",) else v)
    if m.start_at and m.end_at and m.end_at < m.start_at:
        raise HTTPException(400, "End time is before start time")
    if "mom_status" in d:
        m.mom_received_at = now() if d["mom_status"] == "received" else None
    if d.get("mom_required") is False:
        m.mom_status = "not_required"
    elif d.get("mom_required") is True and m.mom_status == "not_required":
        m.mom_status = "pending"
    if d.get("status") == "cancelled":
        m.mom_status = "not_required"


@router.post("/meetings")
def create_meeting(body: MeetingIn, user: User = Depends(require("manager")), db: Session = Depends(get_db)):
    if not body.title or not body.start_at:
        raise HTTPException(400, "Title and date/time are required")
    with engine.write_lock:
        m = Meeting(title=body.title.strip(), match_key=match_key(body.title), origin="manual")
        _apply_meeting(m, body)
        if not m.end_at:
            m.end_at = m.start_at + timedelta(hours=1)
        m.mom_owner_email = m.mom_owner_email or (m.organizer_email or "")
        db.add(m)
        db.flush()
        services.audit(db, "meeting.created", user=user.username, ref_type="meeting", ref_id=m.id, detail=m.title)
        db.commit()
        services.touch()
        return serial.meeting(m)


@router.patch("/meetings/{mid}")
def update_meeting(mid: int, body: MeetingIn, user: User = Depends(require("manager")), db: Session = Depends(get_db)):
    with engine.write_lock:
        m = _get(db, Meeting, mid)
        _apply_meeting(m, body)
        services.audit(db, "meeting.updated", user=user.username, ref_type="meeting", ref_id=m.id,
                       detail=", ".join(body.model_dump(exclude_unset=True).keys()))
        db.commit()
        services.touch()
        return serial.meeting(m)


@router.delete("/meetings/{mid}")
def delete_meeting(mid: int, user: User = Depends(require("admin")), db: Session = Depends(get_db)):
    with engine.write_lock:
        m = _get(db, Meeting, mid)
        db.query(Task).filter(Task.meeting_id == m.id).update({Task.meeting_id: None})
        services.audit(db, "meeting.deleted", user=user.username, ref_type="meeting", ref_id=m.id, detail=m.title)
        db.delete(m)
        db.commit()
        services.touch()
        return {"ok": True}


def _send_now(db: Session, *, kind: str, to: list[str], cc: list[str], subject: str, body: str,
              ref_type: str, ref_id: int, user: User) -> dict:
    s = get_settings(db)
    to = [a for a in dict.fromkeys(x.strip().lower() for x in to if x and "@" in x)]
    if not to:
        raise HTTPException(400, "No e-mail address to send to. Add one first.")
    o = Outbox(kind=kind, to_addrs=to, cc_addrs=[c for c in cc if c and c not in to], subject=subject, body=body,
               ref_type=ref_type, ref_id=ref_id, status="queued")
    db.add(o)
    db.flush()
    engine.send_one(db, o, s)
    services.audit(db, f"{kind}.sent", user=user.username, ref_type=ref_type, ref_id=ref_id, detail=f"to {', '.join(to)}: {o.status}")
    db.commit()
    return serial.outbox(o)


@router.post("/meetings/{mid}/followup")
def meeting_followup(mid: int, user: User = Depends(require("manager")), db: Session = Depends(get_db)):
    with engine.write_lock:
        m = _get(db, Meeting, mid)
        s = get_settings(db)
        when = services.fmt_dt(m.start_at)
        o = _send_now(db, kind="followup", to=[m.mom_owner_email or m.organizer_email], cc=[],
                      subject=f"Request for Minutes of Meeting — {m.title[:150]} [ORBIT#M-{m.id}]",
                      body=f"Dear {m.organizer_name or 'Sir/Madam'},\n\nReference the meeting \"{m.title}\" held on {when}"
                           f"{' at ' + m.venue if m.venue else ''}.\n\nYou are kindly requested to share the Minutes of "
                           f"Meeting by replying to this e-mail." + _sign(s),
                      ref_type="meeting", ref_id=m.id, user=user)
        m.followups_sent += 1
        db.commit()
        return o


@router.get("/meetings/{mid}/ics")
def meeting_ics(mid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    from fastapi.responses import Response

    m = _get(db, Meeting, mid)
    if not m.start_at:
        raise HTTPException(400, "Meeting has no time")
    f = "%Y%m%dT%H%M%S"
    end = m.end_at or m.start_at + timedelta(hours=1)
    esc = lambda s: (s or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")  # noqa: E731
    ics = "\r\n".join([
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//ORBIT//EN", "BEGIN:VEVENT", f"UID:orbit-m{m.id}@orbit",
        f"DTSTAMP:{now():{f}}", f"DTSTART:{m.start_at:{f}}", f"DTEND:{end:{f}}", f"SUMMARY:{esc(m.title)}",
        f"LOCATION:{esc(m.venue)}", f"DESCRIPTION:{esc(chr(10).join(m.agenda or []))}", "END:VEVENT", "END:VCALENDAR", ""])
    return Response(ics, media_type="text/calendar",
                    headers={"Content-Disposition": f'attachment; filename="meeting-M{m.id}.ics"'})


# ================================================================ tasks
class TaskIn(BaseModel):
    title: str | None = Field(default=None, max_length=500)
    kind: str | None = None
    doc_type: str | None = None
    details: str | None = None
    owner_name: str | None = None
    owner_email: str | None = None
    department: str | None = None
    due_at: str | None = None
    priority: str | None = None
    status: str | None = None
    meeting_id: int | None = None


@router.get("/tasks")
def list_tasks(state: str | None = None, kind: str | None = None, q: str | None = None,
               user: User = Depends(current_user), db: Session = Depends(get_db)):
    t = now()
    qry = db.query(Task)
    if state == "open":
        qry = qry.filter(Task.status == "open")
    elif state == "overdue":
        qry = qry.filter(Task.status == "open", Task.due_at < t)
    elif state == "week":
        qry = qry.filter(Task.status == "open", Task.due_at >= t, Task.due_at < t + timedelta(days=7))
    elif state in ("done", "cancelled"):
        qry = qry.filter(Task.status == state)
    if kind:
        qry = qry.filter(Task.kind == kind)
    if q:
        like = f"%{q}%"
        qry = qry.filter(or_(Task.title.ilike(like), Task.details.ilike(like), Task.owner_name.ilike(like)))
    rows = qry.order_by(Task.due_at.is_(None), Task.due_at, Task.id.desc()).limit(1000).all()
    return [serial.task(x, t) for x in rows]


@router.get("/tasks/{tid}")
def get_task(tid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    x = _get(db, Task, tid)
    out = serial.task(x)
    out["outbox"] = [serial.outbox(o) for o in db.query(Outbox).filter(Outbox.ref_type == "task", Outbox.ref_id == x.id).order_by(Outbox.id.desc())]
    return out


def _apply_task(x: Task, body: TaskIn, db: Session) -> None:
    d = body.model_dump(exclude_unset=True)
    if "kind" in d and d["kind"] not in ("deadline", "action", "document"):
        raise HTTPException(400, "Bad type")
    if "priority" in d and d["priority"] not in ("high", "normal", "low"):
        raise HTTPException(400, "Bad priority")
    if "status" in d and d["status"] not in ("open", "done", "cancelled"):
        raise HTTPException(400, "Bad status")
    if "due_at" in d:
        d["due_at"] = _dt(d["due_at"])
    if d.get("department"):
        dep = db.query(Department).filter(Department.name == d["department"]).first()
        if dep:
            x.owner_email = d.get("owner_email") or dep.email
            x.owner_name = d.get("owner_name") or dep.name
    for k, v in d.items():
        if k == "title" and not (v or "").strip():
            raise HTTPException(400, "Title is required")
        setattr(x, k, v.strip() if isinstance(v, str) and k != "details" else v)
    if "status" in d:
        x.completed_at = now() if d["status"] == "done" else None


@router.post("/tasks")
def create_task(body: TaskIn, user: User = Depends(require("manager")), db: Session = Depends(get_db)):
    if not body.title:
        raise HTTPException(400, "Title is required")
    with engine.write_lock:
        x = Task(title=body.title.strip(), match_key=match_key(body.title), origin="manual", kind=body.kind or "deadline")
        _apply_task(x, body, db)
        db.add(x)
        db.flush()
        services.audit(db, "task.created", user=user.username, ref_type="task", ref_id=x.id, detail=x.title)
        db.commit()
        services.touch()
        return serial.task(x)


@router.patch("/tasks/{tid}")
def update_task(tid: int, body: TaskIn, user: User = Depends(require("manager")), db: Session = Depends(get_db)):
    with engine.write_lock:
        x = _get(db, Task, tid)
        _apply_task(x, body, db)
        services.audit(db, "task.updated", user=user.username, ref_type="task", ref_id=x.id,
                       detail=", ".join(f"{k}={v}" for k, v in body.model_dump(exclude_unset=True).items() if k in ("status", "due_at")))
        db.commit()
        services.touch()
        return serial.task(x)


@router.delete("/tasks/{tid}")
def delete_task(tid: int, user: User = Depends(require("admin")), db: Session = Depends(get_db)):
    with engine.write_lock:
        x = _get(db, Task, tid)
        services.audit(db, "task.deleted", user=user.username, ref_type="task", ref_id=x.id, detail=x.title)
        db.delete(x)
        db.commit()
        services.touch()
        return {"ok": True}


@router.post("/tasks/{tid}/remind")
def task_remind(tid: int, user: User = Depends(require("manager")), db: Session = Depends(get_db)):
    with engine.write_lock:
        x = _get(db, Task, tid)
        s = get_settings(db)
        to = x.owner_email or s["my_email"]
        o = _send_now(db, kind="reminder", to=[to], cc=[],
                      subject=f"Reminder: {x.title[:150]}{' — due ' + services.fmt_dt(x.due_at) if x.due_at else ''} [ORBIT#T-{x.id}]",
                      body=f"Dear {x.owner_name or 'Sir/Madam'},\n\nThis is a reminder regarding:\n\n    {x.title}\n\n"
                           f"{'Due: ' + services.fmt_dt(x.due_at) if x.due_at else ''}\n\nPlease reply to this e-mail once it "
                           f"is complete, with the document attached." + _sign(s),
                      ref_type="task", ref_id=x.id, user=user)
        x.reminders_sent += 1
        db.commit()
        return o


# ================================================================ input requests
class InputIn(BaseModel):
    title: str | None = Field(default=None, max_length=500)
    details: str | None = None
    due_at: str | None = None
    status: str | None = None
    departments: list[str] | None = None


class RespIn(BaseModel):
    status: str


@router.get("/inputs")
def list_inputs(status: str | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    qry = db.query(InputRequest)
    if status:
        qry = qry.filter(InputRequest.status == status)
    return [serial.input_req(r) for r in qry.order_by(InputRequest.status != "open", InputRequest.due_at).limit(500)]


@router.get("/inputs/{rid}")
def get_input(rid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    r = _get(db, InputRequest, rid)
    out = serial.input_req(r)
    out["email"] = serial.email_brief(db.get(Email, r.email_id)) if r.email_id and db.get(Email, r.email_id) else None
    reply_ids = [x.email_id for x in r.responses if x.email_id]
    out["replies"] = [serial.email_brief(e) for e in db.query(Email).filter(Email.id.in_(reply_ids))] if reply_ids else []
    out["outbox"] = [serial.outbox(o) for o in db.query(Outbox).filter(Outbox.ref_type == "input", Outbox.ref_id == r.id).order_by(Outbox.id.desc())]
    return out


def _sync_status(r: InputRequest) -> None:
    if r.status == "cancelled":
        return
    if r.responses and all(x.status != "pending" for x in r.responses):
        if r.status != "complete":
            r.status, r.closed_at = "complete", now()
    else:
        r.status, r.closed_at = "open", None


@router.post("/inputs")
def create_input(body: InputIn, user: User = Depends(require("manager")), db: Session = Depends(get_db)):
    if not body.title or not body.departments:
        raise HTTPException(400, "Title and at least one department are required")
    with engine.write_lock:
        r = InputRequest(title=body.title.strip(), match_key=match_key(body.title), details=body.details or "",
                         due_at=_dt(body.due_at), origin="manual")
        dmap = {d.name: d for d in db.query(Department)}
        for name in dict.fromkeys(body.departments):
            if name not in dmap:
                raise HTTPException(400, f"Unknown department: {name}")
            r.responses.append(InputResponse(department=name, contact_email=dmap[name].email))
        db.add(r)
        db.flush()
        services.audit(db, "input.created", user=user.username, ref_type="input", ref_id=r.id, detail=r.title)
        db.commit()
        services.touch()
        return serial.input_req(r)


@router.patch("/inputs/{rid}")
def update_input(rid: int, body: InputIn, user: User = Depends(require("manager")), db: Session = Depends(get_db)):
    with engine.write_lock:
        r = _get(db, InputRequest, rid)
        d = body.model_dump(exclude_unset=True)
        if "title" in d:
            if not (d["title"] or "").strip():
                raise HTTPException(400, "Title is required")
            r.title = d["title"].strip()
        if "details" in d:
            r.details = d["details"] or ""
        if "due_at" in d:
            r.due_at = _dt(d["due_at"])
        if "departments" in d and d["departments"] is not None:
            dmap = {x.name: x for x in db.query(Department)}
            have = {x.department for x in r.responses}
            for name in d["departments"]:
                if name not in have:
                    if name not in dmap:
                        raise HTTPException(400, f"Unknown department: {name}")
                    r.responses.append(InputResponse(department=name, contact_email=dmap[name].email))
            for x in list(r.responses):
                if x.department not in d["departments"]:
                    if x.status == "received":
                        raise HTTPException(400, f"{x.department} already replied — it cannot be removed")
                    r.responses.remove(x)
        if "status" in d:
            if d["status"] not in ("open", "complete", "cancelled"):
                raise HTTPException(400, "Bad status")
            r.status = d["status"]
            r.closed_at = now() if d["status"] != "open" else None
        else:
            _sync_status(r)
        services.audit(db, "input.updated", user=user.username, ref_type="input", ref_id=r.id)
        db.commit()
        services.touch()
        return serial.input_req(r)


@router.patch("/inputs/{rid}/responses/{xid}")
def update_response(rid: int, xid: int, body: RespIn, user: User = Depends(require("manager")), db: Session = Depends(get_db)):
    if body.status not in ("pending", "received", "waived"):
        raise HTTPException(400, "Bad status")
    with engine.write_lock:
        r = _get(db, InputRequest, rid)
        x = next((x for x in r.responses if x.id == xid), None)
        if not x:
            raise HTTPException(404, "Not found")
        x.status = body.status
        x.received_at = now() if body.status == "received" else None
        _sync_status(r)
        services.audit(db, "input.response", user=user.username, ref_type="input", ref_id=r.id, detail=f"{x.department}: {body.status}")
        db.commit()
        services.touch()
        return serial.input_req(r)


@router.post("/inputs/{rid}/chase")
def chase_inputs(rid: int, user: User = Depends(require("manager")), db: Session = Depends(get_db)):
    with engine.write_lock:
        r = _get(db, InputRequest, rid)
        s = get_settings(db)
        pending = [x for x in r.responses if x.status == "pending"]
        if not pending:
            raise HTTPException(400, "Every department has replied")
        sent = []
        for x in pending:
            if not x.contact_email:
                continue
            sent.append(_send_now(db, kind="chase", to=[x.contact_email], cc=[],
                                  subject=f"Reminder: Inputs for {r.title[:150]}{' — due ' + services.fmt_dt(r.due_at) if r.due_at else ''} [ORBIT#I-{r.id}]",
                                  body=f"Dear Head of {x.department},\n\nYour inputs for \"{r.title}\" are awaited"
                                       f"{' (due ' + services.fmt_dt(r.due_at) + ')' if r.due_at else ''}. Kindly reply to "
                                       f"this e-mail with your inputs, or \"nil input\" if not applicable." + _sign(s),
                                  ref_type="input", ref_id=r.id, user=user))
            x.chases += 1
        if not sent:
            raise HTTPException(400, "No contact e-mail for the pending departments. Add them under Settings → Departments.")
        db.commit()
        return {"sent": len(sent), "items": sent}


@router.delete("/inputs/{rid}")
def delete_input(rid: int, user: User = Depends(require("admin")), db: Session = Depends(get_db)):
    with engine.write_lock:
        r = _get(db, InputRequest, rid)
        services.audit(db, "input.deleted", user=user.username, ref_type="input", ref_id=r.id, detail=r.title)
        db.delete(r)
        db.commit()
        services.touch()
        return {"ok": True}


# ================================================================ alerts & outbox
@router.get("/alerts")
def list_alerts(unread: bool = False, limit: int = Query(200, le=1000), user: User = Depends(current_user),
                db: Session = Depends(get_db)):
    qry = db.query(Alert)
    if unread:
        qry = qry.filter(Alert.read_at.is_(None))
    return [serial.alert(a) for a in qry.order_by(Alert.created_at.desc(), Alert.id.desc()).limit(limit)]


@router.post("/alerts/{aid}/read")
def read_alert(aid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    with engine.write_lock:
        a = _get(db, Alert, aid)
        a.read_at = a.read_at or now()
        db.commit()
        services.touch()
        return serial.alert(a)


@router.post("/alerts/read-all")
def read_all(user: User = Depends(current_user), db: Session = Depends(get_db)):
    with engine.write_lock:
        n = db.query(Alert).filter(Alert.read_at.is_(None)).update({Alert.read_at: now()})
        db.commit()
        services.touch()
        return {"updated": n}


class OutboxEdit(BaseModel):
    to: list[str] | None = None
    cc: list[str] | None = None
    subject: str | None = Field(default=None, max_length=500)
    body: str | None = None


@router.get("/outbox")
def list_outbox(status: str | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    qry = db.query(Outbox)
    if status == "pending":
        qry = qry.filter(Outbox.status.in_(["draft", "queued", "failed"]))
    elif status:
        qry = qry.filter(Outbox.status == status)
    return [serial.outbox(o) for o in qry.order_by(Outbox.created_at.desc(), Outbox.id.desc()).limit(500)]


@router.patch("/outbox/{oid}")
def edit_outbox(oid: int, body: OutboxEdit, user: User = Depends(require("manager")), db: Session = Depends(get_db)):
    with engine.write_lock:
        o = _get(db, Outbox, oid)
        if o.status not in ("draft", "failed", "queued"):
            raise HTTPException(409, "Already sent")
        d = body.model_dump(exclude_unset=True)
        if "to" in d:
            to = [a.strip().lower() for a in d["to"] if "@" in a]
            if not to:
                raise HTTPException(400, "Add at least one valid address")
            o.to_addrs = to
        if "cc" in d:
            o.cc_addrs = [a.strip().lower() for a in d["cc"] if "@" in a]
        if d.get("subject") is not None:
            o.subject = d["subject"]
        if d.get("body") is not None:
            o.body = d["body"]
        db.commit()
        services.touch()
        return serial.outbox(o)


@router.post("/outbox/{oid}/send")
def send_outbox(oid: int, user: User = Depends(require("manager")), db: Session = Depends(get_db)):
    with engine.write_lock:
        o = _get(db, Outbox, oid)
        if o.status == "sent":
            raise HTTPException(409, "Already sent")
        if o.status == "discarded":
            raise HTTPException(409, "This draft was discarded")
        engine.send_one(db, o, get_settings(db))
        if o.status != "sent":
            o.status = "failed"
        services.audit(db, "outbox.sent", user=user.username, ref_type=o.ref_type, ref_id=o.ref_id, detail=f"{o.subject} → {o.status}")
        db.commit()
        return serial.outbox(o)


@router.post("/outbox/{oid}/discard")
def discard_outbox(oid: int, user: User = Depends(require("manager")), db: Session = Depends(get_db)):
    with engine.write_lock:
        o = _get(db, Outbox, oid)
        if o.status == "sent":
            raise HTTPException(409, "Already sent")
        o.status = "discarded"
        services.audit(db, "outbox.discarded", user=user.username, ref_type=o.ref_type, ref_id=o.ref_id, detail=o.subject)
        db.commit()
        services.touch()
        return serial.outbox(o)


# ================================================================ search / calendar / analytics
@router.get("/search")
def search(q: str = Query(..., min_length=2, max_length=100), user: User = Depends(current_user), db: Session = Depends(get_db)):
    like = f"%{q.strip()}%"
    return {
        "meetings": [serial.meeting(m) for m in db.query(Meeting).filter(or_(Meeting.title.ilike(like), Meeting.venue.ilike(like))).limit(10)],
        "tasks": [serial.task(t) for t in db.query(Task).filter(or_(Task.title.ilike(like), Task.details.ilike(like), Task.owner_name.ilike(like))).limit(10)],
        "inputs": [serial.input_req(r) for r in db.query(InputRequest).filter(InputRequest.title.ilike(like)).limit(10)],
        "emails": [serial.email_brief(e) for e in db.query(Email).filter(or_(Email.subject.ilike(like), Email.sender_name.ilike(like), Email.body.ilike(like))).order_by(Email.received_at.desc()).limit(10)],
    }


@router.get("/calendar")
def calendar(frm: str = Query(..., alias="from"), to: str = Query(...), user: User = Depends(current_user),
             db: Session = Depends(get_db)):
    a, b = _dt(frm), _dt(to)
    if not a or not b or (b - a).days > 62:
        raise HTTPException(400, "Range too large")
    t = now()
    ev = []
    for m in db.query(Meeting).filter(Meeting.start_at >= a, Meeting.start_at < b):
        ev.append({"type": "meeting", "id": m.id, "title": m.title, "start": iso(m.start_at), "end": iso(m.end_at),
                   "status": m.status, "venue": m.venue})
    for x in db.query(Task).filter(Task.due_at >= a, Task.due_at < b, Task.status != "cancelled"):
        ev.append({"type": "task", "id": x.id, "title": x.title, "start": iso(x.due_at), "end": None,
                   "status": serial.task_state(x, t), "kind": x.kind})
    for r in db.query(InputRequest).filter(InputRequest.due_at >= a, InputRequest.due_at < b, InputRequest.status != "cancelled"):
        ev.append({"type": "input", "id": r.id, "title": r.title, "start": iso(r.due_at), "end": None, "status": r.status})
    return sorted(ev, key=lambda e: e["start"])


@router.get("/analytics")
def analytics(user: User = Depends(current_user), db: Session = Depends(get_db)):
    t = now()
    tasks = db.query(Task).all()
    done = [x for x in tasks if x.status == "done"]
    dated_done = [x for x in done if x.due_at and x.completed_at]
    on_time = sum(1 for x in dated_done if x.completed_at <= x.due_at)
    meetings = db.query(Meeting).all()
    held = [m for m in meetings if m.status == "held" and m.mom_required]
    mom_delays = [(m.mom_received_at - (m.end_at or m.start_at)).total_seconds() / 3600
                  for m in held if m.mom_status == "received" and m.mom_received_at and m.start_at]

    dept: dict[str, dict] = defaultdict(lambda: {"requests": 0, "received": 0, "pending": 0, "hours": []})
    for r in db.query(InputRequest).all():
        for x in r.responses:
            d = dept[x.department]
            d["requests"] += 1
            if x.status == "received":
                d["received"] += 1
                if x.received_at and r.created_at:
                    d["hours"].append((x.received_at - r.created_at).total_seconds() / 3600)
            elif x.status == "pending":
                d["pending"] += 1
    dept_rows = sorted([{"department": k, "requests": v["requests"], "received": v["received"], "pending": v["pending"],
                         "avg_reply_hours": round(sum(v["hours"]) / len(v["hours"]), 1) if v["hours"] else None}
                        for k, v in dept.items()], key=lambda r: (-r["pending"], r["department"]))

    cats = Counter(e.category for e in db.query(Email).all())
    weeks = []
    start = (t - timedelta(days=t.weekday())).replace(hour=0, minute=0, second=0) - timedelta(weeks=7)
    emails = db.query(Email.received_at).filter(Email.received_at >= start).all()
    for i in range(8):
        w0 = start + timedelta(weeks=i)
        w1 = w0 + timedelta(weeks=1)
        weeks.append({"week": w0.date().isoformat(),
                      "emails": sum(1 for (r,) in emails if w0 <= r < w1),
                      "completed": sum(1 for x in done if x.completed_at and w0 <= x.completed_at < w1),
                      "due": sum(1 for x in tasks if x.due_at and w0 <= x.due_at < w1)})
    return {
        "tasks": {"total": len(tasks), "open": sum(1 for x in tasks if x.status == "open"), "done": len(done),
                  "overdue": sum(1 for x in tasks if x.status == "open" and x.due_at and x.due_at < t),
                  "on_time": on_time, "late": len(dated_done) - on_time,
                  "on_time_rate": round(on_time / len(dated_done) * 100) if dated_done else None},
        "meetings": {"total": len(meetings), "held": sum(1 for m in meetings if m.status == "held"),
                     "cancelled": sum(1 for m in meetings if m.status == "cancelled"),
                     "mom_received": sum(1 for m in held if m.mom_status == "received"),
                     "mom_pending": sum(1 for m in held if m.mom_status == "pending"),
                     "avg_mom_hours": round(sum(mom_delays) / len(mom_delays), 1) if mom_delays else None},
        "departments": dept_rows,
        "categories": [{"category": k, "count": v} for k, v in cats.most_common()],
        "weeks": weeks,
        "followups": {"sent": db.query(Outbox).filter(Outbox.status == "sent").count(),
                      "drafts": db.query(Outbox).filter(Outbox.status == "draft").count()},
    }
