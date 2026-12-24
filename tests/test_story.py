"""The story of a novel so far: what is stored, who is who, and that nothing
from later chapters shows up. The AI model is replaced by a small server."""
import json
import threading
import types
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from utils import story


def make_novel(**changes):
    values = {"_id": "n1", "title": "Test", "current_chapter": "5", "chapter_list": "1-9",
              "source_url": "https://novelphoenix.com/novel/test"}
    values.update(changes)
    return types.SimpleNamespace(**values)


def make_store(tmp_path, notes=None):
    store = story.StoryStore(tmp_path / "n1")
    for chapter, people in (notes or {}).items():
        characters = []
        for name, what in people:
            characters.append({"name": name, "what": what})
        store.save_notes(chapter, {"summary": f"Summary {chapter}.", "characters": characters})
    return store


def block(text):
    return {"kind": "text", "text": text}


def test_only_finished_chapters_count():
    assert story.chapters_read(make_novel()) == ["1", "2", "3", "4"]
    assert story.chapters_read(make_novel(chapter_list="1-3,3.5,6-9", current_chapter="6")) == ["1", "2", "3", "3.5"]
    assert story.chapters_read(make_novel(chapter_list="", current_chapter="3")) == ["1", "2"]
    assert story.chapters_read(make_novel(current_chapter=None)) == []


def test_parts_are_full():
    chapters = []
    for number in range(1, 61):
        chapters.append(str(number))
    names = []
    for part in story.parts_of(chapters):
        names.append(story.part_name(part))
    assert names == ["1-25", "26-50"]


def test_everything_is_kept_in_the_folder(tmp_path):
    store = story.StoryStore(tmp_path / "n1")
    assert not store.exists()
    store.save_text("2.5", "Chapter 2 - 2: Rain", [block("The <i>lamp</i> burned."), {"kind": "rule", "text": ""}])
    store.save_notes("2.5", {"summary": "It rained.", "characters": []})
    store.save_part(["1", "25"], "A lot happened.")
    store.save_whole("Everything.", "25")
    store.change_setting("model", "m")
    again = story.StoryStore(tmp_path / "n1")
    assert again.exists() and again.has_text("2.5") and not again.has_text("3")
    assert again.text("2.5") == {"heading": "Chapter 2: Rain", "paragraphs": ["The lamp burned."]}
    assert again.notes["2.5"]["summary"] == "It rained."
    assert again.parts == {"1-25": "A lot happened."}
    assert again.settings == {"model": "m"}
    again.forget_notes()
    again = story.StoryStore(tmp_path / "n1")
    assert not again.notes and not again.parts and not again.whole and again.has_text("2.5")


def test_the_short_version_never_goes_further_than_you(tmp_path):
    store = make_store(tmp_path)
    store.save_whole("Everything.", "25")
    assert store.whole_recap("26") == "Everything."
    assert store.whole_recap("25") == ""
    assert store.whole_recap("3") == ""
    assert store.whole_recap(None) == ""


def test_a_broken_file_is_ignored(tmp_path):
    folder = tmp_path / "n1" / "notes"
    folder.mkdir(parents=True)
    (folder / "1.json").write_text("{broken", encoding="utf-8")
    assert story.StoryStore(tmp_path / "n1").notes == {}


def test_people_with_several_names(tmp_path):
    store = make_store(tmp_path, {
        "1": [("Mira", "arrives")], "2": [("Lady Mira", "fights"), ("Tomas Vale", "watches")],
        "3": [("Mira Oakes", "wins"), ("Vale", "leaves")], "4": [("Kestrel", "sings")]})
    people = story.find_people(store, ["1", "2", "3"])
    assert [person.name for person in people] == ["Mira Oakes", "Tomas Vale"]
    assert people[0].notes == [("1", "arrives", "Mira"), ("2", "fights", "Lady Mira"), ("3", "wins", "Mira Oakes")]
    store.merge("Kestrel", "Mira Oakes")
    people = story.find_people(story.StoryStore(tmp_path / "n1"), ["1", "2", "3", "4"])
    assert people[0].notes[-1] == ("4", "sings", "Kestrel")
    assert "Kestrel" in people[0].names
    store.remove_note("4", "Kestrel")
    assert len(story.find_people(store, ["1", "2", "3", "4"])[0].notes) == 3


def test_a_family_name_alone_is_not_guessed(tmp_path):
    store = make_store(tmp_path, {"1": [("Tomas Vale", "a"), ("Anna Vale", "b"), ("Vale", "c")]})
    names = []
    for person in story.find_people(store, ["1"]):
        names.append(person.name)
    assert sorted(names) == ["Anna Vale", "Tomas Vale", "Vale"]


def test_names_in_a_paragraph(tmp_path):
    people = story.find_people(make_store(tmp_path, {"1": [("Mira Oakes", "a"), ("Mira", "b")]}), ["1"])
    text = "The rain stopped. Mira looked at Old Harrow. \u201cWait,\u201d she told Tomas Vale's brother. Nobody moved."
    assert story.names_in(text, people) == ["Mira Oakes", "Old Harrow", "Tomas Vale"]
    assert story.names_in("Then he left. It was late.", people) == []


