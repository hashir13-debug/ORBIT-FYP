"""Defense presentation (16:9) -> docs/ORBIT_FYP_Presentation.pptx"""
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN
from pptx.util import Emu, Inches, Pt
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
D, S = ROOT / "docs" / "diagrams", ROOT / "docs" / "screenshots"
NAVY, BLUE, WHITE, GRAY, LIGHT = RGBColor(0x0B, 0x17, 0x30), RGBColor(0x24, 0x53, 0xD6), RGBColor(255, 255, 255), RGBColor(0x5D, 0x6B, 0x82), RGBColor(0xF4, 0xF6, 0xFB)

prs = Presentation()
prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
W, H = prs.slide_width, prs.slide_height
blank = prs.slide_layouts[6]


def rect(sl, x, y, w, h, color):
    s = sl.shapes.add_shape(MSO_SHAPE.RECTANGLE, x, y, w, h)
    s.fill.solid()
    s.fill.fore_color.rgb = color
    s.line.fill.background()
    return s


def text(sl, x, y, w, h, t, size=18, color=NAVY, bold=False, align=PP_ALIGN.LEFT):
    tb = sl.shapes.add_textbox(x, y, w, h)
    tf = tb.text_frame
    tf.word_wrap = True
    for i, line in enumerate(t.split("\n")):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        r = p.add_run()
        r.text = line
        r.font.size, r.font.bold, r.font.color.rgb, r.font.name = Pt(size), bold, color, "Segoe UI"
        p.space_after = Pt(8)
    return tb


n = [0]


def slide(title, sub=None):
    sl = prs.slides.add_slide(blank)
    rect(sl, 0, 0, W, H, WHITE)
    rect(sl, 0, 0, Inches(0.18), H, BLUE)
    text(sl, Inches(0.6), Inches(0.35), Inches(12), Inches(0.8), title, 30, NAVY, True)
    if sub:
        text(sl, Inches(0.6), Inches(1.05), Inches(12), Inches(0.5), sub, 15, GRAY)
    n[0] += 1
    text(sl, Inches(11.9), Inches(7.0), Inches(1.2), Inches(0.4), f"ORBIT · {n[0]}", 10, GRAY, align=PP_ALIGN.RIGHT)
    return sl


