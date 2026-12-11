"""JSON API used by the website: chat, enquiries, inspection bookings and saved-search alerts.

Every enquiry, booking and chat lead is stored in the database first, then emailed, so nothing is lost
if email is down or not set up yet. The team sees all of it in the admin panel.
"""
from __future__ import annotations

import re

from fastapi import APIRouter, BackgroundTasks, Request
from fastapi.responses import JSONResponse

from . import alerts, bookings, chats, db, listings, mailer, notify
from .assistant import api_key, chat
from .web import read_json, text, too_fast, too_many

router = APIRouter(prefix="/api")

INTERESTS = ["Buying a home", "Off-plan investment", "Commercial space", "Renting a home", "Selling a property",
             "Property management", "Something else"]
BUDGETS = ["Prefer to discuss", "Up to ₦100M", "₦100M – ₦300M", "₦300M – ₦750M", "₦750M – ₦2B", "₦2B+"]
EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]{2,}")


def err(msg: str, status: int = 400, **extra) -> JSONResponse:
    return JSONResponse({"error": msg, **extra}, status_code=status)


@router.get("/config")
async def config():
    return {"chat": bool(api_key()), "email": mailer.configured()}


# ---------- chat: the visitor chooses BD Assistant (AI) or the owner ----------
def _new_lead(c: dict, name: str, phone: str, email: str, message: str, **extra) -> dict:
    lead = {"created_at": db.now(), "source": "chat", "name": name, "email": email, "phone": phone,
            "message": message, "chat_id": c["id"], **extra}
    lead["id"] = db.insert("leads", lead)
    db.update("chats", c["id"], {"lead_id": lead["id"]})
    return lead


@router.post("/chat")
async def chat_route(request: Request, background: BackgroundTasks):
    if (blocked := too_many("chat", request, 30, 10 * 60)):
        return blocked
    body, bad = await read_json(request)
    if bad:
        return bad
    sid, page = text(body.get("sid"), 64), text(body.get("page"), 200)
    message = text(body.get("message"), 2000)
    if not chats.SID_RE.fullmatch(sid):
        return err("Please refresh the page and try again.")
    if not message:
        return err("Please type a message.")
    c = chats.get(sid) or chats.create(sid, page)
    c = chats.append(c["id"], {"role": "user", "content": message})
    chats.mark_seen_by_visitor(c)
    if c["mode"] == "ai" and c["turns"] == 1 and api_key():
        background.add_task(chats.push_team, c["id"], "ai", message)

    if c["mode"] != "ai" or not api_key():
        # The visitor is talking to the owner (or the AI is off): store it and let the owner know.
        if c["mode"] == "ai":
            c = chats.append(c["id"], {"role": "note", "content": chats.NO_AI_NOTE}, mode="waiting")
        background.add_task(chats.notify_team, c["id"], "New message from " + chats.who(c))
        background.add_task(chats.push_team, c["id"], "message", message)
        return {"reply": None, "mode": c["mode"], "n": c["n"]}

    ctx: dict = {}

    async def on_lead(args: dict) -> dict:
        name = text(args.get("name"), 100)
        phone = text(args.get("phone"), 40)
        email = text(args.get("email"), 200)
        if len(name) < 2 or not (phone or EMAIL_RE.fullmatch(email)):
            return {"ok": False, "error": "Need the visitor's name and a phone number or valid email first."}
        if ctx.get("lead_id") or c.get("lead_id"):
            return {"ok": True, "note": "Already passed to the team in this conversation."}
        prop = text(args.get("property"), 120)
        l = db.one("SELECT id FROM listings WHERE lower(title) = lower(?)", prop) if prop else None
        lead = _new_lead(c, name, phone, email if EMAIL_RE.fullmatch(email) else "", text(args.get("summary"), 1000),
                         interest=args.get("interest") if args.get("interest") in INTERESTS else "",
                         property=prop, listing_id=l["id"] if l else None)
        ctx["lead_id"] = lead["id"]
        if not c.get("visitor_name"):
            chats.set_visitor(c["id"], name, phone or lead["email"])
        tr = chats.transcript(chats.messages(c["id"], last=30))

        async def email_it():
            if await mailer.lead_to_owner(lead, "New lead from BD Assistant", transcript=tr):
                db.update("leads", lead["id"], {"emailed": 1})
        background.add_task(email_it)
        background.add_task(notify.event, "ai_lead", name=name, summary=lead["message"], lead_id=lead["id"])
        return {"ok": True}

    async def on_team(args: dict) -> dict:
        if c["mode"] == "ai":
            chats.set_mode(c["id"], "waiting")
            background.add_task(chats.notify_team, c["id"], "A visitor asked to talk to a person: " + text(args.get("summary"), 200), True)
            background.add_task(chats.push_team, c["id"], "handoff", text(args.get("summary"), 200))
        return {"ok": True, "note": "A person from BD Ventures has been notified and will reply in this chat. From now on the visitor's "
                                    "messages go to that person, not to you."}

    try:
        out = await chat(chats.for_ai(chats.messages(c["id"], last=60)), on_lead=on_lead, on_team=on_team)
    except Exception as e:
        status = getattr(e, "status", None)
        print("[chat]", status or "", e, flush=True)
        code = 400 if status == 400 else 429 if status == 429 else 502
        return err("The assistant is busy right now. Please try again in a minute." if code == 429
                   else "Please type a question." if code == 400
                   else "The assistant is unavailable right now. You can chat with a human instead.", code)
    c = chats.append(c["id"], {"role": "assistant", "content": out["reply"]})
    return {"reply": out["reply"], "sources": out["sources"], "mode": c["mode"], "n": c["n"]}


