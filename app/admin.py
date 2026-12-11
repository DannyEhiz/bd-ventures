"""Admin panel (/admin): listings, photos, leads, bookings, chats, testimonials, projects, alerts, team and settings."""
from __future__ import annotations

import csv
import io
import re
from datetime import date

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from . import alerts, auth, bookings, chats, db, listings, mailer, media
from .web import client_ip, templates, too_many

router = APIRouter(prefix="/admin")
CHAT_NEEDS_REPLY = chats.NEEDS_REPLY


class Redirect(Exception):
    def __init__(self, url: str):
        self.url = url


# ---------- helpers ----------
def user_or_login(request: Request, admin_only: bool = False) -> dict:
    u = auth.current_user(request)
    if not u:
        raise Redirect("/admin/login?next=" + request.url.path)
    if admin_only and u["role"] != "admin":
        raise HTTPException(403, "Only administrators can open this page.")
    return u


def flash(request: Request, msg: str, kind: str = "ok") -> None:
    request.session["flash"] = [kind, msg]


def page(request: Request, template: str, ctx: dict, user: dict | None = None, status: int = 200) -> HTMLResponse:
    fl = request.session.pop("flash", None)
    counts = {}
    if user:
        counts = {"leads": db.val("SELECT COUNT(*) FROM leads WHERE status = 'new'") or 0,
                  "bookings": db.val("SELECT COUNT(*) FROM bookings WHERE status = 'requested'") or 0,
                  "chats": db.val(f"SELECT COUNT(*) FROM chats WHERE {CHAT_NEEDS_REPLY}") or 0}
    r = templates.TemplateResponse(request, f"admin/{template}", {
        "user": user, "csrf": auth.csrf_token(request), "flash": fl, "counts": counts, "nav": request.url.path,
        "offers": listings.OFFERS, "cats": listings.CATEGORIES, "statuses": listings.STATUSES, "email_on": mailer.configured(),
        **ctx}, status_code=status)
    r.headers["X-Robots-Tag"] = "noindex, nofollow"
    r.headers["Cache-Control"] = "no-store"
    return r


def back(url: str) -> RedirectResponse:
    return RedirectResponse(url, status_code=303)


async def form_of(request: Request):
    f = await request.form(max_files=40, max_fields=400)
    auth.check_csrf(request, f.get("csrf"))
    return f


def s(f, k, n=500) -> str:
    v = f.get(k)
    return v.strip()[:n] if isinstance(v, str) else ""


def i(f, k):
    v = re.sub(r"[^\d-]", "", s(f, k, 40))
    try:
        return int(v) if v not in ("", "-") else None
    except ValueError:
        return None


def fl(f, k):
    try:
        v = s(f, k, 40).replace(",", "")
        return float(v) if v else None
    except ValueError:
        return None


def b(f, k) -> int:
    return 1 if f.get(k) in ("1", "on", "true") else 0


# ---------- sign in (one password: ADMIN_PASSWORD in .env) ----------
@router.get("/login")
async def login_form(request: Request):
    if auth.current_user(request):
        return back("/admin")
    return page(request, "login.html", {"next": request.query_params.get("next", "/admin"), "locked": auth.admin_problem()})


@router.post("/login")
async def login(request: Request):
    f = await request.form()
    nxt = s(f, "next", 200)
    nxt = nxt if nxt.startswith("/admin") and not nxt.startswith("//") else "/admin"
    if (locked := auth.admin_problem()):
        return page(request, "login.html", {"next": nxt, "locked": locked}, status=503)
    if too_many("login", request, 8, 15 * 60):
        return page(request, "login.html", {"next": nxt, "error": "Too many attempts. Wait 15 minutes and try again."}, status=429)
    if not auth.check_admin_password(s(f, "password", 200)):
        print(f"[admin] wrong password from {client_ip(request)}", flush=True)
        return page(request, "login.html", {"next": nxt, "error": "That password is wrong."}, status=401)
    auth.login(request)
    return back(nxt)


@router.post("/logout")
async def logout(request: Request):
    await form_of(request)
    request.session.clear()
    return back("/admin/login")