def test_mentions_are_whole_words_in_the_chapters_asked_for(tmp_path):
    store = make_store(tmp_path)
    store.save_text("1", "", [block("Ann came."), block("Annoying rain.")])
    store.save_text("9", "", [block("Ann died.")])
    assert story.find_mentions(store, ["Ann"], ["1", "2"]) == [("1", "Ann came.")]
    long = "x " * 300 + "Ann" + " y" * 300
    assert "Ann" in story.around_name(long, ["Ann"], 100)


def test_answers_are_checked():
    text = {"heading": "Rain", "paragraphs": ["Mira met Tomas\u2019s dog."]}
    answer = json.dumps({"summary": " It rained. ", "characters": [
        {"name": "Mira", "what": "met a dog"}, {"name": "Tomas", "what": "has a dog"},
        {"name": "Kestrel", "what": "isn't in this chapter"}, {"name": "mira", "what": "twice"},
        {"name": "The old man", "what": "has no name"}, {"name": "", "what": "x"}, "broken"]})
    notes = story.read_chapter_answer(answer, text)
    assert notes == {"summary": "It rained.", "characters": [
        {"name": "Mira", "what": "met a dog"}, {"name": "Tomas", "what": "has a dog"}]}
    for bad in ("", "{", "[]", '{"summary": ""}', '{"summary": 3}'):
        assert story.read_chapter_answer(bad, text) is None
    assert story.read_recap_answer('{"recap": " Yes. "}') == "Yes."
    assert story.read_recap_answer("no") == ""
    assert story.read_recap_answer('<think>{a}</think>Here:\n```json\n{"recap": "It\nrained."}\n```') == "It\nrained."


def test_pick_model():
    assert story.pick_model([], "a") == ""
    assert story.pick_model(["odd:1b", story.MODELS[1]], "") == story.MODELS[1]
    assert story.pick_model(["odd:1b", story.MODELS[1]], "odd:1b") == "odd:1b"
    assert story.pick_model(["odd:1b"], "gone") == "odd:1b"


class FakeOllama(BaseHTTPRequestHandler):
    questions = []
    knows_think = True
    bad_answers = 0

    def answer(self, code, data):
        data = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.answer(200, {"models": [{"name": "small:1b"}]})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if "think" in body and not self.knows_think:
            self.answer(400, {"error": "model does not support think"})
            return
        question = body["messages"][1]["content"]
        self.questions.append(question)
        if "characters:" not in question:
            content = json.dumps({"recap": f"Recap {len(self.questions)}"})
        elif type(self).bad_answers > 0:
            type(self).bad_answers -= 1
            content = "{cut off"
        else:
            content = json.dumps({"summary": "It rained.", "characters": [{"name": "Mira", "what": "waited"}]})
        self.answer(200, {"message": {"content": content}})

    def log_message(self, *args):
        pass


@pytest.fixture
def worker(tmp_path, monkeypatch):
    pytest.importorskip("PyQt6.QtNetwork", exc_type=ImportError)
    from PyQt6.QtWidgets import QApplication
    from ui import story_worker as module
    app = QApplication.instance() or QApplication([])
    FakeOllama.questions = []
    FakeOllama.knows_think = True
    FakeOllama.bad_answers = 0
    server = ThreadingHTTPServer(("127.0.0.1", 0), FakeOllama)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(module, "OLLAMA", f"http://127.0.0.1:{server.server_address[1]}")
    monkeypatch.setattr(module, "LOAD_PAUSE_MS", 1)
    monkeypatch.setattr(module, "CHECK_MS", 1)
    monkeypatch.setattr(module, "CHECKS", 3)

    class FakePage:
        home = ""
        url = ""
        opened = []

        def setUrl(self, url):
            self.url = url.toString()
            self.opened.append(self.url)
    page = FakePage()
    page.opened = []
    page.missing = set()

    def read_page(page, callback):
        chapter = page.url.rsplit("-", 1)[1]
        if chapter in page.missing:
            callback(None)
        else:
            callback({"url": page.url, "title": "", "heading": "Rain", "blocks": [block(f"Mira waits, {chapter}.")]})
    worker = module.StoryWorker(page, read_page, lambda: False)
    worker.check_timer.setInterval(1)
    worker.app = app
    worker.set_novel(make_novel(), story.StoryStore(tmp_path / "n1"))
    yield worker
    worker.stop()
    server.shutdown()


def wait_until(condition):
    from PyQt6.QtTest import QTest
    for _ in range(300):
        if condition():
            return True
        QTest.qWait(10)
    return False


