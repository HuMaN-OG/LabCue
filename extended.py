"""Optional extended description made only from a completed, local export."""

import hashlib
import json
import math
import re
import shutil
import wave
from functools import lru_cache
from pathlib import Path

import numpy as np

import media
from bundles import SELECTOR, active_directory
from bundles import publish as _publish
from timeline import caption_text, stamp

FILES = {"extended.mp4", "extended.vtt", "timing.json"}
FPS = 24
RATE = 48000
SAMPLES = RATE // FPS
FRAME_BYTES = SAMPLES * 4  # stereo, signed 16-bit PCM
PAD = 3  # 125 ms on each side of the additional voice
PCM = ("-vn", "-ac", "2", "-ar", str(RATE), "-f", "s16le")


def file_digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _signature(path):
    # A rename, edit or truncation invalidates the cached check, including on
    # subsequent video range requests. Never cache transcripts or media bytes.
    if path.is_symlink() or not path.is_file():
        raise ValueError("Missing export file.")
    stat = path.stat()
    return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns


def inspect_copy(root):
    """Return verified playback times or None. Never serve a partial bundle."""
    result = resolve_copy(root)
    return result[1] if result else None


def resolve_copy(root):
    """Keep the path used for validation paired with its verified timing."""
    try:
        output = active_directory(root)
        files = [root / "review.json", *(output / name for name in sorted(FILES))]
        return output, _checked_copy(root, output, tuple(_signature(path) for path in files))
    except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError, RecursionError):
        return None


@lru_cache(maxsize=32)
def _checked_copy(root, output, signature):
    review = json.loads((root / "review.json").read_text("utf8"))
    info = json.loads((output / "timing.json").read_text("utf8"))
    if info["version"] != root.name:
        raise ValueError("Wrong export version.")
    timing, expected = _timeline(review, info)
    if (output / "extended.vtt").read_text("utf8") != expected:
        raise ValueError("Captions do not match the saved review.")
    video = output / "extended.mp4"
    # Older bundles predate the checksum. Check their streams and timeline too.
    _probe(video, info["total_frames"])
    if "video_sha256" in info and info["video_sha256"] != file_digest(video):
        raise ValueError("The extended video changed.")
    return timing


def status(root, latest):
    timing = inspect_copy(root)
    if timing is not None:
        return {"extended_ready": True, "extended_timing": timing}
    result = {"extended_ready": False}
    if any(c["start"] is None for c in latest["cues"]):
        try:
            validate(root, latest)
        except media.MediaError:
            result["extended_issue"] = "missing_source"
        else:
            if any((root / name).exists() for name in ("extended", ".extended-work", SELECTOR)):
                result["extended_issue"] = "incomplete"
    return result


def validate(root, latest):
    missed = [row for row in latest["cues"] if row["start"] is None]
    if not missed:
        raise media.MediaError("All selected lines already fit in the standard video.")
    if not (root / "described.mp4").is_file() or not (root / "review.json").is_file():
        raise media.MediaError("The standard export is incomplete. Generate it again.")
    try:
        review = json.loads((root / "review.json").read_text("utf8"))
        if review["cues"] != latest["cues"]:
            raise ValueError
    except (KeyError, OSError, TypeError, ValueError, RecursionError):
        raise media.MediaError("The saved review changed. Generate a new standard export first.") from None
    for row in missed:
        _validate_voice(root, row)
    return sorted(missed, key=lambda row: (row["at"], row["id"]))


def check_voice_digest(path, row):
    # Legacy exports only recorded the duration and the WAV filename.
    if "pause_sha256" in row and file_digest(path) != row["pause_sha256"]:
        raise media.MediaError("Saved narration changed. Generate a new standard export first.")


def _validate_voice(root, row):
    name = f"pause-{row['id']}.wav"
    if (
        not re.fullmatch(r"pause-[1-9][0-9]*\.wav", name)
        or row.get("pause_audio") != name
        or (root / name).is_symlink()
        or not (root / name).is_file()
    ):
        raise media.MediaError("Missing saved narration. Generate a new standard export first.")
    try:
        check_voice_digest(root / name, row)
        with wave.open(str(root / name), "rb") as wav:
            count = wav.getnframes()
            length = count / wav.getframerate()
            if not count or abs(length - row["length"]) > 1 / wav.getframerate():
                raise ValueError
            # A truncated file can still have a valid WAV header.
            wav.setpos(count - 1)
            if len(wav.readframes(1)) != wav.getnchannels() * wav.getsampwidth():
                raise ValueError
    except (EOFError, OSError, ValueError, KeyError, TypeError, wave.Error, ZeroDivisionError):
        raise media.MediaError("Incomplete saved narration. Generate a new standard export first.") from None


def voice_available(path):
    """Never stream a different line under an approved description."""
    try:
        review = json.loads((path.parent / "review.json").read_text("utf8"))
        matches = [c for c in review["cues"] if c.get("pause_audio") == path.name and c["start"] is None]
        if len(matches) != 1:
            return False
        _validate_voice(path.parent, matches[0])
        return True
    except (AttributeError, KeyError, OSError, TypeError, ValueError, RecursionError):
        return False


