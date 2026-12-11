"""Chat conversations, stored in the database so they survive page loads and return visits.

Visitors don't sign in. Their browser keeps a random conversation id (localStorage, 90 days from their
last message, renewed with every message); whoever holds that id can read and continue the conversation.

When the chat opens, the visitor chooses who to talk to:
  BD Assistant   the AI answers straight away                         mode "ai"
  the owner      a person from BD Ventures replies from the admin     mode "waiting" until the owner replies,
                                                                       then "human"
They can switch either way at any time. The AI answers only in mode "ai".

Every message is its own row in chat_messages, so the visitor, the AI and the owner can write at the same
moment without overwriting each other. Roles:
  user       the visitor
  assistant  BD Assistant (the AI)
  agent      the owner / BD Ventures team, writing in the admin panel
  note       a system line (e.g. "you're now chatting with the owner")
Browsers ask for "messages after id N", so the latest message id is the conversation's cursor ("n").
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

from . import db, mailer, notify

SID_RE = re.compile(r"[a-f0-9]{24,64}")
EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]{2,}")
SHOW_LAST = 500          # most messages sent to a browser at once
MODES = {"ai": "BD Assistant", "waiting": "Waiting for you", "human": "Chatting with you"}
NEEDS_REPLY = "mode != 'ai' AND visitor_at IS NOT NULL AND (admin_seen_at IS NULL OR visitor_at > admin_seen_at)"
ONLINE_SECONDS = 40
NOTIFY_EVERY = timedelta(minutes=15)
PUSH_EVERY = timedelta(seconds=60)      # phone notifications for new messages in one chat, at most this often
HOURS = "Mon–Fri 9:00–18:00, Sat 10:00–14:00"
OWNER_NOTE = ("You're now chatting with a human at BD Ventures. A member of our team will reply right here, usually within office "
              f"hours ({HOURS}). You can close this window: the conversation is saved and will be here when you come back.")
AI_NOTE = "You're now chatting with BD Assistant. Tap “Chat with a human” at any time to talk to a person."
NO_AI_NOTE = ("BD Assistant is offline right now, so your message has gone to the BD Ventures team. "
              f"A member of our team will reply here within office hours ({HOURS}).")


def _ts(s: str | None) -> datetime | None:
    try:
        return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc) if s else None
    except ValueError:
        return None


def messages(cid: int, since: int = 0, last: int | None = SHOW_LAST) -> list[dict]:
    """Messages with id > since, oldest first (at most the newest `last`)."""
    if last:
        rows = db.q("SELECT id, role, content, at FROM chat_messages WHERE chat_id = ? AND id > ? ORDER BY id DESC LIMIT ?",
                    cid, since, last)
        rows.reverse()
        return rows
    return db.q("SELECT id, role, content, at FROM chat_messages WHERE chat_id = ? AND id > ? ORDER BY id", cid, since)


def _load(c: dict | None, with_msgs: bool) -> dict | None:
    if not c:
        return None
    if with_msgs:
        c["msgs"] = messages(c["id"])
        c["n"] = c["msgs"][-1]["id"] if c["msgs"] else 0
    else:
        c["n"] = db.val("SELECT COALESCE(MAX(id), 0) FROM chat_messages WHERE chat_id = ?", c["id"])
    return c


def get(sid: str, with_msgs: bool = False) -> dict | None:
    if not SID_RE.fullmatch(sid or ""):
        return None
    return _load(db.one("SELECT * FROM chats WHERE sid = ?", sid), with_msgs)


def by_id(cid: int, with_msgs: bool = False) -> dict | None:
    return _load(db.one("SELECT * FROM chats WHERE id = ?", cid), with_msgs)


def create(sid: str, page: str = "", mode: str = "ai") -> dict:
    now = db.now()
    db.run("INSERT INTO chats (sid, created_at, updated_at, page, mode) VALUES (?, ?, ?, ?, ?) ON CONFLICT (sid) DO NOTHING",
           sid, now, now, page[:200], mode if mode in MODES else "ai")
    return get(sid)


def append(cid: int, *msgs: dict, mode: str | None = None, admin_seen: bool = False) -> dict:
    """Add messages and update the conversation in one step. Returns the conversation (with "n", no messages)."""
    now = db.now()
    users = sum(1 for m in msgs if m["role"] == "user")
    sets, args = ["updated_at = ?"], [now]
    if users:
        sets += ["visitor_at = ?", "turns = turns + ?"]; args += [now, users]
    if mode in MODES:
        sets.append("mode = ?"); args.append(mode)
    if admin_seen:
        sets.append("admin_seen_at = ?"); args.append(now)
    with db.tx():
        for m in msgs:
            db.run("INSERT INTO chat_messages (chat_id, role, content, at) VALUES (?, ?, ?, ?)",
                   cid, m["role"], m["content"], now)
        db.run(f"UPDATE chats SET {', '.join(sets)} WHERE id = ?", *args, cid)
    return by_id(cid)


def set_mode(cid: int, mode: str) -> None:
    db.run("UPDATE chats SET mode = ? WHERE id = ?", mode, cid)


def set_visitor(cid: int, name: str, contact: str) -> None:
    db.run("UPDATE chats SET visitor_name = ?, visitor_contact = ? WHERE id = ?", name, contact, cid)


def contact_email(c: dict, lead: dict | None = None) -> str:
    if lead and lead.get("email"):
        return lead["email"]
    v = (c.get("visitor_contact") or "").strip()
    return v if EMAIL_RE.fullmatch(v) else ""


def contact_phone(c: dict, lead: dict | None = None) -> str:
    if lead and lead.get("phone"):
        return lead["phone"]
    v = (c.get("visitor_contact") or "").strip()
    return v if not EMAIL_RE.fullmatch(v) and len(re.sub(r"\D", "", v)) >= 7 else ""


def mark_seen_by_visitor(c: dict) -> None:
    last = _ts(c.get("seen_at"))
    if not last or datetime.now(timezone.utc) - last > timedelta(seconds=15):
        db.run("UPDATE chats SET seen_at = ? WHERE id = ?", db.now(), c["id"])


def mark_seen_by_team(cid: int) -> None:
    db.run("UPDATE chats SET admin_seen_at = ? WHERE id = ?", db.now(), cid)


def visitor_online(c: dict) -> bool:
    last = _ts(c.get("seen_at"))
    return bool(last and datetime.now(timezone.utc) - last < timedelta(seconds=ONLINE_SECONDS))


def for_visitor(msgs: list[dict]) -> list[dict]:
    return [{"role": m["role"], "content": m["content"], "at": m.get("at", "")} for m in msgs]


def for_ai(msgs: list[dict]) -> list[dict]:
    out = []
    for m in msgs:
        if m["role"] in ("user", "assistant"):
            out.append({"role": m["role"], "content": m["content"]})
        elif m["role"] == "agent":
            out.append({"role": "assistant", "content": "[BD Ventures team] " + m["content"]})
    return out


def transcript(msgs: list[dict], last: int = 20) -> str:
    who = {"user": "Visitor", "assistant": "BD Assistant", "agent": "BD Ventures", "note": "Note"}
    return "\n".join(f"{who.get(m['role'], m['role'])}: {m['content']}" for m in msgs[-last:])


def who(c: dict) -> str:
    return c.get("visitor_name") or f"Visitor #{c['id']}"


async def notify_team(cid: int, reason: str, force: bool = False) -> bool:
    """Email the owner that a chat needs a person. Throttled to one email per conversation every 15 minutes."""
    c = by_id(cid)
    if not c or not mailer.configured():
        return False
    last = _ts(c.get("notified_at"))
    if not force and last and datetime.now(timezone.utc) - last < NOTIFY_EVERY:
        return False
    db.run("UPDATE chats SET notified_at = ? WHERE id = ?", db.now(), cid)
    link = f"{mailer.site_url()}/admin/chats/{cid}"
    tr = transcript(messages(cid, last=20))
    name = who(c) + (f" ({c['visitor_contact']})" if c.get("visitor_contact") else "")
    text = f"{reason}\n\nFrom: {name}\nReply here: {link}\n\nConversation so far:\n{tr}"
    body = mailer.para(f"{reason}\nFrom: {name}") + mailer.button(link, "REPLY IN THE CHAT") + \
        '<p style="margin:18px 0 6px;color:#777">Conversation so far</p>' + mailer.para(tr[-6000:])
    return await mailer.safe_send(mailer.owner(), f"Website chat: {reason} ({who(c)})", text,
                                  mailer.layout("A visitor is waiting in the chat", body))


async def push_team(cid: int, kind: str, text: str = "") -> bool:
    """Phone notification (ntfy) for the owner.
    kind: "start"   a visitor chose to chat with a human        urgent
          "handoff" BD Assistant passed a visitor to a human   urgent
          "message" a new message in a human chat              urgent until someone replies, then high;
                                                               at most one a minute per chat
          "ai"      someone started chatting with BD Assistant quiet, once per chat
    """
    if not notify.configured():
        return False
    c = by_id(cid)
    if not c:
        return False
    if kind == "message":
        last = _ts(c.get("pushed_at"))
        if last and datetime.now(timezone.utc) - last < PUSH_EVERY:
            return False
        db.run("UPDATE chats SET pushed_at = ? WHERE id = ?", db.now(), cid)
    name = who(c)
    snippet = (text or "").strip().replace("\n", " ")
    snippet = snippet[:220] + ("…" if len(snippet) > 220 else "")
    title, prio, tags = {
        "start": (f"{name} wants to chat with a human", 5, ["raising_hand"]),
        "handoff": (f"BD Assistant passed {name} to you", 5, ["raising_hand"]),
        "message": (f"New message from {name}", 5 if c["mode"] == "waiting" else 4, ["speech_balloon"]),
        "ai": ("New chat with BD Assistant", 2, ["robot"]),
    }.get(kind, (f"Chat: {name}", 3, []))
    body = snippet or ("Waiting for a reply in the website chat." if kind != "ai" else "A visitor is chatting with the AI.")
    link = f"{mailer.site_url()}/admin/chats/{cid}"
    return await notify.push(title, body, priority=prio, tags=tags, click=link,
                             actions=[{"action": "view", "label": "Reply", "url": link, "clear": True}])
