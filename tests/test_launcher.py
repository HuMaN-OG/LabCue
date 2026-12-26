"""PowerShell is available on GitHub's Ubuntu runner. No real Docker calls."""

import os
import shutil
import subprocess
import sys
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_windows_entry_points():
    cmd = (ROOT / "Start-LabCue.cmd").read_text()
    ps = (ROOT / "Start-LabCue.ps1").read_text()
    assert 'Start-LabCue.ps1" %*' in cmd and "docker" not in cmd
    assert (
        ps.index("Assert-LabCueDockerReady $dockerExe")
        < ps.index("Get-LabCueContainer $dockerExe")
        < ps.index("Assert-LabCuePort $dockerExe")
        < ps.index("build -t")
        < ps.index("stop $existing")
    )
    assert "rm -f" not in ps
    assert ps.index("Wait-LabCueReady") < ps.index("Start-Process")
    assert "127.0.0.1:" in ps
    assert "ValidateRange(1, 65535)" in ps


@pytest.fixture
def shell():
    shell = shutil.which("powershell.exe") or shutil.which("pwsh")
    if not shell and os.getenv("GITHUB_ACTIONS"):
        pytest.fail("Install PowerShell to run the launcher checks on CI")
    if not shell:
        pytest.skip("PowerShell required for launcher helper checks")
    return shell


@pytest.mark.parametrize("code", [0, 1])
def test_native_stderr_probe(shell, tmp_path, code):
    # A real native process writes to both streams on success and failure.
    # Python takes the literal Docker subcommand "info" as its script path.
    (tmp_path / "info").write_text(
        "import sys\nprint('raw daemon output')\nprint('raw pipe error', file=sys.stderr)\n"
        f"raise SystemExit({code})\n",
        encoding="utf8",
    )
    result = subprocess.run(
        [
            shell,
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            r"""
$ErrorActionPreference = 'Stop'
. $env:LABCUE_TEST_HELPERS
try {
    Assert-LabCueDockerReady $env:LABCUE_TEST_NATIVE
    Write-Output 'ready'
} catch {
    Write-Output $_.Exception.Message
}
if ($ErrorActionPreference -ne 'Stop') { throw 'Error preference leaked.' }
""",
        ],
        cwd=tmp_path,
        timeout=20,
        text=True,
        capture_output=True,
        check=True,
        env={
            **os.environ,
            "LABCUE_TEST_HELPERS": str(ROOT / "tools/launcher.ps1"),
            "LABCUE_TEST_NATIVE": sys.executable,
        },
    )
    assert not result.stderr
    assert result.stdout.strip() == (
        "Docker Desktop is not running. Start Docker Desktop and try again." if code else "ready"
    )


@pytest.mark.skipif(sys.platform != "win32", reason="Windows PowerShell 5.1 and cmd.exe")
def test_stopped_docker_entry_points(tmp_path):
    # Use the same executable lookup as the launcher, without invoking real Docker.
    program_files = tmp_path / "Program Files"
    docker = program_files / "Docker/Docker/resources/bin/docker.exe"
    docker.parent.mkdir(parents=True)
    calls = tmp_path / "calls.txt"
    subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", r"""
$ErrorActionPreference = 'Stop'
Add-Type -OutputType ConsoleApplication -OutputAssembly $env:STUB_EXE -TypeDefinition @'
public class Docker {
    public static int Main(string[] args) {
        System.IO.File.AppendAllText(System.Environment.GetEnvironmentVariable("STUB_LOG"),
                                    string.Join(" ", args) + System.Environment.NewLine);
        System.Console.Error.WriteLine("PRIVATE_PIPE_DIAGNOSTIC");
        return 1;
    }
}
'@
"""],
        env={**os.environ, "STUB_EXE": str(docker)},
        check=True,
        timeout=30,
    )
    # Windows process environment keys are case-insensitive, but a plain Python
    # dict can contain both PROGRAMFILES and ProgramFiles. Remove every spelling
    # before setting the temporary lookup paths so CreateProcess sees one value.
    env = dict(os.environ)
    for key in tuple(env):
        if key.casefold() in {"programfiles", "programfiles(x86)"}:
            del env[key]
    env.update(
        {
            "ProgramFiles": str(program_files),
            "ProgramFiles(x86)": str(program_files),
            "PATH": str(docker.parent) + os.pathsep + os.environ["PATH"],
            "STUB_LOG": str(calls),
            "DOCKER_HOST": "tcp://127.0.0.1:1",
        }
    )
    for command in (
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-File", "Start-LabCue.ps1"],
        ["cmd.exe", "/d", "/c", "Start-LabCue.cmd"],
    ):
        calls.write_text("")
        result = subprocess.run(
            command, cwd=ROOT, env=env, input="\r\n", text=True, capture_output=True, timeout=30
        )
        message = result.stdout + result.stderr
        assert result.returncode != 0
        assert calls.read_text().splitlines() == ["info"], message
        assert "Docker Desktop is not running. Start Docker Desktop" in " ".join(message.split())
        assert "NativeCommandError" not in message and "PRIVATE_PIPE_DIAGNOSTIC" not in message


def test_launcher_helpers(shell):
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
