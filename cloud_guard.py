"""Local opt-in, durable quota reservations, and response cache. Not a billing cap."""

import datetime
import hashlib
import os
import sqlite3
from pathlib import Path

from azure_services import ServiceError

LIMITS = {"stt": 3600, "tts": 50000, "foundry": 10, "ocr": 100}


def permitted(provider):
    return os.getenv("LABCUE_CLOUD_CONSENT") == "yes" and (
        os.getenv("LABCUE_FOUNDRY_APPROVED") == "yes"
        if provider == "foundry"
        else os.getenv(
            "LABCUE_" + ("VISION" if provider == "ocr" else "SPEECH") + "_F0_CONFIRMED"
        )
        == "yes"
    )


class Guard:
    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def call(self, kind, units, key, request):
        if not permitted(kind):
            raise ServiceError(
                "Cloud disabled: explicitly confirm consent and the resource tier."
            )
        fingerprint = hashlib.sha256(key).hexdigest()
        month = datetime.datetime.now(datetime.UTC).strftime("%Y-%m")
        with sqlite3.connect(self.root / "usage.sqlite3", timeout=15) as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS usage(month TEXT,kind TEXT,units INTEGER,PRIMARY KEY(month,kind))"
            )
            db.execute(
                "CREATE TABLE IF NOT EXISTS cache(key TEXT PRIMARY KEY,value BLOB)"
            )
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT value FROM cache WHERE key=?", (fingerprint,)
            ).fetchone()
            if row:
                return row[0]
            used = db.execute(
                "SELECT units FROM usage WHERE month=? AND kind=?", (month, kind)
            ).fetchone()
            if (used[0] if used else 0) + units > LIMITS[kind]:
                raise ServiceError("LabCue local monthly request limit reached.")
            db.execute(
                "INSERT INTO usage VALUES(?,?,?) ON CONFLICT(month,kind) DO UPDATE SET units=units+excluded.units",
                (month, kind, units),
            )
        result = request()
        with sqlite3.connect(self.root / "usage.sqlite3", timeout=15) as db:
            db.execute(
                "INSERT OR REPLACE INTO cache VALUES(?,?)", (fingerprint, result)
            )
        return result

    def clear_cache(self):
        path = self.root / "usage.sqlite3"
        if path.exists():
            with sqlite3.connect(path) as db:
                db.execute("DELETE FROM cache")
