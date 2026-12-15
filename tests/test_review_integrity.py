import csv
import io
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
        "AZURE_SPEECH_STT_ENDPOINT",
    ):
        monkeypatch.delenv(key, raising=False)
    with TestClient(app.app) as client:
        yield client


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


def test_conflict_and_transcript_integrity(api):
    project = api.post("/api/sample").json()
    job = project["job"]
    base = f"/api/projects/{job}"
    revision = project["revision"]
    phrases = project["phrases"]
    transcript = [p["text"] for p in phrases]
    transcript[0] = "  Reviewed   transcript "
    saved = api.put(
        base + "/review",
        json={"revision": revision, "cues": [], "transcript": transcript},
    ).json()
    assert saved["phrases"][0] == {
        **phrases[0],
        "text": "Reviewed transcript",
        "edited": True,
    }
    assert "Reviewed transcript" in saved["cues"][0]["nearby_transcript"]
    for invalid in (["missing"], ["", *transcript[1:]], ["a" * 2001, *transcript[1:]]):
        assert (
            api.put(
                base + "/review", json={"cues": [], "transcript": invalid}
            ).status_code
            == 422
        )
    assert (
        api.post(
            f"/api/{job}/render-async", json={"revision": revision, "cues": []}
        ).status_code
        == 409
    )
    assert (
        api.post(base + f"/cues?revision={revision}", json={"at": 4}).status_code == 409
    )
    assert api.delete(base + f"/cues/1?revision={revision}").status_code == 409
    assert api.get(base).json() == saved
    assert api.delete(base + f"/cues/1?revision={saved['revision']}").status_code == 200


def test_deletion_removes_matching_job_history(api):
    project = api.post("/api/sample").json()
    job = project["job"]
    app._set_job_state("a" * 32, project_id=job, result=project)
    app._set_job_state("b" * 32, project_id="unrelated")
    assert api.delete("/api/projects/" + job).status_code == 200
    assert api.get("/api/jobs/" + "a" * 32).status_code == 404
    assert api.get("/api/jobs/" + "b" * 32).status_code == 200
    assert not (app.JOBS / "_jobs" / ("a" * 32 + ".json")).exists()


def test_offline_rejects_cloud_flags(api):
    for key in ("stt", "tts", "ocr"):
        assert (
            api.post(f"/api/jobs/analyze?mode=offline&{key}=azure").status_code == 422
        )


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


def test_speech_subdomain_and_quota_preserving_live_check(monkeypatch, tmp_path):
    from cloud_guard import Guard

    monkeypatch.setenv("AZURE_SPEECH_REGION", "centralindia")
    monkeypatch.setenv("AZURE_SPEECH_KEY", "fixture")
    monkeypatch.setenv(
        "AZURE_SPEECH_STT_ENDPOINT", "https://studio.cognitiveservices.azure.com/"
    )
    assert (
        Azure(providers=("speech",)).recognition_url()
        == "https://studio.cognitiveservices.azure.com/stt/speech/recognition/conversation/cognitiveservices/v1"
    )
    monkeypatch.setenv("AZURE_SPEECH_STT_ENDPOINT", "https://other.example/")
    with pytest.raises(ServiceError):
        Azure(providers=("speech",)).recognition_url()
    monkeypatch.setenv("LABCUE_CLOUD_CONSENT", "yes")
    monkeypatch.setenv("LABCUE_SPEECH_F0_CONFIRMED", "yes")
    cache = Guard(tmp_path)
    direct = Guard(tmp_path, use_cache=False)
    assert cache.call("stt", 1, b"key", lambda: b"prior") == b"prior"
    assert direct.call("stt", 1, b"key", lambda: b"fresh") == b"fresh"
    assert (
        cache.call("stt", 1, b"key", lambda: pytest.fail("lost cached response"))
        == b"prior"
    )
    with pytest.raises(ServiceError, match="limit"):
        direct.call("stt", 3599, b"key", lambda: b"overspend")