@router.get("/chat/{sid}")
async def chat_poll(request: Request, sid: str, since: int = 0):
    """The visitor's browser checks for new messages (the owner's replies) every few seconds while the chat is open."""
    if (blocked := too_many("chat-poll", request, 400, 10 * 60)):
        return blocked
    c = chats.get(sid)
    if not c:
        return err("Conversation not found.", 404, n=0)
    chats.mark_seen_by_visitor(c)
    new = chats.messages(c["id"], since=max(0, since)) if since < c["n"] else []
    return {"messages": chats.for_visitor(new), "n": c["n"], "mode": c["mode"], "name": c["visitor_name"]}


@router.post("/chat/{sid}/owner")
async def chat_owner(request: Request, sid: str, background: BackgroundTasks):
    """The visitor chose to chat with the owner (from the start, or switching from BD Assistant)."""
    if (blocked := too_many("chat-owner", request, 10, 60 * 60)):
        return blocked
    body, bad = await read_json(request)
    if bad:
        return bad
    if not chats.SID_RE.fullmatch(sid):
        return err("Please refresh the page and try again.")
    name, contact = text(body.get("name"), 80), text(body.get("contact"), 120)
    c = chats.get(sid)
    if name and len(name) < 2 or not name and not (c and c["visitor_name"]):
        return err("Please enter your name, so we know who we're talking to.", field="name")
    if contact and not (EMAIL_RE.fullmatch(contact) or len(re.sub(r"\D", "", contact)) >= 7):
        return err("Please enter a phone number or an email address (or leave it empty).", field="contact")
    started = not c or c["mode"] == "ai"
    if not c:
        c = chats.create(sid, text(body.get("page"), 200), mode="waiting")
        if not c["n"]:
            c = chats.append(c["id"], {"role": "note", "content": chats.OWNER_NOTE})
    elif c["mode"] == "ai":
        c = chats.append(c["id"], {"role": "note", "content": chats.OWNER_NOTE}, mode="waiting")
    name, contact = name or c["visitor_name"], contact or c["visitor_contact"]
    chats.set_visitor(c["id"], name, contact)
    if started:
        background.add_task(chats.push_team, c["id"], "start", f"{name} is waiting in the website chat.")
    if contact and not c.get("lead_id"):
        is_email = bool(EMAIL_RE.fullmatch(contact))
        _new_lead(c, name, "" if is_email else contact, contact if is_email else "", "Started a chat with a human on the website.")
    c = chats.get(sid)
    return {"mode": c["mode"], "n": c["n"], "name": c["visitor_name"]}


@router.post("/chat/{sid}/ai")
async def chat_ai(request: Request, sid: str, background: BackgroundTasks):
    """The visitor switched (back) to BD Assistant."""
    if (blocked := too_many("chat-ai", request, 20, 60 * 60)):
        return blocked
    if not api_key():
        return err("BD Assistant is offline right now. A member of our team will reply to your messages here.", 503)
    c = chats.get(sid)
    if c and c["mode"] != "ai":
        c = chats.append(c["id"], {"role": "note", "content": chats.AI_NOTE}, mode="ai")
        background.add_task(notify.event, "chat_to_ai", name=chats.who(c), chat_id=c["id"])
    return {"mode": "ai", "n": c["n"] if c else 0}


