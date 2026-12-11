"""Start the BD Ventures website:  python main.py   (then open http://localhost:4200)"""
import os
import sys

import uvicorn
from dotenv import load_dotenv

load_dotenv()

if __name__ == "__main__":
    from app import db
    try:
        db.conn()          # connect and create the tables before the server starts
        db.close()
    except Exception as e:
        print(f"\n  DATABASE PROBLEM: {e}\n  The site needs its database to start. See README.md, section 'Database (Supabase)'.\n")
        sys.exit(1)
    uvicorn.run(
        "app.server:app",
        host=os.environ.get("HOST", "127.0.0.1"),
        port=int(os.environ.get("PORT") or 4200),
        reload=os.environ.get("RELOAD", "").lower() == "true",
        proxy_headers=False,  # app/server.py reads X-Forwarded-For itself when TRUST_PROXY is set
        log_level="info",
    )
