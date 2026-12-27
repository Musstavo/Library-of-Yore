"""Main application window for LibraryOfYore."""
import os
import sys
import webbrowser
from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QLineEdit, QPushButton, QComboBox, QListWidget, QListWidgetItem,
    QScrollArea, QGridLayout, QFrame, QMessageBox, QFileDialog,
    QStatusBar, QMenuBar, QMenu, QCheckBox, QGroupBox, QSplitter,
    QSystemTrayIcon, QApplication, QProgressDialog
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal, QTimer
from PyQt6.QtGui import QAction, QFont, QIcon, QKeySequence

from database.models import NovelRepository, Novel, apply_scrape_result
import api_server
import startup
from ui.setup_wizard import ImportWizard
from ui.add_novel_dialog import AddNovelDialog
from ui.import_dialog import ImportPreviewDialog, EnrichWorker
from ui.novel_card import NovelCard
from ui import theme
from utils import chapters as ch
from config import STATUSES, EXPORTS_DIR, APP_VERSION, load_config, save_config, get_asset_path
from utils.helpers import bytes_to_pixmap
from utils import exporting, importing, updates

# Re-check every supported site this often while the app runs (it can sit in
# the tray for days), and retry soon after a refresh that reached no site at
# all (e.g. at Windows sign-in, before the network is up). Since 2.4.0.
SITE_REFRESH_INTERVAL_MS = 6 * 60 * 60 * 1000
REFRESH_RETRY_MS = 10 * 60 * 1000
REFRESH_MAX_RETRIES = 3
UPDATE_CHECK_FIRST_DELAY_MS = 30 * 1000


class ExportWorker(QThread):
    """Background export: Excel, CSV, JSON or XML by the file's extension
    (see utils/exporting.py)."""
    finished = pyqtSignal(str)
    error = pyqtSignal(str)

    def __init__(self, repo: NovelRepository, filepath: str):
        super().__init__()
        self.repo = repo
        self.filepath = filepath

    def run(self):
        try:
            exporting.export_library(self.repo, self.filepath)
            self.finished.emit(self.filepath)
        except Exception as e:
            self.error.emit(str(e))


class UpdateWorker(QThread):
    """Asks GitHub for the latest release off the UI thread."""
    done = pyqtSignal(object)      # updates.Release
    failed = pyqtSignal(str)

    def run(self):
        try:
            self.done.emit(updates.fetch_latest_release())
        except Exception as e:
            self.failed.emit(str(e))


class NovelRefreshWorker(QThread):
    """Background worker that re-scrapes novels on startup to get the latest
    chapter, chapter list and status without blocking the UI."""

    # novel_id, ScraperResult. Sent as a whole object: before v2.1.0 chapter
    # numbers travelled through int-typed signals, which turn a decimal such
    # as 2.5 into a garbage number without any error.
    novel_updated = pyqtSignal(str, object)
    finished = pyqtSignal(int)              # number of novels successfully scraped

    # Pause between novels so a large library doesn't hit the site with a
    # burst of back-to-back requests on every launch.
    DELAY_BETWEEN_NOVELS_MS = 1500

    def __init__(self, novels):
        super().__init__()
        self.novels = novels  # list of Novel objects with a novelfire source_url

    def run(self):
        from scrapers.base import browser_session
        with browser_session():      # one headless browser for the whole run (2.4.0)
            updated = self._run()
        self.finished.emit(updated)

    def _run(self) -> int:
        from scrapers import get_scraper_for_url
        updated = 0
        for i, novel in enumerate(self.novels):
            if self.isInterruptionRequested():      # the app is quitting
                break
            if not novel.source_url:
                continue
            if i > 0:
                self.msleep(self.DELAY_BETWEEN_NOVELS_MS)
            scraper = get_scraper_for_url(novel.source_url)
            if not scraper:
                continue
            try:
                result = scraper.scrape(novel.source_url)
                if result.success:
                    self.novel_updated.emit(novel._id, result)
                    updated += 1
            except Exception:
                pass  # Non-fatal — skip silently and move to next novel
        return updated


def reader_problem(error: Exception) -> str:
    """What to tell the user when the built-in reader can't be opened."""
    if not isinstance(error, ImportError):
        text = "The built-in reader couldn't start. Everything else in the app still works."
    elif getattr(sys, "frozen", False):
        # The build checks for the reader, so this is a home-made build
        text = ("This copy of the app was built without the reader. Download the latest version from:\n\n"
                "https://github.com/NurAbir/Library-of-Yore/releases/latest")
    else:
        text = ("The built-in reader needs an extra package. Install it with:\n\n"
                "pip install PyQt6-WebEngine")
    return f"{text}\n\nDetails: {error}"


