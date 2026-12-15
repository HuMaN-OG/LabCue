"""Fixed speech windows and real local TTS. This test makes no provider calls."""

import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import media
from timeline import fit_remaining, optimized_schedule, overlap_seconds


def run(folder):
    line = "Two green rows appear in the filtered table."
    source = folder / "recorded.wav"
    media.local_voice(line, source)
    seconds = media.voice_length(source)
    rows = []
    for i, window in enumerate([0, 1.5, 2, 2.25, 2.5, 2.75, 3, 3.5, 4]):
        protected = [{"start": window + 0.25, "end": 12}]
        base = optimized_schedule(
            [{"id": i, "length": seconds, "at": 0}], protected, 12
        )

        def shorten(idx, factor):
            path = folder / f"short-{idx}.wav"
            media.apply_rate(source, path, rate=factor)
            return media.voice_length(path)

        trial = fit_remaining(base, protected, 12, shorten=shorten)
        rows.append(
            {
                "usable_gap": window,
                "original_start": base[0]["start"],
                "fitted_start": trial[0]["start"],
                "tempo_multiplier": trial[0].get("tempo_multiplier", 1),
                "seconds": trial[0]["length"],
                "overlap": overlap_seconds(trial, protected),
            }
        )
    return {
        "phrase": line,
        "duration": seconds,
        "trials": rows,
        "original": sum(c["original_start"] is not None for c in rows),
        "fitted": sum(c["fitted_start"] is not None for c in rows),
        "total_overlap": sum(c["overlap"] for c in rows),
        "scope": "One offline voice and phrase across nine synthetic pause lengths. No real speech accuracy claim.",
    }


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        print(json.dumps(run(Path(folder)), indent=2))
