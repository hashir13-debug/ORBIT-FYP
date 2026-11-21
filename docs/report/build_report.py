"""Builds the FYP report (Word) from text + diagrams + screenshots.
Run:  python docs/report/build_report.py   ->  docs/ORBIT_FYP_Report.docx
Fill the [bracketed] fields (names, roll numbers, supervisor) in Word."""
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[2]
DIAG = ROOT / "docs" / "diagrams"
SHOT = ROOT / "docs" / "screenshots"
OUT = ROOT / "docs" / "ORBIT_FYP_Report.docx"
NAVY = RGBColor(0x0B, 0x17, 0x30)
BLUE = RGBColor(0x24, 0x53, 0xD6)

doc = Document()
sec = doc.sections[0]
sec.page_height, sec.page_width = Cm(29.7), Cm(21.0)
sec.left_margin = sec.right_margin = Cm(2.5)
sec.top_margin = sec.bottom_margin = Cm(2.2)

st = doc.styles
st["Normal"].font.name = "Calibri"
st["Normal"].font.size = Pt(11.5)
st["Normal"].paragraph_format.space_after = Pt(6)
st["Normal"].paragraph_format.line_spacing = 1.25
for lvl, size in ((1, 20), (2, 14.5), (3, 12.5)):
    h = st[f"Heading {lvl}"]
    h.font.name = "Calibri"
    h.font.size = Pt(size)
    h.font.color.rgb = NAVY if lvl != 2 else BLUE
    h.font.bold = True
    h.paragraph_format.space_before = Pt(18 if lvl == 1 else 12)
    h.paragraph_format.space_after = Pt(8)

fig_no = [0]
tab_no = [0]
chapter = [0]


def field(paragraph, instr):
    r = paragraph.add_run()
    for tag, text in (("begin", None), (None, instr), ("separate", None), (None, "Right-click → Update Field"), ("end", None)):
        if tag:
            e = OxmlElement("w:fldChar")
            e.set(qn("w:fldCharType"), tag)
            r._r.append(e)
        elif text == instr:
            t = OxmlElement("w:instrText")
            t.set(qn("xml:space"), "preserve")
            t.text = instr
            r._r.append(t)
        else:
            r2 = paragraph.add_run(text)
            r2.italic = True
            r = paragraph.add_run()


def page_break():
    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)


def H1(text):
    chapter[0] += 1
    page_break()
    doc.add_heading(f"Chapter {chapter[0]}: {text}", 1)


def H2(text):
    doc.add_heading(text, 2)


def H3(text):
    doc.add_heading(text, 3)


def P(text, bold_lead=None, italic=False, align=None):
    p = doc.add_paragraph()
    if bold_lead:
        p.add_run(bold_lead).bold = True
    r = p.add_run(text)
    r.italic = italic
    if align == "j":
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    elif align == "c":
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    return p


def bullets(items, style="List Bullet"):
    for it in items:
        p = doc.add_paragraph(style=style)
        if isinstance(it, tuple):
            p.add_run(it[0]).bold = True
            p.add_run(it[1])
        else:
            p.add_run(it)


def figure(path, caption, width=15.5):
    if not Path(path).exists():
        P(f"[missing image: {Path(path).name}]", italic=True)
        return
    doc.add_picture(str(path), width=Cm(width))
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    fig_no[0] += 1
    c = doc.add_paragraph(style="Caption")
    c.add_run(f"Figure {chapter[0]}.{fig_no[0]}: {caption}")
    c.alignment = WD_ALIGN_PARAGRAPH.CENTER


def shade(cell, hexcolor):
    tcPr = cell._tc.get_or_add_tcPr()
    s = OxmlElement("w:shd")
    s.set(qn("w:val"), "clear")
    s.set(qn("w:color"), "auto")
    s.set(qn("w:fill"), hexcolor)
    tcPr.append(s)


def table(headers, rows, caption=None, widths=None):
    if caption:
        tab_no[0] += 1
        c = doc.add_paragraph(style="Caption")
        c.add_run(f"Table {chapter[0]}.{tab_no[0]}: {caption}")
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, h in enumerate(headers):
        cell = t.rows[0].cells[i]
        cell.text = ""
        r = cell.paragraphs[0].add_run(h)
        r.bold = True
        r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        r.font.size = Pt(10)
        shade(cell, "0B1730")
    for row in rows:
        cells = t.add_row().cells
        for i, v in enumerate(row):
            cells[i].text = ""
            run = cells[i].paragraphs[0].add_run(str(v))
            run.font.size = Pt(9.5)
            if str(v) in ("Pass", "PASS"):
                run.font.color.rgb = RGBColor(0x13, 0x8A, 0x4B)
                run.bold = True
    if widths:
        for row in t.rows:
            for i, w in enumerate(widths):
                row.cells[i].width = Cm(w)
    doc.add_paragraph()
    return t


def reset_counters():
    fig_no[0] = 0
    tab_no[0] = 0


# =========================================================== title page
for _ in range(2):
    doc.add_paragraph()
