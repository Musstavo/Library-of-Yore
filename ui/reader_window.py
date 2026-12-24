"""Built-in reader: opens a chapter's own page and shows it as clean text.

Needs the PyQt6-WebEngine package. Import this module only when the reader is
opened, because loading the browser engine is slow.
"""
import json
import threading
import webbrowser
from pathlib import Path

from PyQt6.QtCore import Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QAction, QIcon, QKeySequence
from PyQt6.QtWebEngineCore import (
    QWebEnginePage, QWebEngineProfile, QWebEngineScript, QWebEngineUrlRequestInfo,
    QWebEngineUrlRequestInterceptor
)
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import QLabel, QMainWindow, QSizePolicy, QToolBar, QWidget

from config import APP_DATA_DIR, get_asset_path, load_config, save_config
from ui import theme
from utils import adblock, matching, reading
from utils import chapters as ch

POSITIONS_FILE = APP_DATA_DIR / "reading_positions.json"
ADBLOCK_FILE = APP_DATA_DIR / "adblock.dat"
SCRIPT_FILE = Path(__file__).with_name("reader_script.js")

FONT_SIZES = (14, 36)
WIDTHS = (480, 1400)
CHECK_MS = 300            # how often to look for the chapter text while a page loads
SHOW_PAGE_AFTER = 20      # checks without text before the page itself is shown
STOP_CHECKING_AFTER = 200
SCROLL_CHECK_MS = 2000

_KINDS = {
    QWebEngineUrlRequestInfo.ResourceType.ResourceTypeSubFrame: "sub_frame",
    QWebEngineUrlRequestInfo.ResourceType.ResourceTypeStylesheet: "stylesheet",
    QWebEngineUrlRequestInfo.ResourceType.ResourceTypeScript: "script",
    QWebEngineUrlRequestInfo.ResourceType.ResourceTypeImage: "image",
    QWebEngineUrlRequestInfo.ResourceType.ResourceTypeFontResource: "font",
    QWebEngineUrlRequestInfo.ResourceType.ResourceTypeObject: "object",
    QWebEngineUrlRequestInfo.ResourceType.ResourceTypeMedia: "media",
    QWebEngineUrlRequestInfo.ResourceType.ResourceTypeXhr: "xhr",
    QWebEngineUrlRequestInfo.ResourceType.ResourceTypePing: "ping",
}


def download_filters() -> None:
    """Runs on its own thread. Without a filter list ads just aren't blocked."""
    try:
        adblock.download(ADBLOCK_FILE)
    except Exception:
        pass


class AdInterceptor(QWebEngineUrlRequestInterceptor):
    """Stops requests that match the ad filter list."""

    def __init__(self, blocker, parent=None):
        super().__init__(parent)
        self.blocker = blocker
        self.enabled = True

    def interceptRequest(self, info):
        if not self.enabled:
            return
        kind = info.resourceType()
        if kind == QWebEngineUrlRequestInfo.ResourceType.ResourceTypeMainFrame:
            return
        url = info.requestUrl().toString()
        page_url = info.firstPartyUrl().toString()
        if self.blocker.is_ad(url, page_url, _KINDS.get(kind, "other")):
            info.block(True)


class ReaderPage(QWebEnginePage):
    """A page that stays on the novel's site and opens no other windows."""

    left_site = pyqtSignal(str)

    def __init__(self, profile, parent=None):
        super().__init__(profile, parent)
        self.home = ""

    def acceptNavigationRequest(self, url, kind, is_main_frame):
        if is_main_frame and self.home and url.scheme() in ("http", "https"):
            if not reading.same_site(url.toString(), self.home):
                self.left_site.emit(url.host())
                return False
        return super().acceptNavigationRequest(url, kind, is_main_frame)

    def javaScriptConsoleMessage(self, level, message, line, source):
        pass   # the sites' own warnings would fill the terminal


