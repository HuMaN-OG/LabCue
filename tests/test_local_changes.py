from unittest.mock import patch

import numpy as np
import pytest
from PIL import Image, ImageDraw

import engine
from tools.build_demo import _load_font


def frame(line):
    img = Image.new("RGB", (720, 405), "white")
    ImageDraw.Draw(img).text((120, 80), line, font=_load_font(20), fill="black")
    return np.asarray(img)


def test_local_strokes_need_persistence_and_row_context():
    a, b = frame("epochs = 7"), frame("epochs = 8")
    evidence = engine._local_evidence(a, b, b)
    assert evidence["stable_pixels"] > 0
    x, y, r, bottom = evidence["region"]
    assert 0 < x < r < 1 and 0 < y < bottom < 1
    assert engine._local_evidence(a, b, a) is None
    caret = a.copy()
    caret[80:105, 239:241] = 0
    assert engine._local_evidence(a, caret, caret) is None


@pytest.mark.parametrize(
    ("visible", "spoken", "explained"),
    [
        ("total = 5", "the total equals five", True),
        ("total = 5", "the total equals six", False),
        ("x < 10", "x greater than ten", False),
        ("x < 10", "x less than ten", True),
        ("activate filter", "do not activate filter", False),
        ("score 0.01", "score 0.1", False),
        ("x + y", "x minus y", False),
        ("x²", "x squared", True),
        ("42", "42", False),
    ],
)
def test_speech_alignment(visible, spoken, explained):
    event = {"new_text": [visible], "at": 5, "text": "Reviewer text"}
    engine.refresh_speech(event, [{"start": 3, "end": 6, "text": spoken}], True)
    assert (event["classification"] == "already explained") == explained
    assert event["text"] == "Reviewer text"


def test_do_not_pool_numbers_across_phrases():
    event = {"new_text": ["loss 3"], "at": 5}
    engine.refresh_speech(
        event,
        [
            {"start": 2, "end": 3, "text": "loss 4"},
            {"start": 4, "end": 5, "text": "trial 3"},
        ],
        True,
    )
    assert event["classification"] != "already explained"


def test_automatic_suppression_keeps_reviewable_evidence(tmp_path):
    for name in ("before", "after"):
        (tmp_path / name).write_bytes(name.encode())
    cues = [dict(at=t, before="before", after="after") for t in (2, 12, 16)]
    cues.append(dict(at=17, human_edited=True, text="Keep my edit"))
    engine.annotate(
        cues,
        [dict(start=1, end=3, text="build complete")],
        tmp_path,
        ocr=lambda path: ["Build complete"] if path.name == "after" else [],
    )
    assert not cues[0]["text"] and cues[0]["review_status"] == "pending"
    assert (
        cues[0]["withheld_suggestion"]
        == cues[1]["text"]
        == cues[2]["withheld_suggestion"]
    )
    assert cues[3]["text"] == "Keep my edit"


def test_only_local_ocr_retries_a_row(tmp_path):
    event = dict(
        at=4,
        before="b",
        after="a",
        detection_method="local_strokes",
        stable_pixels=22,
        region=[0.2, 0.3, 0.4, 0.5],
    )
    with patch("engine._row_text", side_effect=[["x = 1"], ["x = 2"]]) as row:
        engine.annotate_single(event, [], tmp_path, ocr=lambda path: [])
        row.assert_not_called()
        engine.annotate_single(
            event, [], tmp_path, ocr=lambda path: [], local_rows=True
        )
    assert event["new_text"] == ["x = 2"]
    assert event["alignment_confidence"] == "limited"
