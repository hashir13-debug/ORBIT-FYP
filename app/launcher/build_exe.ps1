# Builds ORBIT.exe (Windows standalone). Run from the repository root:
#   powershell -ExecutionPolicy Bypass -File app\launcher\build_exe.ps1
$ErrorActionPreference = "Stop"
$root = Resolve-Path "$PSScriptRoot\..\.."
Push-Location "$root\app\frontend"
npm ci
npx vite build
Pop-Location
Push-Location "$root\app\backend"
pip install -r requirements.txt pyinstaller pystray pillow
pyinstaller --noconfirm --clean --onefile --windowed --name ORBIT `
  --icon "$root\app\launcher\orbit.ico" `
  --paths "$root\app\backend" `
  --add-data "$root\app\frontend\dist;frontend_dist" `
  --hidden-import win32timezone --hidden-import pythoncom --hidden-import win32com.client `
  --collect-submodules uvicorn --collect-submodules orbit --collect-data tzdata `
  --distpath "$root\dist-desktop" --workpath "$env:TEMP\orbit-build" --specpath "$env:TEMP\orbit-build" `
  "$root\app\launcher\orbit_desktop.py"
Pop-Location
Write-Host "Built: $root\dist-desktop\ORBIT.exe"
