param(
    [ValidateRange(1, 65535)][int]$Port = 8000,
    [switch]$Native
)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
. (Join-Path $PSScriptRoot "tools/launcher.ps1")

if ($Native) {
    Assert-LabCuePort -Port $Port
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
    exit $LASTEXITCODE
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

$existing = Get-LabCueContainer $dockerExe
Assert-LabCuePort $dockerExe $Port $existing

Write-Host 'Building labcue-local Docker image...'
& $dockerExe build -t labcue-local .
if ($LASTEXITCODE) { throw 'Docker image build failed.' }

# A port or container can change during a long image build. Act on the
# verified ID only. Never delete the data volume or force-remove by name.
if ((Get-LabCueContainer $dockerExe) -ne $existing) { throw 'Container changed during build. Retry.' }
Assert-LabCuePort $dockerExe $Port $existing
if ($existing) {
    & $dockerExe stop $existing | Out-Null
    if ($LASTEXITCODE) { throw 'Could not stop the previous LabCue container.' }
    if ((Get-LabCueContainer $dockerExe) -eq $existing) {
        & $dockerExe rm $existing | Out-Null
        if ($LASTEXITCODE) { throw 'Could not remove the stopped container.' }
    }
}

$runArgs = @('run', '-d', '--rm', '--name', 'labcue-app', '-v', 'labcue-data:/app/data', '-p', "127.0.0.1:${Port}:8000")
if (Test-Path .env) {
    $runArgs += @('--env-file', '.env')
}
$runArgs += 'labcue-local'

& $dockerExe @runArgs | Out-Null
if ($LASTEXITCODE) { throw 'Failed to start labcue-app container.' }

Wait-LabCueReady -Port $Port

Write-Host "LabCue is running at http://127.0.0.1:$Port"
Write-Host "Stop with: `"$dockerExe`" stop labcue-app"
Start-Process "http://127.0.0.1:$Port"
