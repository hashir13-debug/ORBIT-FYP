"""Reminder & follow-up engine (runs every minute).

Rules, all driven by Settings:
  * Before a deadline / meeting / input due time: one reminder per configured
    offset. If ORBIT was off and several offsets passed, only the latest one
    fires (no burst of stale reminders).
  * After a deadline passes and the task is still open: an overdue alert, then
    repeats every N hours up to a maximum; from the Nth chase the escalation
    address is copied.
  * After a meeting ends: it is marked held; if no MoM arrives within the grace
    period a polite follow-up goes to the organiser, repeated up to a maximum.
  * Open input requests: each department that has not replied is reminded
    before the due time and chased after it.
Every alert/e-mail has a dedupe key that includes the due time, so nothing is
ever sent twice, and a rescheduled item starts a fresh cycle automatically.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from . import services
from .models import Alert, InputRequest, Meeting, Task
from .services import fmt_dt
from .timeutil import now as _now

SIGN = "\n\nRegards,\n{my_name}\n{org_name}\n\n— Sent by ORBIT (automated project follow-up). Reply to this e-mail to update the record."


def _sign(s: dict) -> str:
    return SIGN.format(my_name=s.get("my_name") or "Project Manager", org_name=s.get("org_name") or "")


def _latest_offset(due: datetime, offsets: list[int], at: datetime) -> int | None:
    """Smallest offset whose fire time has passed (and due not yet reached)."""
    if at >= due:
        return None
    passed = [o for o in offsets if due - timedelta(minutes=o) <= at]
    return min(passed) if passed else None


def _next_step(db: Session, prefix: str, start: datetime, at: datetime, repeat_h: int, max_n: int) -> int | None:
    """Follow-ups go out one at a time, at least `repeat_h` apart, even if ORBIT
    was switched off for days (never a burst, never straight to escalation)."""
    if at < start or max_n <= 0:
        return None
    rows = (db.query(Alert.created_at).filter(Alert.dedupe_key.like(prefix + "%"))
            .order_by(Alert.created_at.desc()).all())
    n = len(rows)
    if n >= max_n:
        return None
    if n and at < rows[0][0] + timedelta(hours=max(repeat_h, 1)):
        return None
    return n


def _left(due: datetime, at: datetime) -> str:
    d = due - at
    mins = int(d.total_seconds() // 60)
    if mins < 60:
        return f"{mins} min"
    if mins < 60 * 24:
        return f"{mins // 60} h {mins % 60:02d} min"
    return f"{d.days} day{'s' if d.days != 1 else ''}"


def run_cycle(db: Session, settings: dict, at: datetime | None = None) -> dict:
    at = at or _now()
    stats = {"alerts": 0, "emails": 0, "meetings_held": 0}
    me = settings.get("my_email") or ""
    esc = settings.get("escalation_email") or ""

    def alert(**kw):
        if services.add_alert(db, at=at, **kw):
            stats["alerts"] += 1

    def mail(**kw):
        if services.queue_email(db, settings, **kw):
            stats["emails"] += 1

    # ---------------------------------------------------------------- tasks
    for t in db.query(Task).filter(Task.status == "open", Task.due_at.isnot(None)):
        due = t.due_at
        tag = f"[ORBIT#T-{t.id}]"
        due_key = due.isoformat(timespec="minutes")
        off = _latest_offset(due, settings["deadline_reminders_min"], at)
        if off is not None:
            k = f"task:{t.id}:pre:{off}:{due_key}"
            alert(kind="reminder", severity="warning" if off <= 1440 else "info",
                  title=f"Due in {_left(due, at)}: {t.title}", message=f"Deadline {fmt_dt(due)}.",
                  ref_type="task", ref_id=t.id, dedupe_key=k)
            to = []
            if t.owner_email and t.owner_email != me:
                to.append(t.owner_email)
            elif settings.get("self_reminders"):
                to.append(me)
            if to:
                greet = f"Dear {t.owner_name or 'Sir/Madam'}," if t.owner_email and t.owner_email != me else "Reminder,"
                mail(kind="reminder", to=to, ref_type="task", ref_id=t.id, dedupe_key=k,
                     subject=f"Reminder: {t.title[:150]} — due {fmt_dt(due)} {tag}",
                     body=f"{greet}\n\nThis is a reminder that the following item is due on {fmt_dt(due)} "
                          f"({_left(due, at)} from now):\n\n    {t.title}\n\n{('Details: ' + t.details[:600]) if t.details else ''}"
                          f"\n\nIf it has already been completed, please reply to this e-mail with the document attached." + _sign(settings))
        step = _next_step(db, f"task:{t.id}:over:{due_key}:", due, at, settings["overdue_repeat_hours"],
                          settings["max_overdue_reminders"])
        if step is not None:
            k = f"task:{t.id}:over:{due_key}:{step}"
            escalate = step + 1 >= settings["escalate_after"] and esc
            alert(kind="escalation" if escalate else "overdue", severity="critical",
                  title=f"Overdue: {t.title}", message=f"Was due {fmt_dt(due)}." + (" Escalated." if escalate else ""),
                  ref_type="task", ref_id=t.id, dedupe_key=k)
            to = [t.owner_email] if t.owner_email and t.owner_email != me else ([me] if settings.get("self_reminders") else [])
            if to:
                mail(kind="escalation" if escalate else "chase", to=to, cc=[esc] if escalate else [],
                     ref_type="task", ref_id=t.id, dedupe_key=k,
                     subject=f"OVERDUE: {t.title[:150]} — was due {fmt_dt(due)} {tag}",
                     body=f"Dear {t.owner_name or 'Sir/Madam'},\n\nThe following item was due on {fmt_dt(due)} and is still pending:\n\n"
                          f"    {t.title}\n\nYou are kindly requested to complete it at the earliest and reply to this e-mail "
                          f"with the document attached." + (f"\n\n(This is follow-up no. {step + 1}; copied to {esc}.)" if escalate else "")
                          + _sign(settings))
            t.reminders_sent = max(t.reminders_sent, step + 1)

    # ---------------------------------------------------------------- meetings
    grace = timedelta(hours=settings["mom_grace_hours"])
    for m in db.query(Meeting).filter(Meeting.status.in_(["scheduled", "held"]), Meeting.start_at.isnot(None)):
        start = m.start_at
        end = m.end_at or start + timedelta(hours=1)
        tag = f"[ORBIT#M-{m.id}]"
        if m.status == "scheduled":
            off = _latest_offset(start, settings["meeting_reminders_min"], at)
            if off is not None:
                alert(kind="reminder", severity="info", title=f"Meeting in {_left(start, at)}: {m.title}",
                      message=f"{fmt_dt(start)}{' · ' + m.venue if m.venue else ''}",
                      ref_type="meeting", ref_id=m.id, dedupe_key=f"meet:{m.id}:pre:{off}:{start.isoformat()}")
            if at >= end:
                m.status = "held"
                stats["meetings_held"] += 1
                services.touch()
        if m.status == "held" and m.mom_required and m.mom_status == "pending":
            first = end + grace
            k = _next_step(db, f"mom:{m.id}:{start.isoformat()}:", first, at, settings["mom_followup_hours"],
                           settings["max_mom_followups"])
            if k is not None:
                if True:
                    key = f"mom:{m.id}:{start.isoformat()}:{k}"
                    escalate = k + 1 >= settings["escalate_after"] and esc
                    alert(kind="followup", severity="warning" if not escalate else "critical",
                          title=f"MoM pending: {m.title}", message=f"Meeting held {fmt_dt(start)}. Follow-up {k + 1} sent.",
                          ref_type="meeting", ref_id=m.id, dedupe_key=key)
                    owner = m.mom_owner_email or m.organizer_email
                    if owner and owner != me:
                        mail(kind="followup", to=[owner], cc=[esc] if escalate else [], ref_type="meeting", ref_id=m.id,
                             dedupe_key=key,
                             subject=f"Request for Minutes of Meeting — {m.title[:150]} ({start.strftime('%d %b %Y')}) {tag}",
                             body=f"Dear {m.organizer_name or 'Sir/Madam'},\n\nReference the meeting \"{m.title}\" held on "
                                  f"{fmt_dt(start)}{' at ' + m.venue if m.venue else ''}.\n\nThe Minutes of Meeting have not been "
                                  f"received yet. You are kindly requested to share the MoM at your earliest convenience by "
                                  f"replying to this e-mail." + _sign(settings))
                    m.followups_sent = max(m.followups_sent, k + 1)

    # ---------------------------------------------------------------- input requests
    for r in db.query(InputRequest).filter(InputRequest.status == "open", InputRequest.due_at.isnot(None)):
        due = r.due_at
        tag = f"[ORBIT#I-{r.id}]"
        pending = [x for x in r.responses if x.status == "pending"]
        if not pending:
            continue
        off = _latest_offset(due, settings["input_reminders_min"], at)
        step = _next_step(db, f"input:{r.id}:over:{due.isoformat()}:", due, at, settings["overdue_repeat_hours"],
                          settings["max_overdue_reminders"])
        if off is not None:
            alert(kind="reminder", severity="info", title=f"Inputs due in {_left(due, at)}: {r.title}",
                  message=f"Pending: {', '.join(x.department for x in pending)}",
                  ref_type="input", ref_id=r.id, dedupe_key=f"input:{r.id}:pre:{off}:{due.isoformat()}")
        if step is not None:
            alert(kind="overdue", severity="critical", title=f"Inputs overdue: {r.title}",
                  message=f"Still pending: {', '.join(x.department for x in pending)}",
                  ref_type="input", ref_id=r.id, dedupe_key=f"input:{r.id}:over:{due.isoformat()}:{step}")
        for x in pending:
            if not x.contact_email:
                continue
            if off is not None:
                k = f"inputmail:{r.id}:{x.id}:pre:{off}:{due.isoformat()}"
                mail(kind="reminder", to=[x.contact_email], ref_type="input", ref_id=r.id, dedupe_key=k,
                     subject=f"Reminder: Inputs for {r.title[:150]} — due {fmt_dt(due)} {tag}",
                     body=f"Dear Head of {x.department},\n\nThis is a gentle reminder that the inputs of {x.department} for "
                          f"\"{r.title}\" are due on {fmt_dt(due)}.\n\nPlease reply to this e-mail with your inputs "
                          f"(or \"nil input\" if not applicable)." + _sign(settings))
            if step is not None:
                k = f"inputmail:{r.id}:{x.id}:over:{due.isoformat()}:{step}"
                escalate = step + 1 >= settings["escalate_after"] and esc
                if mail_sent := services.queue_email(
                        db, settings, kind="escalation" if escalate else "chase", to=[x.contact_email],
                        cc=[esc] if escalate else [], ref_type="input", ref_id=r.id, dedupe_key=k,
                        subject=f"OVERDUE: Inputs for {r.title[:150]} {tag}",
                        body=f"Dear Head of {x.department},\n\nThe inputs of {x.department} for \"{r.title}\" were due on "
                             f"{fmt_dt(due)} and have not been received yet. You are requested to share them at the earliest "
                             f"by replying to this e-mail." + _sign(settings)):
                    stats["emails"] += 1
                    _ = mail_sent
                x.chases = max(x.chases, step + 1)
    if stats["alerts"] or stats["emails"]:
        services.touch()
    return stats
