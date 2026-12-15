"""Synthetic screen-change and scheduling evaluation suite.

Expected event times follow fixture construction (not independent human ground truth).
Run: python benchmark/run.py. No cloud calls or external datasets.
"""

import json
import os
import sys
from unittest.mock import patch
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import cv2
import numpy as np
from PIL import Image, ImageDraw
import engine
from benchmark import controls
import media
from timeline import optimized_schedule, overlap_seconds, schedule
from tools.build_demo import _load_font, paint

CASES = [
    ("static", [], 12, "minimal-change"),
    ("menu", [(2, 2)], 8, "software-demo"),
    ("filter", [(2, 1)], 8, "software-demo"),
    ("confirmation", [(4, 3)], 10, "software-demo"),
    ("three states", [(2, 1), (5, 2), (8, 3)], 12, "software-demo"),
    ("rapid", [(2, 1), (2.75, 2), (4, 3)], 8, "software-demo"),
    ("brief cosmetic", [(2, 1), (2.25, 0)], 8, "minimal-change"),
    ("repeat state", [(2, 1), (4, 0), (6, 1)], 10, "software-demo"),
    ("late change", [(7, 3)], 8, "limited-narration"),
    ("dense", [(1, 1), (3, 2), (5, 3), (7, 0), (9, 1)], 12, "dense-events"),
    ("programming tutorial", [(2, 1), (6, 2)], 10, "programming"),
    ("presentation slides", [(3, 1), (7, 2)], 10, "slides"),
    ("math explanation", [(2.5, 1), (6.5, 2)], 10, "mathematics"),
    ("educational diagram", [(3, 1), (7.5, 2)], 11, "diagram"),
]


def match(ref, det, tolerance=0.5):
    remaining = list(ref)
    tp = 0
    for t in det:
        if remaining:
            nearest = min(remaining, key=lambda x: abs(x - t))
            if abs(nearest - t) <= tolerance:
                tp += 1
                remaining.remove(nearest)
    return {"tp": tp, "fp": len(det) - tp, "fn": len(ref) - tp}


def totals(rows, key):
    sums = {k: sum(r[key][k] for r in rows) for k in ("tp", "fp", "fn")}
    tp, fp, fn = (sums[k] for k in ("tp", "fp", "fn"))
    p = tp / (tp + fp) if tp + fp else None
    r = tp / (tp + fn) if tp + fn else None
    return {**sums, "precision": p, "recall": r, "f1": 2 * p * r / (p + r) if p is not None and r is not None and p + r else None}


