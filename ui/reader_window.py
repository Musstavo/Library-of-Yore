"""Built-in reader: opens a chapter's own page and shows its text.

There are two pages. The site's page is loaded as in any browser. In reader
mode it stays hidden, and the chapter's text is copied to a second page that
runs none of the site's scripts, so nothing the site adds can cover the text.

Needs the PyQt6-WebEngine package. Import this module only when the reader is
opened, because loading the browser engine is slow.
"""
import html
import json
import os
import threading
import webbrowser
from pathlib import Path

from PyQt6.QtCore import Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QAction, QActionGroup, QColor, QIcon, QKeySequence
from PyQt6.QtWebEngineCore import (
    QWebEnginePage, QWebEngineProfile, QWebEngineScript, QWebEngineSettings,
    QWebEngineUrlRequestInfo, QWebEngineUrlRequestInterceptor
)
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import (
    QApplication, QLabel, QMainWindow, QMenu, QSizePolicy, QStackedWidget, QToolBar, QToolButton, QWidget
)

from config import APP_DATA_DIR, get_asset_path, load_config, save_config
from ui import theme
from utils import adblock, matching, reading
from utils import chapters as ch

POSITIONS_FILE = APP_DATA_DIR / "reading_positions.json"
ADBLOCK_FILE = APP_DATA_DIR / "adblock.dat"
SCRIPT_FILE = Path(__file__).with_name("reader_script.js")

FONT_SIZES = (14, 36)
WIDTHS = (480, 1400)
DEFAULT_FONT_SIZE = 20
DEFAULT_WIDTH = 760
CHECK_MS = 300            # how often to look for the chapter text while a page loads
NOT_A_CHAPTER_AFTER = 4   # checks before a page without a chapter number is shown
SHOW_PAGE_AFTER = 20      # checks without text before the page itself is shown
STOP_CHECKING_AFTER = 200
SCROLL_CHECK_MS = 2000

# name: (background, text, title)
THEMES = {
    "Night": ("#12141a", "#d5d7db", "#d8b04a"),
    "Black": ("#000000", "#b9bdc5", "#d8b04a"),
    "Nord": ("#2e3440", "#d8dee9", "#88c0d0"),
    "Forest": ("#17211b", "#cbd6cb", "#8fbf8a"),
    "Plum": ("#1f1a26", "#d8cfe2", "#c39ae0"),
    "Sepia": ("#f1e7d0", "#45371f", "#8a4413"),
    "Paper": ("#fafaf7", "#2a2a2a", "#7a5200"),
}
DEFAULT_THEME = "Night"

# How quickly the page catches up with the wheel: a lower number glides longer
SCROLLING = {"Quick": 22, "Smooth": 13, "Extra smooth": 8}
DEFAULT_SCROLLING = "Smooth"

TEXT_PAGE = """<!doctype html>
<html><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy"
      content="default-src 'none'; img-src https:; style-src 'unsafe-inline'">
<style>
:root {{ {variables} }}
html {{ background: var(--background); scrollbar-color: var(--scrollbar) var(--background); }}
body {{ max-width: var(--width); margin: 0 auto; padding: 48px 24px 120px; color: var(--text);
       font-family: serif; font-size: var(--size); line-height: 1.75; overflow-wrap: break-word; }}
h1.chapter {{ color: var(--title); font-size: 1.4em; font-weight: 500; line-height: 1.4; margin: 0 0 1.6em; }}
p {{ margin: 0 0 1.1em; }}
img {{ max-width: 100%; }}
td, th {{ border: 1px solid var(--scrollbar); padding: 4px 10px; }}
table {{ border-collapse: collapse; margin: 0 0 1.1em; }}
</style></head>
<body><h1 class="chapter">{heading}</h1>{chapter}</body></html>"""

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


