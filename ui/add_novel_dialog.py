"""Dialog for adding or editing a novel with scraping support."""
import dataclasses
import datetime
import webbrowser
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QTextEdit, QSpinBox, QComboBox, QFormLayout, QGroupBox,
    QMessageBox, QProgressDialog, QFileDialog, QCompleter, QSplitter,
    QFrame, QSizePolicy, QScrollArea, QWidget
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtGui import QPixmap, QRegularExpressionValidator
from PyQt6.QtCore import QRegularExpression

from database.models import Novel, NovelRepository, CONTENT_TYPES, TYPE_AWARE_SOURCES
from utils import chapters as ch
from utils.matching import is_site_name
from scrapers import get_scraper_for_url
from utils.helpers import download_image, bytes_to_pixmap
from config import STATUSES, get_asset_path
from ui import theme


class ScrapeWorker(QThread):
    """Background worker to scrape novel metadata. Also downloads the cover
    here, off the UI thread (before v2.0.2 the cover download ran on the UI
    thread and froze the dialog)."""
    finished = pyqtSignal(object, object)  # ScraperResult, cover bytes or None
    error = pyqtSignal(str)

    def __init__(self, url: str):
        super().__init__()
        self.url = url

    def run(self):
        scraper = get_scraper_for_url(self.url)
        if not scraper:
            self.error.emit("No scraper available for this URL.")
            return
        try:
            result = scraper.scrape(self.url)
        except Exception as e:
            self.error.emit(str(e))
            return
        cover_bytes = None
        if result.success and result.cover_url:
            try:
                cover_bytes = download_image(result.cover_url, fallback_referer=self.url)
            except Exception:
                cover_bytes = None  # metadata still fills in; cover can be retried
        self.finished.emit(result, cover_bytes)


class CoverWorker(QThread):
    """Background cover download for the "Download from URL" button. Accepts
    a direct image URL, or a novel page URL on a supported site (in which case
    the page is scraped for its cover first)."""
    finished = pyqtSignal(bytes, str)  # image bytes, the image URL used
    error = pyqtSignal(str)

    def __init__(self, url: str):
        super().__init__()
        self.url = url

    def run(self):
        try:
            image_url = self.url
            scraper = get_scraper_for_url(self.url)
            if scraper:
                result = scraper.scrape(self.url)
                if not result.cover_url:
                    self.error.emit("No cover image found on that page.")
                    return
                image_url = result.cover_url
            self.finished.emit(download_image(image_url, fallback_referer=self.url), image_url)
        except Exception as e:
            self.error.emit(str(e))


