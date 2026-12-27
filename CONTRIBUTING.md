# Contributing to Library of Yore

Thank you for your interest in contributing!

## How to Contribute

### Reporting Bugs

1. Check if the issue already exists
2. Open a new issue with:
   - Clear title
   - Steps to reproduce
   - Expected vs actual behavior
   - Screenshots if applicable
   - Windows version and app version

### Suggesting Features

1. Open a GitHub Discussion or Issue
2. Describe the feature and why it would be useful
3. Mockups or examples are welcome

### Code Contributions

1. Fork the repository
2. Create a feature branch: `git checkout -b feature/my-feature`
3. Make your changes
4. Test locally: `python main.py`, and run the test suite: `pip install pytest`, then `python -m pytest tests`
5. Commit with clear messages
6. Push and open a Pull Request

### Matching and Duplicates

`utils/matching.py` decides which saved entry a URL or title belongs to. Use `find_duplicate()` anywhere a new entry is created (the add dialog, the importer and the extension's `/add` endpoint all do), so the same series can't be added twice.

### Versioning and Releases

`config.APP_VERSION` is the source of truth; `python tools/check_version.py` (run by CI) fails if the extension manifest, `installer.iss`, the README badge, the manual or the changelog disagree. The app's update check reads GitHub's *latest* release, so tag releases `vX.Y.Z`, mark the newest one **Latest**, and attach `LibraryOfYore_Setup.exe` with exactly that name. On Windows, double-clicking `build_release.bat` makes every file for the release, with those names, in the `release\` folder.

### Code Style

- Follow PEP 8
- Use type hints where practical
- Add docstrings to public functions
- Keep UI code separate from business logic

### Adding a New Scraper

To add support for a new novel site:

1. Create `scrapers/yoursite.py`
2. Inherit from `BaseScraper`
3. Implement `scrape(self, url) -> ScraperResult`. Load pages with `fetch_html()` / `fetch_json()` from `scrapers/base.py`: they try a plain request first and fall back to a real browser (Edge, Chrome or Playwright's Chromium) when a site blocks it
4. Add to `scrapers/__init__.py` factory, and add `scrapers.yoursite` to `COMMON_HIDDEN_IMPORTS` in `build.py` (the batch files use that list too)
5. Chapter numbers are strings, never floats: set `result.latest_chapter` with `utils.chapters.parse_chapter(...)` (e.g. `"621"`, `"2.5"`). If a site's chapters start again at 1 in each book, make them with `utils.chapters.book_chapter("Book", 3, "17")`. Text for the user always goes through `chapters.display()` or `chapters.named()`, which show that as "Book 3 Ch. 17"
6. If the site lists every chapter, also fill `result.chapter_list` (and `result.locked_list` for paid chapters) so progress follows the real list. For a manga site, set `result.content_type = "manga"` and add the site's `SOURCE_NAME` to `TYPE_AWARE_SOURCES` in `database/models.py` (that lets a refresh correct the entry's type). `scrapers/flamecomics.py` is the reference for a full chapter list, `scrapers/mangafire.py` for a site where only the newest chapter is trusted
7. If a site fills its content in with JavaScript, pass a `ready` check to `fetch_html` (see `scrapers/mangafire.py`) so a plain response that only holds the page shell is retried in the browser. Add tests in `tests/` using a saved copy of a real page (`tools/capture_mangafire.py` shows how to capture one), and test with real URLs. Don't guess a page's markup: if a field can't be checked, leave it empty rather than risk overwriting good data on refresh
8. For live tracking, add a detector for the site in the browser extension's `content.js` (a chapter detector in `DETECTORS` and a series-page detector in `SERIES_DETECTORS`, which powers **Add to Library**), its domain to `manifest.json` (both the bare and `www.` match patterns), `SUPPORTED_HOSTS` in `background.js` and the site list in `popup.html` (`tests/test_mangafire.py` fails if one is missed). If the site changes chapters without reloading the page (like Flame Comics), the existing watcher in `content.js` already handles that. If chapter URLs carry only an internal id rather than the chapter number (like MangaFire's `/chapter/8205410`), identify the series from the URL and read the number from the page, skipping a stale value right after navigation; `tests/test_extension_detector.py` and `tests/test_extension_v240.py` run the detectors and the background script under Node with scripted pages
9. If the site offers a library export, teach `utils/importing.py` to recognise it (by its structure, not its file name) and, if the export has no links, give the scraper a `find_series_url(title)` that returns `(series URL, ScraperResult or None)` and add the site to `LINKLESS_SITES` and `scrapers.novelfire.linkless_resolver`. Only accept a page whose title matches exactly (`utils.importing.titles_match`); a wrong link is worse than none. Test with a small made-up file in the export's format, never someone's real list
10. For novels, check that the built-in reader opens the site's chapters. If a chapter's link can't be worked out from its number, give the scraper a `chapter_links(url, chapter)` that returns `{chapter: link}` and add the domain to `LOOKUP_SITES` in `utils/reading.py`

Example:

```python
from scrapers.base import BaseScraper, ScraperResult
from utils.chapters import parse_chapter

class MySiteScraper(BaseScraper):
    SOURCE_NAME = "mysite"
    DOMAIN_PATTERNS = ["mysite.com", "mysite.net"]

    def scrape(self, url: str) -> ScraperResult:
        result = ScraperResult(source_name=self.SOURCE_NAME)
        # ... scraping logic ...
        result.latest_chapter = parse_chapter("621")   # a string, e.g. "621" or "2.5"
        result.success = True
        return result
```

## Development Setup

See [README.md](README.md) for full setup instructions.

## Questions?

Open a GitHub Discussion.