def allow_fast_screens() -> None:
    """Let the browser engine draw faster than 60 times a second.

    Qt's engine stays at 60 even on a 144 Hz screen, which makes scrolling look
    rough. This has to run before the first page is created. Nothing changes
    on 60 Hz screens.
    """
    fastest = 0.0
    for screen in QApplication.screens():
        fastest = max(fastest, screen.refreshRate())
    flag = "--disable-frame-rate-limit"
    flags = os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", "")
    if fastest > 65 and flag not in flags:
        os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = (flags + " " + flag).strip()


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
        self.loading = False
        self.checks = 0
        self.closing = False
        self.filter_thread = None
        self.positions = reading.ReadingPositions(POSITIONS_FILE)

        cfg = load_config()
        self.font_size = _limit(cfg.get("reader_font_size"), DEFAULT_FONT_SIZE, FONT_SIZES)
        self.text_width = _limit(cfg.get("reader_width"), DEFAULT_WIDTH, WIDTHS)
        self.theme_name = cfg.get("reader_theme")
        if self.theme_name not in THEMES:
            self.theme_name = DEFAULT_THEME
        self.scrolling = cfg.get("reader_scrolling")
        if self.scrolling not in SCROLLING:
            self.scrolling = DEFAULT_SCROLLING

        self.setWindowIcon(QIcon(get_asset_path("logo.ico")))
        self.resize(1100, 900)
        allow_fast_screens()
        self._build_browser(bool(cfg.get("reader_block_ads", True)))
        self._build_toolbar(cfg)
        self.setStyleSheet(theme.main_window_stylesheet() + f"""
            QToolBar {{ background: {theme.BG_SURFACE}; border: none; padding: 4px; spacing: 4px; }}
            QToolButton {{ color: {theme.TEXT_PRIMARY}; padding: 5px 9px; border-radius: 5px; }}
            QToolButton:hover {{ background: {theme.BG_SURFACE_3}; }}
            QToolButton:checked {{ color: {theme.ACCENT}; background: {theme.BG_SURFACE_3}; }}
            QToolButton:disabled {{ color: {theme.TEXT_MUTED}; }}
            QToolButton::menu-indicator {{ image: none; }}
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

        self.view = QWebEngineView()
        self.page = ReaderPage(self.profile, self.view)
        self.view.setPage(self.page)
        self.page.urlChanged.connect(self._page_changed)
        self.page.loadFinished.connect(self._page_loaded)
        self.page.left_site.connect(self._show_blocked_link)

        self.text_view = QWebEngineView()
        self.text_view.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self.text_page = QWebEnginePage(self.profile, self.text_view)
        self.text_view.setPage(self.text_page)
        self.text_page.loadFinished.connect(self._text_loaded)

        smooth = QWebEngineSettings.WebAttribute.ScrollAnimatorEnabled
        self.page.settings().setAttribute(smooth, True)
        self.text_page.settings().setAttribute(smooth, True)
        self.text_page.settings().setAttribute(QWebEngineSettings.WebAttribute.JavascriptEnabled, False)

        # Shown until the text is ready, so ads don't flash up
        self.cover = QLabel("Loading chapter\u2026")
        self.cover.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.stack = QStackedWidget()
        self.stack.addWidget(self.cover)
        self.stack.addWidget(self.view)
        self.stack.addWidget(self.text_view)
        self.setCentralWidget(self.stack)
        self._color_window()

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
        self._add_action(bar, "Reset", self._reset_text, "Back to the normal text size and width")
        self._add_menu(bar, "Theme", "Colors of the reader", THEMES, self.theme_name, self._set_theme)
        self._add_menu(bar, "Scrolling", "How long the page glides", SCROLLING, self.scrolling,
                       self._set_scrolling)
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

    def _add_menu(self, bar, text, tip, names, current, slot):
        """A toolbar button with a menu where one name is chosen."""
        menu = QMenu(self)
        group = QActionGroup(self)
        for name in names:
            action = QAction(name, self)
            action.setCheckable(True)
            action.setChecked(name == current)
            action.triggered.connect(lambda checked=False, chosen=name: slot(chosen))
            group.addAction(action)
            menu.addAction(action)
        button = QToolButton()
        button.setText(text + " \u25be")
        button.setToolTip(tip)
        button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        button.setMenu(menu)
        bar.addWidget(button)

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
        self.checks = 0
        self.loading = True
        self.chapter_label.setText("Loading\u2026")
        self._show_view()
        self.check_timer.start()

    def _page_loaded(self, ok):
        if not ok and not self.closing and not self.page_url:
            self._stop_loading()
            self.statusBar().showMessage("The page didn't finish loading. Check your connection.", 8000)

    def _stop_loading(self):
        self.loading = False
        if not self.page_url:
            self.chapter_label.setText("")
        self._show_view()

    def _show_view(self):
        """The text in reader mode, a cover while it loads, else the site."""
        reader_mode = self.reader_action.isChecked()
        self.page.setAudioMuted(reader_mode)
        if not reader_mode:
            wanted = self.view
        elif self.page_url:
            wanted = self.text_view
        elif self.loading:
            wanted = self.cover
        else:
            wanted = self.view
        if self.stack.currentWidget() is not wanted:
            self.stack.setCurrentWidget(wanted)
            if wanted is not self.cover:
                wanted.setFocus()

    def _check_page(self):
        self.checks += 1
        if self.checks == SHOW_PAGE_AFTER:
            # No text yet: the page may be asking something, so show it
            self._stop_loading()
        if self.checks > STOP_CHECKING_AFTER:
            self.check_timer.stop()
            return
        url = self.page.url().toString()
        selectors = []
        if self.interceptor.enabled:
            selectors = self.blocker.hidden_selectors(url)
        self._run_script(self.page, "window.loyReader ? loyReader.read("
                         + json.dumps({"selectors": selectors}) + ") : null", self._page_checked)

    def _page_checked(self, result):
        if self.closing or not result or self.page_url:
            return
        # An answer from the page being left must not count for the new one
        if not _same_page(result["url"], self.page.url().toString()):
            return
        # A novel's own page has text too, but you pick a chapter there
        chapter, _ = reading.chapter_from_page(result["url"], result["title"])
        if chapter is None:
            if self.checks >= NOT_A_CHAPTER_AFTER and self.loading:
                self._stop_loading()
            return
        if not result["html"]:
            return
        self.check_timer.stop()
        self.loading = False
        self.page_url = result["url"]
        self.text_page.setHtml(self._text_document(result), QUrl(result["url"]))
        self._show_view()
        self._chapter_opened(result["url"], result["title"])

    def _text_document(self, result: dict) -> str:
        variables = ""
        for name, value in self._style_values().items():
            variables += f"{name}: {value}; "
        return TEXT_PAGE.format(variables=variables, heading=html.escape(result["heading"]),
                                chapter=result["html"])

    def _style_values(self) -> dict:
        background, text, title = THEMES[self.theme_name]
        return {
            "--background": background,
            "--text": text,
            "--title": title,
            "--scrollbar": _mix(background, text, 0.3),
            "--size": f"{self.font_size}px",
            "--width": f"{self.text_width}px",
        }

    def _apply_style(self):
        code = ""
        for name, value in self._style_values().items():
            code += f"document.documentElement.style.setProperty({json.dumps(name)}, {json.dumps(value)});"
        self._run_script(self.text_page, code)
        self._color_window()

    def _color_window(self):
        background, text, _ = THEMES[self.theme_name]
        self.text_page.setBackgroundColor(QColor(background))
        self.cover.setStyleSheet(f"background: {background}; color: {text}; font-size: 15px;")

    def _text_loaded(self, ok):
        if self.closing or not self.page_url:
            return
        self._apply_scrolling()
        if self.restore_scroll > 0:
            self._run_script(self.text_page, "loyReader.scrollTo(" + json.dumps(self.restore_scroll) + ")")
            self.scroll = self.restore_scroll
        self.restore_scroll = 0.0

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
            page = self.text_page if self.reader_action.isChecked() else self.page
            self._run_script(page, "window.loyReader ? loyReader.scroll() : null", self._scroll_read)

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
        self._run_script(self.page, "window.loyReader ? loyReader.follow(" + json.dumps(direction) + ") : false",
                         answered)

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
                url = reading.chapter_url(novel.source_url, str(number), self.page_url)
        if url:
            self.view.setUrl(QUrl(url))
        else:
            self.statusBar().showMessage(f"There's no {direction} chapter link on this page.", 5000)

    def _set_reader_mode(self, enabled: bool):
        _save_setting("reader_mode", enabled)
        self._show_view()

    def _set_block_ads(self, enabled: bool):
        _save_setting("reader_block_ads", enabled)
        self.interceptor.enabled = enabled
        self._update_filters()
        self.page_url = ""         # read the page again once it has reloaded
        self.checks = 0
        self.loading = True
        self._show_view()
        self.view.reload()
        self.check_timer.start()

    def _change_font(self, step: int):
        self.font_size = _limit(self.font_size + step, DEFAULT_FONT_SIZE, FONT_SIZES)
        _save_setting("reader_font_size", self.font_size)
        self._apply_style()

    def _change_width(self, step: int):
        self.text_width = _limit(self.text_width + step, DEFAULT_WIDTH, WIDTHS)
        _save_setting("reader_width", self.text_width)
        self._apply_style()

    def _reset_text(self):
        self.font_size = DEFAULT_FONT_SIZE
        self.text_width = DEFAULT_WIDTH
        _save_setting("reader_font_size", self.font_size)
        _save_setting("reader_width", self.text_width)
        self._apply_style()

    def _set_theme(self, name: str):
        self.theme_name = name
        _save_setting("reader_theme", name)
        self._apply_style()

    def _set_scrolling(self, name: str):
        self.scrolling = name
        _save_setting("reader_scrolling", name)
        self._apply_scrolling()

    def _apply_scrolling(self):
        self._run_script(self.text_page, f"loyReader.smoothScroll({SCROLLING[self.scrolling]})")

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

    def _run_script(self, page, code: str, callback=None):
        world = QWebEngineScript.ScriptWorldId.ApplicationWorld.value
        if callback is None:
            page.runJavaScript(code, world)
        else:
            page.runJavaScript(code, world, callback)

    def closeEvent(self, event):
        self.closing = True
        self.check_timer.stop()
        self.scroll_timer.stop()
        self._save_position()
        # The pages have to go before their profile
        self.view.setPage(None)
        self.text_view.setPage(None)
        self.page.deleteLater()
        self.text_page.deleteLater()
        event.accept()
        self.deleteLater()


def _limit(value, default: int, limits: tuple) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        number = default
    return max(limits[0], min(limits[1], number))


def _mix(first: str, second: str, part: float) -> str:
    """The color this far on the way from the first "#rrggbb" to the second."""
    mixed = "#"
    for i in (1, 3, 5):
        a = int(first[i:i + 2], 16)
        b = int(second[i:i + 2], 16)
        mixed += f"{round(a + (b - a) * part):02x}"
    return mixed


def _save_setting(key: str, value) -> None:
    cfg = load_config()
    cfg[key] = value
    save_config(cfg)


def _same_page(first: str, second: str) -> bool:
    return first.split("#")[0] == second.split("#")[0]
