#!/usr/bin/env python3
"""
count_words.py - run by hand from the root of your site.

  python count_words.py

Prints the title of each entry and the number of words in its notes section.
Entries are listed in the same order as your gallery (from photos.json), and
hidden ones are skipped.

It only reads your files; it never changes them.
"""

import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA_FILE = ROOT / "photos.json"
PLACEHOLDER = "* Note"  # what add_photos.py puts in a new page


# ---------- helpers ----------

class EntryParser(HTMLParser):
    """Collects the text of the page title and of the notes section.
    HTML comments are ignored automatically."""

    def __init__(self) -> None:
        super().__init__()
        self.title = ""
        self.notes = ""
        self.in_title = False
        self.notes_depth = 0  # how many <div>s deep we are inside the notes

    def handle_starttag(self, tag: str, attrs: list) -> None:
        classes = (dict(attrs).get("class") or "").split()
        if tag == "h1" and "page-title" in classes:
            self.in_title = True
        elif tag == "div" and (self.notes_depth or "notes" in classes):
            self.notes_depth += 1
        elif tag in ("p", "br"):
            self.notes += " "  # so words either side of a line break don't join up

    def handle_endtag(self, tag: str) -> None:
        if tag == "h1":
            self.in_title = False
        elif tag == "div" and self.notes_depth:
            self.notes_depth -= 1

    def handle_data(self, data: str) -> None:
        if self.in_title:
            self.title += data
        elif self.notes_depth:
            self.notes += data


def load_data() -> dict:
    if not DATA_FILE.exists():
        sys.exit(f"Can't find {DATA_FILE.name}")
    return json.loads(DATA_FILE.read_text(encoding="utf-8"))


def count_words(notes: str) -> int:
    """Counts the words, leaving out the 'Notes:' label and the * bullets."""
    text = re.sub(r"^\s*Notes:", "", notes).strip()
    if text == PLACEHOLDER:
        return 0
    return sum(1 for word in text.split() if re.search(r"\w", word))


# ---------- main ----------

def main() -> None:
    photos = [p for p in load_data()["photos"] if not p.get("hidden")]

    results = []
    for p in photos:
        page_path = ROOT / p["page"]
        if not page_path.exists():
            print(f"  ! {p['page']} not found - skipped")
            continue
        entry = EntryParser()
        entry.feed(page_path.read_text(encoding="utf-8"))
        entry.close()
        results.append((entry.title.strip() or p["caption"], count_words(entry.notes)))

    width = max((len(title) for title, _ in results), default=0)
    for title, words in results:
        print(f"{title:<{width}}  {words:>4}")


if __name__ == "__main__":
    main()
