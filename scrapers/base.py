"""Base scraper interface and shared utilities."""
import re
import threading
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional
from datetime import datetime
from urllib.parse import urlparse

from utils import chapters


@dataclass
class ScraperResult:
    """Normalized result from any scraper."""
    title: str = ""
    author: str = ""
    cover_url: str = ""
    synopsis: str = ""
    # Highest chapter number the site lists, as a canonical chapter string
    # ("755", "16.5"); None if it couldn't be found. Before v2.1.0 this was
    # "total_chapters", an int that was sometimes a count and sometimes a
    # chapter number.
    latest_chapter: Optional[str] = None
    # Every chapter number the site lists, ascending (only scrapers that can
    # read the real list fill these in; the rest leave them empty).
    chapter_list: List[str] = field(default_factory=list)
    locked_list: List[str] = field(default_factory=list)
    # True when the scraper really knows which chapters are locked, so an
    # empty locked_list means "none locked" (Wuxiaworld, Flame). Without it an
    # empty list only means "not known". Since 2.4.0: before, chapters that
    # turned free stayed counted as locked forever on Wuxiaworld novels
    # without a full chapter list.
    locked_known: bool = False
    content_type: str = "novel"      # "novel" or "manga"
    status: str = "ongoing"          # ongoing, completed, hiatus
    genres: List[str] = field(default_factory=list)
    source_name: str = ""
    success: bool = False
    error_message: str = ""
    raw_data: dict = field(default_factory=dict)


# A chapter *label* such as "Chapter 12", "Ch. 45.5" or "Chapter 220 - Side
# Story". Anchored at the start so "Extra Chapter 3", "Prologue", "Epilogue 2"
# and titles that merely contain numbers ("Night (4)") never count.
_LABEL_RE = re.compile(r"^\s*(?:chapter|ch\.?)\s*(\d+(?:\.\d+)?)(?!\d)(?!\.\d)", re.IGNORECASE)

# "Latest Chapter: 755", "Latest release: Ch. 45.5"
_LATEST_RE = re.compile(
    r"\blatest\s*(?:release|update)?\s*[:\-]?\s*(?:chapter|ch\.?)\s*[:\-#]?\s*(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?(?![\d])",
    re.IGNORECASE,
)
# "756 Chapters", "1,234 chapters" (plural, whole word)
_COUNT_RE = re.compile(r"\b(\d{1,3}(?:,\d{3})+|\d+)\s*chapters\b", re.IGNORECASE)


def parse_chapter_label(label: str) -> Optional[str]:
    """Chapter number from a single chapter label, or None if the label
    isn't a plain numbered chapter."""
    m = _LABEL_RE.match(label or "")
    return chapters.parse_chapter(m.group(1)) if m else None


def latest_from_labels(labels) -> Optional[str]:
    """Highest numbered chapter among chapter labels, regardless of whether
    the page lists them newest-first or oldest-first."""
    nums = [c for c in (parse_chapter_label(t) for t in labels) if c is not None]
    return max(nums, key=chapters.key) if nums else None


class BaseScraper:
    """Abstract base for all novel site scrapers."""

    SOURCE_NAME = "unknown"
    DOMAIN_PATTERNS = []

    def can_handle(self, url: str) -> bool:
        """Check if this scraper supports the given URL.

        Matches the URL's hostname, never the whole URL string: before v2.3.1
        a URL such as https://novelfire.net.evil.example/... was treated as
        Novelfire because the domain appeared somewhere in the text.
        """
        try:
            host = (urlparse(url).hostname or "").lower().rstrip(".")
        except ValueError:
            return False
        if not host:
            return False
        return any(host == pat or host.endswith("." + pat)
                   for pat in (p.lower() for p in self.DOMAIN_PATTERNS))

    def canonical_page_url(self, url: str) -> str:
        """The site's page URL for any novel/chapter link, so a chapter link
        saved as an entry's Source URL can't stop future URL matching.
        Scrapers override this; the default keeps the URL as typed."""
        return (url or "").strip()

    def chapter_links(self, url: str, chapter: str) -> Dict[str, str]:
        """{chapter number: link} for the reader's chapter box, asked from the
        site. Only for sites whose links can't be worked out from the novel's
        own link. It must include the wanted chapter if the site has it, or any
        chapter if utils.reading.chapter_url can take the rest from that.
        Raises FetchError when the site can't be reached."""
        return {}

    def scrape(self, url: str) -> ScraperResult:
        """Main entry point. Override in subclasses."""
        raise NotImplementedError

    def _extract_chapter_number(self, text: str) -> Optional[str]:
        """Best-effort latest chapter from a page's flattened text, for sites
        without a readable chapter list. In order: an explicit "Latest ...
        Chapter N" (decimals kept), then an "N Chapters" count, else nothing
        rather than a guess."""
        if not text:
            return None
        m = _LATEST_RE.search(text)
        if m:
            return chapters.parse_chapter(m.group(1).replace(",", "") + (m.group(2) or ""))
        m = _COUNT_RE.search(text)
        if m:
            return chapters.parse_chapter(m.group(1).replace(",", ""))
        return None
    def _normalize_status(self, text: str) -> str:
        """Map various status strings to canonical values.

        Returns "" when the page says nothing or something unrecognised: an
        empty site status is left alone by apply_site_status, whereas a guess
        of "ongoing" could flip a novel the user marked Hiatus (fixed 2.3.1).
        """
        if not text:
            return ""
        t = text.lower()
        if any(w in t for w in ["complete", "finished", "ended"]):
            return "completed"
        if any(w in t for w in ["hiatus", "paused", "on hold"]):
            return "hiatus"
        if any(w in t for w in ["drop", "cancel"]):
            return "dropped"
        if any(w in t for w in ["ongoing", "releasing", "active", "upcoming"]):
            return "ongoing"
        return ""


