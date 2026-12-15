"""Atomic project records with a WAL-enabled SQLite catalog; media stays on disk."""
import json
import os
import sqlite3
import uuid
from contextlib import contextmanager
from pathlib import Path


@contextmanager
def db(root):
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(root / "catalog.sqlite3", timeout=15)
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=15000")
        conn.execute(
            "CREATE TABLE IF NOT EXISTS projects "
            "(id TEXT PRIMARY KEY, title TEXT NOT NULL, updated TEXT DEFAULT CURRENT_TIMESTAMP)"
        )
        conn.execute("PRAGMA user_version=1")
        yield conn
        conn.commit()
    finally:
        conn.close()


def save(folder, data):
    folder = Path(folder)
    revision = data.get("revision", 0) + 1
    temp = folder / ("project-" + uuid.uuid4().hex + ".tmp")
    target = folder / "project.json"
    previous = target.read_bytes() if target.exists() else None
    replaced = False
    try:
        temp.write_text(json.dumps({**data, "revision": revision}, ensure_ascii=False), encoding="utf8")
        with db(folder.parent) as conn:
            conn.execute(
                "INSERT INTO projects(id,title) VALUES(?,?) "
                "ON CONFLICT(id) DO UPDATE SET title=excluded.title,updated=CURRENT_TIMESTAMP",
                (folder.name, data["title"]),
            )
            os.replace(temp, target)
            replaced = True
    except BaseException:
        # A failed catalog commit must not leave a draft referencing discarded media.
        if replaced:
            if previous is None:
                target.unlink(missing_ok=True)
            else:
                temp.write_bytes(previous)
                os.replace(temp, target)
        raise
    finally:
        temp.unlink(missing_ok=True)
    data["revision"] = revision


def rename(root, job_id, title):
    folder = Path(root) / job_id
    record_path = folder / "project.json"
    if not record_path.is_file():
        return None
    data = json.loads(record_path.read_text("utf8"))
    data["title"] = title
    save(folder, data)
    return data


def _project_summary(root: Path, job_id: str, title: str, updated: str):
    record_path = root / job_id / "project.json"
    if not record_path.is_file():
        return None
    summary = {
        "job": job_id,
        "title": title,
        "updated": updated,
        "duration": None,
        "mode": None,
        "cue_count": 0,
        "approved_count": 0,
        "rejected_count": 0,
        "has_export": False,
        "poster": None,
        "status": "ready",
    }
    try:
        data = json.loads(record_path.read_text("utf8"))
        cues = data.get("cues", [])
        approved = sum(1 for c in cues if c.get("review_status") == "approved")
        rejected = sum(1 for c in cues if c.get("review_status") == "rejected")
        has_export = bool(data.get("latest_export", {}).get("version"))
        poster = None
        if (root / job_id / "poster.jpg").is_file():
            poster = f"/api/{job_id}/media/poster.jpg"
        elif cues and cues[0].get("after") and (root / job_id / cues[0]["after"]).is_file():
            poster = f"/api/{job_id}/media/{cues[0]['after']}"
        summary.update(
            {
                "title": data.get("title", title),
                "duration": data.get("duration"),
                "mode": data.get("mode"),
                "cue_count": len(cues),
                "approved_count": approved,
                "rejected_count": rejected,
                "has_export": has_export,
                "poster": poster,
                "status": "exported" if has_export else ("reviewed" if approved or rejected else "ready"),
            }
        )
    except (OSError, ValueError, TypeError):
        pass
    return summary


def list_projects(root):
    root = Path(root)
    with db(root) as conn:
        rows = conn.execute("SELECT id,title,updated FROM projects ORDER BY updated DESC, rowid DESC").fetchall()
    items = []
    for job_id, title, updated in rows:
        item = _project_summary(root, job_id, title, updated)
        if item is not None:
            items.append(item)
    return items


def delete(root, job_id):
    with db(root) as conn:
        conn.execute("DELETE FROM projects WHERE id=?", (job_id,))
