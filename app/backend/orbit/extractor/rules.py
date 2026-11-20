"""Offline, rule-based e-mail understanding engine.

Runs fully on the local machine (no data leaves the organisation), which
matters for a government space agency. Produces the same JSON shape as the
optional Claude engine so the rest of the system does not care which ran.

Pipeline:  normalise -> labelled fields -> dates/times -> sentence split
           -> category scoring -> meeting / obligations / input request
           -> departments & people -> reply signals -> confidence.
"""
from __future__ import annotations

import re
from datetime import datetime, time
from typing import Any

from .dates import DateTimeHit, find_datetimes

# ---------------------------------------------------------------- keywords
MEETING_KW = [
    r"meeting", r"invitation", r"invited?", r"convene[ds]?", r"session", r"conference", r"briefing",
    r"agenda", r"venue", r"will be held", r"(?:is|has been) scheduled", r"huddle", r"committee",
    r"board meeting", r"teams meeting", r"zoom", r"webex", r"conference room", r"committee room",
    r"chaired by", r"attend", r"participation", r"review meeting", r"workshop", r"seminar",
]
DEADLINE_KW = [
    r"deadline", r"\bdue\b(?! to)", r"submit", r"submission", r"not later than", r"no later than", r"\bnlt\b",
    r"latest by", r"by cob", r"positively by", r"on or before", r"urgent", r"timeline", r"at the earliest",
]
INPUT_KW = [
    r"inputs?", r"comments", r"feedback", r"your views", r"contributions?", r"provide (?:the )?information",
    r"share (?:the |your )?(?:information|details|data|status)", r"all departments", r"all divisions",
    r"all sections", r"respective (?:departments|divisions|sections)", r"consolidat", r"compil",
    r"(?:departmental|divisional) (?:input|status)",
]
DOC_TYPES = [
    ("MoM", r"minutes of (?:the )?meeting|\bmom\b|\bminutes\b"),
    ("Presentation", r"presentations?|slides|\bppt\b"),
    ("Report", r"reports?\b"),
    ("Brief", r"\bbrief\b|briefing note|working paper"),
    ("Plan", r"work ?plan|action plan|project plan"),
]
ACTION_RE = re.compile(
    r"(?:is|are) (?:hereby )?requested to|kindly|please (?:ensure|share|submit|provide|send|prepare|arrange|confirm|forward)|"
    r"action (?:required|item)|take necessary action|(?:is|are) directed to|(?:is|are) assigned|"
    r"responsible for|shall (?:submit|provide|prepare|share|ensure|arrange)|may (?:please|kindly)|"
    r"(?:is|are) required to|need(?:s)? to (?:submit|provide|prepare|share)",
    re.I,
)
DEADLINE_TRIGGER = re.compile(
    r"(?:\bby|\bbefore|not later than|no later than|\bnlt|latest by|deadline|due(?: date)?(?: on| by| is)?|"
    r"\btill|\buntil|positively by|on or before|submitted by|last date(?: is)?|cut-?off)"
    r"\s*[:\-–]?\s*(?:the\s+)?(?:c\.?o\.?b\.?\s+(?:on\s+)?)?(?:(?:mon|tues|wednes|thurs|fri|satur|sun)day,?\s+)?$",
    re.I,
)
MEETING_DATE_TRIGGER = re.compile(
    r"(?:held|scheduled|convened|fixed|planned|arranged)\s+(?:on|for)\s*(?:the\s+)?(?:\w+day,?\s+)?$|"
    r"meeting\s+(?:on|at)\s*(?:the\s+)?(?:\w+day,?\s+)?$|"
    r"(?:date|day)\s*[:\-–]\s*(?:\w+day,?\s+)?$",
    re.I,
)
CANCEL_RE = re.compile(r"\b(cancell?ed|stands cancell?ed|called off)\b", re.I)
POSTPONE_RE = re.compile(r"\b(postponed|re-?scheduled|deferred|preponed|shifted to|new date|revised (?:date|time|schedule))\b", re.I)
MOM_SIGNAL = re.compile(r"minutes of (?:the )?meeting|\bmom\b|\bminutes\b", re.I)
SUBMIT_SIGNAL = re.compile(
    r"please find (?:the )?(?:attached|enclosed)|attached (?:herewith|please find|is|are)|enclosed (?:herewith|please find)|"
    r"herewith|(?:has|have) been (?:submitted|shared|sent|uploaded|completed)|as requested|is attached|are attached|"
    r"submitted for|for your (?:perusal|record|kind perusal)",
    re.I,
)
INPUT_GIVEN_SIGNAL = re.compile(
    r"(?:our|the|departmental|divisional) (?:inputs?|comments|feedback|contribution)\s+(?:is|are|has been|have been|as|for|on)|"
    r"inputs? (?:of|from) (?:the )?\w+ (?:department|division|section)|nil (?:input|comments?|return)|no comments|"
    r"please find (?:our|the) (?:inputs?|comments|feedback)",
    re.I,
)
REPLY_PREFIX = re.compile(r"^\s*((?:re|fw|fwd|aw|wg|tr|rv)\s*(?:\[\d+\])?\s*:\s*)+", re.I)
TAG_RE = re.compile(r"\[ORBIT#([MTI])-(\d+)\]", re.I)
LABEL_RE = re.compile(
    r"^[ \t>*•\-]*(subject|date|day|time|timings?|venue|location|place|agenda|participants|attendees|"
    r"distribution|chair(?:ed by)?|chairperson|organi[sz]er|deadline|due date|last date)[ \t]*[:\-–][ \t]*(.*)$",
    re.I | re.M,
)
BULLET_RE = re.compile(r"^\s*(?:\(?\d{1,2}[.)]|\(?[a-hivx]{1,4}[.)]|[-•*▪➢o])\s+(.+)$", re.I)
VENUE_RE = re.compile(
    r"\b(?:in|at)\s+(?:the\s+)?((?:[A-Z][\w&'\-]*\s+){0,4}(?:Conference|Committee|Board|Meeting|Seminar|Video ?Conference|VC)\s+(?:Room|Hall)(?:[\s,#\-]*(?:No\.?\s*)?[\w\-]{1,6}\b)?(?:,\s*[A-Z][\w\- ]{2,40}(?:Building|Block|Complex|HQ|Headquarters))?)"
    r"|\b(Auditorium|Board Room|Microsoft Teams|MS Teams|Zoom|Webex|Google Meet)\b",
)
NOISE_ACTION = re.compile(
    r"ensure (?:your |their |his |her )?(?:participation|attendance|presence)|bring (?:the |all )?(?:relevant|necessary|required)|"
    r"be present|attend the (?:meeting|session)|make it convenient|confirm (?:your )?(?:participation|attendance)|"
    r"(?:kindly|please) (?:note|be informed)|(?:kindly|please) treat (?:this|it) as",
    re.I,
)
MEETING_WEAK = [r"sit together", r"catch up", r"\bdiscuss\b", r"get together", r"\bmeet\b", r"\bcall\b", r"what suits you"]
ONLINE_RE = re.compile(r"\b(teams|zoom|webex|google meet|online|virtual|video link)\b", re.I)
SALUTATION_RE = re.compile(r"^(dear|respected|hi|hello|assalam|aoa|good (?:morning|afternoon|evening))\b.*$", re.I)
SIGNOFF_RE = re.compile(r"^(regards|best regards|warm regards|thanks|thank you|sincerely|yours (?:truly|sincerely))\b", re.I)
EMAIL_RE = re.compile(r"[\w.+\-]+@[\w\-]+(?:\.[\w\-]+)+")
ABBR = ("mr.", "mrs.", "ms.", "dr.", "engr.", "no.", "i.e.", "e.g.", "etc.", "sr.", "jr.", "dept.", "st.", "vs.", "approx.")


