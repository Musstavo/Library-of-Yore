"""Matching URLs and titles to novels already in the library.

Shared by the browser-extension API (which finds the entry for a chapter
page), the add/edit dialog, the file importer and "Add to Library" from the
extension (which all refuse to create a second copy of a series). Pure
Python, no Qt. Moved here from api_server.py in 2.4.0.
"""
import datetime
import re
from dataclasses import dataclass
from typing import List, Optional
from urllib.parse import urlparse


def _recency(novel):
    """Tie-break between two entries for the same series (left behind by
    versions before 2.4.0, which allowed duplicates): the one read most
    recently wins, so it's the copy you actually use. Before 2.4.0 the first
    one in the file always won and the other never synced."""
    lowest = datetime.datetime.min
    if novel is None:
        return (lowest, lowest)
    return (novel.last_read or lowest, novel.date_added or lowest)


def _domain(url: str) -> str:
    try:
        return (urlparse(url).hostname or "").lower().removeprefix("www.")
    except ValueError:
        return ""


def _path_segments(url: str) -> List[str]:
    """Path of a URL as a list of lowercase segments, with a trailing .html
    dropped from each, e.g. "/Book/Shadow-Slave/chapter-5.html" ->
    ["book", "shadow-slave", "chapter-5"]."""
    try:
        path = urlparse(url).path
    except ValueError:
        return []
    return [re.sub(r"\.html?$", "", seg.lower()) for seg in path.split("/") if seg]


# A path segment that starts a chapter part of the URL: "chapter-5",
# "chapter/8205410", or Wuxiaworld's "cd-book-21-chapter-44".
_CHAPTER_SEGMENT_RE = re.compile(r"(?:^|[-_])ch(?:apter)?[-_]?\d", re.IGNORECASE)


def _series_segments(url: str) -> List[str]:
    """The part of a URL's path that identifies the series, with a chapter
    tail removed. Needed for entries saved before v2.3.1, whose Source URL may
    still be a chapter link such as /book/shadow-slave/chapter-5."""
    segments = _path_segments(url)
    for i, segment in enumerate(segments):
        if segment in ("chapter", "chapters") or _CHAPTER_SEGMENT_RE.search(segment):
            return segments[:i]
    return segments


# Path segments that never identify a specific novel on their own.
_GENERIC_SEGMENTS = {
    "novel", "novels", "book", "books", "series", "manga", "comic", "comics",
    "read", "chapter", "chapters", "index", "home",
}


def _is_distinctive_slug(slug: str) -> bool:
    """True if a path segment is specific enough to identify one novel when
    found anywhere in a chapter URL. Rejects numeric ids ("12") and hex
    chapter tokens ("f48067c3fe28e0a0"): before v2.0.2 a stored slug like "2"
    matched any chapter URL containing the digit 2."""
    if len(slug) < 4 or slug in _GENERIC_SEGMENTS:
        return False
    if not re.search(r"[a-z]", slug):
        return False
    if re.fullmatch(r"[0-9a-f]{8,}", slug):
        return False
    return True


def _series_key(url: str) -> Optional[str]:
    """A site's own stable series id found in a URL, for sites whose slug can
    change while the id stays (MangaFire: /title/zl363-lagg was /manga/lag.zl363;
    NovelHall: /some-novel2022-1273/). None for every other site, which are
    matched by path instead."""
    # Imported here to keep this module light
    if _domain(url) == "mangafire.to":
        from scrapers.mangafire import series_id
        return series_id(url)
    if _domain(url) == "novelhall.com":
        from scrapers.novelhall import series_id
        number = series_id(url)
        return "novelhall-" + number if number else None
    return None