class MainWindow(QMainWindow):
    """Primary application window."""

    # Emitted from the API-server thread via api_server.set_progress_callback;
    # Qt routes it safely to the main thread.
    chapter_updated = pyqtSignal(str, str)  # novel_id, chapter (e.g. "12" or "2.5")
    # Emitted from the API-server thread when the extension adds a novel (2.4.0)
    novel_added = pyqtSignal(str)

    def __init__(self, start_minimized: bool = False):
        super().__init__()
        self.setWindowTitle("Library of Yore")
        self.setWindowIcon(QIcon(get_asset_path("logo.ico")))
        self._apply_screen_geometry()
        self.repo = None
        self.novel_cards = {}  # novel_id -> NovelCard, insertion order == display order
        self.current_sort = "last_read"
        self._current_cols = None
        self._force_quit = False  # True only when a real quit was requested
        self._shut_down = False
        self._start_minimized = start_minimized
        self._tray_available = False
        self._api_error = None

        # Debounce grid reflow on window resize so we don't re-layout on every pixel
        self._reflow_timer = QTimer(self)
        self._reflow_timer.setSingleShot(True)
        self._reflow_timer.timeout.connect(self._reflow_grid)

        # Debounce search: rebuild the grid once typing pauses, not per keystroke
        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.timeout.connect(self._refresh_library)

        # Cover image bytes by cover file id, so rebuilding the grid (search,
        # filter, sort) doesn't re-read every cover file from disk each time.
        # Cover ids are unique per saved image, so entries never go stale.
        self._cover_cache = {}
        self._tray_hint_shown = False
        # Startup auto-refresh results waiting to be saved: novel_id -> ScraperResult.
        # Saved together (one file write) when the refresh finishes.
        self._pending_refresh = {}
        self._refresh_retries = 0
        # Entries waiting for their link/details/cover (imports and novels
        # added from the extension), worked through by one EnrichWorker.
        self._enrich_queue = []          # list of (novels, full_scrape_ids or None, show_progress)
        self.enrich_worker = None
        self._enrich_progress = None
        self._enrich_report = None
        self.update_worker = None
        self._update_check_manual = False
        self._pending_release = None     # release found while the window was hidden
        self.reader_window = None        # opened by the first Read

        self._check_db_connection()
        self._build_ui()
        self._apply_theme()
        self._setup_tray()
        # Without a tray the app always quits, so there's nothing to choose
        self.close_to_tray_action.setVisible(self._tray_available)
        self._refresh_library()
        self._start_site_refresh()   # auto-fetch latest chapters/status on open
        self._site_refresh_timer = QTimer(self)
        self._site_refresh_timer.setInterval(SITE_REFRESH_INTERVAL_MS)
        self._site_refresh_timer.timeout.connect(self._start_site_refresh)
        self._site_refresh_timer.start()
        self._update_timer = QTimer(self)
        self._update_timer.setInterval(SITE_REFRESH_INTERVAL_MS)
        self._update_timer.timeout.connect(self._maybe_check_updates)
        self._update_timer.start()
        QTimer.singleShot(UPDATE_CHECK_FIRST_DELAY_MS, self._maybe_check_updates)
        # Ask after the window is up, so the question has a parent and the
        # user sees the app before a dialog appears. Skipped at Windows login.
        QTimer.singleShot(0, self._maybe_ask_startup)
        if self._api_error and not self._start_minimized:
            QTimer.singleShot(0, self._show_api_error)

    @property
    def tray_available(self) -> bool:
        """True once a real system tray icon was created for this session."""
        return self._tray_available

    def _apply_screen_geometry(self):
        """Detect the screen the app will open on and size the window to fill
        its available area (windowed full-screen, i.e. maximized — not an
        exclusive/kiosk fullscreen mode) rather than a hardcoded resolution."""
        screen = QApplication.primaryScreen()
        if screen:
            available = screen.availableGeometry()
            self.setGeometry(available)
        # Sensible floor so the layout doesn't break on very small/virtual screens
        self.setMinimumSize(1000, 650)

    def _check_db_connection(self):
        """Set up local storage. The very first time the app runs (no
        library.json yet), silently check whether a pre-2.0 MongoDB library
        exists on this machine and, if so, offer to import it — see
        database/legacy_mongo.py. A fresh install with no MongoDB at all
        skips straight past this with no delay."""
        from config import LIBRARY_FILE
        from database.connection import recover_library_file
        from database.legacy_mongo import detect_legacy_library

        recovery_msg = recover_library_file()
        if recovery_msg:
            QMessageBox.warning(self, "Library File Recovered", recovery_msg)

        if not LIBRARY_FILE.exists():
            legacy_count = detect_legacy_library()
            if legacy_count:
                wizard = ImportWizard(legacy_count, self)
                wizard.exec()  # Skip is fine too — either way we continue with local storage below

        self.repo = NovelRepository()
        # Start local API server for the browser extension
        try:
            api_server.start()
        except OSError as e:
            # Port already in use: another copy, or an unrelated process. The
            # app itself must still start; the extension just can't connect.
            self._api_error = str(e)
        # Wire the extension -> UI bridge: signal is thread-safe across Qt threads
        self.chapter_updated.connect(self._on_extension_chapter_update)
        api_server.set_progress_callback(
            lambda novel_id, chapter, latest=None: self.chapter_updated.emit(novel_id, str(chapter))
        )
        self.novel_added.connect(self._on_extension_novel_added)
        api_server.set_added_callback(lambda novel_id: self.novel_added.emit(novel_id))

    def _import_legacy_library(self):
        """Manual counterpart to the automatic first-run check — lets someone
        who clicked Skip (or added MongoDB back later) trigger the import at
        any time from the File menu."""
        from database.legacy_mongo import detect_legacy_library
        legacy_count = detect_legacy_library()
        if not legacy_count:
            QMessageBox.information(
                self, "No Existing Library Found",
                "No MongoDB library was found on this machine (checked localhost:27017)."
            )
            return
        wizard = ImportWizard(legacy_count, self)
        if wizard.exec() == ImportWizard.DialogCode.Accepted:
            self._refresh_library()

    def _build_ui(self):
        # Menu bar
        menubar = self.menuBar()
        file_menu = menubar.addMenu("File")
        add_action = file_menu.addAction("Add Novel", self._add_novel)
        add_action.setShortcut(QKeySequence("Ctrl+N"))
        import_action = file_menu.addAction("Import Library\u2026", self._import_library)
        import_action.setShortcut(QKeySequence("Ctrl+I"))
        export_action = file_menu.addAction("Export Library\u2026", self._export_excel)
        export_action.setShortcut(QKeySequence("Ctrl+E"))
        file_menu.addSeparator()
        file_menu.addAction("Import Existing MongoDB Library…", self._import_legacy_library)
        file_menu.addSeparator()
        self.startup_action = QAction("Start with Windows", self)
        self.startup_action.setCheckable(True)
        self.startup_action.setChecked(startup.is_enabled())
        self.startup_action.setStatusTip("Launch Library of Yore in the system tray when you sign in to Windows")
        self.startup_action.toggled.connect(self._set_startup_enabled)
        file_menu.addAction(self.startup_action)
        self.startup_action.setVisible(startup.is_supported())
        self.close_to_tray_action = QAction("Keep Running in Tray When Closed", self)
        self.close_to_tray_action.setCheckable(True)
        self.close_to_tray_action.setChecked(bool(load_config().get("close_to_tray", True)))
        self.close_to_tray_action.setStatusTip("Turn this off to quit the app when you close its window")
        self.close_to_tray_action.toggled.connect(self._set_close_to_tray)
        file_menu.addAction(self.close_to_tray_action)
        file_menu.addSeparator()
        exit_action = file_menu.addAction("Exit", self._quit_app)
        exit_action.setShortcut(QKeySequence("Ctrl+Q"))

        view_menu = menubar.addMenu("View")
        refresh_action = view_menu.addAction("Refresh", self._refresh_library)
        refresh_action.setShortcuts([QKeySequence("Ctrl+R"), QKeySequence("F5")])
        check_action = view_menu.addAction("Check for New Chapters", lambda: self._start_site_refresh(manual=True))
        check_action.setShortcut(QKeySequence("Ctrl+Shift+R"))

        help_menu = menubar.addMenu("Help")
        help_menu.addAction("Check for Updates\u2026", lambda: self._check_for_updates(manual=True))
        self.auto_update_action = QAction("Check for Updates Automatically", self)
        self.auto_update_action.setCheckable(True)
        self.auto_update_action.setChecked(bool(load_config().get("check_for_updates", True)))
        self.auto_update_action.toggled.connect(self._set_auto_update)
        help_menu.addAction(self.auto_update_action)
        help_menu.addSeparator()
        help_menu.addAction("About", self._show_about)

        # Central widget with splitter
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QHBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        main_layout.addWidget(splitter)

        # === LEFT SIDEBAR ===
        sidebar = QWidget()
        sidebar.setObjectName("sidebar")
        sidebar.setMaximumWidth(270)
        sidebar.setMinimumWidth(220)
        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(16, 20, 16, 16)
        sidebar_layout.setSpacing(16)

        # Brand header
        brand_row = QHBoxLayout()
        brand_row.setSpacing(10)
        # 46px (was 30px, which made the round badge hard to make out on the
        # dark sidebar). logo_icon.png is the logo cropped tightly to its
        # circle, so the badge fills the space instead of a fuzzy margin.
        logo_label = QLabel()
        logo_label.setPixmap(QIcon(get_asset_path("logo_icon.png")).pixmap(46, 46))
        logo_label.setFixedSize(46, 46)
        brand_row.addWidget(logo_label)
        brand_label = QLabel("Library of Yore")
        brand_label.setObjectName("sidebarBrand")
        brand_row.addWidget(brand_label)
        brand_row.addStretch()
        sidebar_layout.addLayout(brand_row)

        # Search
        search_box = QGroupBox("Search")
        search_layout = QVBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Title, author, notes...")
        self.search_input.textChanged.connect(lambda _text: self._search_timer.start(250))
        search_layout.addWidget(self.search_input)
        search_box.setLayout(search_layout)
        sidebar_layout.addWidget(search_box)

        # Filters
        filter_box = QGroupBox("Filters")
        filter_layout = QVBoxLayout()
        filter_layout.setSpacing(8)
        self.status_checks = {}
        for status in STATUSES:
            cb = QCheckBox(status.title())
            cb.setChecked(True)
            cb.setCursor(Qt.CursorShape.PointingHandCursor)
            cb.stateChanged.connect(self._refresh_library)
            self.status_checks[status] = cb
            filter_layout.addWidget(cb)
        filter_box.setLayout(filter_layout)
        sidebar_layout.addWidget(filter_box)

        # Sort
        sort_box = QGroupBox("Sort By")
        sort_layout = QVBoxLayout()
        self.sort_combo = QComboBox()
        self.sort_combo.addItems([
            "Last Read", "Title", "Rating", "Date Added", "Progress %"
        ])
        self.sort_combo.currentTextChanged.connect(self._on_sort_changed)
        sort_layout.addWidget(self.sort_combo)
        sort_box.setLayout(sort_layout)
        sidebar_layout.addWidget(sort_box)

        sidebar_layout.addStretch()

        # Stats
        self.stats_label = QLabel("0 novels")
        self.stats_label.setObjectName("statsLabel")
        sidebar_layout.addWidget(self.stats_label)

        splitter.addWidget(sidebar)

        # === RIGHT CONTENT ===
        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(20, 18, 20, 16)
        content_layout.setSpacing(14)

        # Top toolbar
        toolbar = QHBoxLayout()
        toolbar.setSpacing(10)

        page_title = QLabel("My Library")
        page_title.setStyleSheet(f"font-size: 20px; font-weight: 700; color: {theme.TEXT_PRIMARY};")
        toolbar.addWidget(page_title)

        toolbar.addStretch()

        self.add_btn = QPushButton("+  Add Novel")
        self.add_btn.setObjectName("primaryButton")
        self.add_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.add_btn.setMinimumHeight(36)
        self.add_btn.clicked.connect(self._add_novel)
        toolbar.addWidget(self.add_btn)

        self.import_btn = QPushButton("Import")
        self.import_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.import_btn.setMinimumHeight(36)
        self.import_btn.clicked.connect(self._import_library)
        toolbar.addWidget(self.import_btn)

        self.export_btn = QPushButton("Export")
        self.export_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.export_btn.setMinimumHeight(36)
        self.export_btn.clicked.connect(self._export_excel)
        toolbar.addWidget(self.export_btn)

        content_layout.addLayout(toolbar)

        # Thin divider under the toolbar
        divider = QFrame()
        divider.setFrameShape(QFrame.Shape.HLine)
        divider.setStyleSheet(f"color: {theme.BORDER}; max-height: 1px;")
        content_layout.addWidget(divider)

        # Scroll area for novel grid
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")

        self.grid_container = QWidget()
        self.grid_layout = QGridLayout(self.grid_container)
        self.grid_layout.setSpacing(18)
        self.grid_layout.setContentsMargins(4, 12, 4, 12)
        self.grid_layout.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)

        self.scroll.setWidget(self.grid_container)
        content_layout.addWidget(self.scroll)

        splitter.addWidget(content)
        splitter.setSizes([250, 1050])

        # Status bar
        self.statusbar = QStatusBar()
        self.setStatusBar(self.statusbar)
        if self._api_error:
            self.statusbar.showMessage(
                "Ready - Browser extension API unavailable — port 7337 is already in use"
            )
        else:
            self.statusbar.showMessage(f"Ready - Browser extension API: localhost:{api_server.PORT}")

    def _apply_theme(self):
        """Apply the shared dark theme stylesheet."""
        self.setStyleSheet(theme.main_window_stylesheet())

    def _on_sort_changed(self, text: str):
        mapping = {
            "Last Read": "last_read",
            "Title": "title",
            "Rating": "rating",
            "Date Added": "date_added",
            "Progress %": "percent_complete",
        }
        self.current_sort = mapping.get(text, "last_read")
        self._refresh_library()

    def _get_active_filters(self):
        statuses = [s for s, cb in self.status_checks.items() if cb.isChecked()]
        return statuses

    def _compute_grid_columns(self) -> int:
        """How many card columns fit the current scroll viewport width."""
        card_span = NovelCard.CARD_WIDTH + self.grid_layout.spacing()  # card width + grid gap
        viewport_width = self.scroll.viewport().width()
        if viewport_width <= 0:
            return 4  # sane fallback before the window has been laid out/shown
        margins = self.grid_layout.contentsMargins()
        usable = viewport_width - margins.left() - margins.right()
        return max(1, usable // card_span)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        # Debounce: only reflow once the user stops dragging/resizing
        self._reflow_timer.start(120)

    def _reflow_grid(self):
        """Reposition existing cards into the current column count without
        re-fetching from the database or rebuilding the widgets."""
        if not self.novel_cards:
            return
        cols = self._compute_grid_columns()
        if cols == self._current_cols:
            return
        self._current_cols = cols
        for card in self.novel_cards.values():
            self.grid_layout.removeWidget(card)
        for i, card in enumerate(self.novel_cards.values()):
            row, col = divmod(i, cols)
            self.grid_layout.addWidget(card, row, col)

    def _show_empty_state(self, text: str):
        empty_label = QLabel(text)
        empty_label.setObjectName("emptyState")
        empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_label.setContentsMargins(0, 60, 0, 0)
        self.grid_layout.addWidget(empty_label, 0, 0)

    def _refresh_library(self):
        """Reload and display novels from database."""
        if not self.repo:
            return

        # Clear existing
        while self.grid_layout.count():
            item = self.grid_layout.takeAt(0)
            if item.widget():
                item.widget().hide()   # don't leave it painted until deletion runs
                item.widget().deleteLater()
        self.novel_cards.clear()

        # Fetch
        search = self.search_input.text().strip()
        statuses = self._get_active_filters()

        self.stats_label.setText("0 novels")
        if not statuses:
            # With every status unchecked, "no filter" would show everything,
            # which is the opposite of what the empty filter implies.
            self.statusbar.showMessage("No status filters selected — check at least one in Filters")
            self._show_empty_state(
                "No status filters selected\nCheck at least one status under Filters to see your novels."
            )
            return

        novels = self.repo.get_all(
            status_filter=statuses,
            search_text=search,
            sort_by=self.current_sort,
            sort_order="asc" if self.current_sort == "title" else "desc"
        )

        self.stats_label.setText(f"{len(novels)} novel{'s' if len(novels) != 1 else ''}")
        self.statusbar.showMessage(f"Loaded {len(novels)} novels")

        if not novels:
            self._show_empty_state("No novels found — click \u201c+ Add Novel\u201d to get started!")
            return

        # Populate grid
        cols = self._compute_grid_columns()
        self._current_cols = cols
        for i, novel in enumerate(novels):
            cover_bytes = None
            if novel.cover_image_id:
                cover_bytes = self._cover_cache.get(novel.cover_image_id)
                if cover_bytes is None:
                    cover_bytes = self.repo.get_cover(novel.cover_image_id)
                    if cover_bytes:
                        self._cover_cache[novel.cover_image_id] = cover_bytes

            card = NovelCard(novel, cover_bytes)
            card.clicked.connect(self._on_card_clicked)
            card.edit_requested.connect(self._on_card_edit)
            card.delete_requested.connect(self._on_card_delete)
            card.open_url_requested.connect(self._open_url)
            card.chapter_plus.connect(self._on_chapter_plus)
            card.read_requested.connect(self._open_reader)
            self.novel_cards[novel._id] = card

            row = i // cols
            col = i % cols
            self.grid_layout.addWidget(card, row, col)

    def _on_card_clicked(self, novel_id: str):
        self._on_card_edit(novel_id)

    def _on_card_edit(self, novel_id: str):
        novel = self.repo.get_by_id(novel_id)
        if not novel:
            return
        dialog = AddNovelDialog(self.repo, novel, self)
        dialog.novel_saved.connect(self._refresh_library)
        dialog.exec()

    def _on_card_delete(self, novel_id: str):
        reply = QMessageBox.question(
            self, "Confirm Delete",
            "Are you sure you want to delete this novel? This cannot be undone.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.repo.delete(novel_id)
            self._refresh_library()

    def _open_url(self, url: str):
        if url:
            webbrowser.open(url)

    def _open_reader(self, novel_id: str):
        """Open a novel in the built-in reader."""
        novel = self.repo.get_by_id(novel_id)
        if not novel or not novel.source_url:
            return
        is_new = self.reader_window is None
        if is_new:
            try:
                # Imported here: loading the browser engine is slow
                from ui.reader_window import ReaderWindow
                reader = ReaderWindow(self.repo)
            except Exception as e:
                QMessageBox.information(self, "Reader Not Available", reader_problem(e))
                return
            self.reader_window = reader
            self.reader_window.progress_changed.connect(self._on_reader_progress)
            self.reader_window.destroyed.connect(self._on_reader_closed)
        self.reader_window.open_novel(novel)
        if is_new:
            self.reader_window.showFullScreen()
        else:
            # Leaves it as you set it: full screen, maximized or a window
            self.reader_window.setWindowState(
                self.reader_window.windowState() & ~Qt.WindowState.WindowMinimized)
            self.reader_window.show()
        self.reader_window.raise_()
        self.reader_window.activateWindow()

    def _on_reader_closed(self):
        self.reader_window = None

    def _on_reader_progress(self, novel_id: str, chapter: str):
        novel = self._update_card(novel_id)
        if novel:
            self.statusbar.showMessage(f"Reading '{novel.title}', {ch.named(chapter)}", 3000)

    def _update_card(self, novel_id: str):
        """Re-read one novel and refresh its card in place."""
        card = self.novel_cards.get(novel_id)
        novel = self.repo.get_by_id(novel_id)
        if card and novel:
            card.set_novel(novel)
        return novel

    def _on_extension_chapter_update(self, novel_id: str, chapter: str):
        """Slot called (on the main thread) when the browser extension updates progress."""
        self._update_card(novel_id)
        self.statusbar.showMessage(f"Extension updated chapter -> {ch.display(chapter)}", 3000)

    def _on_chapter_plus(self, novel_id: str):
        novel = self.repo.get_by_id(novel_id)
        if novel and novel.is_up_to_date and novel.latest_chapter is not None:
            return  # nothing newer to mark (the card disables the button too)
        if novel:
            # The real next chapter from the site's list when known (2 -> 2.5
            # -> 3, gaps skipped, chapter 0 first from Not started), otherwise
            # the next whole chapter.
            next_chapter = novel.next_chapter
            # Records last_read and read_count the same way the browser
            # extension does
            self.repo.update_chapter_progress(novel_id, next_chapter, increment_read=True)
            self._update_card(novel_id)
            self.statusbar.showMessage(f"Updated '{novel.title}' to {ch.named(next_chapter)}", 3000)

    def _start_site_refresh(self, manual: bool = False):
        """Re-scrape every novel saved from a supported site to pull in the
        latest chapter, chapter list and status, then update each card. Runs
        at startup, every few hours while the app is open (since 2.4.0), and
        from View -> Check for New Chapters. Novels the site already marks
        Completed are skipped: they don't get new chapters."""
        if not self.repo:
            return
        worker = getattr(self, "refresh_worker", None)
        if worker is not None and worker.isRunning():
            if manual:
                self.statusbar.showMessage("Already checking for new chapters\u2026", 4000)
            return
        from scrapers import get_scraper_for_url
        all_novels = self.repo.get_all()
        # Every novel saved from a supported site (since v2.2.0 that's all of
        # them: Novelfire, NovelPhoenix, Wuxiaworld, FreeWebNovel, Flame, MangaFire,
        # MVLEMPYR, NovelHall).
        novelfire_novels = [
            n for n in all_novels
            if n.source_url and get_scraper_for_url(n.source_url) is not None
            and n.site_status != "completed"
        ]
        if not novelfire_novels:
            if manual:
                self.statusbar.showMessage("No novels from a supported site to check.", 5000)
            return
        self._refresh_candidates = len(novelfire_novels)

        self.statusbar.showMessage(
            f"Auto-refreshing {len(novelfire_novels)} novel(s) in background…"
        )
        self.refresh_worker = NovelRefreshWorker(novelfire_novels)
        self.refresh_worker.novel_updated.connect(self._on_novel_refreshed)
        self.refresh_worker.finished.connect(self._on_refresh_finished)
        self.refresh_worker.start()

    def _on_novel_refreshed(self, novel_id: str, result):
        """Called (on main thread) for each novel the refresh worker finishes.
        Shows the new site data on the card right away; the save happens once,
        for all novels, when the refresh finishes (see _flush_refresh).
        Updates site data only: never your current chapter, never last_read,
        and never a status you set to Dropped or Planned."""
        novel = self.repo.get_by_id(novel_id)
        if not novel:
            return
        changed = apply_scrape_result(novel, result)
        # Queue the result even when nothing visible changed: apply_scrape_result
        # also stamps last_scraped, and that should reach the file too.
        self._pending_refresh[novel_id] = result
        if changed:
            card = self.novel_cards.get(novel_id)
            if card:
                card.set_novel(novel)
                card.mark_updated()
        if len(self._pending_refresh) >= 25:
            self._flush_refresh()  # bound what an interrupted refresh could lose

    def _flush_refresh(self) -> int:
        """Save pending auto-refresh results in one write. Each novel is
        re-read first, so progress the extension recorded (or an edit you
        saved) while the refresh was running isn't overwritten."""
        pending, self._pending_refresh = self._pending_refresh, {}
        to_save = []
        for novel_id, result in pending.items():
            novel = self.repo.get_by_id(novel_id)
            if novel:
                apply_scrape_result(novel, result)
                to_save.append(novel)
        return self.repo.update_many(to_save)

    # Kept for older call sites; the refresh covers every supported site.
    _start_novelfire_refresh = _start_site_refresh

    def _on_refresh_finished(self, count: int):
        self._flush_refresh()
        if count == 0 and getattr(self, "_refresh_candidates", 0) and self._refresh_retries < REFRESH_MAX_RETRIES:
            # No site answered at all: most likely no network yet (e.g. right
            # after Windows sign-in). Try again shortly instead of waiting hours.
            self._refresh_retries += 1
            QTimer.singleShot(REFRESH_RETRY_MS, self._start_site_refresh)
        elif count:
            self._refresh_retries = 0
        msg = (
            f"Auto-refresh complete — {count} novel(s) checked."
            if count else "Auto-refresh complete — no novels could be checked."
        )
        self.statusbar.showMessage(msg, 6000)

    def _add_novel(self):
        dialog = AddNovelDialog(self.repo, parent=self)
        dialog.novel_saved.connect(self._refresh_library)
        dialog.exec()

    def _export_excel(self):
        path, chosen = QFileDialog.getSaveFileName(
            self, "Export Library",
            str(EXPORTS_DIR / "novel_library.xlsx"),
            "Excel workbook (*.xlsx);;CSV (*.csv);;JSON (*.json);;XML (*.xml)"
        )
        if not path:
            return
        # A name typed without an extension follows the chosen file type
        import os.path
        if os.path.splitext(path)[1].lower().lstrip(".") not in exporting.EXPORT_FORMATS:
            wanted = chosen.rsplit("*.", 1)[-1].rstrip(")") if "*." in chosen else "xlsx"
            path = f"{path}.{wanted}"

        self.export_btn.setEnabled(False)
        self.export_btn.setText("Exporting...")

        self.export_worker = ExportWorker(self.repo, path)
        self.export_worker.finished.connect(self._on_export_done)
        self.export_worker.error.connect(self._on_export_error)
        self.export_worker.start()

    def _on_export_done(self, path: str):
        self.export_btn.setEnabled(True)
        self.export_btn.setText("Export")
        msg = "Library exported to:" + chr(10) + path
        QMessageBox.information(self, "Export Complete", msg)

    def _on_export_error(self, msg: str):
        self.export_btn.setEnabled(True)
        self.export_btn.setText("Export")
        QMessageBox.critical(self, "Export Failed", msg)

    # Import (2.4.0)

    def _import_library(self):
        """File -> Import Library: read a CSV/JSON/XML file, show what would
        happen, add the chosen entries, then complete them in the background."""
        if not self.repo:
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "Import Library", str(EXPORTS_DIR),
            "Library files (*.csv *.json *.xml *.txt);;CSV (*.csv);;JSON (*.json);;XML (*.xml);;"
            "MangaFire text export (*.txt)"
        )
        if not path:
            return
        try:
            import_file = importing.read_import_file(path)
        except importing.ImportFileError as e:
            QMessageBox.warning(self, "Can't Import This File", str(e))
            return
        plan = importing.build_plan(import_file, self.repo.get_all())
        dialog = ImportPreviewDialog(import_file, plan, self)
        if dialog.exec() != ImportPreviewDialog.DialogCode.Accepted:
            return
        result = importing.apply_plan(self.repo, dialog.selected_plan(), dialog.site_hint())
        self._refresh_library()

        parts = [f"{len(result.created)} added"]
        if result.updated:
            parts.append(f"{len(result.updated)} updated")
        message = "Import finished: " + ", ".join(parts) + "."
        if result.snapshot:
            message += f"\nYour library before the import was saved as {result.snapshot.name} in the backups folder."
        complete = import_file.kind == importing.KIND_OURS
        todo = [n for n in result.created if importing.needs_enrich(n, complete)]
        if todo:
            # Entries from this app's own export only need a cover, unless
            # their latest chapter is missing or their link is still to find
            full = None if not complete else {
                n._id for n in todo if not n.latest_chapter or not n.source_url}
            message += (f"\n\n{len(todo)} new entr{'ies' if len(todo) != 1 else 'y'} will now get their "
                        "links, details and covers in the background.")
            self._enqueue_enrich(todo, full, show_progress=True)
        QMessageBox.information(self, "Import Library", message)

    def _enqueue_enrich(self, novels, full_scrape_ids=None, show_progress=False):
        self._enrich_queue.append((list(novels), full_scrape_ids, show_progress))
        self._start_next_enrich()

    def _start_next_enrich(self):
        if self.enrich_worker is not None and self.enrich_worker.isRunning():
            return
        if not self._enrich_queue:
            return
        novels, full_ids, show_progress = self._enrich_queue.pop(0)
        self._enrich_report = {"ok": 0, "problems": [], "show": show_progress}
        self.enrich_worker = EnrichWorker(novels, full_ids)
        self.enrich_worker.progress.connect(self._on_enrich_progress)
        self.enrich_worker.item_done.connect(self._on_enrich_item)
        self.enrich_worker.finished_all.connect(self._on_enrich_finished)
        if show_progress:
            self._enrich_progress = QProgressDialog(
                "Finding links and details\u2026", "Stop", 0, len(novels), self)
            self._enrich_progress.setWindowTitle("Import Library")
            self._enrich_progress.setWindowModality(Qt.WindowModality.NonModal)
            self._enrich_progress.setMinimumDuration(0)
            self._enrich_progress.canceled.connect(self.enrich_worker.requestInterruption)
            self._enrich_progress.show()
        self.enrich_worker.start()

    def _on_enrich_progress(self, done: int, total: int, title: str):
        text = f"Finding links and details ({done + 1} of {total}): {title}"
        if self._enrich_progress is not None:
            self._enrich_progress.setValue(done)
            self._enrich_progress.setLabelText(text)
        self.statusbar.showMessage(text)

    def _on_enrich_item(self, outcome):
        novel = importing.apply_enrich(self.repo, outcome)
        if novel is not None:
            if outcome.cover_bytes and novel.cover_image_id:
                self._cover_cache.pop(novel.cover_image_id, None)
            card = self.novel_cards.get(novel._id)
            if card:
                card.set_novel(novel)
        if self._enrich_report is not None:
            if outcome.error:
                self._enrich_report["problems"].append(f"{outcome.title}: {outcome.error}")
            else:
                self._enrich_report["ok"] += 1

    def _on_enrich_finished(self, done: int, total: int):
        report = self._enrich_report or {"ok": 0, "problems": [], "show": False}
        if self._enrich_progress is not None:
            self._enrich_progress.close()
            self._enrich_progress = None
        self._refresh_library()       # new covers need the cards rebuilt
        stopped = done < total
        summary = f"Completed {report['ok']} of {total}" + (" (stopped)" if stopped else "")
        self.statusbar.showMessage(summary, 8000)
        if report["show"] and (report["problems"] or stopped):
            lines = report["problems"][:15]
            more = len(report["problems"]) - len(lines)
            text = summary + "."
            if lines:
                text += "\n\nNot everything was found for:\n" + "\n".join("\u2022 " + line for line in lines)
                if more > 0:
                    text += f"\n\u2026and {more} more."
                text += "\n\nYou can paste a series link with Edit; the next refresh then fills in the rest."
            QMessageBox.information(self, "Import Library", text)
        self._enrich_report = None
        self._start_next_enrich()

    def _on_extension_novel_added(self, novel_id: str):
        """Slot (main thread) for "Add to Library" in the browser extension:
        show the new card and fetch its details, cover and chapter list."""
        self._refresh_library()
        novel = self.repo.get_by_id(novel_id)
        if novel:
            self.statusbar.showMessage(f"Added '{novel.title}' from the browser extension", 5000)
            self._enqueue_enrich([novel])

    # Updates (2.4.0)

    def _set_auto_update(self, enabled: bool):
        cfg = load_config()
        cfg["check_for_updates"] = bool(enabled)
        save_config(cfg)

    def _maybe_check_updates(self):
        if updates.check_due(load_config()):
            self._check_for_updates(manual=False)

    def _check_for_updates(self, manual: bool = False):
        if self.update_worker is not None and self.update_worker.isRunning():
            return
        self._update_check_manual = manual
        self.update_worker = UpdateWorker()
        self.update_worker.done.connect(self._on_update_result)
        self.update_worker.failed.connect(self._on_update_failed)
        self.update_worker.start()
        if manual:
            self.statusbar.showMessage("Checking GitHub for a new version\u2026", 4000)

    def _on_update_failed(self, msg: str):
        if self._update_check_manual:
            QMessageBox.warning(self, "Check for Updates",
                                f"Couldn't reach GitHub to check for a new version.\n\n{msg}")

    def _on_update_result(self, release):
        import datetime
        cfg = load_config()
        cfg["last_update_check"] = datetime.datetime.utcnow().replace(microsecond=0).isoformat()
        save_config(cfg)
        manual = self._update_check_manual
        if not updates.worth_offering(release, APP_VERSION, cfg, manual=manual):
            if manual:
                QMessageBox.information(self, "Check for Updates",
                                        f"You're up to date: Library of Yore {APP_VERSION} is the latest version.")
            return
        if not self.isVisible() and getattr(self, "tray_icon", None) and not manual:
            # Started hidden in the tray: say so quietly, ask when the window opens
            self._pending_release = release
            self.tray_icon.showMessage(
                "Library of Yore", f"Version {release.tag.lstrip('vV')} is available. Open the library to update.",
                QSystemTrayIcon.MessageIcon.Information, 5000)
            return
        self._show_update_dialog(release)

    def _show_update_dialog(self, release):
        version = release.tag.lstrip("vV")
        box = QMessageBox(self)
        box.setWindowTitle("Update Available")
        box.setIcon(QMessageBox.Icon.Information)
        box.setText(f"<b>Library of Yore {version}</b> is available. You have {APP_VERSION}.")
        notes = updates.short_notes(release.notes)
        box.setInformativeText(
            (notes + "\n\n" if notes else "")
            + "Download opens the release page on GitHub. Install the new version over this one; "
              "your library stays where it is. Remember to update the browser extension too.")
        download = box.addButton("Download", QMessageBox.ButtonRole.AcceptRole)
        skip = box.addButton("Skip This Version", QMessageBox.ButtonRole.RejectRole)
        box.addButton("Later", QMessageBox.ButtonRole.DestructiveRole)
        box.setDefaultButton(download)
        box.exec()
        clicked = box.clickedButton()
        if clicked is download:
            webbrowser.open(release.page_url or updates.RELEASES_PAGE)
        elif clicked is skip:
            cfg = load_config()
            cfg["skipped_version"] = version
            save_config(cfg)

    def _show_about(self):
        from config import APP_VERSION
        QMessageBox.about(
            self, "About Library of Yore",
            f"<h2>Library of Yore v{APP_VERSION}</h2>"
            "<p>A desktop bookmark tracker for web novels.</p>"
            "<p>Supports: Novelfire, NovelPhoenix, Wuxiaworld, FreeWebNovel, "
            "Flame Comics (novels and manga), MangaFire (manga), MVLEMPYR, NovelHall</p>"
            "<p>Built with Python and PyQt6. Stored locally — no database server required.</p>"
            f"<p><b>Browser Extension API:</b> localhost:{api_server.PORT}</p>"
        )

    def _show_api_error(self):
        if not self._api_error:
            return
        QMessageBox.warning(
            self, "Browser Extension API",
            "Library of Yore could not start its local API server, so the "
            "browser extension can't connect right now.\n\n"
            "Another copy of the app or another program may already be using "
            f"port {api_server.PORT}.\n\n"
            "Everything else in the app still works."
        )

    def _setup_tray(self):
        """Create the system tray icon so the app keeps running when the window is closed."""
        try:
            if not QSystemTrayIcon.isSystemTrayAvailable():
                self._tray_available = False
                return

            self.tray_icon = QSystemTrayIcon(QIcon(get_asset_path("logo.ico")), self)
            self.tray_icon.setToolTip("Library of Yore — tracking in background")

            tray_menu = QMenu()

            open_action = QAction("Open Library", self)
            open_action.triggered.connect(self._show_window)
            tray_menu.addAction(open_action)

            tray_menu.addSeparator()

            quit_action = QAction("Quit", self)
            quit_action.triggered.connect(self._quit_app)
            tray_menu.addAction(quit_action)

            self.tray_icon.setContextMenu(tray_menu)
            # Single-click or double-click the tray icon -> reopen window
            self.tray_icon.activated.connect(self._on_tray_activated)
            self.tray_icon.show()
            self._tray_available = True
        except Exception:
            # No usable tray: closing the window must then really quit,
            # otherwise the app would keep running invisibly.
            self._tray_available = False

    def _show_window(self):
        if self.isMaximized():
            self.showMaximized()
        else:
            self.showNormal()
        self.raise_()
        self.activateWindow()
        if self._pending_release is not None:
            release, self._pending_release = self._pending_release, None
            QTimer.singleShot(0, lambda: self._show_update_dialog(release))

    def _on_tray_activated(self, reason):
        if reason in (QSystemTrayIcon.ActivationReason.Trigger,
                      QSystemTrayIcon.ActivationReason.DoubleClick):
            self._show_window()

    def _shutdown(self):
        """One cleanup path for every real quit (File -> Exit, tray Quit, or a
        window close that doesn't hide to the tray). Safe to call twice."""
        if self._shut_down:
            return
        self._shut_down = True

        if self.reader_window is not None:
            self.reader_window.close()   # saves where you stopped

        # Stop listening to the refresh worker before tearing down storage,
        # so a late result can't touch a closed library.
        worker = getattr(self, "refresh_worker", None)
        if worker is not None:
            try:
                worker.novel_updated.disconnect(self._on_novel_refreshed)
                worker.finished.disconnect(self._on_refresh_finished)
            except (TypeError, RuntimeError):
                pass
            # Ask it to stop after the page it's on, and give that page time to
            # finish, so the thread isn't torn down mid-load at exit
            worker.requestInterruption()
            worker.wait(10000)

        try:
            if self._pending_refresh:
                self._flush_refresh()
        except Exception:
            pass

        # Stop completing imported entries; what's been saved stays saved
        enrich = getattr(self, "enrich_worker", None)
        if enrich is not None:
            try:
                enrich.item_done.disconnect(self._on_enrich_item)
                enrich.finished_all.disconnect(self._on_enrich_finished)
            except (TypeError, RuntimeError):
                pass
            enrich.requestInterruption()
            enrich.wait(10000)

        try:
            api_server.stop()
        except Exception:
            pass

        try:
            from database.connection import close_db
            close_db()
        except Exception:
            pass

        try:
            if getattr(self, "tray_icon", None):
                self.tray_icon.hide()
        except Exception:
            pass

        # setQuitOnLastWindowClosed(False) is needed for the tray behaviour,
        # so a real quit must ask Qt explicitly.
        QApplication.quit()

    def _quit_app(self):
        """Fully exit. Unlike closing the window, this is never a hide."""
        self._force_quit = True
        self.close()

    def _set_close_to_tray(self, enabled: bool):
        """File -> Keep Running in Tray When Closed toggled on or off."""
        cfg = load_config()
        cfg["close_to_tray"] = bool(enabled)
        save_config(cfg)

    def closeEvent(self, event):
        keep_running = self._tray_available and self.close_to_tray_action.isChecked()
        if self._force_quit or not keep_running:
            # Real quit: File -> Exit / tray Quit, no tray to hide into, or
            # the user turned off running in the tray.
            self._force_quit = True
            self._shutdown()
            event.accept()
            return

        # Hide to tray instead of closing
        event.ignore()
        self.hide()
        if not self._tray_hint_shown:
            self._tray_hint_shown = True
            self.tray_icon.showMessage(
                "Library of Yore",
                "Still tracking in the background. Right-click the tray icon to quit.",
                QSystemTrayIcon.MessageIcon.Information,
                3000
            )

    def _maybe_ask_startup(self):
        """Ask once, on the first normal launch, whether the app may start
        with Windows. Answering stores the choice and never asks again."""
        if self._start_minimized or os.environ.get("LIBRARYOFYORE_NO_STARTUP_PROMPT"):
            return

        cfg = load_config()
        if cfg.get("startup_prompt_shown"):
            # Keep the stored command pointing at the current exe/python path
            # (a portable build may have been moved since last time).
            if cfg.get("run_at_startup") and startup.is_supported():
                startup.enable()
            return

        if not startup.is_supported():
            cfg["startup_prompt_shown"] = True
            save_config(cfg)
            return

        reply = QMessageBox.question(
            self, "Start with Windows",
            "Start Library of Yore automatically when you sign in to Windows?\n\n"
            "It will open hidden in the system tray so it can keep tracking your "
            "reading without getting in the way. You can change this later under "
            "File -> Start with Windows.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes,
        )

        cfg["startup_prompt_shown"] = True
        if reply == QMessageBox.StandardButton.Yes:
            ok = startup.enable()
            cfg["run_at_startup"] = ok
            if not ok:
                QMessageBox.warning(
                    self, "Start with Windows",
                    "Windows wouldn't accept the startup entry. You can try again "
                    "from File -> Start with Windows."
                )
        else:
            startup.disable()
            cfg["run_at_startup"] = False
        save_config(cfg)
        if hasattr(self, "startup_action"):
            self.startup_action.blockSignals(True)
            self.startup_action.setChecked(startup.is_enabled())
            self.startup_action.blockSignals(False)

    def _set_startup_enabled(self, enabled: bool):
        """File -> Start with Windows toggled on or off."""
        ok = startup.set_enabled(enabled)
        actual = startup.is_enabled()

        cfg = load_config()
        cfg["startup_prompt_shown"] = True
        cfg["run_at_startup"] = actual
        save_config(cfg)

        if hasattr(self, "startup_action"):
            self.startup_action.blockSignals(True)
            self.startup_action.setChecked(actual)
            self.startup_action.blockSignals(False)

        if not ok or actual != enabled:
            QMessageBox.warning(
                self, "Start with Windows",
                "Windows wouldn't update the startup setting. "
                "Try running the app normally (not from a temporary folder) and again."
            )
