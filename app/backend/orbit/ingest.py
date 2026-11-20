"""E-mail -> tracked records.

For every new message:
 1. de-duplicate (same Message-ID is never processed twice)
 2. drop auto-replies / newsletters (ignore rules from Settings)
 3. analyse (rules engine, optionally Claude)
 4. if it answers something we track, CLOSE THE LOOP (MoM received, a
    department's inputs received, a document submitted, a meeting
    cancelled or rescheduled) instead of creating duplicates
 5. otherwise create meetings / tasks / input trackers, or park the mail in
    Review when the engine is not sure enough
"""
from __future__ import annotations

import hashlib
import logging
import re
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy.orm import Session

from . import services
from .extractor import analyse_email, clean_subject, match_key
from .models import Department, Email, InputRequest, InputResponse, Meeting, Task
from .settings_store import get_settings
from .timeutil import now, to_local

log = logging.getLogger("orbit.ingest")


# ------------------------------------------------------------------ helpers
def _addr_list(v: Any) -> list[dict]:
    out = []
    for r in v or []:
        if isinstance(r, str):
            m = re.match(r"\s*(.*?)\s*<([^>]+)>", r)
            out.append({"name": m.group(1).strip('" ') if m else "", "email": (m.group(2) if m else r).strip().lower()})
        else:
            out.append({"name": (r.get("name") or "").strip(), "email": (r.get("email") or "").strip().lower()})
    return [r for r in out if r["email"] or r["name"]]


def normalise(raw: dict[str, Any], source: str) -> dict[str, Any]:
    e = dict(raw)
    e["subject"] = (raw.get("subject") or "").strip()[:500]
    e["body"] = (raw.get("body") or "")[:100000]
    e["sender_email"] = (raw.get("sender_email") or "").strip().lower()
    e["sender_name"] = (raw.get("sender_name") or "").strip()
    e["to"] = _addr_list(raw.get("to"))
    e["cc"] = _addr_list(raw.get("cc"))
    rec = raw.get("received_at") or now()
    if isinstance(rec, str):
        rec = datetime.fromisoformat(rec)
    e["received_at"] = to_local(rec)
    if not raw.get("message_id"):
        h = hashlib.sha1(f"{e['sender_email']}|{e['subject']}|{e['received_at']}|{e['body'][:500]}".encode()).hexdigest()
        e["message_id"] = f"<orbit-{h}>"
    e["attachments"] = [str(a) for a in raw.get("attachments") or []]
    e["source"] = source
    return e


def _dt(v: Any) -> datetime | None:
    if not v:
        return None
    if isinstance(v, datetime):
        return v
    try:
        return datetime.fromisoformat(str(v))
    except ValueError:
        return None


def departments_payload(db: Session) -> list[dict]:
    return [{"name": d.name, "code": d.code, "head": d.head, "email": d.email, "aliases": d.aliases or []}
            for d in db.query(Department).order_by(Department.name)]


def dept_for_sender(db: Session, email: str, name: str) -> Department | None:
    email = (email or "").lower()
    for d in db.query(Department):
        if d.email and d.email.lower() == email:
            return d
    n = re.sub(r"[^a-z]", "", re.sub(r"\b(mr|ms|mrs|dr|engr)\b\.?", "", (name or "").lower()))
    if n:
        for d in db.query(Department):
            h = re.sub(r"[^a-z]", "", re.sub(r"\b(mr|ms|mrs|dr|engr)\b\.?", "", (d.head or "").lower()))
            if h and h == n:
                return d
    return None


def is_ignored(e: dict, settings: dict) -> str | None:
    sender = f"{e['sender_name']} {e['sender_email']}".lower()
    for s in settings.get("ignore_senders") or []:
        if s.lower() in sender:
            return f"sender matches '{s}'"
    hay = f"{e['subject']}\n{e['body'][:1500]}".lower()
    for k in settings.get("ignore_keywords") or []:
        if k.lower() in hay:
            return f"contains '{k}'"
    return None


