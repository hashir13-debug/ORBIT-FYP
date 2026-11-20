"""Fictional sample mailbox for the demo / viva. All names, addresses and the
agency.example domain are made up. Times are relative to "now" so the demo
always looks current: some meetings are upcoming, some just happened and are
waiting for MoM, some deadlines are overdue."""
from __future__ import annotations

from datetime import datetime, timedelta

D = "agency.example"

DEPARTMENTS = [
    {"name": "Engineering", "code": "ENG", "head": "Engr. Asad Mehmood", "email": f"eng.head@{D}", "aliases": ["Engineering Division"]},
    {"name": "Finance", "code": "FIN", "head": "Mr. Kamran Ali", "email": f"finance@{D}", "aliases": ["Accounts"]},
    {"name": "Procurement", "code": "PROC", "head": "Ms. Sana Iqbal", "email": f"procurement@{D}", "aliases": ["Purchase"]},
    {"name": "Information Technology", "code": "IT", "head": "Mr. Bilal Ahmed", "email": f"it.support@{D}", "aliases": ["IT Department", "IT Section"]},
    {"name": "Human Resources", "code": "HR", "head": "Ms. Ayesha Khan", "email": f"hr@{D}", "aliases": ["HR Department"]},
    {"name": "Quality Assurance", "code": "QA", "head": "Dr. Farah Naz", "email": f"qa@{D}", "aliases": []},
    {"name": "Planning & Development", "code": "P&D", "head": "Mr. Usman Tariq", "email": f"pnd@{D}", "aliases": ["Planning Division"]},
    {"name": "Ground Station Operations", "code": "GSO", "head": "Engr. Hamza Rauf", "email": f"gso@{D}", "aliases": ["Ground Station"]},
]

PM = {"name": "Project Manager", "email": f"pm@{D}"}
DIRECTOR = {"name": "Director PMO", "email": f"director.pmo@{D}"}


def _p(name: str, email: str) -> dict:
    return {"name": name, "email": email}


def _fmt(dt: datetime) -> str:
    return dt.strftime("%A, %d %B %Y").replace(" 0", " ")


def _t(dt: datetime) -> str:
    return dt.strftime("%I:%M %p").lstrip("0")


def _day(base: datetime, days: int, hour: int = 10, minute: int = 0) -> datetime:
    d = (base + timedelta(days=days)).replace(hour=hour, minute=minute, second=0, microsecond=0)
    # keep demo meetings on working days
    while d.weekday() >= 5:
        d += timedelta(days=1 if days >= 0 else -1)
    return d


