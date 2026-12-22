"""Exercise the downloadable extended copy against decoded media."""

import hashlib
import io
import json
import threading
import time
import wave
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest
from fastapi.testclient import TestClient

import app
import bundles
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


@pytest.mark.parametrize("damage", ["missing", "wrong_text", "wrong_time", "changed_video"])
def test_damaged_copy_is_hidden_and_repaired_locally(project, damage):
    api, root, base, url = project
    project_url = "/api/projects/" + root.parent.name
    original = _digests(root)
    draft = (root.parent / "project.json").read_bytes()
    assert _wait(api, api.post(url))["status"] == "completed"
    output = root / "extended"
    assert api.get(project_url).json()["latest_export"]["extended_ready"]
    with patch("extended.file_digest", side_effect=AssertionError("Range requests must reuse validation")):
        assert api.get(base + "extended/extended.mp4", headers={"Range": "bytes=8-15"}).status_code == 206
    if damage == "missing":
        (output / "extended.vtt").unlink()
    elif damage == "wrong_text":
        vtt = output / "extended.vtt"
        vtt.write_text(vtt.read_text("utf8").replace("Step &lt; 2", "Step &lt; 9"), "utf8")
    elif damage == "wrong_time":
        manifest = output / "timing.json"
        info = json.loads(manifest.read_text("utf8"))
        info["holds"][2]["start"] += 0.125
        manifest.write_text(json.dumps(info), "utf8")
    else:
        video = output / "extended.mp4"
        content = video.read_bytes()
        video.write_bytes(content[:-1] + bytes([content[-1] ^ 1]))
    damaged = {p.name: p.read_bytes() for p in output.iterdir()}
    latest = api.get(project_url).json()["latest_export"]
    assert not latest["extended_ready"] and latest["extended_issue"] == "incomplete"
    assert "extended_timing" not in latest
    for name in extended.FILES:
        assert api.get(base + "extended/" + name).status_code == 404
    assert api.post(base + "extend?revision=0").status_code == 409
    with patch("media.local_voice", side_effect=AssertionError), patch("app.Azure", side_effect=AssertionError):
        repaired = _wait(api, api.post(url))
    assert repaired["status"] == "completed" and repaired["result"]["cached"] is False
    backup, = root.glob(".extended-prior-*")
    assert {p.name: p.read_bytes() for p in backup.iterdir()} == damaged
    assert api.get(base + backup.name + "/timing.json").status_code == 404
    assert _digests(root) == original
    assert (root.parent / "project.json").read_bytes() == draft
    assert verify(root)["matching_inserted_captions"] == 6
    extended._checked_copy.cache_clear()
    assert _wait(api, api.post(url))["result"]["cached"]


def test_publish_failure_restores_damaged_copy(tmp_path, monkeypatch):
    old = tmp_path / "extended"
    old.mkdir()
    (old / "extended.vtt").write_text("Manual work", "utf8")
    staging = tmp_path / "complete"
    staging.mkdir()
    rename = Path.rename

    def fail_publication(path, target):
        if path == staging:
            raise OSError("Could not publish")
        return rename(path, target)

    monkeypatch.setattr(Path, "rename", fail_publication)
    with pytest.raises(OSError):
        extended._publish(tmp_path, staging)
    assert (old / "extended.vtt").read_text("utf8") == "Manual work"
    assert not list(tmp_path.glob(".extended-prior-*"))


def test_truncated_narration_and_invalid_review_do_not_start_a_job(project):
    api, root, base, url = project
    for name in ("pause-1.wav", "review.json"):
        path = root / name
        original = path.read_bytes()
        path.write_bytes(original[:-100])
        result = api.get("/api/projects/" + root.parent.name).json()["latest_export"]
        assert result["extended_issue"] == "missing_source"
        assert api.post(url).status_code == 422
        assert not (root / ".extended-work").exists()
        path.write_bytes(original)
    assert api.get(base + "described.mp4").status_code == 200


def test_incomplete_soundtrack_is_not_replaced_with_silence(project):
    api, root, _, url = project
    # Simulate a damaged standard MP4. Retain all five seconds of video but
    # only the first second of audio. No new extended copy should be published.
    media.ff(
        "-i", root.parent / "source.mp4", "-map", "0:v", "-map", "0:a",
        "-c:v", "copy", "-af", "atrim=duration=1", "-c:a", "aac", root / "described.mp4",
    )
    original = _digests(root)
    failed = _wait(api, api.post(url))
    assert failed["status"] == "failed" and "Incomplete standard audio" in failed["error"]
    assert not (root / "extended").exists() and not (root / ".extended-work").exists()
    assert _digests(root) == original