P("SIR SYED UNIVERSITY OF ENGINEERING & TECHNOLOGY, KARACHI", align="c").runs[0].bold = True
P("[Department of Computer Engineering / Software Engineering]", align="c")
doc.add_paragraph()
t = P("ORBIT", align="c")
t.runs[0].font.size = Pt(40)
t.runs[0].bold = True
t.runs[0].font.color.rgb = BLUE
t = P("Outlook Integrated Smart AI Project Management Dashboard", align="c")
t.runs[0].font.size = Pt(18)
t.runs[0].bold = True
t.runs[0].font.color.rgb = NAVY
P("(Outlook Reminders, Briefings & Input Tracking)", align="c", italic=True)
doc.add_paragraph()
P("Final Year Project Report", align="c").runs[0].font.size = Pt(14)
P("Industry project proposed by SUPARCO (Project No. 26)", align="c")
P("Domain: Artificial Intelligence, Software Engineering & Project Management", align="c", italic=True)
doc.add_paragraph()
table(["Group member", "Roll number"], [["Hashir Junaid", "[Roll No.]"], ["[Member 2]", "[Roll No.]"], ["[Member 3]", "[Roll No.]"]])
P("Supervisor: [Supervisor name]", align="c").runs[0].bold = True
P("Industry advisor: [SUPARCO contact]", align="c")
P("Batch [20XX] · Session [2026–2027]", align="c")

# =========================================================== front matter
page_break()
doc.add_heading("Certificate of Approval", 1)
P("This is to certify that the final year project report titled \"ORBIT — Outlook Integrated Smart AI Project Management "
  "Dashboard\" submitted by the students named on the title page has been examined and approved as partial fulfilment of the "
  "requirements for the degree of Bachelor of [Engineering / Science] in [Discipline].", align="j")
for role in ("Supervisor", "Co-Supervisor / Industry Advisor", "Chairman, Department"):
    doc.add_paragraph()
    P(f"______________________________\n{role}")

page_break()
doc.add_heading("Declaration", 1)
P("We declare that this project and report are our own work, carried out under the guidance of our supervisor. All sources of "
  "information, software libraries and tools used have been acknowledged. No part of this work has been submitted for any other "
  "degree or qualification.", align="j")

page_break()
doc.add_heading("Acknowledgement", 1)
P("We are grateful to Allah Almighty for giving us the ability to complete this project. We thank our supervisor [name] for "
  "continuous guidance, the Space & Upper Atmosphere Research Commission (SUPARCO) for proposing a real problem faced by its "
  "project management office, and our families and teachers at Sir Syed University of Engineering & Technology for their "
  "support throughout our degree.", align="j")

page_break()
doc.add_heading("Abstract", 1)
P("Project managers in large government organisations such as SUPARCO receive a constant stream of e-mails announcing meetings, "
  "requesting departmental inputs, setting submission deadlines and circulating minutes of meeting (MoM). Tracking these by hand "
  "in Outlook leads to missed deadlines, minutes that are never received and inputs that are chased late. This project delivers "
  "ORBIT, a stand-alone Windows application with a centralised dashboard that connects to Microsoft Outlook 2016, automatically "
  "detects relevant e-mails, and uses an artificial-intelligence extraction engine to identify meetings (subject, date, time, "
  "venue, participants and agenda), deadlines, action items, document requests and multi-departmental input requests.", align="j")
P("Every extracted item is archived in a database, logged to a continuously updated Microsoft Excel workbook, and placed under a "
  "configurable reminder engine that alerts the project manager before deadlines, marks meetings as held, asks organisers for "
  "minutes after a grace period and chases departments whose inputs are pending, with escalation to a director. Replies are "
  "matched back automatically using tracking tags, e-mail threads and subjects, so a received MoM, a department's inputs or a "
  "submitted report closes the corresponding record without manual effort — the full circle from e-mail to closure.", align="j")
P("The AI engine runs completely offline (no correspondence leaves the organisation), with an optional cloud language model "
  "(Anthropic Claude) for unusual wording; uncertain results are routed to a human review queue instead of being created silently. "
  "The system is implemented in Python (FastAPI, SQLAlchemy) and React, is packaged as a single ORBIT.exe, and is verified by 78 "
  "automated unit and API tests and 35 end-to-end browser checks. A web demonstration with sample data is also provided.", align="j")
P("Keywords: e-mail information extraction, natural language processing, project management, Outlook automation, reminder systems, "
  "Excel logging, human-in-the-loop AI.", italic=True)

page_break()
doc.add_heading("Table of Contents", 1)
field(doc.add_paragraph(), 'TOC \\o "1-3" \\h \\z \\u')
page_break()
doc.add_heading("List of Figures", 1)
field(doc.add_paragraph(), 'TOC \\h \\z \\c "Figure"')

# =========================================================== chapter 1
H1("Introduction")
reset_counters()
H2("1.1 Background")
P("SUPARCO's Project Management Office (PMO) coordinates many projects at once — ground segment upgrades, satellite subsystems, "
  "procurement and development plans. Almost all coordination happens over Microsoft Outlook: meeting notices, requests for "
  "progress reports and presentations, instructions to submit inputs for development plans, and minutes of meeting circulated "
  "after each meeting. A single project manager may receive dozens of such e-mails a day, and each one creates an obligation "
  "for someone: attend, prepare, submit, or follow up.", align="j")
H2("1.2 Problem Statement")
P("Outlook stores these e-mails but does not understand them. Deadlines written inside the message body (\"not later than "
  "25/11/2026 COB\") are not turned into reminders; there is no record of which departments have replied to a request for "
  "inputs; and nobody is reminded when minutes of a meeting have not arrived. Follow-up therefore depends on memory and manual "
  "spreadsheets, which leads to missed deadlines, late inputs and incomplete records of meetings and decisions.", align="j")
