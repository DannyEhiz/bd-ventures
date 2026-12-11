"""Phone notifications through ntfy (https://ntfy.sh): free, instant, and can sound like an alarm.

The owner installs the ntfy app (Android or iPhone) and subscribes to the topic in NTFY_TOPIC.
Anyone who knows a topic name on the public ntfy.sh server can read it, so use a long, unguessable
name, or your own ntfy server / an access token (NTFY_TOKEN).

Priorities (how the phone reacts): 5 urgent (long vibration, alarm-like, gets through Do Not Disturb if
allowed in the app), 4 high, 3 normal, 2 quiet (no sound).
"""
from __future__ import annotations

import os
import re

import httpx

# Visitors sometimes type their number or email into a message: keep them out of phone alerts.
_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]{2,}")
_PHONE = re.compile(r"(?:\+?234[\s-]?|\b0)[789][01](?:[\s-]?\d){8}\b")


def redact(t: str) -> str:
    return _PHONE.sub("[phone]", _EMAIL.sub("[email]", t or ""))


def topic() -> str:
    return (os.environ.get("NTFY_TOPIC") or "").strip()


def configured() -> bool:
    return bool(topic())


def describe() -> str:
    if not configured():
        return "OFF (add NTFY_TOPIC to .env)"
    return f"on (ntfy topic \"{topic()}\" on {server()})"


def server() -> str:
    return (os.environ.get("NTFY_SERVER") or "https://ntfy.sh").rstrip("/")


async def push(title: str, message: str, *, priority: int = 3, tags: list[str] | None = None,
               click: str = "", actions: list[dict] | None = None) -> bool:
    """Send one notification. Never raises: a failed notification must not break a chat or a booking."""
    if not configured():
        return False
    title, message = redact(title), redact(message)
    body = {"topic": topic(), "title": title[:120], "message": message[:1000] or title,
            "priority": max(1, min(5, priority)), "tags": tags or []}
    if click.startswith(("http://", "https://")):
        body["click"] = click
    if actions:
        body["actions"] = actions
    headers = {}
    if os.environ.get("NTFY_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["NTFY_TOKEN"].strip()
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            res = await client.post(server() + "/", json=body, headers=headers)
        if res.status_code >= 300:
            print(f"[ntfy] {res.status_code}: {res.text[:200]}", flush=True)
            return False
        return True
    except Exception as e:
        print(f"[ntfy] not sent: {e}", flush=True)
        return False


def _site() -> str:
    from . import mailer
    return mailer.site_url()


def _cut(t: str, n: int = 220) -> str:
    t = " ".join(str(t or "").split())
    return t[:n] + ("…" if len(t) > n else "")


async def event(kind: str, **d) -> bool:
    """A visitor did something on the website: tell the owner's phone.
    Alerts carry names and what was asked, never phone numbers or email addresses."""
    site = _site()
    if kind == "booking":
        title, prio, tags, path = f"Inspection request: {d.get('property', '')}", 5, ["calendar"], "/admin/bookings"
        body = f"{d.get('name', '')} · {d.get('when', '')} · {d.get('mode', '')}" + (f"\n{_cut(d.get('message'), 160)}" if d.get("message") else "") #type:ignore
    elif kind == "enquiry":
        title, prio, tags, path = f"New enquiry from {d.get('name', '')}", 4, ["envelope"], f"/admin/leads/{d.get('lead_id', '')}"
        bits = [d.get("interest"), d.get("budget"), d.get("property")]
        body = " · ".join(b for b in bits if b) + (f"\n{_cut(d.get('message'))}" if d.get("message") else "")#type:ignore
    elif kind == "ai_lead":
        title, prio, tags, path = f"BD Assistant got a lead: {d.get('name', '')}", 4, ["star"], f"/admin/leads/{d.get('lead_id', '')}"
        body = _cut(d.get("summary")) or "A visitor asked to be contacted."#type:ignore
    elif kind == "alert_new":
        title, prio, tags, path = "New property-alert sign-up", 2, ["bell"], "/admin/alerts"
        body = f"Waiting for email confirmation: {d.get('label', '')}"
    elif kind == "alert_confirmed":
        title, prio, tags, path = "Property alert confirmed", 3, ["bell"], "/admin/alerts"
        body = d.get("label", "")
    elif kind == "alert_cancelled":
        title, prio, tags, path = "Property alert cancelled", 2, ["no_bell"], "/admin/alerts"
        body = d.get("label", "")
    elif kind == "chat_to_ai":
        title, prio, tags, path = f"{d.get('name', 'A visitor')} switched back to BD Assistant", 2, ["robot"], f"/admin/chats/{d.get('chat_id', '')}"
        body = "They're chatting with the AI again; you can still reply in the conversation."
    else:
        return False
    link = site + path
    return await push(title, body, priority=prio, tags=tags, click=link,
                      actions=[{"action": "view", "label": "Open", "url": link, "clear": True}])
