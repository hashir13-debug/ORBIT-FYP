"""Microsoft Outlook 2016 (desktop) connector via the Outlook COM object model.

Works with Outlook 2013/2016/2019/365 on Windows, including Exchange
accounts, without any server configuration: ORBIT reads the same mailbox the
user already has open. Requires pywin32.

Reads MailItem (class 43) and MeetingItem (class 53). For meeting requests the
associated appointment gives exact start/end/location/attendees.
"""
from __future__ import annotations

import logging
import threading
from datetime import datetime, timedelta
from typing import Any

from . import ConnectorError

log = logging.getLogger("orbit.outlook")

OL_FOLDER_INBOX = 6
OL_FOLDER_SENT = 5
OL_MAIL = 43
OL_MEETING = 53  # meeting request / cancellation / response
_lock = threading.Lock()


def _smtp(entry) -> str:
    """Exchange users show X.500 addresses; resolve to SMTP where possible."""
    try:
        if entry is None:
            return ""
        if getattr(entry, "Type", "") == "EX":
            ex = entry.GetExchangeUser()
            if ex is not None:
                return (ex.PrimarySmtpAddress or "").lower()
        return (entry.Address or "").lower()
    except Exception:
        return ""


def _recipients(item, kind: int) -> list[dict]:
    out = []
    try:
        for i in range(1, item.Recipients.Count + 1):
            r = item.Recipients.Item(i)
            if r.Type == kind:
                out.append({"name": r.Name or "", "email": _smtp(r.AddressEntry) or (r.Address or "").lower()})
    except Exception:
        pass
    return out


def _as_local(dt) -> datetime:
    # pywintypes datetime is tz-aware local time; drop tz for ORBIT's naive-local convention
    return datetime(dt.year, dt.month, dt.day, dt.hour, dt.minute, dt.second)


