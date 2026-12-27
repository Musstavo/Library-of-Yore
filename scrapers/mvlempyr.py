"""MVLEMPYR (mvlempyr.io) scraper.

Links, as seen on the live site (December 2026):
  - novel page:    /novel/{slug}
  - chapter page:  /chapter/{code}-{number}

The code is the site's own number for the novel. Chapter links hold no slug, so
the browser extension and the reader take the novel from the "novel-link" on
the chapter page instead.

The novel page has everything except the chapter count, which its script asks
from a public feed (WordPress). Chapters are numbered by position, 1 to the
count, whatever number their titles mention.
"""
import re
from typing import Dict, Optional

from bs4 import BeautifulSoup

from scrapers.base import BaseScraper, FetchError, ScraperResult, fetch_html, fetch_json

FEED_URL = "https://chap.heliosarchive.online/wp-json/wp/v2/posts"
NOVEL_CODE = 'id="novel-code"'
_NOVEL_RE = re.compile(r"^(https?://[^/]+)/novel/([^/?#]+)", re.IGNORECASE)


def feed_tag(code: str) -> int:
    """The feed's id for a novel. The site's script works it out like this."""
    return pow(7, int(code), 1999999997)


def novel_code(soup) -> str:
    element = soup.select_one("#novel-code")
    code = element.get_text(strip=True) if element else ""
    return code if code.isdigit() else ""


def latest_from_feed(data) -> Optional[int]:
    """The highest chapter number among the feed's newest chapters."""
    numbers = []
    for item in data if isinstance(data, list) else []:
        fields = item.get("acf") if isinstance(item, dict) else None
        number = str(fields.get("chapter_number") or "") if isinstance(fields, dict) else ""
        if number.isdigit():
            numbers.append(int(number))
    return max(numbers, default=None)


class MvlempyrScraper(BaseScraper):
    """Scraper for https://www.mvlempyr.io"""

    SOURCE_NAME = "mvlempyr"
    DOMAIN_PATTERNS = ["mvlempyr.io"]

    def canonical_page_url(self, url: str) -> str:
        url = (url or "").strip()
        match = _NOVEL_RE.match(url)
        return f"{match.group(1)}/novel/{match.group(2)}" if match else url

    def scrape(self, url: str) -> ScraperResult:
        result = ScraperResult(source_name=self.SOURCE_NAME)
        if not self.can_handle(url):
            result.error_message = "Invalid MVLEMPYR URL"
            return result
        page_url = self.canonical_page_url(url)
        if not _NOVEL_RE.match(page_url):
            result.error_message = "Use the link of the novel's page (mvlempyr.io/novel/...), not of a chapter."
            return result
        try:
            html = fetch_html(page_url, must_contain=NOVEL_CODE)
        except FetchError as e:
            result.error_message = f"Scraping failed: {e}"
            return result

        code = self._parse_soup(BeautifulSoup(html, "html.parser"), page_url, result)
        result.success = bool(result.title)
        if not result.success:
            result.error_message = "Could not extract title from MVLEMPYR."
            return result
        try:
            feed = fetch_json(FEED_URL, {"tags": feed_tag(code), "per_page": 100, "page": 1}, page_url)
            self._apply_latest(result, latest_from_feed(feed))
        except Exception:
            pass   # the rest of the page is still useful
        return result

    @staticmethod
    def _apply_latest(result: ScraperResult, latest: Optional[int]) -> None:
        if latest:
            result.latest_chapter = str(latest)
            result.chapter_list = [str(n) for n in range(1, latest + 1)]
            result.raw_data["chapter_list_source"] = "sequential chapter URLs 1..latest"

    def _parse_soup(self, soup, url: str, result: ScraperResult) -> str:
        """Fill the result from the novel page and return the novel's code."""
        def text(selector):
            element = soup.select_one(selector)
            return element.get_text(" ", strip=True) if element else ""

        code = novel_code(soup)
        result.title = text("h1.novel-title") or text("h1")
        result.author = text(".mobileauthorname")
        result.status = self._normalize_status(text(".novelstatustextmedium") or text(".novelstatustextlarge"))
        synopsis = soup.select_one(".synopsis")
        result.synopsis = synopsis.get_text("\n", strip=True) if synopsis else ""
        cover = soup.select_one("img.novel-image")
        result.cover_url = (cover.get("src") or "") if cover else ""
        genres = []
        for link in soup.select('a.novelpage[href*="/genre/"]'):
            name = link.get_text(strip=True)
            if name and name not in genres:
                genres.append(name)
        result.genres = genres[:5]
        result.raw_data = {"url": url, "novel_code": code}
        return code

    def chapter_links(self, url: str, chapter: str) -> Dict[str, str]:
        """One link is enough: the others differ only in their number."""
        page_url = self.canonical_page_url(url)
        code = novel_code(BeautifulSoup(fetch_html(page_url, must_contain=NOVEL_CODE), "html.parser"))
        if not code:
            return {}
        return {"1": _NOVEL_RE.match(page_url).group(1) + f"/chapter/{code}-1"}
