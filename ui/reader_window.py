"""Built-in reader: opens a chapter's own page and shows its text.

The site's page is loaded as in any browser. In reader
mode it stays hidden, and the chapter's text is copied out of it and drawn by Qt
(reader_text.qml). Nothing the site adds can cover it, and it scrolls smoothly on
fast screens, where the browser engine stays near 60 frames per second.

There are two such pages. While you read a chapter in one, the next chapter is
loaded in the other ("early"), and going on swaps them.

Needs the PyQt6-WebEngine package. Import this module only when the reader is
opened, because loading the browser engine is slow.
"""
import json
import threading
import webbrowser
from pathlib import Path

from PyQt6.QtCore import Q_ARG, QEvent, QMetaObject, Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QAction, QActionGroup, QColor, QCursor, QFont, QFontInfo, QIcon, QKeySequence
from PyQt6.QtQuick import QQuickView
from PyQt6.QtWebEngineCore import (
    QWebEnginePage, QWebEngineProfile, QWebEngineScript, QWebEngineUrlRequestInfo,
    QWebEngineUrlRequestInterceptor
)
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import (
    QFileDialog, QLabel, QMainWindow, QMenu, QMessageBox, QSizePolicy, QStackedWidget, QToolBar, QToolButton, QWidget
)

from config import APP_DATA_DIR, get_asset_path, load_config, save_config
from ui import theme
from ui.speaker_menus import SpeakerMenus
from ui.story_window import StoryWindow
from ui.story_worker import StoryWorker
from utils import adblock, listening, matching, reading, story
from utils import chapters as ch

POSITIONS_FILE = APP_DATA_DIR / "reading_positions.json"
STORY_DIR = APP_DATA_DIR / "story"
ADBLOCK_FILE = APP_DATA_DIR / "adblock.dat"
SCRIPT_FILE = Path(__file__).with_name("reader_script.js")
PARADOX_PAGE = "https://github.com/NurAbir/Paradox"
TEXT_FILE = Path(__file__).with_name("reader_text.qml")

