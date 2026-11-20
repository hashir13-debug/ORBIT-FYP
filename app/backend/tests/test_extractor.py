from datetime import datetime

import pytest

from orbit import demo_data
from orbit.extractor.rules import analyse, clean_subject, match_key
from orbit.settings_store import DEFAULTS

NOW = datetime(2026, 11, 20, 17, 0)
MAIL = {e["message_id"].split("-", 1)[1].split("@")[0]: e for e in demo_data.emails(NOW)}


def run(e):
    return analyse(e, ref=e["received_at"], departments=demo_data.DEPARTMENTS, settings=DEFAULTS)


def test_labelled_meeting_notice():
    r = run(MAIL["m3"])
    assert r["category"] == "meeting"
    m = r["meeting"]
    assert m["time_known"] and m["start_at"].endswith("10:30")
    assert m["venue"].startswith("Conference Room 1")
    assert len(m["agenda"]) == 4 and m["agenda"][0] == "Progress review against Q3 milestones"
    names = [p["name"] for p in m["participants"]]
    assert sum("Asad Mehmood" in n for n in names) == 1  # de-duplicated against the To: list
    assert r["confidence"] >= 0.9


def test_meeting_in_free_text():
    m = run(MAIL["m2"])["meeting"]
    assert m["venue"] == "Board Room" and m["start_at"].endswith("14:30")
    assert m["agenda"] == ["Review of ongoing PSDP projects", "Cost revision requirements", "Timeline for submission of new PC-1s"]


def test_outlook_meeting_request_uses_appointment():
    r = run(MAIL["m11"])
    assert r["category"] == "meeting" and r["meeting"]["venue"] == "Microsoft Teams"
    assert r["meeting"]["end_at"] is not None


def test_deadline_is_merged_with_its_request_sentence():
    r = run(MAIL["d2"])
    assert len(r["tasks"]) == 1
    t = r["tasks"][0]
    assert t["title"].startswith("Submit replies to the audit observations")
    assert t["due_at"].endswith("12:00")


def test_action_items_get_owners_and_dates():
    tasks = run(MAIL["a1"])["tasks"]
    owners = {t["owner"]: t for t in tasks}
    assert owners["Procurement"]["due_at"] and owners["Quality Assurance"]["due_at"]
    assert owners["Information Technology"]["due_at"] is None
    assert owners["Procurement"]["title"] == "Finalize the vendor shortlist for interface adapters"
    assert not any("timely completion" in t["title"].lower() for t in tasks)


def test_document_request():
    t = run(MAIL["d1"])["tasks"]
    assert len(t) == 1 and t[0]["kind"] == "document" and t[0]["doc_type"] == "Report"


def test_outgoing_input_request_targets_recipients():
    r = run(MAIL["i1"])
    assert r["direction"] == "out" and r["category"] == "input_request"
    assert set(r["input_request"]["departments"]) == {"Finance", "Procurement", "Engineering", "Information Technology"}


def test_reply_signals():
    assert run(MAIL["m1-r"])["signals"]["mom"] is True
    fin = run(MAIL["i1-fin"])
    assert fin["category"] == "reply" and fin["signals"]["input_provided"]
    assert run(MAIL["i1-it"])["signals"]["input_provided"]  # "Nil input"


def test_cancel_and_reschedule():
    assert run(MAIL["m10-r"])["status_change"] == "cancelled"
    r = run(MAIL["m9-r"])
    assert r["status_change"] == "postponed" and r["meeting"]["start_at"]


def test_information_mail_is_not_a_meeting():
    r = run(MAIL["n1"])
    assert r["category"] == "info" and r["meeting"] is None and not r["tasks"]


def test_vague_mail_goes_to_review():
    assert run(MAIL["x1"])["confidence"] < DEFAULTS["auto_accept_confidence"]


def test_pronoun_it_is_not_the_it_department():
    e = {"subject": "Update", "body": "Please submit it by 25 Nov 2026.", "sender_email": "a@b.c", "to": [], "cc": []}
    r = analyse(e, ref=NOW, departments=demo_data.DEPARTMENTS, settings=DEFAULTS)
    assert "Information Technology" not in r["departments"]


def test_meeting_without_time_is_flagged():
    e = {"subject": "Review meeting", "body": "A review meeting will be held on 26 Nov 2026 in the Board Room.", "sender_email": "a@b.c"}
    m = analyse(e, ref=NOW, departments=[], settings=DEFAULTS)["meeting"]
    assert m and m["time_known"] is False


def test_quoted_history_is_ignored():
    body = "Thanks, noted.\n\nOn Mon, 16 Nov 2026 Sana wrote:\n> The meeting will be held on 30 Nov 2026 at 10:00 AM"
    r = analyse({"subject": "RE: Vendor meeting", "body": body, "sender_email": "a@b.c"}, ref=NOW, departments=[], settings=DEFAULTS)
    assert r["meeting"] is None


@pytest.mark.parametrize("s,clean", [
    ("RE: FW: Invitation: Quarterly Review [ORBIT#M-4]", "Quarterly Review"),
    ("Fwd: Meeting Notice - Design Review", "Design Review"),
])
def test_clean_subject(s, clean):
    assert clean_subject(s) == clean


def test_match_key_ignores_prefixes():
    assert match_key("RE: Minutes of Meeting: Design Review") == match_key("Design Review")


def test_custom_keywords_from_settings():
    e = {"subject": "Sitting on budget", "body": "A sitting will be held on 26 Nov 2026 at 11:00 AM.", "sender_email": "a@b.c"}
    base = analyse(e, ref=NOW, departments=[], settings=DEFAULTS)
    tuned = analyse(e, ref=NOW, departments=[], settings={**DEFAULTS, "extra_meeting_keywords": ["sitting"]})
    assert base["category"] != "meeting" and tuned["category"] == "meeting"
