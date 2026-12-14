"""Edits to a single review. Call inside the app's media/write lock."""

import re
from typing import Annotated, Literal

from fastapi import HTTPException
from pydantic import BaseModel, Field

import engine
import media
import storage

MAX_CUES = 60


class ReviewCue(BaseModel):
    id: int
    text: str = Field(max_length=240)
    review_status: Literal["pending", "approved", "rejected"]


class Review(BaseModel):
    cues: list[ReviewCue] = Field(max_length=MAX_CUES)
    revision: int | None = Field(default=None, ge=0)
    # Text corrections preserve the measured speech timings.
    transcript: list[Annotated[str, Field(min_length=1, max_length=2000)]] | None = (
        Field(default=None, max_length=1200)
    )
    add_at: float | None = Field(default=None, ge=0, allow_inf_nan=False)


def check_revision(data, expected):
    if expected is not None and expected != data.get("revision", 0):
        raise HTTPException(
            409,
            "This project changed in another tab. Copy your edits and reopen the saved project.",
        )


def clean(text):
    line = " ".join(text.split())
    if re.search(r"[\x00-\x1f\x7f]", line):
        raise HTTPException(422, "Remove control characters from the text.")
    return line


def update(folder, data, review):
    check_revision(data, review.revision)
    known = {c["id"]: c for c in data["cues"]}
    ids = [c.id for c in review.cues]
    if len(set(ids)) != len(ids) or not set(ids) <= known.keys():
        raise HTTPException(422, "Choose unique cues from this project.")
    changed = False
    for edit in review.cues:
        cue = known[edit.id]
        text = clean(edit.text)
        if edit.review_status == "approved" and not text:
            raise HTTPException(422, "Write a description before approving a cue.")
        if text != cue["text"] or edit.review_status != cue.get(
            "review_status", "pending"
        ):
            changed = True
            cue.update(text=text, review_status=edit.review_status)
    if review.transcript is not None:
        if len(review.transcript) != len(data["phrases"]):
            raise HTTPException(
                422, "The transcript must keep the original number of phrases."
            )
        for phrase, raw in zip(data["phrases"], review.transcript):
            corrected = clean(raw)
            if not corrected:
                raise HTTPException(422, "A transcript line cannot be blank.")
            if corrected != phrase["text"]:
                phrase.update(text=corrected, edited=True)
                changed = True
        if changed:
            engine.compare_speech(data["cues"], data["phrases"], True)
    if review.add_at is not None:
        at = round(review.add_at, 3)
        if len(known) >= MAX_CUES:
            raise HTTPException(422, "The project already has 60 cues.")
        if at > data["duration"] - 0.1 or any(
            abs(c["at"] - at) < 0.1 for c in known.values()
        ):
            raise HTTPException(
                422, "Choose a point at least 0.1 seconds from another cue and the end."
            )
        idx = max(known, default=0) + 1
        pair = media.capture_pair(folder, idx, at, data["duration"])
        cue = dict(
            id=idx,
            at=at,
            **pair,
            text="",
            review_status="pending",
            provider="reviewer",
            importance=1,
        )
        engine.compare_speech([cue], data["phrases"], bool(data["phrases"]))
        data["cues"].append(cue)
        data["cues"].sort(key=lambda c: c["at"])
        changed = True
    if changed:
        data.pop("latest_export", None)
        data.pop("scheduler", None)
        data["coverage"] = engine.coverage(data["cues"])
        storage.save(folder, data)
    return data
