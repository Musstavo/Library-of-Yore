"""Links, chapter numbers and saved positions for the built-in reader.

Pure Python, no Qt.
"""
import json
import os
import re
from pathlib import Path
from typing import Optional, Tuple
from urllib.parse import urlparse

from utils import chapters as ch

# Sites whose chapter links are simply {novel page}/chapter-{number}
NUMBERED_SITES = ("novelfire.net", "novelphoenix.com", "freewebnovel.com")

_BOOK_RE = re.compile(r"book-(\d+)-chapter-(\d+)", re.IGNORECASE)
_CHAPTER_RE = re.compile(r"chapter[-_]?(\d+)(?:[-_](\d+)(?=$|[/?#.]))?", re.IGNORECASE)
_LAST_NUMBER_RE = re.compile(r"-chapter-\d+$", re.IGNORECASE)
_FLAME_TITLE_RE = re.compile(r" - Chapter (\d+(?:\.\d+)?) - Flame Comics\s*$", re.IGNORECASE)


def site_name(url: str) -> str:
    """The host of a link without "www.", or "" for anything else."""
    try:
        host = urlparse(url or "").hostname or ""
    except ValueError:
        return ""
    return host.lower().removeprefix("www.")


def same_site(first: str, second: str) -> bool:
    """True if both links are on the same site, subdomains included."""
    a = site_name(first)
    b = site_name(second)
    if not a or not b:
        return False
    return a == b or a.endswith("." + b) or b.endswith("." + a)


def chapter_from_page(url: str, title: str = "") -> Tuple[Optional[str], bool]:
    """(chapter number, ambiguous) for a chapter page, or (None, False).

    Reads the link the same way as the browser extension. "chapter-2-5" is
    ambiguous: it can mean 2.5 or part 5 of chapter 2. Flame Comics has no
    number in its links, so there it comes from the page title.
    """
    if site_name(url) == "flamecomics.xyz":
        match = _FLAME_TITLE_RE.search(title or "")
        if match is None:
            return None, False
        return ch.parse_chapter(match.group(1)), False

    path = urlparse(url or "").path
    # Wuxiaworld's "book-21-chapter-44" is chapter 21.044
    match = _BOOK_RE.search(path)
    if match is not None:
        number = match.group(1) + "." + match.group(2).zfill(3)
        return ch.parse_chapter(number), False

    match = _CHAPTER_RE.search(path)
    if match is None:
        return None, False
    if match.group(2):
        return ch.parse_chapter(match.group(1) + "." + match.group(2)), True
    return ch.parse_chapter(match.group(1)), False


def chapter_url(source_url: str, chapter: Optional[str], known_url: str = "") -> str:
    """The link of a chapter, or "" if it can't be worked out.

    Wuxiaworld's links start with an abbreviation of the title
    ("atg-chapter-3"), so there it takes a known chapter link of the novel."""
    if not chapter or not chapter.isdigit():
        return ""
    site = site_name(source_url)
    if site == "wuxiaworld.com" and same_site(known_url, source_url):
        if _BOOK_RE.search(known_url) is None and _LAST_NUMBER_RE.search(known_url):
            return _LAST_NUMBER_RE.sub("-chapter-" + chapter, known_url)
        return ""
    if site not in NUMBERED_SITES:
        return ""
    from scrapers import get_scraper_for_url   # imported here: keeps this module light
    scraper = get_scraper_for_url(source_url)
    if scraper is None:
        return ""
    page = scraper.canonical_page_url(source_url).rstrip("/")
    return page + "/chapter-" + chapter


def start_link(novel, position: Optional[dict]) -> Tuple[str, float]:
    """(link, scroll) to open for a novel: where you stopped if that is still
    your current chapter, else your current chapter, else the novel's page."""
    saved_url = ""
    if position and same_site(position.get("url", ""), novel.source_url):
        saved_url = position["url"]

    if saved_url and position.get("chapter") == novel.current_chapter:
        return saved_url, float(position.get("scroll") or 0)

    chapter = novel.current_chapter
    if chapter is None:
        chapter = novel.next_chapter
    url = chapter_url(novel.source_url, chapter, saved_url)
    if url:
        return url, 0.0
    if saved_url:
        return saved_url, float(position.get("scroll") or 0)
    return novel.source_url, 0.0


class ReadingPositions:
    """Where you stopped in each novel, kept in a small JSON file."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self.positions = {}
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        if isinstance(data, dict):
            for novel_id, position in data.items():
                if isinstance(position, dict):
                    self.positions[novel_id] = position

    def get(self, novel_id: str) -> Optional[dict]:
        return self.positions.get(novel_id)

    def save(self, novel_id: str, url: str, chapter: Optional[str], scroll: float) -> None:
        position = {"url": url, "chapter": chapter, "scroll": round(scroll, 4)}
        if self.positions.get(novel_id) == position:
            return
        self.positions[novel_id] = position
        temporary = self.path.with_name(self.path.name + ".tmp")
        try:
            temporary.write_text(json.dumps(self.positions, indent=2), encoding="utf-8")
            os.replace(temporary, self.path)
        except OSError:
            pass   # losing a scroll position is not worth an error message
