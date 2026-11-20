"""Excel log (KPI: data logging in MS Excel).

The workbook is rebuilt from the database each time something changes, so the
sheet can never drift from the dashboard. It is written to a temp file and
swapped in; if the user has the file open in Excel (Windows locks it), ORBIT
keeps the change pending and retries — nothing is lost."""
from __future__ import annotations

import io
import os
import tempfile
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo
from sqlalchemy.orm import Session

from .models import Alert, Email, InputRequest, Meeting, Outbox, Task
from .timeutil import now

NAVY = "0B1F3A"
HEAD_FILL = PatternFill("solid", fgColor=NAVY)
HEAD_FONT = Font(bold=True, color="FFFFFF")
RED = PatternFill("solid", fgColor="FDE2E1")
AMBER = PatternFill("solid", fgColor="FFF4D6")
GREEN = PatternFill("solid", fgColor="E3F6E8")
THIN = Side(style="thin", color="D0D7E2")

state = {"last_written": None, "error": "", "pending": False, "path": ""}


def _sheet(wb: Workbook, title: str, headers: list[str], rows: list[list], widths: list[int], status_col: str | None = None):
    ws = wb.create_sheet(title)
    ws.append(headers)
    for r in rows:
        ws.append(r)
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    for c in ws[1]:
        c.fill, c.font = HEAD_FILL, HEAD_FONT
        c.alignment = Alignment(vertical="center", wrap_text=True)
    ws.row_dimensions[1].height = 28
    ws.freeze_panes = "A2"
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.alignment = Alignment(vertical="top", wrap_text=True)
            c.border = Border(bottom=THIN)
            if isinstance(c.value, datetime):
                c.number_format = "ddd dd-mmm-yyyy hh:mm"
    last = get_column_letter(len(headers))
    n = len(rows) + 1
    if rows:
        name = "".join(ch for ch in title if ch.isalnum())
        t = Table(displayName=f"t{name}", ref=f"A1:{last}{n}")
        t.tableStyleInfo = TableStyleInfo(name="TableStyleLight1", showRowStripes=True)
        ws.add_table(t)
        if status_col:
            rng = f"A2:{last}{n}"
            ws.conditional_formatting.add(rng, FormulaRule(formula=[f'ISNUMBER(SEARCH("Overdue",${status_col}2))'], fill=RED))
            ws.conditional_formatting.add(rng, FormulaRule(formula=[f'ISNUMBER(SEARCH("Pending",${status_col}2))'], fill=AMBER))
            ws.conditional_formatting.add(rng, FormulaRule(formula=[f'OR(${status_col}2="Done",${status_col}2="Received",${status_col}2="Complete")'], fill=GREEN))
    return ws