H2("1.3 Objectives")
bullets([
    "Automatically detect relevant e-mails from Microsoft Outlook 2016 (Inbox and Sent Items).",
    "Use AI to extract meeting details (subject, date, time, venue, participants, agenda), deadlines, action items, document "
    "requests (MoM, reports, presentations) and multi-departmental input requests.",
    "Archive every item in a centralised dashboard and log it to Microsoft Excel.",
    "Send automatic alerts before deadlines and follow up on post-action documents and pending inputs.",
    "Close records automatically when the awaited reply arrives (the full circle), keeping a formal record of all meetings and deadlines.",
    "Provide custom settings for input tracking, reminders and alert generation.",
])
H2("1.4 Key Performance Indicators (from the project brief)")
table(["KPI / deliverable in the brief", "How ORBIT delivers it", "Where"],
      [["Stand-alone software with a centralised dashboard for archiving", "ORBIT.exe for Windows (tray app, single instance, start with Windows) serving a role-based dashboard; every e-mail, meeting, task, input tracker, alert and follow-up is archived and searchable", "Ch. 5.7, 7"],
       ["Automatic e-mail detection from Outlook 2016 and data logging in MS Excel", "Outlook COM connector polls Inbox and Sent Items; Excel workbook with 7 sheets rebuilt automatically after every change", "Ch. 5.3, 5.6"],
       ["Custom settings for input tracking, reminders and alert generation", "Settings for tracked categories, own keywords, departments, reminder offsets, chase interval, MoM grace period, escalation, e-mail mode, office hours", "Ch. 5.5, 7"]],
      "Project KPIs and their fulfilment", [5, 8.5, 2.5])
H2("1.5 Scope")
P("In scope: a single organisation's PMO mailbox (Outlook 2016 desktop, or IMAP), English-language office correspondence, "
  "Windows desktop deployment, and a web demonstration. Out of scope: Urdu-language parsing, mobile apps, direct calendar "
  "write-back to Exchange, and integration with SUPARCO's internal ERP systems (listed as future work).", align="j")
H2("1.6 Methodology")
P("The project followed an iterative, test-driven approach: requirements were derived from the SUPARCO brief; a corpus of "
  "realistic office e-mails was written to cover every case in the brief; the extraction engine, reminder engine and dashboard "
  "were built in short iterations, each closed by automated tests and browser-based end-to-end checks on desktop and phone "
  "screen sizes.", align="j")
H2("1.7 Report Organisation")
P("Chapter 2 reviews existing approaches. Chapter 3 specifies the requirements. Chapter 4 presents the design, Chapter 5 the "
  "implementation, Chapter 6 the testing, and Chapter 7 the results and user guide. Chapter 8 concludes with limitations and "
  "future work.", align="j")

# =========================================================== chapter 2
H1("Literature Review and Existing Systems")
reset_counters()
H2("2.1 Manual tracking in Outlook")
P("Outlook offers flags, categories, rules and calendar reminders, but each must be set by hand per e-mail. Rules match only "
  "fixed words in the subject or sender; they cannot read a deadline written in the body, cannot tell which of five departments "
  "has replied, and cannot ask for minutes after a meeting.", align="j")
H2("2.2 Project management tools")
P("Tools such as Microsoft Planner, Jira, Asana and Trello track tasks well once someone types them in. They do not read the "
  "PM's mailbox, so the same information must be entered twice, and government offices often cannot move official "
  "correspondence to cloud services.", align="j")
H2("2.3 AI e-mail assistants")
P("Commercial assistants (e.g. Microsoft 365 Copilot, Gmail smart features) summarise and draft replies, but they are cloud-based, "
  "require newer Microsoft 365 licences rather than Outlook 2016, and do not maintain a long-term, auditable tracker of meetings, "
  "MoMs and departmental inputs with escalation.", align="j")
H2("2.4 Information extraction approaches")
bullets([
    ("Rule-based NLP: ", "patterns for dates, times, labelled fields and request phrases. Transparent, fast and fully offline; strong "
                         "for formal office e-mails which follow conventions (\"Date:\", \"Venue:\", \"not later than\")."),
    ("Statistical / machine-learning NER: ", "needs a large labelled corpus of the organisation's own mail, which is not available "
                                             "for confidential correspondence."),
    ("Large language models (LLMs): ", "robust to free wording and can return structured JSON, but require sending text to a "
                                       "cloud provider and can make occasional errors that must be caught."),
])
P("ORBIT therefore uses a hybrid: an offline rule-based engine by default, an optional LLM for unusual wording, and a confidence "
  "score with a human review queue for anything uncertain.", align="j")
table(["Capability", "Outlook rules", "Planner / Jira", "Copilot-type", "ORBIT"],
      [["Reads deadlines inside e-mail text", "No", "No", "Partly", "Yes"],
       ["Meeting agenda & participants extracted", "No", "No", "Partly", "Yes"],
       ["Tracks which departments replied", "No", "Manual", "No", "Yes, automatic"],
       ["Asks for MoM after meeting", "No", "No", "No", "Yes"],
       ["Works with Outlook 2016", "Yes", "n/a", "No", "Yes"],
       ["Runs fully offline", "Yes", "No", "No", "Yes"],
       ["Excel log", "No", "Export", "No", "Live, automatic"]],
      "Comparison with existing approaches", [5, 2.5, 2.7, 2.7, 3])

# =========================================================== chapter 3
H1("Requirements Specification")
reset_counters()
H2("3.1 Stakeholders and users")
table(["Role", "Description", "Permissions in ORBIT"],
      [["Project Manager", "Owner of the mailbox; main user", "Manager: work with all records, approve and send follow-ups"],
       ["Director / senior officer", "Wants visibility without editing", "Viewer: read-only dashboard and reports"],
       ["Administrator (IT)", "Installs and configures", "Admin: everything incl. settings, departments, users, activity log"],
       ["Departments / organisers", "Receive follow-up e-mails", "No login; reply by e-mail"]],
      "Stakeholders", [4, 5.5, 6.5])