class ReaderWindow(QMainWindow):
    """One window that shows one novel at a time."""

    progress_changed = pyqtSignal(str, str)   # novel_id, chapter

    def __init__(self, repo, parent=None):
        super().__init__(parent)
        self.repo = repo
        self.novel_id = None
        self.chapter = None
        self.scroll = 0.0
        self.restore_scroll = 0.0
        self.page_url = ""         # the page whose chapter is open
        self.checks = 0
        self.closing = False
        self.filter_thread = None
        self.positions = reading.ReadingPositions(POSITIONS_FILE)

        cfg = load_config()
        self.font_size = _limit(cfg.get("reader_font_size"), 20, FONT_SIZES)
        self.text_width = _limit(cfg.get("reader_width"), 760, WIDTHS)

        self.setWindowIcon(QIcon(get_asset_path("logo.ico")))
        self.resize(1100, 900)
        self._build_browser(bool(cfg.get("reader_block_ads", True)))
        self._build_toolbar(cfg)
        self.setStyleSheet(theme.main_window_stylesheet() + f"""
            QToolBar {{ background: {theme.BG_SURFACE}; border: none; padding: 4px; spacing: 4px; }}
            QToolButton {{ color: {theme.TEXT_PRIMARY}; padding: 5px 9px; border-radius: 5px; }}
            QToolButton:hover {{ background: {theme.BG_SURFACE_3}; }}
            QToolButton:checked {{ color: {theme.ACCENT}; background: {theme.BG_SURFACE_3}; }}
            QToolButton:disabled {{ color: {theme.TEXT_MUTED}; }}
        """)

        self.check_timer = QTimer(self)
        self.check_timer.setInterval(CHECK_MS)
        self.check_timer.timeout.connect(self._check_page)
        self.scroll_timer = QTimer(self)
        self.scroll_timer.setInterval(SCROLL_CHECK_MS)
        self.scroll_timer.timeout.connect(self._read_scroll)
        self.scroll_timer.timeout.connect(self._load_new_filters)
        self.scroll_timer.start()

    def _build_browser(self, block_ads: bool):
        self.blocker = adblock.Blocker()
        self.blocker.load(ADBLOCK_FILE)
        self.interceptor = AdInterceptor(self.blocker, self)
        self.interceptor.enabled = block_ads

        self.profile = QWebEngineProfile("LibraryOfYore", self)
        self.profile.setPersistentStoragePath(str(APP_DATA_DIR / "reader"))
        self.profile.setUrlRequestInterceptor(self.interceptor)

        script = QWebEngineScript()
        script.setName("loy-reader")
        script.setSourceCode(SCRIPT_FILE.read_text(encoding="utf-8"))
        script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
        script.setWorldId(QWebEngineScript.ScriptWorldId.ApplicationWorld)
        self.profile.scripts().insert(script)

        self.view = QWebEngineView(self)
        self.page = ReaderPage(self.profile, self.view)
        self.page.setBackgroundColor(Qt.GlobalColor.black)
        self.view.setPage(self.page)
        self.setCentralWidget(self.view)
        self.page.urlChanged.connect(self._page_changed)
        self.page.loadFinished.connect(self._page_loaded)
        self.page.left_site.connect(self._show_blocked_link)

        # Covers the page until its text is ready, so ads don't flash up
        self.cover = QLabel("Loading chapter\u2026", self.view)
        self.cover.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.cover.setStyleSheet(f"background: {theme.BG_BASE}; color: {theme.TEXT_MUTED}; font-size: 15px;")
        self.cover.hide()

    def _add_action(self, bar, text, slot, tip, keys=None):
        action = QAction(text, self)
        action.triggered.connect(lambda checked=False: slot())
        action.setToolTip(tip)
        if keys:
            action.setShortcut(QKeySequence(keys))
        bar.addAction(action)
        return action

    def _add_switch(self, bar, text, checked, slot, tip):
        action = QAction(text, self)
        action.setCheckable(True)
        action.setChecked(checked)
        action.toggled.connect(slot)
        action.setToolTip(tip)
        bar.addAction(action)
        return action

    def _build_toolbar(self, cfg: dict):
        bar = QToolBar()
        bar.setMovable(False)
        bar.setContextMenuPolicy(Qt.ContextMenuPolicy.PreventContextMenu)
        self.addToolBar(bar)
        self._add_action(bar, "\u2039 Previous", self.go_previous, "Previous chapter (Alt+Left)", "Alt+Left")
        self._add_action(bar, "Next \u203a", self.go_next, "Next chapter (Alt+Right)", "Alt+Right")
        bar.addSeparator()
        self.reader_action = self._add_switch(
            bar, "Reader mode", bool(cfg.get("reader_mode", True)), self._set_reader_mode,
            "Show only the chapter text. Turn off to see the site's own page")
        self._add_action(bar, "A\u2212", lambda: self._change_font(-1), "Smaller text (Ctrl+-)", "Ctrl+-")
        self._add_action(bar, "A+", lambda: self._change_font(1), "Larger text (Ctrl+=)", "Ctrl+=")
        self._add_action(bar, "Narrower", lambda: self._change_width(-80), "Narrower text column")
        self._add_action(bar, "Wider", lambda: self._change_width(80), "Wider text column")
        bar.addSeparator()
        self.ads_action = self._add_switch(
            bar, "Block ads", self.interceptor.enabled, self._set_block_ads,
            "Block ads on the site's pages")
        if not adblock.available():
            self.ads_action.setChecked(False)
            self.ads_action.setEnabled(False)
            self.ads_action.setToolTip("Needs the adblock package: pip install adblock")
        self._add_action(bar, "Open in browser", self._open_in_browser, "Open this page in your web browser")

        space = QWidget()
        space.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        bar.addWidget(space)
        self.chapter_label = QLabel()
        self.chapter_label.setStyleSheet(f"color: {theme.TEXT_SECONDARY}; padding: 0 8px;")
        bar.addWidget(self.chapter_label)
        self.progress_action = self._add_action(
            bar, "Set as my progress", self._set_progress, "Save this chapter as where you are")
        self.progress_action.setVisible(False)

    # Opening pages

    def open_novel(self, novel):
        """Show a novel, continuing where you stopped."""
        self._save_position()
        self.novel_id = novel._id
        self.chapter = None
        self.page_url = ""
        self.setWindowTitle(novel.title)
        self.chapter_label.setText("")
        self.progress_action.setVisible(False)
        self._update_filters()

        url, scroll = reading.start_link(novel, self.positions.get(novel._id))
        self.page.home = novel.source_url
        self.restore_scroll = scroll
        self.view.setUrl(QUrl(url))

    def _page_changed(self, url):
        if self.closing or url.scheme() not in ("http", "https"):
            return
        if _same_page(url.toString(), self.page_url):
            return
        self._save_position()
        self.chapter = None
        self.scroll = 0.0
        self.page_url = ""
        self.progress_action.setVisible(False)
        self.chapter_label.setText("Loading\u2026")
        self.checks = 0
        if self.reader_action.isChecked():
            self._show_cover()
        self.check_timer.start()

    def _page_loaded(self, ok):
        if not ok and not self.closing and not self.page_url:
            self.cover.hide()
            self.statusBar().showMessage("The page didn't finish loading. Check your connection.", 8000)

    def _check_page(self):
        self.checks += 1
        if self.checks == SHOW_PAGE_AFTER:
            # No text yet: the page may be asking something, so show it
            self.cover.hide()
        if self.checks > STOP_CHECKING_AFTER:
            self.check_timer.stop()
            self.cover.hide()
            return
        self._run_update()

    def _run_update(self):
        url = self.page.url().toString()
        selectors = []
        if self.interceptor.enabled:
            selectors = self.blocker.hidden_selectors(url)
        options = {
            "readerMode": self.reader_action.isChecked(),
            "fontSize": self.font_size,
            "width": self.text_width,
            "background": theme.BG_BASE,
            "color": "#d5d7db",
            "accent": theme.ACCENT,
            "scrollbar": theme.BORDER_STRONG,
            "selectors": selectors,
        }
        self._run_script("window.loyReader ? loyReader.update(" + json.dumps(options) + ") : null",
                         self._page_checked)

    def _page_checked(self, result):
        if self.closing or not result:
            return
        # An answer from the page being left must not count for the new one
        if not _same_page(result["url"], self.page.url().toString()):
            return
        if not result["hasText"]:
            return
        self.check_timer.stop()
        self.cover.hide()
        if self.page_url:
            return
        self.page_url = result["url"]
        if self.restore_scroll > 0:
            self._run_script("loyReader.scrollTo(" + json.dumps(self.restore_scroll) + ")")
            self.scroll = self.restore_scroll
        self.restore_scroll = 0.0
        self._chapter_opened(result["url"], result["title"])

    # Progress

    def _chapter_opened(self, url: str, title: str):
        novel = self.repo.get_by_id(self.novel_id)
        if novel is None:
            return
        chapter, ambiguous = reading.chapter_from_page(url, title)
        if chapter is None or matching._find_by_url([novel], url) is None:
            self.chapter_label.setText("")
            return
        chapter = ch.resolve_reported(chapter, ambiguous, novel.chapter_list)
        self.chapter = chapter
        self._save_position()

        # Going on to the next chapter counts as reading. A jump doesn't, so
        # looking at the last chapter can't lose your place.
        if chapter == novel.next_chapter and not novel.is_up_to_date:
            self.repo.advance_progress(self.novel_id, chapter)
            self.progress_changed.emit(self.novel_id, chapter)
        self._show_progress()

    def _show_progress(self):
        novel = self.repo.get_by_id(self.novel_id)
        if novel is None or self.chapter is None:
            return
        text = "Chapter " + self.chapter
        if novel.latest_chapter:
            text += " / " + novel.latest_chapter
        is_current = novel.current_chapter == self.chapter
        if not is_current and novel.current_chapter is not None:
            text += "  (your progress: " + novel.current_chapter + ")"
        self.chapter_label.setText(text)
        self.progress_action.setVisible(not is_current)

    def _set_progress(self):
        if self.chapter is None:
            return
        self.repo.update_chapter_progress(self.novel_id, self.chapter)
        self.progress_changed.emit(self.novel_id, self.chapter)
        self._show_progress()

    # Position in the chapter

    def _read_scroll(self):
        if self.page_url and self.isVisible():
            self._run_script("window.loyReader ? loyReader.scroll() : null", self._scroll_read)

    def _scroll_read(self, result):
        if result and _same_page(result["url"], self.page_url):
            self.scroll = float(result["scroll"])

    def _save_position(self):
        if self.novel_id and self.chapter and self.page_url:
            self.positions.save(self.novel_id, self.page_url, self.chapter, self.scroll)

    # Toolbar

    def go_next(self):
        self._follow("next")

    def go_previous(self):
        self._follow("previous")

    def _follow(self, direction: str):
        def answered(found):
            if not found and not self.closing:
                self._open_neighbour(direction)
        self._run_script("window.loyReader ? loyReader.follow(" + json.dumps(direction) + ") : false", answered)

    def _open_neighbour(self, direction: str):
        """Without a link on the page, work the next chapter's link out."""
        novel = self.repo.get_by_id(self.novel_id)
        url = ""
        if novel is not None and self.chapter is not None and self.chapter.isdigit():
            number = int(self.chapter) + 1
            if direction == "previous":
                number = int(self.chapter) - 1
            last = novel.latest_chapter
            if number >= 1 and (last is None or not ch.is_newer(str(number), last)):
                url = reading.chapter_url(novel.source_url, str(number))
        if url:
            self.view.setUrl(QUrl(url))
        else:
            self.statusBar().showMessage(f"There's no {direction} chapter link on this page.", 5000)

    def _set_reader_mode(self, enabled: bool):
        _save_setting("reader_mode", enabled)
        self._run_update()

    def _set_block_ads(self, enabled: bool):
        _save_setting("reader_block_ads", enabled)
        self.interceptor.enabled = enabled
        self._update_filters()
        self.view.reload()

    def _change_font(self, step: int):
        self.font_size = _limit(self.font_size + step, 20, FONT_SIZES)
        _save_setting("reader_font_size", self.font_size)
        self._run_update()

    def _change_width(self, step: int):
        self.text_width = _limit(self.text_width + step, 760, WIDTHS)
        _save_setting("reader_width", self.text_width)
        self._run_update()

    def _open_in_browser(self):
        webbrowser.open(self.page.url().toString())

    def _show_blocked_link(self, host: str):
        self.statusBar().showMessage(f"Stopped the page from opening {host}", 5000)

    # Ad filters

    def _update_filters(self):
        if not self.interceptor.enabled or not adblock.available():
            return
        if self.filter_thread is not None or not adblock.needs_update(ADBLOCK_FILE):
            return
        self.filter_thread = threading.Thread(target=download_filters, daemon=True)
        self.filter_thread.start()

    def _load_new_filters(self):
        if self.filter_thread is not None and not self.filter_thread.is_alive():
            self.filter_thread = None
            self.blocker.load(ADBLOCK_FILE)

    # Window

    def _run_script(self, code: str, callback=None):
        world = QWebEngineScript.ScriptWorldId.ApplicationWorld.value
        if callback is None:
            self.page.runJavaScript(code, world)
        else:
            self.page.runJavaScript(code, world, callback)

    def _show_cover(self):
        self.cover.setGeometry(self.view.rect())
        self.cover.show()
        self.cover.raise_()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.cover.setGeometry(self.view.rect())

    def closeEvent(self, event):
        self.closing = True
        self.check_timer.stop()
        self.scroll_timer.stop()
        self._save_position()
        # The page has to go before its profile
        self.view.setPage(None)
        self.page.deleteLater()
        event.accept()
        self.deleteLater()


def _limit(value, default: int, limits: tuple) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        number = default
    return max(limits[0], min(limits[1], number))


def _save_setting(key: str, value) -> None:
    cfg = load_config()
    cfg[key] = value
    save_config(cfg)


def _same_page(first: str, second: str) -> bool:
    return first.split("#")[0] == second.split("#")[0]
