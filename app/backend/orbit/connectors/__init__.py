"""Mailbox connectors. Each one can fetch new messages as plain dicts and
send an e-mail. The rest of ORBIT never talks to Outlook/IMAP directly."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Protocol


class Connector(Protocol):
    name: str

    def fetch(self, since: datetime) -> list[dict[str, Any]]: ...

    def send(self, to: list[str], cc: list[str], subject: str, body: str) -> str: ...

    def test(self) -> str: ...


class ConnectorError(Exception):
    pass


def get_connector(settings: dict) -> Connector:
    src = settings.get("mail_source", "demo")
    if src == "outlook":
        from .outlook_com import OutlookConnector

        return OutlookConnector(settings)
    if src == "imap":
        from .imap import ImapConnector

        return ImapConnector(settings)
    if src == "folder":
        from .folder import FolderConnector

        return FolderConnector(settings)
    from .demo import DemoConnector

    return DemoConnector(settings)