# ------------------------------------------------------------------ main entry
def ingest(db: Session, raw: dict[str, Any], *, source: str = "demo", user: str = "system") -> Email | None:
    settings = get_settings(db)
    e = normalise(raw, source)
    if db.query(Email.id).filter(Email.message_id == e["message_id"]).first():
        return None
    my = (settings.get("my_email") or "").lower()
    direction = "out" if (e["sender_email"] and e["sender_email"] == my) or "sent" in (e.get("folder") or "").lower() else "in"
    e["direction"] = direction
    row = Email(
        message_id=e["message_id"], source=source, folder=e.get("folder") or "Inbox", direction=direction,
        subject=e["subject"], sender_name=e["sender_name"], sender_email=e["sender_email"], to_addrs=e["to"],
        cc_addrs=e["cc"], received_at=e["received_at"], body=e["body"], attachments=e["attachments"],
        conversation_id=(e.get("conversation_id") or "")[:300], in_reply_to=(e.get("in_reply_to") or "")[:500],
    )
    db.add(row)
    db.flush()

    reason = is_ignored(e, settings)
    if reason:
        row.status, row.category, row.confidence = "ignored", "ignored", 1.0
        row.extraction = {"ignored_reason": reason}
        services.touch()
        return row

    result = analyse_email(e, ref=e["received_at"], departments=departments_payload(db), settings=settings)
    row.extraction = result
    row.category = result["category"]
    row.confidence = result["confidence"]
    row.engine = result.get("engine", "rules")

    links = link_reply(db, row, result, settings)
    if links:
        row.links = links
        row.status = "processed"
        if row.category in ("info", "input_request", "action", "deadline", "document"):
            row.category = "reply"
        services.audit(db, "email.linked", ref_type="email", ref_id=row.id, detail=row.subject)
        services.touch()
        return row

    if row.category == "info":
        row.status = "processed" if result["confidence"] >= settings["auto_accept_confidence"] else "review"
    elif result["confidence"] < settings["auto_accept_confidence"]:
        row.status = "review"
    else:
        row.links = apply_extraction(db, row, result, settings, user=user)
        row.status = "processed"
    if row.status == "review":
        services.add_alert(db, kind="info", title=f"Check e-mail: {row.subject[:120]}",
                           message="ORBIT was not sure about this e-mail. Please confirm the details.",
                           ref_type="email", ref_id=row.id, dedupe_key=f"review:{row.id}")
    services.touch()
    return row


# ------------------------------------------------------------------ loop closing
def _find_targets(db: Session, email: Email, result: dict) -> dict[str, list]:
    """Records this e-mail is about: by ORBIT tag, by thread, or by subject."""
    out: dict[str, list] = {"meeting": [], "task": [], "input": []}
    tag = (result.get("signals") or {}).get("tag")
    if tag:
        kind, num = tag.split("-")
        obj = {"M": (Meeting, "meeting"), "T": (Task, "task"), "I": (InputRequest, "input")}.get(kind)
        if obj:
            rec = db.get(obj[0], int(num))
            if rec:
                out[obj[1]].append(rec)
                return out
    key = match_key(email.subject)
    sigs = result.get("signals") or {}
    if not (sigs.get("is_reply") or sigs.get("is_forward") or email.in_reply_to):
        return out
    # same conversation -> records created from earlier mails of that thread
    thread_email_ids = []
    if email.conversation_id:
        thread_email_ids = [i for (i,) in db.query(Email.id).filter(Email.conversation_id == email.conversation_id, Email.id != email.id)]
    if email.in_reply_to:
        parent = db.query(Email).filter(Email.message_id == email.in_reply_to).first()
        if parent:
            thread_email_ids.append(parent.id)
    for model, name in ((Meeting, "meeting"), (Task, "task"), (InputRequest, "input")):
        q = []
        if thread_email_ids:
            q = db.query(model).filter(model.email_id.in_(thread_email_ids)).all()
        if not q and key:
            q = db.query(model).filter(model.match_key == key).order_by(model.id.desc()).limit(3).all()
        out[name] = q
    return out