def picture(sl, path, x, y, maxw, maxh):
    w, h = Image.open(path).size
    r = min(maxw / w, maxh / h)
    pw, ph = int(w * r), int(h * r)
    sl.shapes.add_picture(str(path), x + (maxw - pw) // 2, y, pw, ph)


def bullets(sl, items, x=Inches(0.7), y=Inches(1.7), w=Inches(6), size=19):
    text(sl, x, y, w, Inches(5.3), "\n".join(f"•  {i}" for i in items), size, NAVY)


# 1 title
sl = prs.slides.add_slide(blank)
rect(sl, 0, 0, W, H, NAVY)
text(sl, Inches(0.8), Inches(1.4), Inches(11), Inches(1.2), "ORBIT", 66, WHITE, True)
text(sl, Inches(0.8), Inches(2.6), Inches(11.5), Inches(1.2), "Outlook Integrated Smart AI Project Management Dashboard", 30, RGBColor(0xC4, 0xCE, 0xE3), True)
text(sl, Inches(0.8), Inches(3.6), Inches(11.5), Inches(0.6), "Final Year Project · Industry problem from SUPARCO (Project No. 26)", 18, RGBColor(0x8F, 0xA0, 0xC4))
text(sl, Inches(0.8), Inches(5.2), Inches(11.5), Inches(1.4), "Hashir Junaid · [Member 2] · [Member 3]\nSupervisor: [Name] · Sir Syed University of Engineering & Technology", 16, WHITE)
n[0] += 1

sl = slide("The problem", "A project manager's mailbox is full of obligations that Outlook does not understand")
bullets(sl, ["Meeting notices with date, venue and agenda buried in text",
             "Deadlines like “not later than 25/11/2026 COB”",
             "Requests for inputs sent to 4–8 departments: who replied?",
             "Minutes of meeting that never arrive",
             "Follow-up depends on memory and manual spreadsheets"], w=Inches(7))
picture(sl, D / "timeline.png", Inches(7.6), Inches(2.4), Inches(5.4), Inches(3))

sl = slide("Objectives & KPIs from the brief")
bullets(sl, ["Stand-alone software with a centralised dashboard for archiving  ✔  ORBIT.exe + dashboard",
             "Automatic e-mail detection from Outlook 2016  ✔  COM connector (Inbox + Sent Items)",
             "Data logging in MS Excel  ✔  7-sheet workbook, always in step",
             "Custom settings for input tracking, reminders & alerts  ✔  full Settings module",
             "AI extraction: subject, date, time, participants, agenda, deadlines, inputs, actions",
             "Automatic alerts before deadlines; follow-ups for MoM, reports, presentations, pending inputs"], w=Inches(12), size=20)

sl = slide("Solution: the full circle", "From e-mail to closure, automatically")
picture(sl, D / "dataflow.png", Inches(0.6), Inches(1.6), Inches(12.1), Inches(5.4))

sl = slide("System architecture")
picture(sl, D / "architecture.png", Inches(0.8), Inches(1.2), Inches(11.8), Inches(6))

sl = slide("AI that explains itself", "Offline rules NLP by default · optional Claude · uncertain → human review")
picture(sl, S / "04-ai-extraction.png", Inches(0.6), Inches(1.6), Inches(8.2), Inches(5.6))
bullets(sl, ["15+ date/time formats incl. day-first, 1030 hrs, COB, within 3 working days",
             "Agenda, venue, participants, departments",
             "Evidence highlighted in the e-mail",
             "Confidence score → review queue",
             "No e-mail leaves the office"], x=Inches(9), y=Inches(1.8), w=Inches(4), size=16)

sl = slide("Dashboard")
picture(sl, S / "02-dashboard.png", Inches(0.6), Inches(1.2), Inches(12.1), Inches(6))

sl = slide("Meetings & minutes of meeting")
picture(sl, S / "07-meeting-mom.png", Inches(0.6), Inches(1.2), Inches(12.1), Inches(6))

sl = slide("Department input tracker")
picture(sl, S / "09-input-tracker.png", Inches(0.6), Inches(1.2), Inches(12.1), Inches(6))

sl = slide("Reminders, follow-ups & escalation")
picture(sl, D / "sequence.png", Inches(0.6), Inches(1.3), Inches(7.6), Inches(5.6))
bullets(sl, ["Before: 2 days · 1 day · 2 hours (editable)",
             "After: chase every 24 h, max 3, director copied",
             "MoM asked after a grace period",
             "Draft for approval or automatic sending",
             "Never sent twice, no burst after downtime"], x=Inches(8.4), y=Inches(1.8), w=Inches(4.6), size=16)

sl = slide("Excel log & reports")
picture(sl, S / "13-reports.png", Inches(0.6), Inches(1.2), Inches(7.8), Inches(5.8))
bullets(sl, ["Summary, Meetings, Deadlines & Actions, Input Tracking, Alerts, Sent Follow-ups, E-mail Log",
             "Rebuilt after every change",
             "Waits if the file is open in Excel",
             "On-time rate, time to MoM, department responsiveness"], x=Inches(8.6), y=Inches(1.8), w=Inches(4.4), size=16)

sl = slide("Settings (KPI 3)")
picture(sl, S / "15-settings-reminders.png", Inches(0.6), Inches(1.2), Inches(12.1), Inches(6))

sl = slide("Security & reliability")
bullets(sl, ["Admin / Manager / Viewer roles checked on the server",
             "bcrypt passwords, signed HttpOnly session, CSRF protection, login lock-out",
             "Activity log of every important action",
             "Outlook: attaches only to an open Outlook; every call time-limited",
             "One bad e-mail never stops a sync; duplicates impossible",
             "Runs offline; secrets never shown back"], w=Inches(12), size=20)

sl = slide("Testing", "78 automated tests + 35 end-to-end browser checks, all passing")
bullets(sl, ["Dates & extraction: 37 tests", "Pipeline & reminders with simulated time: 14",
             "API, roles & security: 17", "Outlook COM & Excel: 10",
             "Browser: viewer limits, review, MoM loop, inputs loop, outbox, settings, phone"], w=Inches(6.5), size=18)
picture(sl, D / "erd.png", Inches(7.3), Inches(1.7), Inches(5.7), Inches(5))

sl = slide("Deliverables")
bullets(sl, ["ORBIT.exe: Windows desktop app (tray, start with Windows)",
             "Live web demo with sample e-mails",
             "Source code on GitHub with build scripts and tests",
             "FYP report (Word + PDF) with diagrams and test results",
             "Project website on GitHub Pages"], w=Inches(12), size=22)

sl = slide("Conclusion & future work")
bullets(sl, ["All three KPIs of the SUPARCO brief met, plus loop closing and explainable AI",
             "Next: evaluate on real anonymised SUPARCO mail",
             "On-premise language model for free wording",
             "Write meetings to the Outlook calendar; read MoM PDFs for decisions",
             "PMO-wide multi-user server"], w=Inches(12), size=22)

sl = prs.slides.add_slide(blank)
rect(sl, 0, 0, W, H, NAVY)
text(sl, Inches(0.8), Inches(2.6), Inches(11.7), Inches(1.4), "Thank you", 60, WHITE, True, PP_ALIGN.CENTER)
text(sl, Inches(0.8), Inches(4.0), Inches(11.7), Inches(1), "Questions & live demo", 24, RGBColor(0xC4, 0xCE, 0xE3), align=PP_ALIGN.CENTER)

out = ROOT / "docs" / "ORBIT_FYP_Presentation.pptx"
prs.save(out)
print("saved", out, len(prs.slides), "slides")