# ---------- dashboard ----------
@router.get("")
@router.get("/")
async def dashboard(request: Request):
    u = user_or_login(request)
    today = date.today().isoformat()
    stats = {
        "listings": db.val("SELECT COUNT(*) FROM listings WHERE status IN ('published','under_offer')"),
        "drafts": db.val("SELECT COUNT(*) FROM listings WHERE status = 'draft'"),
        "samples": db.val("SELECT COUNT(*) FROM listings WHERE is_sample = 1"),
        "new_leads": db.val("SELECT COUNT(*) FROM leads WHERE status = 'new'"),
        "leads_30": db.val("SELECT COUNT(*) FROM leads WHERE created_at >= ?", db.ago(days=30)),
        "upcoming": db.val("SELECT COUNT(*) FROM bookings WHERE day >= ? AND status IN ('requested','confirmed')", today),
        "chats_7": db.val("SELECT COUNT(*) FROM chats WHERE created_at >= ?", db.ago(days=7)),
        "chats_waiting": db.val(f"SELECT COUNT(*) FROM chats WHERE {CHAT_NEEDS_REPLY}"),
        "alerts": db.val("SELECT COUNT(*) FROM saved_searches WHERE confirmed = 1 AND active = 1"),
    }
    leads = db.q("SELECT * FROM leads ORDER BY id DESC LIMIT 8")
    upcoming = db.q("""SELECT b.*, l.title, l.slug FROM bookings b JOIN listings l ON l.id = b.listing_id
                       WHERE b.day >= ? AND b.status IN ('requested','confirmed') ORDER BY b.day, b.time LIMIT 8""", today)
    return page(request, "dashboard.html", {"stats": stats, "leads": leads, "upcoming": upcoming}, u)


# ---------- listings ----------
LISTING_FIELDS_TEXT = {"title": 140, "property_type": 80, "summary": 300, "description": 8000, "features": 3000,
                       "state": 40, "area": 80, "address": 200, "title_document": 120, "completion": 40,
                       "units_label": 30, "video_url": 400, "tour_url": 400}
LISTING_FIELDS_INT = ["bedrooms", "bedrooms_max", "bathrooms", "size_m2", "units", "floors", "parking", "price_ngn",
                      "deposit_pct", "plan_months", "sort"]


@router.get("/listings")
async def listing_list(request: Request):
    u = user_or_login(request)
    st = request.query_params.get("status", "")
    rows = db.q("SELECT * FROM listings" + (" WHERE status = ?" if st in listings.STATUSES else "") +
                " ORDER BY (status = 'draft') DESC, updated_at DESC", *([st] if st in listings.STATUSES else []))
    covers = listings.covers_for([r["id"] for r in rows])
    on_home = {p["id"] for p in listings.featured()}
    for r in rows:
        r["cover"] = covers.get(r["id"])
        r["on_home"] = r["id"] in on_home
        r["price_text"] = listings.price_label(r)["text"]
        r["loc"] = listings.location(r)
    return page(request, "listings.html", {"rows": rows, "st": st}, u)


def _blank_listing() -> dict:
    return {"id": None, "title": "", "status": "draft", "offer": "sale", "category": "residential", "state": "Lagos",
            "price_on_request": 1, "show_address": 0, "featured": 0, "size_from": 0, "price_from": 0, "price_period": "",
            **{k: "" for k in LISTING_FIELDS_TEXT if k not in ("title", "state")}, **{k: None for k in LISTING_FIELDS_INT},
            "lat": None, "lng": None, "is_sample": 0}


@router.get("/listings/new")
async def listing_new(request: Request):
    u = user_or_login(request)
    return page(request, "listing_form.html", {"l": _blank_listing(), "photos": [], "plans": []}, u)


