"""BD Ventures website server (FastAPI): public pages, JSON API, admin panel and static files."""
from __future__ import annotations

import mimetypes
import os
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

from fastapi import FastAPI, Request  # noqa: E402
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse  # noqa: E402
from starlette.exceptions import HTTPException as StarletteHTTPException  # noqa: E402
from starlette.middleware.gzip import GZipMiddleware  # noqa: E402
from starlette.middleware.sessions import SessionMiddleware  # noqa: E402
from starlette.staticfiles import StaticFiles  # noqa: E402

from . import admin, api, auth, db, mailer, notify, pages  # noqa: E402
from .assistant import api_key  # noqa: E402
from .web import PUBLIC  # noqa: E402

for _type, _ext in (("image/webp", ".webp"), ("font/woff2", ".woff2"), ("video/mp4", ".mp4"), ("image/svg+xml", ".svg"),
                    ("text/css", ".css"), ("text/javascript", ".js"), ("application/manifest+json", ".webmanifest")):
    mimetypes.add_type(_type, _ext)


@asynccontextmanager
async def lifespan(_app):
    try:
        db.conn()
    except Exception as e:
        print(f"\n  DATABASE PROBLEM: {e}\n  The site can't start without its database. See README.md: Database.\n", flush=True)
        raise SystemExit(1)
    from . import importer, seed
    try:
        if (counts := importer.auto()):
            print("  Copied your existing data from data/bd.sqlite3 into the database: "
                  + ", ".join(f"{v} {k.replace('_', ' ')}" for k, v in counts.items() if v), flush=True)
    except Exception as e:
        print(f"  Could not copy the old SQLite data: {e}", flush=True)
    if (n := seed.seed()):
        print(f"  Added {n} sample listings (replace them in the admin panel).")
    port = os.environ.get("PORT") or "4200"
    email = ("dry run (printed, not sent)" if mailer._dry_run() and mailer.configured()
             else "on" if mailer.configured() else "OFF (add EMAIL and SMTP_* to .env)")
    print(f"BD Ventures site running at http://localhost:{port}")
    print(f"  AI chat:  {'on' if api_key() else 'OFF (add OPENAI-KEY to .env)'}")
    print(f"  Email:    {email}")
    print(f"  Database: {db.describe()}")
    print(f"  Phone:    {notify.describe()}")
    links = os.environ.get("SITE_URL") or ""
    print(f"  Links in emails: {links or mailer.site_url() + '  (only works on this computer: set SITE_URL in .env when you go live)'}")
    print(f"  Admin:    {'on (sign in at /admin with ADMIN_PASSWORD)' if not auth.admin_problem() else 'LOCKED (add ADMIN_PASSWORD to .env, 10+ characters)'}")
    print("", flush=True)
    yield
    db.close()


app = FastAPI(title="BD Ventures", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)

HTTPS = (os.environ.get("SITE_URL") or "").startswith("https://")


class Cached(StaticFiles):
    """Static files with long cache lifetimes: versioned (?v=) and uploaded files never change."""
    def __init__(self, *a, max_age: int = 3600, **kw):
        super().__init__(*a, **kw)
        self.max_age = max_age

    def file_response(self, full_path, stat_result, scope, status_code=200):
        resp = super().file_response(full_path, stat_result, scope, status_code)
        versioned = b"v=" in (scope.get("query_string") or b"")
        age = 31536000 if versioned else self.max_age
        resp.headers["Cache-Control"] = f"public, max-age={age}" + (", immutable" if versioned or age >= 2592000 else "")
        return resp


app.mount("/assets", Cached(directory=PUBLIC / "assets", max_age=7 * 86400), name="assets")
db.UPLOADS.mkdir(parents=True, exist_ok=True)
app.mount("/media", Cached(directory=db.UPLOADS, max_age=365 * 86400), name="media")

app.include_router(api.router)
app.include_router(admin.router)
app.include_router(pages.router)


@app.get("/site.webmanifest")
async def manifest():
    return FileResponse(PUBLIC / "site.webmanifest", media_type="application/manifest+json",
                        headers={"Cache-Control": "public, max-age=86400"})


@app.get("/logos")
@app.get("/logos.html")
async def logos():
    return FileResponse(PUBLIC / "logos.html", headers={"Cache-Control": "no-cache"})


@app.exception_handler(admin.Redirect)
async def to_login(request: Request, exc: admin.Redirect):
    return RedirectResponse(exc.url, status_code=303)


@app.exception_handler(StarletteHTTPException)
async def http_error(request: Request, exc: StarletteHTTPException):
    if request.url.path.startswith("/api/"):
        return JSONResponse({"error": exc.detail if exc.status_code != 404 else "Not found"}, status_code=exc.status_code)
    if exc.status_code == 404:
        return await pages.not_found(request)
    if exc.status_code == 405:
        return JSONResponse({"error": "Method not allowed"}, status_code=405)
    if request.url.path.startswith("/admin"):
        return await pages.message(request, "ADMIN", "Something needs attention", str(exc.detail), exc.status_code,
                                   cta="BACK TO ADMIN", cta_href="/admin")
    return await pages.message(request, "ERROR", "Something went wrong", str(exc.detail), exc.status_code)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    res = await call_next(request)
    res.headers.setdefault("X-Content-Type-Options", "nosniff")
    res.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    res.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    res.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    if HTTPS:
        res.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    if request.url.path.startswith(("/admin", "/api/")):
        res.headers.setdefault("Cache-Control", "no-store")
    return res


class TextGZip:
    """Gzip HTML, CSS, JS and JSON only. Images and video are already compressed, and gzipping video
    would break the byte-range requests browsers use to stream and seek it."""
    SKIP = (".mp4", ".webm", ".webp", ".jpg", ".jpeg", ".png", ".woff2", ".ico")

    def __init__(self, app):
        self.app = app
        self.gz = GZipMiddleware(app, minimum_size=1024, compresslevel=6)

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and (scope["path"].lower().endswith(self.SKIP) or scope["path"].startswith("/media/")):
            return await self.app(scope, receive, send)
        return await self.gz(scope, receive, send)


app.add_middleware(TextGZip)
app.add_middleware(SessionMiddleware, secret_key=auth.secret_key(), session_cookie="bd_admin", max_age=12 * 3600,
                   same_site="lax", https_only=HTTPS)