def link_reply(db: Session, email: Email, result: dict, settings: dict) -> list[dict]:
    targets = _find_targets(db, email, result)
    if not any(targets.values()):
        return []
    sigs = result.get("signals") or {}
    links: list[dict] = []
    t = email.received_at

    for m in targets["meeting"]:
        change = result.get("status_change")
        if change == "cancelled" and m.status != "cancelled":
            m.status = "cancelled"
            m.mom_status = "not_required"
            links.append({"type": "meeting", "id": m.id, "action": "cancelled"})
            services.add_alert(db, kind="info", severity="warning", title=f"Meeting cancelled: {m.title}",
                               message=f"{email.sender_name or email.sender_email} cancelled this meeting.",
                               ref_type="meeting", ref_id=m.id, dedupe_key=f"cancel:{m.id}:{email.id}")
        elif change == "postponed" and result.get("meeting") and result["meeting"].get("start_at"):
            new_start = _dt(result["meeting"]["start_at"])
            if new_start and new_start != m.start_at:
                old = m.start_at
                dur = (m.end_at - m.start_at) if (m.end_at and m.start_at) else None
                m.start_at = new_start
                m.end_at = _dt(result["meeting"].get("end_at")) or (new_start + dur if dur else None)
                if result["meeting"].get("venue"):
                    m.venue = result["meeting"]["venue"]
                m.status = "scheduled"
                m.mom_status = "pending" if m.mom_required else "not_required"
                m.notes = (m.notes + "\n" if m.notes else "") + f"Rescheduled from {services.fmt_dt(old)} ({email.subject})"
                links.append({"type": "meeting", "id": m.id, "action": "rescheduled"})
                services.add_alert(db, kind="info", severity="warning", title=f"Meeting rescheduled: {m.title}",
                                   message=f"New time: {services.fmt_dt(m.start_at)} (was {services.fmt_dt(old)}).",
                                   ref_type="meeting", ref_id=m.id, dedupe_key=f"resched:{m.id}:{email.id}")
        elif sigs.get("mom") and m.mom_status == "pending":
            m.mom_status = "received"
            m.mom_received_at = t
            m.mom_email_id = email.id
            if m.status == "scheduled" and m.start_at and m.start_at <= t:
                m.status = "held"
            links.append({"type": "meeting", "id": m.id, "action": "mom_received"})
            services.add_alert(db, kind="info", title=f"MoM received: {m.title}",
                               message=f"From {email.sender_name or email.sender_email}.",
                               ref_type="meeting", ref_id=m.id, dedupe_key=f"mom:{m.id}")
        if links:
            services.audit(db, f"meeting.{links[-1]['action']}", ref_type="meeting", ref_id=m.id, detail=email.subject)

    for req in targets["input"]:
        if req.status != "open":
            continue
        dept = dept_for_sender(db, email.sender_email, email.sender_name)
        if not dept:
            continue
        resp = next((r for r in req.responses if r.department == dept.name), None)
        given = sigs.get("input_provided") or sigs.get("submission") or bool(email.attachments)
        if resp and resp.status == "pending" and given:
            resp.status = "received"
            resp.received_at = t
            resp.email_id = email.id
            links.append({"type": "input", "id": req.id, "action": f"received:{dept.name}"})
            services.audit(db, "input.received", ref_type="input", ref_id=req.id, detail=dept.name)
            if all(r.status != "pending" for r in req.responses):
                req.status = "complete"
                req.closed_at = t
                services.add_alert(db, kind="info", title=f"All inputs received: {req.title}",
                                   ref_type="input", ref_id=req.id, dedupe_key=f"inputs-done:{req.id}")

    for task in targets["task"]:
        if task.status != "open":
            continue
        submitted = sigs.get("submission") or (email.attachments and email.direction == "out")
        # the PM sending the document, or the owner answering, completes it
        by_owner = email.direction == "out" or (task.owner_email and task.owner_email == email.sender_email)
        if submitted and by_owner:
            task.status = "done"
            task.completed_at = t
            task.completion_email_id = email.id
            links.append({"type": "task", "id": task.id, "action": "completed"})
            services.audit(db, "task.completed", ref_type="task", ref_id=task.id, detail=f"by e-mail: {email.subject}")
    return links


