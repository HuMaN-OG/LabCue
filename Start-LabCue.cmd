@echo off
setlocal
cd /d "%~dp0"
where docker >nul 2>&1
if errorlevel 1 (
  echo Install and start Docker Desktop, or use the Python instructions in README.md.
  pause
  exit /b 1
)
docker info >nul 2>&1
if errorlevel 1 (
  echo Start Docker Desktop and run this file again.
  pause
  exit /b 1
)
docker build -t labcue-local .
if errorlevel 1 goto failed
echo Open http://localhost:8000 in your browser when the server is ready.
echo Press Ctrl+C in this window to stop the app.
if exist ".env" (
  docker run --rm -v labcue-data:/app/data --env-file ".env" -p 127.0.0.1:8000:8000 labcue-local
) else (
  docker run --rm -v labcue-data:/app/data -p 127.0.0.1:8000:8000 labcue-local
)
if errorlevel 1 goto failed
exit /b 0
:failed
echo Read the error above. For a port conflict, close the earlier instance or use port 8001 as described in README.md.
pause
exit /b 1
