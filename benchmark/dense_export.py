"""Reproducible local speech for a lesson with very short natural pauses."""

import argparse
import json
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import app
import extended
import media
import storage
from tools.verify_extended import verify

LINES = [
    (0.5, "The table shows water monitoring records."),
    (4.3, "Two stations need review."),
    (7, "North inlet reads seventeen point six degrees."),
    (11.1, "The export menu is open."),
    (16.3, "One option is a CSV spreadsheet."),
    (19.2, "The download confirmation appears."),
]


def run(folder, long=False):
    duration = 300 if long else 24
    teacher = folder / "teacher.wav"
    media.local_voice(
        "Check each measurement carefully before you choose which stations to include in your report.",
        teacher,
        voice="rms",
    )
    source = folder / "source.mp4"
    media.ff(
        "-stream_loop",
        "-1",
        "-i",
        ROOT / "demo/source.mp4",
        "-stream_loop",
        "-1",
        "-i",
        teacher,
        "-map",
        "0:v:0",
        "-map",
        "1:a:0",
        "-t",
        str(duration),
        "-vf",
        "scale=640:360,fps=24",
        "-c:v",
        "libx264",
        "-threads",
        "2",
        "-preset",
        "veryfast",
        "-c:a",
        "aac",
        source,
    )
    speech = folder / "speech.wav"
    media.ff("-i", source, "-vn", "-ac", "1", "-ar", "16000", speech)
    busy = media.audible_spans(speech, duration)
    # Isolate scheduling and rendering. Six supplied cue times per cycle, capped at 60.
    cues = [
        {"id": i + 1, "at": (i // 6) * 24 + LINES[i % 6][0], "text": LINES[i % 6][1]}
        for i in range(60 if long else 6)
    ]
    storage.save(
        folder,
        {
            "duration": duration,
            "title": "Dense speech",
            "mode": "offline",
            "cues": cues,
            "phrases": [],
            "busy": busy,
        },
    )
    start = time.perf_counter()
    result = app.render(folder, [app.Edit(**c) for c in cues], fit_pauses=True)
    data = app.record(folder)
    root = folder / result["version"]
    timing = time.perf_counter()
    extended.build(root, data, lambda *_: None)
    done = time.perf_counter()
    return {
        "scope": "Synthetic repeated local speech, supplied cue times, measured audible spans. No ASR or vision scoring.",
        "audible_spans": len(busy),
        "standard_before_fit": data["scheduler"]["original_narrated"],
        "standard_seconds_to_render": round(timing - start, 2),
        "additional_seconds_to_render": round(done - timing, 2),
        **verify(root),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--long", action="store_true", help="Exercise the five-minute and 60-cue defaults.")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp) / "lesson"
        folder.mkdir()
        print(json.dumps(run(folder, args.long), indent=2))
