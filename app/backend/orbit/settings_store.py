"""User-editable settings (KPI 3: custom settings for input tracking,
reminders and alert generation). Stored as JSON rows; anything missing
falls back to DEFAULTS so upgrades never break an existing install."""
from __future__ import annotations

import copy
from typing import Any

from sqlalchemy.orm import Session

from . import config
from .models import Setting

DEFAULTS: dict[str, Any] = {
    # --- organisation -------------------------------------------------------
    "org_name": "SUPARCO — Project Management Office",
    "timezone": "Asia/Karachi",
    "my_email": "pm@agency.example",  # mailbox owner; mail FROM this address is "outgoing"
    "my_name": "Project Manager",
    "work_days": [0, 1, 2, 3, 4],  # Mon..Fri
    "work_start": "09:00",
    "work_end": "17:00",
    # --- mailbox ------------------------------------------------------------
    "mail_source": "demo" if config.DEMO_MODE else "outlook",  # outlook | imap | folder | demo
    "poll_minutes": 2,
    "outlook_folders": ["Inbox", "Sent Items"],
    "outlook_profile": "",
    "outlook_autostart": False,  # start Outlook if it is closed (off: only attach to an open Outlook)
    "lookback_days": 14,
    "imap": {"host": "", "port": 993, "ssl": True, "username": "", "password": "",
             "folders": ["INBOX"], "smtp_host": "", "smtp_port": 587, "smtp_starttls": True},
    "folder_path": str(config.INBOX_DROP_DIR),
    # --- AI -----------------------------------------------------------------
    "ai_engine": "rules",  # rules | claude
    "claude_api_key": "",
    "claude_model": "claude-opus-5-5",
    "auto_accept_confidence": 0.6,  # below this the email waits in Review
    "ignore_senders": ["no-reply", "noreply", "newsletter", "mailer-daemon"],
    "ignore_keywords": ["unsubscribe", "newsletter", "out of office", "automatic reply"],
    # --- input tracking -----------------------------------------------------
    "track_meetings": True,
    "track_deadlines": True,
    "track_inputs": True,
    "track_actions": True,
    "track_documents": True,
    "extra_meeting_keywords": [],
    "extra_deadline_keywords": [],
    "extra_input_keywords": [],
    "default_deadline_time": "17:00",  # when an email gives a date but no time
    # --- reminders & alerts -------------------------------------------------
    "deadline_reminders_min": [2880, 1440, 120],  # 2 days, 1 day, 2 hours before
    "meeting_reminders_min": [1440, 60],
    "input_reminders_min": [1440],
    "overdue_repeat_hours": 24,
    "max_overdue_reminders": 3,
    "mom_grace_hours": 24,  # after a meeting ends, wait this long before asking for MoM
    "mom_followup_hours": 24,
    "max_mom_followups": 3,
    "escalate_after": 2,  # after N unanswered chases, copy the escalation address
    "escalation_email": "director.pmo@agency.example",
    "email_mode": "draft",  # in_app | draft | send
    "send_in_work_hours_only": True,
    "self_reminders": False,  # also e-mail the PM about their own deadlines (in-app alerts always on)
    # --- excel --------------------------------------------------------------
    "excel_enabled": True,
    "excel_path": str(config.DEFAULT_EXCEL_PATH),
}

# Never leave these in API responses.
SECRET_KEYS = {"claude_api_key"}
SECRET_NESTED = {"imap": {"password"}}


class SettingsCache:
    def __init__(self) -> None:
        self._values: dict[str, Any] | None = None

    def load(self, db: Session) -> dict[str, Any]:
        values = copy.deepcopy(DEFAULTS)
        for row in db.query(Setting).all():
            if row.key in DEFAULTS:
                if isinstance(DEFAULTS[row.key], dict) and isinstance(row.value, dict):
                    values[row.key] = {**DEFAULTS[row.key], **row.value}
                else:
                    values[row.key] = row.value
        self._values = values
        return values

    def get(self, db: Session | None = None) -> dict[str, Any]:
        if self._values is None:
            if db is None:
                from .db import SessionLocal

                with SessionLocal() as s:
                    return self.load(s)
            return self.load(db)
        return self._values

    def invalidate(self) -> None:
        self._values = None


