"""Shared web helpers: templates, page context, rate limits, visitor IP and JSON bodies."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

from fastapi import Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from markupsafe import Markup, escape

from . import fx, listings

ROOT = Path(__file__).resolve().parent.parent
PUBLIC = ROOT / "public"
ASSETS = PUBLIC / "assets"
ASSET_BASE = (os.environ.get("ASSET_BASE_URL") or "").rstrip("/") + "/assets"
MAX_BODY = 40 * 1024

templates = Jinja2Templates(directory=str(ROOT / "templates"))
_versions: dict[str, tuple[float, str]] = {}


def asset(path: str) -> str:
    """URL for a file in public/assets with a cache-busting version, so browsers and CDNs can cache it for a year."""
    f = ASSETS / path
    try:
        m = f.stat().st_mtime
    except OSError:
        return f"{ASSET_BASE}/{path}"
    hit = _versions.get(path)
    if not hit or hit[0] != m:
        hit = (m, format(int(m), "x")[-7:])
        _versions[path] = hit
    return f"{ASSET_BASE}/{path}?v={hit[1]}"


def money(price: dict, cls: str = "price", full: bool = False) -> Markup:
    """A price that site.js can re-show in $ or £. price comes from listings.price_label()."""
    if not price.get("ngn"):
        return Markup(f'<span class="{escape(cls)} por">{escape(price["text"])}</span>')
    text = price["prefix"] + (listings.naira_full(price["ngn"]) if full else listings.naira_short(price["ngn"])) + price["suffix"]
    full_attr = ' data-full="1"' if full else ""
    return Markup(f'<span class="{escape(cls)} money" data-ngn="{int(price["ngn"])}" data-pre="{escape(price["prefix"])}" '
                  f'data-suf="{escape(price["suffix"])}"{full_attr}>{escape(text)}</span>')


def sm_video(name: str) -> str:
    """The light hero film for phones and slow connections, if deploy/make-mobile-videos.sh has made it."""
    return f"{ASSET_BASE}/video/sm/{name}.mp4" if (ASSETS / "video" / "sm" / f"{name}.mp4").is_file() else ""


templates.env.globals.update(A=ASSET_BASE, asset=asset, money=money, short=listings.naira_short, sm_video=sm_video)


def site_url(request: Request) -> str:
    return (os.environ.get("SITE_URL") or str(request.base_url)).rstrip("/")


def abs_url(request: Request, path: str) -> str:
    return path if path.startswith("http") else site_url(request) + path


async def render(request: Request, template: str, ctx: dict | None = None, *, title: str, description: str,
                 path: str | None = None, og_image: str | None = None, robots: str = "", og_type: str = "website",
                 status: int = 200, home: bool = False) -> HTMLResponse:
    rates = await fx.rates()
    page = {
        "title": title,
        "description": description,
        "canonical": abs_url(request, path if path is not None else request.url.path),
        "og_image": abs_url(request, og_image or f"{ASSET_BASE}/img/hero-og.jpg"),
        "robots": robots,
        "og_type": og_type,
    }
    base = {
        "request": request,
        "page": page,
        "home": home,
        "H": "" if home else "/",
        "props_href": "#properties" if home else "/properties",
        "TI": Markup(' tabindex="-1"') if home else "",
        "fx_json": Markup(json.dumps({"USD": rates["USD"], "GBP": rates["GBP"], "updated": rates.get("updated", "")})),
        "nums": {"contact": "→"},
    }
    return templates.TemplateResponse(request, template, {**base, **(ctx or {})}, status_code=status)


# ---------- visitor IP and a tiny in-memory rate limiter (per IP, per route) ----------
def client_ip(request: Request) -> str:
    """With TRUST_PROXY set (behind Nginx, Cloudflare...), read the visitor's IP from the proxy headers:
    "true" trusts the whole X-Forwarded-For chain, a number N trusts the last N proxies."""
    direct = request.client.host if request.client else "unknown"
    tp = os.environ.get("TRUST_PROXY", "").strip()
    if not tp:
        return direct
    cf = request.headers.get("cf-connecting-ip")
    if cf and tp.lower() in ("true", "cloudflare"):
        return cf.strip()
    xff = [p.strip() for p in request.headers.get("x-forwarded-for", "").split(",") if p.strip()]
    if not xff:
        return direct
    if tp.lower() in ("true", "cloudflare"):
        return xff[0]
    if tp.isdigit():
        chain = xff + [direct]
        return chain[max(0, len(chain) - 1 - int(tp))]
    return direct


_hits: dict[str, list[float]] = {}
_last_sweep = time.time()


def too_many(name: str, request: Request, max_hits: int, window: int) -> JSONResponse | None:
    global _last_sweep
    now = time.time()
    if now - _last_sweep > 600:
        for k in [k for k, v in _hits.items() if now > v[1]]:
            del _hits[k]
        _last_sweep = now
    key = f"{name}|{client_ip(request)}"
    rec = _hits.get(key)
    if not rec or now > rec[1]:
        rec = [0, now + window]
        _hits[key] = rec
    rec[0] += 1
    if rec[0] > max_hits:
        return JSONResponse({"error": "Too many requests. Please wait a few minutes and try again."},
                            status_code=429, headers={"Retry-After": str(int(rec[1] - now) + 1)})
    return None


async def read_json(request: Request):
    body = await request.body()
    if len(body) > MAX_BODY:
        return None, JSONResponse({"error": "Message too large."}, status_code=413)
    try:
        data = json.loads(body or b"{}")
    except ValueError:
        return None, JSONResponse({"error": "Invalid request."}, status_code=400)
    return (data if isinstance(data, dict) else {}), None


def text(v, max_len: int) -> str:
    return v.strip()[:max_len] if isinstance(v, str) else ""


def too_fast(started) -> bool:
    """Spam trap: forms submitted within 2.5 s of loading are almost always bots."""
    try:
        started = float(started or 0)
    except (TypeError, ValueError):
        return True
    return not started or time.time() * 1000 - started < 2500
