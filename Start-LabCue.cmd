@echo off
setlocal
cd /d "%~dp0"
powershell.exe -NoProfile -File "%~dp0Start-LabCue.ps1" %*
if errorlevel 1 (
  echo LabCue could not start. Read the error above.
  pause
  exit /b 1
)
exit /b 0
