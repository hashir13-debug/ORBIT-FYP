"""Outlook 2016 connector against a stand-in of the Outlook COM object model
(Application -> MAPI Namespace -> Folders -> Items -> MailItem/MeetingItem)."""
import sys
import types
from datetime import datetime

import pytest

from orbit.connectors.outlook_com import OutlookConnector


class Col:
    def __init__(self, items):
        self._i = list(items)
        self.Count = len(self._i)

    def Item(self, i):
        return self._i[i - 1]


class AddrEntry:
    def __init__(self, addr, ex=None):
        self.Address, self.Type, self._ex = addr, "EX" if ex else "SMTP", ex

    def GetExchangeUser(self):
        return types.SimpleNamespace(PrimarySmtpAddress=self._ex)


class Rcpt:
    def __init__(self, name, addr, typ=1, ex=None):
        self.Name, self.Address, self.Type, self.AddressEntry = name, addr, typ, AddrEntry(addr, ex)


class Att:
    def __init__(self, n):
        self.FileName = n


class Mail:
    Class = 43

    def __init__(self, subject, body, when, sender=("Director PMO", "/o=EXCH/cn=director", "director.pmo@agency.example"), rcpts=(), atts=()):
        self.Subject, self.Body, self.ReceivedTime, self.SentOn = subject, body, when, when
        self.SenderName = sender[0]
        self.SenderEmailAddress = sender[1]
        self.Sender = AddrEntry(sender[1], sender[2])
        self.Recipients = Col(rcpts)
        self.Attachments = Col([Att(a) for a in atts])
        self.EntryID = f"ENTRY-{abs(hash(subject))}"
        self.ConversationID = "CONV1"
        self.PropertyAccessor = types.SimpleNamespace(GetProperty=lambda p: f"<{self.EntryID}@exchange>")


class MeetingReq(Mail):
    Class = 53

    def __init__(self, *a, start, end, loc, **k):
        super().__init__(*a, **k)
        self._ap = types.SimpleNamespace(Start=start, End=end, Location=loc,
                                         Recipients=Col([Rcpt("Engr. Asad Mehmood", "eng.head@agency.example")]))

    def GetAssociatedAppointment(self, add):
        return self._ap


class Items(Col):
    filters = []

    def Sort(self, field, desc):
        Items.filters.append((field, desc))
        self._i.sort(key=lambda x: getattr(x, "ReceivedTime", datetime.max), reverse=desc)


class Folder:
    def __init__(self, items):
        self.Items = Items(items)


class Outbox:
    sent = []


class NewMail:
    def Send(self):
        Outbox.sent.append((self.To, self.CC, self.Subject))


@pytest.fixture()
def fake_outlook(monkeypatch):
    when = datetime(2026, 11, 18, 10, 0)
    inbox = Folder([
        Mail("Meeting Notice: Design Review", "Will be held on 20 Nov 2026 at 11:00 AM.", when,
             rcpts=[Rcpt("PM", "pm@agency.example"), Rcpt("QA", "qa@agency.example", typ=2)], atts=["agenda.pdf"]),
        MeetingReq("Weekly huddle", "Join on Teams", when, start=datetime(2026, 11, 23, 9, 30),
                   end=datetime(2026, 11, 23, 10, 0), loc="Microsoft Teams"),
        types.SimpleNamespace(Class=26),  # a contact item in the folder: skipped
    ])
    sent = Folder([Mail("Inputs for ADP", "All departments are requested ...", when, sender=("PM", "pm@agency.example", None))])
    ns = types.SimpleNamespace(GetDefaultFolder=lambda n: {6: inbox, 5: sent}[n], Logon=lambda *a: None)
    app = types.SimpleNamespace(GetNamespace=lambda x: ns, CreateItem=lambda k: NewMail())
    win32 = types.ModuleType("win32com")
    client = types.ModuleType("win32com.client")
    client.Dispatch = lambda name: app if name == "Outlook.Application" else None
    client.GetActiveObject = lambda name: app
    win32.client = client
    monkeypatch.setitem(sys.modules, "win32com", win32)
    monkeypatch.setitem(sys.modules, "win32com.client", client)
    monkeypatch.setitem(sys.modules, "pythoncom", types.SimpleNamespace(CoInitialize=lambda: None))
    Outbox.sent.clear()
    Items.filters.clear()
    return app


