"""Optional extended description made only from a completed, local export."""

import json
import math
import re
import shutil
from pathlib import Path

import numpy as np

import media
from timeline import captions, stamp

FILES = {"extended.mp4", "extended.vtt", "timing.json"}
FPS = 24
RATE = 48000
SAMPLES = RATE // FPS
FRAME_BYTES = SAMPLES * 4  # stereo, signed 16-bit PCM
PAD = 3  # 125 ms on each side of the additional voice
PCM = ("-vn", "-ac", "2", "-ar", str(RATE), "-f", "s16le")


def ready(root):
    return all((root / "extended" / name).is_file() for name in FILES)


def validate(root, latest):
    missed = [row for row in latest["cues"] if row["start"] is None]
    if not missed:
        raise media.MediaError("All selected lines already fit in the standard video.")
    if not (root / "described.mp4").is_file() or not (root / "review.json").is_file():
        raise media.MediaError("The standard export is incomplete. Generate it again.")
    for row in missed:
        name = f"pause-{row['id']}.wav"
        if (
            not re.fullmatch(r"pause-[1-9][0-9]*\.wav", name)
            or row.get("pause_audio") != name
            or not (root / name).is_file()
        ):
            raise media.MediaError("Missing saved narration. Generate a new standard export first.")
    return sorted(missed, key=lambda row: (row["at"], row["id"]))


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
        f"aresample={RATE},apad,atrim=end_sample={frames * SAMPLES}",
        *PCM,
        base,
    )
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
            media.ff("-i", root / cue["pause_audio"], *PCM, line)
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
    probe = media.run(["ffprobe", "-v", "error", "-show_streams", "-of", "json", output])
    streams = {s["codec_type"]: s for s in json.loads(probe.stdout)["streams"]}
    if int(streams["video"]["nb_frames"]) != total or any(
        abs(float(streams[k]["duration"]) - total / FPS) > 1 / FPS for k in ("audio", "video")
    ):
        raise media.MediaError("Extended video and audio lengths disagree. Standard export retained.")
    return total


def build(root: Path, data, progress):
    latest = data["latest_export"]
    if ready(root):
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
        extra = [dict(h, text=c["text"]) for h, c in zip(holds, missed, strict=True)]
        captions(output / "extended.vtt", _shift(data["phrases"], holds), [*_shift(mixed, holds), *extra])
        report = {
            "version": root.name,
            "fps": FPS,
            "source_frames": frames,
            "total_frames": total,
            "standard_lines": len(mixed),
            "extended_lines": len(mixed) + len(holds),
            "holds": holds,
        }
        (output / "timing.json").write_text(json.dumps(report, indent=2), encoding="utf8")
        progress(4, "Saving extended video and captions")
        output.rename(root / "extended")
        return {"version": root.name, "cached": False}
    finally:
        shutil.rmtree(work, ignore_errors=True)
