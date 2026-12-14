import csv
import io
import wave
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient

import app
import engine
import media
from azure_services import Azure, ServiceError
from vision import Vision

SAMPLE = Path(__file__).resolve().parents[1] / "demo"


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setattr(app, "JOBS", tmp_path)
    for key in (
        "LABCUE_CLOUD_CONSENT",
        "LABCUE_SPEECH_F0_CONFIRMED",
        "LABCUE_VISION_F0_CONFIRMED",
        "LABCUE_FOUNDRY_APPROVED",
        "LABCUE_WHISPER_MODEL",
        "LABCUE_MAX_SECONDS",
    ):
        monkeypatch.delenv(key, raising=False)
    with TestClient(app.app) as client:
        yield client


def test_example_is_read_only_until_saved(api, tmp_path):
    for _ in range(2):
        example = api.get("/api/example").json()
        assert (
            example["job"] == "example"
            and max(example["peaks"]) == 100
            and min(example["peaks"]) == 0
        )
        assert len(example["peaks"]) == 480
    assert list(tmp_path.iterdir()) == []
    assert (
        api.get(
            "/api/example/media/source.mp4", headers={"Range": "bytes=0-31"}
        ).status_code
        == 206
    )
    assert api.get("/api/example/media/project.json").status_code == 404
    assert api.delete("/api/projects/example").status_code == 404
    assert api.get("/api/projects").json() == []


def test_noop_save_and_stale_revision(api):
    data = api.post("/api/sample").json()
    job = data["job"]
    url = f"/api/projects/{job}/review"
    row = {"id": 1, "text": "Two records remain.", "review_status": "approved"}
    edit = {"revision": data["revision"], "cues": [row]}
    saved = api.put(url, json=edit).json()
    assert saved["revision"] > data["revision"]
    assert api.put(url, json=edit).status_code == 409
    out = f"/api/{job}/render"
    assert api.post(out, json=edit).status_code == 409
    assert (
        api.post(out, json={"cues": [], "revision": saved["revision"]}).status_code
        == 409
    )
    result = api.post(out, json={"cues": [row], "revision": saved["revision"]}).json()
    unchanged = api.put(
        url, json={"cues": [row], "revision": result["revision"]}
    ).json()
    assert unchanged["latest_export"]["version"] == result["version"]
    assert unchanged["revision"] == result["revision"]
    row.update(text="Updated view.", review_status="pending")
    updated = api.put(url, json={"cues": [row], "revision": result["revision"]}).json()
    assert "latest_export" not in updated and "scheduler" not in updated


def test_add_cue_and_correct_transcript(api):
    project = api.post("/api/sample").json()
    job = project["job"]
    base = f"/api/projects/{job}"
    request = {
        "cues": [],
        "revision": project["revision"],
        "add_at": 7.5,
        "transcript": ["Filtered records.", "Export the list.", "Done."],
    }
    result = api.put(base + "/review", json=request).json()
    assert [c["at"] for c in result["cues"]] == [4, 7.5, 11, 19]
    cue = result["cues"][1]
    assert (
        cue["review_status"] == "pending"
        and cue["text"] == ""
        and cue["provider"] == "reviewer"
    )
    for key in ("before", "after"):
        assert api.get(f"/api/{job}/media/{cue[key]}").content.startswith(b"\xff\xd8")
    assert api.get(base).json()["phrases"][0]["text"] == "Filtered records."
    assert result["phrases"][1]["start"] == project["phrases"][1]["start"]
    for fields in (
        {"add_at": -1},
        {"add_at": 24},
        {"add_at": 7.5},
        {"transcript": ["missing"]},
        {"transcript": [" ", "b", "c"]},
    ):
        assert api.put(base + "/review", json={"cues": [], **fields}).status_code == 422
    assert api.get(base).json() == result


