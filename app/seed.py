"""Sample listings so a fresh install doesn't look empty.

They are marked is_sample = 1: property pages show a "sample listing" note and the admin
dashboard reminds the team to replace them. Seeding runs once, on the first start with an
empty database; delete the samples in the admin panel (or `python manage.py unseed`).
"""
from __future__ import annotations

from . import db, listings

SAMPLES = [
    {"title": "The Ivory Residence", "offer": "sale", "category": "residential", "property_type": "Detached villa",
     "state": "Lagos", "area": "Ikoyi", "bedrooms": 6, "bathrooms": 7, "size_m2": 1150, "floors": 3, "parking": 6,
     "title_document": "Certificate of Occupancy (C of O)", "price_ngn": None, "featured": 1, "sort": 1,
     "summary": "A six-bedroom waterfront villa with a 25-metre reflecting pool, cinema and staff quarters, on one of Ikoyi's quietest streets.",
     "description": "Set behind a planted courtyard, The Ivory Residence is a calm, light-filled family home finished to an exceptional standard.\n\n"
                    "Living spaces open onto the pool terrace through full-height glazing. Upstairs, every bedroom has its own bathroom and dressing area; the principal suite has a private terrace.\n\n"
                    "The house runs on mains power with full solar and inverter backup, and has a borehole with water treatment.",
     "features": "25 m reflecting pool\nHome cinema\nSmart-home lighting and security\nSolar + inverter backup\nBorehole with water treatment\nTwo-room staff quarters\nGated, 24-hour security estate",
     "images": [("/assets/img/villa-pool.webp", "Contemporary white villa with timber soffits and a long reflecting pool"),
                ("/assets/img/interior.webp", "Light-filled living room with timber panelling and an open kitchen")]},
    {"title": "Dusk House", "offer": "sale", "category": "residential", "property_type": "Detached duplex",
     "state": "Lagos", "area": "Lekki Phase 1", "bedrooms": 5, "bathrooms": 6, "size_m2": 620, "floors": 2, "parking": 4,
     "title_document": "Governor's Consent", "price_ngn": 450_000_000, "featured": 1, "sort": 2,
     "summary": "A five-bedroom duplex with a landscaped garden, family lounge and fitted kitchen, minutes from Admiralty Way.",
     "description": "Dusk House pairs warm materials with generous proportions: a double-height entrance, an open-plan kitchen and family room, and a separate formal lounge.\n\n"
                    "All five bedrooms are en suite. The garden is landscaped and lit, with space for outdoor dining.",
     "features": "All rooms en suite\nFitted kitchen with pantry\nFamily lounge + formal lounge\nLandscaped garden\nBoys' quarters\nInverter backup",
     "images": [("/assets/img/dusk-house.webp", "Modern two-storey home glowing at dusk"),
                ("/assets/img/interior.webp", "Living room with timber panelling")]},
    {"title": "Azure Court Villas", "offer": "offplan", "category": "residential", "property_type": "Villa",
     "state": "Lagos", "area": "Banana Island", "bedrooms": 4, "bedrooms_max": 5, "bathrooms": 5, "size_m2": 540, "size_from": 1,
     "units": 8, "units_label": "villas", "price_ngn": 1_200_000_000, "price_from": 1, "deposit_pct": 30, "plan_months": 24,
     "completion": "Q4 2027", "title_document": "Certificate of Occupancy (C of O)", "featured": 1, "sort": 3,
     "summary": "Eight four- and five-bedroom villas with private pools, built by BD Ventures. Completion Q4 2027.",
     "description": "Azure Court is a private enclave of eight villas, each with its own pool, terrace and pergola.\n\n"
                    "Secure your villa with a 30% deposit and spread the balance over 24 months during construction. Site visits and monthly progress updates are included.",
     "features": "Private pool per villa\nRoof terrace with pergola\nCentral power and water plant\nGated enclave, 8 homes only\n24-month payment plan",
     "images": [("/assets/img/white-villa.webp", "White villa with a terrace, pergola and swimming pool"),
                ("/assets/img/terrace-villa.webp", "Villa terrace at dusk")]},
    {"title": "Cedar Terraces", "offer": "offplan", "category": "residential", "property_type": "Terrace",
     "state": "Abuja", "area": "Maitama", "bedrooms": 4, "bathrooms": 4, "size_m2": 380, "size_from": 1,
     "units": 14, "units_label": "homes", "price_ngn": 380_000_000, "price_from": 1, "deposit_pct": 40, "plan_months": 18,
     "completion": "Q2 2027", "title_document": "Certificate of Occupancy (C of O)", "featured": 1, "sort": 4,
     "summary": "Fourteen timber-clad four-bedroom terraces around a shared landscaped garden in Maitama.",
     "description": "Cedar Terraces brings warm timber, deep eaves and a shared garden to the heart of Maitama.\n\n"
                    "Each home has four bedrooms, a family room and a private rear garden. Pay 40% to secure your home and the balance over 18 months.",
     "features": "Shared landscaped garden\nPrivate rear garden\nTwo parking spaces per home\n18-month payment plan",
     "images": [("/assets/img/timber-house.webp", "Contemporary terrace home with timber cladding and a lawn")]},
    {"title": "BD Tower One", "offer": "lease", "category": "commercial", "property_type": "Office space",
     "state": "Lagos", "area": "Victoria Island", "size_m2": 2400, "floors": 12, "parking": 80,
     "price_ngn": 180_000, "price_period": "m2_year", "featured": 1, "sort": 5,
     "summary": "Grade-A office floors from 200 m² with 100% power backup and secure parking, on Victoria Island.",
     "description": "Floors can be leased whole or in suites from 200 m². The building has 100% power backup, central air conditioning, fibre connectivity and a staffed reception.",
     "features": "Suites from 200 m²\n100% power backup\nCentral air conditioning\nFibre connectivity\n80 parking spaces",
     "images": [("/assets/img/towers.webp", "Glass office towers seen from street level")]},
    {"title": "The Atelier Offices", "offer": "lease", "category": "commercial", "property_type": "Office space",
     "state": "Lagos", "area": "Ikoyi", "size_m2": 650, "floors": 1, "parking": 12,
     "price_ngn": None, "featured": 1, "sort": 6,
     "summary": "A bright, fitted 650 m² office floor with glass partitions and polished floors. Ready to move in.",
     "description": "The Atelier is a fully fitted floor: open-plan workspace, four meeting rooms, a kitchen and a reception. Move in with your own furniture, or ask about furnished terms.",
     "features": "Fully fitted\nFour meeting rooms\nKitchen and reception\nBackup power",
     "images": [("/assets/img/office.webp", "Bright open-plan office with glass partitions")]},
]


