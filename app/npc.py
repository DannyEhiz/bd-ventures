"""Live market data from Nigeria Property Centre (nigeriapropertycentre.com).

Two lookups, both read the structured data (JSON-LD) the site publishes on its pages:
  get_price_index()  -> the NPC House Price Index: median asking price, typical range,
                        change on last month, listings live now, gross rental yield
  search_listings()  -> a sample of live listings with their asking prices

The index is published under CC BY 4.0, so answers must credit "Nigeria Property Centre".
Pages are cached for six hours so repeated questions don't re-fetch the site.
"""
from __future__ import annotations

import json
import re
import time
from collections import OrderedDict
from urllib.parse import urlencode, urlparse

import httpx

BASE = "https://nigeriapropertycentre.com"
UA = "Mozilla/5.0 (compatible; BDVenturesAssistant/1.0; real-estate price lookups)"
TTL = 6 * 60 * 60
MAX_CACHE = 300
_cache: "OrderedDict[str, tuple[float, dict]]" = OrderedDict()

PURPOSES = {"sale": "for-sale", "rent": "for-rent", "short-let": "short-let"}
TYPES = {"houses": "houses", "flats": "flats-apartments", "land": "land", "commercial": "commercial"}


def slug(s) -> str:
    s = str(s or "").lower().strip().replace("&", "and")
    s = re.sub(r"[^a-z0-9/]+", "-", s)
    s = re.sub(r"-+", "-", s)
    return re.sub(r"(^-|-$)", "", s)


def naira(n):
    if isinstance(n, str):
        try:
            n = float(n)
        except ValueError:
            return None
    if not isinstance(n, (int, float)) or n != n or n in (float("inf"), float("-inf")):
        return None
    if n >= 1e9:
        txt = f"{n / 1e9:.{1 if n >= 1e10 else 2}f}"
        return "₦" + re.sub(r"\.?0+$", "", txt, count=1) + "B"
    if n >= 1e6:
        return "₦" + re.sub(r"\.0$", "", f"{n / 1e6:.1f}") + "M"
    return "₦" + f"{n:,.0f}"


def decode(s) -> str:
    return (str(s or "")
            .replace("&amp;", "&").replace("&quot;", '"').replace("&#039;", "'").replace("&#39;", "'")
            .replace("&lt;", "<").replace("&gt;", ">").replace("&nbsp;", " "))


async def get_page(path: str) -> dict:
    hit = _cache.get(path)
    if hit and time.time() - hit[0] < TTL:
        return hit[1]
    async with httpx.AsyncClient(follow_redirects=True, timeout=12) as client:
        res = await client.get(BASE + path, headers={
            "User-Agent": UA, "Accept": "text/html", "Accept-Language": "en"})
    page = {"status": res.status_code, "url": str(res.url), "html": res.text if res.is_success else ""}
    if len(_cache) >= MAX_CACHE:
        _cache.popitem(last=False)
    _cache[path] = (time.time(), page)
    return page


def json_ld(html: str) -> list:
    out = []
    for m in re.finditer(r"<script[^>]*application/ld\+json[^>]*>([\s\S]*?)</script>", html, re.I):
        try:
            out.append(json.loads(m.group(1)))
        except ValueError:
            pass  # skip malformed block
    return out


def title(html: str) -> str:
    m = re.search(r"<title>([\s\S]*?)</title>", html, re.I)
    if not m:
        return ""
    return re.sub(r"\s*\|\s*Nigeria Property Centre\s*$", "", decode(m.group(1)), flags=re.I).strip()


def text_lines(html: str) -> list[str]:
    html = re.sub(r"<(script|style|noscript|svg)[^>]*>[\s\S]*?</\1>", " ", html, flags=re.I)
    html = re.sub(r"<[^>]+>", "\n", html)
    return [line.strip() for line in decode(html).split("\n") if line.strip()]


