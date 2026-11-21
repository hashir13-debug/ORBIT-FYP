"""Draws the report diagrams as SVG and exports PNGs (needs Playwright).
Run:  python docs/diagrams/make_diagrams.py"""
from pathlib import Path

OUT = Path(__file__).parent
NAVY, BLUE, LIGHT, GREEN, AMBER, VIOLET, RED, GRAY = "#0b1730", "#2453d6", "#e8eefc", "#138a4b", "#b26a00", "#6b46c1", "#c7362c", "#5d6b82"
FONT = "Segoe UI, Arial, sans-serif"
DOT = "·"
ARR = "→"


class SVG:
    def __init__(self, w, h, title):
        self.w, self.h, self.parts = w, h, []
        self.text(w / 2, 34, title, 20, NAVY, bold=True)

    def text(self, x, y, s, size=13, color=NAVY, bold=False, anchor="middle", italic=False):
        for i, line in enumerate(str(s).split("|")):
            line = line.replace("&", "&amp;").replace("<", "&lt;")
            self.parts.append(f'<text x="{x}" y="{y + i * (size + 4)}" font-family="{FONT}" font-size="{size}" fill="{color}" '
                              f'text-anchor="{anchor}" font-weight="{700 if bold else 400}" font-style="{"italic" if italic else "normal"}">{line}</text>')

    def box(self, x, y, w, h, title, sub="", fill=LIGHT, stroke=BLUE, r=10, tsize=14):
        self.parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" stroke="{stroke}" stroke-width="1.6"/>')
        lines = sub.count("|") + 1 if sub else 0
        ty = y + h / 2 - (lines * 8) + (4 if not sub else -2)
        self.text(x + w / 2, ty, title, tsize, NAVY, bold=True)
        if sub:
            self.text(x + w / 2, ty + 20, sub, 11.5, GRAY)

    def arrow(self, x1, y1, x2, y2, label="", color=GRAY, dash=False, lx=None, ly=None):
        d = ' stroke-dasharray="6 4"' if dash else ""
        self.parts.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="1.8" marker-end="url(#a{color[1:]})"{d}/>')
        if label:
            self.text(lx if lx is not None else (x1 + x2) / 2, ly if ly is not None else (y1 + y2) / 2 - 6, label, 11.5, color, italic=True)

    def path(self, d, color=GRAY, dash=False, label="", lx=0, ly=0):
        da = ' stroke-dasharray="6 4"' if dash else ""
        self.parts.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="1.8" marker-end="url(#a{color[1:]})"{da}/>')
        if label:
            self.text(lx, ly, label, 11.5, color, italic=True)

    def raw(self, s):
        self.parts.append(s)

    def svg(self):
        markers = "".join(
            f'<marker id="a{c[1:]}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
            f'<path d="M0,0 L10,5 L0,10 z" fill="{c}"/></marker>' for c in (GRAY, BLUE, GREEN, AMBER, VIOLET, RED, NAVY))
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" viewBox="0 0 {self.w} {self.h}">'
                f'<defs>{markers}</defs><rect width="100%" height="100%" fill="#ffffff"/>{"".join(self.parts)}</svg>')