FONT_SIZES = (14, 36)
WIDTHS = (480, 1400)
DEFAULT_FONT_SIZE = 20
DEFAULT_WIDTH = 760
CHECK_MS = 300            # how often to look for the chapter text while a page loads
NOT_A_CHAPTER_AFTER = 4   # checks before a page without a chapter number is shown
SHOW_PAGE_AFTER = 20      # checks without text before the page itself is shown
STOP_CHECKING_AFTER = 200
SCROLL_CHECK_MS = 2000
EARLY_AFTER_MS = 1500     # when to load the next chapter, after this one is shown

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
SCROLLING = {"Quick": 42, "Smooth": 28, "Extra smooth": 19}
DEFAULT_SCROLLING = "Smooth"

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
        self.loading = False
        self.checks = 0
        self.shown = None          # the open chapter as reader_script.js read it
        self.script = []           # and as listening.make_script turns it into speech
        self.early_url = ""        # the next chapter, once its page is loading
        self.early_begun = False   # True when its site has answered
        self.early_result = None   # and once it has been read
        self.early_checks = 0
        self.listener = None       # made by the first Listen
        self.listening = False
        self.telling = False       # True while the Story window's recap is read instead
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
        self._build_browser(bool(cfg.get("reader_block_ads", True)))
        self._build_toolbar(cfg)
        self._build_listen_bar(cfg)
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
        self.early_start = QTimer(self)
        self.early_start.setSingleShot(True)
        self.early_start.setInterval(EARLY_AFTER_MS)
        self.early_start.timeout.connect(self._load_early)
        self.early_timer = QTimer(self)
        self.early_timer.setInterval(CHECK_MS)
        self.early_timer.timeout.connect(self._check_early)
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

        self.view, self.page = self._make_page()
        self.early_view, self.early_page = self._make_page()
        self.early_page.setAudioMuted(True)

        self.text_view = QQuickView()
        self.text_view.setResizeMode(QQuickView.ResizeMode.SizeRootObjectToView)
        self.text_view.setSource(QUrl.fromLocalFile(str(TEXT_FILE)))
        self.text_view.installEventFilter(self)
        self.text = self.text_view.rootObject()   # its functions are in reader_text.qml
        if self.text is None:
            details = ""
            for error in self.text_view.errors():
                details += error.toString() + "\n"
            raise RuntimeError("The reader's text view didn't load:\n" + details)
        serif = QFont("serif")
        serif.setStyleHint(QFont.StyleHint.Serif)
        self.text.setProperty("fontFamily", QFontInfo(serif).family())
        self.text.blockClicked.connect(self._read_from)
        self.text.blockMenuWanted.connect(self._show_names)
        self.text_box = QWidget.createWindowContainer(self.text_view)
        self.text_box.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        # Shown until the text is ready, so ads don't flash up
        self.cover = QLabel("Loading chapter\u2026")
        self.cover.setAlignment(Qt.AlignmentFlag.AlignCenter)

        # The Story window needs one more page, to load old chapters
        self.story_view = QWebEngineView()
        self.story_page = ReaderPage(self.profile, self.story_view)
        self.story_page.setAudioMuted(True)
        self.story_view.setPage(self.story_page)
        self.story_worker = StoryWorker(
            self.story_page, self._read_page, self._is_voice_busy, self)
        self.story_window = None       # made when it is first opened
        self.story_store = None

        self.stack = QStackedWidget()
        self.stack.addWidget(self.cover)
        self.stack.addWidget(self.view)
        self.stack.addWidget(self.text_box)
        self.stack.addWidget(self.early_view)
        self.setCentralWidget(self.stack)
        self._apply_style()
        self._apply_scrolling()

    def _make_page(self):
        view = QWebEngineView()
        page = ReaderPage(self.profile, view)
        view.setPage(page)
        page.urlChanged.connect(lambda url: self._page_changed(page, url))
        page.loadFinished.connect(lambda ok: self._page_loaded(page, ok))
        page.left_site.connect(lambda host: self._show_blocked_link(page, host))
        return view, page

    def _add_action(self, bar, text, slot, tip, keys=None):
        action = QAction(text, self)
        action.triggered.connect(lambda checked=False: slot())
        action.setToolTip(tip)
        if keys:
            action.setShortcut(QKeySequence(keys))
            self.shortcut_actions.append(action)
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
        self.shortcut_actions = []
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
        bar.addSeparator()
        self.listen_action = self._add_switch(
            bar, "Listen", False, self._set_listening, "Read the chapter out loud with Paradox")
        self._add_action(bar, "Story", self._open_story, "What happened so far, and who is who")
        more = QMenu(self)
        self.ads_action = self._add_switch(
            more, "Block ads", self.interceptor.enabled, self._set_block_ads,
            "Block ads on the site's pages")
        if not adblock.available():
            self.ads_action.setChecked(False)
            self.ads_action.setEnabled(False)
            self.ads_action.setToolTip("Needs the adblock package: pip install adblock")
        scrolling = self._make_menu(SCROLLING, self.scrolling, self._set_scrolling)
        scrolling.setTitle("Scrolling")
        more.addMenu(scrolling)
        self._add_action(more, "Open in browser", self._open_in_browser, "Open this page in your web browser")
        more_button = QToolButton()
        more_button.setText("More \u25be")
        more_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        more_button.setMenu(more)
        bar.addWidget(more_button)

        space = QWidget()
        space.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        bar.addWidget(space)
        self.chapter_label = QLabel()
        self.chapter_label.setStyleSheet(f"color: {theme.TEXT_SECONDARY}; padding: 0 8px;")
        bar.addWidget(self.chapter_label)
        self.progress_action = self._add_action(
            bar, "Set progress", self._set_progress, "Save this chapter as where you are")
        self.progress_action.setVisible(False)

    def _build_listen_bar(self, cfg: dict):
        """The controls at the bottom, shown while listening."""
        bar = QToolBar()
        bar.setMovable(False)
        bar.setContextMenuPolicy(Qt.ContextMenuPolicy.PreventContextMenu)
        self.addToolBar(Qt.ToolBarArea.BottomToolBarArea, bar)
        self.pause_action = self._add_switch(
            bar, "Pause", False, self._set_paused, "Pause or go on (Ctrl+P)")
        self.pause_action.setShortcut(QKeySequence("Ctrl+P"))
        self.shortcut_actions.append(self.pause_action)
        self._add_action(bar, "Stop", lambda: self.listen_action.setChecked(False), "Stop reading out loud")
        bar.addSeparator()
        self.narrator = SpeakerMenus("Narrator", "Who reads", "listen_voice", "listen", cfg, _save_setting, self)
        self.speakers = {
            listening.DIALOGUE: SpeakerMenus(
                "Dialogue", 'Who says what is between "double quotes"',
                "listen_dialogue", "listen_dialogue", cfg, _save_setting, self, True),
            listening.THOUGHTS: SpeakerMenus(
                "Thoughts", "Who says what is between 'single quotes'",
                "listen_thoughts", "listen_thoughts", cfg, _save_setting, self, True),
        }
        for menus in (self.narrator, *self.speakers.values()):
            bar.addWidget(menus.button)
            menus.changed.connect(self._use_readers)
        bar.addSeparator()
        self.continue_action = self._add_switch(
            bar, "Continue to next chapter", bool(cfg.get("listen_continue", True)),
            self._set_continue,
            "Go on by itself when the chapter ends. This updates your progress")
        space = QWidget()
        space.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        bar.addWidget(space)
        self.listen_label = QLabel()
        self.listen_label.setStyleSheet(f"color: {theme.TEXT_SECONDARY}; padding: 0 8px;")
        bar.addWidget(self.listen_label)
        bar.hide()
        self.listen_bar = bar

    def _add_menu(self, bar, text, tip, names, current, slot):
        """A toolbar button with a menu where one name is chosen."""
        button = QToolButton()
        button.setText(text + " \u25be")
        button.setToolTip(tip)
        button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        button.setMenu(self._make_menu(names, current, slot))
        bar.addWidget(button)

    def _make_menu(self, names, current, slot):
        menu = QMenu(self)
        group = QActionGroup(self)
        for name in names:
            action = QAction(name, self)
            action.setCheckable(True)
            action.setChecked(name == current)
            action.triggered.connect(lambda checked=False, chosen=name: slot(chosen))
            group.addAction(action)
            menu.addAction(action)
        return menu

    # Opening pages

    def open_novel(self, novel):
        """Show a novel, continuing where you stopped."""
        self._read_scroll()
        self._save_position()
        self.listen_action.setChecked(False)
        self.novel_id = novel._id
        self.chapter = None
        self.page_url = ""
        self._forget_early()
        self.setWindowTitle(novel.title)
        self.chapter_label.setText("")
        self.progress_action.setVisible(False)
        self._update_filters()

        self.story_store = story.StoryStore(STORY_DIR / str(novel._id))
        self.story_worker.set_novel(novel, self.story_store)
        if self.story_window is not None:
            self.story_window.set_novel(novel, self.story_store)

        url, scroll = reading.start_link(novel, self.positions.get(novel._id))
        self.page.home = novel.source_url
        self.early_page.home = novel.source_url
        self.restore_scroll = scroll
        self.view.setUrl(QUrl(url))

    def _page_changed(self, page, url):
        if self.closing or url.scheme() not in ("http", "https"):
            return
        if page is not self.page:
            if self.early_url:
                self.early_begun = True
                self.early_timer.start()
            return
        if _same_page(url.toString(), self.page_url):
            return
        self._leave_chapter()
        self._forget_early()
        self._wait_for_chapter()

    def _leave_chapter(self):
        self._read_scroll()
        self._save_position()
        self.chapter = None
        self.scroll = 0.0
        self.page_url = ""
        if self.listening:
            self.listener.clear()
            self.listen_label.setText("Loading\u2026")
        self.progress_action.setVisible(False)

    def _wait_for_chapter(self):
        self.checks = 0
        self.loading = True
        self.chapter_label.setText("Loading\u2026")
        self._show_view()
        self.check_timer.start()

    def _page_loaded(self, page, ok):
        if page is not self.page:
            if not ok and not self.closing and self.early_result is None:
                self._forget_early()
            return
        if not ok and not self.closing and not self.page_url:
            self._stop_loading()
            self.statusBar().showMessage("The page didn't finish loading. Check your connection.", 8000)

    def _stop_loading(self):
        self.loading = False
        if self.listening:
            self._stop_listening("There's no chapter text on this page to read.")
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
            wanted = self.text_box
        elif self.loading:
            wanted = self.cover
        else:
            wanted = self.view
        if self.stack.currentWidget() is not wanted:
            self.stack.setCurrentWidget(wanted)
            if wanted is self.text_box:
                self.text_box.setFocus()
                self.text_view.requestActivate()
            elif wanted is self.view:
                self.view.setFocus()

    def _check_page(self):
        self.checks += 1
        if self.checks == SHOW_PAGE_AFTER:
            # No text yet: the page may be asking something, so show it
            self._stop_loading()
        if self.checks > STOP_CHECKING_AFTER:
            self.check_timer.stop()
            return
        page = self.page
        self._read_page(page, lambda result: self._page_checked(page, result))

    def _read_page(self, page, callback):
        selectors = []
        if self.interceptor.enabled:
            selectors = self.blocker.hidden_selectors(page.url().toString())
        self._run_script(page, "window.loyReader ? loyReader.read("
                         + json.dumps({"selectors": selectors}) + ") : null", callback)

    def _page_checked(self, page, result):
        if self.closing or not result or self.page_url or page is not self.page:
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
        if result["blocks"]:
            self._show_chapter(result)

    def _show_chapter(self, result: dict):
        self.check_timer.stop()
        self.loading = False
        self.shown = result
        self.page_url = result["url"]
        self.scroll = self.restore_scroll
        self.restore_scroll = 0.0
        self._call_text("show", json.dumps(
            {"heading": result["heading"], "blocks": result["blocks"], "part": self.scroll}))
        if not self.reader_action.isChecked() and self.scroll > 0:
            self._run_script(self.page, "loyReader.scrollTo(" + json.dumps(self.scroll) + ")")
        self._show_view()
        self._chapter_opened(result["url"], result["title"])
        self.script = self._make_script(result)
        if self.listening:
            self._read_chapter(None)
        self.early_start.start()
        self._keep_story(result)

    # What happened so far

    def _open_story(self, name: str = ""):
        novel = self.repo.get_by_id(self.novel_id)
        if novel is None:
            return
        if self.story_window is None:
            self.story_window = StoryWindow(self.story_worker, self)
            self.story_window.chapter_wanted.connect(self._open_chapter)
            self.story_window.tell_wanted.connect(self._tell_story)
            self.story_window.tell_paused.connect(self._pause_story)
            self.story_window.tell_stopped.connect(self._stop_telling)
        self.story_window.show()
        self.story_window.set_novel(novel, self.story_store)
        self.story_window.raise_()
        self.story_window.activateWindow()
        if name:
            self.story_window.tabs.setCurrentIndex(1)
            self.story_window.show_person(name)

    def _is_voice_busy(self) -> bool:
        if self.telling:
            return not self.listener.paused
        return self.listening and not self.pause_action.isChecked()

    def _tell_story(self, script: list):
        """Read the recap out loud, instead of the chapter."""
        self._stop_listening()
        if self.listener is None and not self._make_listener():
            return
        self.listener.folder = listening.find_paradox(str(load_config().get("paradox_folder") or ""))
        self.telling = True
        self.told = script
        self.story_window.set_telling(True)
        self.listener.start(script)

    def _pause_story(self, paused: bool):
        if self.telling:
            self.listener.set_paused(paused)

    def _stop_telling(self):
        if self.telling:
            self.telling = False
            self.listener.clear()
            self.story_window.set_telling(False)

    def _show_names(self, number: int):
        """Right click on a paragraph: who is mentioned in it?"""
        novel = self.repo.get_by_id(self.novel_id)
        blocks = self.shown["blocks"]
        if novel is None or number >= len(blocks) or blocks[number]["kind"] not in ("text", "rich"):
            return
        people = story.find_people(self.story_store, story.chapters_read(novel))
        names = story.names_in(listening.spoken_text(blocks[number]["text"]), people)
        menu = QMenu(self)
        for name in names[:12]:
            action = menu.addAction(f"Who is {name}?")
            action.triggered.connect(lambda checked=False, chosen=name: self._open_story(chosen))
        if not names:
            menu.addAction("No names in this paragraph").setEnabled(False)
        menu.popup(QCursor.pos())

    def _open_chapter(self, chapter: str):
        """From a link in the Story window. Your progress stays as it is."""
        novel = self.repo.get_by_id(self.novel_id)
        url = ""
        if novel is not None:
            url = reading.chapter_url(novel.source_url, chapter, self.page_url)
        if url:
            self.view.setUrl(QUrl(url))
            self.raise_()
            self.activateWindow()

    def _keep_story(self, result: dict):
        """Once a novel has a story, go on with it as you read."""
        novel = self.repo.get_by_id(self.novel_id)
        if novel is None or self.chapter is None or not self.story_store.exists():
            return
        if not self.story_store.has_text(self.chapter):
            self.story_store.save_text(self.chapter, result["heading"], result["blocks"])
        if self.story_store.settings.get("url") != self.page_url:
            self.story_store.change_setting("url", self.page_url)
        chapters = story.chapters_read(novel)
        if self.story_window is not None:
            self.story_window.set_novel(novel, self.story_store)
        if not self.story_store.settings.get("auto"):
            return
        if self.story_worker.running:
            self.story_worker.chapters = chapters
        elif chapters and chapters[-1] not in self.story_store.notes:
            self.story_worker.novel = novel
            self.story_worker.start(chapters)

    # The next chapter, loaded early

    def _load_early(self):
        def answered(url):
            if self.closing or self.page_url != here or self.early_url:
                return
            url = url or self._neighbour_url("next")
            if not url or _same_page(url, self.page_url):
                return
            self.early_url = url
            if _same_page(url, self.early_page.url().toString()):
                self.early_begun = True
                self.early_timer.start()
            else:
                self.early_page.setUrl(QUrl(url))
        here = self.page_url
        if here:
            self._run_script(self.page, "window.loyReader ? loyReader.address(\"next\") : \"\"", answered)

    def _check_early(self):
        self.early_checks += 1
        if self.early_checks > STOP_CHECKING_AFTER:
            self.early_timer.stop()
            return
        page = self.early_page
        self._read_page(page, lambda result: self._early_checked(page, result))

    def _early_checked(self, page, result):
        if self.closing or not result or page is not self.early_page:
            return
        if not self.early_begun or self.early_result is not None:
            return
        if not _same_page(result["url"], page.url().toString()):
            return
        chapter, _ = reading.chapter_from_page(result["url"], result["title"])
        if chapter is None:
            if self.early_checks >= NOT_A_CHAPTER_AFTER:
                self._forget_early()   # after the last chapter, for example
            return
        if result["blocks"]:
            self.early_timer.stop()
            self.early_result = result
            self._prepare_next()

    def _forget_early(self):
        self.early_start.stop()
        self.early_timer.stop()
        self.early_url = ""
        self.early_begun = False
        self.early_result = None
        self.early_checks = 0

    def _use_early(self) -> bool:
        """Go on to the page with the next chapter. False if there is none yet."""
        if not self.early_begun:
            self._forget_early()
            return False
        result = self.early_result
        self._leave_chapter()
        self._forget_early()
        self.view, self.early_view = self.early_view, self.view
        self.page, self.early_page = self.early_page, self.page
        self.early_page.setAudioMuted(True)
        if result is None:
            self._wait_for_chapter()
        else:
            self._show_chapter(result)
        return True

    def _call_text(self, name: str, *values):
        """Call a function of reader_text.qml."""
        arguments = []
        for value in values:
            arguments.append(Q_ARG("QVariant", value))
        QMetaObject.invokeMethod(self.text, name, Qt.ConnectionType.DirectConnection, *arguments)

    def _apply_style(self):
        """Use the chosen theme, text size and width, staying at the same place."""
        background, text, title = THEMES[self.theme_name]
        part = self.text.property("part")
        self.text.setProperty("color", QColor(background))
        self.text.setProperty("textColor", QColor(text))
        self.text.setProperty("titleColor", QColor(title))
        self.text.setProperty("barColor", QColor(_mix(background, text, 0.3)))
        self.text.setProperty("fontSize", self.font_size)
        self.text.setProperty("columnWidth", self.text_width)
        self.text_view.setColor(QColor(background))
        self._call_text("goTo", part)
        self.cover.setStyleSheet(f"background: {background}; color: {text}; font-size: 15px;")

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
            text += "  (you: " + novel.current_chapter + ")"
        self.chapter_label.setText(text)
        self.progress_action.setVisible(not is_current)

    def _set_progress(self):
        if self.chapter is None:
            return
        self.repo.update_chapter_progress(self.novel_id, self.chapter)
        self.progress_changed.emit(self.novel_id, self.chapter)
        self._show_progress()

    # Reading out loud

    def _set_listening(self, enabled: bool):
        if not enabled:
            self._stop_listening()
            return
        self._stop_telling()
        if not self.page_url:
            self._stop_listening("Open a chapter first.")
            return
        if self.listener is None and not self._make_listener():
            self._stop_listening()
            return
        self.listener.folder = listening.find_paradox(str(load_config().get("paradox_folder") or ""))
        self.listening = True
        self.text.setProperty("listening", True)
        self.pause_action.setChecked(False)
        self.listen_bar.show()
        # From what is on the screen, not from the top
        self._call_text("findFirstShown")
        self._read_chapter(self.text.property("firstShown"))

    def _make_listener(self) -> bool:
        try:
            from ui.listener import Listener
        except ImportError as e:
            QMessageBox.information(self, "Can't Play Sound", f"Qt's sound support didn't load: {e}")
            return False
        port = _limit(load_config().get("paradox_port"), listening.DEFAULT_PORT, (1, 65535))
        narrator, others = self._readers()
        self.listener = Listener(port, narrator, self)
        self.listener.others = others
        self.listener.reading.connect(self._show_spoken)
        self.listener.status.connect(self._show_listen_status)
        self.listener.finished.connect(self._chapter_read)
        self.listener.failed.connect(self._listening_failed)
        self.listener.paradox_missing.connect(self._ask_for_paradox)
        self.listener.voices_found.connect(self._show_voices)
        return True

    def _show_spoken(self, number: int):
        if self.telling:
            self.story_window.show_spoken(number)
        else:
            self._call_text("speak", number)

    def _show_listen_status(self, text: str):
        if self.telling:
            self.story_window.tell_status.setText(text)
        else:
            self.listen_label.setText(text)

    def _read_chapter(self, block):
        if not self.script:
            self._stop_listening("There's no text to read here.")
            return
        self.listener.start(self.script, block)
        self._prepare_next()

    def _make_script(self, result: dict) -> list:
        return listening.make_script(result["heading"], result["blocks"], tuple(self._readers()[1]))

    def _prepare_next(self):
        """Let the first words of the next chapter be made before this one ends."""
        if not self.listening:
            return
        script = []
        if self.early_result is not None and self.continue_action.isChecked():
            script = self._make_script(self.early_result)
        self.listener.prepare(script)

    def _set_continue(self, enabled: bool):
        _save_setting("listen_continue", enabled)
        self._prepare_next()

    def _read_from(self, number: int):
        if self.listening:
            self.pause_action.setChecked(False)
            self.listener.jump(number)

    def _chapter_read(self):
        if self.telling:
            self._stop_telling()
            return
        if self.continue_action.isChecked():
            self.listen_label.setText("Next chapter\u2026")
            self.go_next()
        else:
            self._stop_listening()

    def _stop_listening(self, message: str = ""):
        self._stop_telling()
        self.listening = False
        if self.listener is not None:
            self.listener.clear()
            self.listener.prepare([])
        self.text.setProperty("listening", False)
        self.text.setProperty("spokenBlock", -2)
        self.listen_bar.hide()
        self.listen_action.setChecked(False)
        if message:
            self.statusBar().showMessage(message, 8000)

    def _listening_failed(self, message: str):
        self._stop_listening()
        QMessageBox.warning(self, "Can't Read Out Loud", message)

    def _ask_for_paradox(self):
        was_telling = self.telling
        self._stop_listening()
        box = QMessageBox(self)
        box.setWindowTitle("Paradox Not Found")
        box.setText("Reading out loud needs Paradox, a separate program with the voices.")
        box.setInformativeText("If it's already set up, choose its folder. Otherwise see how to install it.")
        choose = box.addButton("Choose Folder\u2026", QMessageBox.ButtonRole.AcceptRole)
        web = box.addButton("How to Install", QMessageBox.ButtonRole.HelpRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.exec()
        if box.clickedButton() is web:
            webbrowser.open(PARADOX_PAGE)
        elif box.clickedButton() is choose:
            folder = QFileDialog.getExistingDirectory(self, "Paradox Folder")
            if not folder:
                return
            if listening.server_command(Path(folder)) is None:
                QMessageBox.warning(
                    self, "Paradox Not Found",
                    "This folder has no Paradox that's ready to use. It needs server/server.py "
                    "and the .venv folder that Paradox's setup makes.")
                return
            _save_setting("paradox_folder", folder)
            if was_telling:
                self._tell_story(self.told)
            else:
                self.listen_action.setChecked(True)

    def _set_paused(self, paused: bool):
        self.pause_action.setText("Resume" if paused else "Pause")
        if self.listener is not None and self.listening:
            self.listener.set_paused(paused)

    def _show_voices(self, voices: list):
        if not voices:
            return
        # The chapters are in English, so other languages would sound wrong
        english = []
        for voice in voices:
            if voice[:1] in ("a", "b"):
                english.append(voice)
        self.narrator.show_voices(english or voices)
        for menus in self.speakers.values():
            menus.show_voices(english or voices)

    def _readers(self) -> tuple:
        """The narrator, and those of the others who differ from it."""
        narrator = self.narrator.reader()
        others = {}
        for kind, menus in self.speakers.items():
            reader = menus.reader(narrator)
            if reader != narrator:
                others[kind] = reader
        return narrator, others

    def _use_readers(self):
        narrator, others = self._readers()
        is_new = False
        if self.shown is not None:
            script = self._make_script(self.shown)
            is_new = script != self.script
        if is_new:
            # Paragraphs are cut up differently now, so start this one again
            self.script = script
            if self.listening and self.listener.active:
                block = self.listener.current_block()
                self.listener.clear()
                self.listener.set_readers(narrator, others)
                self.pause_action.setChecked(False)
                self._read_chapter(block)
                return
        if self.listener is None or (narrator, others) == (self.listener.narrator, self.listener.others):
            return
        self.listener.set_readers(narrator, others)
        self._prepare_next()

    # Mouse wheel and keys

    def eventFilter(self, watched, event):
        """Pass the mouse wheel and scrolling keys to reader_text.qml.

        Touchpads send a phase with their events. Those are smooth already, so
        the page just follows them."""
        if watched is self.text_view:
            if event.type() == QEvent.Type.Wheel:
                notches = event.angleDelta().y() / 120
                pixels = event.pixelDelta().y()
                if event.phase() != Qt.ScrollPhase.NoScrollPhase:
                    self._call_text("drag", pixels or notches * 110)
                elif notches and event.modifiers() == Qt.KeyboardModifier.NoModifier:
                    self._call_text("wheel", notches)
                return True
            elif event.type() == QEvent.Type.KeyPress and self._handle_key(event):
                return True
        return super().eventFilter(watched, event)

    def keyPressEvent(self, event):
        if not self._handle_key(event):
            super().keyPressEvent(event)

    def _handle_key(self, event) -> bool:
        """Scrolling keys and shortcuts, wherever the keyboard focus is."""
        modifiers = event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
        key = event.key()
        if modifiers in (Qt.KeyboardModifier.NoModifier, Qt.KeyboardModifier.ShiftModifier):
            scroll_keys = (Qt.Key.Key_Down, Qt.Key.Key_Up, Qt.Key.Key_PageDown, Qt.Key.Key_PageUp,
                           Qt.Key.Key_Space, Qt.Key.Key_Home, Qt.Key.Key_End)
            if key not in scroll_keys or self.stack.currentWidget() is not self.text_box:
                return False
            self._call_text("key", int(key), modifiers == Qt.KeyboardModifier.ShiftModifier)
            return True
        pressed = QKeySequence(event.keyCombination())
        for action in self.shortcut_actions:
            if action.shortcut() == pressed:
                action.trigger()
                return True
        return False

    # Position in the chapter

    def _read_scroll(self):
        if not self.page_url or not self.isVisible():
            return
        if self.reader_action.isChecked():
            self.scroll = float(self.text.property("part"))
        else:
            self._run_script(self.page, "window.loyReader ? loyReader.scroll() : null", self._scroll_read)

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
        if direction == "next" and self._use_early():
            return

        def answered(found):
            if not found and not self.closing:
                self._open_neighbour(direction)
        self._run_script(self.page, "window.loyReader ? loyReader.follow(" + json.dumps(direction) + ") : false",
                         answered)

    def _neighbour_url(self, direction: str) -> str:
        """Without a link on the page, work the next chapter's link out."""
        novel = self.repo.get_by_id(self.novel_id)
        if novel is not None and self.chapter is not None and self.chapter.isdigit():
            number = int(self.chapter) + 1
            if direction == "previous":
                number = int(self.chapter) - 1
            last = novel.latest_chapter
            if number >= 1 and (last is None or not ch.is_newer(str(number), last)):
                return reading.chapter_url(novel.source_url, str(number), self.page_url)
        return ""

    def _open_neighbour(self, direction: str):
        url = self._neighbour_url(direction)
        if url:
            self.view.setUrl(QUrl(url))
        else:
            message = f"There's no {direction} chapter link on this page."
            self.statusBar().showMessage(message, 5000)
            if self.listening and not self.listener.active:
                self._stop_listening(message)

    def _set_reader_mode(self, enabled: bool):
        _save_setting("reader_mode", enabled)
        self._show_view()

    def _set_block_ads(self, enabled: bool):
        _save_setting("reader_block_ads", enabled)
        self.interceptor.enabled = enabled
        self._update_filters()
        self._forget_early()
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
        self.text.setProperty("stiffness", float(SCROLLING[self.scrolling]))

    def _open_in_browser(self):
        webbrowser.open(self.page.url().toString())

    def _show_blocked_link(self, page, host: str):
        if page is not self.page:
            return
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
        if self.reader_action.isChecked():
            self._read_scroll()
        self._stop_listening()
        if self.listener is not None:
            self.listener.close()
        self.closing = True
        self.check_timer.stop()
        self.scroll_timer.stop()
        self._forget_early()
        self._save_position()
        self.story_worker.stop()
        if self.story_window is not None:
            self.story_window.close()
        # The pages have to go before their profile
        self.view.setPage(None)
        self.early_view.setPage(None)
        self.story_view.setPage(None)
        self.story_page.deleteLater()
        self.story_view.deleteLater()
        self.page.deleteLater()
        self.early_page.deleteLater()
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
