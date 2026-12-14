$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if (!(Test-Path .venv\Scripts\python.exe)) { py -3.12 -m venv .venv; if ($LASTEXITCODE) { throw 'Python 3.12 required' } }
& .venv\Scripts\python.exe -m pip install -r requirements.txt
if ($LASTEXITCODE) { throw 'Dependency installation failed' }
foreach ($cmd in @('ffmpeg','ffprobe','tesseract')) { if (!(Get-Command $cmd -ErrorAction SilentlyContinue)) { throw "Install $cmd and add it to PATH, or use Docker Desktop." } }
Write-Host 'Local LabCue: http://127.0.0.1:8000 (Ctrl+C to stop)'
& .venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8000
