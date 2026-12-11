"""BD Ventures maintenance commands.

  python manage.py seed                         add the six sample listings again
  python manage.py unseed                       delete all sample listings
  python manage.py backup [FOLDER]              save every table (JSON) and the uploaded photos into FOLDER (default: backups/)
  python manage.py import-sqlite [FILE]         copy an old SQLite database (default: data/bd.sqlite3) into the empty Postgres database
  python manage.py check                        test the database connection
  python manage.py notify-test                  send a test notification to your phone (ntfy)
"""
from __future__ import annotations

import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")

from app import db, importer, seed  # noqa: E402  (after .env so DATABASE_URL and DATA_DIR apply)

TABLES = ["listings", "images", "leads", "bookings", "chats", "chat_messages", "testimonials", "projects",
          "saved_searches", "alerts_sent", "settings"]


def main(argv: list[str]) -> int:
    cmd = argv[1] if len(argv) > 1 else "help"
    if cmd == "seed":
        print(f"Added {seed.seed(force=True)} sample listings.")
    elif cmd == "unseed":
        print(f"Deleted {seed.unseed()} sample listings.")
    elif cmd == "check":
        db.conn()
        print(f"Connected: {db.describe()}")
        for t in TABLES:
            print(f"  {t:15} {db.val(f'SELECT COUNT(*) FROM {t}')}")
    elif cmd == "notify-test":
        import asyncio
        from app import mailer, notify
        if not notify.configured():
            print("NTFY_TOPIC is not set in .env.")
            return 1
        ok = asyncio.run(notify.push("BD Ventures: test notification", "Phone notifications for website chats are working.",
                                     priority=5, tags=["white_check_mark"], click=mailer.site_url() + "/admin/chats"))
        print(f"Sent to {notify.describe()}" if ok else "Could not send: see the message above.")
        return 0 if ok else 1
    elif cmd == "import-sqlite":
        counts = importer.run(Path(argv[2]) if len(argv) > 2 else None)
        print("Imported: " + ", ".join(f"{v} {k}" for k, v in counts.items()))
    elif cmd == "backup":
        dest = Path(argv[2] if len(argv) > 2 else ROOT / "backups") / datetime.now().strftime("%Y%m%d-%H%M%S")
        dest.mkdir(parents=True)
        with db.tx():   # one consistent snapshot of every table
            db.run("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            for t in TABLES:
                rows = db.q(f"SELECT * FROM {t} ORDER BY 1")
                (dest / f"{t}.json").write_text(json.dumps(rows, ensure_ascii=False, default=str), encoding="utf-8")
        if db.UPLOADS.exists():
            shutil.copytree(db.UPLOADS, dest / "uploads")
        print(f"Backup written to {dest}")
    else:
        print(__doc__)
        return 0 if cmd in ("help", "-h", "--help") else 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
