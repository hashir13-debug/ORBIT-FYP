import os
from datetime import datetime
from pathlib import Path

import openpyxl

from orbit import excel
from orbit.connectors.folder import FolderConnector
from orbit.connectors.mime import parse_rfc822
from orbit.ingest import ingest

EML = b"""From: "Sana Iqbal" <procurement@agency.example>
To: PM <pm@agency.example>
Subject: Vendor meeting
Date: Mon, 16 Nov 2026 09:00:00 +0500
Message-ID: <eml-1@agency.example>
Content-Type: multipart/mixed; boundary="b"

--b
Content-Type: text/html; charset=utf-8

<p>The vendor meeting will be held on <b>19 Nov 2026 at 11:00 AM</b> in the Procurement Conference Room.</p>
--b
Content-Type: application/pdf
Content-Disposition: attachment; filename="bids.pdf"

JVBERi0=
--b--
"""


def test_parse_eml_html_and_attachment():
    d = parse_rfc822(EML)
    assert d["sender_email"] == "procurement@agency.example" and d["attachments"] == ["bids.pdf"]
    assert "19 Nov 2026 at 11:00 AM" in d["body"] and "<b>" not in d["body"]


def test_folder_connector_and_outbox(tmp_path):
    (tmp_path / "a.eml").write_bytes(EML)
    c = FolderConnector({"folder_path": str(tmp_path), "my_email": "pm@agency.example"})
    items = c.fetch(datetime(2026, 1, 1))
    assert len(items) == 1 and items[0]["subject"] == "Vendor meeting"
    note = c.send(["x@agency.example"], [], "Hello", "Body")
    assert "saved" in note and list((tmp_path / "outbox").glob("*.eml"))


def test_excel_written_and_locked_file_retried(db, tmp_path, monkeypatch):
    ingest(db, parse_rfc822(EML))
    db.commit()
    path = tmp_path / "log.xlsx"
    assert excel.write_excel(db, str(path)) is True
    wb = openpyxl.load_workbook(path)
    assert wb["Meetings"]["B2"].value == "Vendor meeting"

    real = os.replace

    def locked(a, b):
        raise PermissionError("in use")

    monkeypatch.setattr(os, "replace", locked)
    assert excel.write_excel(db, str(path)) is False
    assert excel.state["pending"] and "open" in excel.state["error"]
    assert not list(Path(tmp_path).glob("tmp*.xlsx"))  # no temp files left behind
    monkeypatch.setattr(os, "replace", real)
    assert excel.write_excel(db, str(path)) is True and not excel.state["pending"]
