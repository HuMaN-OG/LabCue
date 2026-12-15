"""Exercise the downloadable extended copy against decoded media."""

import hashlib
import io
import json
import threading
import time
import wave
from unittest.mock import patch

import numpy as np
import pytest
from fastapi.testclient import TestClient

import app
import exports
import extended
import media
import storage
from timeline import stamp
from tools.verify_extended import find_version, verify


def _wait(client, request):
    request.raise_for_status()
    url = "/api/jobs/" + request.json()["job_id"]
    for _ in range(600):
        state = client.get(url).json()
        if state["status"] not in {"queued", "running"}:
            return state
        time.sleep(0.05)
    pytest.fail("Extended render did not finish")


def _tone(text, path, rate):
    # Different frequency for each line. No network, provider or speech model.
    t = np.arange(10800) / 24000
    signal = 9000 * np.sin(2 * np.pi * (650 + 100 * int(text[-1])) * t)
    with wave.open(str(path), "wb") as wav:
        wav.setparams((1, 2, 24000, 0, "NONE", ""))
        wav.writeframes(signal.astype("<i2").tobytes())


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.setattr(app, "JOBS", tmp_path)
    monkeypatch.setattr(app, "JOB_STATES", {})
    with TestClient(app.app) as client:
        folder = app.new_job()
        media.ff(
            "-f",
            "lavfi",
            "-i",
            "testsrc2=s=160x96:r=24:d=5",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=330:duration=5:sample_rate=48000",
            "-c:v",
            "libx264",
            "-c:a",
            "aac",
            folder / "source.mp4",
        )
        cues = [
            {"at": t, "id": i, "text": f"Step < {i}", "review_status": "approved"}
            for i, t in enumerate([0.2, 0.2, 1.5, 3.0, 4.0, 5.0], 1)
        ]
        data = {
            "title": "Continuous soundtrack",
            "duration": 5.0,
            "mode": "offline",
            "cues": cues,
            "busy": [{"start": 0, "end": 5}],
            "phrases": [{"start": 0, "end": 5, "text": "Instructor > screen"}],
        }
        storage.save(folder, data)
        with patch("media.local_voice", side_effect=_tone):
            result = client.post(
                f"/api/{folder.name}/render", json={"cues": cues, "revision": data["revision"]}
            )
        result.raise_for_status()
        version = result.json()["version"]
        root = folder / version
        base = f"/api/{folder.name}/exports/{version}/"
        yield client, root, base, base + "extend?revision=" + str(result.json()["revision"])


def _digests(root):
    return {name: hashlib.sha256((root / name).read_bytes()).digest() for name in exports.FILES}


def _decode(path, *args):
    return media.run(["ffmpeg", "-v", "error", "-i", path, *args, "pipe:1"]).stdout


def _frequency(audio, start, end):
    signal = audio[round(start * 48000) : round(end * 48000)].astype(float)
    return np.argmax(abs(np.fft.rfft(signal))) * 48000 / len(signal)


def test_extended_decoded_audio_frames_captions_and_cache(project):
    api, root, base, url = project
    source_hashes = _digests(root)
    original = (root.parent / "project.json").read_bytes()
    assert api.get(base + "extended/extended.mp4").status_code == 404
    with (
        patch("app.Azure", side_effect=AssertionError),
        patch("media.local_voice", side_effect=AssertionError),
    ):
        state = _wait(api, api.post(url))
    assert state["status"] == "completed", state
    assert state["result"]["cached"] is False
    assert _digests(root) == source_hashes
    assert (root.parent / "project.json").read_bytes() == original
    meta = api.get(base + "extended/timing.json").json()
    assert meta["standard_lines"] == 0 and meta["extended_lines"] == 6
    assert [h["id"] for h in meta["holds"]] == list(range(1, 7))
    assert meta["holds"][0]["source_frame"] == meta["holds"][1]["source_frame"]
    assert meta["holds"][-1]["source_frame"] == 120
    assert api.get(base + "extended/mix.pcm").status_code == 404
    assert api.get(base + "extended/extended.mp4", headers={"Range": "bytes=0-15"}).status_code == 206
    assert api.get("/api/projects/" + root.parent.name).json()["latest_export"]["extended_ready"]
    vtt = api.get(base + "extended/extended.vtt").text
    # Adjacent holds may share a boundary. No zero-width caption belongs between them.
    cuts = {0, 120, *(h["source_frame"] for h in meta["holds"])}
    assert vtt.count("Instructor &gt; screen") == len(cuts) - 1
    for a, b in zip(sorted(cuts), sorted(cuts)[1:]):
        shift = sum(h["added_frames"] for h in meta["holds"] if h["source_frame"] <= a)
        assert f"{stamp((a + shift) / 24)} --> {stamp((b + shift) / 24)}\nInstructor &gt; screen" in vtt
    video = root / "extended" / "extended.mp4"
    audio = np.frombuffer(_decode(video, "-vn", "-ac", "1", "-ar", "48000", "-f", "s16le"), "<i2")

    def images(path):
        raw = _decode(path, "-an", "-pix_fmt", "gray", "-f", "rawvideo")
        return np.frombuffer(raw, "u1").reshape(-1, 96, 160).astype(float)

    source = images(root / "described.mp4")
    output = images(video)
    assert len(output) == meta["total_frames"] == 120 + 6 * 17
    assert abs(len(audio) / 48000 - len(output) / 24) < 1 / 24
    offset = 0
    previous = 0
    for hold in meta["holds"]:
        cut = hold["source_frame"]
        first = cut + offset
        last = first + hold["added_frames"]
        # Original tone resumes and each insertion has its own frequency.
        if first - previous >= 3:
            assert abs(_frequency(audio, previous / 24 + 0.02, first / 24 - 0.02) - 330) < 8
        assert abs(_frequency(audio, hold["start"], hold["end"]) - (650 + 100 * hold["id"])) < 4
        assert (
            f"{stamp(hold['start'])} --> {stamp(hold['end'])}\n[Audio description] Step &lt; {hold['id']}"
            in vtt
        )
        # Inspect every held picture, including the final frame and same-time holds.
        assert np.mean(abs(output[first:last] - source[cut - 1]), axis=(1, 2)).max() < 5
        if cut < len(source) and (hold["id"] == 6 or meta["holds"][hold["id"]]["source_frame"] > cut):
            assert np.mean(abs(output[last] - source[cut])) < 5
        offset += hold["added_frames"]
        previous = last
    with patch("extended._encode", side_effect=AssertionError):
        assert _wait(api, api.post(url))["result"]["cached"] is True
    assert api.delete("/api/projects/" + root.parent.name).status_code == 200
    assert api.get(base + "extended/timing.json").status_code == 404


