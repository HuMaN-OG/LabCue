"""Local video preparation, frame sampling, waveform extraction, and audio mixing."""
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import wave
from pathlib import Path
import numpy as np
from PIL import Image, ImageChops, ImageStat


class MediaError(ValueError):
    pass


def run(args, timeout=300, cwd=None):
    try:
        result = subprocess.run([str(a) for a in args], capture_output=True, timeout=timeout, cwd=cwd)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise MediaError("Media processing failed to start or timed out. Check the FFmpeg installation.") from exc
    if result.returncode:
        raise MediaError("The media could not be decoded or encoded. Use an unlocked MP4/MOV with a standard video stream.")
    return result


def ff(*args, cwd=None):
    return run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y", *args], cwd=cwd)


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
    try:
        info = json.loads(raw.stdout)
        streams = info.get("streams", [])
        video = next(s for s in streams if s.get("codec_type") == "video" and not s.get("disposition", {}).get("attached_pic"))
        width, height, index = video["width"], video["height"], video["index"]
        if not all(type(n) is int for n in (width, height, index)) or index < 0:
            raise ValueError
    except (StopIteration, AttributeError, KeyError, ValueError, TypeError):
        raise MediaError("Choose an MP4 or MOV with a readable video stream.") from None
    if min(width, height) < 2 or width * height > 3840 * 2160:
        raise MediaError("Choose a video with dimensions up to 8.3 megapixels.")
    try:
        duration = float(info["format"]["duration"])
    except (KeyError, ValueError, TypeError):
        raise MediaError("The video has no readable duration.") from None
    limit = float(os.getenv("LABCUE_MAX_SECONDS", "300"))
    if not math.isfinite(duration) or not 1 <= duration <= limit + 0.06:
        raise MediaError(f"Choose a video between 1 and {limit:g} seconds.")
    has_audio = any(isinstance(s, dict) and s.get("codec_type") == "audio" for s in streams)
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
    ff("-i", root / "source.mp4", "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", root / "speech.wav")
    return duration, has_audio


def generate_poster(mp4_path, dest, duration):
    """Capture a representative poster frame for the project library."""
    at = min(max(0.0, duration * 0.2), 2.5)
    try:
        ff("-ss", f"{at:.3f}", "-i", mp4_path, "-frames:v", "1", "-q:v", "3", dest)
    except MediaError:
        pass


def generate_strip(mp4_path, folder, duration, count=12):
    """Capture evenly spaced timeline thumbnails for the multi-track editor."""
    count = max(4, min(int(count), 16))
    for i in range(count):
        at = min(max(0.0, (i + 0.5) * duration / count), max(0.0, duration - 0.1))
        dest = folder / f"strip-{i:02d}.jpg"
        if not dest.is_file():
            try:
                ff("-ss", f"{at:.3f}", "-i", mp4_path, "-frames:v", "1", "-vf", "scale=160:-2", "-q:v", "5", dest)
            except MediaError:
                break


def capture_cue_frames(mp4_path, folder, cue_id, at, duration):
    """Extract real before/after JPEG frames for a user-created or adjusted cue."""
    at = max(0.0, min(float(at), max(0.0, float(duration) - 0.05)))
    before_at = max(0.0, at - 1.0)
    files = {}
    for label, ts in (("before", before_at), ("after", at)):
        name = f"{label}-{cue_id}.jpg"
        ff("-ss", f"{ts:.3f}", "-i", mp4_path, "-frames:v", "1", "-q:v", "3", folder / name)
        if not (folder / name).is_file():
            raise MediaError("The video ended before a selected frame.")
        files[label] = name
    return files


def waveform_peaks(wav_or_mp4, dest_json=None, bins=480):
    """Compute normalized RMS/peak envelope buckets from actual PCM audio samples."""
    path = Path(wav_or_mp4)
    if dest_json and Path(dest_json).is_file():
        try:
            return json.loads(Path(dest_json).read_text("utf8"))
        except (OSError, ValueError):
            pass

    def _from_wav(wav_file: Path):
        with wave.open(str(wav_file), "rb") as w:
            rate = w.getframerate()
            frames = w.getnframes()
            channels = w.getnchannels()
            width = w.getsampwidth()
            raw = w.readframes(frames)
        duration = frames / rate if rate else 0.0
        if not frames or width != 2:
            return {"bins": bins, "duration": duration, "peaks": [0.0] * bins}
        samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
        if channels > 1:
            samples = samples.reshape(-1, channels).mean(axis=1)
        peaks = []
        n = len(samples)
        for i in range(bins):
            lo = int(i * n / bins)
            hi = max(lo + 1, int((i + 1) * n / bins))
            chunk = samples[lo:min(hi, n)]
            val = float(np.sqrt(np.mean(chunk * chunk))) if len(chunk) else 0.0
            peaks.append(round(min(1.0, val * 2.4), 4))
        return {"bins": bins, "duration": round(duration, 3), "peaks": peaks}

    if path.suffix.lower() == ".wav" and path.is_file():
        data = _from_wav(path)
    else:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_wav = Path(tmp) / "audio.wav"
            ff("-i", path, "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", tmp_wav)
            data = _from_wav(tmp_wav)
    if dest_json:
        Path(dest_json).write_text(json.dumps(data), encoding="utf8")
    return data


