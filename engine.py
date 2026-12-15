"""Evidence-grounded local analysis. All algorithms here are heuristics except OCR/ASR."""

import hashlib
import os
import re
import subprocess
from pathlib import Path

import cv2
import numpy as np

import media


class OCRError(Exception):
    pass


def local_ocr(path):
    try:
        result = subprocess.run(
            ["tesseract", str(path), "stdout", "--psm", "11", "tsv"],
            capture_output=True,
            timeout=15,
            check=True,
        )
        import csv
        import io

        lines = {}
        for row in csv.DictReader(
            io.StringIO(result.stdout.decode("utf8", "replace")), delimiter="\t"
        ):
            text = (row.get("text") or "").strip()
            if text and float(row["conf"]) >= 65:
                key = tuple(
                    row[k] for k in ("page_num", "block_num", "par_num", "line_num")
                )
                lines.setdefault(key, []).append(text)
        return [" ".join(words) for words in lines.values()]
    except (
        OSError,
        subprocess.SubprocessError,
        ValueError,
        KeyError,
        TypeError,
    ) as exc:
        raise OCRError(
            "Local OCR unavailable. Check Tesseract and its English data."
        ) from exc


def transcribe(wav, busy, duration):
    """Offline model path only; never auto-download weights. FFmpeg PocketSphinx fallback."""
    if not busy:
        return [], "no-audible-audio"
    model = os.getenv("LABCUE_WHISPER_MODEL", "")
    if model:
        if not Path(model).is_dir():
            raise media.MediaError("Local Whisper model directory not found.")
        try:
            from faster_whisper import WhisperModel

            segments, _ = WhisperModel(
                model, device="cpu", compute_type="int8", local_files_only=True
            ).transcribe(str(wav), vad_filter=True)
            return [
                {"start": s.start, "end": min(duration, s.end), "text": s.text.strip()}
                for s in segments
                if s.text.strip() and min(duration, s.end) > s.start >= 0
            ], "faster-whisper-local"
        except (ImportError, OSError, RuntimeError, ValueError) as exc:
            raise media.MediaError(
                "Unable to run the selected local Whisper model. Check faster-whisper and the model directory."
            ) from exc
    # FFmpeg normally uses its system data. An explicit model directory also
    # works where distribution data packages are unavailable. No Python
    # PocketSphinx extension is needed or loaded.
    cwd = None
    asr = "asr"
    model_path = os.getenv("LABCUE_POCKETSPHINX_MODEL", "").strip()
    if model_path:
        cwd = Path(model_path).resolve()
        if not all((cwd / item).is_file() for item in ("en-us/mdef", "cmudict-en-us.dict", "en-us.lm.bin")):
            return [], "unavailable: incomplete English PocketSphinx model directory"
        asr += "=hmm=en-us:dict=cmudict-en-us.dict:lm=en-us.lm.bin"
    try:
        r = media.run(
            [
                "ffmpeg",
                "-hide_banner",
                "-nostdin",
                "-i",
                wav.resolve(),
                "-af",
                f"apad=pad_dur=0.8,{asr},ametadata=mode=print:key=lavfi.asr.text",
                "-f",
                "null",
                "-",
            ],
            timeout=300,
            cwd=cwd,
        )
    except media.MediaError:
        return (
            [],
            "unavailable: install FFmpeg with ASR and a PocketSphinx English model",
        )
    phrases = []
    for match in re.finditer(
        r"pts_time:([\d.]+)[^\n]*\n[^\n]*lavfi\.asr\.text=([^\n]+)",
        r.stderr.decode(errors="replace"),
    ):
        end = float(match[1])
        text = match[2].strip()
        candidates = [
            s
            for s in busy
            if s["end"] <= end + 0.15
            and s["end"] >= end - 3
            and (not phrases or s["end"] > phrases[-1]["end"])
        ]
        if candidates and text:
            span = candidates[-1]
            phrases.append({**span, "text": text})
    return phrases, "pocketsphinx-ffmpeg (approximate audible-span timestamps)"