def architecture():
    s = SVG(1100, 640, "Figure: ORBIT System Architecture")
    s.raw(f'<rect x="300" y="70" width="500" height="540" rx="16" fill="#f8fafd" stroke="{BLUE}" stroke-dasharray="6 5"/>')
    s.text(550, 96, f"ORBIT engine (Python {DOT} FastAPI) runs on the PM's PC", 13, BLUE, bold=True)
    s.box(40, 115, 200, 70, "Outlook 2016", "COM object model|Inbox + Sent Items", "#fff", NAVY)
    s.box(40, 205, 200, 60, "IMAP / SMTP server", "Exchange or any mail server", "#fff", NAVY)
    s.box(40, 285, 200, 60, "Drop folder", ".eml / .msg files", "#fff", NAVY)
    s.box(40, 425, 200, 80, "Dashboard (React)", f"browser / Edge app window|admin {DOT} manager {DOT} viewer", "#efe9fb", VIOLET)
    s.box(40, 525, 200, 70, "Windows tray app", f"ORBIT.exe {DOT} start with|Windows {DOT} single instance", "#fff", NAVY)
    s.box(330, 120, 200, 70, "Mailbox connectors", "fetch new mail every N min|send follow-ups")
    s.box(570, 120, 200, 70, "AI extraction engine", "offline rules NLP|optional Claude API")
    s.box(330, 230, 200, 70, "Reminder engine", f"before / overdue / MoM|chase {DOT} escalation")
    s.box(570, 230, 200, 70, "Ingest & loop closing", f"dedupe {DOT} link replies|close MoM / inputs / tasks")
    s.box(330, 340, 440, 60, "SQLite database", f"e-mails {DOT} meetings {DOT} tasks {DOT} input trackers {DOT} alerts {DOT} outbox {DOT} audit", "#fff7e6", AMBER)
    s.box(330, 430, 200, 60, "REST API", f"auth {DOT} roles {DOT} JSON", "#efe9fb", VIOLET)
    s.box(570, 430, 200, 60, "Excel logger", "auto-rebuilt workbook", "#e3f5ea", GREEN)
    s.box(330, 525, 440, 60, "Security", f"bcrypt passwords {DOT} JWT cookie {DOT} roles on server {DOT} CSRF header {DOT} audit log", "#fde7e5", RED, tsize=13)
    s.box(860, 120, 200, 70, "Anthropic Claude", "optional, admin-enabled", "#fff", GRAY)
    s.box(860, 425, 200, 70, "Microsoft Excel", "ORBIT_Log.xlsx (7 sheets)", "#e3f5ea", GREEN)
    s.arrow(240, 150, 330, 150)
    s.arrow(240, 235, 330, 165)
    s.arrow(240, 315, 330, 180)
    s.arrow(530, 155, 570, 155, color=BLUE)
    s.arrow(670, 190, 670, 230, "structured JSON", color=BLUE, lx=730, ly=215)
    s.arrow(430, 230, 430, 190, "drafts / sends", color=AMBER, lx=370, ly=215)
    s.arrow(430, 300, 430, 340)
    s.arrow(670, 300, 670, 340)
    s.arrow(430, 400, 430, 430)
    s.arrow(670, 400, 670, 430)
    s.arrow(770, 460, 860, 460, color=GREEN)
    s.arrow(330, 460, 240, 460, color=VIOLET)
    s.arrow(770, 155, 860, 155, color=GRAY, dash=True)
    return s


def dataflow():
    s = SVG(1100, 520, "Figure: Data Flow, the full circle of one tracked item")
    xs = [40, 250, 460, 670, 880]
    steps = [("1. E-mail arrives", "Outlook Inbox / Sent"), ("2. AI understands", f"meeting {DOT} deadline|inputs {DOT} actions"),
             ("3. Records created", "meeting / task /|input tracker"), ("4. Reminders", "before due time|+ dashboard alerts"),
             ("5. Follow-up e-mail", "tagged [ORBIT#M-12]|to organiser / dept")]
    for x, (t, sub) in zip(xs, steps):
        s.box(x, 90, 180, 90, t, sub)
    for a, b in zip(xs, xs[1:]):
        s.arrow(a + 180, 135, b, 135, color=BLUE)
    s.box(880, 280, 180, 90, "6. Reply arrives", "MoM / inputs / report|attached", "#e3f5ea", GREEN)
    s.box(460, 280, 360, 90, "7. Loop closed automatically", f"matched by tag, thread or subject {ARR}|MoM received {DOT} dept received {DOT} task done", "#e3f5ea", GREEN)
    s.box(40, 280, 360, 90, "8. Logged everywhere", f"dashboard KPIs {DOT} Excel sheet {DOT}|audit trail {DOT} reports", "#fff7e6", AMBER)
    s.arrow(970, 180, 970, 280, color=GREEN)
    s.arrow(880, 325, 820, 325, color=GREEN)
    s.arrow(460, 325, 400, 325, color=AMBER)
    s.box(250, 420, 600, 64, f"Not sure? {ARR} Needs review", "low confidence: the PM confirms or corrects the details; nothing is created silently", "#fde7e5", RED, tsize=13)
    s.path("M 400 180 C 430 230, 430 370, 430 420", RED, dash=True)
    return s


