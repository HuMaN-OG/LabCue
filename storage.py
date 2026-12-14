"""Atomic project records with a versioned SQLite catalog; media stays on disk."""

import json
import os
import sqlite3
import uuid
from contextlib import contextmanager


@contextmanager
def db(root):
    root.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(root / "catalog.sqlite3", timeout=15)
    try:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS projects (id TEXT PRIMARY KEY, title TEXT NOT NULL, updated TEXT DEFAULT CURRENT_TIMESTAMP)"
        )
        conn.execute("PRAGMA user_version=1")
        yield conn
        conn.commit()
    finally:
        conn.close()


def save(folder, data):
    data["revision"] = data.get("revision", 0) + 1
    temp = folder / ("project-" + uuid.uuid4().hex + ".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf8")
    os.replace(temp, folder / "project.json")
    with db(folder.parent) as conn:
        conn.execute(
            "INSERT INTO projects(id,title) VALUES(?,?) ON CONFLICT(id) DO UPDATE SET title=excluded.title,updated=CURRENT_TIMESTAMP",
            (folder.name, data["title"]),
        )


def list_projects(root):
    with db(root) as conn:
        return [
            {"job": i, "title": t, "updated": u}
            for i, t, u in conn.execute(
                "SELECT id,title,updated FROM projects ORDER BY updated DESC, rowid DESC"
            )
            if (root / i / "project.json").is_file()
        ]


def delete(root, id):
    with db(root) as conn:
        conn.execute("DELETE FROM projects WHERE id=?", (id,))
