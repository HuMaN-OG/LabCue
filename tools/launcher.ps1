# Helpers are isolated so the launcher can be tested without stopping a real app.
function Assert-LabCueDockerReady {
    param([string]$DockerExe)
    # Windows PowerShell 5.1 treats redirected native stderr as error records.
    # A stopped daemon is an expected failure. Keep this exception local to info.
    $previous = $ErrorActionPreference
    try {
        $ErrorActionPreference = 'Continue'
        & $DockerExe info 2>&1 | Out-Null
        $code = $LASTEXITCODE
    } catch {
        $code = -1
    } finally {
        $ErrorActionPreference = $previous
    }
    if ($code -ne 0) {
        throw 'Docker Desktop is not running. Start Docker Desktop and try again.'
    }
}

function Assert-LabCuePort {
    param([string]$DockerExe, [int]$Port, [string]$Existing)
    $listeners = [System.Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners()
    if ($listeners.Port -notcontains $Port) { return }
    if ($Existing) {
        $bindings = & $DockerExe port $Existing 8000/tcp
        if ($LASTEXITCODE -eq 0 -and @($bindings) -contains "127.0.0.1:$Port") { return }
    }
    throw "Port $Port is already in use. Stop the other process or pass a different -Port."
}

function Get-LabCueContainer {
    param([string]$DockerExe)
    $id = & $DockerExe ps -a --filter 'name=^/labcue-app$' --format '{{.ID}}'
    if ($LASTEXITCODE) { throw 'Failed to check existing containers.' }
    if (-not $id) { return }
    $image = & $DockerExe inspect --format '{{.Config.Image}}' $id
    if ($LASTEXITCODE -or $image -notin @('labcue-local', 'labcue-local:latest')) {
        throw 'The name labcue-app belongs to another image. No container was stopped.'
    }
    $mounts = & $DockerExe inspect --format '{{json .Mounts}}' $id
    if ($LASTEXITCODE) { throw 'Cannot verify the LabCue data volume.' }
    $saved = ($mounts | ConvertFrom-Json) | Where-Object { $_.Name -eq 'labcue-data' -and $_.Destination -eq '/app/data' }
    if (-not $saved) { throw 'Unexpected data mount. Check labcue-app before restarting it.' }
    return $id
}

function Wait-LabCueReady {
    param([int]$Port, [int]$Seconds = 20)
    $clock = [Diagnostics.Stopwatch]::StartNew()
    do {
        try {
            $resp = Invoke-WebRequest -Uri "http://127.0.0.1:$Port/api/health" -UseBasicParsing -TimeoutSec 2 -MaximumRedirection 0 -ErrorAction Stop
            if ($resp.StatusCode -eq 200) {
                $health = $resp.Content | ConvertFrom-Json
                if ($health.ok -is [bool] -and $health.ok) { return }
            }
        } catch {
            # Connection refused or incomplete JSON during server startup.
        }
        Start-Sleep -Milliseconds 500
    } while ($clock.Elapsed.TotalSeconds -lt $Seconds)
    throw "LabCue did not become healthy on port $Port. Check docker.exe logs labcue-app."
}
