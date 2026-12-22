"""Filesystem-only publication checks, including a real open handle on Windows."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from bundles import SELECTOR, active_directory, publish


def _copy(path, video):
    path.mkdir(parents=True)
    (path / "extended.mp4").write_bytes(video)
    return path


def test_repair_during_playback(tmp_path):
    old = _copy(tmp_path / "extended", b"first")
    stage = _copy(tmp_path / ".extended-work" / "complete", b"second")
    with (old / "extended.mp4").open("rb") as reader:
        publish(tmp_path, stage)
        selected = active_directory(tmp_path)
        print("Open MP4 publication used", "selector" if selected != old else "rename")
        assert (selected / "extended.mp4").read_bytes() == b"second"
        assert reader.read() == b"first"


def test_locked_rename_and_interrupted_selector_swap(tmp_path, monkeypatch):
    old = _copy(tmp_path / "extended", b"first")
    stage = tmp_path / ".extended-work" / "complete"
    rename = Path.rename

    def locked(path, target):
        if path == old:
            raise PermissionError("In use")
        return rename(path, target)

    monkeypatch.setattr(Path, "rename", locked)
    publish(tmp_path, _copy(stage, b"second"))
    selected = active_directory(tmp_path)
    assert selected != old
    assert (old / "extended.mp4").read_bytes() == b"first"

    def interrupt(source, target):
        assert target == tmp_path / SELECTOR
        assert active_directory(tmp_path) == selected
        raise PermissionError("Cannot commit selector")

    with monkeypatch.context() as ctx:
        ctx.setattr(os, "replace", interrupt)
        with pytest.raises(PermissionError):
            publish(tmp_path, _copy(stage, b"third"))
    assert active_directory(tmp_path) == selected
    assert (selected / "extended.mp4").read_bytes() == b"second"
    publish(tmp_path, _copy(stage, b"fourth"))
    assert (active_directory(tmp_path) / "extended.mp4").read_bytes() == b"fourth"
    assert (selected / "extended.mp4").read_bytes() == b"second"


@pytest.mark.parametrize("content", [b"", b"../extended", b"a" * 33, b"g" * 32, b"\xff" * 32])
def test_bad_selector_never_reveals_prior_copy(tmp_path, content):
    _copy(tmp_path / "extended", b"prior")
    (tmp_path / SELECTOR).write_bytes(content)
    with pytest.raises(ValueError):
        active_directory(tmp_path)


def test_missing_generation_never_reveals_prior_copy(tmp_path):
    _copy(tmp_path / "extended", b"prior")
    (tmp_path / SELECTOR).write_bytes(b"0" * 32)
    assert not active_directory(tmp_path).exists()


@pytest.mark.parametrize("moment", ["before", "after"])
def test_worker_exit_at_commit_point(tmp_path, moment):
    # Only a disposable child exits. No exception handler or finally block runs.
    token = "a" * 32
    old = _copy(tmp_path / (".extended-copy-" + token), b"old")
    (tmp_path / SELECTOR).write_text(token, encoding="ascii")
    stage = tmp_path / ".extended-work" / "complete"
    _copy(stage, b"new")
    script = """
import os
import sys
from pathlib import Path
from bundles import publish, SELECTOR

root = Path(sys.argv[1])
replace = os.replace
def interrupt(source, target):
    assert target == root / SELECTOR
    if sys.argv[2] == 'after':
        replace(source, target)
    os._exit(70)

os.replace = interrupt
publish(root, root / '.extended-work' / 'complete')
"""
    child = subprocess.run(
        [sys.executable, "-c", script, str(tmp_path), moment],
        cwd=Path(__file__).resolve().parents[1],
        timeout=20,
        check=False,
    )
    assert child.returncode == 70
    expected = b"old" if moment == "before" else b"new"
    assert (active_directory(tmp_path) / "extended.mp4").read_bytes() == expected
    assert (old / "extended.mp4").read_bytes() == b"old"
    publish(tmp_path, _copy(stage, b"retry"))
    assert (active_directory(tmp_path) / "extended.mp4").read_bytes() == b"retry"