def erd():
    s = SVG(1100, 720, "Figure: Entity Relationship Diagram")

    def ent(x, y, name, fields, color=BLUE):
        h = 44 + 19 * len(fields)
        s.raw(f'<rect x="{x}" y="{y}" width="230" height="{h}" rx="8" fill="#fff" stroke="{color}" stroke-width="1.6"/>')
        s.raw(f'<rect x="{x}" y="{y}" width="230" height="30" rx="8" fill="{color}"/><rect x="{x}" y="{y + 20}" width="230" height="10" fill="{color}"/>')
        s.text(x + 115, y + 20, name, 14, "#fff", bold=True)
        for i, f in enumerate(fields):
            s.text(x + 12, y + 50 + i * 19, f, 12, NAVY if not f.startswith(("PK", "FK")) else (RED if f.startswith("PK") else VIOLET), anchor="start")

    ent(40, 70, "EMAIL", ["PK id", "message_id (unique)", "direction in/out", "subject, sender, to, cc", "received_at, body", "attachments", "category, confidence", "status (processed/review/ignored)", "extraction (JSON), links"])
    ent(430, 70, "MEETING", ["PK id", "FK email_id", "title, match_key", "start_at, end_at, venue", "organizer, participants", "agenda", "status", "mom_status, mom_received_at", "followups_sent"])
    ent(820, 70, "TASK", ["PK id", "FK email_id", "FK meeting_id", "kind (deadline/action/document)", "title, owner, department", "due_at, priority", "status, completed_at", "reminders_sent"])
    ent(430, 340, "INPUT_REQUEST", ["PK id", "FK email_id", "title, due_at", "status (open/complete)"], VIOLET)
    ent(820, 340, "INPUT_RESPONSE", ["PK id", "FK request_id", "department, contact_email", "status (pending/received/waived)", "received_at, chases"], VIOLET)
    ent(40, 340, "DEPARTMENT", ["PK id", "name (unique), code", "head, email", "aliases"], GREEN)
    ent(40, 520, "ALERT", ["PK id", "kind, severity", "ref_type, ref_id", "title, message", "dedupe_key (unique)", "created_at, read_at"], AMBER)
    ent(430, 520, "OUTBOX", ["PK id", "kind, to, cc, subject, body", "ref_type, ref_id", "status (draft/queued/sent)", "dedupe_key (unique), attempts"], AMBER)
    ent(820, 540, f"USER {DOT} SETTING {DOT} AUDIT", ["users: username, role, bcrypt hash", f"settings: key {ARR} JSON value", f"audit_log: who {DOT} what {DOT} when"], GRAY)
    s.arrow(270, 140, 430, 140, "1 : N", color=NAVY)
    s.arrow(660, 140, 820, 140, "1 : N", color=NAVY)
    s.path("M 270 250 C 360 250, 340 390, 430 390", NAVY, label="1 : N", lx=370, ly=310)
    s.arrow(660, 390, 820, 390, "1 : N", color=NAVY)
    s.path("M 270 440 C 480 540, 720 540, 820 480", GREEN, dash=True, label="name / e-mail matched", lx=560, ly=540)
    return s


def usecase():
    s = SVG(1100, 620, "Figure: Use Case Diagram")
    s.raw(f'<rect x="250" y="60" width="600" height="540" rx="18" fill="#f8fafd" stroke="{BLUE}"/>')
    s.text(550, 86, "ORBIT system boundary", 13, BLUE, bold=True)

    def actor(x, y, name):
        s.raw(f'<circle cx="{x}" cy="{y}" r="14" fill="none" stroke="{NAVY}" stroke-width="2"/>'
              f'<line x1="{x}" y1="{y + 14}" x2="{x}" y2="{y + 50}" stroke="{NAVY}" stroke-width="2"/>'
              f'<line x1="{x - 20}" y1="{y + 26}" x2="{x + 20}" y2="{y + 26}" stroke="{NAVY}" stroke-width="2"/>'
              f'<line x1="{x}" y1="{y + 50}" x2="{x - 16}" y2="{y + 78}" stroke="{NAVY}" stroke-width="2"/>'
              f'<line x1="{x}" y1="{y + 50}" x2="{x + 16}" y2="{y + 78}" stroke="{NAVY}" stroke-width="2"/>')
        s.text(x, y + 100, name, 13, NAVY, bold=True)

    ucs = [("Monitor mailbox automatically", 120), ("Extract meetings / deadlines / inputs", 165), ("Review & correct AI results", 210),
           ("Track meetings & MoM", 255), ("Track deadlines & actions", 300), ("Track department inputs", 345),
           ("Get reminders & alerts", 390), ("Approve / send follow-ups", 435), ("View reports & export Excel", 480),
           ("Configure rules, departments, users", 525), ("View dashboard (read only)", 570)]
    for t, y in ucs:
        s.raw(f'<ellipse cx="550" cy="{y}" rx="230" ry="19" fill="#fff" stroke="{BLUE}" stroke-width="1.5"/>')
        s.text(550, y + 5, t, 13)
    actor(110, 200, "Project Manager")
    actor(110, 440, "Admin")
    actor(990, 470, "Director (viewer)")
    actor(990, 110, "Outlook / timer")
    for y in (165, 210, 255, 300, 345, 390, 435, 480):
        s.raw(f'<line x1="130" y1="250" x2="320" y2="{y}" stroke="{GRAY}" stroke-width="1.2"/>')
    s.raw(f'<line x1="130" y1="490" x2="320" y2="525" stroke="{GRAY}" stroke-width="1.2"/>')
    for y in (480, 570, 390):
        s.raw(f'<line x1="970" y1="520" x2="780" y2="{y}" stroke="{GRAY}" stroke-width="1.2"/>')
    for y in (120, 165, 390):
        s.raw(f'<line x1="970" y1="160" x2="780" y2="{y}" stroke="{GRAY}" stroke-width="1.2"/>')
    return s


