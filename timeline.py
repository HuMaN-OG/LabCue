"""Schedule reviewed descriptions inside the available speech gaps, in seconds."""
from pathlib import Path

PADDING = 0.25
MAX_LAG = 8.0


def speech_gaps(phrases, duration):
    intervals = sorted((max(0.0, p["start"] - PADDING), min(duration, p["end"] + PADDING))
                       for p in phrases if p["end"] > p["start"])
    cursor = 0.0
    gaps = []
    for start, end in intervals:
        if start > cursor:
            gaps.append((cursor, start))
        cursor = max(cursor, end)
    if cursor < duration:
        gaps.append((cursor, duration))
    return gaps


def schedule(cues, phrases, duration):
    gaps = speech_gaps(phrases, duration)
    cursor = 0.0
    result = []
    for i, cue in enumerate(cues):
        event = cue["at"]
        next_event = cues[i + 1]["at"] if i + 1 < len(cues) else duration
        row = {**cue, "start": None, "end": None}
        for left, right in gaps:
            start = max(left, event, cursor)
            end = start + cue["length"]
            if start <= event + MAX_LAG and end <= min(right, next_event) + 0.000001:
                row.update(start=round(start, 3), end=round(end, 3), status="narrated")
                cursor = end + 0.1
                break
        else:
            row["status"] = "text only — no room for the recorded voice"
        result.append(row)
    return result


def stamp(seconds):
    value = round(seconds * 1000)
    return f"{value // 3600000:02}:{value // 60000 % 60:02}:{value // 1000 % 60:02}.{value % 1000:03}"


def caption_text(phrases, cues):
    entries = [(p["start"], p["end"], p["text"]) for p in phrases]
    entries += [(c["start"], c["end"], "[Audio description] " + c["text"])
                for c in cues if c["start"] is not None]
    lines = ["WEBVTT", ""]
    from html import escape
    for start, end, text in sorted(entries):
        plain = " ".join(text.split())
        lines.extend([f"{stamp(start)} --> {stamp(end)}", escape(plain), ""])
    return "\n".join(lines) + "\n"


def captions(path: Path, phrases, cues):
    path.write_text(caption_text(phrases, cues), encoding="utf8")


def optimized_schedule(cues, phrases, duration):
    """Ordered weighted scheduling with a Pareto frontier (finish time, importance).

    For each event, keep skip and earliest feasible placement. An earlier finish
    with equal/higher score dominates later finishes; all durations are measured.
    A small delay penalty breaks ties. This allows late placement after a new
    visual event if still within MAX_LAG, unlike the strict greedy baseline.
    """
    import math
    gaps=speech_gaps(phrases,duration)
    states=[(0.,0.,[])]
    for cue in sorted(cues,key=lambda c:(c['at'],c['id'])):
        variants=[]
        for cursor,score,rows in states:
            variants.append((cursor,score,rows+[{**cue,'start':None,'end':None,'status':'text only — no room for the recorded voice or higher-priority cue selected'}]))
            for left,right in gaps:
                start=math.ceil(max(left,cursor,cue['at'])*1000)/1000
                end=math.ceil((start+cue['length'])*1000)/1000
                if start<=cue['at']+MAX_LAG and end<=right:
                    value=cue.get('importance',1)-.01*(start-cue['at'])
                    variants.append((end+.1,score+value,rows+[{**cue,'start':start,'end':end,'status':'narrated'}]))
                    break
        states=[];best=-float('inf')
        for state in sorted(variants,key=lambda x:(x[0],-x[1])):
            if state[1]>best+1e-9:
                states.append(state);best=state[1]
    return max(states,key=lambda x:(x[1],-x[0]))[2]


def overlap_seconds(cues, protected):
    """Union protected spans first so overlapping protections are not double-counted."""
    merged=[]
    for a,b in sorted((p['start'],p['end']) for p in protected if p['end']>p['start']):
        if merged and a<=merged[-1][1]: merged[-1]=(merged[-1][0],max(merged[-1][1],b))
        else: merged.append((a,b))
    return round(sum(max(0,min(c['end'],b)-max(c['start'],a)) for c in cues if c['start'] is not None for a,b in merged),6)


def fit_remaining(placed, protected, duration, *, rate=1.0, shorten=None, strict=False):
    """Keep every existing placement. Try one measured, bounded tempo change per near miss.

    Call shorten(id, multiplier) only when the predicted clip might fit. A
    caller must use the returned audio only if the measured clip actually fits.
    """
    from math import ceil, floor

    rows = [dict(c) for c in placed]
    gaps = speech_gaps(protected, duration)
    cursor = 0.0
    # The same order as the original scheduler, including earlier skipped cues.
    for i, row in enumerate(rows):
        if row["start"] is not None:
            cursor = row["end"] + 0.1
            continue
        deadline = next((c["start"] - 0.1 for c in rows[i+1:] if c["start"] is not None), duration)
        if strict and i + 1 < len(rows):
            deadline = min(deadline, rows[i + 1]["at"])
        windows = []
        for left, right in gaps:
            start = ceil(max(left, cursor, row["at"]) * 1000)
            stop = floor(min(right, deadline) * 1000)
            if start / 1000 <= row["at"] + MAX_LAG and stop > start:
                windows.append((start, stop))
        room = max((stop - start for start, stop in windows), default=0)
        row["available_seconds"] = room / 1000
        if not shorten or not room:
            continue
        cap = min(120, floor(150 / rate))
        required = ceil(row["length"] * 100000 / room)
        if required > cap or cap <= 102:
            continue
        multiplier = min(cap, max(103, required + 2)) / 100
        length = shorten(row["id"], multiplier)
        for start, stop in windows:
            end = start + ceil(length * 1000)
            if end <= stop:
                row.update(start=start / 1000, end=end / 1000, original_length=row["length"],
                           length=length, tempo_multiplier=multiplier, status="narrated")
                cursor = row["end"] + 0.1
                break
    return rows