def emails(now: datetime) -> list[dict]:
    """Returned oldest first so replies arrive after the mail they answer."""
    eng, fin, proc, it, hr, qa, pnd, gso = (_p(d["head"], d["email"]) for d in DEPARTMENTS)
    out: list[dict] = []

    def add(mid, rec, sender, to, subject, body, cc=None, att=None, reply_to="", direction=None, conv="", **extra):
        out.append({
            "message_id": f"<demo-{mid}@{D}>", "received_at": rec, "sender_name": sender["name"],
            "sender_email": sender["email"], "to": to, "cc": cc or [], "subject": subject, "body": body,
            "attachments": att or [], "in_reply_to": f"<demo-{reply_to}@{D}>" if reply_to else "",
            "conversation_id": conv or mid.split("-")[0], "folder": "Sent Items" if direction == "out" else "Inbox",
            **extra,
        })

    # 1. Meeting held 6 days ago -> MoM received (closed loop)
    m1 = _day(now, -6, 11, 0)
    add("m1", m1 - timedelta(days=3), DIRECTOR, [PM, eng, qa], "Meeting Notice: Design Review of Payload Thermal Control",
        f"""Dear All,

A design review meeting on the Payload Thermal Control subsystem will be held as per following details:

Date: {_fmt(m1)}
Time: {_t(m1)} - {_t(m1 + timedelta(hours=1, minutes=30))}
Venue: Committee Room 2, Main Building

Agenda:
1. Review of thermal analysis results
2. Heater sizing and power budget
3. Test plan for thermal vacuum chamber

Participants are requested to bring relevant documents.

Regards,
Director PMO""")
    add("m1-r", m1 + timedelta(days=1, hours=3), qa, [PM], "RE: Meeting Notice: Design Review of Payload Thermal Control",
        """Dear Sir,

Please find attached the Minutes of Meeting of the design review held yesterday for your record.

Regards,
Dr. Farah Naz
Quality Assurance""", att=["MoM_Design_Review_Thermal_Control.pdf"], reply_to="m1", conv="m1")

    # 2. Meeting held 2 days ago -> MoM still pending (follow-up due)
    m2 = _day(now, -2, 14, 30)
    add("m2", m2 - timedelta(days=4), pnd, [PM, fin, proc], "Invitation: Annual Development Plan Coordination Meeting",
        f"""Dear Colleagues,

You are invited to attend the coordination meeting for the Annual Development Plan 2027.
The meeting is scheduled on {_fmt(m2)} at {_t(m2)} in the Board Room.

The agenda is as under:
- Review of ongoing PSDP projects
- Cost revision requirements
- Timeline for submission of new PC-1s

Kindly ensure your participation.

Regards,
Usman Tariq
Planning & Development""")

    # 3. Upcoming quarterly review (3 days ahead) with labelled fields
    m3 = _day(now, 3, 10, 30)
    add("m3", now - timedelta(days=2, hours=4), DIRECTOR, [PM, eng, gso, it], "Quarterly Project Review Meeting — Ground Segment Upgrade",
        f"""Dear All,

The Quarterly Project Review Meeting of the Ground Segment Upgrade project will be held as per following details:

Date: {_fmt(m3)}
Time: {m3.strftime('%H%M')} hrs
Venue: Conference Room 1, Satellite Ground Station

Agenda:
1. Progress review against Q3 milestones
2. Antenna refurbishment status
3. Network security hardening of ground segment
4. Risks and mitigation

Participants:
- Engr. Asad Mehmood (Engineering)
- Engr. Hamza Rauf (Ground Station Operations)
- Mr. Bilal Ahmed (IT)

All divisions are requested to share their updated progress slides by {_fmt(m3 - timedelta(days=1))} COB.

Regards,
Director PMO""", cc=[DIRECTOR])

    # 4. Outgoing input request from the PM to four departments
    d4 = _day(now, 4, 17, 0)
    add("i1", now - timedelta(days=3), PM, [fin, proc, eng, it], "Inputs for Annual Development Plan 2027",
        f"""Dear Heads of Departments,

The PMO is compiling the Annual Development Plan 2027. All departments are requested to provide their inputs
(project-wise financial requirements, physical targets and procurement needs) in the attached template.

Kindly share your inputs not later than {_fmt(d4)}.

Regards,
Project Manager
PMO""", att=["ADP_2027_Input_Template.xlsx"], direction="out")
    add("i1-fin", now - timedelta(days=1, hours=5), fin, [PM], "RE: Inputs for Annual Development Plan 2027",
        """Dear Sir,

Please find attached our inputs for ADP 2027 as requested.

Regards,
Kamran Ali
Finance""", att=["Finance_Inputs_ADP2027.xlsx"], reply_to="i1", conv="i1")
    add("i1-it", now - timedelta(hours=20), it, [PM], "RE: Inputs for Annual Development Plan 2027",
        """Dear Sir,

Nil input from IT Section for ADP 2027. No new project is proposed this year.

Regards,
Bilal Ahmed""", reply_to="i1", conv="i1")

    # 5. Incoming document deadline (monthly progress report)
    d5 = _day(now, 2, 17, 0)
    add("d1", now - timedelta(days=1, hours=2), DIRECTOR, [PM], "Submission of Monthly Progress Report — November 2026",
        f"""Dear Project Manager,

You are requested to submit the Monthly Progress Report of all ongoing projects for November 2026.
The report should cover physical progress, financial utilisation and major issues.

Please submit the report by {_fmt(d5)} COB positively.

Regards,
Director PMO""")

    # 6. Overdue item (deadline passed 2 days ago, nothing received)
    d6 = _day(now, -2, 12, 0)
    add("d2", now - timedelta(days=6), _p("Internal Audit", f"audit@{D}"), [PM], "Reply to Audit Observations — FY 2025-26",
        f"""Dear Sir,

Reference the audit of FY 2025-26. Your office is requested to submit replies to the audit observations
(Para 4, 7 and 11) along with supporting documents.

The replies must reach this office not later than {d6.strftime('%d/%m/%Y')} by 12:00 noon.

Regards,
Internal Audit Wing""")

    # 7. Action items from a technical committee (several owners, several dates)
    a1 = _day(now, 5, 17, 0)
    a2 = _day(now, 8, 17, 0)
    add("a1", now - timedelta(hours=26), eng, [PM, proc, qa, it], "Action Items — Technical Committee on Launch Vehicle Interface",
        f"""Dear All,

Following action items were decided in the Technical Committee meeting:

1. Procurement Department is requested to finalize the vendor shortlist for interface adapters by {_fmt(a1)}.
2. Quality Assurance is requested to prepare the acceptance test procedure by {_fmt(a2)}.
3. IT Section shall arrange a secure file sharing space for the design team.

Kindly ensure timely completion.

Regards,
Engr. Asad Mehmood
Engineering""")

    # 8. Presentation request for a VIP visit
    v1 = _day(now, 6, 9, 0)
    add("p1", now - timedelta(hours=30), DIRECTOR, [PM], "Presentation for Visit of the Chairman",
        f"""Dear PM,

The Chairman is visiting the Ground Station on {_fmt(v1 + timedelta(days=1))}. Kindly prepare a 10-minute presentation on the status
of the Ground Segment Upgrade project and share it with this office by {_fmt(v1)} at {_t(v1)}.

Regards,
Director PMO""")

    # 9. Vendor meeting, then rescheduled
    m9 = _day(now, 1, 15, 0)
    m9b = _day(now, 4, 11, 0)
    add("m9", now - timedelta(days=4), proc, [PM, fin, eng], "Vendor Evaluation Meeting — Telemetry Receivers",
        f"""Dear Sir,

A vendor evaluation meeting for the procurement of telemetry receivers will be held on {_fmt(m9)} at {_t(m9)}
in the Procurement Conference Room.

Agenda: technical evaluation; financial bid opening; recommendation to the purchase committee.

Regards,
Sana Iqbal
Procurement""")
    add("m9-r", now - timedelta(hours=6), proc, [PM, fin, eng], "RE: Vendor Evaluation Meeting — Telemetry Receivers",
        f"""Dear All,

Due to unavoidable circumstances the meeting has been rescheduled to {_fmt(m9b)} at {_t(m9b)}.
Venue remains the same.

Regards,
Sana Iqbal""", reply_to="m9", conv="m9")

    # 10. A meeting that gets cancelled
    m10 = _day(now, 2, 12, 0)
    add("m10", now - timedelta(days=3, hours=1), hr, [PM], "HR Policy Briefing Session",
        f"""Dear All,

A briefing session on the revised leave and travel policy is scheduled for {_fmt(m10)} at {_t(m10)} in the Auditorium.

Regards,
HR Department""")
    add("m10-r", now - timedelta(hours=10), hr, [PM], "RE: HR Policy Briefing Session",
        """Dear All,

The briefing session stands cancelled. New date will be communicated later.

Regards,
HR Department""", reply_to="m10", conv="m10")

    # 11. Outlook meeting request (structured)
    m11 = _day(now, 1, 9, 30)
    add("m11", now - timedelta(hours=40), gso, [PM, eng], "Weekly Coordination Huddle — Ground Station",
        "Weekly coordination huddle to review satellite pass schedule, maintenance windows and open issues.\n\nJoin on Microsoft Teams.",
        meeting_item=True, meeting_start=m11, meeting_end=m11 + timedelta(minutes=30), meeting_location="Microsoft Teams",
        meeting_attendees=[PM, eng])

    # 12. Incoming input request with a short fuse
    d12 = _day(now, 1, 13, 0)
    add("i2", now - timedelta(hours=18), DIRECTOR, [PM], "Inputs Required — PSDP Proposal 2027-28",
        f"""Dear PM,

The Ministry has asked for inputs on the PSDP proposal 2027-28. Please provide the project-wise
justification and phasing of funds by {d12.strftime('%d %b %Y')}, {d12.strftime('%H%M')} hrs.

Regards,
Director PMO""")

    # 13. Plain information — must NOT become a meeting or a task
    add("n1", now - timedelta(hours=50), _p("IT Helpdesk", f"it.support@{D}"), [PM], "Scheduled Maintenance of Email Server",
        """Dear Users,

The email server will be unavailable on Saturday from 22:00 to 23:30 hrs due to scheduled maintenance.
No action is required on your part.

Regards,
IT Helpdesk""")

    # 14. Ambiguous mail -> lands in Review
    add("x1", now - timedelta(hours=8), _p("Mr. Imran Shah", f"imran.shah@{D}"), [PM], "Budget file",
        """Hi,

Can we sit together sometime next week to go through the budget file? Let me know what suits you.

Thanks
Imran""")

    # 15. Out of office auto-reply -> ignored
    add("o1", now - timedelta(hours=5), _p("Engr. Hamza Rauf", f"gso@{D}"), [PM], "Automatic reply: Inputs for Annual Development Plan 2027",
        "I am out of office till Monday with limited access to email.", reply_to="i1", conv="i1")

    # 16. Workshop invitation (online)
    m16 = _day(now, 9, 10, 0)
    add("m16", now - timedelta(hours=3), hr, [PM, eng, qa, it], "Workshop on Project Risk Management",
        f"""Dear Colleagues,

HR Department is organising a one-day workshop on Project Risk Management on {_fmt(m16)} from {_t(m16)} to {_t(m16 + timedelta(hours=6))}.
The workshop will be conducted online via Zoom.

Nominations may please be sent within 3 working days.

Regards,
Training Cell, HR""")

    out.sort(key=lambda e: e["received_at"])
    return out