def detect(root, duration, limit=30, should_cancel=None):
    """4 Hz sampling, regional differences, structural similarity and persistence."""
    cap = cv2.VideoCapture(str(root / "source.mp4"))
    if not cap.isOpened():
        raise media.MediaError("Cannot decode frames.")

    # Normalized video is constant frame rate. Decode once in order, caching
    # the look-ahead frame instead of repeatedly seeking to earlier keyframes.
    fps = cap.get(cv2.CAP_PROP_FPS)
    position = -1
    current = None

    def frame(t):
        nonlocal position, current
        target = round(t * fps)
        if position == target:
            return current
        while position < target:
            if not cap.grab():
                return None
            position += 1
        ok, current = cap.retrieve()
        if not ok:
            raise media.MediaError("Missing video sample during analysis.")
        return current

    def small(img):
        return cv2.resize(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), (320, 180))

    def delta(a, b):
        d = cv2.absdiff(a, b)
        mask = (d > 22).astype("uint8")
        # Approximate global SSIM; regional mask also retains small UI changes.
        x = a.astype("float32")
        y = b.astype("float32")
        mx = x.mean()
        my = y.mean()
        ssim = ((2 * mx * my + 6.5) * (2 * ((x - mx) * (y - my)).mean() + 58.5)) / (
            (mx * mx + my * my + 6.5) * (x.var() + y.var() + 58.5)
        )
        return float(mask.mean()), float(ssim), mask

    events = []
    try:
        if not 0 < fps <= 240:
            raise media.MediaError("Invalid normalized frame rate.")
        baseline = frame(0)
        if baseline is None:
            raise media.MediaError("No readable first frame.")
        base = small(baseline)
        t = 0.25
        while t + 0.25 < duration and len(events) < limit:
            if should_cancel and should_cancel():
                raise media.MediaError("Processing cancelled by user.")
            img = frame(t)
            if img is None:
                break
            cur = small(img)
            changed, sim, mask = delta(base, cur)
            if changed >= 0.005 and (sim < 0.995 or changed >= 0.012):
                confirm = frame(t + 0.25)
                if confirm is not None and delta(cur, small(confirm))[0] < 0.008 and delta(base, small(confirm))[0] >= 0.005:
                    idx = len(events) + 1
                    before = f"before-{idx}.jpg"
                    after = f"after-{idx}.jpg"
                    if not cv2.imwrite(str(root / before), baseline) or not cv2.imwrite(str(root / after), confirm):
                        raise media.MediaError("Cannot save evidence.")
                    yy, xx = np.where(mask)
                    box = [
                        round(float(xx.min()) / 320, 3),
                        round(float(yy.min()) / 180, 3),
                        round(float(xx.max() + 1) / 320, 3),
                        round(float(yy.max() + 1) / 180, 3),
                    ]
                    events.append(
                        dict(
                            id=idx,
                            at=round(t, 3),
                            before=before,
                            after=after,
                            changed_fraction=round(changed, 4),
                            structural_similarity=round(sim, 4),
                            region=box,
                            importance=2 if changed >= 0.03 else 1,
                        )
                    )
                    baseline = confirm
                    base = small(confirm)
                    t += 0.5
                    continue
            t += 0.25
    finally:
        cap.release()
    return events


def _classify_change_type(event, new_lines):
    if event.get("user_created"):
        return "user_created"
    changed = float(event.get("changed_fraction") or 0.0)
    ssim = float(event.get("structural_similarity") or 1.0)
    if changed >= 0.2 or ssim < 0.85:
        return "major_screen_transition"
    if new_lines and changed < 0.08:
        return "new_onscreen_text"
    if changed >= 0.03:
        return "significant_visual_change"
    return "subtle_ui_change"


