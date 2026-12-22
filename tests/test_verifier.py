"""AAC packet tails and full-caption checks on a synthetic, known timeline."""

import json

import numpy as np
import pytest

import media
from timeline import caption_text
from tools import verify_extended as checker


@pytest.fixture
def example(tmp_path):
    root = tmp_path / ("a" * 32)
    bundle = root / "extended"
    bundle.mkdir(parents=True)
    # 68 source frames, 17 held frames. One insertion in the middle.
    row = {"id": 1, "text": "Step < 2", "at": 0.4, "start": None, "length": 0.45}
    phrase = {"start": 0.1, "end": 0.3, "text": "First sentence."}
    review = {"cues": [row], "duration": 68 / 24, "phrases": [phrase]}
    hold = {"id": 1, "source_frame": 12, "added_frames": 17, "start": 15 / 24, "end": 15 / 24 + 0.45}
    info = {
        "version": root.name,
        "fps": 24,
        "source_frames": 68,
        "total_frames": 85,
        "standard_lines": 0,
        "extended_lines": 1,
        "holds": [hold],
    }
    (root / "review.json").write_text(json.dumps(review), encoding="utf8")
    (bundle / "timing.json").write_text(json.dumps(info), encoding="utf8")
    (bundle / "extended.vtt").write_text(
        caption_text([phrase], [{**hold, "text": row["text"]}]), encoding="utf8"
    )
    return root


def _audio():
    rng = np.random.default_rng(1)
    source = rng.integers(-4000, 4000, 68000, dtype=np.int16)
    voice = rng.integers(-4000, 4000, 10800, dtype=np.int16)
    inserted = np.pad(voice, (3000, 3200))
    output = np.concatenate((source[:12000], inserted, source[12000:]))
    return {"described.mp4": source, "extended.mp4": output, "pause-1.wav": voice}


@pytest.mark.parametrize("delta", [-1001, -1000, -999, -8, -1, 0, 1, 1000, 1001])
def test_bounded_aac_tail_keeps_offsets_and_reports_actual_length(example, monkeypatch, delta):
    sounds = _audio()
    full = sounds["extended.mp4"]
    sounds["extended.mp4"] = full[:delta] if delta < 0 else np.pad(full, (0, delta))
    monkeypatch.setattr(checker, "_decode", lambda path: sounds[path.name])
    if abs(delta) > 1000:
        with pytest.raises(ValueError, match="extended audio length"):
            checker.verify(example)
        return
    result = checker.verify(example)
    assert result["output_sample_delta"] == delta
    assert result["inserted_audio_similarities"] == [1.0]
    assert result["retained_audio_similarity"] > 0.99
    assert result["matching_inserted_captions"] == 1 and result["captions_match"]


def test_real_aac_decoding_and_caption_drift(example):
    # FFmpeg can round a duration of 85/24 s down by eight samples at 24 kHz.
    # Different decoders can return a longer tail. Use the observed length.
    for name, sound in _audio().items():
        path = example / "extended" / name if name == "extended.mp4" else example / name
        src = example / (name + ".pcm")
        src.write_bytes(sound.astype("<i2").tobytes())
        args = ["-ar", "48000", "-c:a", "aac"] if path.suffix == ".mp4" else []
        media.ff("-f", "s16le", "-ar", "24000", "-ac", "1", "-i", src, *args, path)
    observed = len(checker._decode(example / "extended/extended.mp4")) - 85000
    result = checker.verify(example)
    assert result["output_sample_delta"] == observed
    assert result["captions_match"]
    caption = example / "extended/extended.vtt"
    caption.write_text(caption.read_text("utf8").replace("First sentence.", "Changed."), "utf8")
    result = checker.verify(example)
    assert not result["captions_match"]
    assert result["matching_inserted_captions"] == 1


def test_truncated_voice_is_not_an_aac_tail(example, monkeypatch):
    sounds = _audio()
    sounds["pause-1.wav"] = sounds["pause-1.wav"][:-8]
    monkeypatch.setattr(checker, "_decode", lambda path: sounds[path.name])
    with pytest.raises(ValueError, match="different length"):
        checker.verify(example)


def test_muted_insertion_fails_with_unchanged_length_and_captions(example, monkeypatch):
    sounds = _audio()
    sounds["extended.mp4"][15000:25800] = 0
    monkeypatch.setattr(checker, "_decode", lambda path: sounds[path.name])
    with pytest.raises(ValueError, match="Silent narration"):
        checker.verify(example)


@pytest.mark.parametrize("silent_source", [False, True])
def test_total_loss_of_original_audio_is_distinct_from_a_silent_lesson(example, monkeypatch, silent_source):
    sounds = _audio()
    sounds["extended.mp4"][:12000] = 0
    sounds["extended.mp4"][29000:] = 0
    monkeypatch.setattr(checker, "_decode", lambda path: sounds[path.name])
    if silent_source:
        sounds["described.mp4"][:] = 0
        assert checker.verify(example)["retained_audio_similarity"] is None
    else:
        with pytest.raises(ValueError, match="Missing original audio"):
            checker.verify(example)
