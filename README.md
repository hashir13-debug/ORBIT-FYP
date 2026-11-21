# ORBIT — Outlook Integrated Smart AI Project Management Dashboard

Final Year Project (Sir Syed University of Engineering & Technology). Industry problem No. 26 from SUPARCO.

ORBIT reads a project manager's **Outlook 2016** mailbox and uses AI to detect meetings (subject, date, time, venue, participants, agenda), deadlines, action items, document requests and multi-department input requests. It archives them in a dashboard, logs everything to **Microsoft Excel**, and sends reminders and follow-ups (MoM, reports, pending inputs) automatically. Each item stays open until the awaited reply arrives, then closes itself.

- **Project website:** https://hashir13-debug.github.io/ORBIT-FYP/
- **Live demo:** https://hashir13-debug.github.io/ORBIT-FYP/demo/ (user `manager` / `admin` / `viewer`, password `Demo@2026`). The real ORBIT server runs inside the browser (Pyodide), so it works on GitHub Pages with no hosting.
- **Windows app:** [Releases](https://github.com/hashir13-debug/ORBIT-FYP/releases/latest) → `ORBIT.exe`
- **Report:** [docs/ORBIT_FYP_Report.pdf](docs/ORBIT_FYP_Report.pdf) · **Slides:** [docs/ORBIT_FYP_Presentation.pptx](docs/ORBIT_FYP_Presentation.pptx)

## Repository layout

| Path | Contents |
|---|---|
| `app/backend/orbit` | Engine: Outlook/IMAP/folder connectors, AI extractor, ingest and loop closing, reminder engine, Excel logger, REST API |
| `app/backend/tests` | 78 automated tests (`python -m pytest`) |
| `app/frontend` | React dashboard (Vite) |
| `app/launcher` | Windows desktop launcher and `build_exe.ps1` |
| `docs` | Report, slides, diagrams, screenshots and the project brief |
| `app/webdemo`, `demo` | Browser-only live demo for GitHub Pages (`python app/webdemo/build_pages_demo.py`) |
| `Dockerfile`, `render.yaml` | Optional server deployment (Render) |

## Run from source

```bash
cd app/frontend && npm ci && npx vite build
cd ../backend && pip install -r requirements.txt
python -m pytest                                  # 78 tests
ORBIT_DEMO=1 python -m uvicorn orbit.main:app --port 8765   # demo with sample e-mails
```

Then open http://127.0.0.1:8765. Without `ORBIT_DEMO=1`, sign in as `admin` / `admin123`; you will be asked to choose a new password.

## Build the Windows app

```powershell
powershell -ExecutionPolicy Bypass -File app\launcher\build_exe.ps1   # -> dist-desktop\ORBIT.exe
```

Rebuild the documents with `python docs/diagrams/make_diagrams.py`, `python docs/report/build_report.py` and `python docs/report/build_slides.py`.
