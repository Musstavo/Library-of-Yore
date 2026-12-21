"""Novelfire.net scraper (also the base for NovelPhoenix, which runs the same
site template).

Verified against the live site (September 2026):
  - The novel page's header shows the chapter count and status:
      <div class="header-stats"><span>3200 Chapters</span> ... <span>Ongoing Status</span></div>
  - Chapter URLs are /book/{slug}/chapter-{N} where N is the chapter's
    position, running 1, 2, 3 ... up to the chapter count with no gaps (the
    chapter list pages end exactly at chapter-{count}), even when a chapter's
    own title says "Epilogue" or carries a different number.
  - So the full chapter list is 1..count, known from the novel page alone.
    Fetching the real list would take one request per 100 chapters (32 for a
    3200-chapter novel) and wouldn't add anything.
The browser extension records the same N from the chapter URL, so progress
and the list always use the same numbering.
"""
import re

from bs4 import BeautifulSoup

from scrapers.base import BaseScraper, ScraperResult, fetch_html, parse_chapter_label, FetchError
from utils import chapters


class NovelfireScraper(BaseScraper):
    """Scraper for https://novelfire.net"""

    SOURCE_NAME = "novelfire"
    DOMAIN_PATTERNS = ["novelfire.net", "novelfire.com"]
    SITE_NAME = "Novelfire"
    BOOK_PATH = "book"          # /book/{slug}

    def canonical_url(self, url: str) -> str:
        """Novel page URL for any novel or chapter URL on this site."""
        m = re.match(rf"^(https?://[^/]+)/{self.BOOK_PATH}/([^/?#]+)", url.strip(), re.IGNORECASE)
        return f"{m.group(1)}/{self.BOOK_PATH}/{m.group(2)}" if m else url.strip()

    def canonical_page_url(self, url: str) -> str:
        return self.canonical_url(url)

    def find_series_url(self, title: str):
        """Look up a series page by its title (library imports, 2.4.0); see
        the module-level find_series_url."""
        return find_series_url(self, title)

    def scrape(self, url: str) -> ScraperResult:
        result = ScraperResult(source_name=self.SOURCE_NAME)
        if not self.can_handle(url):
            result.error_message = f"Invalid {self.SITE_NAME} URL"
            return result
        page_url = self.canonical_url(url)
        try:
            html = fetch_html(page_url, must_contain="header-stats")
        except FetchError as e:
            result.error_message = f"Scraping failed: {e}"
            return result

        result = self._parse_soup(BeautifulSoup(html, "html.parser"), page_url, result)
        result.success = bool(result.title)
        if not result.success:
            result.error_message = f"Could not extract title from {self.SITE_NAME}."
        return result

    def _parse_soup(self, soup, url: str, result: ScraperResult) -> ScraperResult:
        """Extract data from a Novelfire-template novel page."""
        def text(el):
            return el.get_text(" ", strip=True) if el else ""

        # Title
        for sel in ["h1.novel-title", "h1", ".novel-title"]:
            result.title = text(soup.select_one(sel))
            if result.title:
                break
        if not result.title:
            og = soup.select_one("meta[property='og:title']")
            result.title = (og.get("content", "") if og else "").split(" - ")[0].strip()

        # Author
        for sel in [".author a", "[itemprop='author']", ".novel-author"]:
            result.author = text(soup.select_one(sel))
            if result.author:
                break

        # Cover: og:image is always the real cover on this template
        og_image = soup.select_one("meta[property='og:image']")
        if og_image and og_image.get("content"):
            result.cover_url = og_image["content"]
        else:
            img = soup.select_one(".novel-cover img, .img-cover img")
            if img:
                result.cover_url = img.get("data-src") or img.get("src") or ""

        # Synopsis
        for sel in [".summary", ".description", ".novel-description"]:
            result.synopsis = soup.select_one(sel).get_text(" ", strip=True) if soup.select_one(sel) else ""
            if result.synopsis:
                break
        if not result.synopsis:
            og = soup.select_one("meta[property='og:description']")
            result.synopsis = og.get("content", "") if og else ""
        if result.synopsis:
            # Strip "Summary"/"Description" labels and "Show More" button text
            result.synopsis = re.sub(r"^(summary|description|synopsis)\s*[:\-]?\s*", "", result.synopsis,
                                     flags=re.IGNORECASE).strip()
            result.synopsis = re.sub(r"\s*(show\s+more|show\s+less|read\s+more|\.{3}more)\s*$", "",
                                     result.synopsis, flags=re.IGNORECASE).strip()

        # Chapter count and status from the header stats
        count = None
        status_text = ""
        for span in soup.select(".header-stats > span, .header-stats span"):
            t = span.get_text(" ", strip=True)
            if count is None and re.search(r"chapters?", t, re.IGNORECASE):
                digits = re.sub(r"[^\d]", "", t)
                count = int(digits) if digits else None
            elif not status_text and re.search(r"status", t, re.IGNORECASE):
                status_text = re.sub(r"status", "", t, flags=re.IGNORECASE).strip()
        result.status = self._normalize_status(status_text)

        if count:
            # Chapters are numbered by position 1..count (see module docstring)
            result.latest_chapter = str(count)
            result.chapter_list = [str(n) for n in range(1, count + 1)]
            result.raw_data["chapter_list_source"] = "sequential chapter URLs 1..count"
        else:
            latest_label = soup.select_one("a[href$='/chapters'] .latest")
            result.latest_chapter = parse_chapter_label(text(latest_label)) if latest_label else None
            if not result.latest_chapter:
                result.latest_chapter = self._extract_chapter_number(soup.get_text(" ", strip=True))

        # Genres
        genres = []
        for el in soup.select(".categories a, .genre a, .tags a"):
            g = el.get_text(strip=True)
            if g and len(g) < 30 and g not in genres:
                genres.append(g)
        result.genres = genres[:5]

        result.raw_data["url"] = url
        if result.latest_chapter:
            result.latest_chapter = chapters.parse_chapter(result.latest_chapter)
        return result