def test_worker_does_every_chapter_once(worker):
    worker.start(["1", "2", "3", "4"])
    assert wait_until(lambda: not worker.running)
    assert worker.message == ""
    assert worker.counts() == (4, 4, 4)
    assert worker.store.whole == {"recap": "Recap 5", "until": "4"}
    assert "Characters the reader has met: Mira." in FakeOllama.questions[1]
    assert "Mira waits, 2." in FakeOllama.questions[1]
    worker.start(["1", "2", "3", "4", "5"])
    assert wait_until(lambda: not worker.running)
    assert len(worker.page.opened) == 5
    assert len(FakeOllama.questions) == 6   # the short version isn't written again each time


def test_worker_skips_a_missing_chapter_but_not_a_dead_site(worker):
    worker.page.missing = {"2"}
    worker.start(["1", "2", "3"])
    assert wait_until(lambda: not worker.running)
    assert worker.counts() == (2, 2, 3)
    assert worker.store.whole["until"] == "3"
    worker.page.missing = {"4", "5", "6", "7"}
    worker.start(["1", "3", "4", "5", "6", "7"])
    assert wait_until(lambda: not worker.running)
    assert "isn't answering" in worker.message
    assert not worker.page.url.endswith("-7")


def test_worker_waits_for_the_voice_and_can_be_stopped(worker):
    busy = [True]
    worker.is_busy = lambda: busy[0]
    from ui import story_worker as module
    module.BUSY_MS = 10
    worker.start(["1", "2"])
    assert wait_until(lambda: worker.counts()[0] == 2)
    assert not FakeOllama.questions
    busy[0] = False
    assert wait_until(lambda: worker.counts()[1] >= 1)
    worker.stop()
    notes = worker.counts()[1]
    from PyQt6.QtTest import QTest
    QTest.qWait(100)
    assert worker.counts()[1] == notes


def test_worker_copes_with_the_model(worker):
    FakeOllama.knows_think = False
    FakeOllama.bad_answers = 3
    worker.start(["1", "2"])
    assert wait_until(lambda: not worker.running)
    assert worker.store.notes["1"] == {"summary": "", "characters": []}   # failed twice
    assert worker.store.notes["2"]["summary"] == "It rained."             # worked the second time


def test_without_ollama_chapters_are_still_collected(worker, monkeypatch):
    from ui import story_worker as module
    monkeypatch.setattr(module, "OLLAMA", "http://127.0.0.1:9")
    worker.start(["1", "2"])
    assert wait_until(lambda: not worker.running)
    assert worker.needs_ollama
    assert worker.counts() == (2, 0, 2)


@pytest.fixture
def window(worker):
    from ui.story_window import StoryWindow
    window = StoryWindow(worker)
    yield window
    window.close()


def fill(store):
    for number in range(1, 5):
        store.save_notes(str(number), {"summary": f"It <rained>\non day {number}.", "characters": []})
    store.save_whole("First part.\n\nSecond part.", "4")


def test_recap_is_read_paragraph_by_paragraph(window, worker):
    fill(worker.store)
    window.show()
    window.set_novel(worker.novel, worker.store)
    told = []
    window.tell_wanted.connect(told.append)
    window.listen_button.click()
    assert told[0][:4] == [
        (0, "In short, up to chapter 4.", "narrator"), (1, "First part.", "narrator"),
        (2, "Second part.", "narrator"), (3, "Where you stopped.", "narrator")]
    assert told[0][4] == (4, "Chapter 1. It <rained> on day 1.", "narrator")
    # each piece is one paragraph on the page, so the right one is marked
    document = window.recap.document()
    assert document.blockCount() == len(window.pieces)
    assert document.findBlockByNumber(2).text() == "Second part."
    assert document.findBlockByNumber(5).text() == "Ch. 2 It <rained> on day 2."

    window.set_telling(True)
    window.show_spoken(5)
    assert window.recap.extraSelections()[0].cursor.selectedText() == "Ch. 2 It <rained> on day 2."
    worker.store.save_whole("Changed.", "4")
    window.refresh()
    assert "Changed." not in window.recap.toPlainText()   # not while it's read
    window.set_telling(False)
    assert "Changed." in window.recap.toPlainText()
    assert window.recap.extraSelections() == []


def test_listen_from_a_heading(window, worker):
    from PyQt6.QtCore import QUrl
    fill(worker.store)
    window.show()
    window.set_novel(worker.novel, worker.store)
    told = []
    window.tell_wanted.connect(told.append)
    window._open_link(QUrl("listen:3"))
    assert told[0][0] == (3, "Where you stopped.", "narrator")


def test_setup_help_is_only_shown_without_notes(window, worker):
    window.show()
    window.set_novel(worker.novel, worker.store)
    worker.needs_ollama = True
    window.refresh()
    assert "Ollama" in window.recap.toPlainText()
    assert not window.listen_button.isEnabled()
    fill(worker.store)
    window.refresh()
    assert "ollama" not in window.recap.toPlainText().casefold()
    assert "isn't running" not in window.status.text()     # nothing is left to do
    worker.novel.current_chapter = "6"
    window.set_novel(worker.novel, worker.store)
    worker.needs_ollama = True
    window.refresh()
    assert "isn't running" in window.status.text()
