"""Photo uploads: every image is checked, turned upright, stripped of metadata (including GPS)
and saved as WebP in three widths so phones download small files and big screens get sharp ones."""
from __future__ import annotations

import io
import secrets
import shutil

from PIL import Image, ImageOps

from . import db
from .listings import IMG_WIDTHS

MAX_BYTES = 20 * 1024 * 1024
MAX_PIXELS = 60_000_000
Image.MAX_IMAGE_PIXELS = MAX_PIXELS


class BadImage(ValueError):
    pass


def save_image(data: bytes, folder: str) -> dict:
    """Store one upload under uploads/<folder>/ and return {path, width, height}."""
    if len(data) > MAX_BYTES:
        raise BadImage("Images must be under 20 MB.")
    try:
        im = Image.open(io.BytesIO(data))
        im.verify()
        im = Image.open(io.BytesIO(data))
        im = ImageOps.exif_transpose(im)
    except Exception:
        raise BadImage("That file isn't an image we can read (use JPG, PNG or WebP).")
    if im.mode not in ("RGB", "RGBA"):
        im = im.convert("RGBA" if "A" in im.getbands() else "RGB")
    target = db.UPLOADS / folder
    target.mkdir(parents=True, exist_ok=True)
    name = secrets.token_hex(6)
    for w in IMG_WIDTHS:
        copy = im.copy()
        if copy.width > w:
            copy = copy.resize((w, round(copy.height * w / copy.width)), Image.LANCZOS)
        copy.save(target / f"{name}-{w}.webp", "WEBP", quality=82, method=6)   # no exif= -> metadata dropped
    return {"path": f"{folder}/{name}", "width": im.width, "height": im.height}


def delete_files(path: str) -> None:
    if path.startswith("/"):
        return
    for w in IMG_WIDTHS:
        f = db.UPLOADS / f"{path}-{w}.webp"
        if f.is_file() and f.resolve().is_relative_to(db.UPLOADS.resolve()):
            f.unlink()


def delete_folder(folder: str) -> None:
    d = (db.UPLOADS / folder).resolve()
    if d.is_dir() and d.is_relative_to(db.UPLOADS.resolve()) and d != db.UPLOADS.resolve():
        shutil.rmtree(d, ignore_errors=True)