# ---------- enquiry form ----------
@router.post("/enquiry")
async def enquiry(request: Request, background: BackgroundTasks):
    if (blocked := too_many("enquiry", request, 5, 60 * 60)):
        return blocked
    b, bad = await read_json(request)
    if bad:
        return bad
    if text(b.get("company"), 200):
        return {"ok": True}
    if too_fast(b.get("started")):
        return err("Please take a moment to complete the form, then send it again.")
    e = {
        "name": text(b.get("name"), 100), "email": text(b.get("email"), 200), "phone": text(b.get("phone"), 40),
        "interest": b.get("interest") if b.get("interest") in INTERESTS else "Something else",
        "budget": b.get("budget") if b.get("budget") in BUDGETS else "Prefer to discuss",
        "property": text(b.get("property"), 120), "message": text(b.get("message"), 4000),
    }
    if len(e["name"]) < 2:
        return err("Please enter your name.", field="name")
    if not EMAIL_RE.fullmatch(e["email"]):
        return err("Please enter a valid email address.", field="email")
    l = db.one("SELECT id FROM listings WHERE lower(title) = lower(?)", e["property"]) if e["property"] else None
    lead_id = db.insert("leads", {"created_at": db.now(), "source": "enquiry", **e, "listing_id": l["id"] if l else None})
    background.add_task(notify.event, "enquiry", name=e["name"], interest=e["interest"], budget=e["budget"],
                        property=e["property"], message=e["message"], lead_id=lead_id)
    if mailer.configured():
        try:
            await mailer.send_enquiry({**e, "lead_id": lead_id})
            db.update("leads", lead_id, {"emailed": 1})
        except Exception as ex:
            print("[enquiry] saved but not emailed:", ex, flush=True)
    return {"ok": True}


# ---------- inspection bookings ----------
@router.post("/bookings")
async def book(request: Request, background: BackgroundTasks):
    if (blocked := too_many("booking", request, 6, 60 * 60)):
        return blocked
    b, bad = await read_json(request)
    if bad:
        return bad
    if text(b.get("company"), 200):
        return {"ok": True, "when": ""}
    if too_fast(b.get("started")):
        return err("Please take a moment to complete the form, then send it again.")
    l = listings.get_public(text(b.get("listing"), 120))
    if not l or l["status"] not in ("published", "under_offer"):
        return err("This property can't be booked online right now. Please call us.", 404)
    day, time_ = text(b.get("day"), 10), text(b.get("time"), 5)
    bk = {"listing_id": l["id"], "day": day, "time": time_, "mode": b.get("mode") if b.get("mode") in bookings.MODES else "in_person",
          "name": text(b.get("name"), 100), "email": text(b.get("email"), 200), "phone": text(b.get("phone"), 40),
          "message": text(b.get("message"), 1000)}
    if len(bk["name"]) < 2:
        return err("Please enter your name.", field="name")
    if not EMAIL_RE.fullmatch(bk["email"]):
        return err("Please enter a valid email address.", field="email")
    if len(re.sub(r"\D", "", bk["phone"])) < 7:
        return err("Please add a phone number so the advisor can reach you on the day.", field="phone")
    with db.tx():
        db.lock("booking", l["id"])
        if not bookings.slot_ok(l["id"], day, time_):
            return err("Sorry, that time was just taken or is no longer available. Please pick another.", 409)
        lead_id = db.insert("leads", {"created_at": db.now(), "source": "booking", "name": bk["name"], "email": bk["email"],
                                      "phone": bk["phone"], "interest": "Viewing", "listing_id": l["id"], "property": l["title"],
                                      "message": f"{bookings.MODES[bk['mode']]} inspection on {bookings.pretty(day, time_)}. {bk['message']}".strip()})
        bk.update({"created_at": db.now(), "status": "requested", "lead_id": lead_id})
        bk["id"] = db.insert("bookings", bk)
    background.add_task(bookings.notify_new, bk, l, lead_id)
    background.add_task(notify.event, "booking", name=bk["name"], property=l["title"], when=bookings.pretty(day, time_),
                        mode=bookings.MODES[bk["mode"]], message=bk["message"])
    return {"ok": True, "when": bookings.pretty(day, time_)}


# ---------- saved-search alerts ----------
@router.post("/alerts")
async def create_alert(request: Request, background: BackgroundTasks):
    if (blocked := too_many("alerts", request, 6, 60 * 60)):
        return blocked
    b, bad = await read_json(request)
    if bad:
        return bad
    if text(b.get("company"), 200):
        return {"ok": True, "message": "Check your inbox to confirm."}
    if too_fast(b.get("started")):
        return err("Please take a moment, then try again.")
    email = text(b.get("email"), 200).lower()
    if not EMAIL_RE.fullmatch(email):
        return err("Please enter a valid email address.")
    if not mailer.configured():
        return err("Email alerts aren't switched on yet. Please send an enquiry instead.", 503)
    f = listings.parse_filters(b.get("filters") if isinstance(b.get("filters"), dict) else {})
    try:
        s = alerts.subscribe(email, f)
    except ValueError as e:
        return err(str(e))
    if s["confirmed"]:
        return {"ok": True, "message": f"You already have this alert. We'll email {email} when something new matches."}
    if not await alerts.send_confirmation(s):
        return err("We couldn't send the confirmation email just now. Please try again later.", 502)
    background.add_task(notify.event, "alert_new", label=s["label"])
    return {"ok": True, "message": f"Almost done: we've emailed {email} a link to confirm your alert."}