def test_preview_real_local_audio(api, tmp_path):
    with patch(
        "httpx.HTTPTransport.handle_request",
        side_effect=AssertionError("Cloud request"),
    ):
        out = api.post("/api/preview", json={"text": "The settings panel opens."})
        assert out.status_code == 200 and out.headers["content-type"] == "audio/wav"
        with wave.open(io.BytesIO(out.content)) as sound:
            assert (
                abs(
                    float(out.headers["x-voice-seconds"])
                    - sound.getnframes() / sound.getframerate()
                )
                < 0.001
            )
        assert list(tmp_path.iterdir()) == []
    for line in ("  ", "x" * 241, "bad\0text"):
        assert api.post("/api/preview", json={"text": line}).status_code == 422


def test_exports_use_actual_schedule_and_safe_text(api):
    data = api.post("/api/sample").json()
    job = data["job"]
    edit = {
        "cues": [{"id": 2, "text": "  =1+1", "review_status": "approved"}],
        "transcript": ["<b>Intro</b>", "Export the view.", "Done."],
    }
    saved = api.put(f"/api/projects/{job}/review", json=edit).json()
    out = api.post(
        f"/api/{job}/render", json={"cues": edit["cues"], "revision": saved["revision"]}
    ).json()
    base = f"/api/{job}/exports/{out['version']}/"
    assert out["cues"][0]["start"] == 11.19
    assert "00:00:11.190 Audio description" in api.get(base + "transcript.txt").text
    assert (
        list(csv.reader(io.StringIO(api.get(base + "events.csv").text)))[2][3]
        == "'=1+1"
    )
    for name in ("report.html", "captions.vtt", "captions.srt"):
        assert "&lt;b&gt;Intro&lt;/b&gt;" in api.get(base + name).text
    assert "latest_export" not in api.get(base + "review.json").json()


def test_real_speech_or_explicit_unavailability(tmp_path):
    audio = tmp_path / "speech.wav"
    media.ff("-i", SAMPLE / "source.mp4", "-vn", "-ar", "16000", "-ac", "1", audio)
    phrases, provider = engine.transcribe(audio, media.audible_spans(audio, 24), 24)
    if provider.startswith("unavailable"):
        import os

        if os.getenv("LABCUE_REQUIRE_ASR") == "yes":
            pytest.fail(provider)
        pytest.skip(provider)
    assert len(phrases) >= 2 and all(
        p["text"] and 0 <= p["start"] < p["end"] <= 24 for p in phrases
    )


def test_provider_failure_does_not_invent_text(tmp_path):
    with patch("engine.subprocess.run", side_effect=FileNotFoundError):
        cues = engine.annotate(
            [{"id": 1, "at": 4, "before": "before-1.jpg", "after": "after-1.jpg"}],
            [],
            SAMPLE,
        )
    assert (
        "ocr_error" in cues[0]
        and cues[0]["classification"] == "uncertain"
        and cues[0]["text"] == ""
    )
    with patch("media.run", side_effect=media.MediaError("ASR unavailable")):
        phrases, provider = engine.transcribe(
            tmp_path / "speech.wav", [{"start": 1, "end": 2}], 5
        )
    assert phrases == [] and provider.startswith("unavailable")