def test_fetch_reads_inbox_and_sent(fake_outlook):
    c = OutlookConnector({"outlook_folders": ["Inbox", "Sent Items"]})
    items = c.fetch(datetime(2026, 11, 10, 8, 0))
    assert len(items) == 3
    assert Items.filters == [("[ReceivedTime]", True), ("[SentOn]", True)]
    mail = next(i for i in items if i["subject"].startswith("Meeting Notice"))
    assert mail["sender_email"] == "director.pmo@agency.example"  # Exchange X.500 resolved to SMTP
    assert mail["to"] == [{"name": "PM", "email": "pm@agency.example"}] and mail["cc"][0]["email"] == "qa@agency.example"
    assert mail["attachments"] == ["agenda.pdf"] and mail["message_id"].endswith("@exchange>")
    meet = next(i for i in items if i.get("meeting_item"))
    assert meet["meeting_item"] and meet["meeting_location"] == "Microsoft Teams" and meet["meeting_start"].hour == 9
    assert items[-1]["folder"] == "Sent Items"


def test_stops_at_cutoff(fake_outlook):
    items = OutlookConnector({"outlook_folders": ["Inbox"]}).fetch(datetime(2026, 11, 19))
    assert items == []


def test_send_uses_outlook(fake_outlook):
    c = OutlookConnector({})
    assert "Outlook" in c.send(["a@x.com", "b@x.com"], ["c@x.com"], "Subj", "Body")
    assert Outbox.sent == [("a@x.com; b@x.com", "c@x.com", "Subj")]


def test_meeting_request_becomes_meeting(fake_outlook, db):
    from orbit.ingest import ingest
    from orbit.models import Meeting

    for raw in OutlookConnector({"outlook_folders": ["Inbox"]}).fetch(datetime(2026, 11, 1)):
        ingest(db, raw, source="outlook")
    db.commit()
    m = db.query(Meeting).filter(Meeting.venue == "Microsoft Teams").one()
    assert m.start_at == datetime(2026, 11, 23, 9, 30)


def test_without_pywin32_gives_clear_error(monkeypatch):
    from orbit.connectors import ConnectorError

    monkeypatch.setitem(sys.modules, "win32com", None)
    monkeypatch.setitem(sys.modules, "win32com.client", None)
    with pytest.raises(ConnectorError, match="pywin32"):
        OutlookConnector({}).test()


def test_closed_outlook_is_not_started(fake_outlook, monkeypatch):
    from orbit.connectors import ConnectorError

    started = []

    def not_running(name):
        raise OSError("Operation unavailable")

    monkeypatch.setattr(sys.modules["win32com.client"], "GetActiveObject", not_running)
    monkeypatch.setattr(sys.modules["win32com.client"], "Dispatch", lambda n: started.append(n))
    with pytest.raises(ConnectorError, match="Outlook is not open"):
        OutlookConnector({}).fetch(datetime(2026, 11, 1))
    assert started == []  # never launches Outlook (its setup wizard would block)


def test_hung_outlook_times_out(fake_outlook, monkeypatch):
    import threading
    from orbit.connectors import ConnectorError

    gate = threading.Event()
    monkeypatch.setattr(sys.modules["win32com.client"], "GetActiveObject", lambda n: gate.wait(5))
    c = OutlookConnector({})
    with pytest.raises(ConnectorError, match="did not respond"):
        c._guard(c._test, timeout=0.5)
    gate.set()