class AddNovelDialog(QDialog):
    """Dialog to add a new novel or edit existing one."""

    novel_saved = pyqtSignal()

    def __init__(self, repo: NovelRepository, novel: Novel = None, parent=None):
        super().__init__(parent)
        self.repo = repo
        self.novel = novel
        self.is_edit = novel is not None
        self.cover_image_bytes = None
        self.scraped_cover_url = ""
        # True once the cover is loaded, downloaded or cleared in this dialog;
        # an untouched cover is left exactly as it is on save.
        self.cover_changed = False
        self.cover_source_url = novel.cover_url if novel else ""
        self.scraped_site_status = ""
        # Chapter list / locked list (range strings) from the site. Kept from
        # the stored novel when editing; replaced when Fetch Metadata runs.
        self.chapter_list = novel.chapter_list if novel else ""
        self.locked_list = novel.locked_list if novel else ""
        self.scrape_worker = None
        self.cover_worker = None

        self.setWindowTitle("Edit Novel" if self.is_edit else "Add Novel")
        self.setMinimumSize(750, 600)
        self.resize(800, 800)
        self._build_ui()
        self._loaded_form = {}
        if self.is_edit:
            self._load_novel_data()
            # What the form showed when it opened: Save applies only fields
            # that differ from this (see _save_novel).
            self._loaded_form = self._collect_form()

    def keyPressEvent(self, event):
        """Block Enter/Return from triggering any button in the dialog.
        The URL field's returnPressed signal handles Enter there explicitly."""
        from PyQt6.QtCore import Qt as _Qt
        if event.key() in (_Qt.Key.Key_Return, _Qt.Key.Key_Enter):
            event.ignore()
            return
        super().keyPressEvent(event)

    def _build_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setSpacing(16)
        main_layout.setContentsMargins(24, 24, 24, 24)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")

        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setSpacing(20)
        layout.setContentsMargins(0, 0, 12, 0)

        # === SOURCE URL SECTION ===
        url_group = QGroupBox("Source URL (Auto-Fill)")
        url_group.setStyleSheet(self._groupbox_style())
        url_layout = QHBoxLayout()
        url_layout.setSpacing(10)
        url_layout.setContentsMargins(16, 20, 16, 16)

        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText("https://www.webnovel.com/book/...  or  https://novelfire.net/novel/...")
        self.url_input.setMinimumHeight(36)
        self.url_input.textChanged.connect(self._on_url_changed)
        self.url_input.returnPressed.connect(self._start_scrape)   # Enter in URL field -> fetch
        url_layout.addWidget(self.url_input, stretch=3)

        self.fetch_btn = QPushButton("Fetch Metadata")
        self.fetch_btn.setObjectName("primaryButton")
        self.fetch_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.fetch_btn.setAutoDefault(False)
        self.fetch_btn.setToolTip("Scrape title, cover, chapters from the URL")
        self.fetch_btn.setMinimumHeight(36)
        self.fetch_btn.setEnabled(False)
        self.fetch_btn.clicked.connect(self._start_scrape)
        url_layout.addWidget(self.fetch_btn, stretch=1)

        self.open_url_btn = QPushButton("Open")
        self.open_url_btn.setAutoDefault(False)
        self.open_url_btn.setMinimumHeight(36)
        self.open_url_btn.setEnabled(False)
        self.open_url_btn.clicked.connect(self._open_source_url)
        url_layout.addWidget(self.open_url_btn, stretch=0)

        url_group.setLayout(url_layout)
        layout.addWidget(url_group)

        # Inline fetch-status label (replaces the pop-up confirmation)
        self.fetch_status_label = QLabel("")
        self.fetch_status_label.setStyleSheet(f"color: {theme.SUCCESS}; font-size: 11px; padding: 0 4px; font-weight: 600;")
        self.fetch_status_label.setVisible(False)
        layout.addWidget(self.fetch_status_label)
        splitter = QSplitter(Qt.Orientation.Horizontal)

        # Left: Cover
        cover_widget = QWidget()
        cover_layout = QVBoxLayout(cover_widget)
        cover_layout.setContentsMargins(0, 0, 0, 0)
        cover_layout.setSpacing(12)

        cover_group = QGroupBox("Cover Image")
        cover_group.setStyleSheet(self._groupbox_style())
        cover_inner = QVBoxLayout()
        cover_inner.setContentsMargins(16, 20, 16, 16)
        cover_inner.setSpacing(12)

        self.cover_label = QLabel("No cover")
        self.cover_label.setFixedSize(200, 300)
        self.cover_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.cover_label.setStyleSheet(f"background-color: {theme.BG_SUNKEN}; border: 1px solid {theme.BORDER}; border-radius: 8px; color: {theme.TEXT_MUTED}; font-size: 13px;")
        cover_inner.addWidget(self.cover_label, alignment=Qt.AlignmentFlag.AlignCenter)

        self.load_cover_btn = QPushButton("Load from File")
        self.load_cover_btn.setAutoDefault(False)
        self.load_cover_btn.setMinimumHeight(32)
        self.load_cover_btn.clicked.connect(self._load_cover_from_file)
        cover_inner.addWidget(self.load_cover_btn)

        self.download_cover_btn = QPushButton("Download from URL")
        self.download_cover_btn.setAutoDefault(False)
        self.download_cover_btn.setMinimumHeight(32)
        self.download_cover_btn.clicked.connect(self._download_cover_from_url)
        self.download_cover_btn.setEnabled(False)
        cover_inner.addWidget(self.download_cover_btn)

        self.clear_cover_btn = QPushButton("Clear Cover")
        self.clear_cover_btn.setAutoDefault(False)
        self.clear_cover_btn.setMinimumHeight(32)
        self.clear_cover_btn.clicked.connect(self._clear_cover)
        cover_inner.addWidget(self.clear_cover_btn)

        cover_group.setLayout(cover_inner)
        cover_layout.addWidget(cover_group)
        cover_layout.addStretch()

        splitter.addWidget(cover_widget)

        # Right: Form Fields
        form_widget = QWidget()
        form_layout = QVBoxLayout(form_widget)
        form_layout.setContentsMargins(0, 0, 0, 0)
        form_layout.setSpacing(16)

        details_group = QGroupBox("Novel Details")
        details_group.setStyleSheet(self._groupbox_style())
        form = QFormLayout()
        form.setSpacing(14)
        form.setContentsMargins(16, 20, 16, 16)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)

        self.title_input = QLineEdit()
        self.title_input.setPlaceholderText("Novel title")
        self.title_input.setMinimumHeight(32)
        form.addRow("Title *", self.title_input)

        self.author_input = QLineEdit()
        self.author_input.setPlaceholderText("Author name")
        self.author_input.setMinimumHeight(32)
        form.addRow("Author", self.author_input)

        # Chapter inputs
        chapter_widget = QWidget()
        chapter_layout = QHBoxLayout(chapter_widget)
        chapter_layout.setContentsMargins(0, 0, 0, 0)
        chapter_layout.setSpacing(16)

        # Chapter numbers can be decimals (2.5, 0.01). Left empty, Current
        # means "not started", which is different from chapter 0.
        chapter_validator = QRegularExpressionValidator(QRegularExpression(
            r"^(\d{0,7}(\.\d{0,3})?|(book|volume|vol\.?)\s+\d{1,4}[\s,]+(chapter|ch)\.?\s*\d{1,5}(\.\d{0,3})?)$",
            QRegularExpression.PatternOption.CaseInsensitiveOption))

        self.current_chapter_input = QLineEdit()
        self.current_chapter_input.setValidator(chapter_validator)
        self.current_chapter_input.setPlaceholderText("Not started")
        self.current_chapter_input.setToolTip("Last chapter you read, e.g. 12 or 2.5. Leave empty if you haven't started.")
        self.current_chapter_input.setMinimumHeight(32)
        self.current_chapter_input.setMaximumWidth(110)
        chapter_layout.addWidget(QLabel("Current:"))
        chapter_layout.addWidget(self.current_chapter_input)

        self.latest_chapter_input = QLineEdit()
        self.latest_chapter_input.setValidator(chapter_validator)
        self.latest_chapter_input.setPlaceholderText("Unknown")
        self.latest_chapter_input.setToolTip("Highest chapter number the site has (filled in by Fetch Metadata).")
        self.latest_chapter_input.setMinimumHeight(32)
        self.latest_chapter_input.setMaximumWidth(110)
        chapter_layout.addWidget(QLabel("Latest:"))
        chapter_layout.addWidget(self.latest_chapter_input)

        chapter_layout.addStretch()
        form.addRow("Chapters", chapter_widget)

        self.chapter_list_label = QLabel()
        self.chapter_list_label.setStyleSheet(f"color: {theme.TEXT_MUTED}; font-size: 11px;")
        self.chapter_list_label.setWordWrap(True)
        form.addRow("", self.chapter_list_label)
        self._update_chapter_list_label()

        # Type
        self.type_combo = QComboBox()
        self.type_combo.addItems([t.title() for t in CONTENT_TYPES])
        self.type_combo.setMinimumHeight(32)
        form.addRow("Type", self.type_combo)

        # Status
        self.status_combo = QComboBox()
        self.status_combo.addItems([s.title() for s in STATUSES])
        self.status_combo.setMinimumHeight(32)
        form.addRow("Status", self.status_combo)

        # Rating
        self.rating_spin = QSpinBox()
        self.rating_spin.setRange(0, 10)
        self.rating_spin.setSuffix(" / 10")
        self.rating_spin.setMinimumHeight(32)
        self.rating_spin.setMinimumWidth(80)
        form.addRow("Your Rating", self.rating_spin)

        # Genres
        self.genres_input = QLineEdit()
        self.genres_input.setPlaceholderText("Fantasy, Romance, Action (comma separated)")
        self.genres_input.setMinimumHeight(32)
        form.addRow("Genres", self.genres_input)

        details_group.setLayout(form)
        form_layout.addWidget(details_group)

        # Text sections
        text_group = QGroupBox("Description & Notes")
        text_group.setStyleSheet(self._groupbox_style())
        text_inner = QVBoxLayout()
        text_inner.setContentsMargins(16, 20, 16, 16)
        text_inner.setSpacing(12)

        self.synopsis_input = QTextEdit()
        self.synopsis_input.setPlaceholderText("Auto-fetched synopsis will appear here...")
        self.synopsis_input.setMinimumHeight(100)
        self.synopsis_input.setMaximumHeight(150)
        text_inner.addWidget(QLabel("Synopsis"))
        text_inner.addWidget(self.synopsis_input)

        self.notes_input = QTextEdit()
        self.notes_input.setPlaceholderText("Your personal notes about this novel...")
        self.notes_input.setMinimumHeight(80)
        self.notes_input.setMaximumHeight(120)
        text_inner.addWidget(QLabel("Notes"))
        text_inner.addWidget(self.notes_input)

        text_group.setLayout(text_inner)
        form_layout.addWidget(text_group)
        form_layout.addStretch()

        splitter.addWidget(form_widget)
        splitter.setSizes([260, 540])
        layout.addWidget(splitter)

        # === BUTTONS ===
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(12)

        btn_layout.addStretch()

        self.save_btn = QPushButton("Save Novel")
        self.save_btn.setObjectName("saveButton")
        self.save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.save_btn.setAutoDefault(False)
        self.save_btn.setMinimumHeight(40)
        self.save_btn.setMinimumWidth(140)
        self.save_btn.clicked.connect(self._save_novel)
        btn_layout.addWidget(self.save_btn)

        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cancel_btn.setAutoDefault(False)
        self.cancel_btn.setMinimumHeight(40)
        self.cancel_btn.setMinimumWidth(100)
        self.cancel_btn.clicked.connect(self.reject)
        btn_layout.addWidget(self.cancel_btn)

        # buttons moved outside scroll area below

        scroll.setWidget(container)
        main_layout.addWidget(scroll)

        # === BUTTONS (outside scroll, always visible) ===
        btn_separator = QFrame()
        btn_separator.setFrameShape(QFrame.Shape.HLine)
        btn_separator.setStyleSheet(f"color: {theme.BORDER};")
        main_layout.addWidget(btn_separator)
        main_layout.addLayout(btn_layout)

        # Global style — shared with the main window / setup wizard
        self.setStyleSheet(theme.dialog_stylesheet())

    @staticmethod
    def _show_chapter(box, chapter):
        """A chapter in its box, which is wider for "Volume 12 Ch. 345"."""
        box.setMaximumWidth(150 if ch.split_book(chapter) else 110)
        box.setText(ch.display(chapter, empty=""))
        box.setCursorPosition(0)

    def _update_chapter_list_label(self):
        chapters = ch.decode_ranges(self.chapter_list)
        if chapters:
            locked = len(ch.decode_ranges(self.locked_list))
            text = f"Site chapter list: {len(chapters)} chapters ({ch.display(chapters[0])} to {ch.display(chapters[-1])})"
            if locked:
                text += f", {locked} locked"
            text += ". +1 follows this list, including decimals and gaps."
        else:
            text = "No chapter list from the site: +1 goes to the next whole chapter."
        self.chapter_list_label.setText(text)

    def _groupbox_style(self):
        # Group boxes already pick up their look from the shared stylesheet;
        # kept as a no-op call site so existing setStyleSheet(...) calls above
        # don't need to change.
        return ""

    def _on_url_changed(self, text: str):
        has_url = bool(text.strip())
        self.fetch_btn.setEnabled(has_url)
        self.open_url_btn.setEnabled(has_url)
        self.download_cover_btn.setEnabled(has_url or bool(self.scraped_cover_url))

    def _start_scrape(self):
        url = self.url_input.text().strip()
        if not url:
            return
        # Enter in the URL field can fire again while the first fetch is still
        # running; one worker at a time keeps the results from interleaving.
        if self.scrape_worker is not None and self.scrape_worker.isRunning():
            return

        self.fetch_btn.setEnabled(False)
        self.fetch_btn.setText("Fetching...")

        self.scrape_worker = ScrapeWorker(url)
        self.scrape_worker.finished.connect(self._on_scrape_finished)
        self.scrape_worker.error.connect(self._on_scrape_error)
        self.scrape_worker.start()

    def _on_scrape_finished(self, result, cover_bytes=None):
        self.fetch_btn.setEnabled(True)
        self.fetch_btn.setText("Fetch Metadata")

        if not result.success:
            QMessageBox.warning(self, "Scrape Failed", result.error_message or "Unknown error")
            return

        if result.title and (not self.title_input.text()
                             or is_site_name(self.title_input.text(), self.url_input.text())):
            self.title_input.setText(result.title)
        if result.author and not self.author_input.text():
            self.author_input.setText(result.author)
        if result.synopsis and not self.synopsis_input.toPlainText():
            self.synopsis_input.setPlainText(result.synopsis)
        if result.latest_chapter:
            self._show_chapter(self.latest_chapter_input, result.latest_chapter)
        if result.chapter_list:
            self.chapter_list = ch.encode_ranges(result.chapter_list)
            self.locked_list = ch.encode_ranges(result.locked_list)
            self._update_chapter_list_label()
        elif result.locked_list:
            # Wuxiaworld's simple-mode result has locked "advance" chapters
            # without a full chapter list (fixed 2.3.1).
            self.locked_list = ch.encode_ranges(result.locked_list)
            self._update_chapter_list_label()
        if result.source_name in TYPE_AWARE_SOURCES:
            idx = self.type_combo.findText(result.content_type.title())
            if idx >= 0:
                self.type_combo.setCurrentIndex(idx)
        if result.genres:
            self.genres_input.setText(", ".join(result.genres))
        if result.status:
            self.scraped_site_status = result.status
            # Pre-fill your status from the site only when adding; when editing,
            # keep whatever status you already chose.
            if not self.is_edit:
                idx = self.status_combo.findText(result.status.title())
                if idx >= 0:
                    self.status_combo.setCurrentIndex(idx)

        if result.cover_url:
            self.scraped_cover_url = result.cover_url
            self.download_cover_btn.setEnabled(True)
            if cover_bytes:
                self._set_new_cover(cover_bytes, result.cover_url)

        # Show a quiet inline status instead of a blocking pop-up
        parts = []
        if result.title:
            parts.append(result.title)
        if result.author:
            parts.append(result.author)
        if result.latest_chapter:
            parts.append("latest: " + ch.named(result.latest_chapter))
        status_text = ", ".join(parts) if parts else "Metadata fetched"
        status_text += self._missing_details_note(result, cover_bytes)
        self.fetch_status_label.setText(status_text)
        self.fetch_status_label.setWordWrap(True)
        self.fetch_status_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.fetch_status_label.setVisible(True)

    @staticmethod
    def _missing_details_note(result, cover_bytes) -> str:
        """For a scraper that keeps a copy of the page it read (MangaFire): say what it
        didn't find and where that copy is, so a bad parse can be reported precisely."""
        raw = result.raw_data or {}
        if "saved_page" not in raw:
            return ""
        missing = []
        if not result.author:
            missing.append("author")
        if not result.genres:
            missing.append("genres")
        if not result.cover_url:
            missing.append("cover")
        elif not cover_bytes:
            missing.append("cover (found, but the image couldn't be downloaded)")
        if not result.latest_chapter:
            missing.append("latest chapter")
        if not missing:
            return ""
        note = "\nNot found: " + ", ".join(missing) + "."
        if raw.get("saved_page"):
            note += "\nThe page the app received was saved to: " + str(raw["saved_page"])
        return note

    def _on_scrape_error(self, msg: str):
        self.fetch_btn.setEnabled(True)
        self.fetch_btn.setText("Fetch Metadata")
        QMessageBox.critical(self, "Scrape Error", msg)

    def _load_cover_from_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Select Cover Image", "",
            "Images (*.png *.jpg *.jpeg *.webp *.bmp)"
        )
        if path:
            with open(path, "rb") as f:
                self._set_new_cover(f.read(), "")
            self.scraped_cover_url = ""

    def _set_new_cover(self, image_bytes: bytes, source_url: str):
        self.cover_image_bytes = image_bytes
        self.cover_source_url = source_url
        self.cover_changed = True
        self._update_cover_preview(image_bytes)

    def _download_cover_from_url(self):
        url = self.scraped_cover_url or self.url_input.text().strip()
        if not url:
            return
        if self.cover_worker is not None and self.cover_worker.isRunning():
            return
        self.download_cover_btn.setEnabled(False)
        self.download_cover_btn.setText("Downloading...")
        self.cover_worker = CoverWorker(url)
        self.cover_worker.finished.connect(self._on_cover_downloaded)
        self.cover_worker.error.connect(self._on_cover_download_error)
        self.cover_worker.start()

    def _on_cover_downloaded(self, image_bytes: bytes, image_url: str):
        self._reset_download_button()
        if image_bytes:
            self._set_new_cover(image_bytes, image_url)

    def _on_cover_download_error(self, msg: str):
        self._reset_download_button()
        QMessageBox.warning(self, "Cover Download Failed", msg)

    def _reset_download_button(self):
        self.download_cover_btn.setText("Download from URL")
        self.download_cover_btn.setEnabled(bool(self.scraped_cover_url or self.url_input.text().strip()))

    def _clear_cover(self):
        self.cover_image_bytes = None
        self.cover_source_url = ""
        self.cover_changed = True
        self.scraped_cover_url = ""
        self.cover_label.setText("No cover")
        self.cover_label.setPixmap(QPixmap())
        self.cover_label.setStyleSheet(f"background-color: {theme.BG_SUNKEN}; border: 1px solid {theme.BORDER}; border-radius: 8px; color: {theme.TEXT_MUTED}; font-size: 13px;")

    def _update_cover_preview(self, image_bytes: bytes):
        pixmap = bytes_to_pixmap(image_bytes, 200, 300)
        self.cover_label.setPixmap(pixmap)
        self.cover_label.setText("")

    def _open_source_url(self):
        url = self.url_input.text().strip()
        if url:
            webbrowser.open(url)

    def _load_novel_data(self):
        self.title_input.setText(self.novel.title)
        self.author_input.setText(self.novel.author)
        self.url_input.setText(self.novel.source_url)
        self._show_chapter(self.current_chapter_input, self.novel.current_chapter)
        self._show_chapter(self.latest_chapter_input, self.novel.latest_chapter)
        idx = self.type_combo.findText(self.novel.content_type.title())
        if idx >= 0:
            self.type_combo.setCurrentIndex(idx)
        idx = self.status_combo.findText(self.novel.status.title())
        if idx >= 0:
            self.status_combo.setCurrentIndex(idx)
        self.rating_spin.setValue(self.novel.rating)
        self.genres_input.setText(", ".join(self.novel.genres))
        self.synopsis_input.setPlainText(self.novel.synopsis)
        self.notes_input.setPlainText(self.novel.notes)

        if self.novel.cover_image_id:
            cover_bytes = self.repo.get_cover(self.novel.cover_image_id)
            if cover_bytes:
                self.cover_image_bytes = cover_bytes
                self._update_cover_preview(cover_bytes)

    def _collect_form(self) -> dict:
        """The novel fields as this form currently shows them."""
        source_url = self.url_input.text().strip()
        scraper = get_scraper_for_url(source_url) if source_url else None
        if scraper:
            # Save the series page, not whatever chapter link was pasted, so
            # the extension's URL matching keeps working as you read on.
            source_url = scraper.canonical_page_url(source_url)
        return dict(
            title=self.title_input.text().strip(),
            author=self.author_input.text().strip(),
            source_url=source_url,
            source_name=scraper.SOURCE_NAME if scraper else "manual",
            current_chapter=ch.parse_typed(self.current_chapter_input.text()),
            latest_chapter=ch.parse_typed(self.latest_chapter_input.text()),
            chapter_list=self.chapter_list,
            locked_list=self.locked_list,
            content_type=self.type_combo.currentText().lower(),
            status=self.status_combo.currentText().lower(),
            rating=self.rating_spin.value(),
            genres=[g.strip() for g in self.genres_input.text().split(",") if g.strip()],
            synopsis=self.synopsis_input.toPlainText().strip(),
            notes=self.notes_input.toPlainText().strip(),
        )

    def _confirm_duplicate(self, dup) -> bool:
        """Ask before saving a second copy of a novel. Returns True to save anyway.
        A copy of the same series on the same site is refused outright."""
        existing = dup.novel
        if dup.kind == "link":
            QMessageBox.warning(
                self, "Already in Your Library",
                f"\u201c{existing.title}\u201d is already in your library with this link.\n\n"
                "A second copy wouldn't receive progress from the browser extension, "
                "so it wasn't added. Edit the existing entry instead.")
            return False
        site = existing.source_name if existing.source_name != "manual" else "no site"
        reply = QMessageBox.question(
            self, "Same Title Already in Library",
            f"\u201c{existing.title}\u201d is already in your library ({site}).\n\n"
            "Add this one as a separate entry anyway?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        return reply == QMessageBox.StandardButton.Yes

    def _save_novel(self):
        form = self._collect_form()
        title = form["title"]
        if not title:
            QMessageBox.warning(self, "Validation Error", "Title is required.")
            return
        for box in (self.current_chapter_input, self.latest_chapter_input):
            # Half a chapter ("Book 3") must not be saved as "not started"
            if box.text().strip() and ch.parse_typed(box.text()) is None:
                QMessageBox.warning(self, "Validation Error",
                                    f"\u201c{box.text()}\u201d isn't a chapter. Type a number such as 12 or 2.5, "
                                    "or Book 3 Ch. 17 for a novel that is numbered per book.")
                box.setFocus()
                return
        if self.scraped_site_status:
            form["site_status"] = self.scraped_site_status

        # No second copy of a series (2.4.0): before, the same link could be
        # added twice and the extension only ever updated the first copy.
        from utils.matching import find_duplicate
        url_changed = not self.is_edit or form["source_url"] != self._loaded_form.get("source_url")
        title_changed = not self.is_edit or title != self._loaded_form.get("title")
        if url_changed or title_changed:
            dup = find_duplicate(self.repo.get_all(),
                                 form["source_url"] if url_changed else "",
                                 title if title_changed else "",
                                 form["content_type"],
                                 exclude_id=self.novel._id if self.is_edit else None)
            if dup and not self._confirm_duplicate(dup):
                return

        if self.is_edit:
            # Start from the record as it is stored NOW and apply only the
            # fields changed in this dialog. Before 2.4.0 the dialog wrote back
            # everything it loaded, so progress the browser extension saved
            # (or chapters the auto-refresh found) while it was open was lost.
            stored = self.repo.get_by_id(self.novel._id) or self.novel
            changed = {k: v for k, v in form.items() if v != self._loaded_form.get(k)}
            novel = dataclasses.replace(stored, **changed)
            if "current_chapter" in changed and novel.current_chapter != stored.current_chapter:
                novel.last_read = datetime.datetime.utcnow()
                novel.read_count += 1
        else:
            novel = Novel(**form)

        if self.cover_changed:
            # The stored record's cover (the background import may have set
            # one while this dialog was open), so no cover file is orphaned
            old_cover = novel.cover_image_id if self.is_edit else None
            if old_cover:
                self.repo.delete_cover(old_cover)
            if self.cover_image_bytes:
                novel.cover_image_id = self.repo.save_cover(self.cover_image_bytes, title + ".jpg")
                novel.cover_url = self.cover_source_url
            else:
                novel.cover_image_id = None
                novel.cover_url = ""

        if self.is_edit:
            self.repo.update(novel)
        else:
            novel._id = self.repo.insert(novel)

        self.novel = novel
        self.novel_saved.emit()
        QMessageBox.information(self, "Saved", "'" + novel.title + "' saved successfully!")
        self.accept()
