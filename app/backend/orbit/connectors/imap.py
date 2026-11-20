"""IMAP + SMTP connector — for Exchange/other servers with IMAP enabled, or a
test mailbox (e.g. Gmail with an app password) for the hosted demo."""
from __future__ import annotations

import imaplib
import smtplib
import ssl
from datetime import datetime
from email.message import EmailMessage
from typing import Any

from . import ConnectorError
from .mime import parse_rfc822


class ImapConnector:
    name = "imap"

    def __init__(self, settings: dict):
        self.s = settings
        self.c = settings.get("imap") or {}

    def _login(self) -> imaplib.IMAP4:
        c = self.c
        if not c.get("host") or not c.get("username"):
            raise ConnectorError("IMAP host and username are required")
        try:
            box = imaplib.IMAP4_SSL(c["host"], int(c.get("port") or 993), timeout=30) if c.get("ssl", True) \
                else imaplib.IMAP4(c["host"], int(c.get("port") or 143), timeout=30)
            box.login(c["username"], c.get("password") or "")
            return box
        except (imaplib.IMAP4.error, OSError) as e:
            raise ConnectorError(f"IMAP login failed: {e}") from e

    def fetch(self, since: datetime) -> list[dict[str, Any]]:
        box = self._login()
        out: list[dict] = []
        try:
            for folder in self.c.get("folders") or ["INBOX"]:
                typ, _ = box.select(f'"{folder}"', readonly=True)
                if typ != "OK":
                    continue
                typ, data = box.search(None, "SINCE", since.strftime("%d-%b-%Y"))
                if typ != "OK":
                    continue
                ids = data[0].split()[-500:]
                for i in ids:
                    typ, msg = box.fetch(i, "(BODY.PEEK[])")
                    if typ == "OK" and msg and isinstance(msg[0], tuple):
                        d = parse_rfc822(msg[0][1], folder="Sent Items" if "sent" in folder.lower() else "Inbox")
                        out.append(d)
        finally:
            try:
                box.logout()
            except Exception:
                pass
        return out

    def send(self, to: list[str], cc: list[str], subject: str, body: str) -> str:
        c = self.c
        host = c.get("smtp_host") or c.get("host")
        msg = EmailMessage()
        msg["From"] = self.s.get("my_email") or c.get("username")
        msg["To"] = ", ".join(to)
        if cc:
            msg["Cc"] = ", ".join(cc)
        msg["Subject"] = subject
        msg.set_content(body)
        try:
            port = int(c.get("smtp_port") or 587)
            if port == 465:
                srv = smtplib.SMTP_SSL(host, port, timeout=30, context=ssl.create_default_context())
            else:
                srv = smtplib.SMTP(host, port, timeout=30)
                if c.get("smtp_starttls", True):
                    srv.starttls(context=ssl.create_default_context())
            srv.login(c["username"], c.get("password") or "")
            srv.send_message(msg)
            srv.quit()
        except (smtplib.SMTPException, OSError) as e:
            raise ConnectorError(f"SMTP send failed: {e}") from e
        return "sent via SMTP"

    def test(self) -> str:
        box = self._login()
        try:
            typ, data = box.select("INBOX", readonly=True)
            return f"Connected to {self.c['host']} — INBOX has {int(data[0])} messages"
        finally:
            box.logout()