# ------------------------------------------------------------------ record creation
def apply_extraction(db: Session, email: Email | None, result: dict, settings: dict, *, user: str = "system") -> list[dict]:
    links: list[dict] = []
    direction = result.get("direction") or (email.direction if email else "in")
    subj = email.subject if email else result.get("title", "")
    key = match_key(subj)
    t_now = email.received_at if email else now()

    m = result.get("meeting")
    meeting_row: Meeting | None = None
    if m and settings.get("track_meetings", True) and _dt(m.get("start_at")):
        start = _dt(m["start_at"])
        # the same meeting forwarded or re-sent: update instead of duplicating
        existing = db.query(Meeting).filter(Meeting.match_key == key, Meeting.status != "cancelled").all() if key else []
        existing = [x for x in existing if x.start_at and abs((x.start_at - start).days) <= 1]
        meeting_row = existing[0] if existing else Meeting(title=m.get("title") or clean_subject(subj) or "Meeting",
                                                           match_key=key, origin="ai" if user == "system" else "manual")
        meeting_row.email_id = meeting_row.email_id or (email.id if email else None)
        meeting_row.start_at = start
        meeting_row.end_at = _dt(m.get("end_at"))
        meeting_row.venue = m.get("venue") or meeting_row.venue or ""
        meeting_row.organizer_name = m.get("organizer_name") or meeting_row.organizer_name or ""
        meeting_row.organizer_email = (m.get("organizer_email") or meeting_row.organizer_email or "").lower()
        meeting_row.mom_owner_email = meeting_row.mom_owner_email or meeting_row.organizer_email
        meeting_row.participants = m.get("participants") or meeting_row.participants or []
        meeting_row.agenda = m.get("agenda") or meeting_row.agenda or []
        if meeting_row.end_at is None and start:
            meeting_row.end_at = start + timedelta(hours=1)
        if not existing:
            db.add(meeting_row)
            db.flush()
            links.append({"type": "meeting", "id": meeting_row.id, "action": "created"})
            services.audit(db, "meeting.created", user=user, ref_type="meeting", ref_id=meeting_row.id, detail=meeting_row.title)
        else:
            links.append({"type": "meeting", "id": meeting_row.id, "action": "updated"})

    ir = result.get("input_request")
    tracked_input = False
    if ir and settings.get("track_inputs", True) and direction == "out" and ir.get("departments"):
        req = InputRequest(email_id=email.id if email else None, title=ir.get("title") or clean_subject(subj),
                           match_key=key, details=(email.body[:1000] if email else ""), due_at=_dt(ir.get("due_at")),
                           origin="ai" if user == "system" else "manual")
        dmap = {d.name: d for d in db.query(Department)}
        for name in dict.fromkeys(ir["departments"]):
            d = dmap.get(name)
            req.responses.append(InputResponse(department=name, contact_email=(d.email if d else "")))
        db.add(req)
        db.flush()
        tracked_input = True
        links.append({"type": "input", "id": req.id, "action": "created"})
        services.audit(db, "input.created", user=user, ref_type="input", ref_id=req.id, detail=req.title)

    if direction == "in":
        tasks = list(result.get("tasks") or [])
        if ir and not tracked_input and settings.get("track_inputs", True):
            due = ir.get("due_at")
            if not any(t.get("due_at") == due for t in tasks):
                tasks.append({"kind": "deadline", "doc_type": "", "title": f"Provide inputs: {ir.get('title')}",
                              "details": "Inputs requested from your office.", "owner": "", "due_at": due})
        for t in tasks:
            kind = t.get("kind") or "action"
            if kind == "document" and not settings.get("track_documents", True):
                continue
            if kind == "deadline" and not settings.get("track_deadlines", True):
                continue
            if kind == "action" and not settings.get("track_actions", True):
                continue
            due = _dt(t.get("due_at"))
            title = (t.get("title") or clean_subject(subj))[:500]
            dup = db.query(Task).filter(Task.match_key == key, Task.title == title, Task.status != "cancelled").first()
            if dup and dup.due_at == due:
                continue
            owner = t.get("owner") or ""
            dept = db.query(Department).filter(Department.name == owner).first() if owner else None
            row = Task(email_id=email.id if email else None, meeting_id=meeting_row.id if meeting_row else None,
                       kind=kind, doc_type=t.get("doc_type") or "", title=title, match_key=key,
                       details=t.get("details") or "", owner_name=owner, department=dept.name if dept else "",
                       owner_email=(dept.email if dept else ""), due_at=due,
                       priority="high" if due and due - t_now <= timedelta(days=1) else "normal",
                       source_text=t.get("details") or "", origin="ai" if user == "system" else "manual")
            db.add(row)
            db.flush()
            links.append({"type": "task", "id": row.id, "action": "created"})
            services.audit(db, "task.created", user=user, ref_type="task", ref_id=row.id, detail=row.title)
    return links


def approve_review(db: Session, email: Email, extraction: dict, *, user: str) -> list[dict]:
    settings = get_settings(db)
    merged = {**(email.extraction or {}), **extraction}
    email.extraction = merged
    email.category = merged.get("category", email.category)
    links = apply_extraction(db, email, merged, settings, user=user)
    email.links = links
    email.status = "processed"
    services.audit(db, "email.approved", user=user, ref_type="email", ref_id=email.id, detail=email.subject)
    services.touch()
    return links


def reprocess(db: Session, email: Email, *, user: str) -> Email:
    """Run the engine again (e.g. after changing settings or departments)."""
    settings = get_settings(db)
    e = {"subject": email.subject, "body": email.body, "sender_email": email.sender_email, "sender_name": email.sender_name,
         "to": email.to_addrs, "cc": email.cc_addrs, "attachments": email.attachments, "direction": email.direction,
         "in_reply_to": email.in_reply_to}
    result = analyse_email(e, ref=email.received_at, departments=departments_payload(db), settings=settings)
    email.extraction = result
    email.category = result["category"]
    email.confidence = result["confidence"]
    email.status = "review"
    services.audit(db, "email.reprocessed", user=user, ref_type="email", ref_id=email.id)
    services.touch()
    return email
