import csv
import json
import re
from html import escape
from timeline import stamp

FILES = {
    "described.mp4",
    "description-track.wav",
    "captions.vtt",
    "captions.srt",
    "review.json",
    "transcript.txt",
    "events.csv",
    "report.html",
}


def _srt_text(value):
    # SRT players often display entities literally. Only escape tag-shaped strings.
    return re.sub(r"</?[a-zA-Z][^<>]*>", lambda m: escape(m[0], quote=False), " ".join(value.split()))


def write(root, data, placed):
    from engine import coverage

    cues = data["cues"]
    report = {
        **{k: v for k, v in data.items() if k != "latest_export"},
        "transcript": data["phrases"],
        "cues": placed,
        "events": cues,
        "coverage": coverage(cues, placed),
    }
    (root / "review.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf8")
    entries = [(p["start"], p["end"], p["text"]) for p in data["phrases"]] + [
        (c["start"], c["end"], "[Audio description] " + c["text"]) for c in placed if c["start"] is not None
    ]
    (root / "captions.srt").write_text(
        "\n\n".join(
            f'{i}\n{stamp(a).replace(".",",")} --> {stamp(b).replace(".",",")}\n{_srt_text(t)}'
            for i, (a, b, t) in enumerate(sorted(entries), 1)
        )
        + "\n",
        encoding="utf8",
    )
    text = [f"{stamp(p['start'])} Instructor: {p['text']}" for p in data["phrases"]]
    text += [f"{stamp(c['start'] if c['start'] is not None else c['at'])} Audio description ({c['status']}): {c['text']}" for c in placed]
    text.sort()
    (root / "transcript.txt").write_text("\n".join(text), encoding="utf8")
    with (root / "events.csv").open("w", encoding="utf8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "timestamp", "classification", "description", "review", "placement"])
        statuses = {c["id"]: c["status"] for c in placed}
        def safe(x):
            if isinstance(x, str) and (x.startswith(("\t", "\r", "\n")) or x.lstrip().startswith(("=", "+", "-", "@"))):
                return "'" + x
            return x
        for c in cues:
            w.writerow(
                [
                    c["id"],
                    c["at"],
                    safe(c.get("classification", "")),
                    safe(c["text"]),
                    c.get("review_status", "pending"),
                    statuses.get(c["id"], "not approved"),
                ]
            )
    (root / "report.html").write_text(
        "<!doctype html><html lang=\"en\"><meta charset=\"utf-8\"><title>LabCue review</title><h1>"
        + escape(data["title"])
        + "</h1><h2>Coverage estimate (not certification)</h2><pre>"
        + escape(json.dumps(report["coverage"], indent=2))
        + "</pre><h2>Narration in the MP4</h2><pre>"
        + escape(json.dumps(report.get("scheduler", {}), indent=2))
        + "</pre><h2>Accessible transcript</h2><pre>"
        + escape("\n".join(text))
        + "</pre></html>",
        encoding="utf8",
    )
