"""Exchange rates for showing naira prices in US dollars and pounds.

Rates come from open.er-api.com (free, updated daily, no key needed) and are cached for 12 hours.
The admin panel can pin fixed rates instead (Settings -> Currency).
"""
from __future__ import annotations

import time

import httpx

from . import db

URL = "https://open.er-api.com/v6/latest/NGN"
REFRESH = 12 * 60 * 60
FALLBACK = {"USD": 1 / 1550, "GBP": 1 / 2050}   # used only until the first successful fetch


async def rates() -> dict:
    """{'USD': dollars per naira, 'GBP': pounds per naira, 'updated': 'YYYY-MM-DD', 'source': ...}"""
    manual = db.get_setting("fx_manual")
    if manual and manual.get("enabled") and manual.get("usd") and manual.get("gbp"):
        return {"USD": 1 / float(manual["usd"]), "GBP": 1 / float(manual["gbp"]),
                "updated": manual.get("updated", ""), "source": "fixed"}
    cached = db.get_setting("fx_cache")
    if cached and time.time() - cached.get("at", 0) < REFRESH:
        return cached["data"]
    try:
        async with httpx.AsyncClient(timeout=8) as client:
            r = await client.get(URL)
        d = r.json()
        if d.get("result") != "success":
            raise ValueError("bad response")
        data = {"USD": d["rates"]["USD"], "GBP": d["rates"]["GBP"],
                "updated": time.strftime("%Y-%m-%d", time.gmtime(d.get("time_last_update_unix", time.time()))),
                "source": "open.er-api.com"}
        db.set_setting("fx_cache", {"at": time.time(), "data": data})
        return data
    except Exception as e:
        print("[fx] rate fetch failed:", e)
        if cached:
            return cached["data"]
        return {**FALLBACK, "updated": "", "source": "estimate"}
