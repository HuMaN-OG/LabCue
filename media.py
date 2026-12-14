"""Local video preparation, frame sampling and audio mixing."""

import json
import math
import os
import re
import subprocess
import wave
from pathlib import Path

from PIL import Image, ImageChops, ImageStat


class MediaError(ValueError):
    pass


def run(args, timeout=300, cwd=None):
    try:
        result = subprocess.run(
            [str(a) for a in args],
            capture_output=True,
            timeout=timeout,
            cwd=cwd,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise MediaError(
            "Media processing failed to start or timed out. Check the FFmpeg installation."
        ) from exc
    if result.returncode:
        raise MediaError(
            "The media could not be decoded or encoded. Use an unlocked MP4/MOV with a standard video stream."
        )
    return result


def ff(*args, cwd=None):
    return run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y", *args],
        cwd=cwd,
    )


def max_duration():
    try:
        seconds = float(os.getenv("LABCUE_MAX_SECONDS", "300"))
        if math.isfinite(seconds) and 1 <= seconds <= 300:
            return seconds
    except ValueError:
        pass
    raise MediaError("Set LABCUE_MAX_SECONDS to a number from 1 to 300.")


def prepare(src, root):
    raw = run(
        [
            "ffprobe",
            "-v",
            "error",
            "-protocol_whitelist",
            "file,pipe",
            "-f",
            "mov",
            "-show_format",
            "-show_streams",
            "-of",
            "json",
            src,
        ]
    )
    info = json.loads(raw.stdout)
    streams = info.get("streams", [])
    video = next(
        (
            s
            for s in streams
            if s["codec_type"] == "video"
            and not s.get("disposition", {}).get("attached_pic")
        ),
        None,
    )
    if not video or not (
        0 < video.get("width", 0) * video.get("height", 0) <= 3840 * 2160
    ):
        raise MediaError("Choose a video with dimensions up to 8.3 megapixels.")
    try:
        duration = float(info["format"]["duration"])
    except (KeyError, ValueError, TypeError):
        raise MediaError("The video has no readable duration.") from None
    if not math.isfinite(duration) or not 1 <= duration <= max_duration() + 0.06:
        raise MediaError(
            f"Choose a video between 1 and {max_duration():g} seconds long."
        )
    has_audio = any(s["codec_type"] == "audio" for s in streams)
    inputs = ["-protocol_whitelist", "file,pipe", "-f", "mov", "-i", src]
    if not has_audio:
        inputs += ["-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono"]
    ff(
        *inputs,
        "-map",
        f"0:{video['index']}",
        "-map",
        "0:a:0" if has_audio else "1:a",
        "-map_metadata",
        "-1",
        "-t",
        f"{duration:.3f}",
        "-vf",
        "scale=w='min(1280,iw)':h='min(720,ih)':force_original_aspect_ratio=decrease:force_divisible_by=2,setsar=1",
        "-r",
        "24",
        "-c:v",
        "libx264",
        "-threads",
        "2",
        "-preset",
        "veryfast",
        "-crf",
        "22",
        "-pix_fmt",
        "yuv420p",
        "-af",
        "apad",
        "-c:a",
        "aac",
        "-movflags",
        "+faststart",
        root / "source.mp4",
    )
    ff(
        "-i",
        root / "source.mp4",
        "-vn",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-c:a",
        "pcm_s16le",
        root / "speech.wav",
    )
    return duration, has_audio


def audible_spans(wav, duration):
    result = run(
        [
            "ffmpeg",
            "-hide_banner",
            "-nostdin",
            "-i",
            wav,
            "-af",
            "silencedetect=n=-38dB:d=0.30",
            "-f",
            "null",
            "-",
        ]
    )
    quiet = []
    start = None
    for kind, value in re.findall(
        r"silence_(start|end):\s*(-?[\d.]+)", result.stderr.decode(errors="replace")
    ):
        if kind == "start":
            start = max(0, float(value))
        elif start is not None:
            quiet.append((start, min(duration, float(value))))
            start = None
    if start is not None:
        quiet.append((start, duration))
    busy = []
    cursor = 0.0
    for left, right in quiet:
        if left > cursor:
            busy.append({"start": cursor, "end": left})
        cursor = max(cursor, right)
    if duration > cursor:
        busy.append({"start": cursor, "end": duration})
    return busy