def test_verify_is_uncached_and_metered_post_is_not_retried(monkeypatch, tmp_path):
    from cloud_guard import Guard

    for key, value in {
        "AZURE_OPENAI_ENDPOINT": "https://demo.services.ai.azure.com",
        "AZURE_OPENAI_DEPLOYMENT": "fixture",
        "AZURE_OPENAI_API_KEY": "fixture",
        "LABCUE_CLOUD_CONSENT": "yes",
        "LABCUE_FOUNDRY_APPROVED": "yes",
    }.items():
        monkeypatch.setenv(key, value)
    responses = iter(
        [
            httpx.Response(200, json={"choices": [{"message": {"content": "OK"}}]}),
            httpx.Response(200, json={}),
            httpx.Response(503),
        ]
    )
    client = Azure(
        transport=httpx.MockTransport(lambda req: next(responses)),
        providers=("foundry",),
        guard=Guard(tmp_path, use_cache=False),
    )
    assert client.verify_foundry()["deployment"] == "fixture"
    with pytest.raises(ServiceError, match="invalid"):
        client.verify_foundry()
    with pytest.raises(ServiceError, match="503"):
        client.verify_foundry()
    assert Guard(tmp_path).summary()["usage"]["foundry"] == 3


def test_reanalysis_keeps_authored_evidence_on_success_and_failure(api, tmp_path):
    project = api.post("/api/sample").json()
    folder = tmp_path / project["job"]
    base = f"/api/projects/{project['job']}"
    row = {"id": 1, "text": "Reviewed table.", "review_status": "rejected"}
    transcript = ["Corrected introduction.", "Export now.", "Finished."]
    saved = api.put(
        base + "/review", json={"cues": [row], "transcript": transcript}
    ).json()
    before = (folder / "before-1.jpg").read_bytes()

    def detect(work, *args, **kwargs):
        (work / "before-1.jpg").write_bytes((SAMPLE / "before-2.jpg").read_bytes())
        (work / "after-1.jpg").write_bytes((SAMPLE / "after-2.jpg").read_bytes())
        return [{"id": 1, "at": 11, "before": "before-1.jpg", "after": "after-1.jpg"}]

    with patch("engine.detect", side_effect=detect):
        with patch(
            "engine.annotate", side_effect=media.MediaError("Interrupted analysis")
        ):
            assert api.post(base + "/reanalyze", json={}).status_code == 422
            assert api.get(base).json() == saved
            assert (folder / "before-1.jpg").read_bytes() == before
        result = api.post(base + "/reanalyze", json={}).json()
    assert result["phrases"] == saved["phrases"]
    assert result["cues"][0]["review_status"] == "rejected"
    assert (folder / "before-1.jpg").read_bytes() == before
    assert result["cues"][1]["before"] != "before-1.jpg"
    assert (folder / result["cues"][1]["before"]).read_bytes() == (
        SAMPLE / "before-2.jpg"
    ).read_bytes()


def test_same_host_with_different_scheme_is_rejected(api):
    assert (
        api.post("/api/sample", headers={"Origin": "https://testserver"}).status_code
        == 403
    )


def test_bad_model_path_is_reported_without_substituting_text(tmp_path, monkeypatch):
    monkeypatch.delenv("LABCUE_WHISPER_MODEL", raising=False)
    monkeypatch.setenv("LABCUE_POCKETSPHINX_MODEL", str(tmp_path))
    phrases, provider = engine.transcribe(
        tmp_path / "speech.wav", [{"start": 1, "end": 2}], 3
    )
    assert phrases == [] and provider.startswith("unavailable")


def test_reanalysis_refuses_stale_record_before_detection(api):
    data = api.post("/api/sample").json()
    base = f"/api/projects/{data['job']}"
    with patch("engine.detect") as detect:
        assert api.post(base + "/reanalyze", json={"revision": data["revision"] - 1}).status_code == 409
        assert api.post(base + "/reanalyze", json={"revision": -1}).status_code == 422
        detect.assert_not_called()
    assert api.get(base).json() == data


def test_srt_keeps_equations():
    from exports import _srt_text

    assert _srt_text("x < 4\n\n& y > 3") == "x < 4 & y > 3"


@pytest.mark.parametrize("service", ["speech", "vision", "foundry"])
def test_missing_azure_settings_never_contact_network(api, service, monkeypatch):
    for name in ("SPEECH_KEY", "VISION_KEY", "OPENAI_API_KEY"):
        monkeypatch.delenv("AZURE_" + name, raising=False)
    with patch("httpx.Client.send", wraps=None) as send:
        assert app.azure_test(app.AzureTestRequest(service=service))["status"] == "not_configured"
        send.assert_not_called()
    assert api.post("/api/azure/test", json={"service": service}).json()["status"] == "not_configured"


