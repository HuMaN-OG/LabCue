"""Evidence-grounded local analysis. All algorithms here are heuristics except OCR/ASR."""

import hashlib
import os
import re
import subprocess
import tempfile
from pathlib import Path

import cv2
import numpy as np

import media


class OCRError(Exception):
    pass


def local_ocr(path, *, psm="11"):
    try:
        result = subprocess.run(
            ["tesseract", str(path), "stdout", "--psm", psm, "tsv"],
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
        if not all(
            (cwd / item).is_file()
            for item in ("en-us/mdef", "cmudict-en-us.dict", "en-us.lm.bin")
        ):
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


def _local_evidence(previous, candidate, confirm):
    """Look for stationary high-contrast strokes supported by a line of text.

    Use original resolution for tiny edits. A thumbnail can blend a superscript
    into the background. No OCR or network request is made while sampling.
    """
    a, b, c = (
        cv2.cvtColor(im, cv2.COLOR_BGR2GRAY) for im in (previous, candidate, confirm)
    )
    h, w = a.shape
    changes = cv2.absdiff(a, b) >= 42
    stable = changes & (cv2.absdiff(a, c) >= 42) & (cv2.absdiff(b, c) < 24)
    count = np.count_nonzero(stable)
    if count < 8 or count < 0.75 * np.count_nonzero(changes):
        return None
    grouped = cv2.dilate(stable.astype("uint8"), np.ones((3, 9), np.uint8))
    _, _, components, _ = cv2.connectedComponentsWithStats(grouped)
    # Prefer the largest supported row over isolated compression speckles.
    for x, y, width, height, _ in sorted(components[1:], key=lambda row: -row[4])[:8]:
        ys, xs = np.where(stable[y : y + height, x : x + width])
        left, right = int(x + xs.min()), int(x + xs.max()) + 1
        top, bottom = int(y + ys.min()), int(y + ys.max()) + 1
        span, rise = right - left, bottom - top
        if len(xs) < 8 or rise < 3 or rise > h / 5:
            continue
        # Ignore solid carets. A small edited symbol may be narrow too, but
        # it occurs between existing glyphs rather than at an empty margin.
        if span <= 3 and rise >= 3 * span and len(xs) >= 0.85 * span * rise:
            continue
        pad = max(24, rise * 4)
        band = slice(max(0, top - 3), min(h, bottom + 3))
        row = slice(max(0, left - pad), min(w, right + pad))
        edges = np.maximum(
            cv2.absdiff(a[band, row][:, 1:], a[band, row][:, :-1]),
            cv2.absdiff(c[band, row][:, 1:], c[band, row][:, :-1]),
        )
        # Count distinct vertical strokes on the same baseline. An isolated
        # pointer on a blank surface usually has only two or four crossings.
        peaks = (edges >= 42).sum(axis=1)
        if np.count_nonzero(peaks >= 6) < 2:
            continue
        return {
            "region": [round(v, 5) for v in (left / w, top / h, right / w, bottom / h)],
            "stable_pixels": len(xs),
            "detection_method": "local_strokes",
        }
    return None


def detect(root, duration, limit=30, should_cancel=None, *, localized=True):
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
            global_change = changed >= 0.005 and (sim < 0.995 or changed >= 0.012)
            if global_change or (localized and mask.any()):
                confirm = frame(t + 0.25)
                evidence = None
                if confirm is not None and delta(cur, small(confirm))[0] < 0.008:
                    if global_change and delta(base, small(confirm))[0] >= 0.005:
                        evidence = {"detection_method": "global_ssim"}
                    elif localized and not global_change:
                        evidence = _local_evidence(baseline, img, confirm)
                if evidence:
                    idx = len(events) + 1
                    before = f"before-{idx}.jpg"
                    after = f"after-{idx}.jpg"
                    if not cv2.imwrite(str(root / before), baseline) or not cv2.imwrite(
                        str(root / after), confirm
                    ):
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
                            **{"region": box, **evidence},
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
        items.append(f"{event['changed_fraction'] * 100:.2f}% thumbnail pixels changed")
    if event.get("structural_similarity") is not None:
        items.append(f"SSIM {event['structural_similarity']:.3f}")
    if new_lines:
        items.append(
            f"{len(new_lines)} new OCR line{'s' if len(new_lines) != 1 else ''}"
        )
    else:
        items.append("No new OCR text detected")
    if not transcript_available:
        items.append("Transcript unavailable for lexical comparison")
    elif nearby:
        items.append(f"Nearby speech lexical state: {category}")
    else:
        items.append("No nearby speech detected within ±4s")
    return items


def _row_text(path, region):
    image = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
    if image is None:
        raise OCRError("Could not read the changed row.")
    height, width = image.shape
    x1, y1, x2, y2 = region
    margin = max(8, round((y2 - y1) * height * 0.6))
    crop = image[
        max(0, int(y1 * height) - margin) : int(y2 * height) + margin,
        max(0, int(x1 * width) - width // 3) : int(x2 * width) + width // 3,
    ]
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / "line.png"
        if not crop.size or not cv2.imwrite(
            str(target),
            cv2.resize(crop, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC),
        ):
            raise OCRError("Could not prepare the changed row.")
        return local_ocr(target, psm="7")


def annotate_single(
    event, phrases, root, ocr=local_ocr, transcript_available=True, *, local_rows=False
):
    """Compute OCR diff, lexical redundancy classification, and evidence summary for one event."""
    for key in ("ocr_error", "withheld_suggestion", "withheld_reason"):
        event.pop(key, None)
    try:
        before = ocr(root / event["before"])
        after = ocr(root / event["after"])
    except OCRError as exc:
        before, after = [], []
        event["ocr_error"] = str(exc)
    existing = {s.casefold() for s in before}
    new = [s for s in after if s.casefold() not in existing][:8]
    event.pop("ocr_scope", None)
    if (
        (not new or new[0].endswith(("=", "+", "-")))
        and not event.get("ocr_error")
        and event.get("detection_method") == "local_strokes"
        and (ocr is local_ocr or local_rows)
    ):
        try:
            first, last = (
                _row_text(root / event[side], event["region"])
                for side in ("before", "after")
            )
            lines = [
                s for s in last if s.casefold() not in {v.casefold() for v in first}
            ][:8]
            if lines:
                before, after, new = first, last, lines
                event["ocr_scope"] = "row"
        except OCRError as exc:
            event["ocr_error"] = str(exc)
    visible = "; ".join(new[:2])[:160]
    text = ("New visible text: " + visible + ".") if visible else ""
    change_type = _classify_change_type(event, new)
    event.update(
        text=text,
        ocr_before=before,
        ocr_after=after,
        new_text=new,
        change_type=change_type,
        evidence_quality=event.get("ocr_error")
        or (
            "OCR text available, verify"
            if new
            else "Visual change only. Add a description."
        ),
        provider="local evidence template",
        review_status=event.get("review_status", "pending"),
        reason="Persistent regional frame change; lexical speech comparison is heuristic.",
    )
    refresh_speech(event, phrases, transcript_available)
    return event


_NUMBERS = dict(
    zip(
        "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split(),
        map(str, range(21)),
    )
)
_OPERATORS = {
    "less than or equal to": "<=",
    "greater than or equal to": ">=",
    "does not equal": "!=",
    "less than": "<",
    "greater than": ">",
    "equal to": "=",
    "equals": "=",
    "plus": "+",
    "minus": "-",
    "times": "*",
    "multiplied by": "*",
    "divided by": "/",
    "squared": "^2",
    "cubed": "^3",
    "²": "^2",
    "³": "^3",
    "−": "-",
    "≤": "<=",
    "≥": ">=",
    "×": "*",
}
_NEGATION = {"never", "not", "no", "without", "cannot", "don't", "isn't"}


def _terms(value):
    text = value.casefold().replace("’", "'")
    for phrase, symbol in _OPERATORS.items():
        if phrase.isascii():
            text = re.sub(r"\b" + phrase + r"\b", symbol, text)
        else:
            text = text.replace(phrase, symbol)
    tokens = re.findall(
        r"\d+(?:\.\d+)?|[^\W\d_]+(?:'[a-z]+)?|<=|>=|!=|==|[=<>+*/^-]", text
    )
    tokens = [
        _NUMBERS.get(t, t)
        for t in tokens
        if t not in {"the", "a", "an", "is", "to", "of"}
    ]
    critical = [t for t in tokens if not t[0].isalpha() or t in _NEGATION]
    return set(tokens), critical


def refresh_speech(event, phrases, transcript_available):
    """Compare within a single utterance so unrelated phrases cannot jointly explain an edit."""
    new = event.get("new_text", [])
    nearby = [
        p["text"]
        for p in phrases
        if p["end"] >= event["at"] - 4 and p["start"] <= event["at"] + 4
    ]
    event["nearby_transcript"] = " ".join(nearby)
    if "new_text" not in event:
        return
    keys, critical = _terms(" ".join(new))
    scores = []
    for phrase in nearby:
        spoken, details = _terms(phrase)
        fraction = len(keys & spoken) / len(keys) if keys else 0
        scores.append((fraction, details == critical))
    match, agrees = max(scores, default=(0, True))
    if not keys or not transcript_available or len(keys) < 2:
        category = "uncertain"
    elif match >= 0.8 and agrees:
        category = "already explained"
    elif match >= 0.3:
        category = "partially explained"
    else:
        category = "unexplained"
    summary = _build_evidence_summary(
        event, new, nearby, category, transcript_available
    )
    if event.get("ocr_error"):
        summary.insert(0, event["ocr_error"])
    if not agrees:
        summary.append(
            "Check the values, signs or negation against the instructor's words."
        )
    if event.get("detection_method") == "local_strokes":
        summary.append(
            f"Persistent local edit with {event['stable_pixels']} changed pixels. Verify small symbols."
        )
    if event.get("ocr_scope") == "row":
        summary.append("Local OCR used an enlarged crop of the changed row.")
    # This is an evidence grade, never a calibrated model probability.
    uncertain = (
        category == "uncertain"
        or not agrees
        or bool(event.get("ocr_error"))
        or event.get("detection_method") == "local_strokes"
    )
    event.update(
        classification=category,
        match=round(match, 3),
        evidence_summary=summary,
        alignment_confidence="limited" if uncertain else "supported",
    )


def annotate(
    events, phrases, root, ocr=local_ocr, transcript_available=True, should_cancel=None
):
    cache = {}

    def read_once(path):
        digest = hashlib.sha256(path.read_bytes()).digest()
        if digest not in cache:
            cache[digest] = ocr(path)
        return cache[digest]

    recent = {}
    for e in events:
        if should_cancel and should_cancel():
            raise media.MediaError("Processing cancelled by user.")
        if e.get("human_edited") or e.get("review_status", "pending") != "pending":
            continue
        annotate_single(
            e,
            phrases,
            root,
            ocr=read_once,
            transcript_available=transcript_available,
            local_rows=ocr is local_ocr,
        )
        key = " ".join(e["text"].casefold().split())
        if not key:
            continue
        reason = None
        if (
            e["classification"] == "already explained"
            and e["alignment_confidence"] == "supported"
        ):
            reason = "The transcript already covers the detected words."
        elif key in recent and 0 <= e["at"] - recent[key] <= 8:
            reason = "The same proposal appeared in the last eight seconds."
        if reason:
            e["withheld_suggestion"] = e["text"]
            e["text"] = ""
            e["withheld_reason"] = reason
        else:
            recent[key] = e["at"]
    return events


def coverage(cues, placed=()):
    meaningful = [c for c in cues if c.get("classification") != "not meaningful"]
    total = sum(c.get("importance", 1) for c in meaningful)
    explained = {
        c["id"] for c in meaningful if c.get("classification") == "already explained"
    }
    written = explained | {
        c["id"]
        for c in meaningful
        if c.get("review_status") == "approved" and c.get("text")
    }
    spoken = explained | {c["id"] for c in placed if c["start"] is not None}

    def score(ids):
        return (
            round(
                100
                * sum(c.get("importance", 1) for c in meaningful if c["id"] in ids)
                / total,
                1,
            )
            if total
            else None
        )

    return {
        "meaningful": len(meaningful),
        "weighted_denominator": total,
        "written_percent": score(written),
        "spoken_percent": score(spoken),
        "unresolved": sum(c["id"] not in written for c in meaningful),
        "reviewed": sum(
            c.get("review_status") in ("approved", "rejected") for c in meaningful
        ),
        "method": "Heuristic detected-event importance; not accessibility certification.",
    }
