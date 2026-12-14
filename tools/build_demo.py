"""Generate the original, synthetic teaching clip and hand-authored example cues."""

import json
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import media

DEMO = ROOT / "demo"
DURATION = 24
FONTS = Path("/usr/share/fonts/truetype/dejavu")


def paint(state):
    im = Image.new("RGB", (1024, 576), "#edf2ed")
    d = ImageDraw.Draw(im)

    def write(x, y, txt, size=18, color="#193d39", bold=False):
        font = ImageFont.truetype(
            str(FONTS / ("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf")), size
        )
        d.text((x, y), txt, font=font, fill=color)

    def box(x, y, w, h, fill, r=9, outline=None):
        d.rounded_rectangle(
            (x, y, x + w, y + h), r, fill=fill, outline=outline, width=2
        )

    d.rectangle((0, 0, 1024, 54), fill="#183a37")
    write(28, 14, "Fieldbook", 19, "#ffffff", True)
    write(160, 17, "Data quality  /  Spring survey", 15, "#bed5c9")
    write(36, 82, "Sample review", 34, bold=True)
    write(38, 135, "Water monitoring records", 18, "#526963")
    box(38, 192, 232, 46, "#d5eedb" if state else "#ffffff", 8, "#73958a")
    write(53, 204, "Filter:  Needs review" if state else "Filter:  All records", 17)
    box(806, 192, 176, 46, "#224d43")
    write(826, 204, "Export data  ▾", 17, "white", True)
    box(38, 259, 944, 274, "#ffffff", 12, "#bdcbc3")
    d.rectangle((40, 271, 980, 302), fill="#edf3ef")
    for x, tx in [(62, "STATION"), (395, "READING"), (700, "REVIEW STATUS")]:
        write(x, 276, tx, 12, "#405b52", True)
    rows = [
        ("North inlet", "17.6 °C", "Needs review"),
        ("South bank", "16.1 °C", "Approved"),
        ("Cedar bridge", "18.2 °C", "Needs review"),
        ("Mill pond", "17.9 °C", "Approved"),
    ]
    if state:
        rows = [rows[0], rows[2]]
    for i, (station, reading, review) in enumerate(rows):
        y = 310 + i * 50
        write(62, y + 7, station)
        write(395, y + 7, reading)
        box(
            699,
            y + 3,
            153,
            33,
            "#fae5b9" if review == "Needs review" else "#d8efe5",
            14,
        )
        write(711, y + 10, review, 14)
        d.line((58, y + 46, 961, y + 46), fill="#dce6df")
    if state == 2:
        box(705, 243, 277, 107, "#fff", 8, "#71968a")
        write(724, 255, "Choose format", 16, bold=True)
        box(716, 287, 251, 46, "#d4eedb")
        write(734, 298, "CSV spreadsheet", 17)
    if state == 3:
        box(538, 458, 405, 54, "#184b3e")
        write(555, 473, "Downloaded: review-queue.csv", 18, "white", True)
    write(38, 546, "Software tutorial sample", 13, "#557169")
    return im


if __name__ == "__main__":
    DEMO.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        for index in range(4):
            paint(index).save(work / f"s{index}.png")
        marks = [0, 4, 11, 19, 24]
        ffargs = []
        for i in range(4):
            ffargs += [
                "-loop",
                "1",
                "-framerate",
                "12",
                "-t",
                str(marks[i + 1] - marks[i]),
                "-i",
                work / f"s{i}.png",
            ]
        speech = []
        phrases = []
        for i, (at, txt) in enumerate(
            [
                (0.2, "Let's isolate the entries that need attention."),
                (8.2, "Next, I'll export this view."),
                (16.1, "Here's the result."),
            ]
        ):
            path = work / f"line{i}.wav"
            media.local_voice(txt, path, "rms")
            phrases.append(
                {
                    "start": at,
                    "end": round(at + media.voice_length(path), 3),
                    "text": txt,
                }
            )
            ffargs += ["-i", path]
            speech.append(f"[{i + 4}:a]adelay={round(at * 1000)}:all=1[a{i}]")
        filters = [
            "[0:v][1:v][2:v][3:v]concat=n=4:v=1:a=0[v]",
            *speech,
            "[a0][a1][a2]amix=inputs=3:duration=longest:normalize=0,apad[a]",
        ]
        media.ff(
            *ffargs,
            "-filter_complex",
            ";".join(filters),
            "-map",
            "[v]",
            "-map",
            "[a]",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-threads",
            "2",
            "-c:a",
            "aac",
            "-t",
            "24",
            "-movflags",
            "+faststart",
            DEMO / "source.mp4",
        )
        cues = []
        for i, (at, txt) in enumerate(
            [
                (4, "The Needs review filter shows two stations."),
                (11, "The export menu offers CSV spreadsheet."),
                (19, "The confirmation reads: Downloaded, review-queue.csv."),
            ],
            1,
        ):
            cue = {"id": i, "at": float(at), "text": txt}
            for label, n in (("before", i - 1), ("after", i)):
                name = f"{label}-{i}.jpg"
                paint(n).save(DEMO / name, quality=87)
                cue[label] = name
            cues.append(cue)
        record = {
            "title": "Export a filtered survey table",
            "duration": DURATION,
            "mode": "sample",
            "phrases": phrases,
            "busy": [],
            "cues": cues,
        }
        media.ff(
            "-i",
            DEMO / "source.mp4",
            "-vn",
            "-ac",
            "1",
            "-ar",
            "16000",
            work / "audio.wav",
        )
        record["busy"] = media.audible_spans(work / "audio.wav", DURATION)
        (DEMO / "project.json").write_text(json.dumps(record, indent=2))
