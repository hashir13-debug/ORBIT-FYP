"""Ingest + loop closing + reminder engine, with simulated time."""
from datetime import datetime, timedelta

from orbit import demo_data, reminders
from orbit.ingest import ingest
from orbit.models import Alert, Email, InputRequest, Meeting, Outbox, Task
from orbit.settings_store import get_settings, save_settings

T0 = datetime(2026, 11, 16, 9, 0)  # Monday morning


def mail(**kw):
    base = {"sender_name": "Director PMO", "sender_email": "director.pmo@agency.example", "to": [{"name": "PM", "email": "pm@agency.example"}],
            "received_at": T0, "attachments": []}
    base.update(kw)
    return base


def test_duplicate_message_is_processed_once(db):
    m = mail(message_id="<x1>", subject="Submit report", body="Please submit the report by 20 Nov 2026.")
    assert ingest(db, m) is not None
    assert ingest(db, m) is None
    assert db.query(Email).count() == 1 and db.query(Task).count() == 1


def test_auto_reply_is_ignored(db):
    e = ingest(db, mail(message_id="<o>", subject="Automatic reply: hello", body="I am out of office."))
    assert e.status == "ignored" and db.query(Task).count() == 0


def test_forwarded_invite_does_not_duplicate_meeting(db):
    body = "The review meeting will be held on 19 Nov 2026 at 11:00 AM in Committee Room 2."
    ingest(db, mail(message_id="<a>", subject="Design Review Meeting", body=body))
    ingest(db, mail(message_id="<b>", subject="FW: Design Review Meeting", body=body, received_at=T0 + timedelta(hours=2)))
    assert db.query(Meeting).count() == 1


def test_reply_with_tag_completes_task(db):
    ingest(db, mail(message_id="<t>", subject="Monthly report", body="Please submit the monthly report by 20 Nov 2026 COB."))
    t = db.query(Task).one()
    reply = mail(message_id="<t2>", subject=f"RE: Reminder: Monthly report [ORBIT#T-{t.id}]", body="Please find attached the report.",
                 sender_email="pm@agency.example", sender_name="PM", attachments=["report.pdf"], received_at=T0 + timedelta(days=1))
    e = ingest(db, reply)
    db.commit()
    db.refresh(t)
    assert t.status == "done" and t.completion_email_id == e.id
    assert e.links == [{"type": "task", "id": t.id, "action": "completed"}]


def test_full_demo_story(db):
    now = datetime(2026, 11, 20, 17, 0)
    for raw in demo_data.emails(now):
        ingest(db, raw)
    db.commit()
    by = {m.title: m for m in db.query(Meeting)}
    assert by["Design Review of Payload Thermal Control"].mom_status == "received"
    assert by["HR Policy Briefing Session"].status == "cancelled"
    vend = by["Vendor Evaluation Meeting — Telemetry Receivers"]
    assert vend.start_at.hour == 11 and "Rescheduled" in vend.notes
    req = db.query(InputRequest).one()
    st = {r.department: r.status for r in req.responses}
    assert st == {"Finance": "received", "Information Technology": "received", "Engineering": "pending", "Procurement": "pending"}
    assert db.query(Email).filter(Email.status == "review").count() == 1
    assert db.query(Email).filter(Email.status == "ignored").count() == 1


# ------------------------------------------------------------------ reminders
def _task(db, due):
    t = Task(title="Submit budget", kind="deadline", due_at=due, owner_name="Finance", owner_email="finance@agency.example")
    db.add(t)
    db.commit()
    return t


def test_pre_reminders_fire_once_each(db):
    s = get_settings(db)  # 2 days, 1 day, 2 h
    due = T0 + timedelta(days=3)
    t = _task(db, due)
    fired = []
    for h in range(0, 72, 1):  # run every hour for 3 days
        st = reminders.run_cycle(db, s, at=T0 + timedelta(hours=h))
        fired.append(st["alerts"])
    keys = [a.dedupe_key for a in db.query(Alert).filter(Alert.ref_id == t.id)]
    assert len(keys) == 3 and sum(fired) == 3
    assert db.query(Outbox).filter(Outbox.ref_id == t.id).count() == 3  # to the owner department


def test_catch_up_sends_only_latest_reminder(db):
    s = get_settings(db)
    due = T0 + timedelta(days=3)
    _task(db, due)
    reminders.run_cycle(db, s, at=due - timedelta(hours=1))  # ORBIT was off until 1 h before
    assert db.query(Alert).count() == 1


