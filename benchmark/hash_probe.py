"""Measure a full-frame 63-bit DCT hash as a potential duplicate-frame gate."""

import json
from pathlib import Path
import sys
import tempfile

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from benchmark import controls


def fingerprint(frame):
    grey = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    small = cv2.resize(grey, (32, 32), interpolation=cv2.INTER_AREA)
    ac = cv2.dct(small.astype(np.float32))[:8, :8].flatten()[1:]
    return ac > np.median(ac)


def distance(path):
    reader = cv2.VideoCapture(str(path))
    try:
        fps = reader.get(cv2.CAP_PROP_FPS)
        samples = []
        for t in (1, 3):
            reader.set(cv2.CAP_PROP_POS_FRAMES, round(t * fps))
            ok, frame = reader.read()
            if not ok:
                raise RuntimeError("Unreadable hash sample")
            samples.append(fingerprint(frame))
        return int(np.count_nonzero(samples[0] != samples[1]))
    finally:
        reader.release()


if __name__ == "__main__":
    rows = []
    for name, reference in controls.cases():
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            controls.generate(root, name)
            rows.append(
                {
                    "case": name,
                    "edit": bool(reference),
                    "hamming": distance(root / "source.mp4"),
                }
            )
    print(
        json.dumps(
            {
                "samples_seconds": [1, 3],
                "bits": 63,
                "cases": rows,
                "edits_with_identical_hash": sum(
                    r["edit"] and r["hamming"] == 0 for r in rows
                ),
            },
            indent=2,
        )
    )
