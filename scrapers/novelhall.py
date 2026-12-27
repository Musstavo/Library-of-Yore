"""NovelHall (novelhall.com) scraper.

Links, as seen on the live site (December 2026):
  - novel page:    /{slug}-{id}/            (the slug can change, the id stays)
  - chapter page:  /{slug}-{id}/{chapter id}.html
  - chapter list:  500 to a page; the rest on /{slug}-{id}/chapters/2/ and so on

Chapter ids say nothing about the number, so it comes from the label. Labels
differ per novel: "Chapter 12", "Chapter 12: Title", "12 Title", "C12" and
"Chapter - 12 Episode 12". Lists may skip numbers. A few repeated numbers or
labels without one ("Prologue") are normal; a novel with many of them gets no
chapter list, only the latest chapter.

Some novels start again at 1 in each book: "Book 3, Chapter 17", or "Volume 4
family care (17)". See utils.chapters.book_chapter for how those are kept.
"""
import re
from concurrent.futures import ThreadPoolExecutor
from typing import Dict, List, Optional, Tuple
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from scrapers.base import BaseScraper, FetchError, ScraperResult, fetch_html
from utils import chapters

PER_PAGE = 500
_NOVEL_RE = re.compile(r"^(https?://[^/]+)/([^/?#]+-(\d+))(?:[/?#]|$)", re.IGNORECASE)
_SPACE = r"[\s\u200b-\u200d\ufeff]*"      # some labels hold invisible characters
_LABEL_RE = re.compile(
    "^" + _SPACE
    # "Chapter", misspelled ("Chpater", "Chaptet") or short; then "- ", "No." or "The"
    + r"(?:(?:ch[ap]{2}te[rt]s?|chap|ch|c)" + _SPACE + r"[.:]?\s*(?:-\s+|no\.?\s*|the\s+)?)?"
    + _SPACE + r"(\d+(?:\.\d+)?)(?![\d.]*\d)", re.IGNORECASE)
_BOOK_LABEL_RE = re.compile(
    "^" + _SPACE + r"(?:chapter\s+)?(book|vol)(?:ume|\.)?\s*(\d+)"
    r"(?:[\s,:.\-]*ch(?:apter|\.)?\s*(\d+(?:\.\d+)?)|[^()\d]*\((\d+)\))", re.IGNORECASE)
_CHAPTER_LINK_RE = re.compile(r"/(\d+)\.html$")
_LIST_PAGE_RE = re.compile(r"/chapters/(\d+)/?$")

# Full list pages, which don't change any more: {(novel page, page): "number:id"
# lines}. Kept while the app runs, so a check for new chapters loads two pages
# of a long novel instead of all. Text, because that takes the least memory.
_full_pages: Dict[Tuple[str, int], str] = {}


def series_id(url: str) -> Optional[str]:
    """The number at the end of a novel's slug, for matching old links."""
    match = _NOVEL_RE.match((url or "").strip())
    return match.group(3) if match else None


def label_number(label: str) -> Optional[str]:
    """The chapter number in a label or page title, or None.
    content.js in the browser extension reads it the same way."""
    match = _BOOK_LABEL_RE.match(label or "")
    if match:
        kind = "Book" if match.group(1).lower() == "book" else "Volume"
        return chapters.book_chapter(kind, match.group(2), match.group(3) or match.group(4))
    match = _LABEL_RE.match(label or "")
    return chapters.parse_chapter(match.group(1)) if match else None


def list_entries(soup, page_url: str):
    """[(chapter number or None, link)] of the chapter list on a page."""
    entries = []
    for link in soup.select("#morelist a[href]"):
        if _CHAPTER_LINK_RE.search(link["href"]):
            entries.append((label_number(link.get_text(" ", strip=True)), urljoin(page_url, link["href"])))
    return entries


def list_pages(soup) -> List[int]:
    """The numbers of the list pages after the first one."""
    found = (_LIST_PAGE_RE.search(link["href"]) for link in soup.select(".catalog-range-btn[href]"))
    return sorted({int(match.group(1)) for match in found if match} - {1})


def _keep_if_full(page_url: str, page: int, entries) -> None:
    if len(entries) >= PER_PAGE:
        _full_pages[page_url, page] = "\n".join(
            f"{number or ''}:{_CHAPTER_LINK_RE.search(link).group(1)}" for number, link in entries)


def _list_page(page_url: str, page: int, use_browser_fallback: bool):
    """The entries of one page of the chapter list. Raises FetchError."""
    kept = _full_pages.get((page_url, page))
    if kept is not None:
        rows = (line.split(":") for line in kept.split("\n"))
        return [(number or None, f"{page_url}{chapter_id}.html") for number, chapter_id in rows]
    address = page_url if page == 1 else f"{page_url}chapters/{page}/"
    html = fetch_html(address, must_contain="morelist", use_browser_fallback=use_browser_fallback)
    entries = list_entries(BeautifulSoup(html, "html.parser"), address)
    _keep_if_full(page_url, page, entries)
    return entries


def _usable_list(numbers: List[Optional[str]]) -> List[str]:
    """The chapter list, or [] if too much of it is unclear: more than one
    label in ten without a number, or more than one number in twenty repeated
    (the site sometimes has the same chapters twice)."""
    known = [n for n in numbers if n is not None]
    listed, _ = chapters.normalize_list(known)
    if (len(numbers) - len(known)) * 10 > len(numbers) or (len(known) - len(listed)) * 20 > len(numbers):
        return []
    return listed


