"""Admin sign-in: one password, set as ADMIN_PASSWORD in .env. Signed session cookies and CSRF tokens.

There are no admin accounts to create: whoever knows ADMIN_PASSWORD can open /admin.
Changing ADMIN_PASSWORD (and restarting the site) signs out every open admin session.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import secrets

from fastapi import HTTPException, Request

from . import db

MIN_LENGTH = 10
ADMIN = {"id": 0, "name": "Admin", "email": "", "role": "admin"}


def secret_key() -> str:
    key = os.environ.get("SECRET_KEY")
    if key:
        return key
    f = db.DATA / "secret.key"
    if f.is_file():
        return f.read_text().strip()
    db.DATA.mkdir(parents=True, exist_ok=True)
    key = secrets.token_urlsafe(48)
    f.write_text(key)
    try:
        os.chmod(f, 0o600)
    except OSError:
        pass
    return key


def admin_password() -> str:
    return (os.environ.get("ADMIN_PASSWORD") or "").strip()


def admin_problem() -> str | None:
    """Why the admin panel is locked, or None when ADMIN_PASSWORD is usable."""
    pw = admin_password()
    if not pw:
        return "The admin panel is locked: add ADMIN_PASSWORD to the .env file and restart the site."
    if len(pw) < MIN_LENGTH:
        return f"The admin panel is locked: ADMIN_PASSWORD in .env must be at least {MIN_LENGTH} characters. Change it and restart the site."
    return None


def check_admin_password(attempt: str) -> bool:
    if admin_problem():
        return False
    a = hashlib.sha256((attempt or "").encode()).digest()
    b = hashlib.sha256(admin_password().encode()).digest()
    return hmac.compare_digest(a, b)


def _fingerprint() -> str:
    """Ties a signed-in session to the current password: a new ADMIN_PASSWORD invalidates old sessions."""
    return hmac.new(secret_key().encode(), admin_password().encode(), hashlib.sha256).hexdigest()[:32]


def current_user(request: Request) -> dict | None:
    if admin_problem():
        return None
    fp = request.session.get("admin")
    if not fp or not hmac.compare_digest(fp, _fingerprint()):
        return None
    return ADMIN


def login(request: Request) -> None:
    request.session.clear()
    request.session["admin"] = _fingerprint()
    request.session["csrf"] = secrets.token_urlsafe(24)


def csrf_token(request: Request) -> str:
    tok = request.session.get("csrf")
    if not tok:
        tok = secrets.token_urlsafe(24)
        request.session["csrf"] = tok
    return tok


def check_csrf(request: Request, token: str | None) -> None:
    if not token or not hmac.compare_digest(token, request.session.get("csrf") or ""):
        raise HTTPException(status_code=400, detail="Your session expired. Go back, refresh the page and try again.")
