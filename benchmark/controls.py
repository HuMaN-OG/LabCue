"""A second fixture family. Geometry and timestamps are independent of the demo."""

import cv2
import numpy as np
from PIL import Image, ImageDraw

import media
from tools.build_demo import _load_font


# Each replacement persists from 2 s through end. Transient motion is not an edit.
EDITS = {
    "digit in output": ("batch size = 128", "batch size = 129"),
    "operator": ("if samples < 10:", "if samples > 10:"),
    "function call": ("return avg(data)", "return sum(data)"),
    "power": ("g(x) = 7x² + 9", "g(x) = 7x³ + 9"),
    "decimal": ("loss = 0.042", "loss = 0.012"),
    "slide footer": ("Methods    12/40", "Methods    13/40"),
    "status": ("Build pending", "Build complete"),
    "line added": ("", "weights = train(X, y)"),
    "sign": ("y = 3x + 5", "y = 3x - 5"),
}
CONTROLS = (
    "unchanged",
    "blinking caret",
    "pointer travel",
    "brief toast",
    "sensor noise",
    "parked pointer",
)
DURATION = 5


def cases():
    for name in (*EDITS, *CONTROLS):
        yield name, [2.0] if name in EDITS else []


def generate(root, name):
    writer = cv2.VideoWriter(
        str(root / "raw.mp4"), cv2.VideoWriter_fourcc(*"mp4v"), 12, (960, 540)
    )
    if not writer.isOpened():
        raise RuntimeError("Cannot encode control clip")
    rng = np.random.default_rng(384)
    font = _load_font(18)
    try:
        for tick in range(12 * DURATION):
            img = Image.new("RGB", (960, 540), "#eef2f5")
            draw = ImageDraw.Draw(img)
            draw.rectangle((50, 45, 910, 495), fill="white")
            draw.text(
                (84, 68),
                "Notebook    /    Training log",
                fill="#132a46",
                font=_load_font(26, True),
            )
            draw.text(
                (84, 155), "Step 1    Prepare the dataset", fill="#456080", font=font
            )
            pos = (715, 450) if name == "slide footer" else (120, 211)
            pair = EDITS.get(name, ("return value",) * 2)
            draw.text(pos, pair[int(tick >= 24)], fill="#132a46", font=font)
            if name == "blinking caret" and tick % 12 >= 6:
                draw.rectangle((242, 212, 243, 231), fill="black")
            if name == "brief toast" and 24 <= tick < 27:
                draw.text((123, 322), "Saving", fill="black", font=font)
            if name in ("pointer travel", "parked pointer") and tick >= 24:
                x = 124 + (tick - 24) * 13 if name == "pointer travel" else 650
                draw.polygon(
                    [
                        (x, 365),
                        (x, 384),
                        (x + 5, 379),
                        (x + 9, 386),
                        (x + 12, 384),
                        (x + 8, 377),
                        (x + 16, 377),
                    ],
                    fill="black",
                )
            arr = np.array(img)
            if name == "sensor noise":
                arr = np.clip(
                    arr + rng.integers(-6, 7, size=arr.shape, dtype=np.int16), 0, 255
                ).astype(np.uint8)
            writer.write(cv2.cvtColor(arr, cv2.COLOR_RGB2BGR))
    finally:
        writer.release()
    media.prepare(root / "raw.mp4", root)
