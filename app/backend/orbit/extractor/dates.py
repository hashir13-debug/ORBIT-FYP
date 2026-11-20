"""Date and time finder for office e-mail text.

Handles the formats seen in government/office correspondence in Pakistan:
  20 Nov 2026 · 20th November, 2026 · November 20, 2026 · 20/11/2026 (day first)
  2026-11-20 · Monday, 23 Nov · tomorrow · day after tomorrow · next Friday
  within 3 working days · end of the week · 10:30 AM · 1030 hrs · 3 pm · noon · COB
  ranges such as "10:00 - 11:30 am" or "from 1400 to 1530 hrs".

Every hit keeps its character span so the UI can highlight the exact words
the engine used (explainable AI)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

MONTHS = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3, "apr": 4, "april": 4,
    "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7, "aug": 8, "august": 8, "sep": 9, "sept": 9,
    "september": 9, "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}
WEEKDAYS = {
    "monday": 0, "mon": 0, "tuesday": 1, "tue": 1, "tues": 1, "wednesday": 2, "wed": 2,
    "thursday": 3, "thu": 3, "thur": 3, "thurs": 3, "friday": 4, "fri": 4,
    "saturday": 5, "sat": 5, "sunday": 6, "sun": 6,
}

_M = r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?"
_D = r"(\d{1,2})(?:st|nd|rd|th)?"
_WD = r"(monday|tuesday|wednesday|thursday|friday|saturday|sunday|mon|tues?|wed|thu(?:rs?)?|fri|sat|sun)"

P_ISO = re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b")
P_NUM = re.compile(r"\b(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4}|\d{2})\b")
P_DMY = re.compile(rf"\b{_D}[\s\-]*(?:of\s+)?{_M}(?![a-z])(?:[\s,\-]*(\d{{4}}))?", re.I)
P_MDY = re.compile(rf"\b{_M}[\s\-]*{_D}\b(?:,?\s*(\d{{4}}))?", re.I)
P_REL = re.compile(
    r"\b(day after tomorrow|tomorrow|today|tonight|"
    rf"(?:(this|next|coming|upcoming)\s+)?{_WD}\b|"
    r"(?:within|in)\s+(\d{1,2}|one|two|three|four|five|six|seven|ten)\s+(working\s+|business\s+)?days?|"
    r"next\s+week|end\s+of\s+(?:the\s+)?(?:week|month)|eow|eom)",
    re.I,
)

P_T_HM = re.compile(r"\b(\d{1,2})[:.](\d{2})(?!\d)\s*(a\.?\s?m\b\.?|p\.?\s?m\b\.?|hrs\b|hours\b|hr\b|h\b)?", re.I)
P_T_H = re.compile(r"\b(\d{1,2})\s*(a\.?\s?m\b\.?|p\.?\s?m\b\.?)", re.I)
P_T_MIL = re.compile(r"\b([01]\d|2[0-3])([0-5]\d)\s*(?:hrs|hours|hr|h)\b", re.I)
P_T_MILRANGE = re.compile(
    r"\b([01]\d|2[0-3])([0-5]\d)\s*(?:hrs|hours|hr|h)?\s*(?:-|–|—|to|till|until)\s*([01]\d|2[0-3])([0-5]\d)\s*(?:hrs|hours|hr|h)\b", re.I)
P_T_WORD = re.compile(r"\b(noon|midday|midnight|c\.?o\.?b\.?|close of business|e\.?o\.?d\.?|end of (?:the )?day)\b", re.I)
P_RANGE_SEP = re.compile(r"^\s*(?:-|–|—|to|till|until)\s*$", re.I)

_NUM_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "ten": 10}


@dataclass
class DateHit:
    start: int
    end: int
    value: date
    text: str
    explicit: bool = True  # an actual calendar date vs relative word


@dataclass
class TimeHit:
    start: int
    end: int
    value: time
    text: str
    end_value: time | None = None
    word: bool = False  # COB / noon


@dataclass
class DateTimeHit:
    start: int
    end: int
    value: datetime
    has_time: bool
    text: str
    end_value: datetime | None = None
    explicit: bool = True
    time_span: tuple[int, int] | None = None
    spans: list[tuple[int, int]] = field(default_factory=list)


def _year_for(month: int, day: int, ref: date) -> int:
    y = ref.year
    try:
        cand = date(y, month, day)
    except ValueError:
        return y
    if cand < ref - timedelta(days=60):
        return y + 1
    return y


def _safe_date(y: int, m: int, d: int) -> date | None:
    try:
        return date(y, m, d)
    except ValueError:
        return None


def _add_working_days(d: date, n: int) -> date:
    while n > 0:
        d += timedelta(days=1)
        if d.weekday() < 5:
            n -= 1
    return d


def find_dates(text: str, ref: datetime) -> list[DateHit]:
    today = ref.date()
    hits: list[DateHit] = []

    for m in P_ISO.finditer(text):
        d = _safe_date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        if d:
            hits.append(DateHit(m.start(), m.end(), d, m.group(0)))

    for m in P_NUM.finditer(text):
        a, b, y = int(m.group(1)), int(m.group(2)), m.group(3)
        year = int(y) + (2000 if len(y) == 2 else 0)
        day, month = a, b  # Pakistan writes day first
        if month > 12 and day <= 12:
            day, month = b, a
        d = _safe_date(year, month, day)
        if d:
            hits.append(DateHit(m.start(), m.end(), d, m.group(0)))

    for m in P_DMY.finditer(text):
        day = int(m.group(1))
        month = MONTHS[m.group(2).lower().rstrip(".")]
        year = int(m.group(3)) if m.group(3) else _year_for(month, day, today)
        d = _safe_date(year, month, day)
        if d:
            hits.append(DateHit(m.start(), m.end(), d, m.group(0).rstrip(" ,-")))

    for m in P_MDY.finditer(text):
        month = MONTHS[m.group(1).lower().rstrip(".")]
        day = int(m.group(2))
        if m.group(1).lower() == "may" and not m.group(3):
            # "may 5 members ..." is usually the verb; require a year or Capital M
            if not text[m.start()].isupper():
                continue
        year = int(m.group(3)) if m.group(3) else _year_for(month, day, today)
        d = _safe_date(year, month, day)
        if d:
            hits.append(DateHit(m.start(), m.end(), d, m.group(0)))

    explicit = _dedupe(hits)

    rel: list[DateHit] = []
    for m in P_REL.finditer(text):
        word = m.group(0).lower()
        d: date | None = None
        if word == "today" or word == "tonight":
            d = today
        elif word == "tomorrow":
            d = today + timedelta(days=1)
        elif word == "day after tomorrow":
            d = today + timedelta(days=2)
        elif m.group(3):  # weekday
            target = WEEKDAYS[m.group(3).lower()]
            mod = (m.group(2) or "").lower()
            ahead = (target - today.weekday()) % 7
            if mod == "this":
                pass  # 0 = today
            elif ahead == 0:
                ahead = 7
            if mod == "next" and today.weekday() < target and ahead < 7:
                ahead += 7  # "next Friday" said on Monday = Friday of next week
            d = today + timedelta(days=ahead)
            # a weekday written right before an explicit date belongs to it
            if any(0 <= h.start - m.end() <= 3 for h in explicit):
                continue
        elif m.group(4):
            n = m.group(4).lower()
            n = int(n) if n.isdigit() else _NUM_WORDS[n]
            d = _add_working_days(today, n) if m.group(5) else today + timedelta(days=n)
        elif word.startswith("next week"):
            d = today + timedelta(days=7 - today.weekday())  # Monday next week
        elif "week" in word or word == "eow":
            d = today + timedelta(days=(4 - today.weekday()) % 7)  # Friday
        elif "month" in word or word == "eom":
            nxt = (today.replace(day=28) + timedelta(days=4)).replace(day=1)
            d = nxt - timedelta(days=1)
        if d:
            rel.append(DateHit(m.start(), m.end(), d, m.group(0), explicit=False))

    return _dedupe(explicit + rel)


def _dedupe(hits: list[DateHit]) -> list[DateHit]:
    hits = sorted(hits, key=lambda h: (h.start, -(h.end - h.start)))
    out: list[DateHit] = []
    for h in hits:
        if out and h.start < out[-1].end:
            prev = out[-1]
            if (h.end - h.start) > (prev.end - prev.start):
                out[-1] = h
            continue
        out.append(h)
    return out


def _meridiem(hour: int, mer: str | None) -> int | None:
    if not mer:
        return hour
    mer = mer.lower().replace(".", "").replace(" ", "")
    if mer.startswith("p"):
        if hour > 12:
            return None
        return hour if hour == 12 else hour + 12
    if mer.startswith("a"):
        if hour > 12:
            return None
        return 0 if hour == 12 else hour
    return hour


def find_times(text: str, work_end: time = time(17, 0), date_spans: list[tuple[int, int]] | None = None) -> list[TimeHit]:
    date_spans = date_spans or []

    def in_date(a: int, b: int) -> bool:
        return any(a < e and b > s for s, e in date_spans)

    raw: list[TimeHit] = []
    for m in P_T_MILRANGE.finditer(text):
        raw.append(TimeHit(m.start(), m.end(), time(int(m.group(1)), int(m.group(2))), m.group(0),
                           end_value=time(int(m.group(3)), int(m.group(4)))))
    for m in P_T_MIL.finditer(text):
        raw.append(TimeHit(m.start(), m.end(), time(int(m.group(1)), int(m.group(2))), m.group(0)))
    for m in P_T_HM.finditer(text):
        if in_date(m.start(), m.end()):
            continue
        h, mi, mer = int(m.group(1)), int(m.group(2)), m.group(3)
        if mi > 59:
            continue
        unit = (mer or "").lower()
        if unit and unit[0] in "h":
            mer = None
        elif not mer:
            # "10.30" with no unit could be a number; only accept ":" form bare
            if text[m.start(1) + len(m.group(1))] == "." :
                continue
        hh = _meridiem(h, mer)
        if hh is None or hh > 23:
            continue
        if not mer and 1 <= hh <= 7 and not unit:
            hh += 12  # office hours: "at 3:00" means 15:00
        raw.append(TimeHit(m.start(), m.end(), time(hh, mi), m.group(0).strip()))
    for m in P_T_H.finditer(text):
        if in_date(m.start(), m.end()):
            continue
        hh = _meridiem(int(m.group(1)), m.group(2))
        if hh is None:
            continue
        raw.append(TimeHit(m.start(), m.end(), time(hh, 0), m.group(0).strip()))
    for m in P_T_WORD.finditer(text):
        w = m.group(0).lower()
        if w in ("noon", "midday"):
            t = time(12, 0)
        elif w == "midnight":
            t = time(0, 0)
        else:
            t = work_end
        raw.append(TimeHit(m.start(), m.end(), t, m.group(0), word=True))

    raw.sort(key=lambda h: (h.start, -(h.end - h.start)))
    hits: list[TimeHit] = []
    for h in raw:
        if hits and h.start < hits[-1].end:
            continue
        hits.append(h)

    # merge ranges: "10:00 - 11:30 am", "1400 to 1530 hrs"
    merged: list[TimeHit] = []
    i = 0
    while i < len(hits):
        h = hits[i]
        if i + 1 < len(hits) and not h.word:
            nxt = hits[i + 1]
            between = text[h.end:nxt.start]
            if P_RANGE_SEP.match(between) and not nxt.word:
                start_t = h.value
                # "10:00 - 11:30 am": carry the meridiem back
                if "m" not in h.text.lower() and re.search(r"[ap]\.?\s?m", nxt.text, re.I):
                    if re.search(r"p\.?\s?m", nxt.text, re.I) and start_t.hour < 12 and start_t.hour + 12 <= nxt.value.hour:
                        start_t = time(start_t.hour + 12, start_t.minute)
                    elif start_t.hour >= 12 and re.search(r"a\.?\s?m", nxt.text, re.I):
                        start_t = time(start_t.hour - 12, start_t.minute)
                merged.append(TimeHit(h.start, nxt.end, start_t, text[h.start:nxt.end], end_value=nxt.value))
                i += 2
                continue
        merged.append(h)
        i += 1
    return merged


def find_datetimes(text: str, ref: datetime, default_time: time = time(17, 0),
                   work_end: time = time(17, 0)) -> list[DateTimeHit]:
    """Dates with the nearest time attached (same line, or a 'Time:' line right
    after a 'Date:' line)."""
    dates = find_dates(text, ref)
    times = find_times(text, work_end, [(d.start, d.end) for d in dates])
    used: set[int] = set()
    out: list[DateTimeHit] = []
    line_starts = [0] + [m.end() for m in re.finditer(r"\n", text)]

    def line_of(pos: int) -> int:
        lo = 0
        for i, s in enumerate(line_starts):
            if s <= pos:
                lo = i
        return lo

    for d in dates:
        best, best_dist = None, 10**9
        dl = line_of(d.start)
        for ti, t in enumerate(times):
            if ti in used:
                continue
            tl = line_of(t.start)
            if tl == dl:
                dist = min(abs(t.start - d.end), abs(d.start - t.end))
                # don't jump over another date on the same line
                if any(o is not d and min(t.start, d.start) < o.start < max(t.start, d.start) for o in dates):
                    continue
                if dist > 80:
                    continue
            elif tl == dl + 1 and re.match(r"\s*time\b", text[line_starts[tl]:], re.I):
                dist = 200
            else:
                continue
            if dist < best_dist:
                best, best_dist = ti, dist
        if best is not None:
            used.add(best)
            t = times[best]
            start = datetime.combine(d.value, t.value)
            end = datetime.combine(d.value, t.end_value) if t.end_value else None
            out.append(DateTimeHit(d.start, d.end, start, True, d.text, end, d.explicit,
                                   (t.start, t.end), [(d.start, d.end), (t.start, t.end)]))
        else:
            out.append(DateTimeHit(d.start, d.end, datetime.combine(d.value, default_time), False, d.text,
                                   None, d.explicit, None, [(d.start, d.end)]))
    return out


def parse_one(text: str, ref: datetime, default_time: time = time(17, 0)) -> DateTimeHit | None:
    hits = find_datetimes(text, ref, default_time)
    return hits[0] if hits else None