# Fetching, with a real-browser fallback
#
# Every scraper fetches through these helpers (since v2.2.0). They try a plain
# HTTP request first (fast, no browser needed) and, if the site blocks it or
# answers with a bot-check page (e.g. Cloudflare's "Just a moment..."), load
# the page in a headless Chromium via Playwright instead, which passes those
# checks the way a normal browser does.

_BLOCK_MARKERS = (
    "Just a moment...",
    "cf-browser-verification",
    "challenges.cloudflare.com",
    "Attention Required! | Cloudflare",
    "Enable JavaScript and cookies to continue",
)


class FetchError(Exception):
    """A page couldn't be loaded, even through the browser fallback."""


def looks_blocked(text: str) -> bool:
    head = (text or "")[:20000]
    return any(marker in head for marker in _BLOCK_MARKERS)


def _request_headers(referer: Optional[str] = None) -> dict:
    from config import USER_AGENT
    headers = {
        "User-Agent": USER_AGENT,
        "Accept-Language": "en-US,en;q=0.9",
    }
    if referer:
        headers["Referer"] = referer
    return headers


def fetch_html(url: str, must_contain: Optional[str] = None, use_browser_fallback: bool = True,
               ready: Optional[Callable[[str], bool]] = None) -> str:
    """Return a page's HTML. `must_contain` is a marker the real page always
    has (e.g. "__NEXT_DATA__"); a response without it counts as blocked.

    `ready` is for pages whose content is filled in by JavaScript: a function that
    says whether this HTML already holds what the caller needs. A plain request
    that isn't ready is retried in the browser, which waits for it; if the browser
    loads the page but it never becomes ready, what rendered is returned anyway.
    """
    import requests
    from config import REQUEST_TIMEOUT

    try:
        resp = requests.get(url, headers=_request_headers(), timeout=REQUEST_TIMEOUT)
        if resp.status_code < 400 and not looks_blocked(resp.text) \
                and (must_contain is None or must_contain in resp.text):
            if ready is None or ready(resp.text):
                return resp.text
            problem = "the page's content is filled in by JavaScript"
        else:
            problem = f"HTTP {resp.status_code}" if resp.status_code >= 400 else "bot check / unexpected page"
    except Exception as e:  # network error, timeout, TLS, ...
        problem = str(e)

    if not use_browser_fallback:
        raise FetchError(f"Couldn't load {url}: {problem}")
    if ready is None:
        return _browser_fetch(url, must_contain)
    return _browser_fetch(url, must_contain, ready=ready)


def _launch_browser(p):
    """Start a headless browser: Microsoft Edge (installed on every Windows
    10/11 PC), then Google Chrome, then Playwright's own Chromium if someone
    ran `playwright install chromium`. The packaged .exe doesn't ship a
    browser of its own, so the installed ones come first."""
    errors = []
    for options in ({"channel": "msedge"}, {"channel": "chrome"}, {}):
        try:
            return p.chromium.launch(headless=True, **options)
        except Exception as e:
            errors.append(f"{options.get('channel', 'playwright chromium')}: {str(e).splitlines()[0]}")
    raise FetchError(
        "No browser available for sites that block plain requests. Install Microsoft Edge "
        "or Google Chrome (or run `playwright install chromium`). Details: " + "; ".join(errors)
    )


