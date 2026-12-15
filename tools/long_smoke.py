"""Generate and analyze a five-minute tutorial with repeated synthetic states."""

import json
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from fastapi.testclient import TestClient

import app
import media


def check(work):
    app.JOBS = work / "data"
    os.environ["LABCUE_CLOUD_CONSENT"] = "no"
    clip = work / "repeat.mp4"
    media.ff(
        "-i",
        ROOT / "demo/source.mp4",
        "-t",
        "300",
        "-vf",
        # Repeat exactly 288 frames and 384,000 PCM samples. Container-level
        # stream loops accumulate AAC padding and shift the reference clock.
        "scale=640:360,loop=loop=12:size=288:start=0,setpts=N/(12*TB)",
        "-af",
        "aresample=16000,atrim=duration=24,aloop=loop=12:size=384000:start=0,asetpts=N/SR/TB",
        "-c:v",
        "libx264",
        "-preset",
        "ultrafast",
        "-threads",
        "2",
        "-c:a",
        "aac",
        clip,
    )
    start = time.perf_counter()
    with TestClient(app.app) as api:
        response = api.post("/api/offline", content=clip.read_bytes())
        response.raise_for_status()
        data = response.json()
        assert 299.9 <= data["duration"] <= 300.06
        expected = [
            step + at
            for step in range(0, 300, 24)
            for at in (4, 11, 19, 24)
            if step + at < 300
        ]
        observed = [c["at"] for c in data["cues"]]
        assert len(expected) == len(observed) and all(
            abs(a - b) <= 0.5 for a, b in zip(expected, observed)
        ), observed
        assert data["providers"]["ocr"] == "local-tesseract"
        job = data["job"]
        cues = [
            {"id": c["id"], "text": "The filtered view appears."}
            for c in data["cues"][::4]
        ]
        rendered = api.post(f"/api/{job}/render", json={"cues": cues})
        rendered.raise_for_status()
        result = rendered.json()
        output = app.JOBS / job / result["version"] / "described.mp4"
        probe = json.loads(
            media.run(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-show_format",
                    "-show_streams",
                    "-of",
                    "json",
                    output,
                ]
            ).stdout
        )
        assert abs(float(probe["format"]["duration"]) - 300) < 0.12
        assert {s["codec_type"] for s in probe["streams"]} == {"audio", "video"}
        assert (
            api.get(f"/api/projects/{job}").json()["scheduler"][
                "detected_speech_overlap_seconds"
            ]
            == 0
        )
        print(
            json.dumps(
                {
                    "duration": data["duration"],
                    "events": len(observed),
                    "phrases": len(data["phrases"]),
                    "providers": data["providers"],
                    "selected": len(cues),
                    "narrated": sum(c["start"] is not None for c in result["cues"]),
                    "seconds_including_export": round(time.perf_counter() - start, 2),
                },
                indent=2,
            )
        )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        check(Path(folder))
