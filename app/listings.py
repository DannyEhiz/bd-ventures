"""Listings: queries, search filters, and the small view models the templates use."""
from __future__ import annotations

import json
import os
import re
import unicodedata
from urllib.parse import parse_qs, quote_plus, urlencode, urlparse

from . import db

OFFERS = {"sale": "For sale", "rent": "For rent", "offplan": "Off-plan", "lease": "For lease"}
CATEGORIES = {"residential": "Residential", "commercial": "Commercial", "land": "Land"}
STATUSES = {"draft": "Draft (hidden)", "published": "Published", "under_offer": "Under offer", "sold": "Sold", "let": "Let"}
PUBLIC_STATUSES = ("published", "under_offer", "sold", "let")
SEARCH_STATUSES = ("published", "under_offer")
PERIODS = {"": "", "year": "/year", "m2_year": "/m²/year"}
IMG_WIDTHS = (480, 960, 1600)
SORTS = {"new": "Newest", "price_asc": "Price: low to high", "price_desc": "Price: high to low"}
PAGE_SIZE = 12

MEDIA_BASE = (os.environ.get("MEDIA_BASE_URL") or "/media").rstrip("/")


def slugify(text: str) -> str:
    t = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    t = re.sub(r"[^a-z0-9]+", "-", t).strip("-")
    return t[:80] or "listing"


def unique_slug(title: str, exclude_id: int | None = None) -> str:
    base = slugify(title)
    slug, n = base, 2
    while db.val("SELECT id FROM listings WHERE slug = ? AND id IS DISTINCT FROM ?::bigint", slug, exclude_id):
        slug, n = f"{base}-{n}", n + 1
    return slug


# ---------- money ----------
def naira_short(n) -> str:
    if n is None:
        return ""
    n = float(n)
    if n >= 1e9:
        return "₦" + re.sub(r"\.?0+$", "", f"{n / 1e9:.2f}") + "B"
    if n >= 1e6:
        return "₦" + re.sub(r"\.0$", "", f"{n / 1e6:.1f}") + "M"
    return "₦" + f"{n:,.0f}"


def naira_full(n) -> str:
    return "" if n is None else "₦" + f"{float(n):,.0f}"


def price_label(l: dict, short: bool = True) -> dict:
    """{'text': 'FROM ₦257.6M/year', 'ngn': 257600000 or None, 'prefix': 'FROM ', 'suffix': '/year'}"""
    suffix = PERIODS.get(l.get("price_period") or "", "")
    prefix = "From " if l.get("price_from") else ""
    if l.get("price_on_request") or not l.get("price_ngn"):
        return {"text": (prefix + "price on request").capitalize() if prefix else "Price on request",
                "ngn": None, "prefix": prefix, "suffix": suffix}
    amount = naira_short(l["price_ngn"]) if short else naira_full(l["price_ngn"])
    return {"text": f"{prefix}{amount}{suffix}", "ngn": l["price_ngn"], "prefix": prefix, "suffix": suffix}


# ---------- images ----------
def img_url(path: str, w: int = 960) -> str:
    if path.startswith("/"):                     # a bundled /assets/... file (single size)
        return path
    w = min(IMG_WIDTHS, key=lambda x: abs(x - w))
    return f"{MEDIA_BASE}/{path}-{w}.webp"


def img_srcset(path: str) -> str:
    if path.startswith("/"):
        return ""
    return ", ".join(f"{MEDIA_BASE}/{path}-{w}.webp {w}w" for w in IMG_WIDTHS)


def images_for(owner: str, owner_id: int, kind: str | None = None) -> list[dict]:
    if kind:
        rows = db.q("SELECT * FROM images WHERE owner=? AND owner_id=? AND kind=? ORDER BY sort, id", owner, owner_id, kind)
    else:
        rows = db.q("SELECT * FROM images WHERE owner=? AND owner_id=? ORDER BY sort, id", owner, owner_id)
    for r in rows:
        r["url"] = img_url(r["path"], 960)
        r["large"] = img_url(r["path"], 1600)
        r["small"] = img_url(r["path"], 480)
        r["srcset"] = img_srcset(r["path"])
    return rows


