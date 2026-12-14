import json
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

import app
import media
from azure_services import Azure, ServiceError
from cloud_guard import Guard
from timeline import optimized_schedule, overlap_seconds


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setattr(app, "JOBS", tmp_path)
    for key in (
        "LABCUE_CLOUD_CONSENT",
        "LABCUE_SPEECH_F0_CONFIRMED",
        "LABCUE_FOUNDRY_APPROVED",
        "LABCUE_WHISPER_MODEL",
        "LABCUE_VISION_F0_CONFIRMED",
    ):
        monkeypatch.delenv(key, raising=False)
    with TestClient(app.app) as c:
        yield c


SAMPLE = Path(__file__).resolve().parents[1] / "demo/source.mp4"


def test_real_offline_workflow(api, tmp_path):
    with patch(
        "httpx.HTTPTransport.handle_request",
        side_effect=AssertionError("Unexpected network call"),
    ):
        r = api.post(
            "/api/offline?title=Offline%20tutorial", content=SAMPLE.read_bytes()
        )
        assert r.status_code == 200, r.text
        d = r.json()
        assert [e["at"] for e in d["cues"]] == [4, 11, 19]
        assert d["providers"]["tts"] == "local"
        assert all(e["before"] and e["after"] and e["reason"] for e in d["cues"])
        j = d["job"]
        assert api.get("/api/projects").json()[0]["job"] == j
        cues = [
            {"id": e["id"], "text": "Review the changed screen."} for e in d["cues"]
        ]
        review = [
            {**x, "review_status": "approved" if x["id"] != 3 else "rejected"}
            for x in cues
        ]
        assert (
            api.put(f"/api/projects/{j}/review", json={"cues": review}).status_code
            == 200
        )
        assert (
            api.get(f"/api/projects/{j}").json()["cues"][2]["review_status"]
            == "rejected"
        )
        out = api.post(f"/api/{j}/render", json={"cues": cues[:2]})
        assert out.status_code == 200, out.text
        o = out.json()
        assert all(x["start"] is not None for x in o["cues"])
        base = f"/api/{j}/exports/{o['version']}"
        for f in (
            "described.mp4",
            "captions.vtt",
            "captions.srt",
            "transcript.txt",
            "events.csv",
            "review.json",
            "report.html",
        ):
            assert api.get(base + "/" + f).status_code == 200
        report = api.get(base + "/review.json").json()
        assert report["scheduler"]["detected_speech_overlap_seconds"] == 0
        path = tmp_path / j / o["version"] / "described.mp4"
        probe = json.loads(
            subprocess.check_output(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-show_format",
                    "-show_streams",
                    "-of",
                    "json",
                    str(path),
                ]
            )
        )
        assert abs(float(probe["format"]["duration"]) - 24) < 0.1
        assert {s["codec_type"] for s in probe["streams"]} == {"audio", "video"}
        with TestClient(app.app) as new_client:
            assert (
                new_client.get(f"/api/projects/{j}").json()["latest_export"]["version"]
                == o["version"]
            )
        assert api.delete(f"/api/projects/{j}").status_code == 200
        assert not (tmp_path / j).exists()


def test_no_audio_static_video(api, tmp_path):
    video = tmp_path / "static.mov"
    media.ff(
        "-f",
        "lavfi",
        "-i",
        "color=blue:s=320x180:r=12",
        "-t",
        "2",
        "-c:v",
        "libx264",
        "-threads",
        "2",
        video,
    )
    r = api.post("/api/offline", content=video.read_bytes())
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["cues"] == [] and d["coverage"]["spoken_percent"] is None
    assert api.post(f"/api/{d['job']}/render", json={"cues": []}).status_code == 200


def test_cloud_off_by_default(api):
    assert api.post("/api/hybrid?stt=azure", content=b"bad").status_code == 503
    assert api.post("/api/hybrid?ocr=azure", content=b"bad").status_code == 503
    assert api.post("/api/analyze", content=b"bad").status_code == 503


def test_guard_persistent_budget_cache(tmp_path, monkeypatch):
    monkeypatch.setenv("LABCUE_CLOUD_CONSENT", "yes")
    monkeypatch.setenv("LABCUE_SPEECH_F0_CONFIRMED", "yes")
    import cloud_guard

    monkeypatch.setitem(cloud_guard.LIMITS, "tts", 2)
    guard = Guard(tmp_path)
    assert guard.call("tts", 2, b"x", lambda: b"cached") == b"cached"
    assert (
        Guard(tmp_path).call("tts", 2, b"x", lambda: pytest.fail("Cache not used"))
        == b"cached"
    )
    with pytest.raises(ServiceError, match="limit"):
        Guard(tmp_path).call("tts", 1, b"y", lambda: b"no")
    guard.clear_cache()
    with pytest.raises(ServiceError, match="limit"):
        guard.call("tts", 2, b"x", lambda: b"no")


def test_weighted_scheduler_prefers_important_cue():
    cues = [
        {"id": 1, "at": 1, "length": 3, "importance": 1},
        {"id": 2, "at": 2, "length": 2, "importance": 3},
    ]
    protected = [{"start": 4.5, "end": 10}]
    r = optimized_schedule(cues, protected, 10)
    assert (
        r[0]["start"] is None
        and r[1]["start"] == 2
        and overlap_seconds(r, protected) == 0
    )


def test_continuous_speech_no_placement():
    r = optimized_schedule(
        [{"id": 1, "at": 1, "length": 1, "importance": 2}],
        [{"start": 0, "end": 10}],
        10,
    )
    assert r[0]["start"] is None


def test_size_limit_and_cross_origin(api, monkeypatch):
    monkeypatch.setattr(app, "MAX_BYTES", 5)
    assert api.post("/api/offline", content=b"123456").status_code == 413
    assert (
        api.post(
            "/api/offline", headers={"Origin": "https://example.com"}, content=b"a"
        ).status_code
        == 403
    )


def test_review_validation(api):
    d = api.post("/api/sample").json()
    url = f"/api/projects/{d['job']}/review"
    assert (
        api.put(
            url,
            json={"cues": [{"id": 999, "text": "test", "review_status": "approved"}]},
        ).status_code
        == 422
    )
    assert (
        api.put(
            url, json={"cues": [{"id": 1, "text": "", "review_status": "approved"}]}
        ).status_code
        == 422
    )
    assert api.get(f"/api/{d['job']}/media/../project.json").status_code == 404


def test_independent_speech_and_error(monkeypatch, tmp_path):
    import httpx

    monkeypatch.setenv("AZURE_SPEECH_REGION", "eastus")
    monkeypatch.setenv("AZURE_SPEECH_KEY", "mock")
    for key in (
        "AZURE_OPENAI_ENDPOINT",
        "AZURE_OPENAI_DEPLOYMENT",
        "AZURE_OPENAI_API_KEY",
    ):
        monkeypatch.delenv(key, raising=False)
    a = Azure(
        transport=httpx.MockTransport(lambda r: httpx.Response(401)),
        providers=("speech",),
    )
    with pytest.raises(ServiceError, match="401"):
        a.synthesize("test", tmp_path / "a.wav")

    def fail(request):
        raise httpx.ReadTimeout("test", request=request)

    a = Azure(transport=httpx.MockTransport(fail), providers=("speech",))
    with pytest.raises(ServiceError, match="could not be reached"):
        a.synthesize("test", tmp_path / "a.wav")
