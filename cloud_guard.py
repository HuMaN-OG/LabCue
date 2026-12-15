"""Local opt-in, durable quota reservations, verification log, and response cache. Not a billing cap."""
import datetime
import hashlib
import json
import os
import sqlite3
from pathlib import Path
from azure_services import ServiceError

LIMITS = {"stt": 3600, "tts": 50000, "foundry": 10, "ocr": 100}


def permitted(provider):
    return os.getenv("LABCUE_CLOUD_CONSENT") == "yes" and (
        os.getenv("LABCUE_FOUNDRY_APPROVED") == "yes"
        if provider == "foundry"
        else os.getenv("LABCUE_" + ("VISION" if provider == "ocr" else "SPEECH") + "_F0_CONFIRMED") == "yes"
    )


def _resource(kind):
    """Partition successful checks and cached data when server settings change."""
    names = {
        "vision": ("VISION_ENDPOINT", "VISION_KEY"),
        "speech": ("SPEECH_REGION", "SPEECH_STT_ENDPOINT", "SPEECH_KEY"),
        "foundry": ("OPENAI_ENDPOINT", "OPENAI_DEPLOYMENT", "OPENAI_API_KEY"),
    }
    service = {"ocr": "vision", "tts": "speech", "stt": "speech", "recognition": "speech"}.get(kind, kind)
    values = [os.getenv("AZURE_" + n, "").strip() for n in names[service]]
    return hashlib.sha256(json.dumps([kind, *values]).encode()).hexdigest()


class Guard:
    def __init__(self, root, *, use_cache=True):
        self.use_cache = use_cache
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def _connect(self):
        db = sqlite3.connect(self.root / "usage.sqlite3", timeout=15)
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA busy_timeout=15000")
        db.execute("CREATE TABLE IF NOT EXISTS usage(month TEXT,kind TEXT,units INTEGER,PRIMARY KEY(month,kind))")
        db.execute("CREATE TABLE IF NOT EXISTS cache(key TEXT PRIMARY KEY,value BLOB)")
        db.execute(
            "CREATE TABLE IF NOT EXISTS checks(service TEXT PRIMARY KEY,status TEXT,message TEXT,checked_at TEXT,details TEXT)"
        )
        return db

    def call(self, kind, units, key, request):
        if not permitted(kind):
            raise ServiceError("Cloud disabled: explicitly confirm consent and the resource tier.")
        if kind not in LIMITS or not isinstance(units, int) or units <= 0:
            raise ServiceError("Invalid quota reservation.")
        fingerprint = hashlib.sha256(_resource(kind).encode() + key).hexdigest()
        month = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m")
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT value FROM cache WHERE key=?", (fingerprint,)).fetchone()
            if self.use_cache and row:
                return row[0]
            used = db.execute("SELECT units FROM usage WHERE month=? AND kind=?", (month, kind)).fetchone()
            if (used[0] if used else 0) + units > LIMITS[kind]:
                raise ServiceError("LabCue local monthly request limit reached.")
            db.execute(
                "INSERT INTO usage VALUES(?,?,?) ON CONFLICT(month,kind) DO UPDATE SET units=units+excluded.units",
                (month, kind, units),
            )
        result = request()
        if not self.use_cache:
            return result
        with self._connect() as db:
            db.execute("INSERT OR REPLACE INTO cache VALUES(?,?)", (fingerprint, result))
        return result

    def clear_cache(self):
        path = self.root / "usage.sqlite3"
        if path.exists():
            with self._connect() as db:
                db.execute("DELETE FROM cache")

    def record_check(self, service, status, message, details=None):
        now = datetime.datetime.now(datetime.timezone.utc).isoformat()
        with self._connect() as db:
            db.execute(
                "INSERT INTO checks(service,status,message,checked_at,details) VALUES(?,?,?,?,?) "
                "ON CONFLICT(service) DO UPDATE SET status=excluded.status,message=excluded.message,"
                "checked_at=excluded.checked_at,details=excluded.details",
                (service, status, message[:300], now, json.dumps({"resource": _resource(service), "result": details or {}})),
            )

    def summary(self):
        month = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m")
        usage = {k: 0 for k in LIMITS}
        cache_count = 0
        checks = {}
        path = self.root / "usage.sqlite3"
        if path.exists():
            with self._connect() as db:
                for kind, units in db.execute("SELECT kind,units FROM usage WHERE month=?", (month,)):
                    usage[kind] = units
                row = db.execute("SELECT COUNT(*) FROM cache").fetchone()
                cache_count = row[0] if row else 0
                for svc, st, msg, ts, det in db.execute("SELECT service,status,message,checked_at,details FROM checks"):
                    try:
                        parsed = json.loads(det) if det else {}
                    except ValueError:
                        parsed = {}
                    if isinstance(parsed, dict) and parsed.get("resource") == _resource(svc):
                        checks[svc] = {"status": st, "message": msg, "checked_at": ts, "details": parsed["result"]}
        return {"month": month, "usage": usage, "limits": dict(LIMITS), "cache_entries": cache_count, "checks": checks}
