"""Explicit live verification for independent providers; no resource provisioning."""

import argparse
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from dotenv import load_dotenv

import media
from azure_services import Azure, ServiceError
from cloud_guard import Guard
from vision import Vision

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--live", action="store_true")
    p.add_argument(
        "--provider", choices=["speech", "vision", "foundry"], default="speech"
    )
    args = p.parse_args()
    load_dotenv(ROOT / ".env")
    if not args.live:
        print(
            "No network call. Select --provider and --live only after confirming consent and resource tier."
        )
        sys.exit(0)
    try:
        data = Path(os.getenv("LABCUE_DATA_DIR", str(ROOT / "data")))
        guard = Guard(data)
        guard.clear_cache()  # ensure this is a live check, not cached
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            if args.provider == "speech":
                a = Azure(providers=("speech",), guard=guard)
                duration, _ = media.prepare(ROOT / "demo/source.mp4", root)
                wav = root / "speech.wav"
                phrases = a.transcribe(
                    wav, duration, media.audible_spans(wav, duration)
                )
                assert phrases, "No transcript"
                a.synthesize("A LabCue verification sample.", root / "voice.wav")
                print(
                    "LIVE Speech: phrases=",
                    len(phrases),
                    "voice seconds=",
                    media.voice_length(root / "voice.wav"),
                )
            elif args.provider == "vision":
                lines = Vision(data).read(ROOT / "demo/after-2.jpg")
                assert lines, "No OCR lines"
                print("LIVE Vision OCR lines=", len(lines))
            else:
                a = Azure(providers=("foundry",), guard=guard)
                events = [
                    {
                        "id": 1,
                        "at": 11,
                        "before": "before-2.jpg",
                        "after": "after-2.jpg",
                    }
                ]
                cues = a.describe(events, [], ROOT / "demo")
                print("LIVE Foundry validated cues=", len(cues))
    except (ServiceError, media.MediaError, AssertionError) as e:
        sys.exit(str(e))