def test_credential_rotation_invalidates_status_and_cache_not_quota(tmp_path, monkeypatch):
    from cloud_guard import Guard

    guard = Guard(tmp_path)
    monkeypatch.setenv("LABCUE_CLOUD_CONSENT", "yes")
    monkeypatch.setenv("LABCUE_VISION_F0_CONFIRMED", "yes")
    monkeypatch.setenv("AZURE_VISION_KEY", "old-test-key")
    guard.record_check("vision", "connected", "fixture")
    guard.call("ocr", 1, b"frame", lambda: b"first")
    assert guard.summary()["checks"]["vision"]["status"] == "connected"
    monkeypatch.setenv("AZURE_VISION_KEY", "new-test-key")
    assert guard.summary()["checks"] == {}
    assert guard.call("ocr", 1, b"frame", lambda: b"second") == b"second"
    assert guard.summary()["usage"]["ocr"] == 2
    with pytest.raises(ServiceError):
        guard.call("ocr", -1, b"frame", lambda: b"invalid")


def test_lost_worker_and_late_cancellation(api, monkeypatch):
    monkeypatch.setattr(app, "JOB_STATES", {})
    for letter, status in zip("abc", ["running", "queued", "completed"]):
        job = letter * 32
        app._set_job_state(job, status=status, result={"example": True})
        app.JOB_STATES.clear()
        url = "/api/jobs/" + job
        state = api.get(url).json()
        assert state["status"] == ("completed" if letter == "c" else "failed")
        assert state["result"] == {"example": True}
        assert api.post(url + "/cancel").json() == state


def test_early_and_streamed_limit_and_worker_start_failure(api, tmp_path, monkeypatch):
    monkeypatch.setattr(app, "MAX_BYTES", 4)
    url = "/api/jobs/analyze?mode=offline"
    assert api.post(url, content=b"1", headers={"Content-Length": "5"}).status_code == 413
    assert api.post(url, content=iter([b"123", b"45"])).status_code == 413
    with patch("app.threading.Thread.start", side_effect=RuntimeError("no worker")):
        with pytest.raises(RuntimeError, match="no worker"):
            api.post(url, content=b"123")
    assert not list(tmp_path.rglob("incoming.mov"))
    assert not list(tmp_path.rglob("*.json"))
    assert api.post(url, content=b"").status_code == 422


def test_catalog_commit_failure_restores_record(api, tmp_path):
    import storage
    from contextlib import contextmanager

    data = api.post("/api/sample").json()
    root = tmp_path / data["job"]
    draft = app.record(root)
    draft["title"] = "Pending edit"
    connect = storage.db

    @contextmanager
    def fail_commit(path):
        with connect(path) as conn:
            yield conn
            raise OSError("catalog full")

    with patch("storage.db", fail_commit), pytest.raises(OSError):
        storage.save(root, draft)
    assert draft["revision"] == data["revision"]
    assert api.get("/api/projects/" + data["job"]).json() == data
    assert not list(root.glob("*.tmp"))


def test_health_is_unavailable_for_broken_media_or_storage(api):
    with patch("app.shutil.which", return_value=None):
        response = api.get("/api/health")
        assert response.status_code == 503 and not response.json()["ok"]
    with patch("app.tempfile.NamedTemporaryFile", side_effect=OSError("private path")):
        response = api.get("/api/health")
        assert response.status_code == 503 and not response.json()["data_dir_writable"]
        assert "private path" not in response.text


@pytest.mark.parametrize("raw", [b"invalid", b"{}", b'{"streams":[{"codec_type":"video"}]}'])
def test_malformed_video_metadata_is_a_user_error(api, raw):
    with patch("media.run") as run:
        run.return_value.stdout = raw
        response = api.post("/api/offline", content=b"unreadable")
        assert response.status_code == 422
        assert "readable video" in response.json()["detail"]


def test_vision_probe_cannot_verify_empty_output(api, monkeypatch):
    monkeypatch.setenv("LABCUE_CLOUD_CONSENT", "yes")
    monkeypatch.setenv("LABCUE_VISION_F0_CONFIRMED", "yes")
    monkeypatch.setenv("AZURE_VISION_ENDPOINT", "https://demo.cognitiveservices.azure.com")
    monkeypatch.setenv("AZURE_VISION_KEY", "example-fixture-secret")
    with patch("vision.Vision.read", return_value=[]) as read:
        response = api.post("/api/azure/test", json={"service": "vision"})
        read.assert_called_once()
        assert response.json()["status"] == "unavailable"
        assert "example-fixture" not in response.text
