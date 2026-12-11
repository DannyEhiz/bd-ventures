"""Saved searches: visitors subscribe to a search and get an email when a matching listing is published.

Double opt-in: nothing is sent until the visitor clicks the confirmation link. Every alert email
carries a one-click unsubscribe link (also as a List-Unsubscribe header-friendly URL).
"""
from __future__ import annotations

import json
import secrets

from . import db, listings, mailer

MAX_PER_EMAIL = 10


def subscribe(email: str, filters: dict) -> dict:
    existing = db.one("SELECT * FROM saved_searches WHERE email = ? AND filters = ? AND active = 1",
                      email, listings.to_json(filters))
    if existing:
        return existing
    if (db.val("SELECT COUNT(*) FROM saved_searches WHERE email = ? AND active = 1", email) or 0) >= MAX_PER_EMAIL:
        raise ValueError("You already have the maximum number of alerts. Unsubscribe from one first.")
    row = {"email": email, "filters": listings.to_json(filters), "label": listings.filters_label(filters),
           "token": secrets.token_urlsafe(24), "confirmed": 0, "active": 1, "created_at": db.now()}
    row["id"] = db.insert("saved_searches", row)
    return row


async def send_confirmation(s: dict) -> bool:
    link = f"{mailer.site_url()}/alerts/confirm/{s['token']}"
    body = (mailer.para("Please confirm you'd like an email when BD Ventures lists a property matching:")
            + mailer.table([("Search", s["label"])]) + mailer.button(link, "CONFIRM MY ALERT")
            + mailer.para("If you didn't ask for this, ignore this email and nothing more will be sent."))
    text = f"Confirm your BD Ventures property alert for: {s['label']}\n\n{link}\n\nIf you didn't ask for this, ignore this email."
    return await mailer.safe_send(s["email"], "Confirm your property alert", text, mailer.layout("Confirm your property alert", body))


def is_confirmed(token: str) -> bool:
    return bool(db.val("SELECT confirmed FROM saved_searches WHERE token = ? AND active = 1", token))


def confirm(token: str) -> dict | None:
    s = db.one("SELECT * FROM saved_searches WHERE token = ? AND active = 1", token)
    if s and not s["confirmed"]:
        db.run("UPDATE saved_searches SET confirmed = 1 WHERE id = ?", s["id"])
        s["confirmed"] = 1
    return s


def unsubscribe(token: str) -> dict | None:
    s = db.one("SELECT * FROM saved_searches WHERE token = ? AND active = 1", token)
    if s:
        db.run("UPDATE saved_searches SET active = 0 WHERE id = ?", s["id"])
    return s


async def notify_new_listing(listing_id: int) -> int:
    """Email every confirmed subscriber whose search matches this listing (once per listing)."""
    l = db.one("SELECT * FROM listings WHERE id = ?", listing_id)
    if not l or l["status"] not in listings.SEARCH_STATUSES or not mailer.configured():
        return 0
    cover = listings.covers_for([l["id"]]).get(l["id"])
    url = f"{mailer.site_url()}/properties/{l['slug']}"
    price = listings.price_label(l)["text"]
    sent = 0
    for s in db.q("SELECT * FROM saved_searches WHERE confirmed = 1 AND active = 1"):
        try:
            f = json.loads(s["filters"])
        except ValueError:
            continue
        if not listings.matches(l, f):
            continue
        # claim it first: if another save is already sending this alert, skip
        if not db.val("INSERT INTO alerts_sent (search_id, listing_id, sent_at) VALUES (?, ?, ?) "
                      "ON CONFLICT DO NOTHING RETURNING search_id", s["id"], l["id"], db.now()):
            continue
        unsub = f"{mailer.site_url()}/alerts/unsubscribe/{s['token']}"
        img = ""
        if cover:
            src = cover["url"] if cover["url"].startswith("http") else mailer.site_url() + cover["url"]
            img = f'<p style="margin:0 0 16px"><img src="{src}" width="544" style="width:100%;max-width:544px;height:auto;display:block" alt=""></p>'
        body = (img + mailer.table([("Property", l["title"]), ("Location", listings.location(l)), ("Price", price)])
                + mailer.para(l["summary"]) + mailer.button(url, "VIEW THE PROPERTY"))
        footer = (f'You asked for alerts for: {s["label"]}. <a href="{unsub}" style="color:#8a8f99">Unsubscribe</a> · '
                  "BD Ventures Ltd, Lekki, Lagos")
        text = f"New listing matching your search ({s['label']}):\n\n{l['title']}\n{listings.location(l)}\n{price}\n\n{url}\n\nUnsubscribe: {unsub}"
        ok = await mailer.safe_send(s["email"], f"New listing: {l['title']}", text,
                                    mailer.layout("A new property matches your search", body, footer))
        if ok:
            db.run("UPDATE saved_searches SET last_sent_at = ? WHERE id = ?", db.now(), s["id"])
            sent += 1
        else:
            db.run("DELETE FROM alerts_sent WHERE search_id = ? AND listing_id = ?", s["id"], l["id"])   # try again next time
    return sent
