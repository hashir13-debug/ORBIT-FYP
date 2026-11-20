"""Parse RFC-822 (.eml / IMAP) and Outlook .msg files into ORBIT's dict shape."""
from __future__ import annotations

import email
import email.policy
import html
import re
from datetime import datetime
from email.utils import getaddresses, parseaddr, parsedate_to_datetime
from typing import Any


def _html_to_text(h: str) -> str:
    h = re.sub(r"(?is)<(script|style).*?</\1>", "", h)
    h = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</li>|</tr>", "\n", h)
    h = re.sub(r"(?i)<li[^>]*>", "- ", h)
    h = re.sub(r"<[^>]+>", "", h)
    return re.sub(r"\n{3,}", "\n\n", html.unescape(h)).strip()


def parse_rfc822(data: bytes, folder: str = "Inbox") -> dict[str, Any]:
    msg = email.message_from_bytes(data, policy=email.policy.default)
    body, attachments = "", []
    if msg.is_multipart():
        html_part = None
        for part in msg.walk():
            if part.is_multipart():
                continue
            fn = part.get_filename()
            if fn or part.get_content_disposition() == "attachment":
                attachments.append(fn or "attachment")
                continue
            ct = part.get_content_type()
            if ct == "text/plain" and not body:
                body = part.get_content()
            elif ct == "text/html" and html_part is None:
                html_part = part.get_content()
        if not body and html_part:
            body = _html_to_text(html_part)
    else:
        body = msg.get_content() if msg.get_content_type() == "text/plain" else _html_to_text(msg.get_content())
    name, addr = parseaddr(str(msg.get("From", "")))
    try:
        rec = parsedate_to_datetime(msg.get("Date")) if msg.get("Date") else datetime.now()
    except Exception:
        rec = datetime.now()
    refs = str(msg.get("References", "")).split()
    return {
        "message_id": str(msg.get("Message-ID", "")).strip(),
        "subject": str(msg.get("Subject", "")),
        "body": body or "",
        "sender_name": name,
        "sender_email": addr.lower(),
        "to": [{"name": n, "email": a.lower()} for n, a in getaddresses([str(v) for v in msg.get_all("To", [])])],
        "cc": [{"name": n, "email": a.lower()} for n, a in getaddresses([str(v) for v in msg.get_all("Cc", [])])],
        "received_at": rec,
        "attachments": attachments,
        "in_reply_to": str(msg.get("In-Reply-To", "")).strip(),
        "conversation_id": refs[0] if refs else str(msg.get("Message-ID", "")).strip(),
        "folder": folder,
    }


def parse_msg_file(path: str) -> dict[str, Any]:
    import extract_msg

    m = extract_msg.openMsg(path)
    try:
        name, addr = parseaddr(m.sender or "")
        rec = m.date if isinstance(m.date, datetime) else datetime.now()
        return {
            "message_id": (m.messageId or "").strip() or f"<msg-{abs(hash((m.subject, str(rec))))}>",
            "subject": m.subject or "",
            "body": m.body or "",
            "sender_name": name,
            "sender_email": addr.lower(),
            "to": [{"name": n, "email": a.lower()} for n, a in getaddresses([m.to or ""])],
            "cc": [{"name": n, "email": a.lower()} for n, a in getaddresses([m.cc or ""])],
            "received_at": rec,
            "attachments": [a.longFilename or a.shortFilename or "attachment" for a in m.attachments],
            "in_reply_to": (getattr(m, "inReplyTo", "") or "").strip(),
            "conversation_id": "",
            "folder": "Inbox",
        }
    finally:
        m.close()