def location_paths(state, area) -> list[str]:
    """Candidate location paths, most specific first. Abuja districts carry a "-district"
    suffix on the site (maitama-district), so that variant is tried automatically."""
    st = slug(state).replace("/", "")
    if re.fullmatch(r"fct|federal-capital-territory|abuja-fct", st):
        st = "abuja"
    parts = [p for p in slug(area).split("/") if p]
    paths = []
    if parts:
        paths.append([st, *parts])
        last = parts[-1]
        if st == "abuja" and not last.endswith("-district"):
            paths.append([st, *parts[:-1], last + "-district"])
        if len(parts) > 1:
            paths.append([st, parts[0]])
    if st:
        paths.append([st])
    seen, out = set(), []
    for segs in paths:
        joined = "/".join(s for s in segs if s)
        if joined and joined not in seen:
            seen.add(joined)
            out.append(joined)
    return out


def _check_args(args: dict) -> tuple[str, str]:
    p = PURPOSES.get(args.get("purpose"))
    t = TYPES.get(args.get("property_type"))
    if not p:
        raise ValueError("purpose must be one of: " + ", ".join(PURPOSES))
    if not t:
        raise ValueError("property_type must be one of: " + ", ".join(TYPES))
    return p, t


def _bedrooms(b):
    try:
        b = int(b)
    except (TypeError, ValueError):
        return None
    return b if 1 <= b <= 10 else None


def _drop_none(d: dict) -> dict:
    return {k: v for k, v in d.items() if v is not None}


def _breakdown(lines: list[str]):
    """Rows of the "Breakdown" tables: "All sizes", "1 bedroom", ... followed by a price."""
    start = next((i for i, l in enumerate(lines) if re.match(r"BREAKDOWN", l, re.I)), -1)
    if start < 0:
        return None
    names = []
    for l in lines[start:start + 12]:
        if re.fullmatch(r"Flats|Houses|Land|Commercial", l, re.I) and l not in names:
            names.append(l)
    tables, cur = [], None
    end = min(len(lines), start + 260)
    for i in range(start + 1, end):
        l = lines[i]
        if re.fullmatch(r"Median", l, re.I):
            cur = {"rows": []}
            tables.append(cur)
            continue
        if re.match(r"(BREAKDOWN|Methodology|About this|How we)", l, re.I) and tables:
            break
        if cur is None:
            continue
        if re.fullmatch(r"All sizes|Studio|\d+ bedrooms?", l, re.I):
            nxt = lambda k: lines[k] if k < len(lines) else ""
            j, small = i + 1, False
            if re.search(r"small sample", nxt(j), re.I):
                small, j = True, j + 1
            price = nxt(j) if re.fullmatch(r"₦[\d.,]+[MBK]?(/year)?", nxt(j)) else None
            y = nxt(j + 2) if re.fullmatch(r"Gross yield", nxt(j + 1), re.I) else None
            if price:
                cur["rows"].append(_drop_none({"size": l, "median": price, "gross_yield": y or None,
                                               "small_sample": True if small else None}))
    named = [{"type": names[i] if i < len(names) else "Properties", "rows": t["rows"]}
             for i, t in enumerate(x for x in tables if x["rows"])]
    return named or None