def _build_evidence_summary(event, new_lines, nearby, category, transcript_available):
    items = []
    if event.get("changed_fraction") is not None:
        items.append(f"{round(event['changed_fraction'] * 100, 1)}% frame pixels changed")
    if event.get("structural_similarity") is not None:
        items.append(f"SSIM {event['structural_similarity']:.3f}")
    if new_lines:
        items.append(f"{len(new_lines)} new OCR line{'s' if len(new_lines) != 1 else ''}")
    else:
        items.append("No new OCR text detected")
    if not transcript_available:
        items.append("Transcript unavailable for lexical comparison")
    elif nearby:
        items.append(f"Nearby speech lexical state: {category}")
    else:
        items.append("No nearby speech detected within ±4s")
    return items


def annotate_single(event, phrases, root, ocr=local_ocr, transcript_available=True):
    """Compute OCR diff, lexical redundancy classification, and evidence summary for one event."""
    event.pop("ocr_error", None)
    try:
        before = ocr(root / event["before"])
        after = ocr(root / event["after"])
    except OCRError as exc:
        before, after = [], []
        event["ocr_error"] = str(exc)
    existing = {s.casefold() for s in before}
    new = [s for s in after if s.casefold() not in existing][:8]
    visible = "; ".join(new[:2])[:160]
    text = ("New visible text: " + visible + ".") if visible else ""
    change_type = _classify_change_type(event, new)
    event.update(
        text=text,
        ocr_before=before,
        ocr_after=after,
        new_text=new,
        change_type=change_type,
        evidence_quality=event.get("ocr_error") or ("OCR text available, verify" if new else "Visual change only. Add a description."),
        provider="local evidence template",
        review_status=event.get("review_status", "pending"),
        reason="Persistent regional frame change; lexical speech comparison is heuristic.",
    )
    refresh_speech(event, phrases, transcript_available)
    return event


def refresh_speech(event, phrases, transcript_available):
    """Recompute comparisons after review without rerunning OCR or changing the authored line."""
    new = event.get("new_text", [])
    nearby = " ".join(p["text"] for p in phrases if p["end"] >= event["at"] - 4 and p["start"] <= event["at"] + 4)
    def words(s):
        return set(re.findall(r"\b[\w-]{3,}\b", s.casefold()))
    keys = words(" ".join(new))
    match = len(keys & words(nearby)) / len(keys) if keys else 0
    category = (
        "uncertain"
        if not keys or not transcript_available
        else "already explained"
        if match >= 0.8
        else "partially explained"
        if match >= 0.3
        else "unexplained"
    )
    event["nearby_transcript"] = nearby
    if "new_text" in event:
        summary = _build_evidence_summary(event, new, nearby, category, transcript_available)
        if event.get("ocr_error"):
            summary.insert(0, event["ocr_error"])
        event.update(classification=category, match=round(match, 3), evidence_summary=summary)


def annotate(events, phrases, root, ocr=local_ocr, transcript_available=True, should_cancel=None):
    cache = {}

    def read_once(path):
        digest = hashlib.sha256(path.read_bytes()).digest()
        if digest not in cache:
            cache[digest] = ocr(path)
        return cache[digest]

    for e in events:
        if should_cancel and should_cancel():
            raise media.MediaError("Processing cancelled by user.")
        annotate_single(e, phrases, root, ocr=read_once, transcript_available=transcript_available)
    return events


def coverage(cues, placed=()):
    meaningful = [c for c in cues if c.get("classification") != "not meaningful"]
    total = sum(c.get("importance", 1) for c in meaningful)
    explained = {c["id"] for c in meaningful if c.get("classification") == "already explained"}
    written = explained | {c["id"] for c in meaningful if c.get("review_status") == "approved" and c.get("text")}
    spoken = explained | {c["id"] for c in placed if c["start"] is not None}
    def score(ids):
        return round(100 * sum(c.get("importance", 1) for c in meaningful if c["id"] in ids) / total, 1) if total else None
    return {
        "meaningful": len(meaningful),
        "weighted_denominator": total,
        "written_percent": score(written),
        "spoken_percent": score(spoken),
        "unresolved": sum(c["id"] not in written for c in meaningful),
        "reviewed": sum(c.get("review_status") in ("approved", "rejected") for c in meaningful),
        "method": "Heuristic detected-event importance; not accessibility certification.",
    }
