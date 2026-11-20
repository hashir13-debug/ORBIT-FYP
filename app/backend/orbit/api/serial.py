"""Turn ORM rows into JSON for the UI."""
from __future__ import annotations

from datetime import datetime

from ..models import Alert, Department, Email, InputRequest, Meeting, Outbox, Task, User
from ..timeutil import iso, now


def task_state(t: Task, at: datetime | None = None) -> str:
    at = at or now()
    if t.status != "open":
        return t.status
    if t.due_at and t.due_at < at:
        return "overdue"
    return "open"


def user(u: User) -> dict:
    return {"id": u.id, "username": u.username, "full_name": u.full_name, "email": u.email, "role": u.role,
            "active": u.active, "must_change_password": u.must_change_password,
            "last_login": iso(u.last_login), "created_at": iso(u.created_at)}


def email_brief(e: Email) -> dict:
    return {"id": e.id, "subject": e.subject, "sender_name": e.sender_name, "sender_email": e.sender_email,
            "received_at": iso(e.received_at), "category": e.category, "confidence": e.confidence, "status": e.status,
            "direction": e.direction, "engine": e.engine, "attachments": e.attachments or [],
            "snippet": " ".join((e.body or "").split())[:160], "links": e.links or []}


def email_full(e: Email) -> dict:
    return {**email_brief(e), "body": e.body, "to": e.to_addrs, "cc": e.cc_addrs, "folder": e.folder,
            "source": e.source, "message_id": e.message_id, "extraction": e.extraction or {}}


def meeting(m: Meeting) -> dict:
    return {"id": m.id, "ref": f"M-{m.id}", "title": m.title, "start_at": iso(m.start_at), "end_at": iso(m.end_at),
            "venue": m.venue, "organizer_name": m.organizer_name, "organizer_email": m.organizer_email,
            "participants": m.participants or [], "agenda": m.agenda or [], "status": m.status,
            "mom_required": m.mom_required, "mom_status": m.mom_status, "mom_owner_email": m.mom_owner_email,
            "mom_received_at": iso(m.mom_received_at), "mom_email_id": m.mom_email_id,
            "followups_sent": m.followups_sent, "notes": m.notes, "origin": m.origin, "email_id": m.email_id,
            "created_at": iso(m.created_at)}


def task(t: Task, at: datetime | None = None) -> dict:
    return {"id": t.id, "ref": f"T-{t.id}", "kind": t.kind, "doc_type": t.doc_type, "title": t.title,
            "details": t.details, "owner_name": t.owner_name, "owner_email": t.owner_email, "department": t.department,
            "due_at": iso(t.due_at), "priority": t.priority, "status": t.status, "state": task_state(t, at),
            "completed_at": iso(t.completed_at), "completion_email_id": t.completion_email_id,
            "reminders_sent": t.reminders_sent, "origin": t.origin, "email_id": t.email_id, "meeting_id": t.meeting_id,
            "created_at": iso(t.created_at)}


def input_req(r: InputRequest) -> dict:
    resp = [{"id": x.id, "department": x.department, "contact_email": x.contact_email, "status": x.status,
             "received_at": iso(x.received_at), "email_id": x.email_id, "chases": x.chases} for x in r.responses]
    return {"id": r.id, "ref": f"I-{r.id}", "title": r.title, "details": r.details, "due_at": iso(r.due_at),
            "status": r.status, "origin": r.origin, "email_id": r.email_id, "created_at": iso(r.created_at),
            "closed_at": iso(r.closed_at), "responses": resp,
            "received": sum(1 for x in resp if x["status"] != "pending"), "total": len(resp)}


def alert(a: Alert) -> dict:
    return {"id": a.id, "kind": a.kind, "severity": a.severity, "title": a.title, "message": a.message,
            "ref_type": a.ref_type, "ref_id": a.ref_id, "created_at": iso(a.created_at), "read": a.read_at is not None}


def outbox(o: Outbox) -> dict:
    return {"id": o.id, "kind": o.kind, "to": o.to_addrs, "cc": o.cc_addrs, "subject": o.subject, "body": o.body,
            "ref_type": o.ref_type, "ref_id": o.ref_id, "status": o.status, "error": o.error, "attempts": o.attempts,
            "created_at": iso(o.created_at), "sent_at": iso(o.sent_at)}


def department(d: Department) -> dict:
    return {"id": d.id, "name": d.name, "code": d.code, "head": d.head, "email": d.email, "aliases": d.aliases or []}
