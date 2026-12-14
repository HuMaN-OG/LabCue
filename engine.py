"""Evidence-grounded local analysis. All algorithms here are heuristics except OCR/ASR."""
import os
import re
import subprocess
from pathlib import Path
import cv2
import numpy as np
import media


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
        for row in csv.DictReader(io.StringIO(result.stdout.decode("utf8", "replace")), delimiter="\t"):
            text = (row.get("text") or "").strip()
            if text and float(row["conf"]) >= 65:
                key = tuple(row[k] for k in ("page_num", "block_num", "par_num", "line_num"))
                lines.setdefault(key, []).append(text)
        return [" ".join(words) for words in lines.values()]
    except (OSError, subprocess.SubprocessError, ValueError, KeyError):
        return []


def transcribe(wav, busy, duration):
    """Offline model path only; never auto-download weights. FFmpeg PocketSphinx fallback."""
    model = os.getenv("LABCUE_WHISPER_MODEL", "")
    if model:
        from faster_whisper import WhisperModel

        if not Path(model).is_dir():
            raise media.MediaError("Local Whisper model directory not found.")
        segments, _ = WhisperModel(model, device="cpu", compute_type="int8", local_files_only=True).transcribe(
            str(wav), vad_filter=True
        )
        return [
            {"start": s.start, "end": min(duration, s.end), "text": s.text.strip()}
            for s in segments
            if s.text.strip() and s.end > s.start
        ], "faster-whisper-local"
    if not busy:
        return [], "no-audible-audio"
    try:
        r = media.run(
            [
                "ffmpeg",
                "-hide_banner",
                "-nostdin",
                "-i",
                wav,
                "-af",
                "apad=pad_dur=0.8,asr,ametadata=mode=print:key=lavfi.asr.text",
                "-f",
                "null",
                "-",
            ],
            timeout=300,
        )
    except media.MediaError:
        return [], "unavailable: install offline ASR or enter transcript manually"
    phrases = []
    for match in re.finditer(
        r"pts_time:([\d.]+)[^\n]*\n[^\n]*lavfi\.asr\.text=([^\n]+)", r.stderr.decode(errors="replace")
    ):
        end = float(match[1])
        text = match[2].strip()
        candidates = [
            s
            for s in busy
            if s["end"] <= end + 0.15 and s["end"] >= end - 3 and (not phrases or s["end"] > phrases[-1]["end"])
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

    def frame(t):
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok, img = cap.read()
        return img if ok else None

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
    baseline = frame(0)
    try:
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
    before = ocr(root / event["before"])
    after = ocr(root / event["after"])
    existing = {s.casefold() for s in before}
    new = [s for s in after if s.casefold() not in existing][:8]
    nearby = " ".join(p["text"] for p in phrases if p["end"] >= event["at"] - 4 and p["start"] <= event["at"] + 4)
    words = lambda s: set(re.findall(r"\b[\w-]{3,}\b", s.casefold()))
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
    visible = "; ".join(new[:2])[:160]
    text = ("New visible text: " + visible + ".") if visible else "The screen changes; compare the evidence frames."
    change_type = _classify_change_type(event, new)
    evidence_summary = _build_evidence_summary(event, new, nearby, category, transcript_available)
    event.update(
        text=text,
        ocr_before=before,
        ocr_after=after,
        new_text=new,
        nearby_transcript=nearby,
        classification=category,
        change_type=change_type,
        evidence_summary=evidence_summary,
        match=round(match, 3),
        evidence_quality="OCR text available; verify" if new else "visual only; human description needed",
        provider="local evidence template",
        review_status=event.get("review_status", "pending"),
        reason="Persistent regional frame change; lexical speech comparison is heuristic.",
    )
    return event


def annotate(events, phrases, root, ocr=local_ocr, transcript_available=True, should_cancel=None):
    for e in events:
        if should_cancel and should_cancel():
            raise media.MediaError("Processing cancelled by user.")
        annotate_single(e, phrases, root, ocr=ocr, transcript_available=transcript_available)
    return events


def coverage(cues, placed=()):
    meaningful = [c for c in cues if c.get("classification") != "not meaningful"]
    total = sum(c.get("importance", 1) for c in meaningful)
    explained = {c["id"] for c in meaningful if c.get("classification") == "already explained"}
    written = explained | {c["id"] for c in meaningful if c.get("review_status") == "approved" and c.get("text")}
    spoken = explained | {c["id"] for c in placed if c["start"] is not None}
    score = lambda ids: round(100 * sum(c.get("importance", 1) for c in meaningful if c["id"] in ids) / total, 1) if total else None
    return {
        "meaningful": len(meaningful),
        "weighted_denominator": total,
        "written_percent": score(written),
        "spoken_percent": score(spoken),
        "unresolved": sum(c["id"] not in written for c in meaningful),
        "reviewed": sum(c.get("review_status") in ("approved", "rejected") for c in meaningful),
        "method": "Heuristic detected-event importance; not accessibility certification.",
    }