def _find_by_url(novels, browser_url: str):
    """
    Match a browser chapter URL back to a stored novel. Same domain required.
      0. Sites with a stable series id in the URL (MangaFire, NovelHall) match on that id,
         whichever URL format or slug either side uses.
      1. The stored novel page's path is a whole-segment prefix of the
         chapter URL's path (/book/shadow-slave -> /book/shadow-slave/chapter-5,
         but /series/1 does NOT match /series/12/...). Longest prefix wins.
      2. Otherwise, the stored URL's last path segment appears as a whole
         segment of the chapter URL, if it is distinctive (see
         _is_distinctive_slug). Covers sites whose chapter URLs drop a
         /novel/ prefix, e.g. FreeWebNovel.
    """
    browser_domain = _domain(browser_url)
    browser_segs = _path_segments(browser_url)
    if not browser_domain or not browser_segs:
        return None

    key = _series_key(browser_url)
    if key:
        for n in novels:
            if n.source_url and _series_key(n.source_url) == key:
                return n

    best, best_len = None, 0
    slug_match = None
    for n in novels:
        if not n.source_url or _domain(n.source_url) != browser_domain:
            continue
        # A chapter tail on a stored URL (an entry saved from a chapter link
        # before v2.3.1) is not part of the series identity: compare the
        # series part, so /book/shadow-slave/chapter-5 matches chapter-6.
        stored_segs = _series_segments(n.source_url)
        if not stored_segs:
            continue  # a bare site URL can't identify a novel

        if browser_segs[:len(stored_segs)] == stored_segs:
            if len(stored_segs) > best_len or (
                    len(stored_segs) == best_len and _recency(n) > _recency(best)):
                best, best_len = n, len(stored_segs)
            continue

        slug = stored_segs[-1]
        if _is_distinctive_slug(slug) and slug in browser_segs and (
                slug_match is None or _recency(n) > _recency(slug_match)):
            slug_match = n

    return best or slug_match


def _normalize_title(title: str) -> str:
    return re.sub(r"[^\w]+", " ", (title or "").lower()).strip()


def is_site_name(title: str, url: str) -> bool:
    """True if an entry is called like its own site ("MVLEMPYR"): the page's
    logo was taken for the title. Such a name says nothing about the novel."""
    from scrapers import get_scraper_for_url   # imported here to keep this module light
    scraper = get_scraper_for_url(url or "")
    return scraper is not None and re.sub(r"[^a-z0-9]", "", (title or "").lower()) == scraper.SOURCE_NAME


def _find_by_title(novels, title: str, browser_domain: str = "", content_type: str = ""):
    """Title fallback, used only when the URL didn't match. Looks at titles
    only (before v2.0.2 it also searched author and notes), and when the
    browser's site is known, only at novels saved from that site or with no
    source URL at all. When the page's type is known (novel or manga, e.g.
    on Flame Comics), only entries of that type count, so reading a manhwa
    chapter never updates the novel of the same name. Returns a match only
    if it is unambiguous."""
    wanted = _normalize_title(title)
    if not wanted:
        return None
    pool = [
        n for n in novels
        if (not browser_domain or not n.source_url or _domain(n.source_url) == browser_domain)
        and (content_type not in ("novel", "manga") or n.content_type == content_type)
        and not is_site_name(n.title, n.source_url)
    ]
    exact = [n for n in pool if _normalize_title(n.title) == wanted]
    if len(exact) == 1:
        return exact[0]
    if exact:
        return None  # several novels share this title; don't guess
    partial = [
        n for n in pool
        if _normalize_title(n.title)
        and (_normalize_title(n.title) in wanted or wanted in _normalize_title(n.title))
    ]
    return partial[0] if len(partial) == 1 else None


@dataclass
class Duplicate:
    """An existing entry that a new one would duplicate.

    kind is "link" when it is the same series on the same site (a real
    duplicate), or "title" when only the title matches, usually the same
    novel saved from another site."""
    kind: str
    novel: object


def canonical_url(url: str) -> str:
    """The series page for any novel or chapter link on a supported site,
    else the URL as given (trimmed)."""
    url = (url or "").strip()
    if not url:
        return ""
    from scrapers import get_scraper_for_url   # imported here: keeps this module light
    scraper = get_scraper_for_url(url)
    return scraper.canonical_page_url(url) if scraper else url


def find_duplicate(novels, source_url: str = "", title: str = "", content_type: str = "",
                   exclude_id: Optional[str] = None) -> Optional[Duplicate]:
    """The entry a new novel with this link/title would duplicate, or None.
    A link match (same series, same site) is checked first; then an exact
    title match among entries of the same type."""
    pool = [n for n in novels if not exclude_id or n._id != exclude_id]
    url = canonical_url(source_url)
    if url:
        match = _find_by_url(pool, url)
        if match is not None:
            return Duplicate("link", match)
    wanted = _normalize_title(title)
    if wanted:
        for n in pool:
            if _normalize_title(n.title) == wanted and (
                    content_type not in ("novel", "manga") or n.content_type == content_type):
                return Duplicate("title", n)
    return None
