"""Synthetic screen-change benchmark. Expected event times follow fixture construction.
Run: python benchmark/run.py. No cloud calls or external datasets.
"""

import json
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import cv2
import numpy as np

import engine
import media
from timeline import optimized_schedule, overlap_seconds, schedule
from tools.build_demo import paint

CASES = [
    ("static", [], 12),
    ("menu", [(2, 2)], 8),
    ("filter", [(2, 1)], 8),
    ("confirmation", [(4, 3)], 10),
    ("three states", [(2, 1), (5, 2), (8, 3)], 12),
    ("rapid", [(2, 1), (2.75, 2), (4, 3)], 8),
    ("brief cosmetic", [(2, 1), (2.25, 0)], 8),
    ("repeat state", [(2, 1), (4, 0), (6, 1)], 10),
    ("late change", [(7, 3)], 8),
    ("dense", [(1, 1), (3, 2), (5, 3), (7, 0), (9, 1)], 12),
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
    return {
        **sums,
        "precision": p,
        "recall": r,
        "f1": 2 * p * r / (p + r)
        if p is not None and r is not None and p + r
        else None,
    }


def make_clip(root, changes, duration):
    marks = {round(t * 12): s for t, s in changes}
    frames = [
        cv2.cvtColor(np.array(paint(i).resize((640, 360))), cv2.COLOR_RGB2BGR)
        for i in range(4)
    ]
    writer = cv2.VideoWriter(
        str(root / "raw.mp4"), cv2.VideoWriter_fourcc(*"mp4v"), 12, (640, 360)
    )
    state = 0
    if not writer.isOpened():
        raise RuntimeError("Cannot create fixture")
    for f in range(duration * 12):
        state = marks.get(f, state)
        writer.write(frames[state])
    writer.release()
    media.prepare(root / "raw.mp4", root)


if __name__ == "__main__":
    rows = []
    started = time.perf_counter()
    for name, changes, duration in CASES:
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            make_clip(root, changes, duration)
            start = time.perf_counter()
            # Brief 250ms appearance is deliberately annotated as cosmetic, not meaningful.
            reference = [] if name == "brief cosmetic" else [at for at, _ in changes]
            base = media.sample_events(root, duration)
            enh = engine.detect(root, duration, limit=60)
            rows.append(
                {
                    "case": name,
                    "reference": reference,
                    "baseline_times": [x["at"] for x in base],
                    "enhanced_times": [x["at"] for x in enh],
                    "baseline": match(reference, [x["at"] for x in base]),
                    "enhanced": match(reference, [x["at"] for x in enh]),
                    "seconds": round(time.perf_counter() - start, 3),
                }
            )
    # Scheduling challenge independent of detection fixtures; controlled duration, not synthesized audio.
    cues = [
        {"id": 1, "at": 1, "length": 3, "importance": 1},
        {"id": 2, "at": 2, "length": 2, "importance": 3},
        {"id": 3, "at": 6, "length": 1, "importance": 2},
    ]
    protected = [{"start": 4.5, "end": 6}, {"start": 8, "end": 10}]
    sched = {}
    for method in (schedule, optimized_schedule):
        result = method(cues, protected, 10)
        sched[method.__name__] = {
            "narrated": sum(c["start"] is not None for c in result),
            "importance": sum(
                c["importance"] for c in result if c["start"] is not None
            ),
            "detected_overlap_seconds": overlap_seconds(result, protected),
            "rows": result,
        }
    output = {
        "fixture_type": "synthetic silent UI clips; reference is authored construction timestamps, not independent human annotations",
        "tolerance_seconds": 0.5,
        "clips": rows,
        "baseline": totals(rows, "baseline"),
        "enhanced": totals(rows, "enhanced"),
        "scheduling": sched,
        "wall_seconds": round(time.perf_counter() - started, 2),
        "human_description_evaluation": "pending",
    }
    (ROOT / "benchmark/results.json").write_text(
        json.dumps(output, indent=2), encoding="utf8"
    )
    print(
        json.dumps(
            {
                k: output[k]
                for k in (
                    "baseline",
                    "enhanced",
                    "wall_seconds",
                    "human_description_evaluation",
                )
            },
            indent=2,
        )
    )