# Finding a series link from a title (2.4.0, for library imports)
#
# NovelPhoenix's library export lists only an internal id and the title, with
# no link. The link is looked up in two ways, cheapest first, and a candidate
# is accepted only if the page it leads to has the same title, so a wrong
# guess never becomes a wrong entry:
#   1. the slug made from the title (/novel/shadow-slave): one request
#   2. the site's own search page, taking links to novel pages whose text is
#      the same title
# NOTE: the site's slug rule and search URL couldn't be checked against the
# live site when this was written (it refuses automated browsers), so both
# are best-effort; anything not found is reported for a manual link.

_APOSTROPHES = "'\u2019\u2018`"


def slug_candidates(title: str) -> list:
    """Likely slugs for a title, most likely first: apostrophes dropped
    ("dads-restaurant") and apostrophes as separators ("dad-s-restaurant")."""
    import unicodedata
    t = unicodedata.normalize("NFKD", title or "")
    t = "".join(c for c in t if not unicodedata.combining(c)).lower()
    dropped = re.sub(f"[{_APOSTROPHES}]", "", t)
    out = []
    for variant in (dropped, t):
        slug = re.sub(r"[^a-z0-9]+", "-", variant).strip("-")
        if slug and slug not in out:
            out.append(slug)
    return out


def _page_missing(url: str) -> bool:
    """True only when a plain request says for certain that the page doesn't
    exist (404/410), so a wrong slug costs one quick request instead of a
    slow real-browser attempt. Anything else (blocked, timeout) is "maybe"."""
    import requests
    from config import REQUEST_TIMEOUT
    from scrapers.base import _request_headers
    try:
        resp = requests.get(url, headers=_request_headers(), timeout=REQUEST_TIMEOUT, allow_redirects=True)
        return resp.status_code in (404, 410)
    except Exception:
        return False


def _search_links(html: str, base: str, book_path: str, title: str) -> list:
    """Novel-page links on a search results page whose text is `title`."""
    from utils.importing import titles_match
    soup = BeautifulSoup(html, "html.parser")
    found = []
    pattern = re.compile(rf"^/{book_path}/([^/?#]+)/?$", re.IGNORECASE)
    for a in soup.find_all("a", href=True):
        href = a["href"]
        if href.startswith(base):
            href = href[len(base):]
        m = pattern.match(href)
        if not m:
            continue
        text = a.get("title") or a.get_text(" ", strip=True)
        if titles_match(text, title):
            url = f"{base}/{book_path}/{m.group(1)}"
            if url not in found:
                found.append(url)
    return found[:3]


def find_series_url(scraper, title: str):
    """(series page URL, ScraperResult) for a title on a Novelfire-template
    site, or (None, None). The result is the scrape of the page found, reused
    so it isn't fetched twice."""
    from urllib.parse import quote_plus
    from utils.importing import titles_match
    base = f"https://{scraper.DOMAIN_PATTERNS[0]}"

    def verified(url):
        if _page_missing(url):
            return None
        result = scraper.scrape(url)
        return result if result.success and titles_match(result.title, title) else None

    for slug in slug_candidates(title):
        url = f"{base}/{scraper.BOOK_PATH}/{slug}"
        result = verified(url)
        if result:
            return url, result

    try:
        html = fetch_html(f"{base}/search?keyword={quote_plus(title)}")
    except FetchError:
        return None, None
    for url in _search_links(html, base, scraper.BOOK_PATH, title):
        result = verified(url)
        if result:
            return url, result
    return None, None


def linkless_resolver(source_name: str):
    """The scraper that can find links for a link-less import from this site."""
    from scrapers.novelphoenix import NovelPhoenixScraper
    from scrapers.mangafire import MangaFireScraper
    return {"novelphoenix": NovelPhoenixScraper, "novelfire": NovelfireScraper,
            "mangafire": MangaFireScraper}[source_name]()
