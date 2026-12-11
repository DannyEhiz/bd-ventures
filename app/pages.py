"""Public pages: home, property search, property pages, calculator, privacy, alerts, sitemap and robots."""
from __future__ import annotations

import json
import re
import time
from datetime import date
from html import escape as h

from fastapi import APIRouter, BackgroundTasks, Request
from fastapi.responses import PlainTextResponse, RedirectResponse, Response

from . import alerts, bookings, db, listings, notify
from .web import ASSET_BASE, abs_url, render, site_url

router = APIRouter()

PRICE_STEPS = [10_000_000, 25_000_000, 50_000_000, 75_000_000, 100_000_000, 150_000_000, 200_000_000, 300_000_000,
               500_000_000, 750_000_000, 1_000_000_000, 1_500_000_000, 2_000_000_000, 3_000_000_000, 5_000_000_000]
HOME_DESC = "BD Ventures develops, sells and manages considered homes and commercial spaces in Lagos and Abuja, from first viewing to handover."


def org_ld(request: Request) -> str:
    base = site_url(request)
    return json.dumps({
        "@context": "https://schema.org", "@type": "RealEstateAgent", "name": "BD Ventures Ltd", "url": base + "/",
        "logo": abs_url(request, f"{ASSET_BASE}/brand/icon-512.png"),
        "image": abs_url(request, f"{ASSET_BASE}/brand/bd-ventures-logo.webp"),
        "description": HOME_DESC, "telephone": "+234 808 313 2836", "email": "properties.bdventures@gmail.com",
        "address": {"@type": "PostalAddress", "streetAddress": "H 153, Road 3, Ikota Shopping Complex, VGC",
                    "addressLocality": "Lekki", "addressRegion": "Lagos", "addressCountry": "NG"},
        "openingHours": "Mo-Fr 09:00-18:00", "areaServed": ["Lagos", "Abuja"],
    }, ensure_ascii=False).replace("</", "<\\/")


def section_numbers(present: list[str]) -> dict:
    return {k: f"{i:02d}" for i, k in enumerate(present, 1)}


def published_projects() -> list[dict]:
    out = []
    for p in db.q("SELECT * FROM projects WHERE published = 1 ORDER BY sort, id DESC"):
        p["images"] = listings.images_for("project", p["id"])
        out.append(p)
    return out


def published_testimonials() -> list[dict]:
    out = []
    for t in db.q("SELECT * FROM testimonials WHERE published = 1 ORDER BY sort, id DESC"):
        t["photo_url"] = listings.img_url(t["photo"], 480) if t["photo"] else ""
        out.append(t)
    return out


@router.get("/")
async def home(request: Request):
    featured = listings.featured()
    keys = {p["k"] for p in featured}
    buttons = [(k, v) for k, v in (("sale", "FOR SALE"), ("rent", "TO RENT"), ("offplan", "OFF-PLAN"), ("commercial", "COMMERCIAL")) if k in keys]
    projects, testimonials = published_projects(), published_testimonials()
    order = ["about", "properties", "services", "process", "why"] + (["projects"] if projects else []) + \
            (["testimonials"] if testimonials else []) + ["faq", "contact"]
    return await render(request, "index.html", {
        "featured": featured, "filter_buttons": buttons if len(buttons) > 1 and len(featured) > 3 else [],
        "projects": projects, "testimonials": testimonials, "nums": section_numbers(order), "org_ld": org_ld(request),
    }, title="BD Ventures — Ground worth building on", description=HOME_DESC, path="/", home=True)


@router.get("/properties")
async def search(request: Request):
    qp = request.query_params
    f = listings.parse_filters(qp)
    sort = qp.get("sort") if qp.get("sort") in listings.SORTS else "new"
    try:
        page = max(1, int(qp.get("page") or 1))
    except ValueError:
        page = 1
    res = listings.search(f, sort, page)
    active = listings.filters_active(f)
    label = listings.filters_label(f)

    def qs(**extra):
        return listings.query_string({**f, "sort": "" if sort == "new" else sort}, **extra)
    noindex = any(f.get(k) for k in ("q", "min", "max", "beds")) or sort != "new"
    canonical = "/properties" + (f"?{qs(page=res['page'] if res['page'] > 1 else '')}" if (active or res["page"] > 1) else "")
    title = (f"{label} | BD Ventures" if active else "Properties for sale and rent in Lagos and Abuja | BD Ventures")
    return await render(request, "properties.html", {
        "f": f, "sort": sort, "res": res, "active": active, "label": label, "facets": listings.facets(),
        "offers": listings.OFFERS, "cats": listings.CATEGORIES, "sorts": listings.SORTS, "price_steps": PRICE_STEPS,
        "qs": qs, "filters_json": listings.to_json(f), "started": int(time.time() * 1000),
        "enquiry_message": f"I'm looking for: {label}." if active else "",
    }, title=title, description="Search BD Ventures homes, off-plan developments, land and commercial property. Filter by area, price and bedrooms, and get new listings by email.",
        path=canonical, robots="noindex,follow" if noindex else "")


