"""Build the GitHub Pages live demo into <repo>/demo.

GitHub Pages only serves files, so the demo ships the real ORBIT backend as a
zip plus the pure-Python wheels it needs; the browser runs it with Pyodide
(see app/frontend/src/demo-worker.js). Run:  python app/webdemo/build_pages_demo.py
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP = HERE.parent
REPO = APP.parent
OUT = REPO / "demo"
FILES = OUT / "demo-files"

# Pure-Python packages Pyodide does not ship (the rest come from Pyodide 0.27.7).
WHEELS = ["starlette==0.41.3", "fastapi==0.115.6", "et_xmlfile==2.0.0", "openpyxl==3.1.5", "PyJWT==2.10.1"]


def main() -> None:
    env = dict(os.environ, VITE_WEB_DEMO="1", ORBIT_BASE="./")
    npx = "npx.cmd" if os.name == "nt" else "npx"
    subprocess.run([npx, "vite", "build", "--outDir", str(OUT), "--emptyOutDir"], cwd=APP / "frontend", env=env, check=True)

    FILES.mkdir(parents=True, exist_ok=True)
    subprocess.run([sys.executable, "-m", "pip", "download", "--no-deps", "--only-binary=:all:", "-q",
                    "-d", str(FILES), *WHEELS], check=True)
    wheels = sorted(p.name for p in FILES.glob("*.whl"))

    with zipfile.ZipFile(FILES / "orbit.zip", "w", zipfile.ZIP_DEFLATED) as z:
        src = APP / "backend" / "orbit"
        for p in sorted(src.rglob("*.py")):
            z.write(p, "orbit/" + p.relative_to(src).as_posix())
        z.write(HERE / "orbit_web.py", "orbit_web.py")

    (FILES / "manifest.json").write_text(json.dumps({"wheels": wheels}, indent=1))
    (OUT / ".nojekyll").write_text("")
    print(f"Demo built in {OUT} ({len(wheels)} wheels)")


if __name__ == "__main__":
    shutil.rmtree(OUT, ignore_errors=True)
    main()