def covers_for(ids: list[int]) -> dict[int, dict]:
    if not ids:
        return {}
    marks = ",".join("?" * len(ids))
    rows = db.q(f"""SELECT * FROM images WHERE owner='listing' AND kind='photo' AND owner_id IN ({marks})
                    ORDER BY owner_id, sort, id""", *ids)
    out = {}
    for r in rows:
        if r["owner_id"] not in out:
            r["url"] = img_url(r["path"], 960)
            r["srcset"] = img_srcset(r["path"])
            out[r["owner_id"]] = r
    return out


# ---------- view models ----------
def filter_key(l: dict) -> str:
    if l["category"] == "commercial":
        return "commercial"
    if l["offer"] in ("offplan", "rent"):
        return l["offer"]
    return "sale"


def tag(l: dict) -> str:
    if l["status"] in ("sold", "let", "under_offer"):
        return STATUSES[l["status"]].upper()
    if l["offer"] == "offplan":
        return "OFF-PLAN" + (f" · {l['completion'].upper()}" if l.get("completion") else "")
    if l["category"] == "commercial":
        return "COMMERCIAL · " + ("LEASE" if l["offer"] in ("lease", "rent") else "SALE")
    return OFFERS[l["offer"]].upper()


def specs(l: dict) -> list[tuple[str, str]]:
    out = []
    if l.get("bedrooms"):
        beds = str(l["bedrooms"]) + (f"–{l['bedrooms_max']}" if l.get("bedrooms_max") and l["bedrooms_max"] > l["bedrooms"] else "")
        out.append((beds, "BEDS"))
    if l.get("bathrooms"):
        out.append((str(l["bathrooms"]), "BATHS"))
    if l.get("units"):
        out.append((str(l["units"]), (l.get("units_label") or "units").upper()))
    if l.get("floors"):
        out.append((str(l["floors"]), "FLOORS"))
    if l.get("size_m2"):
        out.append((f"{l['size_m2']:,}" + ("+" if l.get("size_from") else ""), "M²"))
    if l.get("parking"):
        out.append((str(l["parking"]), "PARKING"))
    return out


def location(l: dict) -> str:
    return ", ".join(x for x in (l.get("area"), l.get("state")) if x)


def card(l: dict, cover: dict | None) -> dict:
    return {
        **l,
        "url": f"/properties/{l['slug']}",
        "k": filter_key(l),
        "tag": tag(l),
        "gold_tag": l["offer"] == "sale" and l["category"] != "commercial" and l["status"] == "published",
        "specs": specs(l)[:3],
        "loc": location(l),
        "price": price_label(l),
        "cover": cover,
    }


def cards(rows: list[dict]) -> list[dict]:
    covers = covers_for([r["id"] for r in rows])
    return [card(r, covers.get(r["id"])) for r in rows]


HOME_COUNT = 3   # how many listings the homepage shows


def featured(limit: int = HOME_COUNT) -> list[dict]:
    """The homepage selection: listings ticked "Feature on the homepage" first (lowest Order first),
    topped up with the newest published listings when fewer than `limit` are ticked."""
    rows = db.q(f"""SELECT * FROM listings WHERE status IN ({','.join('?' * len(PUBLIC_STATUSES))})
                    ORDER BY featured DESC, (status IN ('sold','let')), sort, COALESCE(published_at, created_at) DESC
                    LIMIT ?""", *PUBLIC_STATUSES, limit)
    return cards(rows)


def get_public(slug: str) -> dict | None:
    return db.one(f"SELECT * FROM listings WHERE slug = ? AND status IN ({','.join('?' * len(PUBLIC_STATUSES))})",
                  slug, *PUBLIC_STATUSES)


def related(l: dict, limit: int = 3) -> list[dict]:
    rows = db.q("""SELECT * FROM listings WHERE id != ? AND status IN ('published','under_offer')
                   ORDER BY (state = ?) DESC, (offer = ?) DESC, (area = ?) DESC, COALESCE(published_at, created_at) DESC
                   LIMIT ?""", l["id"], l["state"], l["offer"], l["area"], limit)
    return cards(rows)