def sequence():
    s = SVG(1100, 640, "Figure: Sequence, Minutes of Meeting follow-up loop")
    cols = [("Organiser", 90), ("Outlook", 280), ("ORBIT engine", 480), ("Database", 680), ("Project Manager", 860), ("Excel", 1020)]
    for name, x in cols:
        s.box(x - 68, 60, 136, 40, name, "", "#fff", NAVY, tsize=13)
        s.raw(f'<line x1="{x}" y1="100" x2="{x}" y2="610" stroke="{GRAY}" stroke-dasharray="4 4"/>')
    msgs = [(90, 280, 130, "meeting notice e-mail"), (280, 480, 165, "poll: new mail"), (480, 680, 200, "meeting + agenda saved"),
            (480, 1020, 235, "log row"), (480, 860, 270, "reminder 1 day / 1 h before"), (480, 480, 310, "meeting ends: status 'held'"),
            (480, 860, 350, "after grace: 'MoM pending' alert"), (860, 480, 390, "approve draft (Send)"),
            (480, 280, 425, "send 'Request for MoM [ORBIT#M-5]'"), (280, 90, 460, "delivered"), (90, 280, 495, "reply with MoM.pdf"),
            (280, 480, 530, "poll: reply found"), (480, 680, 565, "tag matched: mom_status = received"), (480, 1020, 595, "row updated: MoM Received")]
    for a, b, y, t in msgs:
        if a == b:
            s.path(f"M {a} {y - 8} h 50 v 16 h -46", BLUE)
            s.text(a + 60, y, t, 11.5, BLUE, anchor="start", italic=True)
        else:
            s.arrow(a, y, b, y, color=BLUE if a == 480 else GREEN if a == 90 else NAVY)
            s.text((a + b) / 2, y - 6, t, 11.5, NAVY, italic=True)
    return s


def timeline():
    s = SVG(1100, 330, "Figure: Reminder & follow-up timeline (default settings)")
    s.raw(f'<line x1="60" y1="170" x2="1050" y2="170" stroke="{NAVY}" stroke-width="3" marker-end="url(#a0b1730)"/>')
    s.raw(f'<rect x="520" y="140" width="4" height="60" fill="{RED}"/>')
    s.text(522, 225, "DUE TIME", 13, RED, bold=True)
    pts = [(140, "2 days before", "reminder", BLUE), (300, "1 day before", "reminder", BLUE), (450, "2 hours before", "reminder", BLUE),
           (620, "+0 h", "overdue alert|+ chase 1", AMBER), (780, "+24 h", "chase 2 (cc|escalation)", RED), (940, "+48 h", "chase 3|(last)", RED)]
    for x, t, sub, c in pts:
        s.raw(f'<circle cx="{x}" cy="170" r="9" fill="{c}"/>')
        s.text(x, 140, t, 12.5, c, bold=True)
        s.text(x, 200, sub, 11.5, GRAY)
    s.text(550, 290, "Every step has a unique key, so nothing is ever sent twice; after downtime only the latest pending step runs.", 12.5, GRAY, italic=True)
    s.text(550, 310, "A changed due date (e.g. a rescheduled meeting) starts a fresh cycle. All offsets are editable in Settings.", 12.5, GRAY, italic=True)
    return s


if __name__ == "__main__":
    from playwright.sync_api import sync_playwright

    diagrams = {"architecture": architecture(), "dataflow": dataflow(), "erd": erd(), "usecase": usecase(),
                "sequence": sequence(), "timeline": timeline()}
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(device_scale_factor=2)
        for name, d in diagrams.items():
            svg = d.svg()
            (OUT / f"{name}.svg").write_text(svg, encoding="utf-8")
            pg.set_viewport_size({"width": d.w, "height": d.h})
            pg.set_content(f"<html><head><meta charset='utf-8'></head><body style='margin:0'>{svg}</body></html>")
            pg.screenshot(path=str(OUT / f"{name}.png"))
        b.close()
    print("diagrams:", ", ".join(diagrams))
