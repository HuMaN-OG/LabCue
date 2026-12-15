@echo off
setlocal
cd /d "%~dp0"
set "DOCKER_EXE=%ProgramFiles%\Docker\Docker\resources\bin\docker.exe"
if not exist "%DOCKER_EXE%" (
  for /f "delims=" %%I in ('where docker.exe 2^>nul') do (
    set "DOCKER_EXE=%%I"
    goto :found_docker
  )
  echo Install and start Docker Desktop, or use Start-LabCue.ps1 -Native.
  pause
  exit /b 1
)
:found_docker
"%DOCKER_EXE%" info >nul 2>&1
if errorlevel 1 (
  echo Start Docker Desktop and run this file again.
  pause
  exit /b 1
)
"%DOCKER_EXE%" build -t labcue-local .
if errorlevel 1 goto failed
"%DOCKER_EXE%" rm -f labcue-app >nul 2>&1
echo Open http://127.0.0.1:8000 in your browser when the server is ready.
echo Press Ctrl+C in this window to stop the app.
if exist ".env" (
  "%DOCKER_EXE%" run --rm --name labcue-app -v labcue-data:/app/data --env-file ".env" -p 127.0.0.1:8000:8000 labcue-local
) else (
  "%DOCKER_EXE%" run --rm --name labcue-app -v labcue-data:/app/data -p 127.0.0.1:8000:8000 labcue-local
)
if errorlevel 1 goto failed
exit /b 0
:failed
echo Read the error above. For a port conflict, run: powershell -File Start-LabCue.ps1 -Port 8001
pause
exit /b 1