H2("3.2 Functional requirements")
fr = [
    ("FR-01", "Connect to Outlook 2016 (COM) and read Inbox and Sent Items periodically; also support IMAP/SMTP and a drop folder."),
    ("FR-02", "Never process the same message twice (unique Message-ID)."),
    ("FR-03", "Skip auto-replies, newsletters and senders/keywords configured by the user."),
    ("FR-04", "Classify each e-mail: meeting, deadline, input request, document, action, reply, update or information."),
    ("FR-05", "Extract meeting subject, date, start/end time, venue, participants and agenda (incl. Outlook meeting requests)."),
    ("FR-06", "Extract deadlines in all common formats (day-first dates, relative dates, working days, COB, 24-h times)."),
    ("FR-07", "Extract action items with owner department and due date; document requests (MoM, report, presentation)."),
    ("FR-08", "Detect requests for inputs sent to several departments and track each department separately."),
    ("FR-09", "Give a confidence score; send low-confidence e-mails to a review queue for confirmation or correction."),
    ("FR-10", "Highlight in the e-mail the words the AI used (explainability)."),
    ("FR-11", "Detect cancelled and rescheduled meetings and update the record."),
    ("FR-12", "Close the loop: MoM reply → minutes received; department reply → inputs received; submission → task done."),
    ("FR-13", "Remind before deadlines/meetings/input due dates at user-defined offsets."),
    ("FR-14", "Chase overdue items at a set interval up to a maximum, with escalation copy to a director."),
    ("FR-15", "Mark meetings held and request MoM from the organiser after a grace period."),
    ("FR-16", "Write follow-up e-mails as drafts for approval or send automatically, optionally only in office hours."),
    ("FR-17", "Maintain an Excel workbook (meetings, deadlines, input tracking, alerts, follow-ups, e-mail log)."),
    ("FR-18", "Dashboard with KPIs, today's agenda, deadlines, pending MoMs, input progress and workload chart."),
    ("FR-19", "Calendar view, global search, archive filters and calendar (.ics) export."),
    ("FR-20", "Manual create/edit of meetings, tasks and input requests."),
    ("FR-21", "Reports: on-time rate, time to MoM, department responsiveness, weekly trends."),
    ("FR-22", "User accounts with admin/manager/viewer roles enforced on the server; activity log."),
    ("FR-23", "Settings for tracking, keywords, departments, reminders, alerts, e-mail mode, Excel and AI engine."),
]
table(["ID", "Requirement"], [list(x) for x in fr], "Functional requirements", [1.6, 14.4])
H2("3.3 Non-functional requirements")
table(["ID", "Category", "Requirement"],
      [["NFR-01", "Privacy", "Default AI runs offline; no e-mail content leaves the PC unless the admin enables the cloud model."],
       ["NFR-02", "Security", "Hashed passwords (bcrypt), signed HttpOnly session cookie, server-side role checks, CSRF header, login throttling, audit log, secrets never returned by the API."],
       ["NFR-03", "Reliability", "No duplicate reminders; no stale burst after downtime; a stuck Outlook never freezes the app (time-limited calls); one bad e-mail never stops a sync."],
       ["NFR-04", "Usability", "Plain labels, confirmation boxes for outward actions, instant feedback, works on desktop and phone widths, dark mode."],
       ["NFR-05", "Performance", "A sync of hundreds of e-mails completes in seconds; dashboard loads under 1 s locally."],
       ["NFR-06", "Portability", "Single ORBIT.exe for Windows 10/11; same code runs as a web demo in a container."],
       ["NFR-07", "Maintainability", "Modular code (connectors, extractor, engine, API, UI) with 78 automated tests."]],
      "Non-functional requirements", [1.8, 2.7, 11.5])
H2("3.4 Use cases")
figure(DIAG / "usecase.png", "Use case diagram")
H2("3.5 Assumptions and constraints")
bullets(["The PM's PC runs Windows with Outlook 2016 (or later) configured and open.",
         "Office correspondence is in English and largely follows formal conventions.",
         "Department contact e-mails are maintained in ORBIT's department directory."])

# =========================================================== chapter 4
H1("System Design")
reset_counters()
H2("4.1 Architecture")
P("ORBIT is a local client–server application: a Python engine runs on the PM's PC and serves a React dashboard to a browser "
  "window on the same machine. The engine is organised into independent modules (Figure 4.1).", align="j")
figure(DIAG / "architecture.png", "System architecture")
table(["Module", "Responsibility"],
      [["Connectors", "Outlook COM, IMAP/SMTP, drop folder, demo; fetch and send mail behind one interface"],
       ["Extractor", "Offline rules engine (dates, labels, sentences, departments, signals) + optional Claude engine"],
       ["Ingest", "De-duplication, ignore rules, loop closing, record creation, review queue"],
       ["Reminder engine", "Pre-reminders, overdue chases, MoM follow-ups, input chases, escalation"],
       ["Engine / scheduler", "Background thread: poll mailbox, run reminders, send queue, keep Excel in step"],
       ["Excel logger", "Rebuilds the workbook atomically; retries if the file is open in Excel"],
       ["REST API", "Authentication, roles, validation, JSON for the dashboard"],
       ["Dashboard", "React single-page app: 10 screens, live refresh"]],
      "Modules", [3.5, 12.5])
