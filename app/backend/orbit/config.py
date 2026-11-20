"""Runtime configuration: where data lives and how the server starts.

Everything here comes from environment variables so the same code runs as
the Windows desktop build (data in %APPDATA%\\ORBIT) and as the hosted demo.
"""
from __future__ import annotations

import os
import secrets
import sys
from pathlib import Path

APP_NAME = "ORBIT"
APP_VERSION = "1.0.0"


def _default_data_dir() -> Path:
    if os.environ.get("ORBIT_DATA_DIR"):
        return Path(os.environ["ORBIT_DATA_DIR"])
    if getattr(sys, "frozen", False) and os.name == "nt":
        return Path(os.environ.get("APPDATA", Path.home())) / APP_NAME
    return Path(__file__).resolve().parents[1] / "data"


DATA_DIR = _default_data_dir()
DATA_DIR.mkdir(parents=True, exist_ok=True)

DB_PATH = Path(os.environ.get("ORBIT_DB", DATA_DIR / "orbit.db"))
DEFAULT_EXCEL_PATH = DATA_DIR / "ORBIT_Log.xlsx"
INBOX_DROP_DIR = DATA_DIR / "inbox_drop"

# Demo mode: seeded mailbox, simulated sending, demo accounts shown on login.
DEMO_MODE = os.environ.get("ORBIT_DEMO", "0") == "1"

# Turn off the background loop (tests drive the engine by hand).
RUN_SCHEDULER = os.environ.get("ORBIT_SCHEDULER", "1") == "1"


def _secret() -> str:
    if os.environ.get("ORBIT_SECRET"):
        return os.environ["ORBIT_SECRET"]
    f = DATA_DIR / ".secret"
    if f.exists():
        return f.read_text().strip()
    s = secrets.token_urlsafe(48)
    f.write_text(s)
    return s


SECRET_KEY = _secret()
TOKEN_HOURS = 12


def frontend_dist() -> Path | None:
    """Built React app. In the frozen exe it sits next to the bundle."""
    candidates = []
    if getattr(sys, "frozen", False):
        candidates.append(Path(getattr(sys, "_MEIPASS", ".")) / "frontend_dist")
    candidates.append(Path(__file__).resolve().parents[2] / "frontend" / "dist")
    for c in candidates:
        if (c / "index.html").exists():
            return c
    return None