def _listing_data(f) -> tuple[dict, str | None]:
    d = {k: s(f, k, n) for k, n in LISTING_FIELDS_TEXT.items()}
    for k in LISTING_FIELDS_INT:
        d[k] = i(f, k)
    d["lat"], d["lng"] = fl(f, "lat"), fl(f, "lng")
    d["status"] = s(f, "status") if s(f, "status") in listings.STATUSES else "draft"
    d["offer"] = s(f, "offer") if s(f, "offer") in listings.OFFERS else "sale"
    d["category"] = s(f, "category") if s(f, "category") in listings.CATEGORIES else "residential"
    d["price_period"] = s(f, "price_period") if s(f, "price_period") in listings.PERIODS else ""
    for k in ("price_on_request", "price_from", "show_address", "featured", "size_from"):
        d[k] = b(f, k)
    if d["sort"] is None:
        d["sort"] = 0
    if not d["price_ngn"]:
        d["price_on_request"] = 1
    for k in ("video_url", "tour_url"):
        if d[k] and not d[k].startswith("https://"):
            return d, "Video and 3D tour links must start with https://"
    if len(d["title"]) < 3:
        return d, "Give the listing a title."
    if d["status"] != "draft" and not d["area"]:
        return d, "Add the area (e.g. Ikoyi) before publishing."
    return d, None


@router.post("/listings/new")
async def listing_create(request: Request, background: BackgroundTasks):
    u = user_or_login(request)
    f = await form_of(request)
    d, err = _listing_data(f)
    if err:
        return page(request, "listing_form.html", {"l": {**_blank_listing(), **d}, "photos": [], "plans": [], "error": err}, u, 400)
    d.update({"slug": listings.unique_slug(d["title"]), "created_at": db.now(), "updated_at": db.now(),
              "published_at": db.now() if d["status"] != "draft" else None})
    lid = db.insert("listings", d)
    if d["status"] in listings.SEARCH_STATUSES:
        background.add_task(alerts.notify_new_listing, lid)
    flash(request, "Listing created. Now add photos below." if d["status"] == "draft" else "Listing published. Add photos below.")
    return back(f"/admin/listings/{lid}#photos")


@router.get("/listings/{lid}")
async def listing_edit(request: Request, lid: int):
    u = user_or_login(request)
    l = db.one("SELECT * FROM listings WHERE id = ?", lid)
    if not l:
        raise HTTPException(404)
    return page(request, "listing_form.html", {"l": l, "photos": listings.images_for("listing", lid, "photo"),
                                               "plans": listings.images_for("listing", lid, "floorplan")}, u)


@router.post("/listings/{lid}")
async def listing_save(request: Request, lid: int, background: BackgroundTasks):
    u = user_or_login(request)
    old = db.one("SELECT * FROM listings WHERE id = ?", lid)
    if not old:
        raise HTTPException(404)
    f = await form_of(request)
    d, err = _listing_data(f)
    if err:
        return page(request, "listing_form.html", {"l": {**old, **d}, "photos": listings.images_for("listing", lid, "photo"),
                                                   "plans": listings.images_for("listing", lid, "floorplan"), "error": err}, u, 400)
    if d["title"] != old["title"] and old["status"] == "draft":
        d["slug"] = listings.unique_slug(d["title"], lid)
    d["updated_at"] = db.now()
    if d["status"] != "draft" and not old["published_at"]:
        d["published_at"] = db.now()
    if s(f, "keep_sample") != "1":
        d["is_sample"] = 0
    db.update("listings", lid, d)
    if d["status"] in listings.SEARCH_STATUSES and old["status"] not in listings.SEARCH_STATUSES:
        background.add_task(alerts.notify_new_listing, lid)
        flash(request, "Saved and published. Anyone with a matching email alert is being notified.")
    else:
        flash(request, "Saved.")
    return back(f"/admin/listings/{lid}")


@router.post("/listings/{lid}/delete")
async def listing_delete(request: Request, lid: int):
    user_or_login(request)
    await form_of(request)
    if db.val("SELECT COUNT(*) FROM bookings WHERE listing_id = ? AND status IN ('requested','confirmed') AND day >= ?",
              lid, date.today().isoformat()):
        flash(request, "This listing has upcoming inspections. Cancel them first, or mark the listing Sold/Let instead.", "err")
        return back(f"/admin/listings/{lid}")
    for im in db.q("SELECT path FROM images WHERE owner = 'listing' AND owner_id = ?", lid):
        media.delete_files(im["path"])
    media.delete_folder(f"listings/{lid}")
    db.run("DELETE FROM images WHERE owner = 'listing' AND owner_id = ?", lid)
    db.run("UPDATE leads SET listing_id = NULL WHERE listing_id = ?", lid)
    db.run("DELETE FROM bookings WHERE listing_id = ?", lid)
    db.run("DELETE FROM listings WHERE id = ?", lid)
    flash(request, "Listing deleted.")
    return back("/admin/listings")


