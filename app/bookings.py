"""Inspection bookings: available slots, calendar invites and the emails around a booking."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from . import db, mailer
from .listings import location

LAGOS = timezone(timedelta(hours=1))
DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
DAY_NAMES = {"mon": "Monday", "tue": "Tuesday", "wed": "Wednesday", "thu": "Thursday", "fri": "Friday", "sat": "Saturday", "sun": "Sunday"}
DEFAULT = {
    "days": {d: ["10:00", "11:30", "13:00", "14:30", "16:00"] for d in DAYS[:5]} | {"sat": ["10:00", "11:30", "13:00"], "sun": []},
    "closed": [],
    "horizon_days": 21,
    "min_notice_hours": 18,
    "duration_min": 45,
}
MODES = {"in_person": "In person", "video": "Live video tour"}


def config() -> dict:
    c = db.get_setting("inspections") or {}
    out = {**DEFAULT, **c}
    out["days"] = {**DEFAULT["days"], **(c.get("days") or {})}
    return out


def availability(listing_id: int) -> list[dict]:
    c = config()
    now = datetime.now(LAGOS)
    earliest = now + timedelta(hours=int(c["min_notice_hours"]))
    taken = {(r["day"], r["time"]) for r in db.q(
        "SELECT day, time FROM bookings WHERE listing_id = ? AND status IN ('requested','confirmed') AND day >= ?",
        listing_id, now.date().isoformat())}
    closed = set(c.get("closed") or [])
    out = []
    for i in range(int(c["horizon_days"]) + 1):
        d = now.date() + timedelta(days=i)
        if d.isoformat() in closed:
            continue
        times = c["days"].get(DAYS[d.weekday()]) or []
        slots = []
        for t in times:
            hh, mm = map(int, t.split(":"))
            start = datetime(d.year, d.month, d.day, hh, mm, tzinfo=LAGOS)
            if start < earliest:
                continue
            slots.append({"time": t, "free": (d.isoformat(), t) not in taken})
        if slots:
            out.append({"date": d.isoformat(), "dow": d.strftime("%a"), "day": d.day, "month": d.strftime("%b"),
                        "label": f"{d.strftime('%A')} {d.day} {d.strftime('%B')}", "slots": slots})
    return out


def slot_ok(listing_id: int, day: str, time: str) -> bool:
    for d in availability(listing_id):
        if d["date"] == day:
            return any(s["time"] == time and s["free"] for s in d["slots"])
    return False


def pretty(day: str, time: str) -> str:
    d = date.fromisoformat(day)
    hh, mm = map(int, time.split(":"))
    t = f"{(hh - 1) % 12 + 1}:{mm:02d} {'am' if hh < 12 else 'pm'}"
    return f"{d.strftime('%A')} {d.day} {d.strftime('%B %Y')} at {t}"


def ics(booking: dict, listing: dict) -> bytes:
    hh, mm = map(int, booking["time"].split(":"))
    d = date.fromisoformat(booking["day"])
    start = datetime(d.year, d.month, d.day, hh, mm, tzinfo=LAGOS).astimezone(timezone.utc)
    end = start + timedelta(minutes=int(config()["duration_min"]))
    fmt = "%Y%m%dT%H%M%SZ"
    where = "Live video tour (link sent by your advisor)" if booking["mode"] == "video" else \
        (listing.get("address") if listing.get("show_address") and listing.get("address") else location(listing))

    def esc(s):
        return str(s).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")
    lines = [
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//BD Ventures//Inspections//EN", "METHOD:PUBLISH", "BEGIN:VEVENT",
        f"UID:booking-{booking['id']}@bdventures", f"DTSTAMP:{datetime.now(timezone.utc).strftime(fmt)}",
        f"DTSTART:{start.strftime(fmt)}", f"DTEND:{end.strftime(fmt)}",
        f"SUMMARY:{esc('Property inspection: ' + listing['title'])}",
        f"LOCATION:{esc(where)}",
        f"DESCRIPTION:{esc('BD Ventures inspection. Questions? Call +234 808 313 2836.')}",
        "END:VEVENT", "END:VCALENDAR",
    ]
    return ("\r\n".join(lines) + "\r\n").encode()


async def notify_new(booking: dict, listing: dict, lead_id: int) -> None:
    when = pretty(booking["day"], booking["time"])
    lead = {"id": lead_id, "name": booking["name"], "email": booking["email"], "phone": booking["phone"],
            "property": listing["title"], "message": booking["message"]}
    await mailer.lead_to_owner(lead, "Inspection request", [("When", when), ("Type", MODES[booking["mode"]]),
                               ("Property", f"{listing['title']} ({location(listing)})")])
    body = (mailer.para(f"Hello {booking['name'].split(' ')[0]},")
            + mailer.para(f"Thank you for booking an inspection of {listing['title']}. "
                          "An advisor will confirm your appointment shortly, usually within a few working hours.")
            + mailer.table([("Property", listing["title"]), ("Location", location(listing)), ("Requested time", when),
                            ("Type", MODES[booking["mode"]])])
            + mailer.button(f"{mailer.site_url()}/properties/{listing['slug']}", "VIEW THE PROPERTY")
            + mailer.para("Need to change the time? Just reply to this email or call +234 808 313 2836."))
    text = (f"Hello {booking['name']},\n\nThank you for booking an inspection of {listing['title']} ({location(listing)}).\n"
            f"Requested time: {when}\nType: {MODES[booking['mode']]}\n\nAn advisor will confirm your appointment shortly.\n"
            "Need to change the time? Reply to this email or call +234 808 313 2836.")
    await mailer.safe_send(booking["email"], f"Inspection request received: {listing['title']}", text,
                           mailer.layout("Your inspection request", body), reply_to=("BD Ventures", mailer.owner()),
                           attachments=[("inspection.ics", ics(booking, listing), "text/calendar")])


async def notify_status(booking: dict, listing: dict) -> bool:
    when = pretty(booking["day"], booking["time"])
    if booking["status"] == "confirmed":
        title = "Your inspection is confirmed"
        lead = (f"Your inspection of {listing['title']} is confirmed for {when}."
                + (" Your advisor will send the video link before the call." if booking["mode"] == "video" else
                   " Your advisor will meet you there and share the exact location beforehand."))
        att = [("inspection.ics", ics(booking, listing), "text/calendar")]
    elif booking["status"] == "cancelled":
        title = "Your inspection has been cancelled"
        lead = (f"Unfortunately we've had to cancel the inspection of {listing['title']} on {when}. "
                "Please book another time on the property page, or reply to this email and we'll find one with you.")
        att = None
    else:
        return False
    body = mailer.para(f"Hello {booking['name'].split(' ')[0]},") + mailer.para(lead) + \
        mailer.button(f"{mailer.site_url()}/properties/{listing['slug']}", "VIEW THE PROPERTY")
    return await mailer.safe_send(booking["email"], f"{title}: {listing['title']}", f"Hello {booking['name']},\n\n{lead}",
                                  mailer.layout(title, body), reply_to=("BD Ventures", mailer.owner()), attachments=att)
