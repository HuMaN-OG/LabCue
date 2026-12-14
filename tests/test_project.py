import io
import json
import os
import shutil
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

import app
from azure_services import REQUIRED, Azure, ServiceError
from timeline import schedule

SAMPLE = Path(__file__).resolve().parents[1] / "demo"
SETTINGS = {k: "example" for k in REQUIRED}
SETTINGS.update(
    LABCUE_CLOUD_CONSENT="yes",
    LABCUE_FOUNDRY_APPROVED="yes",
    LABCUE_SPEECH_F0_CONFIRMED="yes",
    AZURE_OPENAI_ENDPOINT="https://sample.openai.azure.com",
    AZURE_SPEECH_REGION="eastus",
)


class Timing(unittest.TestCase):
    def test_overlong_cue_preserved_and_next_can_fit(self):
        cues = [{"at": 1, "length": 8}, {"at": 5, "length": 1}]
        out = schedule(cues, [{"start": 2, "end": 5.1}], 10)
        self.assertIsNone(out[0]["start"])
        self.assertAlmostEqual(out[1]["start"], 5.35)

    def test_no_gap_and_no_early_or_stale_narration(self):
        self.assertIsNone(
            schedule([{"at": 0, "length": 1}], [{"start": 0, "end": 9}], 12)[0]["start"]
        )
        self.assertEqual(schedule([{"at": 4, "length": 1}], [], 6)[0]["start"], 4)
        self.assertIsNone(
            schedule([{"at": 3, "length": 1}], [{"start": 0, "end": 6}], 6)[0]["start"]
        )


class Workflow(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)
        self.jobs = patch.object(app, "JOBS", Path(self.root))
        self.jobs.start()
        self.addCleanup(self.jobs.stop)
        self.settings = patch.dict(os.environ, {}, clear=True)
        self.settings.start()
        self.addCleanup(self.settings.stop)
        self.api = TestClient(app.app)
        self.addCleanup(self.api.close)

    def send_sample(self, path):
        return self.api.post(path, content=(SAMPLE / "source.mp4").read_bytes())

    def test_sample_export_playback_and_captions(self):
        data = self.api.post("/api/sample").json()
        cues = [{"id": c["id"], "text": c["text"]} for c in data["cues"]]
        url = f"/api/{data['job']}/render"
        out = self.api.post(url, json={"cues": cues}).json()
        self.assertEqual(len(out["cues"]), 3)
        for c in out["cues"]:
            self.assertEqual(c["status"], "narrated")
            for speech in data["phrases"]:
                self.assertTrue(
                    c["start"] >= speech["end"] or c["end"] <= speech["start"]
                )
        base = f"/api/{data['job']}/exports/{out['version']}"
        self.assertEqual(self.api.get(base + "/described.mp4").status_code, 200)
        self.assertEqual(self.api.get(base + "/captions.vtt").text.count(" --> "), 6)
        self.assertEqual(self.api.get(base + "/review.json").json()["mode"], "sample")
        self.assertEqual(
            self.api.post(url, json={"cues": [cues[0], cues[0]]}).status_code, 422
        )

    def test_local_upload_edit_and_cloud_setup(self):
        self.assertFalse(self.api.get("/api/status").json()["configured"])
        self.assertEqual(self.send_sample("/api/analyze").status_code, 503)
        data = self.send_sample("/api/review").json()
        self.assertEqual(data["mode"], "manual")
        self.assertEqual([c["at"] for c in data["cues"]], [4, 11, 19])
        self.assertTrue(all(c["text"] == "" for c in data["cues"]))
        out = self.api.post(
            f"/api/{data['job']}/render",
            json={"cues": [{"id": 1, "text": "Two stations remain."}]},
        ).json()
        self.assertEqual(out["cues"][0]["status"], "narrated")

    def test_malformed_upload(self):
        self.assertEqual(
            self.api.post("/api/review", content=b"bad video").status_code, 422
        )
        self.assertEqual(list(Path(self.root).iterdir()), [])

    def test_azure_pipeline_with_mock_http(self):
        wav = io.BytesIO()
        with wave.open(wav, "wb") as f:
            f.setparams((1, 2, 24000, 0, "NONE", "not compressed"))
            f.writeframes(b"\0\0" * 24000)
        seen = []

        def handler(request):
            seen.append(request.url.path)
            self.assertTrue(
                "api-key" in request.headers
                or "Ocp-Apim-Subscription-Key" in request.headers
            )
            if "recognition/conversation" in request.url.path:
                self.assertTrue(request.content.startswith(b"RIFF"))
                self.assertEqual(request.url.params["language"], "en-US")
                return httpx.Response(
                    200,
                    json={
                        "RecognitionStatus": "Success",
                        "Offset": 1000000,
                        "Duration": 8000000,
                        "DisplayText": "Let's try this.",
                    },
                )
            if "completions" in request.url.path:
                payload = json.loads(request.content)
                self.assertEqual(payload["model"], "example")
                self.assertEqual(
                    sum(
                        c["type"] == "image_url"
                        for c in payload["messages"][1]["content"]
                    ),
                    6,
                )
                return httpx.Response(
                    200,
                    json={
                        "choices": [
                            {
                                "message": {
                                    "content": json.dumps(
                                        {
                                            "cues": [
                                                {
                                                    "id": 1,
                                                    "text": "Two stations remain.",
                                                }
                                            ]
                                        }
                                    )
                                }
                            }
                        ]
                    },
                )
            self.assertIn(b"Two stations", request.content)
            return httpx.Response(200, content=wav.getvalue())

        with (
            patch.dict(os.environ, SETTINGS),
            patch.object(app, "Azure", lambda: Azure(httpx.MockTransport(handler))),
        ):
            data = self.send_sample("/api/analyze").json()
            self.assertEqual(data["mode"], "azure")
            result = self.api.post(
                f"/api/{data['job']}/render",
                json={"cues": [{"id": 1, "text": "Two stations remain."}]},
            ).json()
            self.assertEqual(result["cues"][0]["start"], 4)
        self.assertEqual(sum("recognition/conversation" in path for path in seen), 3)
        self.assertEqual(len(seen), 5)

    def test_cloud_failure_is_visible(self):
        with patch.dict(os.environ, SETTINGS):
            azure = Azure(httpx.MockTransport(lambda req: httpx.Response(429)))
            with self.assertRaisesRegex(ServiceError, "429"):
                azure.synthesize("Sample", Path(self.root) / "clip.wav")