def paint_category(category, state):
    if category == "programming":
        im = Image.new("RGB", (640, 360), "#0f172a")
        d = ImageDraw.Draw(im)
        font = _load_font(16)
        d.rectangle((0, 0, 640, 34), fill="#1e293b")
        d.text((16, 8), "editor.py - LabCue Tutorial", font=font, fill="#e2e8f0")
        lines = ["def schedule(cues):", "    return [c for c in cues]"]
        if state >= 1:
            lines.append("    # Added overlap guard")
        if state >= 2:
            lines.append("    assert overlap == 0")
        for idx, line in enumerate(lines):
            d.text((24, 60 + idx * 28), line, font=font, fill="#a4e8c4" if idx == state else "#cbd5e1")
        return im
    if category == "slides":
        im = Image.new("RGB", (640, 360), "#f8fafc" if state != 2 else "#133e35")
        d = ImageDraw.Draw(im)
        fg = "#0f172a" if state != 2 else "#f8fafc"
        d.text((48, 80), f"Slide {state + 1}: Azure Speech Architecture", font=_load_font(24, True), fill=fg)
        d.text((48, 140), "Step-by-step multimodal accessibility pipeline", font=_load_font(16), fill=fg)
        return im
    if category == "mathematics":
        im = Image.new("RGB", (640, 360), "#181e29")
        d = ImageDraw.Draw(im)
        font = _load_font(22, True)
        d.text((40, 60), "Weighted Narration Objective", font=font, fill="#edf2f7")
        d.text((40, 120), "max sum(importance_i - 0.01 * lag_i)", font=font, fill="#a4e8c4")
        if state >= 1:
            d.text((40, 175), "subject to: overlap(cues, speech) = 0", font=font, fill="#f8d58a")
        if state >= 2:
            d.text((40, 230), "lag_i <= 8.0s", font=font, fill="#8699cf")
        return im
    if category == "diagram":
        im = Image.new("RGB", (640, 360), "#101622")
        d = ImageDraw.Draw(im)
        font = _load_font(15, True)
        d.rectangle((40, 140, 180, 210), fill="#1e293b", outline="#94a3b8", width=2)
        d.text((64, 168), "Video Input", font=font, fill="#f1f5f9")
        if state >= 1:
            d.line((180, 175, 250, 175), fill="#a4e8c4", width=3)
            d.rectangle((250, 140, 410, 210), fill="#1e293b", outline="#a4e8c4", width=2)
            d.text((274, 168), "Scene + OCR", font=font, fill="#a4e8c4")
        if state >= 2:
            d.line((410, 175, 470, 175), fill="#8699cf", width=3)
            d.rectangle((470, 140, 605, 210), fill="#1e293b", outline="#8699cf", width=2)
            d.text((488, 168), "TTS + Mix", font=font, fill="#8699cf")
        return im
    return paint(state).resize((640, 360))


def make_clip(root, changes, duration, category):
    marks = {round(t * 12): s for t, s in changes}
    frames = [cv2.cvtColor(np.array(paint_category(category, i)), cv2.COLOR_RGB2BGR) for i in range(4)]
    writer = cv2.VideoWriter(str(root / "raw.mp4"), cv2.VideoWriter_fourcc(*"mp4v"), 12, (640, 360))
    state = 0
    if not writer.isOpened():
        raise RuntimeError("Cannot create fixture")
    for f in range(duration * 12):
        state = marks.get(f, state)
        writer.write(frames[state])
    writer.release()
    media.prepare(root / "raw.mp4", root)


def write_results(output):
    text = json.dumps(output, indent=2)
    explicit = os.getenv("LABCUE_BENCHMARK_OUT")
    if explicit:
        out_path = Path(explicit)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(text, encoding="utf8")
        return out_path
    preferred = ROOT / "benchmark/results.json"
    try:
        preferred.write_text(text, encoding="utf8")
        return preferred
    except PermissionError:
        fallback_dir = Path(os.getenv("LABCUE_DATA_DIR", str(ROOT / "data")))
        fallback_dir.mkdir(parents=True, exist_ok=True)
        fallback = fallback_dir / "benchmark_results.json"
        fallback.write_text(text, encoding="utf8")
        return fallback


def compare(root, duration, reference, name, category):
    row = dict(case=name, category=category, duration=duration, reference=reference)
    for key, detect in (
        ("baseline", lambda: media.sample_events(root, duration)),
        ("previous", lambda: engine.detect(root, duration, limit=60, localized=False)),
        ("enhanced", lambda: engine.detect(root, duration, limit=60)),
    ):
        start = time.perf_counter()
        events = detect()
        row[key + "_seconds"] = round(time.perf_counter() - start, 4)
        row[key + "_times"] = times = [x["at"] for x in events]
        row[key] = match(reference, times)
    if category == "edit":
        # Keep text recognition separate from timestamp scoring. Require the
        # full changed line. Ignore whitespace only, retain symbols and case.
        expected = controls.EDITS[name][1]
        texts = [
            s for cue in engine.annotate(events, [], root) for s in cue["new_text"]
        ]
        row["ocr"] = {
            "expected": expected,
            "observed": texts,
            "exact_line": any(
                "".join(s.split()) == "".join(expected.split()) for s in texts
            ),
        }
    return row


