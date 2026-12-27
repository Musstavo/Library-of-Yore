"""Wuxiaworld.com scraper.

Verified against the live site (September 2026). Each novel page ships its
data inside a script as `window.__REACT_QUERY_STATE__ = {...}`. The query
whose key starts with "novel" holds the novel:
  item.name, item.authorName.value, item.synopsis.value (HTML),
  item.coverUrl.value, item.genres [..],
  item.tags ["Chinese", "Ongoing"]         <- publication status lives here
  (item.status is NOT the publication status: it's 0 for Emperor's
  Domination, which the site lists as Ongoing),
  item.chapterInfo.latestChapter.number   {"units": 2089, "nanos": 0}
  item.chapterInfo.chapterGroups[]        one per book:
      fromChapterNumber / toChapterNumber {"units","nanos"}
      counts {"total", "advance", "normal"}   ("advance" = paid early access)
Numbers are units + nanos/1e9. Most novels number chapters 1, 2, 3 ... and
the book ranges then add up to the full chapter list. Some older novels use
book.chapter numbers instead (Coiling Dragon's latest is 21.044, i.e. book 21
chapter 44, from a URL like cd-book-21-chapter-44). Their book groups run
from N to a placeholder such as N.1 with the real count in counts.total, so
book N holds N.001 .. N.{total}; since 2.4.0 that becomes their chapter list
(list mode). The browser extension reads such URLs as 21.044 too.
"""
import json
import re
from decimal import Decimal
from typing import Optional

from bs4 import BeautifulSoup

from scrapers.base import BaseScraper, ScraperResult, fetch_html, latest_from_labels, FetchError
from utils import chapters

_STATE_MARKER = "__REACT_QUERY_STATE__"
_STATUS_TAGS = {"ongoing": "ongoing", "completed": "completed", "hiatus": "hiatus",
                "dropped": "dropped", "cancelled": "dropped"}


def _number(value) -> Optional[Decimal]:
    """{"units": 21, "nanos": 44000000} -> Decimal("21.044")."""
    if isinstance(value, dict):
        units = Decimal(int(value.get("units") or 0))
        nanos = Decimal(int(value.get("nanos") or 0))
        return units + nanos / Decimal(1_000_000_000)
    try:
        return Decimal(str(value)) if value is not None else None
    except Exception:
        return None


def extract_state(html: str) -> Optional[dict]:
    """Parse the JSON assigned to window.__REACT_QUERY_STATE__."""
    idx = html.find(_STATE_MARKER)
    if idx < 0:
        return None
    start = html.find("{", idx)
    if start < 0:
        return None
    try:
        state, _ = json.JSONDecoder().raw_decode(html, start)
        return state
    except ValueError:
        return None


def novel_item(state: dict) -> Optional[dict]:
    for query in (state or {}).get("queries", []):
        key = query.get("queryKey") or []
        if key and key[0] == "novel":
            item = (((query.get("state") or {}).get("data") or {}).get("item"))
            if isinstance(item, dict):
                return item
    return None


def _book_chapter_list(groups):
    """Chapter list for novels numbered book.chapter (Coiling Dragon: book 21
    chapter 44 is 21.044). Their groups run from N.000 to a placeholder such
    as N.1, and counts.total is the number of chapters in book N, so book N
    holds N.001 .. N.{total}. Returns (chapters, locked) or None when the
    groups don't have exactly that shape. Before 2.4.0 these novels got no
    list, and simple mode rounded 21.040 and 21.044 down to the same 21."""
    if not groups:
        return None
    result, locked = [], []
    for g in groups:
        start = _number(g.get("fromChapterNumber"))
        end = _number(g.get("toChapterNumber"))
        counts = g.get("counts") or {}
        total = int(counts.get("total") or 0)
        advance = int(counts.get("advance") or 0)
        if start is None or end is None or total <= 0 or total > 999:
            return None
        if start != start.to_integral_value() or end == end.to_integral_value() \
                or end.to_integral_value(rounding="ROUND_FLOOR") != start:
            return None
        book = int(start)
        numbers = [f"{book}.{n:03d}" for n in range(1, total + 1)]
        result.extend(numbers)
        if advance:
            locked.extend(numbers[-advance:])
    return result, locked


def chapter_data(item: dict):
    """(latest, chapter_list, locked_list) from item.chapterInfo. The list is
    only returned when every book range is whole-numbered and its size
    matches the site's own chapter count for that book."""
    info = item.get("chapterInfo") or {}
    latest = _number((info.get("latestChapter") or {}).get("number"))
    groups = info.get("chapterGroups") or []

    book_list = _book_chapter_list(groups)
    if book_list is not None:
        chapter_list, locked = book_list
        normalized, trusted = chapters.normalize_list(chapter_list)
        if trusted and normalized:
            last = chapters.key(normalized[-1])
            latest = max(latest, last) if latest is not None else last
            return chapters.parse_chapter(latest), normalized, chapters.normalize_list(locked)[0]

    chapter_list, locked, consistent = [], [], bool(groups)
    for index, g in enumerate(groups):
        is_last = index == len(groups) - 1
        start = _number(g.get("fromChapterNumber"))
        end = _number(g.get("toChapterNumber"))
        counts = g.get("counts") or {}
        total = int(counts.get("total") or 0)
        advance = int(counts.get("advance") or 0)
        if start is None or total <= 0 or start != start.to_integral_value():
            consistent = False
            break
        # The last book's "to" can be a placeholder (9999); the count is
        # authoritative. Advance (paid) chapters come after the free ones.
        real_end = start + total - 1
        if end is None or end != end.to_integral_value():
            consistent = False
            break
        # Every book must be exactly as long as its count says (no gaps);
        # only the last book's end may be a larger placeholder.
        if end < real_end or (end > real_end and not is_last):
            consistent = False
            break
        numbers = [str(int(start) + i) for i in range(total)]
        chapter_list.extend(numbers)
        if advance:
            locked.extend(numbers[-advance:])

    if consistent and chapter_list:
        normalized, trusted = chapters.normalize_list(chapter_list)
        if trusted:
            last = chapters.key(normalized[-1])
            latest = max(latest, last) if latest is not None else last
            return chapters.parse_chapter(latest), normalized, chapters.normalize_list(locked)[0]

    # No reliable list. latestChapter is the newest *free* chapter; paid
    # "advance" chapters of the newest book come right after it.
    advance = int(((groups[-1].get("counts") or {}).get("advance") or 0)) if groups else 0
    locked_simple = []
    if latest is not None and advance and latest == latest.to_integral_value():
        locked_simple = [str(int(latest) + i) for i in range(1, advance + 1)]
        latest = latest + advance
    return (chapters.parse_chapter(latest) if latest is not None else None), [], locked_simple


