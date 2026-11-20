"""ORBIT for Windows — the standalone desktop build.

Double-click ORBIT.exe:
  * starts the ORBIT engine on this PC (http://127.0.0.1:8765, local only)
  * opens the dashboard in its own window (Microsoft Edge app mode)
  * sits in the system tray: Open / Start with Windows / Quit
Running it again just opens the window (single instance). Data lives in
%APPDATA%\\ORBIT (database, Excel log, settings)."""
from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

HOST, PORT = "127.0.0.1", 8765
URL = f"http://{HOST}:{PORT}/"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def already_running() -> bool:
    try:
        with urllib.request.urlopen(URL + "api/health", timeout=2) as r:
            return b'"ok":true' in r.read()
    except Exception:
        return False


def port_busy() -> bool:
    with socket.socket() as s:
        return s.connect_ex((HOST, PORT)) == 0


def open_window() -> None:
    for exe in (shutil.which("msedge"),
                r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"):
        if exe and Path(exe).exists():
            subprocess.Popen([exe, f"--app={URL}", "--window-size=1400,900"], close_fds=True)
            return
    webbrowser.open(URL)


def autostart(enable: bool | None = None) -> bool:
    import winreg

    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_ALL_ACCESS) as k:
        if enable is True:
            winreg.SetValueEx(k, "ORBIT", 0, winreg.REG_SZ, f'"{sys.executable}" --background')
        elif enable is False:
            try:
                winreg.DeleteValue(k, "ORBIT")
            except FileNotFoundError:
                pass
        try:
            winreg.QueryValueEx(k, "ORBIT")
            return True
        except FileNotFoundError:
            return False


def serve(server_ref: dict) -> None:
    import uvicorn

    from orbit.main import app

    config = uvicorn.Config(app, host=HOST, port=PORT, log_level="warning", access_log=False)
    server = uvicorn.Server(config)
    server_ref["server"] = server
    server.run()


def tray(server_ref: dict) -> None:
    import pystray
    from PIL import Image, ImageDraw

    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((2, 2, 62, 62), radius=14, fill=(36, 83, 214))
    d.ellipse((10, 22, 54, 42), outline=(255, 255, 255), width=4)
    d.ellipse((25, 25, 39, 39), fill=(255, 255, 255))

    def quit_(icon, _):
        icon.stop()
        srv = server_ref.get("server")
        if srv:
            srv.should_exit = True

    def toggle(icon, item):
        autostart(not autostart())

    icon = pystray.Icon("ORBIT", img, "ORBIT — Smart AI PM Dashboard", menu=pystray.Menu(
        pystray.MenuItem("Open ORBIT", lambda i, _: open_window(), default=True),
        pystray.MenuItem("Start with Windows", toggle, checked=lambda item: autostart()),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Quit ORBIT (stops reminders)", quit_),
    ))
    icon.run()


def main() -> None:
    background = "--background" in sys.argv
    if already_running():
        if not background:
            open_window()
        return
    if port_busy():
        import ctypes

        ctypes.windll.user32.MessageBoxW(0, f"Port {PORT} is used by another program. Close it and start ORBIT again.", "ORBIT", 0x10)
        return
    server_ref: dict = {}
    t = threading.Thread(target=serve, args=(server_ref,), daemon=True)
    t.start()
    for _ in range(120):
        if already_running():
            break
        time.sleep(0.25)
    if not background:
        open_window()
    try:
        tray(server_ref)
    except Exception:
        t.join()  # no tray available: keep serving until the process is ended


if __name__ == "__main__":
    os.environ.setdefault("ORBIT_SCHEDULER", "1")
    main()
