"""Outgoing email over SMTP: enquiries and leads to the owner (EMAIL), and confirmations to visitors."""
from __future__ import annotations

import asyncio
import sys
import os
import re
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr, make_msgid
from html import escape

BRAND = "BD Ventures"


def _dry_run() -> bool:
    return os.environ.get("MAIL_DRY_RUN", "").lower() == "true"


def configured() -> bool:
    if not os.environ.get("EMAIL"):
        return False
    if _dry_run():
        return True
    return all(os.environ.get(k) for k in ("SMTP_HOST", "SMTP_USER", "SMTP_PASS"))


def owner() -> str:
    return os.environ.get("EMAIL", "")


def site_url() -> str:
    return (os.environ.get("SITE_URL") or f"http://localhost:{os.environ.get('PORT') or 4200}").rstrip("/")


def _one_line(s) -> str:
    return re.sub(r"[\r\n]+", " ", str(s or "")).strip()


def layout(title: str, body_html: str, footer: str = "") -> str:
    return f"""<!doctype html><html><body style="margin:0;background:#f4f2ee;font-family:Arial,Helvetica,sans-serif;color:#1b1d22">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f4f2ee;padding:24px 12px"><tr><td align="center">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:600px;background:#ffffff;border:1px solid #e6e1d8">
<tr><td style="background:#0b0d12;padding:18px 28px;color:#e7d3b1;font-family:Georgia,'Times New Roman',serif;font-size:20px;letter-spacing:4px">BD VENTURES</td></tr>
<tr><td style="padding:28px 28px 8px"><h1 style="margin:0 0 16px;font-size:20px;line-height:1.3;color:#0b0d12">{escape(title)}</h1>{body_html}</td></tr>
<tr><td style="padding:18px 28px 26px;color:#8a8f99;font-size:12px;line-height:1.6;border-top:1px solid #eee">{footer or "BD Ventures Ltd · H 153, Road 3, Ikota Shopping Complex, VGC, Lekki, Lagos · +234 808 313 2836"}</td></tr>
</table></td></tr></table></body></html>"""


def table(rows: list[tuple[str, str]]) -> str:
    cells = "".join(f'<tr><td style="color:#777;padding:6px 18px 6px 0;vertical-align:top;white-space:nowrap">{escape(k)}</td>'
                    f'<td style="padding:6px 0"><strong>{escape(str(v))}</strong></td></tr>' for k, v in rows)
    return f'<table role="presentation" cellpadding="0" cellspacing="0" style="border-collapse:collapse;font-size:15px">{cells}</table>'


def button(href: str, label: str) -> str:
    return (f'<p style="margin:22px 0"><a href="{escape(href)}" style="display:inline-block;background:#e7d3b1;color:#0b0d12;'
            f'text-decoration:none;font-weight:bold;padding:12px 20px;letter-spacing:1px">{escape(label)}</a></p>')


def para(text: str) -> str:
    return f'<p style="font-size:15px;line-height:1.6;margin:0 0 14px;white-space:pre-wrap">{escape(text)}</p>'


def _build(to: str, subject: str, text: str, html: str, reply_to: tuple[str, str] | None, attachments) -> EmailMessage:
    sender = os.environ.get("SMTP_FROM") or os.environ.get("SMTP_USER") or owner()
    msg = EmailMessage()
    msg["From"] = formataddr((f"{BRAND} website", sender))
    msg["To"] = to
    msg["Message-ID"] = make_msgid(domain=sender.split("@")[-1] if "@" in sender else None)
    if reply_to and reply_to[1]:
        msg["Reply-To"] = formataddr((_one_line(reply_to[0]).replace('"', ""), reply_to[1]))
    msg["Subject"] = _one_line(subject)[:150]
    msg.set_content(text)
    msg.add_alternative(html, subtype="html")
    for name, data, mime in attachments or []:
        maintype, subtype = mime.split("/", 1)
        msg.add_attachment(data, maintype=maintype, subtype=subtype, filename=name)
    return msg