if __name__ == "__main__":
    rows = []

    # A request during an offline measurement is a failure, never a hardcoded zero.
    def no_network(*args, **kwargs):
        raise RuntimeError("Unexpected provider request during the offline benchmark")

    guard = patch("httpx.Client.send", side_effect=no_network)
    requests = guard.start()
    started = time.perf_counter()
    for name, changes, duration, category in CASES:
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            make_clip(root, changes, duration, category)
            reference = [] if name == "brief cosmetic" else [at for at, _ in changes]
            rows.append(compare(root, duration, reference, name, category))

    extra = []
    for name, reference in controls.cases():
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            controls.generate(root, name)
            extra.append(
                compare(
                    root,
                    controls.DURATION,
                    reference,
                    name,
                    "edit" if reference else "control",
                )
            )
    # Scheduling comparisons independent of detection fixtures.
    scheduling_scenarios = {
        "importance_tradeoff": {
            "cues": [
                {"id": 1, "at": 1, "length": 3, "importance": 1},
                {"id": 2, "at": 2, "length": 2, "importance": 3},
                {"id": 3, "at": 6, "length": 1, "importance": 2},
            ],
            "protected": [{"start": 4.5, "end": 6}, {"start": 8, "end": 10}],
            "duration": 10,
        },
        "dense_narration": {
            "cues": [
                {"id": 1, "at": 1, "length": 2.2, "importance": 2},
                {"id": 2, "at": 5, "length": 2.0, "importance": 2},
            ],
            "protected": [{"start": 0.0, "end": 4.8}, {"start": 5.2, "end": 9.5}],
            "duration": 10,
        },
    }
    sched = {}
    for scenario_name, sc in scheduling_scenarios.items():
        sched[scenario_name] = {}
        for method in (schedule, optimized_schedule):
            result = method(sc["cues"], sc["protected"], sc["duration"])
            total_imp = sum(c["importance"] for c in sc["cues"])
            narrated_imp = sum(
                c["importance"] for c in result if c["start"] is not None
            )
            sched[scenario_name][method.__name__] = {
                "narrated": sum(c["start"] is not None for c in result),
                "total_cues": len(sc["cues"]),
                "importance": narrated_imp,
                "coverage_percent": round(100 * narrated_imp / total_imp, 1)
                if total_imp
                else None,
                "detected_overlap_seconds": overlap_seconds(result, sc["protected"]),
                "rows": result,
            }
    output = {
        "fixture_type": "synthetic UI, code, slide, math, and diagram clips; reference timestamps are fixture construction marks, not independent human annotations",
        "limitations": "The additional synthetic suite includes controlled pointer motion and noise. Neither set measures real lecture accuracy or OCR correctness.",
        "tolerance_seconds": 0.5,
        "clips": rows,
        "baseline": totals(rows, "baseline"),
        "previous": totals(rows, "previous"),
        "enhanced": totals(rows, "enhanced"),
        "additional": {
            "clips": extra,
            "ocr_full_line": {
                "matched": sum(r["ocr"]["exact_line"] for r in extra if "ocr" in r),
                "expected": len(controls.EDITS),
            },
            **{key: totals(extra, key) for key in ("baseline", "previous", "enhanced")},
        },
        "scheduling": sched,
        "wall_seconds": round(time.perf_counter() - started, 2),
        "human_description_evaluation": "pending",
        "azure_requests": requests.call_count,
    }
    out_file = write_results(output)
    print(
        json.dumps(
            {
                "output_file": str(out_file),
                "baseline": output["baseline"],
                "previous": output["previous"],
                "enhanced": output["enhanced"],
                "additional": {
                    k: v for k, v in output["additional"].items() if k != "clips"
                },
                "wall_seconds": output["wall_seconds"],
                "human_description_evaluation": output["human_description_evaluation"],
                "azure_requests": output["azure_requests"],
            },
            indent=2,
        )
    )