# ---------- images (listings, projects) ----------
OWNERS = {"listing": ("listings", "/admin/listings/{id}#photos"), "project": ("projects", "/admin/projects/{id}#photos")}


@router.post("/images/{owner}/{oid}")
async def image_upload(request: Request, owner: str, oid: int):
    user_or_login(request)
    if owner not in OWNERS or not db.one(f"SELECT id FROM {OWNERS[owner][0]} WHERE id = ?", oid):
        raise HTTPException(404)
    f = await form_of(request)
    kind = "floorplan" if s(f, "kind") == "floorplan" and owner == "listing" else "photo"
    files = [x for x in f.getlist("files") if getattr(x, "filename", "")][:30]
    start = (db.val("SELECT MAX(sort) FROM images WHERE owner = ? AND owner_id = ? AND kind = ?", owner, oid, kind) or 0) + 1
    done, problems = 0, []
    for n, up in enumerate(files):
        try:
            data = await up.read()
            info = media.save_image(data, f"{OWNERS[owner][0]}/{oid}")
            alt = re.sub(r"[_-]+", " ", up.filename.rsplit(".", 1)[0]).strip()[:120] if kind == "floorplan" else ""
            db.insert("images", {"owner": owner, "owner_id": oid, "kind": kind, "path": info["path"], "width": info["width"],
                                 "height": info["height"], "alt": alt, "sort": start + n, "created_at": db.now()})
            done += 1
        except media.BadImage as e:
            problems.append(f"{up.filename}: {e}")
    if owner == "listing":
        db.run("UPDATE listings SET updated_at = ? WHERE id = ?", db.now(), oid)
    msg = f"Uploaded {done} {'floor plan' if kind == 'floorplan' else 'photo'}{'s' if done != 1 else ''}."
    if problems:
        msg += " Skipped: " + "; ".join(problems)
    flash(request, msg, "err" if problems and not done else "ok")
    return back(OWNERS[owner][1].format(id=oid))


@router.post("/image/{iid}")
async def image_edit(request: Request, iid: int):
    user_or_login(request)
    f = await form_of(request)
    im = db.one("SELECT * FROM images WHERE id = ?", iid)
    if not im or im["owner"] not in OWNERS:
        raise HTTPException(404)
    action = s(f, "action")
    if action == "delete":
        media.delete_files(im["path"])
        db.run("DELETE FROM images WHERE id = ?", iid)
        flash(request, "Photo removed.")
    elif action in ("up", "down", "first"):
        sib = db.q("SELECT id, sort FROM images WHERE owner = ? AND owner_id = ? AND kind = ? ORDER BY sort, id",
                   im["owner"], im["owner_id"], im["kind"])
        ids = [x["id"] for x in sib]
        k = ids.index(iid)
        ids.pop(k)
        ids.insert(0 if action == "first" else max(0, k - 1) if action == "up" else min(len(ids), k + 1), iid)
        for n, x in enumerate(ids):
            db.run("UPDATE images SET sort = ? WHERE id = ?", n, x)
    else:
        db.run("UPDATE images SET alt = ? WHERE id = ?", s(f, "alt", 160), iid)
        flash(request, "Caption saved.")
    return back(OWNERS[im["owner"]][1].format(id=im["owner_id"]))


# ---------- leads ----------
LEAD_STATUSES = {"new": "New", "contacted": "Contacted", "qualified": "Qualified", "closed": "Closed"}
SOURCES = {"enquiry": "Enquiry form", "chat": "AI chat", "booking": "Inspection booking", "alert": "Alert"}


@router.get("/leads")
async def lead_list(request: Request):
    u = user_or_login(request)
    st, src = request.query_params.get("status", ""), request.query_params.get("source", "")
    w, a = [], []
    if st in LEAD_STATUSES:
        w.append("status = ?"); a.append(st)
    if src in SOURCES:
        w.append("source = ?"); a.append(src)
    rows = db.q("SELECT * FROM leads" + (" WHERE " + " AND ".join(w) if w else "") + " ORDER BY id DESC LIMIT 500", *a)
    return page(request, "leads.html", {"rows": rows, "st": st, "src": src, "lead_statuses": LEAD_STATUSES, "sources": SOURCES}, u)


