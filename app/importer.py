"""Copy the old SQLite database (data/bd.sqlite3) into Postgres, once.

Runs on the first start with Postgres if the new database is empty and the old file exists, or by hand:
  python manage.py import-sqlite [path/to/bd.sqlite3]
Ids are kept, so links like /admin/leads/12 still work. Chat messages, which SQLite kept as one JSON list
per conversation, become one row each in chat_messages. The SQLite file is left untouched.
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from . import db

# Copied in this order (later tables point at earlier ones).
TABLES = ["listings", "images", "leads", "bookings", "chats", "testimonials", "projects", "saved_searches",
          "alerts_sent", "settings"]


def _columns(table: str) -> set[str]:
    return {r["column_name"] for r in db.q(
        "SELECT column_name FROM information_schema.columns WHERE table_schema = ? AND table_name = ?",
        db.schema_name(), table)}


def is_empty() -> bool:
    return not any(db.val(f"SELECT EXISTS (SELECT 1 FROM {t})") for t in ("listings", "leads", "chats", "bookings"))


def run(path: Path | None = None) -> dict[str, int]:
    """Copy every table. Refuses if the Postgres database already has data."""
    path = Path(path or db.SQLITE_FILE)
    if not path.exists():
        raise FileNotFoundError(f"No SQLite database at {path}")
    if not is_empty():
        raise RuntimeError("The Postgres database already has listings, leads or chats; nothing was imported.")
    src = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    src.row_factory = sqlite3.Row
    have = {r[0] for r in src.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    counts: dict[str, int] = {}
    with db.tx():
        db.run("DELETE FROM settings")          # the fresh database may hold a "seeded" flag from a first start
        for table in TABLES:
            if table not in have:
                continue
            cols = _columns(table)
            n = 0
            for row in src.execute(f"SELECT * FROM {table}"):
                r = dict(row)
                msgs = []
                if table == "chats":
                    try:
                        msgs = json.loads(r.get("messages") or "[]")
                    except ValueError:
                        msgs = []
                data = {k: v for k, v in r.items() if k in cols}
                if not data:
                    continue
                marks = ", ".join("?" for _ in data)
                db.run(f"INSERT INTO {table} ({', '.join(data)}) VALUES ({marks}) ON CONFLICT DO NOTHING", *data.values())
                for m in msgs:
                    if isinstance(m, dict) and m.get("role") and m.get("content") is not None:
                        db.run("INSERT INTO chat_messages (chat_id, role, content, at) VALUES (?, ?, ?, ?)",
                               r["id"], m["role"], str(m["content"]), m.get("at") or r.get("updated_at") or db.now())
                        counts["chat_messages"] = counts.get("chat_messages", 0) + 1
                n += 1
            counts[table] = n
            if "id" in cols:   # continue numbering after the highest imported id
                db.run(f"SELECT setval(pg_get_serial_sequence('{db.schema_name()}.{table}', 'id'), "
                       f"GREATEST((SELECT COALESCE(MAX(id), 0) FROM {table}), 1), (SELECT COUNT(*) > 0 FROM {table}))")
        db.set_setting("sqlite_imported", {"from": str(path), "at": db.now(), "counts": counts})
    src.close()
    return counts


def auto() -> dict[str, int] | None:
    """On start: import once if the old file exists and Postgres is still empty."""
    if not db.SQLITE_FILE.exists() or db.get_setting("sqlite_imported") or not is_empty():
        return None
    return run()