def peaks(wav, bins=480):
    """Peak magnitudes of the normalized 16-bit mono source, in time order."""
    import numpy as np

    with wave.open(str(wav), "rb") as audio:
        values = np.frombuffer(
            audio.readframes(audio.getnframes()), dtype="<i2"
        ).astype("int32")
    if not len(values):
        return []
    offsets = np.linspace(0, len(values), min(bins, len(values)) + 1, dtype=int)
    maxima = np.maximum.reduceat(np.abs(values), offsets[:-1])
    return (maxima * 100 // max(1, int(maxima.max()))).tolist()


def capture_pair(folder, idx, at, duration):
    """Extract real tutorial frames even when the detector missed a change."""
    names = {}
    for label, ts in (("before", max(0, at - 0.5)), ("after", min(at, duration - 0.1))):
        name = f"{label}-{idx}.jpg"
        ff(
            "-ss",
            f"{ts:.3f}",
            "-i",
            folder / "source.mp4",
            "-frames:v",
            "1",
            "-q:v",
            "3",
            folder / name,
        )
        if not (folder / name).is_file():
            raise MediaError("Could not capture this frame. Seek a little earlier.")
        names[label] = name
    return names


def sample_events(root, duration):
    # Explicit timestamps keep the before/after evidence aligned with playback.
    thumbnails = root / "thumbs"
    thumbnails.mkdir()
    ff(
        "-i",
        root / "source.mp4",
        "-vf",
        "fps=1:start_time=0:round=up,scale=160:90:flags=area",
        "-start_number",
        "0",
        thumbnails / "%03d.png",
    )
    paths = sorted(thumbnails.glob("*.png"))
    candidates = []
    previous = None
    for i, path in enumerate(paths):
        with Image.open(path) as im:
            gray = im.convert("L")
        if previous is not None and i < duration:
            diff = ImageChops.difference(previous, gray)
            # Local changes count too, e.g. a newly selected checkbox.
            mean = ImageStat.Stat(diff).mean[0]
            changed = sum(diff.histogram()[20:]) / (gray.width * gray.height)
            if mean >= 0.85 and changed >= 0.006:
                candidates.append((mean + 60 * changed, i))
        previous = gray
    picks = []
    for _, t in sorted(candidates, reverse=True):
        if all(abs(t - other) >= 3 for other in picks):
            picks.append(t)
        if len(picks) == 4:
            break
    events = []
    for idx, t in enumerate(sorted(picks), 1):
        event = {"id": idx, "at": float(t)}
        for label, at in (("before", max(0, t - 1)), ("after", t)):
            file = f"{label}-{idx}.jpg"
            ff(
                "-ss",
                str(at),
                "-i",
                root / "source.mp4",
                "-frames:v",
                "1",
                "-q:v",
                "3",
                root / file,
            )
            if not (root / file).is_file():
                raise MediaError("The video ended before a selected frame.")
            event[label] = file
        events.append(event)
    return events


def voice_length(path):
    try:
        with wave.open(str(path), "rb") as w:
            seconds = w.getnframes() / w.getframerate()
            if seconds <= 0:
                raise MediaError("The speech service produced an empty recording.")
            return seconds
    except (EOFError, wave.Error) as exc:
        raise MediaError("The speech recording could not be read.") from exc


def local_voice(text, path, voice="slt"):
    # Text is passed as a file, keeping user edits out of the filter expression.
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        line = Path(tmp) / "line.txt"
        line.write_text(text, encoding="utf8")
        try:
            ff(
                "-f",
                "lavfi",
                "-i",
                f"flite=textfile=line.txt:voice={voice}",
                "-ar",
                "24000",
                "-ac",
                "1",
                path.resolve(),
                cwd=tmp,
            )
        except MediaError:
            try:
                run(["espeak-ng", "-f", line, "-w", path.resolve()])
            except MediaError as exc:
                raise MediaError(
                    "Local narration failed. Check FFmpeg with Flite or install espeak-ng."
                ) from exc


def mix(source, root, scheduled, duration):
    import shutil

    placed = [c for c in scheduled if c["start"] is not None]
    if not placed:
        shutil.copyfile(source, root / "described.mp4")
        return
    inputs = ["-i", source]
    filters = []
    labels = ["[0:a]"]
    for index, cue in enumerate(placed, 1):
        inputs.extend(["-i", root / f"cue-{cue['id']}.wav"])
        delay = round(cue["start"] * 1000)
        filters.append(f"[{index}:a]adelay={delay}:all=1[n{index}]")
        labels.append(f"[n{index}]")
    filters.append(
        "".join(labels)
        + f"amix=inputs={len(labels)}:duration=first:normalize=0,alimiter=limit=0.95:latency=1[a]"
    )
    ff(
        *inputs,
        "-filter_complex",
        ";".join(filters),
        "-map",
        "0:v:0",
        "-map",
        "[a]",
        "-c:v",
        "copy",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        "-t",
        f"{duration:.3f}",
        "-movflags",
        "+faststart",
        root / "described.mp4",
    )
