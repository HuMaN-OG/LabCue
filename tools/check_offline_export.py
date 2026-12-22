"""Exercise the shipped audio tools on the synthetic demo without a server or network."""

import hashlib
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main():
    # app loads .env on import. Select only the bundled recognition path.
    os.environ["LABCUE_CLOUD_CONSENT"] = "no"
    os.environ["LABCUE_WHISPER_MODEL"] = ""
    import app
    import engine
    import exports
    import extended
    import media
    import storage
    from tools.verify_extended import verify

    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp) / "lesson"
        folder.mkdir()
        source = folder / "source.mp4"
        shutil.copyfile(ROOT / "demo/source.mp4", source)
        wav = folder / "speech.wav"
        media.ff("-i", source, "-vn", "-ar", "16000", "-ac", "1", wav)
        busy = media.audible_spans(wav, 24)
        phrases, provider = engine.transcribe(wav, busy, 24)
        if len(phrases) < 2 or not all(p["text"] and 0 <= p["start"] < p["end"] <= 24 for p in phrases):
            raise SystemExit(f"Expected at least two timed demo phrases. Check local ASR ({provider}).")

        # This late line cannot fit on the original clock.
        cue = {"id": 1, "at": 23.9, "text": "The filtered table has downloaded."}
        storage.save(folder, {
            "title": "Offline verification", "duration": 24, "mode": "offline",
            "busy": busy, "phrases": phrases, "cues": [cue],
        })
        result = app.render(folder, [app.Edit(id=1, text=cue["text"])])
        version = folder / result["version"]
        data = app.record(folder)

        def digests():
            files = [folder / "project.json", *(version / name for name in sorted(exports.FILES))]
            return [hashlib.sha256(path.read_bytes()).digest() for path in files]

        before = digests()
        extended.build(version, data, lambda *_: None)
        if extended.inspect_copy(version) is None:
            raise SystemExit("The initial extended copy did not pass its checks.")
        (version / "extended/extended.vtt").unlink()
        if extended.inspect_copy(version) is not None:
            raise SystemExit("A copy with missing captions was still available.")
        repair = extended.build(version, data, lambda *_: None)
        if repair["cached"] or extended.inspect_copy(version) is None or digests() != before:
            raise SystemExit("Repair failed or changed the saved review or standard files.")
        evidence = verify(version)
        if (not evidence["captions_match"] or evidence["matching_inserted_captions"] != 1
                or (evidence["inserted_audio_similarities"][0] or 0) < 0.9
                or (evidence["retained_audio_similarity"] or 0) < 0.9):
            raise SystemExit("Check decoded speech and captions in the repaired copy.")
        print(json.dumps({"recognized_phrases": len(phrases), "repair": "passed", **evidence}))


if __name__ == "__main__":
    main()
