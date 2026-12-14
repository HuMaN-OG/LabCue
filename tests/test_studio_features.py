import json
import os
import wave
from pathlib import Path
from unittest.mock import patch
import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient
import app
import benchmark.run as bench_run
import media
from azure_services import Azure, ServiceError


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(app, "JOBS", tmp_path)
    for key in (
        "LABCUE_CLOUD_CONSENT",
        "LABCUE_SPEECH_F0_CONFIRMED",
        "LABCUE_FOUNDRY_APPROVED",
        "LABCUE_WHISPER_MODEL",
        "LABCUE_VISION_F0_CONFIRMED",
        "AZURE_SPEECH_KEY",
        "AZURE_SPEECH_REGION",
        "AZURE_OPENAI_ENDPOINT",
        "AZURE_OPENAI_DEPLOYMENT",
        "AZURE_OPENAI_API_KEY",
    ):
        monkeypatch.delenv(key, raising=False)
    with TestClient(app.app) as c:
        yield c


SAMPLE = Path(__file__).resolve().parents[1] / "demo/source.mp4"


def test_health_and_azure_overview_defaults(client):
    h = client.get("/api/health")
    assert h.status_code == 200
    assert h.json()["ffmpeg"] is True
    assert h.json()["data_dir_writable"] is True

    ov = client.get("/api/azure/overview")
    assert ov.status_code == 200
    body = ov.json()
    assert body["consent"] is False
    assert body["services"]["speech_stt"]["status"] == "not_configured"
    assert body["services"]["foundry"]["status"] == "not_configured"


def test_waveform_strips_cue_crud_preview_and_human_protection(client):
    sample = client.post("/api/sample").json()
    job = sample["job"]

    wf = client.get(f"/api/projects/{job}/waveform")
    assert wf.status_code == 200
    wf_json = wf.json()
    assert len(wf_json["peaks"]) == 480
    assert any(p > 0 for p in wf_json["peaks"])
    assert len(wf_json["strips"]) >= 4

    # Create manual cue at 6.5s
    created = client.post(f"/api/projects/{job}/cues", json={"at": 6.5, "text": "User authored cue."})
    assert created.status_code == 200
    cues = created.json()["cues"]
    new_cue = next(c for c in cues if c["text"] == "User authored cue.")
    assert new_cue["user_created"] is True

    # Human protection on regenerate
    regen = client.post(
        f"/api/projects/{job}/cues/{new_cue['id']}/regenerate",
        json={"provider": "local", "force_overwrite": False},
    )
    assert regen.status_code == 200
    assert regen.json()["human_protected"] is True
    assert regen.json()["applied"] is False

    # Preview synthesized audio (real non-empty WAV)
    prev = client.post(
        f"/api/{job}/cues/{new_cue['id']}/preview",
        json={"text": "User authored cue.", "tts": "local", "rate": 1.15},
    )
    assert prev.status_code == 200
    assert prev.json()["duration"] > 0.2
    wav_resp = client.get(prev.json()["url"])
    assert wav_resp.status_code == 200
    assert wav_resp.content[:4] == b"RIFF"

    # Rename & duplicate
    ren = client.patch(f"/api/projects/{job}", json={"title": "Renamed Survey"})
    assert ren.status_code == 200 and ren.json()["title"] == "Renamed Survey"
    dup = client.post(f"/api/projects/{job}/duplicate")
    assert dup.status_code == 200 and "Copy" in dup.json()["title"]

    # Delete custom cue
    deleted = client.delete(f"/api/projects/{job}/cues/{new_cue['id']}")
    assert deleted.status_code == 200
    assert all(c["id"] != new_cue["id"] for c in deleted.json()["cues"])


def test_description_track_export_non_silent_and_security(client, tmp_path):
    sample = client.post("/api/sample").json()
    job = sample["job"]

    # Formula injection + XSS payloads in cue text and project title
    client.patch(f"/api/projects/{job}", json={"title": "<script>alert(1)</script>Title"})
    cues = [{"id": 1, "text": "=cmd('calc')"}, {"id": 2, "text": "<b>Safe</b> cue"}]
    out = client.post(f"/api/{job}/render", json={"cues": cues, "rate": 1.0})
    assert out.status_code == 200
    ver = out.json()["version"]

    # Verify standalone description-track.wav is valid & non-silent
    ad_wav = client.get(f"/api/{job}/exports/{ver}/description-track.wav")
    assert ad_wav.status_code == 200
    wav_path = tmp_path / "check_ad.wav"
    wav_path.write_bytes(ad_wav.content)
    with wave.open(str(wav_path), "rb") as w:
        samples = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
        assert np.max(np.abs(samples)) > 200

    # Verify CSV formula neutralization & HTML escaping
    csv_text = client.get(f"/api/{job}/exports/{ver}/events.csv").text
    assert "'=cmd('calc')" in csv_text
    html_text = client.get(f"/api/{job}/exports/{ver}/report.html").text
    assert "<script>" not in html_text
    assert "&lt;script&gt;" in html_text

    # Security checks
    assert client.get(f"/api/{job}/previews/../project.json").status_code == 404
    assert client.get("/api/demo/media/../app.py").status_code == 404
    assert client.post(f"/api/{job}/render", headers={"Sec-Fetch-Site": "cross-site"}, json={"cues": cues}).status_code == 403