def clean_subject(subject: str) -> str:
    s = REPLY_PREFIX.sub("", subject or "")
    s = TAG_RE.sub("", s)
    s = re.sub(r"^\s*(?:invitation|meeting (?:notice|invitation|request)|reminder|urgent|important|updated invitation|accepted|declined|tentative)\s*[:\-–]\s*", "", s, flags=re.I)
    return re.sub(r"\s+", " ", s).strip(" -–:")


def match_key(subject: str) -> str:
    s = clean_subject(subject).lower()
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    stop = {"the", "of", "for", "and", "a", "an", "on", "to", "in", "regarding", "reg", "re", "meeting", "minutes", "mom", "inputs", "input"}
    words = [w for w in s.split() if w not in stop]
    return " ".join(words)[:200]


def _count(patterns: list[str], text: str) -> int:
    return sum(len(re.findall(p, text, re.I)) for p in patterns)


def unwrap(text: str, keep_first: bool = True) -> str:
    """Join hard-wrapped lines of a paragraph (same length, so spans stay valid)."""
    lines = text.split("\n")
    chars = list(text)
    pos = 0
    for i, line in enumerate(lines[:-1]):
        pos += len(line)
        nxt = lines[i + 1]
        cur = line.rstrip()
        if i == 0 and keep_first:
            pos += 1
            continue
        if (cur and nxt.strip() and not SALUTATION_RE.match(nxt.strip()) and not BULLET_RE.match(nxt) and not LABEL_RE.match(nxt)
                and not BULLET_RE.match(line) and not SALUTATION_RE.match(cur.strip())
                and (cur[-1] not in ".:;!?" or nxt.lstrip()[:1].islower())
                and not SIGNOFF_RE.match(nxt.strip()) and len(cur) > 25):
            chars[pos] = " "
        pos += 1
    return "".join(chars)