def _cut(audio, first, last, phrases, mixed, frames):
    """Prefer a phrase break and low energy within one second of the change."""
    # A line already in the MP4 must finish uninterrupted, even if that
    # delays this hold past the normal lookahead.
    for cue in sorted(mixed, key=lambda c: c["start"]):
        if cue["start"] < first / FPS < cue["end"]:
            first = min(frames, math.ceil(cue["end"] * FPS))
    last = max(first, min(last, first + FPS))
    candidates = []
    for tick in range(first, last + 1):
        t = tick / FPS
        if any(c["start"] < t < c["end"] for c in mixed):
            continue
        inside = any(p["start"] < t < p["end"] for p in phrases)
        audio.seek(tick * FRAME_BYTES - FRAME_BYTES // 2)
        window = np.frombuffer(audio.read(FRAME_BYTES), dtype="<i2").astype(np.float32)
        energy = float(np.mean(window * window))
        candidates.append((inside, energy, tick))
    return min(candidates)[2]


def _copy_frames(source, dest, frames):
    while frames > 0:
        count = min(frames, FPS)
        block = source.read(count * FRAME_BYTES)
        if len(block) != count * FRAME_BYTES:
            raise media.MediaError("Incomplete audio during extended export.")
        dest.write(block)
        frames -= count


def _assemble(root, work, data, missed, mixed, frames, checkpoint):
    # Use one integer clock for samples, held frames and captions. Decode
    # the existing mix once. Keep only short audio windows in memory.
    base = work / "base.pcm"
    media.ff(
        "-i",
        root / "described.mp4",
        "-af",
        f"aresample={RATE},apad=pad_len={SAMPLES},atrim=end_sample={frames * SAMPLES}",
        *PCM,
        base,
    )
    if base.stat().st_size != frames * FRAME_BYTES:
        raise media.MediaError("Incomplete standard audio. Generate a new standard export first.")
    holds = []
    cursor = 0
    inserted = 0
    with base.open("rb") as audio, (work / "mix.pcm").open("wb") as dest:
        for i, cue in enumerate(missed):
            checkpoint()
            first = min(frames, max(cursor, math.ceil(cue["at"] * FPS) + 1))
            last = min(
                (math.floor(c["at"] * FPS) for c in data["cues"] if c["at"] > cue["at"]), default=frames
            )
            cut = _cut(audio, first, min(frames, last), data["phrases"], mixed, frames)
            if i and missed[i - 1]["at"] == cue["at"]:
                cut = cursor
            audio.seek(cursor * FRAME_BYTES)
            _copy_frames(audio, dest, cut - cursor)
            line = work / "line.pcm"
            # A player or external editor can change the source after preflight.
            # Check the exact bytes we hand to FFmpeg in the private work folder.
            voice_input = work / "line.wav"
            shutil.copyfile(root / cue["pause_audio"], voice_input)
            check_voice_digest(voice_input, cue)
            media.ff("-i", voice_input, *PCM, line)
            size = line.stat().st_size
            if not size or size % 4:
                raise media.MediaError("The saved description has no usable audio.")
            length = math.ceil(size / FRAME_BYTES) + PAD * 2
            dest.write(bytes(PAD * FRAME_BYTES))
            with line.open("rb") as voice:
                shutil.copyfileobj(voice, dest)
            dest.write(bytes((length - PAD) * FRAME_BYTES - size))
            start = (cut + inserted + PAD) / FPS
            holds.append(
                {
                    "id": cue["id"],
                    "source_frame": cut,
                    "added_frames": length,
                    "start": start,
                    "end": start + size / (4 * RATE),
                }
            )
            inserted += length
            cursor = cut
        _copy_frames(audio, dest, frames - cursor)
    return holds


def _shift(rows, holds):
    """Split captions spanning a hold. A caption ending at a cut stays before it."""
    for row in rows:
        offset = 0
        left, right = row["start"], row["end"]
        for hold in holds:
            cut = hold["source_frame"] / FPS
            if cut >= right:
                break
            if left < cut and stamp(left + offset / FPS) != stamp(cut + offset / FPS):
                yield {**row, "start": left + offset / FPS, "end": cut + offset / FPS}
            left = max(left, cut)
            offset += hold["added_frames"]
        if left < right and stamp(left + offset / FPS) != stamp(right + offset / FPS):
            yield {**row, "start": left + offset / FPS, "end": right + offset / FPS}


def _timeline(review, info):
    """Derive both player positions and captions from one checked 24 Hz clock."""
    rows = review["cues"]
    frames = math.ceil(review["duration"] * FPS)
    mixed = [row for row in rows if row["start"] is not None]
    missed = sorted((row for row in rows if row["start"] is None), key=lambda row: (row["at"], row["id"]))
    holds = info["holds"]
    if (
        not missed or info["fps"] != FPS or info["source_frames"] != frames
        or info["standard_lines"] != len(mixed) or info["extended_lines"] != len(rows)
        or len({row["id"] for row in rows}) != len(rows) or len(holds) != len(missed)
    ):
        raise ValueError("Inconsistent extended export counts.")
    previous = offset = 0
    extra = []
    for cue, hold in zip(missed, holds, strict=True):
        cut, added = hold["source_frame"], hold["added_frames"]
        start, end = hold["start"], hold["end"]
        if (
            type(cut) is not int or type(added) is not int or hold["id"] != cue["id"]
            or not max(previous, min(frames, math.ceil(cue["at"] * FPS) + 1)) <= cut <= frames
            or any(c["start"] < cut / FPS < c["end"] for c in mixed)
            or start != (cut + offset + PAD) / FPS or not start < end
            or not math.isclose(end - start, cue["length"], abs_tol=2 / RATE)
            or added != math.ceil(round((end - start) * RATE) / SAMPLES) + PAD * 2
        ):
            raise ValueError("Invalid extended narration interval.")
        extra.append({**hold, "text": cue["text"]})
        previous = cut
        offset += added
    if frames + offset != info["total_frames"]:
        raise ValueError("Inconsistent extended duration.")
    shifted = list(_shift(mixed, holds))
    if len(shifted) != len(mixed):
        raise ValueError("Missing standard narration.")
    lines = sorted(shifted + extra, key=lambda c: c["start"])
    timing = {
        "duration": info["total_frames"] / FPS,
        "lines": [{"id": c["id"], "start": c["start"], "end": c["end"]} for c in lines],
    }
    return timing, caption_text(_shift(review["phrases"], holds), lines)


def _encode(root, work, output, frames, holds):
    total = frames + sum(h["added_frames"] for h in holds)
    # Delay subsequent frames. The second fps filter repeats the last visible
    # picture. One sentinel frame makes a hold at the very end work as well.
    offsets = "".join(f"+{h['added_frames']}*gte(N\\,{h['source_frame']})" for h in holds)
    video = (
        f"fps={FPS},tpad=stop_mode=clone:stop=-1,trim=end_frame={frames + 1},"
        f"settb=1/{FPS},setpts=N{offsets},fps={FPS},trim=end_frame={total}"
    )
    media.ff(
        "-i",
        root / "described.mp4",
        "-f",
        "s16le",
        "-ar",
        str(RATE),
        "-ac",
        "2",
        "-i",
        work / "mix.pcm",
        "-map",
        "0:v:0",
        "-map",
        "1:a:0",
        "-vf",
        video,
        "-c:v",
        "libx264",
        "-threads",
        "2",
        "-preset",
        "veryfast",
        "-crf",
        "20",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "160k",
        "-movflags",
        "+faststart",
        output,
    )
    _probe(output, total)
    return total


def _probe(output, total):
    probe = media.run(["ffprobe", "-v", "error", "-protocol_whitelist", "file,pipe",
                       "-f", "mov", "-show_streams", "-of", "json", output], timeout=15)
    streams = {s["codec_type"]: s for s in json.loads(probe.stdout)["streams"]}
    if int(streams["video"]["nb_frames"]) != total or any(
        not math.isclose(float(streams[k]["duration"]), total / FPS, abs_tol=1 / FPS)
        for k in ("audio", "video")
    ):
        raise media.MediaError("Extended video and audio lengths disagree. Standard export retained.")


def build(root: Path, data, progress):
    latest = data["latest_export"]
    if inspect_copy(root) is not None:
        return {"version": root.name, "cached": True}
    missed = validate(root, latest)
    mixed = [row for row in latest["cues"] if row["start"] is not None]
    frames = math.ceil(data["duration"] * FPS)
    work = root / ".extended-work"
    # Only the single media worker owns this private staging directory.
    if work.exists():
        shutil.rmtree(work)
    output = work / "complete"
    output.mkdir(parents=True)
    try:

        def checkpoint():
            progress(1, "Preparing audio from the saved descriptions")

        checkpoint()
        holds = _assemble(root, work, data, missed, mixed, frames, checkpoint)
        progress(2, "Holding the picture while each extra line plays")
        total = _encode(root, work, output / "extended.mp4", frames, holds)
        progress(3, "Aligning instructor and description captions")
        report = {
            "version": root.name,
            "fps": FPS,
            "source_frames": frames,
            "total_frames": total,
            "standard_lines": len(mixed),
            "extended_lines": len(mixed) + len(holds),
            "holds": holds,
            "video_sha256": file_digest(output / "extended.mp4"),
        }
        review = json.loads((root / "review.json").read_text("utf8"))
        if review["cues"] != latest["cues"] or review["phrases"] != data["phrases"]:
            raise media.MediaError("The saved review changed. Generate a new standard export first.")
        _, text = _timeline(review, report)
        (output / "extended.vtt").write_text(text, encoding="utf8")
        (output / "timing.json").write_text(json.dumps(report, indent=2), encoding="utf8")
        progress(4, "Saving extended video and captions")
        try:
            _publish(root, output)
        except PermissionError:
            raise media.MediaError(
                "Could not save the copy. Close the player, check folder permissions and retry."
            ) from None
        return {"version": root.name, "cached": False}
    finally:
        shutil.rmtree(work, ignore_errors=True)
