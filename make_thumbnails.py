#!/usr/bin/env python3
"""
make_thumbnails.py - run by hand from the root of your site.

  python -m pip install pillow    (ONE time only, if you don't have it)
  python make_thumbnails.py       (every time you want to make a thumbnail)

It makes one thumbnail at a time, and asks you two things:
  1. which photo to use (type its number from the list, or its name)
  2. how big the file should be, in KB (just press Enter for 150)

The thumbnail is the whole photo shrunk to 800 pixels wide, saved as
photos/thumbnails/<name>.jpg. Hidden details such as camera and location
are left out of it.

It never changes your photos, and it asks before replacing a thumbnail.

It doesn't edit photos.json. It prints the "img" value to put there, and then
python add_photos.py rebuilds the gallery pages.
It needs add_photos.py to be in the same folder.
"""

import io
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # stops Python leaving a __pycache__ folder in your site

from add_photos import PHOTOS_DIR, image_files, load_data

try:
    from PIL import Image, ImageOps
except ImportError:
    sys.exit("Pillow isn't installed yet. Run:  python -m pip install pillow")

THUMBNAILS_DIR = PHOTOS_DIR / "thumbnails"
DEFAULT_KB = 150  # the file size you get by pressing Enter
WIDTH = 800       # pixels: your gallery shows photos about 390 wide, doubled for sharp screens
KB = 1024         # bytes in a KB, counted the way Windows does


# ---------- helpers ----------

def thumbnail_path(photo: Path) -> Path:
    return THUMBNAILS_DIR / f"{photo.stem}.jpg"


def ask_photo() -> Path:
    """Lists the photos, ones without a thumbnail first, and asks for one."""
    photos = sorted(image_files(),
                    key=lambda p: (thumbnail_path(p).exists(), p.name.lower()))
    if not photos:
        sys.exit("There are no photos in photos/")

    print("Your photos:")
    for number, photo in enumerate(photos, start=1):
        note = "  (has a thumbnail)" if thumbnail_path(photo).exists() else ""
        print(f"  {number:>2}. {photo.stem}{note}")

    while True:
        answer = input("\nWhich photo do you want a thumbnail for? ").strip().lower()
        if answer.isdecimal() and 1 <= int(answer) <= len(photos):
            return photos[int(answer) - 1]
        for photo in photos:
            if answer in (photo.stem.lower(), photo.name.lower()):
                return photo
        print(f"  Type a number from 1 to {len(photos)}, or a name from the list.")


def ask_size() -> int:
    """Asks for the file size in KB. Pressing Enter gives the default."""
    while True:
        answer = input(f"What size in KB? (press Enter for {DEFAULT_KB}) ").strip().lower()
        if not answer:
            return DEFAULT_KB
        number = answer.removesuffix("kb").strip()
        if number.isdecimal() and int(number) > 0:
            return int(number)
        print("  Type a whole number, such as 120.")


def shrink(path: Path) -> tuple[Image.Image, bytes | None]:
    """Returns the photo at thumbnail width, and its colour profile if it has one."""
    with Image.open(path) as photo:
        colours = photo.info.get("icc_profile")  # kept so the colours stay the same
        photo = ImageOps.exif_transpose(photo)  # turns sideways photos the right way up
        if photo.width > WIDTH:
            height = round(photo.height * WIDTH / photo.width)
            photo = photo.resize((WIDTH, height), Image.Resampling.LANCZOS)
        if photo.mode not in ("RGB", "L"):
            photo, colours = photo.convert("RGB"), None
        photo.info.clear()  # drops the hidden details
    return photo, colours


def compress(photo: Image.Image, colours: bytes | None, target: int) -> bytes:
    """Tries different JPEG qualities and returns the result closest to the
    target size in bytes. Each try halves the range, so it only takes about 7."""
    best = b""
    low, high = 1, 100
    while low <= high:
        quality = (low + high) // 2
        out = io.BytesIO()
        photo.save(out, "JPEG", quality=quality, subsampling=0,
                   progressive=True, optimize=True, icc_profile=colours)
        result = out.getvalue()
        if not best or abs(len(result) - target) < abs(len(best) - target):
            best = result
        if len(result) < target:
            low = quality + 1
        else:
            high = quality - 1
    return best


# ---------- main ----------

def main() -> None:
    photo = ask_photo()
    thumbnail = thumbnail_path(photo)
    if thumbnail.exists():
        answer = input(f"{photo.stem} already has a thumbnail. Replace it? (y/n) ")
        if answer.strip().lower() not in ("y", "yes"):
            sys.exit("Nothing changed.")

    size = ask_size()
    before = photo.stat().st_size
    if before <= size * KB:
        sys.exit(f"{photo.name} is only {before / KB:,.0f} KB already, "
                 "so it doesn't need a thumbnail that size.")

    try:
        small = compress(*shrink(photo), size * KB)
    except OSError:
        sys.exit(f"{photo.name} couldn't be read, so no thumbnail was made.")

    THUMBNAILS_DIR.mkdir(exist_ok=True)
    thumbnail.write_bytes(small)
    after = len(small) / KB
    print(f"\nSaved photos/thumbnails/{thumbnail.name} "
          f"({before / KB:,.0f} KB down to {after:,.0f} KB)")
    if abs(after - size) > size * 0.15:
        print(f"That's as close to {size} KB as this photo gets at {WIDTH} pixels wide.")

    # only needed if photos.json still points at the full-size photo
    if any(entry["img"] == f"photos/{photo.name}" for entry in load_data()["photos"]):
        print("\nTo use it, change this in photos.json, then run  python add_photos.py")
        print(f'  "img": "photos/{photo.name}"  ->  "img": "photos/thumbnails/{thumbnail.name}"')


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        sys.exit("\nStopped. Nothing changed.")
