"""The Story window: what has happened so far, and who everyone is."""
import html

from PyQt6.QtCore import Qt, QUrl, pyqtSignal
from PyQt6.QtGui import QColor, QTextCursor
from PyQt6.QtWidgets import (
    QComboBox, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox,
    QProgressBar, QPushButton, QSplitter, QTabWidget, QTextBrowser, QTextEdit, QVBoxLayout, QWidget
)

from ui import theme
from utils import chapters as ch
from utils import listening, story

TRY_CHAPTERS = 10
LATEST = 10          # chapter summaries shown under "Where you stopped"
SHORT_NOTES = 8      # of a character, before "Show all"
SHOWN_PASSAGES = 6
SETUP = """
<h3>One thing is missing: Ollama</h3>
<p>The notes are written by an AI model that runs on your own computer, with the free program Ollama.</p>
<p>1. Install Ollama from <b>ollama.com</b> or with your package manager, and start it.<br>
2. Get a model, in a terminal: <code>ollama pull {model}</code> (needs about 7 GB of graphics memory)<br>
3. Press the button above again.</p>
<p>Until then, chapters are still collected, and searching for a name under <b>Characters</b> works without it.</p>
"""


WELCOME = f"""
<h2>What happened again?</h2>
<p>This reads the chapters you've already finished and writes down what happened and who did what.
Nothing from later chapters is used.</p>
<p>Start with <b>Try {TRY_CHAPTERS} chapters</b> to see how good the notes are. Doing all of them can take hours.
You can stop at any time, and it goes on from there.</p>
<p>An AI writes the notes, so there can be mistakes. Click a chapter number to check.</p>
"""


