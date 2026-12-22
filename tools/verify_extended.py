"""Read a local LabCue export and report timing and waveform evidence without user text."""

import argparse
import json
import math
import os
import re
import sys
from html import escape
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import extended
import media
from bundles import active_directory
from timeline import stamp

RATE = 24000


def _decode(path):
    args = [
        "ffmpeg",
        "-v",
        "error",
        "-nostdin",
        "-protocol_whitelist",
        "file,pipe",
        "-f",
        "wav" if path.suffix == ".wav" else "mov",
        "-i",
        path,
        "-vn",
        "-ac",
        "1",
        "-ar",
        str(RATE),
        "-f",
        "s16le",
        "pipe:1",
    ]
    return np.frombuffer(media.run(args).stdout, dtype="<i2")


def _similarity(pairs):
    # Cosine similarity at zero lag. Accumulate per block to bound float storage.
    aa = ab = bb = 0.0
    for left, right in pairs:
        if len(left) != len(right):
            raise ValueError("Mismatched sample counts.")
        for start in range(0, len(left), RATE):
            a = left[start : start + RATE].astype(float)
            b = right[start : start + RATE].astype(float)
            aa += float(np.sum(a * a))
            ab += float(np.sum(a * b))
            bb += float(np.sum(b * b))
    if not aa or not bb:
        return None
    return round(ab / math.sqrt(aa * bb), 6)


def verify(root):
    """Read a trusted version directory. No output media, paths, IDs or words in results."""
    root = root.resolve()
    destination = active_directory(root)
    info = json.loads((destination / "timing.json").read_text("utf8"))
    report = json.loads((root / "review.json").read_text("utf8"))
    captions = (destination / "extended.vtt").read_text("utf8")
    fps = info["fps"]
    if info["version"] != root.name or fps != 24:
        raise ValueError("Unexpected export version or frame rate.")
    _, expected_captions = extended._timeline(report, info)
    blocks = set(captions.rstrip("\n").split("\n\n"))
    missed = {c["id"]: c for c in report["cues"] if c["start"] is None}
    frame_samples = RATE // fps
    base = _decode(root / "described.mp4")
    output = _decode(destination / "extended.mp4")
    total = info["total_frames"] * frame_samples
    output_delta = len(output) - total
    if abs(output_delta) > frame_samples:
        raise ValueError("Unexpected extended audio length.")
    # AAC packets and video frames have different lengths. Normalize only
    # the comparison tail, never an insertion, hold boundary or saved file.
    if output_delta < 0:
        output = np.pad(output, (0, -output_delta))
    else:
        output = output[:total]
    # Empty source tails of at most a frame are padded for the 24 Hz timeline.
    needed = info["source_frames"] * frame_samples
    if len(base) < needed:
        if needed - len(base) > frame_samples:
            raise ValueError("Incomplete source audio.")
        base = np.pad(base, (0, needed - len(base)))
    cursor = offset = 0
    retained = []
    similarities = []
    caption_matches = 0
    for h in info["holds"]:
        row = missed.pop(h["id"])
        if type(row["id"]) is not int or row["id"] < 1:
            raise ValueError("Invalid cue.")
        cut = h["source_frame"] * frame_samples
        added = h["added_frames"] * frame_samples
        start = round(h["start"] * RATE)
        end = round(h["end"] * RATE)
        if not (cursor <= cut <= needed and cut + offset <= start < end <= cut + offset + added):
            raise ValueError("Narration falls outside its hold.")
        retained.append((base[cursor:cut], output[cursor + offset : cut + offset]))
        path = root / f"pause-{row['id']}.wav"
        extended.check_voice_digest(path, row)
        voice = _decode(path)
        if abs(len(voice) - (end - start)) > 1:
            raise ValueError("Saved line has a different length.")
        count = min(len(voice), end - start)
        similarity = _similarity([(voice[:count], output[start : start + count])])
        if similarity is None:
            raise ValueError("Silent narration in the saved line or its insertion.")
        similarities.append(similarity)
        expected = f"{stamp(h['start'])} --> {stamp(h['end'])}\n[Audio description] " + escape(
            " ".join(row["text"].split())
        )
        caption_matches += int(expected in blocks)
        cursor = cut
        offset += added
    if missed or needed + offset != info["total_frames"] * frame_samples:
        raise ValueError("Missing holds or inconsistent timeline.")
    retained.append((base[cursor:needed], output[cursor + offset : needed + offset]))
    retained_similarity = _similarity(retained)
    if retained_similarity is None and np.any(base[:needed]):
        raise ValueError("Missing original audio in the extended track.")
    return {
        "selected": len(report["cues"]),
        "standard_narrated": sum(c["start"] is not None for c in report["cues"]),
        "insertions": len(similarities),
        "matching_inserted_captions": caption_matches,
        "captions_match": captions == expected_captions,
        "output_sample_delta": output_delta,
        "source_seconds": report["duration"],
        "extended_seconds": round(info["total_frames"] / fps, 3),
        "retained_audio_similarity": retained_similarity,
        "inserted_audio_similarities": similarities,
    }


def find_version(prefix):
    if not re.fullmatch("[a-f0-9]{8,32}", prefix):
        raise ValueError("Use the 8 to 32 character hexadecimal export version.")
    jobs = Path(os.environ.get("LABCUE_DATA_DIR", ROOT / "data"))
    matches = []
    for path in jobs.glob("*/" + prefix + "*"):
        if not path.is_symlink() and re.fullmatch("[a-f0-9]{32}", path.name):
            try:
                if (active_directory(path) / "timing.json").is_file():
                    matches.append(path)
            except (OSError, ValueError):
                continue
    if len(matches) != 1:
        raise ValueError("Use a unique version or specify the export directory with --folder.")
    return matches[0]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--version", help="Version shown in Export Centre")
    target.add_argument("--folder", type=Path, help="Trusted LabCue export directory containing review.json")
    args = parser.parse_args()
    try:
        result = verify(args.folder or find_version(args.version))
        print(json.dumps(result, indent=2))
        if not result["captions_match"] or result["matching_inserted_captions"] != result["insertions"]:
            parser.exit(1, "Extended captions differ from the saved review. Rebuild the extended copy.\n")
    except (ValueError, KeyError, OSError, TypeError, OverflowError):
        parser.exit(1, "Cannot verify this copy. Check the version, files and FFmpeg installation.\n")