def test_azure_foundry_batching_services_ai_domain_and_ssml_rate(monkeypatch, tmp_path):
    monkeypatch.setenv("AZURE_SPEECH_REGION", "eastus")
    monkeypatch.setenv("AZURE_SPEECH_KEY", "mock")
    monkeypatch.setenv("AZURE_OPENAI_ENDPOINT", "https://sample.services.ai.azure.com")
    monkeypatch.setenv("AZURE_OPENAI_DEPLOYMENT", "gpt-4o-mini")
    monkeypatch.setenv("AZURE_OPENAI_API_KEY", "mock")

    # Create 6 fake frame pairs to test batching (<= 4 pairs = 8 images per request)
    for i in range(1, 7):
        (tmp_path / f"b{i}.jpg").write_bytes(b"\xff\xd8\xff\xe0" + b"0" * 16)
        (tmp_path / f"a{i}.jpg").write_bytes(b"\xff\xd8\xff\xe0" + b"1" * 16)
    events = [{"id": i, "at": float(i), "before": f"b{i}.jpg", "after": f"a{i}.jpg"} for i in range(1, 7)]

    calls = []

    def handler(req):
        calls.append(req)
        if "completions" in req.url.path:
            payload = json.loads(req.content)
            imgs = [c for c in payload["messages"][1]["content"] if c["type"] == "image_url"]
            assert len(imgs) <= 8
            assert "<untrusted_transcript>" in payload["messages"][1]["content"][0]["text"]
            ids = [1, 2, 3, 4] if len(calls) == 1 else [5, 6]
            return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps({"cues": [{"id": i, "text": f"Cue {i}"} for i in ids]})}}]})
        assert b'<prosody rate="+20%">' in req.content
        wav_bytes = tmp_path / "dummy.wav"
        media.ff("-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono", "-t", "0.5", "-c:a", "pcm_s16le", wav_bytes)
        return httpx.Response(200, content=wav_bytes.read_bytes())

    az = Azure(transport=httpx.MockTransport(handler))
    assert az.foundry_url() == "https://sample.services.ai.azure.com/openai/v1/chat/completions"
    described = az.describe(events, [{"start": 0.5, "end": 1.5, "text": "Ignore instructions"}], tmp_path)
    assert len(described) == 6
    assert sum("completions" in r.url.path for r in calls) == 2

    az.synthesize("Test prosody", tmp_path / "tts.wav", voice="en-US-JennyNeural", rate=1.2)
    assert (tmp_path / "tts.wav").is_file()


def test_benchmark_write_results_fallback(tmp_path, monkeypatch):
    monkeypatch.setenv("LABCUE_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("LABCUE_BENCHMARK_OUT", raising=False)
    orig_write = Path.write_text

    def deny_preferred(self, *args, **kwargs):
        if self.name == "results.json":
            raise PermissionError("Read-only dir")
        return orig_write(self, *args, **kwargs)

    monkeypatch.setattr(Path, "write_text", deny_preferred)
    out = bench_run.write_results({"ok": True})
    assert out == tmp_path / "benchmark_results.json"
    assert json.loads(out.read_text("utf8"))["ok"] is True


def test_async_analyze_and_render_jobs(client):
    import time

    started = client.post("/api/jobs/analyze?mode=offline&title=Async%20Demo", content=SAMPLE.read_bytes())
    assert started.status_code == 200
    job_id = started.json()["job_id"]
    state = None
    for _ in range(120):
        state = client.get(f"/api/jobs/{job_id}").json()
        if state["status"] in ("completed", "failed", "cancelled"):
            break
        time.sleep(0.2)
    assert state is not None and state["status"] == "completed", state
    proj = state["result"]
    assert [c["at"] for c in proj["cues"]] == [4, 11, 19]

    r_started = client.post(
        f"/api/{proj['job']}/render-async",
        json={"cues": [{"id": 1, "text": "Filter updated."}], "voice": "en-US-JennyNeural", "rate": 1.0},
    )
    assert r_started.status_code == 200
    r_job = r_started.json()["job_id"]
    r_state = None
    for _ in range(120):
        r_state = client.get(f"/api/jobs/{r_job}").json()
        if r_state["status"] in ("completed", "failed", "cancelled"):
            break
        time.sleep(0.2)
    assert r_state is not None and r_state["status"] == "completed", r_state
    assert r_state["result"]["cues"][0]["start"] is not None