class NovelHallScraper(BaseScraper):
    """Scraper for https://www.novelhall.com"""

    SOURCE_NAME = "novelhall"
    DOMAIN_PATTERNS = ["novelhall.com"]

    def canonical_page_url(self, url: str) -> str:
        url = (url or "").strip()
        match = _NOVEL_RE.match(url)
        return f"{match.group(1)}/{match.group(2)}/" if match else url

    def scrape(self, url: str) -> ScraperResult:
        result = ScraperResult(source_name=self.SOURCE_NAME)
        if not self.can_handle(url) or not _NOVEL_RE.match(url.strip()):
            result.error_message = "Invalid NovelHall URL"
            return result
        page_url = self.canonical_page_url(url)
        try:
            html = fetch_html(page_url, must_contain="book-info")
        except FetchError as e:
            result.error_message = f"Scraping failed: {e}"
            return result
        self._parse_soup(BeautifulSoup(html, "html.parser"), page_url, result)
        result.success = bool(result.title)
        if not result.success:
            result.error_message = "Could not extract title from NovelHall."
        return result

    def _parse_soup(self, soup, url: str, result: ScraperResult) -> None:
        def meta(name):
            element = soup.select_one(f"meta[property='{name}']")
            return (element.get("content") or "").strip() if element else ""

        title = soup.select_one(".book-info h1") or soup.select_one("h1")
        result.title = title.get_text(" ", strip=True) if title else ""
        author = meta("books:author")
        result.author = "" if author.lower() == "unknown" else author
        result.cover_url = meta("og:image")
        for span in soup.select(".booktag span"):
            text = span.get_text(" ", strip=True)
            if text.lower().startswith("status"):
                result.status = self._normalize_status(text[len("status"):])
        result.genres = [a.get_text(strip=True) for a in soup.select('.booktag a[href*="/genre/"]')][:5]
        # The short synopsis is cut off; the full one is hidden until "more"
        full = soup.select_one(".intro .js-close-wrap") or soup.select_one(".intro .js-open-wrap")
        if full:
            for button in full.select("button"):
                button.decompose()
        result.synopsis = full.get_text("\n", strip=True) if full else meta("og:description")

        entries = list_entries(soup, url)
        _keep_if_full(url, 1, entries)
        in_list = {link for _, link in entries}
        newest = []      # "The Newest Chapter" block, above the list
        for link in soup.select(".book-catalog a[href]"):
            address = urljoin(url, link["href"])
            if _CHAPTER_LINK_RE.search(address) and address not in in_list:
                newest.append(label_number(link.get_text(" ", strip=True)))
        numbers = [number for number, _ in entries]
        rest = self._other_pages(url, list_pages(soup))
        if rest is None:
            # Not every page loaded. The list saved earlier stays, and only the
            # "newest" block says what the latest chapter is.
            known = [n for n in newest if n is not None]
        else:
            numbers += [number for number, _ in rest]
            result.chapter_list = _usable_list(numbers)
            known = [n for n in numbers + newest if n is not None]
            if len(known) * 2 < len(numbers):
                known = []     # the few numbers that could be read would mislead
        if known:
            result.latest_chapter = max(known, key=chapters.key)
        result.raw_data = {"url": url}

    @staticmethod
    def _other_pages(page_url: str, pages: List[int]) -> Optional[list]:
        """The entries of these list pages, or None if one couldn't be loaded."""
        if not pages:
            return []
        try:
            with ThreadPoolExecutor(max_workers=4) as pool:
                loaded = list(pool.map(lambda page: _list_page(page_url, page, False), pages))
        except FetchError:
            return None
        return [entry for entries in loaded for entry in entries]

    def chapter_links(self, url: str, chapter: str) -> Dict[str, str]:
        """Links from the chapter list, up to where the chapter was found.

        The page that should hold it is tried first. Lists that skip numbers
        or start again in each book are searched as a whole."""
        page_url = self.canonical_page_url(url)
        links = {}

        def found_in(entries) -> bool:
            for number, link in entries:
                if number is not None:
                    links.setdefault(number, link)
            return chapter in links

        for kept_url, page in list(_full_pages):
            if kept_url == page_url and found_in(_list_page(page_url, page, False)):
                return links
        guess = max(int(chapters.key(chapter)) - 1, 0) // PER_PAGE + 1
        if guess > 1 and chapters.split_book(chapter) is None:
            try:
                if found_in(_list_page(page_url, guess, False)):
                    return links
            except FetchError:
                pass     # maybe there is no such page

        soup = BeautifulSoup(fetch_html(page_url, must_contain="morelist"), "html.parser")
        entries = list_entries(soup, page_url)
        _keep_if_full(page_url, 1, entries)
        if found_in(entries):
            return links
        pages = list_pages(soup)
        rest = self._other_pages(page_url, pages)
        if rest is not None:
            found_in(rest)
        elif not chapters.split_book(chapter):
            # Plain requests fail, so ask a browser for the likeliest page only
            found_in(_list_page(page_url, min(max(guess, 2), pages[-1]), True))
        else:
            raise FetchError("Couldn't load the chapter list")
        return links
