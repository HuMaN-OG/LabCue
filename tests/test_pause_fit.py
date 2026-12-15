import shutil
import wave
from unittest.mock import Mock, patch

import pytest
from fastapi.testclient import TestClient

import app
import media
import storage
from timeline import fit_remaining, optimized_schedule, overlap_seconds


def test_retains_placed_rows_and_padding():
    protected = [{"start": 2.25, "end": 3.75}]
    original = optimized_schedule(
        [
            {"id": 1, "at": 0, "length": 2.2},
            {"id": 2, "at": 4, "length": 1, "importance": 3},
        ],
        protected,
        5,
    )
    assert original[0]["start"] is None
    shorter = Mock(return_value=1.99)
    placed = fit_remaining(original, protected, 5, shorten=shorter)
    shorter.assert_called_once()
    assert placed[0]["end"] == 1.99 and placed[1] == original[1]
    assert placed[0]["tempo_multiplier"] <= 1.2
    assert overlap_seconds(placed, protected) == 0
    assert original[0]["start"] is None


def test_refuses_optimistic_duration_and_impossible_gaps():
    cue = dict(at=0, length=2.1, id=1, start=None, end=None)
    shorter = Mock(return_value=2.00001)
    assert fit_remaining([cue], [], 2, shorten=shorter)[0]["start"] is None
    shorter.reset_mock()
    assert fit_remaining([cue], [], 2, rate=1.5, shorten=shorter)[0]["start"] is None
    assert fit_remaining([cue], [], 1, shorten=shorter)[0]["start"] is None
    assert fit_remaining([cue], [], 2, shorten=None)[0]["start"] is None
    shorter.assert_not_called()


@pytest.mark.parametrize("fit, expected", [(False, 0), (True, 1)])
def test_real_audio_fit_and_continuous_speech(tmp_path, monkeypatch, fit, expected):
    monkeypatch.setattr(app, "JOBS", tmp_path)
    with TestClient(app.app) as api:
        sample = api.post("/api/sample").json()
        job = sample["job"]
        folder = tmp_path / job
        data = app.record(folder)
        voice = tmp_path / "voice.wav"
        media.local_voice("Two green rows appear in the filtered table.", voice)
        length = media.voice_length(voice)
        at = data["cues"][0]["at"]
        data["phrases"] = []
        data["busy"] = [dict(start=at + length / 1.1 + 0.25, end=data["duration"])]
        storage.save(folder, data)
        payload = {
            "fit_pauses": fit,
            "cues": [
                {"id": 1, "text": "Two green rows appear in the filtered table."},
                {"id": 2, "text": "The class is speaking."},
            ],
        }
        with patch(
            "media.local_voice",
            side_effect=lambda text, path, rate: shutil.copyfile(voice, path),
        ) as synth:
            response = api.post(f"/api/{job}/render", json=payload)
            assert response.status_code == 200, response.text
            assert synth.call_count == 2
        result = response.json()
        base = f"/api/{job}/exports/{result['version']}/"
        report = api.get(base + "review.json").json()
        assert report["scheduler"]["original_narrated"] == 0
        assert report["scheduler"]["narrated"] == expected
        assert report["scheduler"]["detected_speech_overlap_seconds"] == 0
        assert result["cues"][1]["available_seconds"] == 0
        assert api.get(base + "pause-2.wav").content[:4] == b"RIFF"
        with wave.open(str(folder / result["version"] / "pause-2.wav")) as w:
            assert w.getnframes() > 0
        assert api.get(base + "cue-2.wav").status_code == 404
        assert api.get(base + "pause-2.wav.bak").status_code == 404
        if fit:
            assert api.get(base + "pause-1.wav").status_code == 404
        api.delete(f"/api/projects/{job}")
        assert api.get(base + "pause-2.wav").status_code == 404