H2("4.2 Data flow — the full circle")
figure(DIAG / "dataflow.png", "Data flow from e-mail to closure")
H2("4.3 Database design")
figure(DIAG / "erd.png", "Entity relationship diagram")
P("Each record keeps a link to the e-mail that created it and to the e-mail that closed it, giving a complete, auditable trail. "
  "Alerts and outbox entries carry a unique de-duplication key built from the record, the step and the due time — the core of "
  "the \"never twice\" guarantee.", align="j")
H2("4.4 AI extraction pipeline")
bullets([("Normalise: ", "join subject and body; cut quoted history of replies so old dates are not re-read."),
         ("Labelled fields: ", "Date:, Time:, Venue:, Agenda:, Participants:, Deadline: (common in official notices)."),
         ("Dates & times: ", "explicit (20/11/2026, 20th Nov 2026, November 20), relative (tomorrow, next Friday, within 3 working "
                             "days, end of week), times (10:30 AM, 1030 hrs, 3 pm, noon, COB) and ranges; each hit keeps its character span."),
         ("Sentences: ", "hard-wrapped lines are re-joined, then obligations are found by request phrases (\"is requested to\", "
                         "\"kindly submit\") and deadline triggers (by, before, NLT, not later than)."),
         ("Entities: ", "departments by name, code (case-sensitive, so \"it\" is not IT) and aliases; people from labels and recipients."),
         ("Decide & score: ", "category, structured records and a confidence score; below the threshold → review queue."),
         ("Reply signals: ", "MoM attached, inputs provided, document submitted, cancelled, rescheduled; ORBIT tags such as [ORBIT#M-12].")])
H2("4.5 Reminder algorithm")
figure(DIAG / "timeline.png", "Reminder and follow-up timeline")
P("For each open item and each configured offset, a reminder fires once when the current time passes (due − offset). If several "
  "offsets passed while ORBIT was off, only the latest fires. After the due time, chase k fires only when k chases have already "
  "been sent and at least the repeat interval has passed since the last, up to the maximum; from the configured chase number the "
  "escalation address is copied. Changing the due time changes the keys, so a rescheduled item starts a fresh cycle.", align="j")
H2("4.6 Sequence of the MoM follow-up")
figure(DIAG / "sequence.png", "Sequence diagram: MoM follow-up loop")
H2("4.7 User interface design")
P("The dashboard follows a calm, information-dense layout: a dark navigation sidebar with live counters, a search bar for "
  "everything, KPI cards that open the matching filtered list, and side drawers for details so the user never loses their place. "
  "Colour is used consistently: blue for meetings, amber for deadlines, violet for departmental inputs, red for overdue, green for "
  "completed.", align="j")

# =========================================================== chapter 5
H1("Implementation")
reset_counters()
H2("5.1 Technology stack")
table(["Layer", "Technology", "Reason"],
      [["Language (engine)", "Python 3.12/3.13", "Rich libraries for Outlook COM, Excel and NLP"],
       ["Web framework", "FastAPI + Uvicorn", "Fast, typed, automatic API docs at /api/docs"],
       ["Database", "SQLite via SQLAlchemy 2.0 (WAL mode)", "Zero-install, single file, reliable"],
       ["Outlook", "pywin32 (COM)", "Works with Outlook 2016 and Exchange without server access"],
       ["Excel", "openpyxl", "Writes native .xlsx with tables and conditional colours"],
       ["AI", "Own rules engine; optional Anthropic Claude (structured JSON output)", "Offline by default, LLM optional"],
       ["Security", "bcrypt, PyJWT", "Standard password hashing and signed sessions"],
       ["Front-end", "React 18, React Router, Vite, lucide icons", "Fast single-page dashboard"],
       ["Packaging", "PyInstaller, pystray", "Single ORBIT.exe with tray icon"],
       ["Testing", "pytest, FastAPI TestClient, Playwright", "Unit, API and real-browser tests"],
       ["Web demo", "Docker on Render", "Public demonstration with sample data"]],
      "Technology stack", [3.2, 6, 6.8])
H2("5.2 Project structure")
P("app/backend/orbit — engine (config, db, models, extractor/, connectors/, ingest, reminders, engine, excel, api/); "
  "app/backend/tests — 78 automated tests; app/frontend/src — React dashboard; app/launcher — desktop launcher and build script; "
  "docs — report, diagrams, screenshots.", align="j")
H2("5.3 Outlook 2016 integration")
P("The connector attaches to the Outlook instance the user already has open (GetActiveObject), so it never launches Outlook in "
  "the background where a first-run wizard or profile dialog could block. For each watched folder the items are sorted newest "
  "first and read until the cut-off date — this avoids Outlook's locale-dependent date filter, which breaks on day-first regional "
  "settings used in Pakistan. Exchange (X.500) sender addresses are resolved to SMTP; meeting requests are read through their "
  "associated appointment, giving exact start, end, location and attendees. Every COM call runs in its own thread with a time "
  "limit, so an unresponsive Outlook produces a clear message instead of freezing ORBIT. Follow-ups are sent with "
  "Outlook's own CreateItem/Send, so they appear in the user's Sent Items.", align="j")
H2("5.4 AI extraction engine")
P("The rules engine (about 700 lines) is described in Section 4.4. When the administrator enables Claude, the e-mail, the "
  "department list and the received time are sent with a strict JSON schema; the model's answer replaces the structured fields "
  "while highlights and reply signals still come from the local engine. Any failure — no network, rejected key, refusal, invalid "
  "JSON — silently falls back to the local result, so mail processing never stops.", align="j")
