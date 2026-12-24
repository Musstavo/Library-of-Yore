"""Collects the story of a novel in the background.

It does two things at the same time: it loads the chapters you have read, one by
one and slowly, and it asks a local AI model (Ollama) for notes on each of them.
Every step is saved at once, so it can stop at any time and go on later.
"""
import json
import time

from PyQt6.QtCore import QByteArray, QObject, QTimer, QUrl, pyqtSignal
from PyQt6.QtNetwork import QNetworkAccessManager, QNetworkProxy, QNetworkReply, QNetworkRequest

from utils import chapters as ch
from utils import reading, story

OLLAMA = "http://127.0.0.1:11434"
LOAD_PAUSE_MS = 3000        # between two chapters, to be gentle with the site
CHECK_MS = 400
CHECKS = 75                 # before a chapter counts as missing
MISSING_LIMIT = 3           # in a row, then the site isn't answering
BUSY_MS = 3000
ANSWER_LIMIT_MS = 600000
RECAP_TRIES = 3


class StoryWorker(QObject):

    changed = pyqtSignal()        # new notes, texts, or another status
    models_found = pyqtSignal(list)

    def __init__(self, page, read_page, is_busy, parent=None):
        super().__init__(parent)
        self.page = page
        self.read_page = read_page     # reads the chapter on a page: (page, callback)
        self.is_busy = is_busy         # True while the voice needs the graphics card
        self.store = None
        self.novel = None
        self.chapters = []             # the chapters to do
        self.running = False
        self.message = ""              # why it stopped, or can't write notes
        self.needs_ollama = False
        self.models = []
        self.model = ""

        self.loading = ""              # the chapter being loaded
        self.checks = 0
        self.missing = set()
        self.missing_in_a_row = 0
        self.site_failed = False
        self.whole_done = False        # True once the long recap is written in this run
        self.given_up = set()          # recaps the model couldn't write this time
        self.asking = None             # the reply being waited for
        self.asked_at = 0.0
        self.durations = []            # seconds for each of the last notes
        self.no_think = False          # True if the model doesn't know that option

        self.network = QNetworkAccessManager(self)
        self.network.setProxy(QNetworkProxy(QNetworkProxy.ProxyType.NoProxy))
        self.load_timer = QTimer(self)
        self.load_timer.setSingleShot(True)
        self.load_timer.timeout.connect(self._load_next)
        self.check_timer = QTimer(self)
        self.check_timer.setInterval(CHECK_MS)
        self.check_timer.timeout.connect(self._check_page)
        self.think_timer = QTimer(self)
        self.think_timer.setSingleShot(True)
        self.think_timer.timeout.connect(self._think_next)

    # Controls

    def set_novel(self, novel, store: story.StoryStore):
        self.stop()
        self.message = ""
        self.novel = novel
        self.store = store
        self.page.home = novel.source_url
        self.durations = []

    def start(self, chapters: list):
        self.stop()
        self.message = ""
        self.needs_ollama = False
        self.chapters = chapters
        self.running = True
        self.missing = set()
        self.missing_in_a_row = 0
        self.site_failed = False
        self.given_up = set()
        self.whole_done = False
        self.load_timer.start(0)
        self.find_models(self._think_next)
        self.changed.emit()

    def stop(self, message: str = ""):
        self.running = False
        self.load_timer.stop()
        self.check_timer.stop()
        self.think_timer.stop()
        self.loading = ""
        if self.asking is not None:
            reply = self.asking
            self.asking = None
            reply.abort()
        self.message = message
        self.changed.emit()

    def counts(self) -> tuple:
        """(chapters loaded, chapters with notes, all)."""
        texts = 0
        notes = 0
        for chapter in self.chapters:
            if self.store.has_text(chapter):
                texts += 1
            if chapter in self.store.notes:
                notes += 1
        return texts, notes, len(self.chapters)

    def seconds_left(self) -> float:
        if not self.durations:
            return 0.0
        _, notes, total = self.counts()
        return sum(self.durations) / len(self.durations) * (total - notes)

    # Loading chapters

    def _load_next(self):
        if not self.running:
            return
        wanted = ""
        for chapter in self.chapters:
            if chapter not in self.missing and not self.store.has_text(chapter):
                wanted = chapter
                break
        if not wanted:
            self._think_soon()
            return
        url = reading.chapter_url(self.novel.source_url, wanted, self._known_url())
        if not url:
            self.site_failed = True
            self.message = "Old chapters of this site can't be opened by their number."
            self._think_soon()
            return
        self.loading = wanted
        self.checks = 0
        self.page.setUrl(QUrl(url))
        self.check_timer.start()

    def _known_url(self) -> str:
        return str(self.store.settings.get("url") or "")

    def _check_page(self):
        self.checks += 1
        if self.checks > CHECKS:
            self._load_failed()
            return
        wanted = self.loading
        self.read_page(self.page, lambda result: self._page_read(wanted, result))

    def _page_read(self, wanted: str, result):
        if not self.running or not result or wanted != self.loading or not result["blocks"]:
            return
        chapter, ambiguous = reading.chapter_from_page(result["url"], result["title"])
        if chapter is not None:
            chapter = ch.resolve_reported(chapter, ambiguous, self.novel.chapter_list)
        if chapter != wanted:
            return
        self.check_timer.stop()
        self.loading = ""
        self.missing_in_a_row = 0
        self.store.save_text(wanted, result["heading"], result["blocks"])
        self.load_timer.start(LOAD_PAUSE_MS)
        self._think_soon()
        self.changed.emit()

    def _load_failed(self):
        self.check_timer.stop()
        self.missing.add(self.loading)
        self.loading = ""
        self.missing_in_a_row += 1
        if self.missing_in_a_row >= MISSING_LIMIT:
            self.site_failed = True
            self.message = "The site isn't answering any more. Try again later."
            self._think_soon()
        else:
            self.load_timer.start(LOAD_PAUSE_MS)
        self.changed.emit()

    def _is_loading_done(self) -> bool:
        if self.site_failed:
            return True
        for chapter in self.chapters:
            if chapter not in self.missing and not self.store.has_text(chapter):
                return False
        return True

    # Notes

    def find_models(self, then=None):
        request = QNetworkRequest(QUrl(OLLAMA + "/api/tags"))
        request.setTransferTimeout(5000)
        reply = self.network.get(request)

        def answered():
            data = _read_json(reply)
            failed = reply.error() != QNetworkReply.NetworkError.NoError
            reply.deleteLater()
            self.models = []
            for model in data.get("models") or []:
                self.models.append(str(model.get("name")))
            self.needs_ollama = failed or not self.models
            if self.store is not None:
                self.model = story.pick_model(self.models, str(self.store.settings.get("model") or ""))
            self.models_found.emit(self.models)
            if then is not None:
                then()
            self.changed.emit()
        reply.finished.connect(answered)

    def _think_soon(self):
        if self.running and self.asking is None and not self.think_timer.isActive():
            self.think_timer.start(0)

    def _think_next(self):
        if not self.running or self.asking is not None:
            return
        if self.needs_ollama:
            if self._is_loading_done():
                self.stop(self.message)
            return
        if not self.model:
            return
        if self.is_busy():
            self.think_timer.start(BUSY_MS)
            return
        if (self._ask_for_moments() or self._ask_for_part() or self._ask_for_chapter()
                or self._ask_for_whole()):
            self.changed.emit()
            return
        if self._is_loading_done():
            self.stop(self.message)

    def _ask_for_chapter(self) -> bool:
        """In order, because the model is told who has appeared before."""
        before = []
        for chapter in self.chapters:
            if chapter in self.store.notes:
                before.append(chapter)
                continue
            if self.store.has_text(chapter):
                self._ask_about(chapter, before)
                return True
            if chapter not in self.missing and not self.site_failed:
                return True   # it's still being loaded, and _page_read goes on
        return False

    def _ask_about(self, chapter: str, before: list, is_second_try: bool = False):
        text = self.store.text(chapter)
        people = story.find_people(self.store, before)
        request = story.chapter_request(self.model, chapter, text, people)
        if is_second_try:
            request["options"]["temperature"] = 0.7

        def answered(answer):
            notes = story.read_chapter_answer(answer, text)
            if notes is None and not is_second_try:
                self._ask_about(chapter, before, True)
                return
            if notes is None:
                notes = {"summary": "", "characters": []}   # the model can't do this one
            self.store.save_notes(chapter, notes)
            self.durations = (self.durations + [time.monotonic() - self.asked_at])[-20:]
            self._think_soon()
        self._ask(request, answered)

    def _ask_for_part(self) -> bool:
        for chapters in story.parts_of(self.chapters):
            if story.part_name(chapters) in self.store.parts or not self._have_notes(chapters):
                continue

            name = story.part_name(chapters)
            if name in self.given_up:
                continue
            self._ask_for_text(name, story.part_request(self.model, chapters, self.store), story.read_recap_answer,
                               lambda recap, chapters=chapters: self.store.save_part(chapters, recap))
            return True
        return False

    def _ask_for_moments(self) -> bool:
        """Before the recaps, which have to mention them."""
        for chapters in story.parts_of(self.chapters):
            name = "moments " + story.part_name(chapters)
            if story.part_name(chapters) in self.store.big_moments or name in self.given_up:
                continue
            if not self._have_notes(chapters):
                continue
            self._ask_for_text(name, story.moments_request(self.model, chapters, self.store),
                               lambda answer, chapters=chapters: story.read_moments(answer, chapters),
                               lambda moments, chapters=chapters: self.store.save_moments(chapters, moments))
            return True
        return False

    def _ask_for_text(self, name: str, request: dict, read, save, tries: int = 1):
        """Try a few times, a bit differently each time. One that doesn't work
        out doesn't keep the others from being written."""
        def answered(answer):
            found = read(answer)
            if found:
                save(found)
            elif tries < RECAP_TRIES:
                request["options"]["temperature"] = 0.2 + 0.3 * tries
                self._ask_for_text(name, request, read, save, tries + 1)
                return
            else:
                self.given_up.add(name)
                self.message = "Some recaps didn't work out. You can press the button again to retry them."
                self.store.save_bad_answer(name, answer)
                if name == "now":
                    save("")
            self._think_soon()
        self._ask(request, answered)

    def _ask_for_whole(self) -> bool:
        """The long recap, section by section, and then how things stand."""
        if not self.chapters or self.whole_done or not self._have_notes(self.chapters):
            return False
        if not self.store.needs_whole(self.chapters):
            return False
        for chapters in story.sections_of(self.chapters):
            name = "section " + story.part_name(chapters)
            if story.part_name(chapters) in self.store.sections or name in self.given_up:
                continue
            self._ask_for_text(name, story.section_request(self.model, chapters, self.store),
                               story.read_recap_answer,
                               lambda recap, chapters=chapters: self.store.save_section(chapters, recap))
            return True
        chapters = list(self.chapters)

        def save(recap):
            self.store.save_whole(chapters, recap)
            self.whole_done = True
        self._ask_for_text("now", story.now_request(self.model, chapters, self.store),
                           story.read_recap_answer, save)
        return True

    def writes_recaps(self) -> bool:
        """True when only recaps are left to do."""
        texts, notes, total = self.counts()
        return self.running and notes == total

    def _have_notes(self, chapters: list) -> bool:
        """Chapters that couldn't be loaded don't count."""
        some = False
        for chapter in chapters:
            if chapter in self.store.notes:
                some = True
            elif chapter not in self.missing:
                return False
        return some

    def _ask(self, body: dict, callback):
        if self.no_think:
            body.pop("think", None)
        request = QNetworkRequest(QUrl(OLLAMA + "/api/chat"))
        request.setHeader(QNetworkRequest.KnownHeaders.ContentTypeHeader, "application/json")
        request.setTransferTimeout(ANSWER_LIMIT_MS)
        self.asked_at = time.monotonic()
        reply = self.network.post(request, QByteArray(json.dumps(body).encode("utf-8")))
        self.asking = reply

        def answered():
            if self.asking is not reply:
                reply.deleteLater()    # stopped in the meantime
                return
            self.asking = None
            failed = reply.error() != QNetworkReply.NetworkError.NoError
            data = _read_json(reply)
            error = str(data.get("error") or reply.errorString())
            reply.deleteLater()
            if failed and "think" in error and not self.no_think:
                self.no_think = True
                self._ask(body, callback)
                return
            if failed:
                self.stop("The AI model stopped: " + error)
                return
            message = data.get("message") or {}
            callback(str(message.get("content") or ""))
            self.changed.emit()
        reply.finished.connect(answered)


def _read_json(reply) -> dict:
    if not reply.isOpen():
        return {}
    try:
        data = json.loads(bytes(reply.readAll()).decode("utf-8"))
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}