def video_embed(url: str) -> dict | None:
    """YouTube / Vimeo page links become privacy-friendly embeds; .mp4 links play natively."""
    url = (url or "").strip()
    if not url.startswith("https://"):
        return None
    u = urlparse(url)
    host = u.netloc.lower().removeprefix("www.").removeprefix("m.")
    vid = None
    if host == "youtu.be":
        vid = u.path.strip("/").split("/")[0]
    elif host.endswith("youtube.com"):
        if u.path.startswith(("/embed/", "/shorts/", "/live/")):
            vid = u.path.split("/")[2]
        else:
            vid = (parse_qs(u.query).get("v") or [None])[0]
    if vid and re.fullmatch(r"[\w-]{6,20}", vid):
        return {"kind": "iframe", "src": f"https://www.youtube-nocookie.com/embed/{vid}?rel=0"}
    if host.endswith("vimeo.com"):
        m = re.search(r"/(\d{5,12})", u.path)
        if m:
            return {"kind": "iframe", "src": f"https://player.vimeo.com/video/{m.group(1)}"}
    if u.path.lower().endswith((".mp4", ".webm")):
        return {"kind": "video", "src": url}
    return None


def tour_embed(url: str) -> str | None:
    url = (url or "").strip()
    return url if url.startswith("https://") else None


def map_embed(l: dict) -> dict:
    if l.get("lat") is not None and l.get("lng") is not None and l.get("show_address"):
        query = f"{l['lat']},{l['lng']}"
        zoom = 16
    else:
        query = ", ".join(x for x in (l.get("address") if l.get("show_address") else "", l.get("area"), l.get("state"), "Nigeria") if x)
        zoom = 16 if l.get("show_address") and l.get("address") else 13
    return {"src": f"https://maps.google.com/maps?q={quote_plus(query)}&z={zoom}&output=embed",
            "link": f"https://www.google.com/maps/search/?api=1&query={quote_plus(query)}",
            "exact": bool(l.get("show_address"))}


# ---------- search ----------
def parse_filters(params) -> dict:
    def num(k):
        v = re.sub(r"[^\d]", "", str(params.get(k) or ""))
        return int(v) if v else None
    f = {
        "offer": params.get("offer") if params.get("offer") in OFFERS else "",
        "cat": params.get("cat") if params.get("cat") in CATEGORIES else "",
        "state": str(params.get("state") or "")[:40],
        "area": str(params.get("area") or "")[:60],
        "beds": num("beds"),
        "min": num("min"),
        "max": num("max"),
        "q": str(params.get("q") or "").strip()[:80],
    }
    if f["beds"] and not 1 <= f["beds"] <= 10:
        f["beds"] = None
    return f


def filters_active(f: dict) -> bool:
    return any(f.get(k) for k in ("offer", "cat", "state", "area", "beds", "min", "max", "q"))


def filters_label(f: dict) -> str:
    parts = []
    if f.get("beds"):
        parts.append(f"{f['beds']}+ bed")
    parts.append(CATEGORIES.get(f.get("cat"), "").lower() or "property")
    if f.get("offer"):
        parts.append(OFFERS[f["offer"]].lower())
    loc = ", ".join(x for x in (f.get("area"), f.get("state")) if x)
    if loc:
        parts.append(f"in {loc}")
    if f.get("min") and f.get("max"):
        parts.append(f"{naira_short(f['min'])}–{naira_short(f['max'])}")
    elif f.get("max"):
        parts.append(f"up to {naira_short(f['max'])}")
    elif f.get("min"):
        parts.append(f"from {naira_short(f['min'])}")
    if f.get("q"):
        parts.append(f"matching “{f['q']}”")
    s = " ".join(parts)
    return s[:1].upper() + s[1:]