def test_overdue_chases_are_spaced_and_capped_with_escalation(db):
    s = get_settings(db)  # every 24 h, max 3, escalate from 2nd
    due = T0
    t = _task(db, due)
    for h in range(0, 24 * 6, 1):
        reminders.run_cycle(db, s, at=due + timedelta(hours=h, minutes=1))
    over = db.query(Alert).filter(Alert.ref_id == t.id, Alert.kind.in_(["overdue", "escalation"])).order_by(Alert.created_at).all()
    assert len(over) == 3
    gaps = [(b.created_at - a.created_at).total_seconds() / 3600 for a, b in zip(over, over[1:])]
    assert all(g >= 24 for g in gaps)
    mails = db.query(Outbox).filter(Outbox.ref_id == t.id, Outbox.kind.in_(["chase", "escalation"])).order_by(Outbox.id).all()
    assert mails[0].cc_addrs == [] and "director.pmo@agency.example" in mails[1].cc_addrs


def test_long_downtime_never_jumps_to_escalation(db):
    s = get_settings(db)
    t = _task(db, T0)
    reminders.run_cycle(db, s, at=T0 + timedelta(days=10))
    a = db.query(Alert).filter(Alert.ref_id == t.id).all()
    assert len(a) == 1 and a[0].kind == "overdue"


def test_done_task_stops_reminders(db):
    s = get_settings(db)
    t = _task(db, T0 + timedelta(days=1))
    t.status = "done"
    db.commit()
    reminders.run_cycle(db, s, at=T0 + timedelta(days=5))
    assert db.query(Alert).count() == 0


def test_rescheduled_deadline_restarts_cycle(db):
    s = get_settings(db)
    t = _task(db, T0 + timedelta(hours=1))
    reminders.run_cycle(db, s, at=T0)
    n1 = db.query(Alert).count()
    t.due_at = T0 + timedelta(days=3, hours=1)
    db.commit()
    reminders.run_cycle(db, s, at=T0 + timedelta(days=1, hours=2))
    assert db.query(Alert).count() == n1 + 1


def test_mom_followup_after_grace_period(db):
    s = get_settings(db)  # grace 24 h, every 24 h, max 3
    m = Meeting(title="Design review", start_at=T0, end_at=T0 + timedelta(hours=1), organizer_name="QA",
                organizer_email="qa@agency.example", mom_owner_email="qa@agency.example")
    db.add(m)
    db.commit()
    reminders.run_cycle(db, s, at=T0 + timedelta(hours=2))
    db.commit()
    db.refresh(m)
    assert m.status == "held" and db.query(Outbox).count() == 0
    reminders.run_cycle(db, s, at=T0 + timedelta(hours=26))
    o = db.query(Outbox).one()
    assert o.to_addrs == ["qa@agency.example"] and f"[ORBIT#M-{m.id}]" in o.subject
    m.mom_status = "received"
    db.commit()
    reminders.run_cycle(db, s, at=T0 + timedelta(hours=80))
    assert db.query(Outbox).count() == 1


def test_input_chase_only_pending_departments(db):
    s = get_settings(db)
    due = T0 + timedelta(days=2)
    ingest(db, {"message_id": "<i>", "subject": "Inputs for ADP", "body": f"All departments are requested to provide their inputs by {due:%d %b %Y}.",
                "sender_email": "pm@agency.example", "sender_name": "PM", "folder": "Sent Items", "received_at": T0,
                "to": [{"name": "", "email": "finance@agency.example"}, {"name": "", "email": "hr@agency.example"}]})
    req = db.query(InputRequest).one()
    ingest(db, {"message_id": "<i2>", "subject": "RE: Inputs for ADP", "body": "Please find our inputs attached.", "in_reply_to": "<i>",
                "sender_email": "finance@agency.example", "sender_name": "Kamran Ali", "attachments": ["x.xlsx"], "received_at": T0 + timedelta(hours=3)})
    reminders.run_cycle(db, s, at=due + timedelta(hours=1))
    to = [o.to_addrs[0] for o in db.query(Outbox)]
    assert to == ["hr@agency.example"]
    assert {r.department: r.status for r in req.responses}["Finance"] == "received"


def test_in_app_mode_writes_no_email(db):
    save_settings(db, {"email_mode": "in_app"})
    s = get_settings(db)
    _task(db, T0)
    reminders.run_cycle(db, s, at=T0 + timedelta(hours=1))
    assert db.query(Alert).count() == 1 and db.query(Outbox).count() == 0