def split_sentences(text: str) -> list[tuple[int, int, str]]:
    text = unwrap(text)
    out: list[tuple[int, int, str]] = []
    pos = 0
    for line in text.split("\n"):
        lstart = pos
        pos += len(line) + 1
        if not line.strip():
            continue
        start = 0
        i = 0
        while i < len(line):
            ch = line[i]
            if ch in ".?!" and (i + 1 == len(line) or line[i + 1] == " "):
                word = line[:i + 1].split(" ")[-1].lower()
                nxt = line[i + 2:i + 3]
                if word not in ABBR and not re.fullmatch(r"[a-z]\.", word) and (not nxt or nxt.isupper() or nxt.isdigit()):
                    seg = line[start:i + 1]
                    if seg.strip():
                        lead = len(seg) - len(seg.lstrip())
                        out.append((lstart + start + lead, lstart + i + 1, seg.strip()))
                    start = i + 1
            i += 1
        seg = line[start:]
        if seg.strip():
            lead = len(seg) - len(seg.lstrip())
            out.append((lstart + start + lead, lstart + len(line.rstrip()), seg.strip()))
    return out


def _parse_hhmm(v: str, fallback: time) -> time:
    try:
        h, m = v.split(":")
        return time(int(h), int(m))
    except Exception:
        return fallback


def _norm_dept_list(departments: list[dict]) -> list[tuple[dict, list[re.Pattern]]]:
    out = []
    for d in departments:
        pats = []
        if d.get("name"):
            pats.append(re.compile(r"\b" + re.escape(d["name"]) + r"\b", re.I))
            short = re.sub(r"\s+(department|division|section|directorate|wing)$", "", d["name"], flags=re.I)
            if short != d["name"] and len(short) > 3:
                pats.append(re.compile(r"\b" + re.escape(short) + r"\s+(?:department|division|section|directorate|wing|dept)\b", re.I))
        if d.get("code"):
            pats.append(re.compile(r"\b" + re.escape(d["code"]) + r"\b"))  # codes: exact case (IT vs "it")
        for a in d.get("aliases") or []:
            if a:
                flags = 0 if a.isupper() and len(a) <= 5 else re.I
                pats.append(re.compile(r"\b" + re.escape(a) + r"\b", flags))
        out.append((d, pats))
    return out


