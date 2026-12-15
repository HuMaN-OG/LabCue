param(
    [int]$Port = 8000,
    [switch]$Native
)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

if ($Native) {
    if (!(Test-Path .venv\Scripts\python.exe)) {
        if (Get-Command py -ErrorAction SilentlyContinue) {
            py -3.12 -m venv .venv
        } else {
            python -m venv .venv
        }
        if ($LASTEXITCODE) { throw 'Python 3.12+ required for native mode.' }
    }
    & .venv\Scripts\python.exe -m pip install -r requirements.txt
    if ($LASTEXITCODE) { throw 'Dependency installation failed.' }
    foreach ($cmd in @('ffmpeg', 'ffprobe', 'tesseract')) {
        if (!(Get-Command $cmd -ErrorAction SilentlyContinue)) {
            throw "Install $cmd and add it to PATH, or run without -Native to use Docker."
        }
    }
    Write-Host "Native LabCue: http://127.0.0.1:$Port (Ctrl+C to stop)"
    & .venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port $Port
    exit 0
}

# Resolve docker.exe explicitly so a zero-byte C:\Windows\System32\docker file never shadows it.
$dockerExe = @(
    "$env:ProgramFiles\Docker\Docker\resources\bin\docker.exe",
    "${env:ProgramFiles(x86)}\Docker\Docker\resources\bin\docker.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1

if (-not $dockerExe) {
    $cmd = Get-Command docker.exe -ErrorAction SilentlyContinue
    if ($cmd) { $dockerExe = $cmd.Source }
}
if (-not $dockerExe) {
    throw 'Docker Desktop (docker.exe) not found. Install Docker Desktop or run with -Native.'
}

& $dockerExe info 2>&1 | Out-Null
if ($LASTEXITCODE) {
    throw 'Docker Desktop is not running. Start Docker Desktop and try again.'
}

# Check port availability before removing any container or building the image.
$existingOnPort = & $dockerExe ps --filter 'name=^/labcue-app$' --filter "publish=$Port" --format '{{.Names}}' 2>$null
$inUse = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
if ($inUse -and -not $existingOnPort) {
    throw "Port $Port is already in use. Stop the other process or pass -Port 8001."
}

Write-Host 'Building labcue-local Docker image...'
& $dockerExe build -t labcue-local .
if ($LASTEXITCODE) { throw 'Docker image build failed.' }

$existingContainer = & $dockerExe ps -a --filter 'name=^/labcue-app$' --format '{{.Names}}' 2>$null
if ($existingContainer) {
    & $dockerExe rm -f labcue-app | Out-Null
}

$runArgs = @('run', '-d', '--rm', '--name', 'labcue-app', '-v', 'labcue-data:/app/data', '-p', "127.0.0.1:${Port}:8000")
if (Test-Path .env) {
    $runArgs += @('--env-file', '.env')
}
$runArgs += 'labcue-local'

& $dockerExe @runArgs | Out-Null
if ($LASTEXITCODE) { throw 'Failed to start labcue-app container.' }

$ready = $false
for ($i = 0; $i -lt 40; $i++) {
    try {
        $resp = Invoke-WebRequest -Uri "http://127.0.0.1:$Port/api/health" -UseBasicParsing -TimeoutSec 2 -ErrorAction Stop
        if ($resp.StatusCode -eq 200) {
            $ready = $true
            break
        }
    } catch {
        Start-Sleep -Milliseconds 500
    }
}
if (-not $ready) {
    Write-Warning "Container started, but /api/health did not respond within 20s. Check logs with: `"$dockerExe`" logs labcue-app"
}

Write-Host "LabCue is running at http://127.0.0.1:$Port"
Write-Host "Stop with: `"$dockerExe`" stop labcue-app"
Start-Process "http://127.0.0.1:$Port"
