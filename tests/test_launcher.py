"""PowerShell is available on GitHub's Ubuntu runner. No real Docker calls."""

import os
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_windows_entry_points():
    cmd = (ROOT / "Start-LabCue.cmd").read_text()
    ps = (ROOT / "Start-LabCue.ps1").read_text()
    assert 'Start-LabCue.ps1" %*' in cmd and "docker" not in cmd
    assert (
        ps.index("Assert-LabCuePort $dockerExe")
        < ps.index("build -t")
        < ps.index("stop $existing")
    )
    assert "rm -f" not in ps
    assert ps.index("Wait-LabCueReady") < ps.index("Start-Process")
    assert "127.0.0.1:" in ps
    assert "ValidateRange(1, 65535)" in ps


def test_launcher_helpers():
    import pytest

    shell = shutil.which("pwsh") or shutil.which("powershell.exe")
    if not shell and os.getenv("GITHUB_ACTIONS"):
        pytest.fail("Install PowerShell to run the launcher checks on CI")
    if not shell:
        pytest.skip("PowerShell required for launcher helper checks")
    subprocess.run(
        [
            shell,
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            r"""
$ErrorActionPreference = 'Stop'
[void][scriptblock]::Create((Get-Content -Raw Start-LabCue.ps1))
. ./tools/launcher.ps1
function Start-Sleep {}
function Invoke-WebRequest {
    $script:checks++
    return @{ StatusCode = 200; Content = $script:reply }
}
foreach ($reply in @('{"ok":false}', '{"ok":"false"}', '{}', 'invalid')) {
    $blocked = $false
    try { Wait-LabCueReady -Port 8000 -Seconds 0 } catch { $blocked = $true }
    if (-not $blocked) { throw 'Unhealthy response accepted.' }
}
$reply = '{"ok":true}'
Wait-LabCueReady -Port 8000 -Seconds 0
if ($checks -ne 5) { throw 'Expected five probes.' }
function Invoke-StubDocker {
    $global:LASTEXITCODE = 0
    if ($args[0] -eq 'ps') { return '123abc' }
    if ($args[0] -eq 'port') { return "127.0.0.1:$script:mapped" }
    if ($args[2] -eq '{{.Config.Image}}') { return $script:img }
    return '[{"Name":"labcue-data","Destination":"/app/data"}]'
}
$img = 'other-app'
$blocked = $false
try { Get-LabCueContainer Invoke-StubDocker } catch { $blocked = $true }
if (-not $blocked) { throw 'Unexpected image accepted.' }
$img = 'labcue-local'
if ((Get-LabCueContainer Invoke-StubDocker) -ne '123abc') { throw 'Unexpected ID.' }
$tcp = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback, 0)
try {
    $tcp.Start()
    $port = $tcp.LocalEndpoint.Port
    $mapped = 0
    $blocked = $false
    try { Assert-LabCuePort Invoke-StubDocker $port '123abc' } catch { $blocked = $true }
    if (-not $blocked) { throw 'Port collision missed.' }
    $mapped = $port
    Assert-LabCuePort Invoke-StubDocker $port '123abc'
} finally { $tcp.Stop() }
""",
        ],
        cwd=ROOT,
        check=True,
        timeout=30,
    )