def known_chapter_links(item: dict, page_url: str) -> dict:
    """{number: link} of the first and the latest chapter. The others differ
    only in their number, so utils.reading.chapter_url works them out from
    these. Nothing if the two don't follow the same pattern."""
    info = item.get("chapterInfo") or {}
    links, patterns = {}, set()
    for name in ("firstChapter", "latestChapter"):
        entry = info.get(name) or {}
        number = _number(entry.get("number"))
        slug = str(entry.get("slug") or "")
        if number is None or not re.fullmatch(r"[a-z0-9-]*chapter-\d+", slug, re.IGNORECASE):
            continue
        links[chapters.parse_chapter(number)] = page_url + "/" + slug
        patterns.add(re.sub(r"\d+$", "", re.sub(r"book-\d+-", "book-", slug)))
    return links if len(patterns) == 1 else {}


class WuxiaworldScraper(BaseScraper):
    """Scraper for https://www.wuxiaworld.com"""

    SOURCE_NAME = "wuxiaworld"
    DOMAIN_PATTERNS = ["wuxiaworld.com"]

    @staticmethod
    def canonical_url(url: str) -> str:
        m = re.match(r"^(https?://[^/]+)/novel/([^/?#]+)", url.strip(), re.IGNORECASE)
        return f"{m.group(1)}/novel/{m.group(2)}" if m else url.strip()

    def canonical_page_url(self, url: str) -> str:
        return self.canonical_url(url)

    def chapter_links(self, url: str, chapter: str) -> dict:
        page_url = self.canonical_url(url)
        item = novel_item(extract_state(fetch_html(page_url, must_contain=_STATE_MARKER)))
        return known_chapter_links(item, page_url) if item else {}

    def scrape(self, url: str) -> ScraperResult:
        result = ScraperResult(source_name=self.SOURCE_NAME)
        if not self.can_handle(url):
            result.error_message = "Invalid Wuxiaworld URL"
            return result
        page_url = self.canonical_url(url)
        try:
            html = fetch_html(page_url, must_contain=_STATE_MARKER)
        except FetchError as e:
            result.error_message = f"Scraping failed: {e}"
            return result

        item = novel_item(extract_state(html))
        if item:
            result = self._parse_item(item, result)
        else:
            result = self._parse_soup(BeautifulSoup(html, "html.parser"), result)
        result.raw_data["url"] = page_url
        result.success = bool(result.title)
        if not result.success:
            result.error_message = "Could not extract title from Wuxiaworld."
        return result

    def _parse_item(self, item: dict, result: ScraperResult) -> ScraperResult:
        def value(v):
            return (v.get("value") if isinstance(v, dict) else v) or ""

        result.title = str(item.get("name") or "").strip()
        result.author = str(value(item.get("authorName"))).strip()
        result.cover_url = str(value(item.get("coverUrl"))).strip()
        synopsis = value(item.get("synopsis")) or value(item.get("description"))
        result.synopsis = BeautifulSoup(synopsis, "html.parser").get_text("\n", strip=True)
        genres = item.get("genres")
        result.genres = [str(g) for g in genres][:5] if isinstance(genres, list) else []
        tags = [str(t).strip().lower() for t in (item.get("tags") or [])]
        result.status = next((_STATUS_TAGS[t] for t in tags if t in _STATUS_TAGS), "")
        result.latest_chapter, result.chapter_list, result.locked_list = chapter_data(item)
        result.locked_known = True     # chapterGroups[].counts.advance is authoritative
        return result

    def _parse_soup(self, soup, result: ScraperResult) -> ScraperResult:
        """Fallback when the embedded data is missing."""
        h1 = soup.select_one("h1")
        og = soup.select_one("meta[property='og:title']")
        result.title = h1.get_text(strip=True) if h1 else (og.get("content", "").split("|")[0].strip() if og else "")
        img = soup.select_one("meta[property='og:image']")
        result.cover_url = img.get("content", "") if img else ""
        desc = soup.select_one("meta[property='og:description']")
        result.synopsis = desc.get("content", "") if desc else ""
        text_blob = soup.get_text(" ", strip=True)
        result.latest_chapter = self._extract_chapter_number(text_blob) or latest_from_labels(
            a.get_text(strip=True) for a in soup.select("a[href*='chapter']"))
        result.status = ""
        return result