def analyse(email: dict[str, Any], *, ref: datetime, departments: list[dict], settings: dict[str, Any]) -> dict[str, Any]:
    subject = email.get("subject") or ""
    body = (email.get("body") or "").replace("\r\n", "\n").replace("\r", "\n")
    text = f"{subject}\n{body}"
    low = text.lower()
    body_offset = len(subject) + 1
    sender = (email.get("sender_email") or "").lower()
    my_email = (settings.get("my_email") or "").lower()
    direction = email.get("direction") or ("out" if sender and sender == my_email else "in")
    attachments = email.get("attachments") or []
    att_text = " ".join(attachments).lower()
    default_t = _parse_hhmm(settings.get("default_deadline_time", "17:00"), time(17, 0))
    work_end = _parse_hhmm(settings.get("work_end", "17:00"), time(17, 0))
    highlights: list[dict] = []

    def hl(a: int, b: int, label: str):
        if 0 <= a < b <= len(text):
            highlights.append({"start": a, "end": b, "label": label})

    is_reply = bool(REPLY_PREFIX.match(subject)) or bool(email.get("in_reply_to"))
    is_forward = bool(re.match(r"^\s*(fw|fwd)\s*:", subject, re.I))
    tag = TAG_RE.search(subject) or TAG_RE.search(body[:2000])

    # ------------------------------------------------ labelled fields
    labels: dict[str, tuple[str, int, int]] = {}
    for m in LABEL_RE.finditer(text):
        key = m.group(1).lower()
        key = {"day": "date", "timing": "time", "timings": "time", "location": "venue", "place": "venue",
               "attendees": "participants", "distribution": "participants", "chaired by": "chair",
               "chairperson": "chair", "organiser": "organizer", "due date": "deadline", "last date": "deadline"}.get(key, key)
        if key not in labels:
            labels[key] = (m.group(2).strip(), m.start(2), m.end(2))

    # ------------------------------------------------ dates (skip quoted history in replies)
    cut = len(text)
    q = re.search(r"\n(?:-{2,}\s*original message|from:\s.+\n(?:sent|date):|on .{5,80} wrote:)", text, re.I)
    if q:
        cut = q.start()
    analysis = text[:cut]
    hits = [h for h in find_datetimes(analysis, ref, default_t, work_end)]

    # ------------------------------------------------ scores
    subj_low = subject.lower()
    extra_m = settings.get("extra_meeting_keywords") or []
    extra_d = settings.get("extra_deadline_keywords") or []
    extra_i = settings.get("extra_input_keywords") or []
    scores = {
        "meeting": _count(MEETING_KW + [re.escape(k) for k in extra_m], analysis) + 2 * _count(MEETING_KW, subj_low),
        "deadline": _count(DEADLINE_KW + [re.escape(k) for k in extra_d], analysis) + 2 * _count(DEADLINE_KW, subj_low),
        "input_request": _count(INPUT_KW + [re.escape(k) for k in extra_i], analysis) + 2 * _count(INPUT_KW, subj_low),
        "document": sum(len(re.findall(p, analysis, re.I)) for _, p in DOC_TYPES),
        "action": len(ACTION_RE.findall(analysis)),
    }
    if email.get("meeting_item"):
        scores["meeting"] += 10

    # ------------------------------------------------ departments
    dept_pats = _norm_dept_list(departments)
    mentioned: list[str] = []
    for d, pats in dept_pats:
        for p in pats:
            for m in p.finditer(analysis):
                if d["name"] not in mentioned:
                    mentioned.append(d["name"])
                hl(m.start(), m.end(), "department")
    recipients = (email.get("to") or []) + (email.get("cc") or [])
    rec_emails = {(r.get("email") or "").lower() for r in recipients}
    dept_by_email = {(d.get("email") or "").lower(): d["name"] for d in departments if d.get("email")}
    recipient_depts = [dept_by_email[e] for e in rec_emails if e in dept_by_email]
    all_depts = bool(re.search(r"\ball (?:the )?(?:departments|divisions|sections|directorates|wings|heads)\b", analysis, re.I))

    # ------------------------------------------------ sentences & obligations
    sentences = split_sentences(analysis)
    obligations: list[dict] = []
    for s_start, s_end, s_text in sentences:
        if s_start < body_offset and s_end <= body_offset:
            continue  # subject line handled separately
        if SALUTATION_RE.match(s_text) or SIGNOFF_RE.match(s_text):
            continue
        s_hits = [h for h in hits if s_start <= h.start < s_end]
        due_hit = None
        cut_at = None
        for h in s_hits:
            before = analysis[max(s_start, h.start - 45):h.start]
            tm = DEADLINE_TRIGGER.search(before)
            if tm or h.text.lower().startswith(("within", "in ")):
                due_hit = h
                cut_at = (max(s_start, h.start - 45) + tm.start()) if tm else h.start
                break
        is_action = bool(ACTION_RE.search(s_text))
        doc_type = ""
        for name, pat in DOC_TYPES:
            if re.search(pat, s_text, re.I):
                doc_type = name
                break
        if not (due_hit or is_action):
            continue
        if s_text.rstrip().endswith(":") and not due_hit:
            continue  # a heading such as "Following action items were decided:"
        if not due_hit and NOISE_ACTION.search(s_text):
            continue  # "ensure your participation", "bring relevant documents"
        if re.search(r"\bno (?:further )?action is required\b|ensure (?:timely|strict) (?:completion|compliance)", s_text, re.I):
            continue
        owner = ""
        for d, pats in dept_pats:
            if any(p.search(s_text[:80]) for p in pats):
                owner = d["name"]
                break
        if not owner:
            pm = re.match(r"^(?:(?:mr|ms|mrs|dr|engr)\.?\s+)?([A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2})\s+(?:is|are|will|shall|to)\b", s_text)
            if pm and pm.group(1).lower() not in ("this", "the", "it", "you", "all", "please", "kindly", "we", "i"):
                owner = pm.group(1)
        lead = analysis[s_start:cut_at].strip() if cut_at and cut_at - s_start > 15 else s_text
        obligations.append({
            "lead": lead,
            "text": s_text[:400],
            "span": [s_start, s_end],
            "due": due_hit,
            "doc_type": doc_type if (doc_type and re.search(r"submi|share|send|prepar|provid|forward|circulat|issue|finali", s_text, re.I)) else "",
            "owner": owner,
            "is_action": is_action,
        })

    # An undated request followed closely by its dated sentence is one task:
    # "You are requested to submit replies ...  The replies must reach by 18/11."
    merged: list[dict] = []
    for o in obligations:
        prev = merged[-1] if merged else None
        if (prev is not None and prev["due"] is None and o["due"] is not None
                and o["span"][0] - prev["span"][1] < 220
                and (not prev["owner"] or not o["owner"] or prev["owner"] == o["owner"])
                and (not prev["doc_type"] or not o["doc_type"] or prev["doc_type"] == o["doc_type"])):
            merged[-1] = {**o, "text": prev["text"] + " " + o["text"], "lead": prev["text"],
                          "span": [prev["span"][0], o["span"][1]],
                          "doc_type": prev["doc_type"] or o["doc_type"], "owner": prev["owner"] or o["owner"]}
            continue
        merged.append(o)
    obligations = merged

    # labelled deadline line ("Deadline: 25 Nov 2026")
    if "deadline" in labels:
        v, a, b = labels["deadline"]
        dl = [h for h in hits if a <= h.start < b]
        if dl and not any(o["due"] is dl[0] for o in obligations):
            obligations.append({"text": f"Deadline: {v}", "span": [a, b], "due": dl[0], "doc_type": "", "owner": "", "is_action": True})

    # ------------------------------------------------ meeting
    meeting = None
    meeting_hit: DateTimeHit | None = None
    if "date" in labels:
        _, a, b = labels["date"]
        mh = [h for h in hits if a <= h.start < b]
        if mh:
            meeting_hit = mh[0]
            if not meeting_hit.has_time and "time" in labels:
                from .dates import find_times
                tv, ta, tb = labels["time"]
                th = find_times(tv, work_end)
                if th:
                    meeting_hit.value = datetime.combine(meeting_hit.value.date(), th[0].value)
                    if th[0].end_value:
                        meeting_hit.end_value = datetime.combine(meeting_hit.value.date(), th[0].end_value)
                    meeting_hit.has_time = True
                    meeting_hit.spans.append((ta + th[0].start, ta + th[0].end))
    if meeting_hit is None:
        for h in hits:
            before = analysis[max(0, h.start - 45):h.start]
            if MEETING_DATE_TRIGGER.search(before):
                meeting_hit = h
                break
    due_ids = {id(o["due"]) for o in obligations if o["due"] is not None}
    if meeting_hit is None and scores["meeting"] >= 2:
        for h in hits:
            if id(h) not in due_ids and h.has_time:
                meeting_hit = h
                break
        if meeting_hit is None:
            for h in hits:
                if id(h) not in due_ids:
                    meeting_hit = h
                    break
    if email.get("meeting_item") and email.get("meeting_start"):
        ms = email["meeting_start"]
        meeting_hit = DateTimeHit(0, 0, ms, True, "Outlook meeting request", email.get("meeting_end"), True, None, [])
    # obligations must not reuse the meeting time as a deadline
    if meeting_hit is not None:
        obligations = [o for o in obligations if o["due"] is not meeting_hit or o["due"] is None]

    status_change = None
    if CANCEL_RE.search(analysis[:600]):
        status_change = "cancelled"
    elif POSTPONE_RE.search(analysis[:600]):
        status_change = "postponed"

    is_meeting = (scores["meeting"] >= 2 and meeting_hit is not None) or bool(email.get("meeting_item"))
    if is_meeting:
        for sp in meeting_hit.spans:
            hl(sp[0], sp[1], "meeting time")
        venue = ""
        if "venue" in labels:
            venue = labels["venue"][0]
            hl(labels["venue"][1], labels["venue"][2], "venue")
        elif email.get("meeting_location"):
            venue = email["meeting_location"]
        else:
            vm = VENUE_RE.search(analysis)
            if vm:
                venue = (vm.group(1) or vm.group(2) or "").strip(" ,.")
                g = 1 if vm.group(1) else 2
                hl(vm.start(g), vm.end(g), "venue")
            elif ONLINE_RE.search(analysis):
                venue = "Online"
        agenda = _agenda(analysis, labels, hl)
        participants = _participants(analysis, labels, email, departments, hl)
        start = meeting_hit.value
        end = meeting_hit.end_value
        if not meeting_hit.has_time:
            start = start.replace(hour=10, minute=0)  # unknown time -> morning, flagged for review
        meeting = {
            "title": clean_subject(subject) or "Meeting",
            "start_at": start.isoformat(timespec="minutes"),
            "end_at": end.isoformat(timespec="minutes") if end else None,
            "time_known": meeting_hit.has_time,
            "venue": venue[:200],
            "organizer_name": email.get("sender_name") or "",
            "organizer_email": email.get("sender_email") or "",
            "participants": participants,
            "agenda": agenda,
            "chair": labels.get("chair", ("",))[0],
        }

    # ------------------------------------------------ input request
    input_request = None
    in_score = scores["input_request"]
    if in_score >= 2 or (in_score >= 1 and (all_depts or len(set(mentioned + recipient_depts)) >= 2)):
        due = next((o["due"] for o in obligations if o["due"] is not None), None)
        if recipient_depts and direction == "out":
            depts = list(dict.fromkeys(recipient_depts))  # the departments it was actually sent to
        elif all_depts:
            depts = [d["name"] for d in departments]
        else:
            depts = list(dict.fromkeys(recipient_depts + mentioned))
        input_request = {
            "title": clean_subject(subject) or "Input request",
            "direction": direction,
            "departments": depts,
            "due_at": due.value.isoformat(timespec="minutes") if due else None,
        }

    # ------------------------------------------------ tasks from obligations
    tasks: list[dict] = []
    seen: set = set()
    for o in obligations:
        due = o["due"]
        if due is not None:
            for sp in due.spans:
                hl(sp[0], sp[1], "deadline")
        hl(o["span"][0], o["span"][1], "action")
        kind = "document" if o["doc_type"] else ("deadline" if due else "action")
        key = (kind, o["doc_type"], due.value if due else o["text"][:60])
        if key in seen:
            continue
        seen.add(key)
        tasks.append({
            "kind": kind,
            "doc_type": o["doc_type"],
            "title": _task_title(o, subject),
            "details": o["text"],
            "owner": o["owner"],
            "due_at": due.value.isoformat(timespec="minutes") if due else None,
            "time_known": bool(due and due.has_time),
        })

    dated_docs = {t["doc_type"] for t in tasks if t["kind"] == "document" and t["due_at"]}
    tasks = [t for t in tasks if not (t["kind"] == "document" and not t["due_at"] and t["doc_type"] in dated_docs)]

    # ------------------------------------------------ reply / closure signals
    signals = {
        "is_reply": is_reply,
        "is_forward": is_forward,
        "tag": (tag.group(1).upper() + "-" + tag.group(2)) if tag else None,
        "mom": bool(MOM_SIGNAL.search(subject + " " + analysis[:800] + " " + att_text)) and (bool(attachments) or bool(SUBMIT_SIGNAL.search(analysis))),
        "submission": bool(SUBMIT_SIGNAL.search(analysis)) or bool(attachments and is_reply),
        "input_provided": bool(INPUT_GIVEN_SIGNAL.search(analysis)) or (is_reply and bool(re.search(r"\binputs?\b|\bcomments\b", analysis, re.I)) and bool(attachments or SUBMIT_SIGNAL.search(analysis))),
        "attachments": attachments,
    }

    # ------------------------------------------------ category & confidence
    cat = "info"
    if is_meeting:
        cat = "meeting"
    elif input_request and (input_request["due_at"] or in_score >= 3):
        cat = "input_request"
    elif any(t["kind"] == "document" for t in tasks):
        cat = "document"
    elif any(t["due_at"] for t in tasks):
        cat = "deadline"
    elif tasks:
        cat = "action"
    closing = signals["mom"] or signals["submission"] or signals["input_provided"]
    if is_reply and closing and not status_change:
        cat = "reply"
    if status_change and (is_reply or scores["meeting"]):
        cat = "update" if cat in ("info", "reply", "action") else cat

    scores["weak"] = _count(MEETING_WEAK, analysis)
    conf = _confidence(cat, meeting, tasks, input_request, scores, hits)
    title = clean_subject(subject)

    return {
        "engine": "rules",
        "category": cat,
        "confidence": round(conf, 2),
        "title": title,
        "direction": direction,
        "scores": scores,
        "meeting": meeting,
        "tasks": tasks,
        "input_request": input_request,
        "departments": list(dict.fromkeys(mentioned + recipient_depts)),
        "status_change": status_change,
        "signals": signals,
        "highlights": _merge_highlights(highlights),
        "body_offset": body_offset,
        "analysed_chars": cut,
    }