def test_legacy_copy_reopens_and_new_clock_shifts_already_mixed_lines(project):
    api, root, _, _ = project
    folder = root.parent
    data = app.record(folder)
    data["busy"] = data["phrases"] = [{"start": 0, "end": 1, "text": "Instructor"}]
    data["mode"] = "manual"
    storage.save(folder, data)
    # Two holds before a mixed line, a third at the end. Use the real audio mixer.
    with patch("media.local_voice", side_effect=_tone):
        result = api.post(f"/api/{folder.name}/render", json={"cues": data["cues"]}).json()
    root = folder / result["version"]
    base = f"/api/{folder.name}/exports/{root.name}/"
    url = base + "extend?revision=" + str(result["revision"])
    assert _wait(api, api.post(url))["status"] == "completed"
    manifest = root / "extended/timing.json"
    info = json.loads(manifest.read_text("utf8"))
    assert info["video_sha256"] == hashlib.sha256((root / "extended/extended.mp4").read_bytes()).hexdigest()
    del info["video_sha256"]
    manifest.write_text(json.dumps(info), "utf8")
    latest = api.get("/api/projects/" + folder.name).json()["latest_export"]
    timing = latest["extended_timing"]
    lines = {line["id"]: line for line in timing["lines"]}
    assert list(lines) == [1, 2, 3, 4, 5, 6]
    assert [h["id"] for h in info["holds"]] == [1, 2, 6]
    assert lines[1]["start"] == info["holds"][0]["start"]
    assert lines[3]["start"] == pytest.approx(1.5 + 34 / 24)
    assert lines[6]["end"] < timing["duration"] == info["total_frames"] / 24
    captions = api.get(base + "extended/extended.vtt").text
    for line in lines.values():
        assert f"{stamp(line['start'])} --> {stamp(line['end'])}\n[Audio description] Step &lt; {line['id']}" in captions
    assert _wait(api, api.post(url))["result"]["cached"]
    manifest.write_text("incomplete", "utf8")
    assert api.get(base + "extended/extended.mp4").status_code == 404


def test_repair_locked_video_survives_reopen_and_serves_one_copy(project, monkeypatch):
    api, root, base, url = project
    original = _digests(root)
    draft = (root.parent / "project.json").read_bytes()
    assert _wait(api, api.post(url))["status"] == "completed"
    old = root / "extended"
    (old / "extended.vtt").unlink()
    rename = Path.rename

    def locked(path, target):
        if path == old:
            raise PermissionError("Video in use")
        return rename(path, target)

    monkeypatch.setattr(Path, "rename", locked)
    with (old / "extended.mp4").open("rb") as reader:
        repaired = _wait(api, api.post(url))
        assert repaired["status"] == "completed"
        assert reader.read() == (old / "extended.mp4").read_bytes()
    assert not (old / "extended.vtt").exists()
    extended._checked_copy.cache_clear()
    fresh = bundles.active_directory(root)
    assert fresh != old
    for name in extended.FILES:
        assert api.get(base + "extended/" + name).content == (fresh / name).read_bytes()
        assert api.get(base + fresh.name + "/" + name).status_code == 404
    monkeypatch.setenv("LABCUE_DATA_DIR", str(root.parent.parent))
    assert verify(find_version(root.name[:8]))["captions_match"]
    assert _wait(api, api.post(url))["result"]["cached"]
    assert _digests(root) == original
    assert (root.parent / "project.json").read_bytes() == draft
    (root / ".extended-active").write_text("../extended", encoding="ascii")
    assert api.get(base + "extended/extended.mp4").status_code == 404
    assert api.get("/api/projects/" + root.parent.name).json()["latest_export"]["extended_issue"] == "incomplete"
    assert _wait(api, api.post(url))["status"] == "completed"
    assert bundles.active_directory(root) != fresh


def test_swapped_equal_length_narration_never_plays_under_wrong_caption(project):
    api, root, base, url = project
    expected = (root / "pause-1.wav").read_bytes()
    other = (root / "pause-2.wav").read_bytes()
    assert len(expected) == len(other) and expected != other
    assert api.get(base + "pause-1.wav").content == expected
    (root / "pause-1.wav").write_bytes(other)
    assert api.get(base + "pause-1.wav").status_code == 404
    assert api.get(base + "pause-2.wav").content == other
    assert api.get("/api/projects/" + root.parent.name).json()["latest_export"]["extended_issue"] == "missing_source"
    assert api.post(url).status_code == 422
    assert api.get(base + "described.mp4").status_code == 200


def test_legacy_narration_without_digest_still_plays_and_extends(project):
    api, root, base, _ = project
    folder = root.parent
    path = root / "review.json"
    report = json.loads(path.read_text("utf8"))
    data = app.record(folder)
    for rows in (report["cues"], data["latest_export"]["cues"]):
        for row in rows:
            row.pop("pause_sha256")
    path.write_text(json.dumps(report), encoding="utf8")
    storage.save(folder, data)
    assert api.get(base + "pause-1.wav", headers={"Range": "bytes=0-3"}).content == b"RIFF"
    assert _wait(api, api.post(base + "extend?revision=" + str(data["revision"])))["status"] == "completed"
    assert verify(root)["captions_match"]


def test_saved_voice_change_does_not_destroy_a_verified_video(project):
    api, root, base, url = project
    assert _wait(api, api.post(url))["status"] == "completed"
    (root / "pause-1.wav").write_bytes((root / "pause-2.wav").read_bytes())
    assert api.get(base + "pause-1.wav").status_code == 404
    with pytest.raises(ValueError, match="Saved narration changed"):
        verify(root)
    assert api.get(base + "extended/extended.mp4").status_code == 200
    assert _wait(api, api.post(url))["result"]["cached"]


def test_voice_change_after_queue_check_stops_before_publication(project):
    _, root, _, _ = project
    original = _digests(root)
    data = app.record(root.parent)

    def edit_after_validation(step, _message):
        if step == 1:
            (root / "pause-1.wav").write_bytes((root / "pause-2.wav").read_bytes())

    with pytest.raises(media.MediaError, match="Saved narration changed"):
        extended.build(root, data, edit_after_validation)
    assert not (root / ".extended-work").exists()
    assert not (root / "extended").exists()
    assert _digests(root) == original
