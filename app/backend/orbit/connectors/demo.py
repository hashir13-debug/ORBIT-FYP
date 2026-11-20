"""Demo mailbox: no real mail is read or sent. Messages come from the seeded
sample set or from 'Simulate e-mail' in the UI; sending is recorded only."""
from __future__ import annotations

from datetime import datetime
from typing import Any


class DemoConnector:
    name = "demo"

    def __init__(self, settings: dict):
        self.settings = settings

    def fetch(self, since: datetime) -> list[dict[str, Any]]:
        return []  # demo mail is injected directly

    def send(self, to: list[str], cc: list[str], subject: str, body: str) -> str:
        return "demo mode — recorded, not actually sent"

    def test(self) -> str:
        return "Demo mailbox ready (sample e-mails, nothing is really sent)"