H2("5.5 Settings")
table(["Group", "Examples"],
      [["Tracking", "track meetings / deadlines / inputs / actions / documents; extra keywords; ignore senders and words; default deadline time"],
       ["AI", "local or Claude; auto-accept confidence threshold"],
       ["Reminders", "offsets before deadlines, meetings and inputs (e.g. 2 days, 1 day, 2 hours)"],
       ["Follow-ups", "chase interval and maximum; MoM grace period, interval and maximum; escalation address and threshold"],
       ["Sending", "alerts only / draft for approval / send automatically; office hours only"],
       ["Mailbox", "Outlook folders and profile, start Outlook if closed, IMAP/SMTP, drop folder, poll interval, look-back days"],
       ["Excel", "enabled, file location, write now"],
       ["Organisation", "name, PM name and address, time zone, office hours and working days; departments; users"]],
      "Configurable settings", [3, 13])
H2("5.6 Excel logging")
P("After any change the workbook is regenerated from the database into a temporary file and swapped in atomically, so the "
  "sheet can never drift from the dashboard. If the user has the file open, Windows locks it; ORBIT keeps the update pending, "
  "shows a notice and writes it as soon as the file is closed. Sheets: Summary, Meetings, Deadlines & Actions, Input Tracking, "
  "Alerts, Sent Follow-ups, E-mail Log — each a formatted Excel table with overdue rows in red and completed rows in green.", align="j")
H2("5.7 Desktop packaging")
P("ORBIT.exe (PyInstaller, one file) starts the engine on 127.0.0.1:8765 (local only), opens the dashboard in a Microsoft Edge "
  "app window and stays in the system tray with Open, Start with Windows and Quit. Starting it again only opens the window. "
  "Data is kept in %APPDATA%\\ORBIT. On first start the administrator must replace the default password.", align="j")
H2("5.8 Security implementation")
bullets(["Passwords hashed with bcrypt; new users must change their first password.",
         "Session as a signed JWT in an HttpOnly, SameSite cookie; role or password changes end old sessions immediately.",
         "Every route checks the role on the server; the interface hides what a role cannot do, but the server is the authority.",
         "State-changing requests must carry a custom header that foreign web pages cannot add (CSRF protection).",
         "Five wrong passwords lock the username for five minutes; the last active admin cannot be removed.",
         "API keys and mailbox passwords are write-only; the API reports only whether they are set.",
         "All important actions are written to the activity log."])
H2("5.9 Web demonstration")
P("The same code runs in a Docker container in demo mode: it loads 21 fictional sample e-mails (fictional names and the "
  "agency.example domain), uses a simulated mailbox that never sends real mail, and shows the demo accounts on the sign-in page.", align="j")

# =========================================================== chapter 6
H1("Testing")
reset_counters()
H2("6.1 Strategy")
P("Testing was done at three levels: unit tests for the extraction engine and reminder logic with simulated time; API tests "
  "for authentication, roles and validation; and end-to-end tests driving a real Chromium browser through complete user journeys "
  "on desktop and phone screen sizes. The Outlook connector was tested against a stand-in of the Outlook object model, and "
  "against the real Outlook 2016 installation for the closed-Outlook case.", align="j")
table(["Test file", "Tests", "What it covers"],
      [["test_dates.py", "19", "15 date/time formats, ranges, separate Date:/Time: lines, invalid dates, no false positives"],
       ["test_extractor.py", "18", "meetings, agenda, participants de-duplication, merged deadlines, owners, documents, input requests, reply signals, cancel/reschedule, review routing, quoted history, custom keywords"],
       ["test_pipeline.py", "14", "duplicates, auto-replies, forwarded invites, tag-based closure, full demo story, reminders fire once, catch-up, spaced & capped chases with escalation, MoM follow-up, input chase, in-app mode"],
       ["test_api.py", "17", "login required, throttling, CSRF, role matrix, last admin, immediate role change, forced password change, validation, simulated e-mail, Excel export, secrets hidden"],
       ["test_outlook.py", "7", "Outlook COM reading (Inbox, Sent, Exchange addresses, meeting requests), cut-off, sending, closed Outlook never launched, hung Outlook times out, missing pywin32"],
       ["test_excel_connectors.py", "3", ".eml parsing (HTML + attachments), drop folder, Excel written and retried when locked"],
       ["Total", "78", "All passing"]],
      "Automated test suite (pytest)", [4, 1.4, 10.6])
H2("6.2 End-to-end browser tests")
table(["#", "Scenario", "Expected", "Result"],
      [["1", "Viewer signs in", "No create/edit buttons, no Settings menu", "Pass"],
       ["2", "Viewer calls create/settings/users API directly", "403 refused by the server", "Pass"],
       ["3", "POST without the CSRF header", "403 refused", "Pass"],
       ["4", "Manager corrects an uncertain e-mail into a meeting, double-clicks Save", "Exactly one meeting created; review queue empty", "Pass"],
       ["5", "Paste a new e-mail through 'Test with an e-mail'", "Meeting (Committee Room 1) and Finance deadline created; 14 highlights", "Pass"],
       ["6", "Organiser replies with MoM attached", "Meeting marked MoM received; dashboard count drops to 0", "Pass"],
       ["7", "Engineering replies with inputs", "Engineering marked received in the tracker", "Pass"],
       ["8", "Remaining department marked 'not needed'", "Request becomes complete", "Pass"],
       ["9", "Send a waiting follow-up draft", "Status Sent", "Pass"],
       ["10", "Tick an overdue task done", "Leaves Overdue list instantly; completion time saved", "Pass"],
       ["11", "Manager tries settings / delete", "403 refused", "Pass"],
       ["12", "Download Excel log", "File ORBIT_Log_<date>.xlsx with all 7 sheets", "Pass"],
       ["13", "Admin adds a reminder offset", "Saved and still there after reload", "Pass"],
       ["14", "Invalid setting value", "400 with a clear message", "Pass"],
       ["15", "Add, duplicate, invalid department", "Added / 409 / 400", "Pass"],
       ["16", "Demo reset", "Sample mailbox restored", "Pass"],
       ["17", "Phone: menu and drawer", "Menu closes after navigation; drawer fits 390 px", "Pass"]],
      "End-to-end scenarios (35 individual checks, all passing)", [0.8, 6.2, 6.5, 1.5])