class StoryWindow(QWidget):

    chapter_wanted = pyqtSignal(str)
    tell_wanted = pyqtSignal(list)      # a script like listening.make_script's
    tell_paused = pyqtSignal(bool)
    tell_stopped = pyqtSignal()

    def __init__(self, worker, parent=None):
        super().__init__(parent, Qt.WindowType.Window)
        self.worker = worker
        self.store = None
        self.novel = None
        self.chapters = []        # those before the one you are on
        self.people = []
        self.shown_name = ""
        self.show_all = False
        self.pieces = []          # the recap in paragraphs
        self.telling = False      # True while the recap is read out loud
        self.spoken = -1
        self.resize(900, 720)
        self.setStyleSheet(theme.dialog_stylesheet())

        self.try_button = QPushButton(f"Try {TRY_CHAPTERS} chapters")
        self.try_button.setToolTip("See how good the notes are before doing them all")
        self.try_button.clicked.connect(self._start_try)
        self.all_button = QPushButton("Do all chapters")
        self.all_button.clicked.connect(self._start_all)
        self.stop_button = QPushButton("Stop")
        self.stop_button.clicked.connect(lambda: self._stop())
        self.model_box = QComboBox()
        self.model_box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        self.model_box.setToolTip("The AI model that writes the notes")
        self.model_box.activated.connect(self._choose_model)
        self.redo_button = QPushButton("Start over\u2026")
        self.redo_button.setToolTip("Delete the notes, for example to try another model")
        self.redo_button.clicked.connect(self._start_over)
        buttons = QHBoxLayout()
        buttons.addWidget(self.try_button)
        buttons.addWidget(self.all_button)
        buttons.addWidget(self.stop_button)
        buttons.addStretch()
        buttons.addWidget(self.model_box)
        buttons.addWidget(self.redo_button)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(6)
        self.status = QLabel()
        self.status.setWordWrap(True)

        self.recap = QTextBrowser()
        self.recap.setOpenLinks(False)
        self.recap.anchorClicked.connect(self._open_link)
        self.moments = QTextBrowser()
        self.moments.setOpenLinks(False)
        self.moments.anchorClicked.connect(self._open_link)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Any name, then Enter\u2026")
        self.search.textChanged.connect(self._fill_list)
        self.search.returnPressed.connect(lambda: self.show_person(self.search.text().strip()))
        self.list = QListWidget()
        self.list.itemClicked.connect(lambda item: self.show_person(item.data(Qt.ItemDataRole.UserRole)))
        self.details = QTextBrowser()
        self.details.setOpenLinks(False)
        self.details.anchorClicked.connect(self._open_link)
        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.addWidget(self.search)
        left_layout.addWidget(self.list)
        characters = QSplitter()
        characters.addWidget(left)
        characters.addWidget(self.details)
        characters.setSizes([240, 640])
        self.tabs = QTabWidget()
        self.tabs.addTab(self.recap, "Story so far")
        self.tabs.addTab(characters, "Characters")
        self.tabs.addTab(self.moments, "Big moments")

        self.listen_button = QPushButton("Listen")
        self.listen_button.setToolTip("Read the story so far out loud, with the narrator's voice")
        self.listen_button.clicked.connect(self._toggle_listening)
        self.pause_button = QPushButton("Pause")
        self.pause_button.setCheckable(True)
        self.pause_button.toggled.connect(self._set_paused)
        self.pause_button.hide()
        self.tell_status = QLabel()
        self.tell_status.hide()
        voice = QHBoxLayout()
        voice.addWidget(self.status, 1)
        voice.addWidget(self.tell_status)
        voice.addWidget(self.pause_button)
        voice.addWidget(self.listen_button)

        layout = QVBoxLayout(self)
        layout.addLayout(buttons)
        layout.addWidget(self.bar)
        layout.addLayout(voice)
        layout.addWidget(self.tabs, 1)
        worker.changed.connect(self.refresh)
        worker.models_found.connect(self._show_models)

    def set_novel(self, novel, store: story.StoryStore):
        is_new = self.novel is None or self.novel._id != novel._id
        self.novel = novel
        self.store = store
        self.chapters = story.chapters_read(novel)
        self.setWindowTitle("Story \u2013 " + novel.title)
        if is_new:
            if self.telling:
                self.tell_stopped.emit()
            self.shown_name = ""
            self.search.clear()
            self.details.clear()
        self.refresh()

    # Collecting

    def _start_try(self):
        self.worker.start(self.chapters[:TRY_CHAPTERS])

    def _start_all(self):
        self.store.change_setting("auto", True)
        self.store.forget_blank_notes()
        self.worker.start(self.chapters)

    def _stop(self):
        self.store.change_setting("auto", False)
        self.worker.stop()

    def _start_over(self):
        box = QMessageBox(self)
        box.setWindowTitle("Start Over")
        box.setText("What should be written again?")
        box.setInformativeText("The recaps take some minutes. The notes on every chapter can take hours.")
        recaps = box.addButton("Only the Recaps", QMessageBox.ButtonRole.AcceptRole)
        everything = box.addButton("Everything", QMessageBox.ButtonRole.DestructiveRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.exec()
        if box.clickedButton() not in (recaps, everything):
            return
        self._stop()
        if box.clickedButton() is recaps:
            self.store.forget_recaps()
        else:
            self.store.forget_notes()
        self.refresh()

    def _show_models(self, models: list):
        self.model_box.clear()
        self.model_box.addItems(models)
        self.model_box.setCurrentText(self.worker.model)

    def _choose_model(self):
        self.store.change_setting("model", self.model_box.currentText())
        self.worker.model = self.model_box.currentText()

    # What is shown

    def refresh(self):
        if self.store is None or not self.isVisible():
            return
        self.people = story.find_people(self.store, self.chapters)
        running = self.worker.running
        first_done = True
        for chapter in self.chapters[:TRY_CHAPTERS]:
            if chapter not in self.store.notes:
                first_done = False
        self.try_button.setVisible(not running and not first_done and len(self.chapters) > TRY_CHAPTERS)
        self.all_button.setVisible(not running)
        to_do = 0
        for chapter in self.chapters:
            if not self.store.notes.get(chapter, {}).get("summary"):
                to_do += 1
        self.all_button.setText("Do all chapters" if to_do else "Write the recaps")
        self.all_button.setEnabled(bool(to_do or self._misses_recaps()))
        self.stop_button.setVisible(running)
        self.model_box.setVisible(len(self.worker.models) > 1)
        self.model_box.setEnabled(not running)
        self.redo_button.setVisible(not running and bool(self.store.notes))
        self._show_status()
        self._show_recap()
        self._show_moments()
        self._fill_list()
        if self.shown_name:
            self.show_person(self.shown_name, self.show_all)

    def _misses_recaps(self) -> bool:
        if not self.chapters:
            return False
        for part in story.parts_of(self.chapters):
            name = story.part_name(part)
            if name not in self.store.parts or name not in self.store.big_moments:
                return True
        return self.store.needs_whole(self.chapters)

    def _show_moments(self):
        page = ""
        for moment in self.store.moments(self.chapters):
            page += f"<p>{_link(moment['chapter'])} {html.escape(moment['what'])}</p>"
        if not page:
            page = f"<p>These are found for every {story.PART_SIZE} chapters, once their notes are done.</p>"
        _set_page(self.moments, page)

    def _show_status(self):
        done = 0
        for chapter in self.chapters:
            if self.store.notes.get(chapter, {}).get("summary"):
                done += 1
        self.bar.setRange(0, max(1, len(self.chapters)))
        self.bar.setValue(done)
        text = f"Notes on {done} of the {len(self.chapters)} chapters you've finished."
        if not self.chapters:
            text = "Nothing to tell yet: this covers the chapters before the one you're on."
        if self.worker.running:
            texts, notes, total = self.worker.counts()
            text = f"Working: {texts} of {total} chapters loaded, notes on {notes}."
            if self.worker.writes_recaps():
                written = len(self.store.big_moments) + len(self.store.parts) + len(self.store.sections)
                text = f"Writing the recaps: {written} done."
            left = self.worker.seconds_left()
            if left >= 60:
                text += f" About {_duration(left)} left."
            if self.worker.is_busy():
                text += " Notes wait while you're listening."
            text += " Keep the reader open."
        elif self.worker.needs_ollama and self.store.notes and done < len(self.chapters):
            text += " Ollama isn't running, so no new notes can be written."
        if self.worker.message:
            text += " " + self.worker.message
        self.status.setText(text)

    def _make_recap(self) -> list:
        """The page in pieces: (HTML, words to read out loud). Each piece is one
        paragraph, so the one being read can be marked."""
        pieces = []
        long_recap = self.store.long_recap(self.novel.current_chapter)
        if long_recap:
            self._add_heading(pieces, "h2", "The story so far")
        for title, recap in long_recap:
            self._add_heading(pieces, "h3", title)
            self._add_paragraphs(pieces, recap)

        shown = self.chapters[-LATEST:]
        latest = []
        for chapter in shown:
            self._add_summary(latest, chapter)
        if latest:
            self._add_heading(pieces, "h2", "Where you stopped")
            pieces.extend(latest)

        parts = []
        rest = list(self.chapters)
        for chapters in story.parts_of(self.chapters):
            rest = rest[len(chapters):]
            part = self.store.parts.get(story.part_name(chapters))
            if part:
                self._add_heading(parts, "h3", f"Chapters {chapters[0]} to {chapters[-1]}")
                self._add_paragraphs(parts, part)
            else:
                for chapter in chapters:
                    self._add_summary(parts, chapter)
        for chapter in rest:
            if chapter not in shown:
                self._add_summary(parts, chapter)
        if parts:
            self._add_heading(pieces, "h2", "In more detail")
            pieces.extend(parts)
        return pieces

    def _add_heading(self, pieces: list, tag: str, text: str):
        pieces.append((tag, html.escape(text), text + "."))

    def _add_paragraphs(self, pieces: list, text: str):
        for paragraph in text.split("\n"):
            if paragraph.strip():
                pieces.append(("p", html.escape(paragraph.strip()), paragraph.strip()))

    def _add_summary(self, pieces: list, chapter: str):
        summary = self.store.notes.get(chapter, {}).get("summary")
        if summary:
            summary = " ".join(summary.split())
            pieces.append(("p", _link(chapter) + " " + html.escape(summary), f"Chapter {chapter}. {summary}"))

    def _show_recap(self):
        if self.telling:
            return   # the page has to stay the same while it's read
        self.pieces = self._make_recap()
        page = ""
        for i in range(len(self.pieces)):
            tag, text, _ = self.pieces[i]
            if tag != "p":
                text += f' &nbsp;<a style="font-size:small; font-weight:normal" href="listen:{i}">Listen</a>'
            page += f"<{tag}>{text}</{tag}>"
        if not self.pieces:
            if self.worker.needs_ollama:
                page += SETUP.format(model=story.MODELS[0])
            else:
                page += WELCOME
        _set_page(self.recap, page)
        self.listen_button.setEnabled(bool(self.pieces))

    # Reading the recap out loud. The reader window does it, because it has the voice.

    def _listen(self, first: int = 0):
        script = []
        for i in range(len(self.pieces)):
            words = self.pieces[i][2]
            if i >= first and listening.spoken_text(html.escape(words)):
                script.append((i, words, listening.NARRATOR))
        if script:
            self.tell_wanted.emit(script)

    def _toggle_listening(self):
        if self.telling:
            self.tell_stopped.emit()
        else:
            self._listen()

    def set_telling(self, telling: bool):
        self.telling = telling
        self.listen_button.setText("Stop" if telling else "Listen")
        self.pause_button.setVisible(telling)
        self.pause_button.setChecked(False)
        self.tell_status.setVisible(telling)
        self.tell_status.setText("")
        if not telling:
            self.spoken = -1
            self.recap.setExtraSelections([])
            self.refresh()

    def _set_paused(self, paused: bool):
        self.pause_button.setText("Resume" if paused else "Pause")
        self.tell_paused.emit(paused)

    def show_spoken(self, number: int):
        """Mark what is read. The page follows, unless you have scrolled away."""
        bar = self.recap.verticalScrollBar()
        height = self.recap.viewport().height()
        before = self._place_of(self.spoken)
        follow = before is None or (before.bottom() > bar.value() and before.top() < bar.value() + height)
        self.spoken = number
        place = self._place_of(number)
        if place is None:
            return
        mark = QTextEdit.ExtraSelection()
        color = QColor(theme.ACCENT)
        color.setAlpha(45)
        mark.format.setBackground(color)
        cursor = QTextCursor(self.recap.document().findBlockByNumber(number))
        cursor.movePosition(QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor)
        mark.cursor = cursor
        self.recap.setExtraSelections([mark])
        if follow and (place.top() < bar.value() or place.bottom() > bar.value() + height * 0.8):
            bar.setValue(int(place.top() - height * 0.2))

    def _place_of(self, number: int):
        block = self.recap.document().findBlockByNumber(number)
        if number < 0 or not block.isValid():
            return None
        return self.recap.document().documentLayout().blockBoundingRect(block)

    def closeEvent(self, event):
        if self.telling:
            self.tell_stopped.emit()
        super().closeEvent(event)

    def _fill_list(self):
        wanted = self.search.text().strip().casefold()
        self.list.clear()
        for person in self.people:
            if wanted and wanted not in " ".join(person.names).casefold():
                continue
            item = QListWidgetItem(f"{person.name}  ({len(person.notes)})")
            item.setData(Qt.ItemDataRole.UserRole, person.name)
            self.list.addItem(item)

    def show_person(self, name: str, show_all: bool = False):
        """Someone from the notes, or any other name that is in the text."""
        if not name:
            return
        self.shown_name = name
        self.show_all = show_all
        person = self._find(name)
        names = [name]
        if person is not None:
            names = person.names
            name = person.name
        page = f"<h2>{html.escape(name)}</h2>"
        others = []
        for other in names:
            if other != name:
                others.append(html.escape(other))
        if others:
            page += "<p>Also: " + ", ".join(others) + "</p>"

        mentions = story.find_mentions(self.store, names, self.chapters)
        if not mentions and person is None and name.islower():
            self.show_person(name.title(), show_all)   # typed without capitals
            return
        if mentions:
            page += (f"<p>First seen in {_link(mentions[0][0])}, last in {_link(mentions[-1][0])}.</p>")
        if person is not None:
            page += self._notes_of(person)
            page += '<p><a href="same:">Same person as\u2026</a></p>'
        if mentions:
            page += "<h3>In the text</h3>" + _passages(mentions, names)
        elif person is None:
            page += "<p>That name isn't in the chapters collected so far. It may be someone new.</p>"
        _set_page(self.details, page)

    def _find(self, name: str):
        for person in self.people:
            for each in person.names:
                if each.casefold() == name.casefold():
                    return person
        return None

    def _notes_of(self, person) -> str:
        notes = person.notes
        page = ""
        hidden = len(notes) - SHORT_NOTES
        for i in range(len(notes)):
            if hidden > 0 and not self.show_all and SHORT_NOTES // 2 <= i < SHORT_NOTES // 2 + hidden:
                if i == SHORT_NOTES // 2:
                    page += f'<p><a href="all:">Show {hidden} more in between</a></p>'
                continue
            chapter, what, name = notes[i]
            remove = f'<a style="text-decoration:none" href="remove:{i}">\u00d7</a>'
            page += f"<p>{_link(chapter)} {html.escape(what)} {remove}</p>"
        return page

    def _open_link(self, url: QUrl):
        kind, _, value = url.toString().partition(":")
        if kind == "chapter":
            self.chapter_wanted.emit(value)
        elif kind == "listen":
            self._listen(int(value))
        elif kind == "all":
            self.show_person(self.shown_name, True)
        elif kind == "remove":
            chapter, _, name = self._find(self.shown_name).notes[int(value)]
            self.store.remove_note(chapter, name)
            self.refresh()
        elif kind == "same":
            self._merge(self._find(self.shown_name))

    def _merge(self, person):
        names = []
        for other in self.people:
            if other is not person:
                names.append(other.name)
        name, chosen = QInputDialog.getItem(
            self, "Same Person", f"{person.name} is the same person as:", names, 0, True)
        if chosen and self._find(name) is not None:
            into = self._find(name).name
            for each in person.names:
                self.store.merge(each, into)
            self.shown_name = into
            self.refresh()

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh()
        self.worker.find_models()


def _link(chapter: str) -> str:
    return f'<a href="chapter:{chapter}">{ch.named(chapter, "Ch.")}</a>'


def _passages(mentions: list, names: list) -> str:
    """The first and the last few places in the text."""
    half = SHOWN_PASSAGES // 2
    shown = mentions
    if len(mentions) > SHOWN_PASSAGES:
        shown = mentions[:half] + [None] + mentions[-half:]
    page = ""
    for mention in shown:
        if mention is None:
            page += "<p>\u2026</p>"
            continue
        chapter, paragraph = mention
        if len(paragraph) > 280:
            paragraph = story.around_name(paragraph, names, 280)
        page += f"<p>{_link(chapter)} <i>{html.escape(paragraph)}</i></p>"
    return page


def _set_page(browser: QTextBrowser, page: str):
    """Show a page, staying at the same place if it is only an update."""
    if browser.property("page") == page:
        return
    place = browser.verticalScrollBar().value()
    browser.setProperty("page", page)
    browser.setHtml(f'<style>a {{ color: {theme.ACCENT}; }} p {{ line-height: 135%; }}</style>' + page)
    browser.verticalScrollBar().setValue(place)


def _duration(seconds: float) -> str:
    minutes = round(seconds / 60)
    if minutes < 60:
        return f"{minutes} min"
    return f"{minutes // 60} h {minutes % 60} min"