def _where(f: dict) -> tuple[str, list]:
    w = [f"status IN ({','.join('?' * len(SEARCH_STATUSES))})"]
    a: list = list(SEARCH_STATUSES)
    if f.get("offer"):
        w.append("offer = ?"); a.append(f["offer"])
    if f.get("cat"):
        w.append("category = ?"); a.append(f["cat"])
    if f.get("state"):
        w.append("lower(state) = lower(?)"); a.append(f["state"])
    if f.get("area"):
        w.append("lower(area) = lower(?)"); a.append(f["area"])
    if f.get("beds"):
        w.append("COALESCE(bedrooms_max, bedrooms) >= ?"); a.append(f["beds"])
    if f.get("min") or f.get("max"):
        w.append("price_on_request = 0 AND price_ngn IS NOT NULL")
        if f.get("min"):
            w.append("price_ngn >= ?"); a.append(f["min"])
        if f.get("max"):
            w.append("price_ngn <= ?"); a.append(f["max"])
    if f.get("q"):
        w.append("(title ILIKE ? OR summary ILIKE ? OR area ILIKE ? OR property_type ILIKE ?)")
        a += ["%" + f["q"].replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"] * 4
    return " AND ".join(w), a


def search(f: dict, sort: str = "new", page: int = 1) -> dict:
    where, args = _where(f)
    total = db.val(f"SELECT COUNT(*) FROM listings WHERE {where}", *args)
    order = {
        "price_asc": "price_on_request, price_ngn IS NULL, price_ngn ASC",
        "price_desc": "price_on_request, price_ngn IS NULL, price_ngn DESC",
    }.get(sort, "featured DESC, COALESCE(published_at, created_at) DESC")
    pages = max(1, -(-total // PAGE_SIZE))
    page = min(max(1, page), pages)
    rows = db.q(f"SELECT * FROM listings WHERE {where} ORDER BY {order}, id DESC LIMIT ? OFFSET ?",
                *args, PAGE_SIZE, (page - 1) * PAGE_SIZE)
    hidden_por = 0
    if f.get("min") or f.get("max"):
        g = {**f, "min": None, "max": None}
        w2, a2 = _where(g)
        hidden_por = db.val(f"SELECT COUNT(*) FROM listings WHERE {w2} AND (price_on_request = 1 OR price_ngn IS NULL)", *a2)
    return {"items": cards(rows), "total": total, "page": page, "pages": pages, "hidden_por": hidden_por}


def facets() -> dict:
    states = [r["state"] for r in db.q("SELECT DISTINCT state FROM listings WHERE status IN ('published','under_offer') AND state != '' ORDER BY state")]
    areas = db.q("SELECT DISTINCT state, area FROM listings WHERE status IN ('published','under_offer') AND area != '' ORDER BY state, area")
    return {"states": states, "areas": areas}


def query_string(f: dict, **extra) -> str:
    d = {k: v for k, v in {**f, **extra}.items() if v not in (None, "", 0)}
    return urlencode(d)


def matches(l: dict, f: dict) -> bool:
    """Python twin of _where(), for email alerts on a single newly published listing."""
    if l["status"] not in SEARCH_STATUSES:
        return False
    if f.get("offer") and l["offer"] != f["offer"]:
        return False
    if f.get("cat") and l["category"] != f["cat"]:
        return False
    if f.get("state") and l["state"].lower() != f["state"].lower():
        return False
    if f.get("area") and l["area"].lower() != f["area"].lower():
        return False
    if f.get("beds") and (l.get("bedrooms_max") or l.get("bedrooms") or 0) < f["beds"]:
        return False
    if f.get("min") or f.get("max"):
        if l.get("price_on_request") or not l.get("price_ngn"):
            return False
        if f.get("min") and l["price_ngn"] < f["min"]:
            return False
        if f.get("max") and l["price_ngn"] > f["max"]:
            return False
    if f.get("q"):
        hay = " ".join(str(l.get(k) or "") for k in ("title", "summary", "area", "property_type")).lower()
        if f["q"].lower() not in hay:
            return False
    return True


def for_assistant(limit: int = 40) -> str:
    """Summary of BD's own live listings for the chat assistant's instructions (full details via ai_search)."""
    rows = db.q(f"""SELECT * FROM listings WHERE status IN ({','.join('?' * len(PUBLIC_STATUSES))})
                    ORDER BY (status IN ('sold','let')), featured DESC, COALESCE(published_at, created_at) DESC LIMIT ?""",
                *PUBLIC_STATUSES, limit)
    if not rows:
        return "- (No listings published yet.)"
    total = db.val(f"SELECT COUNT(*) FROM listings WHERE status IN ({','.join('?' * len(PUBLIC_STATUSES))})", *PUBLIC_STATUSES)
    lines = []
    for l in rows:
        bits = [l["title"], location(l), tag(l).lower(), l["property_type"]]
        sp = ", ".join(f"{a} {b.lower()}" for a, b in specs(l))
        if sp:
            bits.append(sp)
        bits.append(price_label(l, short=False)["text"])
        if l["offer"] == "offplan" and l.get("deposit_pct") and l.get("plan_months"):
            bits.append(f"payment plan: {l['deposit_pct']}% deposit, balance over {l['plan_months']} months")
        if l.get("title_document"):
            bits.append(f"title: {l['title_document']}")
        if l.get("summary"):
            bits.append(l["summary"][:160])
        bits.append(f"page: /properties/{l['slug']}")
        lines.append("- " + " — ".join(b for b in bits if b))
    if total > len(rows):
        lines.append(f"- …and {total - len(rows)} more: use search_bd_listings to find them.")
    return "\n".join(lines)


def ai_details(l: dict) -> dict:
    """One BD listing, in full, for the chat assistant."""
    out = {
        "title": l["title"], "page": f"/properties/{l['slug']}", "status": l["status"].replace("_", " "),
        "offer": OFFERS.get(l["offer"], l["offer"]), "category": l["category"], "type": l["property_type"],
        "location": location(l), "price": price_label(l, short=False)["text"],
        "price_naira": None if l.get("price_on_request") else l.get("price_ngn"),
        "specs": ", ".join(f"{a} {b.lower()}" for a, b in specs(l)),
        "summary": l["summary"], "description": (l["description"] or "")[:1200],
        "features": [x.strip() for x in (l["features"] or "").splitlines() if x.strip()][:15],
        "title_document": l["title_document"], "completion": l["completion"],
    }
    if l["offer"] == "offplan" and l.get("deposit_pct") and l.get("plan_months"):
        out["payment_plan"] = f"{l['deposit_pct']}% deposit, balance over {l['plan_months']} months"
    if l.get("show_address") and l.get("address"):
        out["address"] = l["address"]
    if l.get("is_sample"):
        out["note"] = "Sample listing from the website design, not a real property: say details will be confirmed by an advisor."
    return {k: v for k, v in out.items() if v not in (None, "", [])}


def ai_search_sync(args: dict) -> dict:
    """search_bd_listings: BD's own properties matching the visitor's needs, with full details."""
    if args.get("slug"):
        l = db.one(f"SELECT * FROM listings WHERE slug = ? AND status IN ({','.join('?' * len(PUBLIC_STATUSES))})",
                   str(args["slug"]).strip("/").split("/")[-1], *PUBLIC_STATUSES)
        return {"found": bool(l), "listings": [ai_details(l)] if l else []}
    f = parse_filters({"offer": args.get("offer"), "cat": args.get("category"), "state": args.get("state"),
                       "beds": args.get("min_bedrooms"), "min": args.get("min_price"),
                       "max": args.get("max_price"), "q": args.get("keyword")})
    where, a = _where(f)
    area = str(args.get("area") or "").strip()[:60]
    if area:   # "Lekki" should also find "Lekki Phase 1"
        where += " AND (area ILIKE ? OR address ILIKE ?)"
        a += ["%" + area.replace("%", "").replace("_", " ") + "%"] * 2
        f["area"] = area
    total = db.val(f"SELECT COUNT(*) FROM listings WHERE {where}", *a)
    rows = db.q(f"SELECT * FROM listings WHERE {where} ORDER BY featured DESC, COALESCE(published_at, created_at) DESC LIMIT 6", *a)
    out = {"found": bool(rows), "total_matching": total, "listings": [ai_details(l) for l in rows],
           "search_page": "/properties" + (("?" + query_string(f)) if filters_active(f) else "")}
    if not rows:
        out["note"] = "No BD Ventures property matches. Say so, suggest loosening the filters, offering an advisor, or market listings (search_listings)."
    return out


async def ai_search(args: dict) -> dict:
    import asyncio
    return await asyncio.to_thread(ai_search_sync, args)


def to_json(f: dict) -> str:
    return json.dumps({k: v for k, v in f.items() if v not in (None, "")}, sort_keys=True)