H2("6.3 Extraction results on the sample corpus")
table(["E-mail", "Expected", "ORBIT result"],
      [["Labelled meeting notice", "Meeting 10:30, venue, 4 agenda items, participants", "Correct, 98% confidence"],
       ["Free-text invitation", "Meeting 14:30, Board Room, 3 agenda items", "Correct"],
       ["Outlook meeting request", "Exact time from appointment, Teams", "Correct"],
       ["Audit reply deadline (split over two sentences)", "One task: submit replies, due 12:00", "Correct (merged)"],
       ["Action items for 3 departments", "Owners + dates; IT with no date", "Correct"],
       ["Outgoing input request to 4 departments", "Tracker with 4 departments", "Correct"],
       ["Finance / IT replies (\"nil input\")", "Departments marked received", "Correct"],
       ["Meeting cancelled / rescheduled replies", "Status cancelled / new time", "Correct"],
       ["Server maintenance notice", "Information only, no meeting", "Correct"],
       ["Vague \"sit together next week\"", "Sent to review", "Correct"],
       ["Out-of-office auto-reply", "Ignored", "Correct"]],
      "Sample corpus results (21 e-mails)", [5.5, 5.5, 5])
P("Note: this corpus was written to cover the brief and was also used during development, so it demonstrates coverage rather "
  "than general accuracy. Evaluation on real SUPARCO correspondence is the next step (Chapter 8).", italic=True)
H2("6.4 Defects found and fixed during testing")
table(["Defect", "Fix"],
      [["Calling Outlook when it is installed but never set up opened its welcome wizard and blocked the sync", "Attach only to a running Outlook; every COM call time-limited; mailbox read without holding the database lock"],
       ["Outlook date filter depends on Windows regional format", "Read newest-first and stop at the cut-off date instead"],
       ["Task tick box waited for the server before changing", "Instant (optimistic) change with rollback on error"],
       ["Sidebar scrolled away on long pages", "Layout fixed; verified at 1366 px and 390 px"],
       ["Wide titles pushed the dashboard sideways", "Grid columns allowed to shrink; no horizontal scroll at any width"],
       ["Hard-wrapped e-mail lines split a deadline from its request", "Paragraph re-joining before sentence analysis"],
       ["Pronoun \"it\" detected as IT department", "Short codes matched case-sensitively"]],
      "Defects found by testing", [7.5, 8.5])

# =========================================================== chapter 7
H1("Results and User Guide")
reset_counters()
shots = [("01-login.png", "Sign-in screen (demo accounts shown only in the web demo)"),
         ("02-dashboard.png", "Dashboard: KPIs, meetings, deadlines, MoMs awaited, departmental inputs, alerts and 14-day workload"),
         ("03-inbox.png", "AI Inbox: every e-mail with its detected type, AI confidence and created records"),
         ("04-ai-extraction.png", "What ORBIT understood, with the evidence highlighted in the e-mail"),
         ("05-review.png", "Needs review: an uncertain e-mail waiting for confirmation or correction"),
         ("06-meetings.png", "Meetings archive with status and MoM state"),
         ("07-meeting-mom.png", "Meeting details: agenda, participants, MoM follow-up history and actions"),
         ("08-deadlines.png", "Deadlines & Actions with countdowns and one-click completion"),
         ("09-input-tracker.png", "Input Tracker: which departments replied, with reminders"),
         ("10-calendar.png", "Calendar of meetings, deadlines and input due dates"),
         ("11-outbox.png", "Outbox: follow-up e-mails waiting for approval"),
         ("12-alerts.png", "Alerts: reminders, overdue warnings, follow-ups and detected changes"),
         ("13-reports.png", "Reports: on-time rate, time to MoM, department responsiveness"),
         ("14-settings-mailbox.png", "Settings: mailbox source (Outlook 2016, IMAP, drop folder, demo)"),
         ("15-settings-reminders.png", "Settings: reminders, follow-ups, escalation and sending mode"),
         ("16-settings-ai.png", "Settings: AI engine, confidence threshold and what to track"),
         ("17-dark-mode.png", "Dark mode")]
for f, cap in shots:
    figure(SHOT / f, cap, 15.5)
figure(SHOT / "18-phone.png", "Phone view", 6)
H2("7.1 Installation (Windows)")
bullets(["Copy ORBIT.exe to the PC and double-click it (Outlook should be open).",
         "Sign in as admin / admin123 and choose a new password.",
         "Settings → General: enter your name and e-mail; Departments: add department heads' addresses.",
         "Settings → Mailbox: Outlook 2016 → Test connection → Check mail now.",
         "Optional: right-click the tray icon → Start with Windows, so reminders keep running."], "List Number")
