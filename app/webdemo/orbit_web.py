"""Run the real ORBIT server inside the browser (Pyodide) for the GitHub Pages demo.

The page sends each /api request here instead of over the network. Pyodide has
no threads, so FastAPI's threadpool helpers are replaced with inline calls.
"""
from __future__ import annotations

import json
import os
import sys
from contextlib import asynccontextmanager
from http.cookies import SimpleCookie

os.environ.setdefault("ORBIT_DEMO", "1")
os.environ.setdefault("ORBIT_SCHEDULER", "0")
os.environ.setdefault("ORBIT_DATA_DIR", "/tmp/orbit")
sys.path.insert(0, "/orbit_src")


async def _inline(func, *args, **kwargs):
    return func(*args, **kwargs)


@asynccontextmanager
async def _inline_cm(cm):
    try:
        yield cm.__enter__()
    except Exception as e:
        if not cm.__exit__(type(e), e, e.__traceback__):
            raise
    else:
        cm.__exit__(None, None, None)


import starlette.concurrency as _sc  # noqa: E402
import fastapi.concurrency as _fc  # noqa: E402
import fastapi.dependencies.utils as _fdu  # noqa: E402
import fastapi.routing as _fr  # noqa: E402

for _m in (_sc, _fc, _fdu, _fr):
    if hasattr(_m, "run_in_threadpool"):
        _m.run_in_threadpool = _inline
    if hasattr(_m, "contextmanager_in_threadpool"):
        _m.contextmanager_in_threadpool = _inline_cm

import starlette.responses as _sr  # noqa: E402
import starlette.background as _sb  # noqa: E402

for _m in (_sr, _sb):
    if hasattr(_m, "run_in_threadpool"):
        _m.run_in_threadpool = _inline

from orbit.main import app, lifespan  # noqa: E402

_life = None
_cookie_file = os.path.join(os.environ["ORBIT_DATA_DIR"], ".cookies")


def _load_cookies() -> dict[str, str]:
    try:
        with open(_cookie_file) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _save_cookies() -> None:
    with open(_cookie_file, "w") as f:
        json.dump(_cookies, f)


# The browser keeps the sign-in across reloads (the page saves the data folder).
_cookies: dict[str, str] = _load_cookies()


async def startup() -> None:
    global _life
    if _life is None:
        _life = lifespan(app)
        await _life.__aenter__()


async def handle(method: str, path: str, headers: dict, body: bytes | None):
    """Call the ASGI app once. Returns (status, [(name, value)], body_bytes)."""
    path_only, _, query = path.partition("?")
    hdrs = [(k.lower().encode(), str(v).encode()) for k, v in dict(headers).items()]
    if _cookies:
        hdrs.append((b"cookie", "; ".join(f"{k}={v}" for k, v in _cookies.items()).encode()))
    hdrs.append((b"host", b"orbit.local"))
    scope = {
        "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1",
        "method": method, "scheme": "http", "path": path_only, "raw_path": path_only.encode(),
        "query_string": query.encode(), "root_path": "", "headers": hdrs,
        "client": ("127.0.0.1", 0), "server": ("orbit.local", 80), "state": {},
    }
    sent = False

    async def receive():
        nonlocal sent
        if sent:
            return {"type": "http.disconnect"}
        sent = True
        return {"type": "http.request", "body": bytes(body or b""), "more_body": False}

    out = {"status": 500, "headers": [], "body": bytearray()}

    async def send(msg):
        if msg["type"] == "http.response.start":
            out["status"] = msg["status"]
            out["headers"] = [(k.decode(), v.decode()) for k, v in msg.get("headers", [])]
        elif msg["type"] == "http.response.body":
            out["body"] += msg.get("body", b"")

    await app(scope, receive, send)
    for k, v in out["headers"]:
        if k.lower() == "set-cookie":
            c = SimpleCookie()
            c.load(v)
            for name, morsel in c.items():
                if morsel["max-age"] == "0" or not morsel.value or morsel["expires"].startswith("Thu, 01 Jan 1970"):
                    _cookies.pop(name, None)
                else:
                    _cookies[name] = morsel.value
            _save_cookies()
    return out["status"], [h for h in out["headers"] if h[0].lower() != "set-cookie"], bytes(out["body"])
