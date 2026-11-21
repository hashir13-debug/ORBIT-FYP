"""Uses Microsoft Word (if installed) to fill the table of contents / figure list
and save a PDF copy. Runs Word invisibly with a time limit."""
import sys
import threading
from pathlib import Path

DOCX = Path(__file__).resolve().parents[1] / "ORBIT_FYP_Report.docx"
PDF = DOCX.with_suffix(".pdf")
result = {}


def work():
    import pythoncom
    import win32com.client

    pythoncom.CoInitialize()
    word = win32com.client.DispatchEx("Word.Application")
    result["word"] = word
    word.Visible = False
    word.DisplayAlerts = 0
    try:
        d = word.Documents.Open(str(DOCX), False, False, False)
        for t in d.TablesOfContents:
            t.Update()
        for t in d.TablesOfFigures:
            t.Update()
        d.Fields.Update()
        d.Save()
        d.ExportAsFixedFormat(str(PDF), 17)  # wdExportFormatPDF
        result["pages"] = d.ComputeStatistics(2)
        d.Close(False)
        result["ok"] = True
    finally:
        word.Quit()


t = threading.Thread(target=work, daemon=True)
t.start()
t.join(240)
if t.is_alive():
    print("Word did not finish (a dialog may be open); skipped")
    sys.exit(1)
print("ok", result.get("pages"), "pages ->", PDF if result.get("ok") else "failed")
