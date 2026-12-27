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
# Sites that have to be asked for a chapter's link (BaseScraper.chapter_links)
LOOKUP_SITES = ("wuxiaworld.com", "flamecomics.xyz", "mvlempyr.io", "novelhall.com")

_BOOK_RE = re.compile(r"book-(\d+)-chapter-(\d+)", re.IGNORECASE)
_CHAPTER_RE = re.compile(r"chapter[-_]?(\d+)(?:[-_](\d+)(?=$|[/?#.]))?", re.IGNORECASE)
_LAST_NUMBER_RE = re.compile(r"(?<=[-/])chapter-\d+$", re.IGNORECASE)
# mvlempyr.io/chapter/6155-12: the novel's code, then the chapter
_MVLEMPYR_RE = re.compile(r"^(.*/chapter/\d+-)(\d+)/?$", re.IGNORECASE)
# NovelHall's links hold ids, but its titles start with the chapter's label
_NOVELHALL_RE = re.compile(r"^/[^/]+-\d+/\d+\.html$", re.IGNORECASE)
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
    ambiguous: it can mean 2.5 or part 5 of chapter 2. Flame Comics and
    NovelHall have no number in their links, so there it comes from the page
    title.
    """
    if site_name(url) == "flamecomics.xyz":
        match = _FLAME_TITLE_RE.search(title or "")
        if match is None:
            return None, False
        return ch.parse_chapter(match.group(1)), False

    path = urlparse(url or "").path
    if site_name(url) == "mvlempyr.io":
        match = _MVLEMPYR_RE.match(path)
        return (ch.parse_chapter(match.group(2)) if match else None), False
    if site_name(url) == "novelhall.com":
        if _NOVELHALL_RE.match(path) is None:
            return None, False
        from scrapers.novelhall import label_number   # imported here: keeps this module light
        return label_number(title), False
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
    ("atg-chapter-3") and MVLEMPYR's with a code ("6155-3"), so there it takes
    a known chapter link of the novel."""
    if not chapter:
        return ""
    site = site_name(source_url)
    if site == "wuxiaworld.com" and same_site(known_url, source_url):
        return _wuxiaworld_url(chapter, known_url)
    if not chapter.isdigit():
        return ""
    if site == "mvlempyr.io" and same_site(known_url, source_url):
        match = _MVLEMPYR_RE.match(known_url)
        return match.group(1) + chapter if match else ""
    if site not in NUMBERED_SITES:
        return ""
    from scrapers import get_scraper_for_url   # imported here: keeps this module light
    scraper = get_scraper_for_url(source_url)
    if scraper is None:
        return ""
    page = scraper.canonical_page_url(source_url).rstrip("/")
    return page + "/chapter-" + chapter


def _wuxiaworld_url(chapter: str, known_url: str) -> str:
    if _LAST_NUMBER_RE.search(known_url) is None:
        return ""
    if _BOOK_RE.search(known_url) is None:
        return _LAST_NUMBER_RE.sub("chapter-" + chapter, known_url) if chapter.isdigit() else ""
    # Chapter 21.044 is "book-21-chapter-44". 21.04 means 21.040 there.
    book, _, number = chapter.partition(".")
    number = number.ljust(3, "0")
    if len(number) != 3 or int(number) == 0:
        return ""
    return _BOOK_RE.sub(f"book-{book}-chapter-{int(number)}", known_url)


def is_chapter_link(url: str, chapter: Optional[str], position: Optional[dict]) -> bool:
    """True if a link from start_link opens that chapter, rather than the
    novel's page or another chapter you stopped in. Without a chapter to look
    for, any link will do."""
    if not chapter:
        return True
    if position and url == position.get("url"):
        return position.get("chapter") == chapter
    return chapter_from_page(url)[0] is not None


def needs_lookup(source_url: str) -> bool:
    """True for sites whose chapter links have to be asked from the site."""
    return site_name(source_url) in LOOKUP_SITES


def look_up_links(source_url: str, chapter: str) -> dict:
    """{chapter: link} from the novel's site. Slow; raises FetchError."""
    from scrapers import get_scraper_for_url   # imported here: keeps this module light
    scraper = get_scraper_for_url(source_url)
    return scraper.chapter_links(source_url, chapter) if scraper else {}


def find_link(source_url: str, chapter: Optional[str], links: dict, known_url: str = "") -> str:
    """A chapter's link from what is known without asking the site, or ""."""
    if not chapter:
        return ""
    if chapter in links:
        return links[chapter]
    for known in [known_url, *list(links.values())[:1]]:
        url = chapter_url(source_url, chapter, known)
        if url:
            return url
    return ""


def _same_chapter(chapter: str, current: Optional[str]):
    """The chapter, then other ways to understand what was typed."""
    yield chapter
    book = ch.split_book(chapter)
    if book:
        for kind in ch.BOOK_KINDS:         # "book 4" for what the site calls Volume 4
            yield ch.book_chapter(kind, book[1], book[2])
    elif ch.split_book(current):
        kind, number, _ = ch.split_book(current)
        yield ch.book_chapter(kind, number, chapter)


def check_chapter(text: str, chapter_list: str, latest: Optional[str],
                  current: Optional[str] = None) -> Tuple[Optional[str], str]:
    """(chapter, "") for a number typed in the reader, or (None, what's wrong).
    current: the open chapter. A number that only its book has means that book."""
    chapter = ch.parse_typed(text)
    if chapter is None:
        return None, "Type a chapter number, such as 12."
    listed = ch.decode_ranges(chapter_list)
    if listed:
        for candidate in _same_chapter(chapter, current):
            if candidate in listed:
                return candidate, ""
        first, last = listed[0], listed[-1]
        if ch.is_newer(first, chapter) or ch.is_newer(chapter, last):
            return None, (f"There's no {ch.named(chapter)}. This novel has chapters "
                          f"{ch.display(first)} to {ch.display(last)}.")
        return None, f"The site has no {ch.named(chapter)}."
    if latest is not None and ch.is_newer(chapter, latest):
        return None, f"There's no {ch.named(chapter)} yet. The latest is {ch.display(latest)}."
    return chapter, ""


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