cache = SettingsCache()


def get_settings(db: Session | None = None) -> dict[str, Any]:
    return cache.get(db)


def public_settings(values: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(values)
    for k in SECRET_KEYS:
        out[k + "_set"] = bool(out.get(k))
        out[k] = ""
    for k, inner in SECRET_NESTED.items():
        for f in inner:
            out[k][f + "_set"] = bool(out[k].get(f))
            out[k][f] = ""
    return out


def validate(key: str, value: Any) -> Any:
    """Coerce/validate one incoming setting. Raises ValueError on bad input."""
    if key not in DEFAULTS:
        raise ValueError(f"Unknown setting: {key}")
    default = DEFAULTS[key]
    if key == "timezone":
        from zoneinfo import ZoneInfo

        ZoneInfo(str(value))
        return str(value)
    if key in ("work_start", "work_end", "default_deadline_time"):
        h, m = str(value).split(":")
        if not (0 <= int(h) < 24 and 0 <= int(m) < 60):
            raise ValueError("Time must be HH:MM")
        return f"{int(h):02d}:{int(m):02d}"
    if key == "mail_source" and value not in ("outlook", "imap", "folder", "demo"):
        raise ValueError("Unknown mail source")
    if key == "ai_engine" and value not in ("rules", "claude"):
        raise ValueError("Unknown AI engine")
    if key == "email_mode" and value not in ("in_app", "draft", "send"):
        raise ValueError("Unknown email mode")
    if key == "auto_accept_confidence":
        v = float(value)
        if not 0 <= v <= 1:
            raise ValueError("Confidence must be between 0 and 1")
        return v
    if key.endswith("_reminders_min"):
        vals = sorted({int(v) for v in value if int(v) > 0}, reverse=True)
        if len(vals) > 6:
            raise ValueError("At most 6 reminders")
        return vals
    if key == "work_days":
        return sorted({int(v) for v in value if 0 <= int(v) <= 6})
    if isinstance(default, bool):
        return bool(value)
    if isinstance(default, int):
        v = int(value)
        if v < 0 or v > 100000:
            raise ValueError(f"{key} out of range")
        if key == "poll_minutes" and v < 1:
            raise ValueError("Poll every 1 minute or more")
        return v
    if isinstance(default, list):
        if not isinstance(value, list):
            raise ValueError(f"{key} must be a list")
        return [str(v).strip() for v in value if str(v).strip()]
    if isinstance(default, dict):
        if not isinstance(value, dict):
            raise ValueError(f"{key} must be an object")
        return {k: value[k] for k in value if k in default}
    return str(value)


def save_settings(db: Session, changes: dict[str, Any]) -> dict[str, Any]:
    current = get_settings(db)
    clean: dict[str, Any] = {}
    for k, v in changes.items():
        if k.endswith("_set"):
            continue
        if k in SECRET_KEYS and v in ("", None):
            continue  # blank = keep the stored secret
        v = validate(k, v)
        if k in SECRET_NESTED and isinstance(v, dict):
            merged = {**current[k], **v}
            for f in SECRET_NESTED[k]:
                if v.get(f) in ("", None):
                    merged[f] = current[k].get(f, "")
            v = merged
        clean[k] = v
    for k, v in clean.items():
        row = db.get(Setting, k)
        if row is None:
            db.add(Setting(key=k, value=v))
        else:
            row.value = v
    db.commit()
    cache.invalidate()
    values = get_settings(db)
    if "timezone" in clean:
        from .timeutil import set_timezone

        set_timezone(values["timezone"])
    return values