def build_workbook(db: Session, org: str = "") -> Workbook:
    t_now = now()
    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"

    meetings = db.query(Meeting).order_by(Meeting.start_at.desc()).all()
    tasks = db.query(Task).order_by(Task.due_at.is_(None), Task.due_at).all()
    inputs = db.query(InputRequest).order_by(InputRequest.created_at.desc()).all()
    emails = db.query(Email).order_by(Email.received_at.desc()).all()

    def task_state(t: Task) -> str:
        if t.status == "done":
            return "Done"
        if t.status == "cancelled":
            return "Cancelled"
        if t.due_at and t.due_at < t_now:
            return "Overdue"
        return "Pending"

    open_tasks = [t for t in tasks if t.status == "open"]
    summary = [
        ("Generated", t_now.strftime("%a %d %b %Y %H:%M")),
        ("Meetings logged", len(meetings)),
        ("Upcoming meetings", sum(1 for m in meetings if m.status == "scheduled" and m.start_at and m.start_at >= t_now)),
        ("MoM pending", sum(1 for m in meetings if m.status == "held" and m.mom_status == "pending")),
        ("Open tasks / deadlines", len(open_tasks)),
        ("Overdue", sum(1 for t in open_tasks if t.due_at and t.due_at < t_now)),
        ("Open input requests", sum(1 for r in inputs if r.status == "open")),
        ("Departments yet to reply", sum(1 for r in inputs if r.status == "open" for x in r.responses if x.status == "pending")),
        ("E-mails processed", len(emails)),
    ]
    ws["A1"] = "ORBIT — Project Management Log"
    ws["A1"].font = Font(bold=True, size=16, color=NAVY)
    ws["A2"] = org
    ws["A2"].font = Font(italic=True, color="5B6B82")
    for i, (k, v) in enumerate(summary, start=4):
        ws.cell(i, 1, k).font = Font(bold=True)
        ws.cell(i, 2, v)
    ws.column_dimensions["A"].width = 30
    ws.column_dimensions["B"].width = 26
    ws["A15"] = "Sheets are rebuilt automatically by ORBIT. Edit records in the dashboard, not here."
    ws["A15"].font = Font(italic=True, color="8A94A6")

    def mstate(m: Meeting) -> str:
        if m.status == "cancelled":
            return "Cancelled"
        if m.status == "scheduled":
            return "Scheduled"
        if not m.mom_required:
            return "Held"
        return "Held · MoM Received" if m.mom_status == "received" else "Held · MoM Pending"

    _sheet(wb, "Meetings",
           ["ID", "Subject", "Date & time", "Ends", "Venue", "Organiser", "Participants", "Agenda", "Status", "MoM received on", "Follow-ups sent"],
           [[f"M-{m.id}", m.title, m.start_at, m.end_at, m.venue, f"{m.organizer_name} <{m.organizer_email}>".strip(" <>"),
             "; ".join(p.get("name") or p.get("email", "") for p in m.participants or []),
             "\n".join(f"{i}. {a}" for i, a in enumerate(m.agenda or [], 1)), mstate(m), m.mom_received_at, m.followups_sent]
            for m in meetings],
           [8, 40, 22, 22, 26, 30, 40, 44, 22, 22, 10], status_col="I")

    _sheet(wb, "Deadlines & Actions",
           ["ID", "Type", "Title", "Owner", "Department", "Due", "Priority", "Status", "Completed on", "Reminders", "From e-mail"],
           [[f"T-{t.id}", (t.doc_type or t.kind).title() if t.kind != "document" else t.doc_type or "Document", t.title,
             t.owner_name or "Me", t.department, t.due_at, t.priority.title(), task_state(t), t.completed_at, t.reminders_sent,
             (db.get(Email, t.email_id).subject if t.email_id and db.get(Email, t.email_id) else "Manual")]
            for t in tasks],
           [8, 13, 50, 22, 22, 22, 9, 11, 22, 10, 40], status_col="H")

    rows = []
    for r in inputs:
        for x in r.responses:
            st = "Received" if x.status == "received" else "Waived" if x.status == "waived" else (
                "Overdue" if r.due_at and r.due_at < t_now else "Pending")
            rows.append([f"I-{r.id}", r.title, r.due_at, x.department, x.contact_email, st, x.received_at, x.chases,
                         "Complete" if r.status == "complete" else r.status.title()])
    _sheet(wb, "Input Tracking",
           ["Request", "Subject", "Due", "Department", "Contact", "Status", "Received on", "Chases", "Request status"],
           rows, [9, 44, 22, 26, 30, 11, 22, 8, 14], status_col="F")

    alerts = db.query(Alert).order_by(Alert.created_at.desc()).limit(2000).all()
    _sheet(wb, "Alerts",
           ["When", "Type", "Severity", "Title", "Details", "Read"],
           [[a.created_at, a.kind.title(), a.severity.title(), a.title, a.message, "Yes" if a.read_at else "No"] for a in alerts],
           [22, 12, 10, 60, 50, 7])

    out = db.query(Outbox).order_by(Outbox.created_at.desc()).limit(2000).all()
    _sheet(wb, "Sent Follow-ups",
           ["Created", "Type", "To", "CC", "Subject", "Status", "Sent on"],
           [[o.created_at, o.kind.title(), ", ".join(o.to_addrs), ", ".join(o.cc_addrs), o.subject, o.status.title(), o.sent_at]
            for o in out],
           [22, 12, 32, 26, 60, 11, 22])

    _sheet(wb, "E-mail Log",
           ["Received", "Direction", "From", "Subject", "Category", "Confidence", "Status", "Engine"],
           [[e.received_at, "Sent" if e.direction == "out" else "Received", f"{e.sender_name} <{e.sender_email}>",
             e.subject, e.category.replace("_", " ").title(), round(e.confidence * 100), e.status.title(), e.engine]
            for e in emails],
           [22, 10, 36, 60, 16, 11, 11, 9])
    return wb


def workbook_bytes(db: Session, org: str = "") -> bytes:
    buf = io.BytesIO()
    build_workbook(db, org).save(buf)
    return buf.getvalue()


def write_excel(db: Session, path: str, org: str = "") -> bool:
    """Returns True when written; False (and keeps 'pending') if Excel has it locked."""
    state["path"] = path
    target = Path(path)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        data = workbook_bytes(db, org)
        fd, tmp = tempfile.mkstemp(suffix=".xlsx", dir=str(target.parent))
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        try:
            os.replace(tmp, target)
        except PermissionError:
            os.unlink(tmp)
            state.update(pending=True, error="The Excel file is open — ORBIT will update it when you close it.")
            return False
        state.update(last_written=now(), pending=False, error="")
        return True
    except PermissionError:
        state.update(pending=True, error="The Excel file is open — ORBIT will update it when you close it.")
        return False
    except OSError as e:
        state.update(pending=True, error=f"Cannot write Excel file: {e}")
        return False