class OutlookConnector:
    name = "outlook"

    def __init__(self, settings: dict):
        self.settings = settings

    def _app(self):
        try:
            import pythoncom
            import win32com.client
        except ImportError as e:
            raise ConnectorError("Outlook connector needs Windows with pywin32 installed") from e
        pythoncom.CoInitialize()
        # Attach only to an Outlook the user already has open. Starting Outlook from a
        # background service can pop its setup wizard or a profile dialog and hang.
        try:
            app = win32com.client.GetActiveObject("Outlook.Application")
        except Exception:
            if not self.settings.get("outlook_autostart"):
                raise ConnectorError("Outlook is not open. Open Outlook on this PC — ORBIT connects to it automatically.")
            try:
                app = win32com.client.Dispatch("Outlook.Application")
            except Exception as e:
                raise ConnectorError(f"Could not start Outlook: {e}") from e
        try:
            ns = app.GetNamespace("MAPI")
            profile = self.settings.get("outlook_profile") or ""
            if profile:
                ns.Logon(profile, "", False, False)
            return app, ns
        except Exception as e:
            raise ConnectorError(f"Could not open Outlook: {e}") from e

    def _folders(self, ns):
        names = [n.lower() for n in self.settings.get("outlook_folders") or ["Inbox"]]
        out = []
        if any(n in ("inbox",) for n in names):
            out.append(("Inbox", ns.GetDefaultFolder(OL_FOLDER_INBOX)))
        if any("sent" in n for n in names):
            out.append(("Sent Items", ns.GetDefaultFolder(OL_FOLDER_SENT)))
        # custom sub-folders of the inbox, e.g. "Inbox/Projects"
        for n in self.settings.get("outlook_folders") or []:
            if "/" in n:
                parent, child = n.split("/", 1)
                try:
                    f = ns.GetDefaultFolder(OL_FOLDER_INBOX).Folders.Item(child)
                    out.append((n, f))
                except Exception:
                    log.warning("Outlook folder not found: %s", n)
        return out

    def _guard(self, fn, *args, timeout: float = 90.0):
        """Run a COM call in its own thread with a time limit, so a stuck Outlook
        (modal dialog, first-run wizard, busy profile) never freezes ORBIT."""
        if not _lock.acquire(timeout=5):
            raise ConnectorError("Outlook is still busy with the previous request — will try again shortly.")
        box: dict = {}

        def work():
            try:
                box["ok"] = fn(*args)
            except BaseException as e:  # noqa: BLE001 - handed back to the caller
                box["err"] = e
            finally:
                _lock.release()

        t = threading.Thread(target=work, daemon=True, name="orbit-outlook")
        t.start()
        t.join(timeout)
        if t.is_alive():
            raise ConnectorError("Outlook did not respond. Check for an open dialog box in Outlook.")
        if "err" in box:
            e = box["err"]
            if isinstance(e, ConnectorError):
                raise e
            raise ConnectorError(f"Outlook error: {e}") from e
        return box["ok"]

    def fetch(self, since: datetime) -> list[dict[str, Any]]:
        return self._guard(self._fetch, since)

    def _fetch(self, since: datetime) -> list[dict[str, Any]]:
        if True:
            _, ns = self._app()
            items_out: list[dict] = []
            for fname, folder in self._folders(ns):
                sent_folder = "sent" in fname.lower()
                field = "[SentOn]" if sent_folder else "[ReceivedTime]"
                # Newest first, stop at the cut-off. (Items.Restrict date strings depend on
                # the Windows regional format, which breaks on day-first locales.)
                try:
                    items = folder.Items
                    items.Sort(field, True)
                except Exception as e:
                    raise ConnectorError(f"Cannot read {fname}: {e}") from e
                for i in range(1, min(items.Count, 2000) + 1):
                    try:
                        it = items.Item(i)
                        cls = it.Class
                        if cls not in (OL_MAIL, OL_MEETING):
                            continue
                        when = _as_local(it.SentOn if sent_folder else it.ReceivedTime)
                        if when < since:
                            break
                        d = {
                            "message_id": it.EntryID if not hasattr(it, "PropertyAccessor") else self._internet_id(it),
                            "subject": it.Subject or "",
                            "body": it.Body or "",
                            "sender_name": it.SenderName or "",
                            "sender_email": _smtp(getattr(it, "Sender", None)) or (it.SenderEmailAddress or "").lower(),
                            "to": _recipients(it, 1),
                            "cc": _recipients(it, 2),
                            "received_at": when,
                            "attachments": [it.Attachments.Item(j).FileName for j in range(1, it.Attachments.Count + 1)],
                            "conversation_id": getattr(it, "ConversationID", "") or "",
                            "folder": fname,
                        }
                        if cls == OL_MEETING:
                            ap = it.GetAssociatedAppointment(False)
                            if ap is not None:
                                d.update(meeting_item=True, meeting_start=_as_local(ap.Start), meeting_end=_as_local(ap.End),
                                         meeting_location=ap.Location or "",
                                         meeting_attendees=_recipients(ap, 1))
                        items_out.append(d)
                    except Exception as e:  # one bad item never stops the sync
                        log.warning("Skipped Outlook item: %s", e)
            return items_out

    @staticmethod
    def _internet_id(it) -> str:
        try:
            v = it.PropertyAccessor.GetProperty("http://schemas.microsoft.com/mapi/proptag/0x1035001F")
            if v:
                return v
        except Exception:
            pass
        return it.EntryID

    def send(self, to: list[str], cc: list[str], subject: str, body: str) -> str:
        return self._guard(self._send, to, cc, subject, body, timeout=60)

    def _send(self, to: list[str], cc: list[str], subject: str, body: str) -> str:
        if True:
            app, _ = self._app()
            try:
                mail = app.CreateItem(0)
                mail.To = "; ".join(to)
                mail.CC = "; ".join(cc)
                mail.Subject = subject
                mail.Body = body
                mail.Send()
            except Exception as e:
                raise ConnectorError(f"Outlook could not send: {e}") from e
            return "sent via Outlook"

    def test(self) -> str:
        return self._guard(self._test, timeout=30)

    def _test(self) -> str:
        if True:
            _, ns = self._app()
            inbox = ns.GetDefaultFolder(OL_FOLDER_INBOX)
            return f"Connected to Outlook — Inbox has {inbox.Items.Count} items"

    def recent_window(self) -> timedelta:
        return timedelta(days=int(self.settings.get("lookback_days", 14)))
