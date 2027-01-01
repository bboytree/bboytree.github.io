#!/usr/bin/env python3
"""
photo_catalogue.py - run by hand from the root of your site.

  python -m pip install pillow   (ONE time only: Pillow reads the photo details)
  python photo_catalogue.py      (every time you want a fresh catalogue)

Makes one spreadsheet, photo_catalogue.csv, listing every photo in your gallery.
Entries are in the same order as your gallery (from photos.json), and hidden
ones are skipped. An entry with two photos gets two rows, with its word count
on the first row only, so adding up that column gives the right total.

The spreadsheet is saved in a "scrapbook-notes" folder NEXT TO your site folder,
so it never ends up on your public site. Each run replaces the last one, so
don't type into it. To give an entry a category, add it in photos.json, e.g.
  "caption": "Tigerfly", "category": "animals"

It only reads your site files; it never changes them.
It needs count_words.py to be in the same folder.
"""

import csv
import sys
from datetime import datetime
from pathlib import Path

sys.dont_write_bytecode = True  # stops Python leaving a __pycache__ folder in your site

from count_words import EntryParser, count_words, load_data

try:
    from PIL import Image
except ImportError:
    sys.exit("Pillow isn't installed yet. Run:  python -m pip install pillow")

ROOT = Path(__file__).resolve().parent
OUTPUT_FILE = ROOT.parent / "scrapbook-notes" / "photo_catalogue.csv"

COLUMNS = [
    "Title", "File", "Date taken", "Date on page", "Camera",
    "Width", "Height", "Aspect ratio", "Size (MB)", "Word count", "Category",
]

STANDARD_RATIOS = {
    "1:1": 1 / 1, "5:4": 5 / 4, "4:3": 4 / 3, "7:5": 7 / 5,
    "3:2": 3 / 2, "16:9": 16 / 9, "2:1": 2 / 1,
}
TOLERANCE = 0.01  # within 1% of a standard ratio counts as a match

# the numbers that photo files use to label each hidden detail (EXIF)
EXIF_ORIENTATION = 274
EXIF_MODEL = 272
EXIF_DETAILS = 0x8769
EXIF_DATE_TAKEN = 36867


# ---------- helpers ----------

class CatalogueParser(EntryParser):
    """Does everything the word count one does (title and notes), and also
    collects each photo or video on the page with the date shown under it."""

    def __init__(self) -> None:
        super().__init__()
        self.media = []  # one {"file": ..., "date": ...} per photo or video
        self.date_depth = 0  # how many <span>s deep we are inside the date

    def handle_starttag(self, tag: str, attrs: list) -> None:
        super().handle_starttag(tag, attrs)
        values = dict(attrs)
        if tag in ("img", "video") and values.get("src"):
            self.media.append({"file": values["src"], "date": ""})
        elif tag == "span":
            classes = (values.get("class") or "").split()
            if self.date_depth or "date" in classes:
                self.date_depth += 1

    def handle_endtag(self, tag: str) -> None:
        super().handle_endtag(tag)
        if tag == "span" and self.date_depth:
            self.date_depth -= 1

    def handle_data(self, data: str) -> None:
        super().handle_data(data)
        if self.date_depth and self.media:
            self.media[-1]["date"] += data


def tidy_date(text: str) -> str:
    """Tidies the spacing. The unfilled 'Month YYYY' has no numbers, so it
    comes back blank."""
    text = " ".join(text.split())
    return text if any(c.isdigit() for c in text) else ""


def aspect_ratio(width: int, height: int) -> str:
    """3872 x 2592 -> '3:2 landscape'. The word also stops spreadsheets
    mistaking 3:2 for a time of day."""
    if width == height:
        return "1:1 square"
    shape = "landscape" if width > height else "portrait"
    ratio = max(width, height) / min(width, height)
    name = min(STANDARD_RATIOS, key=lambda n: abs(STANDARD_RATIOS[n] - ratio))
    if abs(STANDARD_RATIOS[name] - ratio) / STANDARD_RATIOS[name] > TOLERANCE:
        name = "freeform"
    return f"{name} {shape}"


def photo_details(path: Path) -> dict:
    """Reads the size, camera and date taken. Many photos lose their camera and
    date when they are edited or exported, so those are often blank."""
    with Image.open(path) as photo:
        width, height = photo.size
        exif = photo.getexif()
    if exif.get(EXIF_ORIENTATION) in (5, 6, 7, 8):  # shown turned on its side
        width, height = height, width

    taken = str(exif.get_ifd(EXIF_DETAILS).get(EXIF_DATE_TAKEN, ""))
    try:
        taken = datetime.strptime(taken.strip("\0 "), "%Y:%m:%d %H:%M:%S").strftime("%Y-%m-%d")
    except ValueError:
        taken = ""

    return {
        "Date taken": taken,
        "Camera": str(exif.get(EXIF_MODEL, "")).strip("\0 "),
        "Width": width,
        "Height": height,
        "Aspect ratio": aspect_ratio(width, height),
    }


def entry_rows(entry: dict) -> list[dict]:
    """One row for each photo or video on the entry's page."""
    page_path = ROOT / entry["page"]
    if not page_path.exists():
        print(f"  ! {entry['page']} not found - skipped")
        return []
    page = CatalogueParser()
    page.feed(page_path.read_text(encoding="utf-8"))
    page.close()

    rows = []
    for media in page.media:
        row = {
            "Title": page.title.strip() or entry["caption"],
            "File": media["file"],
            "Date on page": tidy_date(media["date"]),
            "Word count": "" if rows else count_words(page.notes),
            "Category": entry.get("category", ""),
        }
        path = page_path.parent / media["file"]
        if not path.exists():
            print(f"  ! {media['file']} not found - its details are left blank")
        else:
            row["Size (MB)"] = round(path.stat().st_size / 1_000_000, 2)
            if path.suffix.lower() in (".jpg", ".jpeg", ".png"):  # not videos
                try:
                    row.update(photo_details(path))
                except OSError:
                    print(f"  ! {media['file']} couldn't be read - its details are left blank")
        rows.append(row)
    return rows


# ---------- main ----------

def main() -> None:
    entries = [p for p in load_data()["photos"] if not p.get("hidden")]
    rows = [row for entry in entries for row in entry_rows(entry)]

    OUTPUT_FILE.parent.mkdir(exist_ok=True)
    try:
        with OUTPUT_FILE.open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=COLUMNS)
            writer.writeheader()
            writer.writerows(rows)
    except PermissionError:
        sys.exit(f"Can't save {OUTPUT_FILE.name}. If it's open, close it and try again.")

    print(f"Saved {len(rows)} row(s) from {len(entries)} entries to {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