@router.get("/leads.csv")
async def lead_csv(request: Request):
    user_or_login(request)
    out = io.StringIO()
    w = csv.writer(out)
    cols = ["id", "created_at", "source", "status", "name", "email", "phone", "interest", "budget", "property", "message", "notes"]
    w.writerow(cols)
    for r in db.q("SELECT * FROM leads ORDER BY id DESC"):
        w.writerow([("'" + str(r[c])) if str(r[c] or "").startswith(("=", "+", "-", "@")) else r[c] for c in cols])
    return Response("﻿" + out.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="bd-leads-{date.today()}.csv"', "Cache-Control": "no-store"})


@router.get("/leads/{lid}")
async def lead_view(request: Request, lid: int):
    u = user_or_login(request)
    lead = db.one("SELECT * FROM leads WHERE id = ?", lid)
    if not lead:
        raise HTTPException(404)
    chat = chats.by_id(lead["chat_id"], with_msgs=True) if lead["chat_id"] else None
    listing = db.one("SELECT id, title, slug FROM listings WHERE id = ?", lead["listing_id"]) if lead["listing_id"] else None
    booking = db.one("SELECT * FROM bookings WHERE lead_id = ?", lid)
    return page(request, "lead.html", {"lead": lead, "chat": chat, "listing": listing, "booking": booking,
                                       "lead_statuses": LEAD_STATUSES, "sources": SOURCES}, u)


@router.post("/leads/{lid}")
async def lead_save(request: Request, lid: int):
    user_or_login(request)
    f = await form_of(request)
    st = s(f, "status")
    db.update("leads", lid, {"status": st if st in LEAD_STATUSES else "new", "notes": s(f, "notes", 5000)})
    flash(request, "Lead updated.")
    return back(f"/admin/leads/{lid}")


# ---------- bookings ----------
BOOKING_STATUSES = {"requested": "Requested", "confirmed": "Confirmed", "cancelled": "Cancelled", "done": "Done"}


@router.get("/bookings")
async def booking_list(request: Request):
    u = user_or_login(request)
    show = request.query_params.get("show", "upcoming")
    today = date.today().isoformat()
    where = "b.day >= ?" if show == "upcoming" else "b.day < ?"
    rows = db.q(f"""SELECT b.*, l.title, l.slug, l.area, l.state FROM bookings b JOIN listings l ON l.id = b.listing_id
                    WHERE {where} ORDER BY b.day {'ASC' if show == 'upcoming' else 'DESC'}, b.time LIMIT 300""", today)
    for r in rows:
        r["when"] = bookings.pretty(r["day"], r["time"])
    return page(request, "bookings.html", {"rows": rows, "show": show, "modes": bookings.MODES, "bstatuses": BOOKING_STATUSES}, u)


@router.post("/bookings/{bid}")
async def booking_status(request: Request, bid: int):
    user_or_login(request)
    f = await form_of(request)
    bk = db.one("SELECT * FROM bookings WHERE id = ?", bid)
    st = s(f, "status")
    if not bk or st not in BOOKING_STATUSES:
        raise HTTPException(404)
    db.update("bookings", bid, {"status": st})
    msg = f"Booking marked {BOOKING_STATUSES[st].lower()}."
    if st in ("confirmed", "cancelled") and bk["status"] != st and b(f, "notify"):
        l = db.one("SELECT * FROM listings WHERE id = ?", bk["listing_id"])
        sent = await bookings.notify_status({**bk, "status": st}, l)
        msg += " The client has been emailed." if sent else " (Email not sent: check the email settings.)"
    if bk["lead_id"] and st in ("confirmed", "done"):
        db.run("UPDATE leads SET status = 'contacted' WHERE id = ? AND status = 'new'", bk["lead_id"])
    flash(request, msg)
    return back(s(f, "back", 200) if s(f, "back", 200).startswith("/admin") else "/admin/bookings")


# ---------- chats: an inbox of visitors; read and reply live ----------
CHAT_TABS = {"waiting": f"WHERE {CHAT_NEEDS_REPLY}", "owner": "WHERE c.mode != 'ai'", "ai": "WHERE c.mode = 'ai'",
             "leads": "WHERE c.lead_id IS NOT NULL"}


def _inbox(only: str = "", search: str = "", limit: int = 200) -> list[dict]:
    w, a = CHAT_TABS.get(only, ""), []
    if search:
        w += (" AND " if w else "WHERE ") + "(c.visitor_name ILIKE ? OR c.visitor_contact ILIKE ? OR lm.content ILIKE ?)"
        a += ["%" + search.replace("%", "") + "%"] * 3
    rows = db.q(f"""SELECT c.*, ({CHAT_NEEDS_REPLY}) AS needs_reply, lm.content AS last_msg, lm.role AS last_role
                    FROM chats c
                    LEFT JOIN LATERAL (SELECT content, role FROM chat_messages m WHERE m.chat_id = c.id AND m.role != 'note'
                                       ORDER BY m.id DESC LIMIT 1) lm ON true
                    {w} ORDER BY needs_reply DESC, c.updated_at DESC LIMIT ?""", *a, limit)
    for r in rows:
        r["online"] = chats.visitor_online(r)
        r["who"] = chats.who(r)
        r["initials"] = "".join(x[0] for x in (r["visitor_name"] or "").split()[:2]).upper() or "?"
    return rows


@router.get("/chats")
async def chat_list(request: Request):
    u = user_or_login(request)
    only, search = request.query_params.get("only", ""), request.query_params.get("q", "").strip()[:80]
    return page(request, "chats.html", {"rows": _inbox(only, search), "only": only, "search": search,
                                        "modes": chats.MODES}, u)


def _chat_view(c: dict) -> dict:
    lead = db.one("SELECT id, name, email, phone FROM leads WHERE id = ?", c["lead_id"]) if c["lead_id"] else None
    return {"c": c, "lead": lead, "modes": chats.MODES, "online": chats.visitor_online(c), "who": chats.who(c),
            "email": chats.contact_email(c, lead), "phone": chats.contact_phone(c, lead)}


@router.get("/chats/{cid}")
async def chat_view(request: Request, cid: int):
    u = user_or_login(request)
    c = chats.by_id(cid, with_msgs=True)
    if not c:
        raise HTTPException(404)
    chats.mark_seen_by_team(cid)
    return page(request, "chat.html", {**_chat_view(c), "rows": _inbox(limit=60)}, u)


@router.get("/chats/{cid}/poll")
async def chat_poll(request: Request, cid: int, since: int = 0):
    """The open conversation page checks for new visitor messages every few seconds."""
    if not auth.current_user(request):
        raise HTTPException(401)
    c = chats.by_id(cid)
    if not c:
        raise HTTPException(404)
    chats.mark_seen_by_team(cid)
    new = chats.messages(cid, since=max(0, since)) if since < c["n"] else []
    return {"messages": [{"id": m["id"], "role": m["role"], "content": m["content"], "at": m["at"]} for m in new],
            "n": c["n"], "mode": c["mode"], "online": chats.visitor_online(c)}


@router.post("/chats/{cid}/reply")
async def chat_reply(request: Request, cid: int):
    user_or_login(request)
    f = await form_of(request)
    c = chats.by_id(cid)
    if not c:
        raise HTTPException(404)
    msg = s(f, "message", 4000)
    if msg:
        chats.append(cid, {"role": "agent", "content": msg}, mode="human", admin_seen=True)
        lead = db.one("SELECT * FROM leads WHERE id = ?", c["lead_id"]) if c["lead_id"] else None
        to = chats.contact_email(c, lead)
        if b(f, "email_copy") and to:
            link = f"{mailer.site_url()}/"
            name = (lead or {}).get("name") or c["visitor_name"] or "there"
            text = f"Hello {name},\n\n{msg}\n\nReply on our website chat ({link}) or simply reply to this email.\n\nBD Ventures"
            ok = await mailer.safe_send(to, "A reply from BD Ventures", text,
                                        mailer.layout("A reply from BD Ventures", mailer.para(msg) + mailer.button(link, "CONTINUE THE CHAT")))
            flash(request, "Reply sent and emailed to the visitor." if ok else "Reply sent in the chat. (The email copy failed: check the email settings.)")
    if request.headers.get("accept", "").startswith("application/json"):
        return {"ok": True}
    return back(f"/admin/chats/{cid}#reply")


@router.post("/chats/{cid}/mode")
async def chat_mode(request: Request, cid: int):
    user_or_login(request)
    f = await form_of(request)
    mode = s(f, "mode")
    c = chats.by_id(cid)
    if mode == "ai" and c and c["mode"] != "ai":
        chats.append(cid, {"role": "note", "content": "BD Ventures handed this chat back to BD Assistant. "
                                                      "Tap “Chat with a human” to talk to a person again."}, mode="ai")
        flash(request, "Handed back to BD Assistant.")
    return back(f"/admin/chats/{cid}#reply")


@router.post("/chats/{cid}/delete")
async def chat_delete(request: Request, cid: int):
    user_or_login(request)
    await form_of(request)
    with db.tx():
        db.run("UPDATE leads SET chat_id = NULL WHERE chat_id = ?", cid)
        db.run("DELETE FROM chats WHERE id = ?", cid)
    flash(request, "Conversation deleted.")
    return back("/admin/chats")


# ---------- testimonials ----------
@router.get("/testimonials")
async def testimonial_list(request: Request):
    u = user_or_login(request)
    rows = db.q("SELECT * FROM testimonials ORDER BY sort, id DESC")
    for r in rows:
        r["photo_url"] = listings.img_url(r["photo"], 480) if r["photo"] else ""
    edit = None
    if request.query_params.get("edit", "").isdigit():
        edit = next((r for r in rows if r["id"] == int(request.query_params["edit"])), None)
    return page(request, "testimonials.html", {"rows": rows, "t": edit}, u)


@router.post("/testimonials")
async def testimonial_save(request: Request):
    user_or_login(request)
    f = await form_of(request)
    tid = i(f, "id")
    if s(f, "action") == "delete" and tid:
        t = db.one("SELECT photo FROM testimonials WHERE id = ?", tid)
        if t and t["photo"]:
            media.delete_files(t["photo"])
        db.run("DELETE FROM testimonials WHERE id = ?", tid)
        flash(request, "Testimonial deleted.")
        return back("/admin/testimonials")
    rating = i(f, "rating")
    d = {"name": s(f, "name", 100), "detail": s(f, "detail", 120), "quote": s(f, "quote", 1200),
         "rating": rating if rating in (1, 2, 3, 4, 5) else None, "published": b(f, "published"), "sort": i(f, "sort") or 0}
    if len(d["name"]) < 2 or len(d["quote"]) < 10:
        flash(request, "Add the client's name and their words.", "err")
        return back("/admin/testimonials" + (f"?edit={tid}" if tid else ""))
    up = f.get("photo")
    if getattr(up, "filename", ""):
        try:
            d["photo"] = media.save_image(await up.read(), "testimonials")["path"]
        except media.BadImage as e:
            flash(request, str(e), "err")
            return back("/admin/testimonials")
    if tid:
        db.update("testimonials", tid, d)
    else:
        db.insert("testimonials", {**d, "created_at": db.now()})
    flash(request, "Testimonial saved." + ("" if d["published"] else " It's hidden until you tick Show on website."))
    return back("/admin/testimonials")


# ---------- projects ----------
@router.get("/projects")
async def project_list(request: Request):
    u = user_or_login(request)
    rows = db.q("SELECT * FROM projects ORDER BY sort, id DESC")
    for r in rows:
        ims = listings.images_for("project", r["id"])
        r["cover"] = ims[0] if ims else None
        r["n"] = len(ims)
    return page(request, "projects.html", {"rows": rows}, u)


@router.get("/projects/{pid}")
async def project_edit(request: Request, pid: int):
    u = user_or_login(request)
    p = {"id": None, "title": "", "location": "", "year": "", "summary": "", "published": 1, "sort": 0} if pid == 0 else \
        db.one("SELECT * FROM projects WHERE id = ?", pid)
    if not p:
        raise HTTPException(404)
    return page(request, "project_form.html", {"p": p, "photos": listings.images_for("project", pid) if pid else []}, u)


@router.post("/projects/{pid}")
async def project_save(request: Request, pid: int):
    user_or_login(request)
    f = await form_of(request)
    if s(f, "action") == "delete" and pid:
        for im in db.q("SELECT path FROM images WHERE owner = 'project' AND owner_id = ?", pid):
            media.delete_files(im["path"])
        media.delete_folder(f"projects/{pid}")
        db.run("DELETE FROM images WHERE owner = 'project' AND owner_id = ?", pid)
        db.run("DELETE FROM projects WHERE id = ?", pid)
        flash(request, "Project deleted.")
        return back("/admin/projects")
    d = {"title": s(f, "title", 140), "location": s(f, "location", 120), "year": s(f, "year", 20),
         "summary": s(f, "summary", 600), "published": b(f, "published"), "sort": i(f, "sort") or 0}
    if len(d["title"]) < 2:
        flash(request, "Give the project a name.", "err")
        return back(f"/admin/projects/{pid}")
    if pid:
        db.update("projects", pid, d)
    else:
        pid = db.insert("projects", {**d, "created_at": db.now()})
    flash(request, "Project saved. Add photos below." if not db.val("SELECT COUNT(*) FROM images WHERE owner='project' AND owner_id=?", pid) else "Project saved.")
    return back(f"/admin/projects/{pid}")


# ---------- alerts ----------
@router.get("/alerts")
async def alert_list(request: Request):
    u = user_or_login(request)
    rows = db.q("""SELECT s.*, (SELECT COUNT(*) FROM alerts_sent a WHERE a.search_id = s.id) AS sent
                   FROM saved_searches s ORDER BY s.active DESC, s.id DESC LIMIT 500""")
    return page(request, "alerts.html", {"rows": rows}, u)


@router.post("/alerts/{sid}/delete")
async def alert_delete(request: Request, sid: int):
    user_or_login(request)
    await form_of(request)
    db.run("DELETE FROM alerts_sent WHERE search_id = ?", sid)
    db.run("DELETE FROM saved_searches WHERE id = ?", sid)
    flash(request, "Alert deleted.")
    return back("/admin/alerts")


# ---------- settings ----------
@router.get("/settings")
async def settings(request: Request):
    u = user_or_login(request, admin_only=True)
    from . import fx
    return page(request, "settings.html", {"insp": bookings.config(), "days": bookings.DAYS, "day_names": bookings.DAY_NAMES,
                                           "fxm": db.get_setting("fx_manual") or {}, "rates": await fx.rates()}, u)


@router.post("/settings")
async def settings_save(request: Request):
    user_or_login(request, admin_only=True)
    f = await form_of(request)
    if s(f, "section") == "fx":
        usd, gbp = fl(f, "usd"), fl(f, "gbp")
        enabled = b(f, "enabled")
        if enabled and not (usd and gbp and usd > 0 and gbp > 0):
            flash(request, "Enter both rates (naira per dollar and per pound).", "err")
            return back("/admin/settings")
        db.set_setting("fx_manual", {"enabled": enabled, "usd": usd, "gbp": gbp, "updated": date.today().isoformat()})
        db.run("DELETE FROM settings WHERE key = 'fx_cache'")
        flash(request, "Currency settings saved.")
    else:
        days = {}
        for d in bookings.DAYS:
            times = sorted({t for t in re.findall(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", s(f, f"day_{d}", 200))})
            days[d] = [f"{int(h):02d}:{m}" for h, m in sorted((int(h), m) for h, m in times)]
        closed = sorted(set(re.findall(r"\d{4}-\d{2}-\d{2}", s(f, "closed", 4000))))
        db.set_setting("inspections", {"days": days, "closed": closed,
                                       "horizon_days": min(max(i(f, "horizon_days") or 21, 3), 90),
                                       "min_notice_hours": min(max(i(f, "min_notice_hours") or 18, 0), 168),
                                       "duration_min": min(max(i(f, "duration_min") or 45, 15), 240)})
        flash(request, "Inspection times saved.")
    return back("/admin/settings")