def seed(force: bool = False) -> int:
    """Insert the samples. Without force, only on a database that has never been seeded and has no listings."""
    if not force and (db.get_setting("seeded") or db.val("SELECT COUNT(*) FROM listings")):
        return 0
    n = 0
    for s in SAMPLES:
        d = {k: v for k, v in s.items() if k != "images"}
        d.setdefault("price_on_request", 0 if d.get("price_ngn") else 1)
        d.update({"slug": listings.unique_slug(d["title"]), "status": "published", "is_sample": 1,
                  "created_at": db.now(), "updated_at": db.now(), "published_at": db.now()})
        lid = db.insert("listings", d)
        for k, (path, alt) in enumerate(s["images"]):
            db.insert("images", {"owner": "listing", "owner_id": lid, "kind": "photo", "path": path, "alt": alt,
                                 "sort": k, "created_at": db.now()})
        n += 1
    db.set_setting("seeded", True)
    return n


def unseed() -> int:
    ids = [r["id"] for r in db.q("SELECT id FROM listings WHERE is_sample = 1")]
    for lid in ids:
        db.run("DELETE FROM images WHERE owner = 'listing' AND owner_id = ?", lid)
        db.run("DELETE FROM bookings WHERE listing_id = ?", lid)
        db.run("UPDATE leads SET listing_id = NULL WHERE listing_id = ?", lid)
        db.run("DELETE FROM listings WHERE id = ?", lid)
    return len(ids)