def _task_title(o: dict, subject: str) -> str:
    t = re.sub(r"\s+", " ", o.get("lead") or o["text"])
    t = re.sub(r"^\(?\d{1,2}[.)]\s*", "", t)
    t = re.sub(r"^(?:it is (?:hereby )?requested that|[\w&,.' ]{0,60}?\b(?:is|are) (?:hereby |kindly |also )?(?:requested|directed|required) to|"
               r"[\w&,.' ]{0,40}?\b(?:shall|will|may (?:please|kindly)|needs? to|must)\b)\s+", "", t, flags=re.I)
    t = re.sub(r"^(?:kindly|please)\s+", "", t, flags=re.I)
    if len(t.split()) < 3:  # stripping went too far ("Nominations may please be sent")
        t = re.sub(r"\s+", " ", o.get("lead") or o["text"])
        t = re.sub(r"\b(?:may )?(?:please|kindly)\s+", "", t, flags=re.I)
    t = re.sub(r"[\s,;:\-–]+(?:positively|latest|at the earliest)?$", "", t)
    t = re.sub(r"\s+", " ", t).strip(" .")
    if o["doc_type"]:
        base = clean_subject(subject)
        return f"{o['doc_type']}: {base}"[:200] if base else t[:200]
    if len(t) > 140:
        t = t[:137].rsplit(" ", 1)[0] + "…"
    return t[0].upper() + t[1:] if t else clean_subject(subject)