def audible_spans(wav, duration):
    result = run(
        ["ffmpeg", "-hide_banner", "-nostdin", "-i", wav, "-af", "silencedetect=n=-38dB:d=0.30", "-f", "null", "-"]
    )
    quiet = []
    start = None
    for kind, value in re.findall(r"silence_(start|end):\s*(-?[\d.]+)", result.stderr.decode(errors="replace")):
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


def sample_events(root, duration):
    # Explicit timestamps keep the before/after evidence aligned with playback.
    thumbnails = root / "thumbs"
    thumbnails.mkdir(exist_ok=True)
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
            ff("-ss", str(at), "-i", root / "source.mp4", "-frames:v", "1", "-q:v", "3", root / file)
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


def apply_rate(src_wav, dest_wav, rate=1.0):
    rate = max(0.75, min(1.5, float(rate)))
    if abs(rate - 1.0) <= 0.02:
        if Path(src_wav).resolve() != Path(dest_wav).resolve():
            shutil.copyfile(src_wav, dest_wav)
        return
    ff("-i", src_wav, "-af", f"atempo={rate:.2f}", "-ar", "24000", "-ac", "1", dest_wav)


def local_voice(text, path, voice="slt", rate=1.0):
    # Text is passed as a file, keeping user edits out of the filter expression.
    if not re.fullmatch(r"[a-z0-9_-]{2,20}", str(voice)):
        voice = "slt"
    rate = max(0.75, min(1.5, float(rate)))
    with tempfile.TemporaryDirectory() as tmp:
        line = Path(tmp) / "line.txt"
        line.write_text(text, encoding="utf8")
        raw_out = Path(tmp) / "raw.wav"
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
                raw_out,
                cwd=tmp,
            )
        except MediaError:
            run(["espeak-ng", "-f", line, "-w", raw_out])
        apply_rate(raw_out, Path(path).resolve(), rate)


def mix(source, root, scheduled, duration):
    placed = [c for c in scheduled if c["start"] is not None]
    if not placed:
        shutil.copyfile(source, root / "described.mp4")
        ff(
            "-f",
            "lavfi",
            "-i",
            "anullsrc=r=24000:cl=mono",
            "-t",
            f"{duration:.3f}",
            "-c:a",
            "pcm_s16le",
            root / "description-track.wav",
        )
        return
    inputs = ["-i", source]
    filters = []
    labels = ["[0:a]"]
    ad_inputs = ["-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono"]
    ad_filters = []
    ad_labels = ["[0:a]"]
    for index, cue in enumerate(placed, 1):
        cue_wav = root / f'cue-{cue["id"]}.wav'
        inputs.extend(["-i", cue_wav])
        ad_inputs.extend(["-i", cue_wav])
        delay = round(cue["start"] * 1000)
        filters.append(f"[{index}:a]adelay={delay}:all=1[n{index}]")
        labels.append(f"[n{index}]")
        ad_filters.append(f"[{index}:a]adelay={delay}:all=1[ad{index}]")
        ad_labels.append(f"[ad{index}]")
    filters.append(
        "".join(labels) + f"amix=inputs={len(labels)}:duration=first:normalize=0,alimiter=limit=0.95:latency=1[a]"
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
    ad_filters.append(
        "".join(ad_labels) + f"amix=inputs={len(ad_labels)}:duration=first:normalize=0,alimiter=limit=0.95:latency=1[ad]"
    )
    ff(
        *ad_inputs,
        "-filter_complex",
        ";".join(ad_filters),
        "-map",
        "[ad]",
        "-t",
        f"{duration:.3f}",
        "-ar",
        "24000",
        "-ac",
        "1",
        "-c:a",
        "pcm_s16le",
        root / "description-track.wav",
    )
