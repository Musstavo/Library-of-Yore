"""Import preview dialog and the background worker that completes imported
entries (since 2.4.0). The file reading and planning live in utils/importing.py."""
from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QComboBox,
    QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView,
)

from utils import importing as IM

_KIND_LABELS = {
    IM.KIND_OURS: "Library of Yore export",
    IM.KIND_NOVELPHOENIX: "Site library export (NovelPhoenix format)",
    IM.KIND_MANGAFIRE: "MangaFire / MyAnimeList list export",
    IM.KIND_GENERIC: "List of novels",
}
_NO_SITE = ""     # "add without links" choice in the site picker


class ImportPreviewDialog(QDialog):
    """Shows what importing a file would do and lets you pick the rows.

    New entries are ticked; entries whose title is already in the library
    (often the same novel saved from another site) are not; exact duplicates
    can't be ticked unless the file has further progress, which is then an
    update."""

    def __init__(self, import_file: IM.ImportFile, plan, parent=None):
        super().__init__(parent)
        self.import_file = import_file
        self.plan = plan
        self.setWindowTitle("Import Library")
        self.resize(900, 620)
        self._build_ui()
        self._update_summary()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        f = self.import_file
        name = f.path.replace("\\", "/").rsplit("/", 1)[-1]
        head = QLabel(f"<b>{name}</b> \u2014 {_KIND_LABELS.get(f.kind, f.kind)}, "
                      f"{len(f.rows)} novel{'s' if len(f.rows) != 1 else ''}")
        layout.addWidget(head)
        if f.skipped:
            skipped = QLabel(f"{len(f.skipped)} entr{'ies' if len(f.skipped) != 1 else 'y'} without a title "
                             "will be skipped.")
            skipped.setObjectName("mutedLabel")
            layout.addWidget(skipped)

        self.site_combo = None
        if f.needs_site:
            row = QHBoxLayout()
            row.addWidget(QLabel("These entries have no links. Find them on:"))
            self.site_combo = QComboBox()
            for key, label in IM.LINKLESS_SITES.items():
                self.site_combo.addItem(label, key)
            self.site_combo.addItem("No site (add without links)", _NO_SITE)
            default = f.rows[0].site_hint if f.rows else "novelphoenix"
            idx = self.site_combo.findData(default)
            self.site_combo.setCurrentIndex(max(idx, 0))
            row.addWidget(self.site_combo)
            row.addStretch()
            layout.addLayout(row)
            note = QLabel("After importing, each title is looked up on that site in the background. A page is "
                          "only used if its title matches, so anything not found is left for you to link in Edit.")
            note.setWordWrap(True)
            note.setObjectName("mutedLabel")
            layout.addWidget(note)

        self.table = QTableWidget(len(self.plan), 3)
        self.table.setHorizontalHeaderLabels(["Title", "Status", "What happens"])
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        for i, item in enumerate(self.plan):
            title = QTableWidgetItem(item.row.title)
            flags = Qt.ItemFlag.ItemIsEnabled
            if item.action != IM.ACTION_SKIP:
                flags |= Qt.ItemFlag.ItemIsUserCheckable
            title.setFlags(flags)
            title.setCheckState(Qt.CheckState.Checked if item.selected else Qt.CheckState.Unchecked)
            self.table.setItem(i, 0, title)
            status = item.row.status.title() if item.row.status else "From the site"
            if item.row.status_text and item.row.status_text.lower() != (item.row.status or ""):
                status += f"  ({item.row.status_text})"
            self.table.setItem(i, 1, QTableWidgetItem(status))
            self.table.setItem(i, 2, QTableWidgetItem(item.note))
        self.table.itemChanged.connect(lambda _item: self._update_summary())
        layout.addWidget(self.table)

        bottom = QHBoxLayout()
        self.summary = QLabel()
        bottom.addWidget(self.summary)
        bottom.addStretch()
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        self.import_btn = QPushButton("Import")
        self.import_btn.setObjectName("primaryButton")
        self.import_btn.clicked.connect(self.accept)
        bottom.addWidget(cancel)
        bottom.addWidget(self.import_btn)
        layout.addLayout(bottom)

    def _sync_selection(self):
        for i, item in enumerate(self.plan):
            cell = self.table.item(i, 0)
            if cell is not None:
                item.selected = (item.action != IM.ACTION_SKIP
                                 and cell.checkState() == Qt.CheckState.Checked)

    def _update_summary(self):
        self._sync_selection()
        adds = sum(1 for p in self.plan if p.selected and p.action in (IM.ACTION_NEW, IM.ACTION_SAME_TITLE))
        updates = sum(1 for p in self.plan if p.selected and p.action == IM.ACTION_UPDATE)
        skipped = len(self.plan) - adds - updates
        parts = [f"{adds} to add"]
        if updates:
            parts.append(f"{updates} to update")
        parts.append(f"{skipped} skipped")
        self.summary.setText(", ".join(parts))
        self.import_btn.setEnabled(bool(adds or updates))

    def selected_plan(self):
        self._sync_selection()
        return self.plan

    def site_hint(self) -> str:
        return self.site_combo.currentData() if self.site_combo is not None else ""


class EnrichWorker(QThread):
    """Completes newly added entries in the background: finds the link of a
    link-less import, fetches the site's details and the cover. One entry at
    a time with a pause between them, like the startup refresh."""

    progress = pyqtSignal(int, int, str)     # done, total, title being worked on
    item_done = pyqtSignal(object)           # importing.EnrichResult
    finished_all = pyqtSignal(int, int)      # completed, total

    DELAY_MS = 1500

    def __init__(self, novels, full_scrape_ids=None):
        super().__init__()
        self.novels = list(novels)
        # Entries whose details are already complete (this app's own export)
        # only need their cover; everything else gets a full fetch.
        self.full_scrape_ids = full_scrape_ids

    def run(self):
        from scrapers.base import browser_session
        with browser_session():      # one headless browser for the whole batch
            self._run()

    def _run(self):
        total = len(self.novels)
        done = 0
        for i, novel in enumerate(self.novels):
            if self.isInterruptionRequested():
                break
            if i:
                for _ in range(self.DELAY_MS // 100):     # pause, but stay cancellable
                    if self.isInterruptionRequested():
                        break
                    self.msleep(100)
                if self.isInterruptionRequested():
                    break
            self.progress.emit(i, total, novel.title)
            full = self.full_scrape_ids is None or novel._id in self.full_scrape_ids
            try:
                outcome = IM.enrich(novel, full_scrape=full)
            except Exception as e:      # never let one entry stop the rest
                outcome = IM.EnrichResult(novel._id, novel.title, error=str(e))
            self.item_done.emit(outcome)
            done += 1
        self.finished_all.emit(done, total)