def _smtp_send(msg: EmailMessage) -> None:
    host = os.environ["SMTP_HOST"]
    port = int(os.environ.get("SMTP_PORT") or 465)
    user, password = os.environ["SMTP_USER"], os.environ["SMTP_PASS"]
    if host.endswith("gmail.com"):
        password = password.replace(" ", "")   # Google shows app passwords in groups of four
    ctx = ssl.create_default_context()
    if port == 465:
        with smtplib.SMTP_SSL(host, port, context=ctx, timeout=20) as s:
            s.login(user, password)
            s.send_message(msg)
    else:
        with smtplib.SMTP(host, port, timeout=20) as s:
            s.starttls(context=ctx)
            s.login(user, password)
            s.send_message(msg)


async def send(to: str, subject: str, text: str, html: str, reply_to: tuple[str, str] | None = None,
               attachments: list | None = None) -> None:
    if not configured():
        raise RuntimeError("Email is not configured")
    msg = _build(to, subject, text, html, reply_to, attachments)
    if _dry_run():
        out = f"[mail dry run] to={to!r} subject={msg['Subject']!r}\n{text[:400]}"
        enc = getattr(sys.stdout, "encoding", None) or "utf-8"
        print(out.encode(enc, "replace").decode(enc), flush=True)   # Windows consoles can't print ₦
        return
    await asyncio.to_thread(_smtp_send, msg)


async def safe_send(*args, **kwargs) -> bool:
    """Send, but never let an email failure break the visitor's request. Returns True if sent."""
    try:
        await send(*args, **kwargs)
        return True
    except Exception as e:
        print("[mail] not sent:", e, flush=True)
        return False


# ---------- messages ----------
async def lead_to_owner(lead: dict, heading: str, extra_rows: list[tuple[str, str]] | None = None,
                        transcript: str = "", attachments: list | None = None) -> bool:
    rows = [("Name", lead.get("name") or "—"), ("Email", lead.get("email") or "—"), ("Phone", lead.get("phone") or "—")]
    for k in ("interest", "budget", "property"):
        if lead.get(k):
            rows.append((k.capitalize() if k != "interest" else "Interested in", lead[k]))
    rows += extra_rows or []
    text = "\n".join(f"{k}: {v}" for k, v in rows)
    text += f"\n\nMessage:\n{lead.get('message') or '—'}"
    body = table(rows) + '<p style="margin:18px 0 6px;color:#777">Message</p>' + para(lead.get("message") or "—")
    if transcript:
        text += f"\n\nChat transcript:\n{transcript}"
        body += '<p style="margin:18px 0 6px;color:#777">Chat transcript</p>' + para(transcript[:6000])
    link = f"{site_url()}/admin/leads/{lead['id']}" if lead.get("id") else ""
    if link:
        text += f"\n\nOpen in the admin panel: {link}"
        body += button(link, "OPEN IN ADMIN")
    body += para(f"Reply to this email to answer {lead.get('name') or 'them'} directly." if lead.get("email") else "")
    subject = f"{heading} — {lead.get('name') or 'website visitor'}"
    return await safe_send(owner(), subject, text, layout(heading, body),
                           reply_to=(lead.get("name") or "", lead.get("email") or ""), attachments=attachments)


async def send_enquiry(e: dict) -> None:
    """Kept for the enquiry form: raises if the email could not be sent."""
    rows = [("Name", e["name"]), ("Email", e["email"]), ("Phone", e["phone"] or "—"),
            ("Interested in", e["interest"]), ("Budget", e["budget"]), ("Property", e["property"] or "—")]
    text = "\n".join(f"{k}: {v}" for k, v in rows) + f"\n\nMessage:\n{e['message'] or '—'}"
    body = table(rows) + '<p style="margin:18px 0 6px;color:#777">Message</p>' + para(e["message"] or "—")
    if e.get("lead_id"):
        link = f"{site_url()}/admin/leads/{e['lead_id']}"
        text += f"\n\nOpen in the admin panel: {link}"
        body += button(link, "OPEN IN ADMIN")
    await send(owner(), f"New enquiry: {e['interest']} — {e['name']}", text,
               layout("New website enquiry", body), reply_to=(e["name"], e["email"]))