def details_for(l: dict) -> list[tuple[str, str]]:
    d = [("Offer", listings.OFFERS[l["offer"]]), ("Category", listings.CATEGORIES[l["category"]])]
    if l["property_type"]:
        d.append(("Type", l["property_type"]))
    for v, lab in listings.specs(l):
        d.append((lab.capitalize() if lab != "M²" else "Size (m²)", v))
    if l["title_document"]:
        d.append(("Title", l["title_document"]))
    if l["completion"]:
        d.append(("Completion", l["completion"]))
    if l["offer"] == "offplan" and l["deposit_pct"] and l["plan_months"]:
        d.append(("Payment plan", f"{l['deposit_pct']}% deposit, balance over {l['plan_months']} months"))
    d.append(("Status", listings.STATUSES[l["status"]]))
    d.append(("Reference", f"BD-{l['id']:04d}"))
    return d


def listing_ld(request: Request, l: dict, photos: list[dict], canonical: str) -> str:
    kind = {"residential": "SingleFamilyResidence", "commercial": "Place", "land": "Place"}[l["category"]]
    if re.search(r"flat|apartment|penthouse|maisonette", l["property_type"], re.I):
        kind = "Apartment"
    place = {"@type": kind, "name": l["title"],
             "address": {"@type": "PostalAddress", "addressLocality": l["area"], "addressRegion": l["state"], "addressCountry": "NG"}}
    if l["bedrooms"] and kind != "Place":
        place["numberOfBedrooms"] = l["bedrooms"]
    if l["bathrooms"] and kind != "Place":
        place["numberOfBathroomsTotal"] = l["bathrooms"]
    if l["size_m2"]:
        place["floorSize"] = {"@type": "QuantitativeValue", "value": l["size_m2"], "unitCode": "MTK"}
    listing = {"@type": "RealEstateListing", "name": l["title"], "url": canonical,
               "description": l["summary"] or (l["description"] or "")[:300],
               "image": [abs_url(request, p["large"]) for p in photos[:6]], "about": place}
    if l["published_at"]:
        listing["datePosted"] = l["published_at"][:10]
    if l["price_ngn"] and not l["price_on_request"]:
        listing["offers"] = {"@type": "Offer", "price": l["price_ngn"], "priceCurrency": "NGN",
                             "availability": "https://schema.org/" + ("InStock" if l["status"] == "published" else "SoldOut"),
                             "businessFunction": "http://purl.org/goodrelations/v1#" + ("LeaseOut" if l["offer"] in ("rent", "lease") else "Sell")}
    crumbs = {"@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": 1, "name": "Home", "item": site_url(request) + "/"},
        {"@type": "ListItem", "position": 2, "name": "Properties", "item": site_url(request) + "/properties"},
        {"@type": "ListItem", "position": 3, "name": l["title"], "item": canonical}]}
    return json.dumps({"@context": "https://schema.org", "@graph": [listing, crumbs]}, ensure_ascii=False).replace("</", "<\\/")


@router.get("/properties/{slug}")
async def property_page(request: Request, slug: str):
    l = listings.get_public(slug)
    if not l:
        old = db.one("SELECT slug FROM listings WHERE id = ? AND status != 'draft'", int(slug)) if slug.isdigit() else None
        if old:
            return RedirectResponse(f"/properties/{old['slug']}", status_code=301)
        return await not_found(request)
    photos = listings.images_for("listing", l["id"], "photo")
    plans = listings.images_for("listing", l["id"], "floorplan")
    c = listings.card(l, photos[0] if photos else None)
    canonical = abs_url(request, c["url"])
    slots = bookings.availability(l["id"]) if l["status"] in ("published", "under_offer") else []
    interest = {"rent": "Renting a home", "lease": "Commercial space", "offplan": "Off-plan investment"}.get(l["offer"], "Buying a home")
    if l["category"] == "commercial":
        interest = "Commercial space"
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", l["description"] or "") if p.strip()]
    desc = l["summary"] or (paragraphs[0][:155] if paragraphs else f"{l['title']}, {c['loc']}.")
    price = listings.price_label(l, short=False)
    return await render(request, "property.html", {
        "l": l, "c": c, "photos": photos, "plans": plans, "price": price, "specs_all": listings.specs(l),
        "paragraphs": paragraphs, "features": [x.strip(" -•\t") for x in (l["features"] or "").splitlines() if x.strip(" -•\t")],
        "details": details_for(l), "video": listings.video_embed(l["video_url"]), "tour": listings.tour_embed(l["tour_url"]),
        "map": listings.map_embed(l), "slots": slots, "slots_json": json.dumps(slots).replace("</", "<\\/"),
        "related": listings.related(l), "ld": listing_ld(request, l, photos, canonical), "canonical": canonical,
        "enquiry_property": l["title"], "enquiry_interest": interest,
        "enquiry_message": f"I'd like more details on {l['title']} (ref BD-{l['id']:04d}).",
    }, title=f"{l['title']}, {c['loc']} · {listings.price_label(l)['text']} | BD Ventures", description=desc,
        path=c["url"], og_image=photos[0]["large"] if photos else None, og_type="article")