H2("7.2 Daily use")
bullets(["Open the Dashboard: today's meetings, deadlines and what is overdue.",
         "Check 'Needs review' and confirm or correct uncertain e-mails.",
         "Approve follow-ups in the Outbox (or let ORBIT send them automatically).",
         "Open the Excel log or the Reports page for weekly reporting."], "List Number")

# =========================================================== chapter 8
H1("Conclusion and Future Work")
reset_counters()
H2("8.1 Conclusion")
P("ORBIT meets all three KPIs of the SUPARCO brief: it is a stand-alone application with a centralised archive dashboard; it "
  "detects e-mails automatically from Outlook 2016 and logs everything to Microsoft Excel; and it offers custom settings for "
  "input tracking, reminders and alert generation. Beyond the brief, it closes the loop automatically when replies arrive, "
  "explains its AI decisions, keeps a human in control of uncertain results and outgoing e-mail, and protects confidential "
  "correspondence by working offline.", align="j")
H2("8.2 Limitations")
bullets(["The rules engine is tuned to formal English office mail; very informal or Urdu text needs the optional cloud model or review.",
         "The sample corpus is small and fictional; accuracy on real SUPARCO mail still has to be measured.",
         "Outlook must be open on the PM's PC for automatic detection (by design, to avoid background dialogs)."])
H2("8.3 Future work")
bullets(["Evaluate on anonymised real correspondence and report precision/recall per field.",
         "On-premise language model (no cloud) for free-wording e-mails.",
         "Write confirmed meetings into the Outlook calendar and accept/decline invitations.",
         "Read MoM attachments (PDF/Word) and extract decisions and new action items automatically.",
         "Multi-user server deployment for the whole PMO with shared departments and dashboards.",
         "Urdu and Roman-Urdu support; mobile notifications."])

# =========================================================== references & appendix
page_break()
doc.add_heading("References", 1)
refs = ["Microsoft, \"Outlook object model reference (Outlook VBA / COM)\", Microsoft Learn documentation.",
        "M. Hammond, \"pywin32 — Python for Windows extensions\", GitHub project documentation.",
        "S. Ramírez, \"FastAPI documentation\", fastapi.tiangolo.com.",
        "SQLAlchemy Project, \"SQLAlchemy 2.0 documentation\", sqlalchemy.org.",
        "E. Gazoni and C. Clark, \"openpyxl — a Python library to read/write Excel 2010 xlsx files\", documentation.",
        "Meta Open Source, \"React documentation\", react.dev.",
        "Anthropic, \"Claude API documentation: structured outputs\", docs.anthropic.com.",
        "D. Jurafsky and J. H. Martin, Speech and Language Processing, 3rd ed. draft, ch. on Information Extraction.",
        "R. Grishman, \"Information extraction: capabilities and challenges\", Notes for the 2012 International Winter School in Language and Speech Technologies.",
        "OWASP Foundation, \"OWASP Top 10 and Cheat Sheet Series (authentication, session management, CSRF)\", owasp.org.",
        "Project Management Institute, A Guide to the Project Management Body of Knowledge (PMBOK Guide), 7th ed., 2021."]
for i, r in enumerate(refs, 1):
    P(f"[{i}] {r}")

page_break()
doc.add_heading("Appendix A: Main API endpoints", 1)
table(["Method & path", "Purpose", "Role"],
      [["POST /api/auth/login, /logout", "Sign in / out", "any"],
       ["GET /api/dashboard", "KPIs and widgets", "viewer"],
       ["GET /api/emails, /emails/{id}", "AI inbox and details", "viewer"],
       ["POST /api/emails/{id}/approve | ignore | reprocess", "Review queue actions", "manager"],
       ["POST /api/emails/simulate", "Process a pasted e-mail", "manager"],
       ["GET/POST/PATCH /api/meetings…", "Meetings; /followup asks for MoM; /ics calendar file", "viewer / manager"],
       ["GET/POST/PATCH /api/tasks…", "Deadlines & actions; /remind", "viewer / manager"],
       ["GET/POST/PATCH /api/inputs…", "Input trackers; /responses/{id}; /chase", "viewer / manager"],
       ["GET /api/alerts, /outbox; POST /outbox/{id}/send", "Alerts and follow-up e-mails", "viewer / manager"],
       ["GET /api/calendar, /search, /analytics", "Calendar, search, reports", "viewer"],
       ["GET/PUT /api/settings", "Settings", "manager read / admin write"],
       ["POST /api/mailbox/test, /mailbox/sync", "Mailbox connection", "admin / manager"],
       ["/api/departments, /api/users, /api/audit", "Directory, accounts, activity log", "admin"],
       ["GET /api/export/excel", "Download the Excel log", "viewer"]],
      None, [6, 7, 3])
P("Interactive documentation of every endpoint is available at /api/docs while ORBIT is running.", italic=True)

doc.add_heading("Appendix B: Building from source", 1)
for line in ["cd app/frontend && npm ci && npx vite build",
             "cd app/backend && pip install -r requirements.txt",
             "python -m pytest            (78 tests)",
             "python -m uvicorn orbit.main:app --port 8765     (set ORBIT_DEMO=1 for sample data)",
             "powershell -File app/launcher/build_exe.ps1      (builds ORBIT.exe)"]:
    p = doc.add_paragraph()
    r = p.add_run(line)
    r.font.name = "Consolas"
    r.font.size = Pt(10)

# page numbers in footer
for s in doc.sections:
    fp = s.footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    field(fp, "PAGE")

doc.core_properties.title = "ORBIT — Outlook Integrated Smart AI Project Management Dashboard"
doc.core_properties.author = "Hashir Junaid"
doc.save(OUT)
print("saved", OUT)