def test_config_is_validated_without_requests(api, monkeypatch):
    for key in (
        "LABCUE_CLOUD_CONSENT",
        "LABCUE_VISION_F0_CONFIRMED",
        "LABCUE_SPEECH_F0_CONFIRMED",
        "LABCUE_FOUNDRY_APPROVED",
    ):
        monkeypatch.setenv(key, "yes")
    for key in (
        "AZURE_SPEECH_KEY",
        "AZURE_VISION_KEY",
        "AZURE_OPENAI_API_KEY",
        "AZURE_OPENAI_DEPLOYMENT",
    ):
        monkeypatch.setenv(key, "temporary-test-placeholder")
    monkeypatch.setenv("AZURE_SPEECH_REGION", "bad region")
    monkeypatch.setenv(
        "AZURE_VISION_ENDPOINT", "https://a.cognitiveservices.azure.com:wrong"
    )
    monkeypatch.setenv("AZURE_OPENAI_ENDPOINT", "https://other.example")
    with patch(
        "httpx.HTTPTransport.handle_request",
        side_effect=AssertionError("Unexpected request"),
    ):
        status = api.get("/api/status")
        assert not any(
            status.json()[k]
            for k in ("configured", "speech_available", "vision_available")
        )
        assert "temporary-test-placeholder" not in status.text
        assert api.post("/api/hybrid?ocr=azure", content=b"bad").status_code == 503
        monkeypatch.setenv("AZURE_SPEECH_REGION", "centralindia")
        monkeypatch.setenv(
            "AZURE_VISION_ENDPOINT", "https://demo.cognitiveservices.azure.com/"
        )
        monkeypatch.setenv("AZURE_OPENAI_ENDPOINT", "https://demo.openai.azure.com/")
        ready = api.get("/api/status").json()
        assert all(
            ready[k] for k in ("configured", "speech_available", "vision_available")
        )
        assert not ready["live_verified"]


def test_vision_mock_validates_response_and_consent(tmp_path, monkeypatch):
    monkeypatch.setenv(
        "AZURE_VISION_ENDPOINT", "https://demo.cognitiveservices.azure.com"
    )
    monkeypatch.setenv("AZURE_VISION_KEY", "fixture")
    monkeypatch.setenv("LABCUE_CLOUD_CONSENT", "no")
    calls = []

    def read(req):
        calls.append(req)
        assert req.url.params["features"] == "read" and req.content.startswith(
            b"\xff\xd8"
        )
        return httpx.Response(
            200,
            json={"readResult": {"blocks": [{"lines": [{"text": "Needs review"}]}]}}
            if len(calls) == 1
            else {},
        )

    vision = Vision(tmp_path, httpx.MockTransport(read))
    with pytest.raises(ServiceError):
        vision.read(SAMPLE / "after-1.jpg")
    assert not calls
    monkeypatch.setenv("LABCUE_CLOUD_CONSENT", "yes")
    monkeypatch.setenv("LABCUE_VISION_F0_CONFIRMED", "yes")
    assert vision.read(SAMPLE / "after-1.jpg") == ["Needs review"]
    with pytest.raises(ServiceError):
        vision.read(SAMPLE / "after-2.jpg")
    assert len(calls) == 2


def test_invalid_foundry_generation_rejected(monkeypatch):
    monkeypatch.setenv("AZURE_OPENAI_ENDPOINT", "https://demo.openai.azure.com")
    monkeypatch.setenv("AZURE_OPENAI_DEPLOYMENT", "fixture")
    monkeypatch.setenv("AZURE_OPENAI_API_KEY", "fixture")

    def reply(req):
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": '{"cues":[{"id":1,"text":"one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen"}]}'
                        }
                    }
                ]
            },
        )

    with pytest.raises(ServiceError, match="unreadable"):
        Azure(httpx.MockTransport(reply), providers=("foundry",)).describe(
            [{"id": 1, "at": 4, "before": "before-1.jpg", "after": "after-1.jpg"}],
            [],
            SAMPLE,
        )


def test_local_guardrails_and_validation(api, monkeypatch):
    assert (
        api.get("/api/status", headers={"Host": "outside.example"}).status_code == 400
    )
    assert (
        api.post("/api/sample", headers={"Origin": "https://testserver"}).status_code
        == 403
    )
    assert "frame-ancestors 'none'" in api.get("/").headers["content-security-policy"]
    assert (
        api.post(
            "/api/preview", headers={"content-length": "3000000"}, content=b"{}"
        ).status_code
        == 413
    )
    monkeypatch.setenv("LABCUE_MAX_SECONDS", "bad")
    assert api.get("/api/status").status_code == 422
