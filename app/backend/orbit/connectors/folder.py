"""Drop-folder connector: any .eml or .msg file saved (or dragged from Outlook)
into the folder is processed. Useful where COM access is blocked by IT policy.
Outgoing mail is written as .eml files into an 'outbox' sub-folder."""
from __future__ import annotations

from datetime import datetime
from email.message import EmailMessage
from pathlib import Path
from typing import Any

from . import ConnectorError
from .mime import parse_msg_file, parse_rfc822


class FolderConnector:
    name = "folder"

    def __init__(self, settings: dict):
        self.path = Path(settings.get("folder_path") or ".")
        self.settings = settings

    def fetch(self, since: datetime) -> list[dict[str, Any]]:
        if not self.path.exists():
            self.path.mkdir(parents=True, exist_ok=True)
        out = []
        for f in sorted(self.path.iterdir()):
            if f.suffix.lower() not in (".eml", ".msg") or not f.is_file():
                continue
            try:
                d = parse_rfc822(f.read_bytes()) if f.suffix.lower() == ".eml" else parse_msg_file(str(f))
                if not d.get("message_id"):
                    d["message_id"] = f"<file-{f.name}-{int(f.stat().st_mtime)}>"
                out.append(d)
            except Exception as e:
                out.append({"_error": f"{f.name}: {e}"})
        return out

    def send(self, to: list[str], cc: list[str], subject: str, body: str) -> str:
        box = self.path / "outbox"
        box.mkdir(parents=True, exist_ok=True)
        m = EmailMessage()
        m["From"] = self.settings.get("my_email") or ""
        m["To"] = ", ".join(to)
        if cc:
            m["Cc"] = ", ".join(cc)
        m["Subject"] = subject
        m.set_content(body)
        name = box / f"{datetime.now():%Y%m%d-%H%M%S-%f}.eml"
        try:
            name.write_bytes(bytes(m))
        except OSError as e:
            raise ConnectorError(str(e)) from e
        return f"saved {name.name} (open it in Outlook to send)"

    def test(self) -> str:
        self.path.mkdir(parents=True, exist_ok=True)
        n = sum(1 for f in self.path.iterdir() if f.suffix.lower() in (".eml", ".msg"))
        return f"Watching {self.path} — {n} e-mail files"