def _agenda(text: str, labels: dict, hl) -> list[str]:
    items: list[str] = []
    m = re.search(r"^.*\bagenda\b.*$", text, re.I | re.M)
    if not m:
        return items
    if "agenda" in labels and labels["agenda"][0] and len(labels["agenda"][0]) > 3 and not re.search(r"(?i)as under|as follows|following", labels["agenda"][0]):
        v, a, b = labels["agenda"]
        for part in re.split(r";|\s+\d[.)]\s+", v):
            part = part.strip(" .")
            if len(part) > 2:
                items.append(part)
        hl(a, b, "agenda")
    pos = m.end() + 1
    started = False
    for line in text[pos:].split("\n"):
        line_start = pos
        pos += len(line) + 1
        bm = BULLET_RE.match(line)
        if bm:
            item = bm.group(1).strip()
            if LABEL_RE.match(line) and not started:
                break
            items.append(item[:200])
            hl(line_start + line.find(item), line_start + line.find(item) + len(item), "agenda")
            started = True
        elif not line.strip():
            if started:
                break
        else:
            if started or LABEL_RE.match(line):
                break
            # one non-bullet line directly after "Agenda:" is allowed (e.g. "The agenda is as under:")
            if len(items) == 0 and len(line) < 120 and not started:
                continue
            break
        if len(items) >= 15:
            break
    return list(dict.fromkeys(items))