async def get_price_index(args: dict) -> dict:
    p, t = _check_args(args)
    beds = _bedrooms(args.get("bedrooms"))
    tried, fallback = [], None
    for loc in location_paths(args.get("state"), args.get("area")):
        path = f"/market-trends/average-prices/{p}/{t}/{loc}" + (f"?bedrooms={beds}" if beds else "")
        page = await get_page(path)
        tried.append(loc)
        if page["status"] != 200 or not page["html"]:
            continue
        covers = title(page["html"])
        if re.match(r"Nigeria Property Centre Rent, House Price", covers, re.I):
            return {"found": False, "url": page["url"],
                    "note": f"The House Price Index has no figures for {t.replace('-', ' ', 1)} "
                            f"{p.replace('-', ' ', 1)}. Suggest a listings search instead."}
        blocks = [b for b in json_ld(page["html"]) if isinstance(b, dict)]
        faq = next((b for b in blocks if b.get("@type") == "FAQPage"), {})
        ds = next((b for b in blocks if b.get("@type") == "Dataset"), {})
        facts = [{"q": q.get("name"), "a": (q.get("acceptedAnswer") or {}).get("text")}
                 for q in (faq.get("mainEntity") or []) if isinstance(q, dict)]
        lines = text_lines(page["html"])

        def grab(rx):
            for line in lines:
                m = re.search(rx, line, re.I)
                if m:
                    return m.group(1)
            return None

        rel = re.search(r"\(([^)]*release)\)", str(ds.get("description") or "")) or re.search(r"\(([^)]+)\)$", covers)
        result = _drop_none({
            "found": True,
            "covers": covers,
            "release": rel.group(1) if rel else None,
            "facts": facts,
            "gross_rental_yield": grab(r"Gross rental yield\s*([\d.]+%)"),
            "typical_annual_rent": grab(r"rent for about (₦[\d.,]+[MBK]?) a year"),
            "breakdown": _breakdown(lines),
            "url": page["url"],
            "source": "Nigeria Property Centre House Price Index (CC BY 4.0)",
            "note": "Figures are median ASKING prices of listings, not completed sale prices.",
        })
        asked = slug(args.get("area")).split("/")[-1]
        if asked and re.sub(r"-district$", "", asked) not in slug(covers):
            result["scope_warning"] = (f'No figures for "{args.get("area")}" specifically; these cover: '
                                       f"{covers}. Say so to the user.")
            fallback = fallback or result
            continue
        return result
    if fallback:
        return fallback
    return {"found": False, "note": f"No price index page for that location (tried: {', '.join(tried)}). "
                                    "Check the spelling or try the state level."}


async def search_listings(args: dict) -> dict:
    p, t = _check_args(args)
    q = {}
    beds = _bedrooms(args.get("bedrooms"))
    if beds:
        q["bedrooms"] = beds
    for key, name in (("min_price", "minprice"), ("max_price", "maxprice")):
        try:
            v = float(args.get(key) or 0)
        except (TypeError, ValueError):
            v = 0
        if v > 0:
            q[name] = round(v)
    tried = []
    for loc in location_paths(args.get("state"), args.get("area")):
        path = f"/{p}/{t}/{loc}/showtype" + (f"?{urlencode(q)}" if q else "")
        page = await get_page(path)
        tried.append(loc)
        if page["status"] != 200 or not page["html"]:
            continue
        lst = next((b for b in json_ld(page["html"]) if isinstance(b, dict) and b.get("@type") == "ItemList"), {})
        items = []
        for it in (lst.get("itemListElement") or [])[:8]:
            if not isinstance(it, dict):
                continue
            segs = [s for s in urlparse(str(it.get("url") or "")).path.split("/") if s]
            root = loc.split("/")[0]
            st_idx = segs.index(root) if root in segs else -1
            kind = segs[2].replace("-", " ") if st_idx > 2 else None
            where = ", ".join(s.replace("-", " ") for s in reversed(segs[st_idx:-1])) if st_idx >= 0 else None
            items.append(_drop_none({"title": decode(it.get("name")),
                                     "price": naira((it.get("offers") or {}).get("price")),
                                     "kind": kind, "location": where, "url": it.get("url")}))
        covers = title(page["html"])
        result = {"found": bool(items), "covers": covers, "listings": items, "url": page["url"],
                  "source": "Nigeria Property Centre listings"}
        asked = slug(args.get("area")).split("/")[-1]
        if asked and re.sub(r"-district$", "", asked) not in slug(covers):
            result["scope_warning"] = (f'No listings page for "{args.get("area")}" specifically; these are for: '
                                       f"{covers}. Say so to the user.")
        return result
    return {"found": False, "note": f"No listings page for that location (tried: {', '.join(tried)})."}