@router.get("/calculator")
async def calculator(request: Request):
    try:
        price = int(re.sub(r"[^\d]", "", request.query_params.get("price", "")) or 0) or None
    except ValueError:
        price = None
    mode = "plan" if request.query_params.get("mode") == "plan" else "mortgage"
    return await render(request, "calculator.html", {"price": price, "mode": mode},
                        title="Mortgage and payment plan calculator | BD Ventures",
                        description="Estimate monthly mortgage repayments or an off-plan payment plan for property in Nigeria, in naira, dollars or pounds.",
                        path="/calculator")


@router.get("/privacy")
async def privacy(request: Request):
    return await render(request, "privacy.html", {"updated": date.today().strftime("%d %B %Y").lstrip("0")},
                        title="Privacy notice | BD Ventures", description="How BD Ventures handles your personal data.", path="/privacy")


async def message(request: Request, kicker: str, heading: str, text: str, status: int = 200, **extra):
    return await render(request, "message.html", {"kicker": kicker, "heading": heading, "text": text, **extra},
                        title=f"{heading} | BD Ventures", description=text, robots="noindex", status=status)


@router.get("/alerts/confirm/{token}")
async def alert_confirm(request: Request, token: str, background: BackgroundTasks):
    already = alerts.is_confirmed(token)
    s = alerts.confirm(token)
    if s and not already:
        background.add_task(notify.event, "alert_confirmed", label=s["label"])
    if not s:
        return await message(request, "PROPERTY ALERTS", "That link has expired", "This alert was removed or the link is incomplete. You can create a new alert on the properties page.", 404)
    return await message(request, "PROPERTY ALERTS", "Your alert is on",
                         f"We'll email {s['email']} when a new property matches: {s['label']}. Every email has a one-click unsubscribe link.")


@router.api_route("/alerts/unsubscribe/{token}", methods=["GET", "POST"])
async def alert_unsubscribe(request: Request, token: str, background: BackgroundTasks):
    s = alerts.unsubscribe(token)
    if s:
        background.add_task(notify.event, "alert_cancelled", label=s["label"])
    if request.method == "POST":
        return Response(status_code=204)
    if not s:
        return await message(request, "PROPERTY ALERTS", "Already unsubscribed", "There's no active alert for that link.", 404)
    return await message(request, "PROPERTY ALERTS", "You're unsubscribed", f"We won't send any more emails for: {s['label']}.")


@router.get("/robots.txt")
async def robots(request: Request):
    return PlainTextResponse(f"User-agent: *\nDisallow: /admin\nDisallow: /api/\nDisallow: /alerts/\n\nSitemap: {site_url(request)}/sitemap.xml\n")


@router.get("/sitemap.xml")
async def sitemap(request: Request):
    base = site_url(request)
    urls = [(f"{base}/", None, "1.0"), (f"{base}/properties", None, "0.9"), (f"{base}/calculator", None, "0.5"),
            (f"{base}/privacy", None, "0.2")]
    for r in db.q("SELECT slug, updated_at, status FROM listings WHERE status IN ('published','under_offer','sold','let') ORDER BY updated_at DESC"):
        urls.append((f"{base}/properties/{r['slug']}", r["updated_at"][:10], "0.8" if r["status"] in ("published", "under_offer") else "0.3"))
    for r in db.q("SELECT DISTINCT state, area FROM listings WHERE status IN ('published','under_offer') AND area != ''"):
        urls.append((f"{base}/properties?{listings.query_string({'state': r['state'], 'area': r['area']})}", None, "0.6"))
    body = "".join(f"<url><loc>{h(u)}</loc>{f'<lastmod>{m}</lastmod>' if m else ''}<priority>{p}</priority></url>" for u, m, p in urls)
    xml = f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{body}</urlset>'
    return Response(xml, media_type="application/xml")


@router.get("/favicon.ico")
async def favicon():
    return RedirectResponse(f"{ASSET_BASE}/brand/favicon-48.png", status_code=301)


async def not_found(request: Request):
    return await message(request, "NOT FOUND", "We couldn't find that page",
                         "It may have moved, or the property is no longer listed. Try the property search instead.", 404)