def _participants(text: str, labels: dict, email: dict, departments: list[dict], hl) -> list[dict]:
    people: list[dict] = []
    seen: set[str] = set()

    def nkey(name: str) -> str:
        n = re.sub(r"\(.*?\)|\b(?:mr|ms|mrs|dr|engr)\b\.?", "", name.lower())
        return re.sub(r"[^a-z]", "", n)

    def add(name: str, mail: str = ""):
        name = name.strip()
        mk, nk = mail.lower().strip(), nkey(name)
        if not (mk or nk) or (mk and mk in seen) or (nk and nk in seen):
            if mail:  # an earlier name-only entry now gets its address
                for p in people:
                    if nk and nkey(p["name"]) == nk and not p["email"]:
                        p["email"] = mail
                        seen.add(mk)
            return
        seen.update(k for k in (mk, nk) if k)
        people.append({"name": name[:120], "email": mail.strip()})

    if "participants" in labels:
        v, a, b = labels["participants"]
        if v and not re.search(r"(?i)as under|as follows|following", v):
            for part in re.split(r",|;|\band\b", v):
                if part.strip():
                    mm = EMAIL_RE.search(part)
                    add(EMAIL_RE.sub("", part).strip(" <>-,") or (mm.group(0) if mm else ""), mm.group(0) if mm else "")
            hl(a, b, "participants")
        else:
            pos = b + 1
            for line in text[pos:].split("\n"):
                bm = BULLET_RE.match(line)
                if not bm:
                    if line.strip():
                        break
                    if people:
                        break
                    pos += len(line) + 1
                    continue
                item = bm.group(1).strip()
                mm = EMAIL_RE.search(item)
                add(EMAIL_RE.sub("", item).replace("()", "").replace("<>", "").strip(" -,") or item, mm.group(0) if mm else "")
                hl(pos + line.find(item), pos + line.find(item) + len(item), "participants")
                pos += len(line) + 1
    for r in (email.get("to") or []) + (email.get("cc") or []):
        add(r.get("name") or r.get("email") or "", r.get("email") or "")
    for r in email.get("meeting_attendees") or []:
        add(r.get("name") or r.get("email") or "", r.get("email") or "")
    return people[:60]