def test_requires_current_revision_and_complete_inputs(project):
    api, root, base, url = project
    assert api.post(base + "extend").status_code == 422
    assert api.post(base + "extend?revision=0").status_code == 409
    assert api.post(url.replace(root.name, "f" * 32)).status_code == 409
    assert api.post(url, headers={"Origin": "https://example.org"}).status_code == 403
    (root / "pause-1.wav").unlink()
    assert api.post(url).status_code == 422
    assert not (root / "extended").exists()
    assert api.get(base + "described.mp4").status_code == 200
    with pytest.raises(media.MediaError, match="already fit"):
        extended.validate(root, {"cues": [{"start": 1}]})


def test_failure_and_cancellation_leave_standard_artifacts(project):
    api, root, base, url = project
    original = _digests(root)
    with patch("extended._encode", side_effect=OSError("private details")):
        failed = _wait(api, api.post(url))
    assert failed["status"] == "failed" and "private" not in failed["error"]
    assert not (root / ".extended-work").exists()
    started, resume = threading.Event(), threading.Event()

    def wait_for_cancel(*args):
        started.set()
        assert resume.wait(10)
        return []

    with patch("extended._assemble", side_effect=wait_for_cancel):
        job = api.post(url)
        try:
            assert started.wait(5)
            assert api.post(url).status_code == 429
            assert api.delete("/api/projects/" + root.parent.name).status_code == 409
            assert api.post("/api/jobs/" + job.json()["job_id"] + "/cancel").status_code == 200
        finally:
            resume.set()
        assert _wait(api, job)["status"] == "cancelled"
    assert _digests(root) == original
    assert not (root / ".extended-work").exists()
    assert api.get(base + "extended/extended.vtt").status_code == 404


def test_preserves_mixed_line_and_splits_only_spanning_captions():
    audio = io.BytesIO(bytes(72 * extended.FRAME_BYTES))
    mixed = [{"start": 0.5, "end": 1.6, "text": "First line"}]
    assert extended._cut(audio, 20, 30, [], mixed, 72) == 39
    holds = [{"source_frame": 48, "added_frames": 30}]
    rows = [
        {"start": 1, "end": 2, "text": "A"},
        {"start": 2, "end": 3, "text": "B"},
        {"start": 0, "end": 3, "text": "C"},
    ]
    shifted = list(extended._shift(rows, holds))
    assert [(row["text"], row["start"], row["end"]) for row in shifted] == [
        ("A", 1, 2),
        ("B", 3.25, 4.25),
        ("C", 0, 2),
        ("C", 3.25, 4.25),
    ]


def test_offline_verification_is_aggregate_and_detects_missing_caption(project, monkeypatch):
    api, root, _, url = project
    assert _wait(api, api.post(url))["status"] == "completed"
    monkeypatch.setenv("LABCUE_DATA_DIR", str(root.parent.parent))
    assert find_version(root.name[:8]) == root
    with pytest.raises(ValueError):
        find_version("../project")
    vtt = root / "extended" / "extended.vtt"
    vtt.write_text(vtt.read_text("utf8").replace("Step &lt; 3", "Wrong cue"), "utf8")
    result = verify(root)
    assert result["matching_inserted_captions"] == 5
    assert result["retained_audio_similarity"] > 0.95
    assert len(result["inserted_audio_similarities"]) == 6
    assert min(result["inserted_audio_similarities"]) > 0.95
    output = json.dumps(result)
    assert not any(word in output for word in ("Instructor", "Step", "Wrong cue", str(root), root.name))
