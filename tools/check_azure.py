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
from cloud_guard import Guard, permitted
from vision import Vision


def check_settings(provider):
    if provider == "speech":
        Azure(providers=("speech",)).recognition_url()
    elif provider == "vision":
        Vision.settings()
    else:
        Azure(providers=("foundry",)).foundry_url()
    kind = {"speech": "stt", "vision": "ocr", "foundry": "foundry"}[provider]
    if not permitted(kind):
        raise ServiceError(
            "Cloud requests are disabled. Review consent and tier settings in docs/AZURE.md."
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--live", action="store_true")
    p.add_argument(
        "--provider", choices=["speech", "vision", "foundry"], default="speech"
    )
    args = p.parse_args()
    load_dotenv(ROOT / ".env")
    if not args.live:
        print("Local configuration check only. No network call or live verification.")
    try:
        check_settings(args.provider)
        if not args.live:
            print(args.provider, "settings and consent present.")
            sys.exit(0)
        data = Path(os.getenv("LABCUE_DATA_DIR", str(ROOT / "data")))
        guard = Guard(data, use_cache=False)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            if args.provider == "speech":
                a = Azure(providers=("speech",), guard=guard)
                duration, _ = media.prepare(ROOT / "demo/source.mp4", root)
                wav = root / "speech.wav"
                phrases = a.transcribe(
                    wav, duration, media.audible_spans(wav, duration)
                )
                if not phrases:
                    raise ServiceError("Azure returned no transcript for the demo.")
                a.synthesize("A LabCue verification sample.", root / "voice.wav")
                print(
                    "LIVE Speech: phrases=",
                    len(phrases),
                    "voice seconds=",
                    media.voice_length(root / "voice.wav"),
                )
            elif args.provider == "vision":
                lines = Vision(data, use_cache=False).read(ROOT / "demo/after-2.jpg")
                if not lines:
                    raise ServiceError("Azure returned no OCR lines for the demo.")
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
    except (ServiceError, media.MediaError) as e:
        if args.live:
            sys.exit(str(e))
        print("Unavailable.", e)