def _confidence(cat: str, meeting, tasks, input_request, scores, hits) -> float:
    if cat == "meeting" and meeting:
        c = 0.45
        c += 0.2 if meeting["start_at"] else 0
        c += 0.15 if meeting["time_known"] else 0
        c += 0.08 if meeting["venue"] else 0
        c += 0.06 if meeting["agenda"] else 0
        c += 0.04 if meeting["participants"] else 0
        return min(c, 0.98)
    if cat == "input_request" and input_request:
        c = 0.45 + (0.25 if input_request["due_at"] else 0) + (0.2 if input_request["departments"] else 0)
        return min(c, 0.95)
    if cat in ("deadline", "document"):
        t = next((t for t in tasks if t["due_at"]), None)
        c = 0.5 + (0.3 if t else 0) + (0.1 if t and t["time_known"] else 0)
        return min(c, 0.95)
    if cat == "action":
        return 0.55
    if cat in ("reply", "update"):
        return 0.8
    # info: confident only when there were no signals at all
    weak = scores["meeting"] + scores["deadline"] + scores["input_request"] + scores["action"] + scores.get("weak", 0)
    if weak and hits:
        return 0.45  # talks about a time and a meeting/task but nothing firm: ask a human
    return 0.85 if weak == 0 else max(0.3, 0.7 - 0.08 * weak)


def _merge_highlights(hs: list[dict]) -> list[dict]:
    order = {"meeting time": 0, "deadline": 1, "venue": 2, "department": 3, "agenda": 4, "participants": 5, "action": 9}
    hs = sorted(hs, key=lambda h: (h["start"], order.get(h["label"], 8)))
    out: list[dict] = []
    for h in hs:
        if h["label"] == "action":
            continue  # action sentences are listed, not painted (too noisy)
        if out and h["start"] < out[-1]["end"]:
            continue
        out.append(h)
    return out