# One browser for a whole batch (since 2.4.0)
#
# Starting a headless browser takes seconds. Code that loads many pages in a
# row (the startup refresh, a library import) wraps its loop in
# browser_session(); every browser fetch on that thread then reuses one
# browser, started the first time a page actually needs it and closed when
# the batch ends. Outside a session each fetch starts and closes its own, as
# before. Playwright's sync API is tied to the thread that started it, hence
# the thread-local.

_session = threading.local()


class browser_session:
    """Context manager: browser fetches on this thread share one browser."""

    def __enter__(self):
        _session.depth = getattr(_session, "depth", 0) + 1
        return self

    def __exit__(self, *exc):
        _session.depth -= 1
        if _session.depth <= 0:
            _close_shared_browser()
        return False


def _close_shared_browser():
    browser = getattr(_session, "browser", None)
    manager = getattr(_session, "manager", None)
    _session.browser = None
    _session.manager = None
    try:
        if browser is not None:
            browser.close()
    except Exception:
        pass
    try:
        if manager is not None:
            manager.__exit__(None, None, None)
    except Exception:
        pass


def _shared_browser():
    """The session's browser (started on first use), or None outside a session."""
    if getattr(_session, "depth", 0) <= 0:
        return None
    if getattr(_session, "browser", None) is None:
        from playwright.sync_api import sync_playwright
        manager = sync_playwright()
        p = manager.__enter__()
        try:
            _session.browser = _launch_browser(p)
        except BaseException:
            manager.__exit__(None, None, None)
            raise
        _session.manager = manager
    return _session.browser


def _load_in(browser, url, must_contain, json_url, ready):
    """Load `url` in a fresh context of `browser` (see _browser_fetch)."""
    from config import REQUEST_TIMEOUT, USER_AGENT
    context = browser.new_context(user_agent=USER_AGENT)
    try:
        page = context.new_page()
        page.goto(url, wait_until="domcontentloaded", timeout=REQUEST_TIMEOUT * 1000)
        # Give a bot check up to ~15 s to clear itself
        for _ in range(15):
            html = page.content()
            loaded = not looks_blocked(html) and (must_contain is None or must_contain in html)
            if loaded and (ready is None or ready(html)):
                break
            page.wait_for_timeout(1000)
        else:
            # Never became `ready` but did load (e.g. a series with a single chapter):
            # use what rendered. A page that never got past the bot check is an error.
            html = page.content()
            if ready is None or looks_blocked(html) \
                    or not (must_contain is None or must_contain in html):
                raise FetchError(f"{url} kept showing a bot check in the browser too")
        if json_url:
            return page.evaluate(
                "async (u) => { const r = await fetch(u, {credentials: 'include'}); return await r.text(); }",
                json_url,
            )
        return html
    finally:
        try:
            context.close()
        except Exception:
            pass


def _browser_fetch(url: str, must_contain: Optional[str] = None, json_url: Optional[str] = None,
                   ready: Optional[Callable[[str], bool]] = None):
    """Load `url` in headless Chromium. Returns the page HTML, or, when
    `json_url` is given, the text of fetching json_url from inside that page
    (so it carries the same cookies the page earned)."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as e:
        raise FetchError(f"Site blocked the request and the browser fallback isn't available ({e})")

    try:
        shared = _shared_browser()
    except FetchError:
        raise
    except Exception:
        shared = None          # couldn't start one: fall back to a one-off browser below
    if shared is not None:
        try:
            return _load_in(shared, url, must_contain, json_url, ready)
        except FetchError:
            raise
        except Exception as e:
            _close_shared_browser()      # it may have crashed; the next page starts a new one
            raise FetchError(f"Browser fallback failed for {url}: {e}")

    try:
        with sync_playwright() as p:
            browser = _launch_browser(p)
            try:
                return _load_in(browser, url, must_contain, json_url, ready)
            finally:
                browser.close()
    except FetchError:
        raise
    except Exception as e:
        raise FetchError(f"Browser fallback failed for {url}: {e}")


def fetch_json(url: str, params: dict, page_url: str):
    """GET a JSON endpoint; falls back to calling it from inside the site's
    own page in the browser if the plain request is blocked."""
    import json as _json
    import requests
    from urllib.parse import urlencode
    from config import REQUEST_TIMEOUT

    full_url = url + ("&" if "?" in url else "?") + urlencode(params)
    try:
        resp = requests.get(full_url, headers=_request_headers(referer=page_url), timeout=REQUEST_TIMEOUT)
        if resp.status_code < 400 and not looks_blocked(resp.text):
            return resp.json()
    except Exception:
        pass
    return _json.loads(_browser_fetch(page_url, json_url=full_url))
