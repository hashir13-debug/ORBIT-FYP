"""Background worker: polls the mailbox, runs the reminder engine, sends the
outbox and keeps the Excel log in step. One lock serialises every write path
(sync, reminders, API-triggered sync) so SQLite never sees two writers."""
from __future__ import annotations

import logging
import threading
import time as _time
from datetime import timedelta

from sqlalchemy import func

from . import config, excel, reminders, services
from .connectors import ConnectorError, get_connector
from .db import SessionLocal
from .ingest import ingest
from .models import Email, Outbox
from .settings_store import get_settings
from .timeutil import now

log = logging.getLogger("orbit.engine")

write_lock = threading.RLock()

status: dict = {
    "running": False,
    "last_sync": None,
    "last_sync_new": 0,
    "last_sync_error": "",
    "last_reminder_run": None,
    "next_sync": None,
    "mailbox": "",
}


_sync_lock = threading.Lock()


def sync_mailbox(manual: bool = False) -> dict:
    if not _sync_lock.acquire(blocking=False):
        return {"ok": True, "new": 0, "errors": [], "note": "A mailbox check is already running"}
    try:
        return _sync_mailbox()
    finally:
        _sync_lock.release()


def _sync_mailbox() -> dict:
    with SessionLocal() as db:
        settings = get_settings(db)
        conn = get_connector(settings)
        status["mailbox"] = conn.name
        last = db.query(func.max(Email.received_at)).filter(Email.source == conn.name).scalar()
        since = (last - timedelta(days=2)) if last else now() - timedelta(days=int(settings.get("lookback_days", 14)))
    new, errors = 0, []
    try:
        items = conn.fetch(since)  # may take a while: no DB lock held here
    except ConnectorError as e:
        with write_lock, SessionLocal() as db:
            status.update(last_sync=now(), last_sync_error=str(e), last_sync_new=0)
            services.add_alert(db, kind="system", severity="critical", title="Mailbox not reachable",
                               message=str(e), dedupe_key=f"mailerr:{now():%Y%m%d%H}")
            db.commit()
            return {"ok": False, "error": str(e), "new": 0}
    with write_lock, SessionLocal() as db:
        for raw in items:
            if raw.get("_error"):
                errors.append(raw["_error"])
                continue
            try:
                with db.begin_nested():
                    if ingest(db, raw, source=conn.name):
                        new += 1
            except Exception as e:  # a single broken message must not stop the rest
                log.exception("ingest failed")
                errors.append(f"{raw.get('subject', '?')[:60]}: {e}")
        db.commit()
        status.update(last_sync=now(), last_sync_new=new, last_sync_error="; ".join(errors)[:500])
        if new:
            services.touch()
        return {"ok": True, "new": new, "errors": errors}


def run_reminders() -> dict:
    with write_lock, SessionLocal() as db:
        settings = get_settings(db)
        stats = reminders.run_cycle(db, settings)
        db.commit()
        status["last_reminder_run"] = now()
        return stats


def send_one(db, o: Outbox, settings: dict) -> None:
    conn = get_connector(settings)
    o.attempts += 1
    try:
        note = conn.send(o.to_addrs, o.cc_addrs, o.subject, o.body)
        o.status, o.sent_at, o.error = "sent", now(), note if "demo" in note or "saved" in note else ""
    except ConnectorError as e:
        o.error = str(e)
        o.status = "failed" if o.attempts >= 3 else "queued"
    services.touch()


def send_queued() -> int:
    with write_lock, SessionLocal() as db:
        settings = get_settings(db)
        if settings.get("send_in_work_hours_only") and not services.in_work_hours(settings):
            return 0
        n = 0
        for o in db.query(Outbox).filter(Outbox.status == "queued").order_by(Outbox.id).limit(20):
            send_one(db, o, settings)
            n += 1
        db.commit()
        return n


_excel_seen = {"n": -1}


def excel_tick(force: bool = False) -> None:
    with SessionLocal() as db:
        settings = get_settings(db)
        if not settings.get("excel_enabled"):
            return
        n = services.change_counter()
        if not force and n == _excel_seen["n"] and not excel.state["pending"]:
            return
        with write_lock:
            if excel.write_excel(db, settings["excel_path"], settings.get("org_name", "")):
                _excel_seen["n"] = n


def _loop(stop: threading.Event) -> None:
    status["running"] = True
    next_sync = _time.monotonic() + 3
    next_rem = _time.monotonic() + 5
    while not stop.is_set():
        t = _time.monotonic()
        try:
            settings = get_settings()
            if t >= next_sync:
                if settings.get("mail_source") != "demo":
                    sync_mailbox()
                next_sync = t + max(1, int(settings.get("poll_minutes", 2))) * 60
                status["next_sync"] = now() + timedelta(seconds=next_sync - t)
            if t >= next_rem:
                run_reminders()
                send_queued()
                next_rem = t + 60
            excel_tick()
        except Exception:
            log.exception("engine cycle failed")
        stop.wait(10)
    status["running"] = False


_stop = threading.Event()
_thread: threading.Thread | None = None


def start() -> None:
    global _thread
    if not config.RUN_SCHEDULER or (_thread and _thread.is_alive()):
        return
    _stop.clear()
    _thread = threading.Thread(target=_loop, args=(_stop,), daemon=True, name="orbit-engine")
    _thread.start()


def stop() -> None:
    _stop.set()
