from datetime import datetime

import pytest

from orbit.extractor.dates import find_datetimes

REF = datetime(2026, 11, 20, 17, 0)  # a Friday


@pytest.mark.parametrize("text,expected,has_time", [
    ("on 23 November 2026 at 10:30 AM", datetime(2026, 11, 23, 10, 30), True),
    ("Monday, 23rd Nov, 2026 at 1030 hrs", datetime(2026, 11, 23, 10, 30), True),
    ("by 27/11/2026", datetime(2026, 11, 27, 17, 0), False),             # day-first
    ("by 11/27/2026", datetime(2026, 11, 27, 17, 0), False),             # US order detected
    ("not later than December 2, 2026", datetime(2026, 12, 2, 17, 0), False),
    ("on 2026-12-01 at 14:00", datetime(2026, 12, 1, 14, 0), True),
    ("tomorrow at 3 pm", datetime(2026, 11, 21, 15, 0), True),
    ("day after tomorrow", datetime(2026, 11, 22, 17, 0), False),
    ("next Monday", datetime(2026, 11, 23, 17, 0), False),
    ("this Friday COB", datetime(2026, 11, 20, 17, 0), True),
    ("within 3 working days", datetime(2026, 11, 25, 17, 0), False),     # skips the weekend
    ("in 2 days at noon", datetime(2026, 11, 22, 12, 0), True),
    ("on 5 Jan", datetime(2027, 1, 5, 17, 0), False),                    # rolls to next year
    ("at 3:00 on Wednesday", datetime(2026, 11, 25, 15, 0), True),       # office hours -> PM
])
def test_formats(text, expected, has_time):
    hits = find_datetimes(text, REF)
    assert hits, text
    assert hits[0].value == expected
    assert hits[0].has_time is has_time


def test_time_range():
    h = find_datetimes("held on 25 Nov 2026 from 10:00 - 11:30 am", REF)[0]
    assert h.value == datetime(2026, 11, 25, 10, 0)
    assert h.end_value == datetime(2026, 11, 25, 11, 30)


def test_military_range():
    h = find_datetimes("on 25 Nov 2026 from 1400 to 1530 hrs", REF)[0]
    assert (h.value.hour, h.end_value.hour, h.end_value.minute) == (14, 15, 30)


def test_date_and_time_on_separate_lines():
    h = find_datetimes("Date: 24th Nov, 2026\nTime: 1030 hrs", REF)[0]
    assert h.value == datetime(2026, 11, 24, 10, 30)


def test_no_false_dates():
    assert find_datetimes("You may 2 members send; version 2.5 released", REF) == []


def test_invalid_date_is_skipped():
    assert find_datetimes("on 31/02/2026", REF) == []
