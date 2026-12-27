"""Built-in reader: links, saved positions, ad blocking and the Read button.
The reader window itself needs a browser engine, so it is replaced here."""
import os
import sys
import types

import pytest

import config
from database.models import Novel
from utils import adblock, reading

PHOENIX = "https://novelphoenix.com/novel/test-novel"


def make_novel(**changes):
    values = {"title": "Test Novel", "source_url": PHOENIX, "current_chapter": "7",
              "latest_chapter": "12", "chapter_list": "1-12"}
    values.update(changes)
    return Novel(**values)


@pytest.mark.parametrize("url, title, expected", [
    (PHOENIX + "/chapter-447", "", ("447", False)),
    ("https://novelfire.net/book/x/chapter-2-5", "", ("2.5", True)),
    ("https://www.wuxiaworld.com/novel/cd/cd-book-21-chapter-44", "", ("21.044", False)),
    ("https://www.wuxiaworld.com/novel/atg/atg-chapter-3", "", ("3", False)),
    ("https://flamecomics.xyz/novel/8/0123456789abcdef", "A - B - Chapter 31 - Flame Comics", ("31", False)),
    (PHOENIX, "", (None, False)),
])
def test_chapter_from_page(url, title, expected):
    assert reading.chapter_from_page(url, title) == expected


def test_chapter_url_only_where_links_are_numbered():
    assert reading.chapter_url(PHOENIX, "8") == PHOENIX + "/chapter-8"
    assert reading.chapter_url(PHOENIX + "/chapter-3", "8") == PHOENIX + "/chapter-8"
    assert reading.chapter_url(PHOENIX, "2.5") == ""
    assert reading.chapter_url("https://www.wuxiaworld.com/novel/atg", "8") == ""


def test_wuxiaworld_links_are_made_from_a_known_one():
    page = "https://www.wuxiaworld.com/novel/atg"
    known = page + "/atg-chapter-3"
    assert reading.chapter_url(page, "8", known) == page + "/atg-chapter-8"
    assert reading.chapter_url(page, "8", page + "/cd-book-2-chapter-3") == ""
    position = {"url": known, "chapter": "3", "scroll": 0.4}
    novel = make_novel(source_url=page, current_chapter="9")
    assert reading.start_link(novel, position) == (page + "/atg-chapter-9", 0.0)


def test_same_site_is_not_fooled_by_similar_names():
    assert reading.same_site("https://www.novelfire.net/a", "https://novelfire.net")
    assert not reading.same_site("https://novelfire.net.evil.example", "https://novelfire.net")
    assert not reading.same_site("", "https://novelfire.net")


def test_start_link_continues_where_you_stopped():
    position = {"url": PHOENIX + "/chapter-7", "chapter": "7", "scroll": 0.4}
    assert reading.start_link(make_novel(), position) == (PHOENIX + "/chapter-7", 0.4)


def test_start_link_follows_progress_made_elsewhere():
    position = {"url": PHOENIX + "/chapter-7", "chapter": "7", "scroll": 0.4}
    novel = make_novel(current_chapter="9")
    assert reading.start_link(novel, position) == (PHOENIX + "/chapter-9", 0.0)


def test_start_link_for_new_and_unnumbered_novels():
    assert reading.start_link(make_novel(current_chapter=None), None) == (PHOENIX + "/chapter-1", 0.0)
    page = "https://www.wuxiaworld.com/novel/atg"
    assert reading.start_link(make_novel(source_url=page), None) == (page, 0.0)


def test_start_link_ignores_a_position_from_another_site():
    position = {"url": "https://novelfire.net/book/test-novel/chapter-7", "chapter": "7", "scroll": 0.4}
    assert reading.start_link(make_novel(), position) == (PHOENIX + "/chapter-7", 0.0)


def test_positions_survive_a_restart_and_a_broken_file(tmp_path):
    path = tmp_path / "positions.json"
    reading.ReadingPositions(path).save("a", PHOENIX + "/chapter-7", "7", 0.5)
    assert reading.ReadingPositions(path).get("a")["scroll"] == 0.5
    path.write_text("not json", encoding="utf-8")
    assert reading.ReadingPositions(path).get("a") is None


def test_ad_blocker(tmp_path):
    pytest.importorskip("adblock")
    path = tmp_path / "adblock.dat"
    blocker = adblock.Blocker()
    assert not blocker.load(path)
    assert not blocker.is_ad("https://ads.example/a.js", PHOENIX, "script")
    assert adblock.needs_update(path)

    adblock.build("[Adblock Plus 2.0]\n||ads.example^\nnovelphoenix.com##.banner\n", path)
    assert blocker.load(path)
    assert blocker.is_ad("https://ads.example/a.js", PHOENIX, "script")
    assert not blocker.is_ad("https://novelphoenix.com/a.js", PHOENIX, "script")
    assert blocker.hidden_selectors(PHOENIX) == [".banner"]
    assert not adblock.needs_update(path)
    os.utime(path, (0, 0))
    assert adblock.needs_update(path)


def test_read_button_is_only_for_novels_with_a_link():
    pytest.importorskip("PyQt6")
    from PyQt6.QtWidgets import QApplication
    from ui.novel_card import NovelCard
    app = QApplication.instance() or QApplication([])
    asked = []
    card = NovelCard(make_novel(_id="n1"))
    card.read_requested.connect(asked.append)
    card.read_btn.click()
    assert asked == ["n1"]
    assert not card.read_btn.isHidden()
    assert NovelCard(make_novel(content_type="manga")).read_btn.isHidden()
    assert NovelCard(make_novel(source_url="")).read_btn.isHidden()
    app.processEvents()


def test_missing_browser_engine_is_explained(monkeypatch):
    pytest.importorskip("PyQt6")
    import ui.main_window as mw
    messages = []
    monkeypatch.setattr(mw.QMessageBox, "information", lambda *args: messages.append(args[2]))
    monkeypatch.setitem(sys.modules, "ui.reader_window", None)
    window = types.SimpleNamespace(
        reader_window=None, repo=types.SimpleNamespace(get_by_id=lambda novel_id: make_novel()))
    mw.MainWindow._open_reader(window, "n1")
    assert "PyQt6-WebEngine" in messages[0]
    assert window.reader_window is None


def test_reader_settings_have_defaults():
    cfg = config.load_config()
    assert cfg["reader_mode"]
    assert not cfg["reader_block_ads"]     # the sites live off their ads


def test_a_packaged_app_without_the_reader_points_to_the_download(monkeypatch):
    pytest.importorskip("PyQt6")
    import ui.main_window as mw
    error = ImportError("No module named 'PyQt6.QtWebEngineCore'")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert "releases/latest" in mw.reader_problem(error)
    assert "pip install" not in mw.reader_problem(error)
    assert "couldn't start" in mw.reader_problem(RuntimeError("no text view"))


@pytest.fixture
def reader(tmp_path, monkeypatch):
    """A reader whose pages load instantly, without a browser engine."""
    pytest.importorskip("PyQt6.QtWebEngineWidgets")
    from PyQt6.QtCore import QUrl
    from ui import reader_window as rw

    class FakePage:
        address = ""

        def url(self):
            return QUrl(self.address)

        def setUrl(self, url):
            self.address = url.toString()

        def setAudioMuted(self, on):
            pass

    novel = make_novel(_id="n1")
    opened = []
    page = FakePage()

    def set_url(url):
        opened.append(url.toString())
        page.address = url.toString()

    silent = types.SimpleNamespace(
        hide=lambda: None, setText=lambda text: None, setVisible=lambda on: None,
        start=lambda: None, stop=lambda: None, isActive=lambda: False, isChecked=lambda: True,
        clearMessage=lambda: None, showMessage=lambda text, ms=0: fake.messages.append(text))
    box = types.SimpleNamespace(value="", hasFocus=lambda: False, selectAll=lambda: None,
                                setFixedWidth=lambda width: None,
                                setModified=lambda on: None, isModified=lambda: False)
    box.setText = lambda text: setattr(box, "value", text)
    box.text = lambda: box.value
    fake = types.SimpleNamespace(
        novel=novel, opened=opened, page=page, view=types.SimpleNamespace(setUrl=set_url),
        positions=reading.ReadingPositions(tmp_path / "positions.json"),
        novel_id=None, chapter=None, page_url="", scroll=0.0, restore_url="", restore_scroll=0.0,
        closing=False, loading=False, checks=0, shown=[], messages=[], asked=[],
        links={}, question=0, wanted=None, back_to=None,
        chapter_box=box, chapter_total=silent, back_button=silent, cover=silent,
        statusBar=lambda: silent, _focus_page=lambda: None,
        chapter_label=silent, progress_button=silent, check_timer=silent, reader_action=silent,
        repo=types.SimpleNamespace(get_by_id=lambda novel_id: novel),
        setWindowTitle=lambda title: None, _update_filters=lambda: None, _read_scroll=lambda: None,
        _show_view=lambda: None, _show_progress=lambda: None,
        story_worker=types.SimpleNamespace(set_novel=lambda *a: None), story_window=None,
        _keep_story=lambda result: None, telling=False,
        listening=False, listen_label=silent, _make_script=lambda result: result["blocks"],
        listen_action=types.SimpleNamespace(setChecked=lambda on: setattr(fake, "listening", on)))

    def ask_link(asked_novel, chapter, otherwise=None):
        fake.question += 1
        fake.wanted = (chapter, otherwise)
        fake.asked.append(chapter)

    fake._ask_link = ask_link
    fake._call_text = lambda name, value: fake.shown.append(value)
    fake.next_link = ""
    fake.ahead = rw.NextChapter(None)
    fake._stop_ahead = fake.ahead.forget
    fake._load_ahead = lambda: None
    for name in ("open_novel", "_open_page", "_leave_chapter", "_show_chapter", "_start_loading", "_save_position", "_page_checked", "_show_box",
                 "_go_to_typed", "_go_to_chapter", "_jump", "_go_back", "_set_back", "_forget_question",
                 "_is_finding_start", "_links_answered", "_page_changed"):
        setattr(fake, name, types.MethodType(getattr(rw.ReaderWindow, name), fake))

    def chapter_opened(url, title, novel_url=""):
        fake.chapter = reading.chapter_from_page(url, title)[0]
        fake._save_position()

    fake._chapter_opened = chapter_opened
    fake.answer = lambda: fake._page_checked(
        {"url": page.address, "title": "", "heading": "", "blocks": [{"kind": "text", "text": "x"}]})
    return fake


def test_read_on_the_open_chapter_changes_nothing(reader):
    reader.open_novel(reader.novel)
    reader.answer()
    reader.scroll = 0.5
    reader.open_novel(reader.novel)
    assert len(reader.opened) == 1
    assert (reader.chapter, reader.page_url) == ("7", PHOENIX + "/chapter-7")
    assert reader.positions.get("n1")["scroll"] == 0.5


def test_a_saved_place_is_not_used_for_another_chapter(reader):
    reader.positions.save("n1", PHOENIX + "/chapter-7", "7", 0.5)
    reader.open_novel(reader.novel)
    assert reader.restore_scroll == 0.5
    reader.page.address = PHOENIX + "/chapter-8"     # moved on before it had loaded
    reader.answer()
    assert (reader.chapter, reader.scroll) == ("8", 0.0)


def test_a_page_that_failed_can_be_opened_again(reader):
    reader.open_novel(reader.novel)
    reader.loading = False                           # it gave up without any text
    reader.open_novel(reader.novel)
    assert reader.loading
    reader.answer()
    assert reader.chapter == "7"


# Typing a chapter number

def _type(reader, text):
    reader.chapter_box.setText(text)
    reader._go_to_typed()


@pytest.mark.parametrize("typed, chapters, latest, chapter, message", [
    ("9", "1-12", "12", "9", ""),
    (" 009 ", "1-12", "12", "9", ""),
    ("2.5", "1-2,2.5,3-12", "12", "2.5", ""),
    ("13", "1-12", "12", None, "This novel has chapters 1 to 12."),
    ("0", "1-12", "12", None, "This novel has chapters 1 to 12."),
    ("5", "1-4,6-12", "12", None, "The site has no chapter 5."),
    ("99", "", "12", None, "The latest is 12."),
    ("7", "", None, "7", ""),
    ("", "1-12", "12", None, "Type a chapter number"),
    ("abc", "1-12", "12", None, "Type a chapter number"),
    ("-3", "1-12", "12", None, "Type a chapter number"),
])
def test_typed_chapter_numbers_are_checked(typed, chapters, latest, chapter, message):
    found, problem = reading.check_chapter(typed, chapters, latest)
    assert found == chapter
    assert message in problem and bool(problem) == bool(message)


def test_a_jump_opens_the_chapter_and_can_be_undone(reader):
    reader.open_novel(reader.novel)
    reader.answer()
    reader.scroll = 0.4
    _type(reader, "11")
    assert reader.opened[-1] == PHOENIX + "/chapter-11"
    assert reader.back_to == ("7", PHOENIX + "/chapter-7", 0.4)
    reader.page_url = ""
    reader.answer()
    assert reader.chapter == "11"
    assert reader.positions.get("n1") == {"url": PHOENIX + "/chapter-7", "chapter": "7", "scroll": 0.4}
    reader._go_back()
    assert (reader.opened[-1], reader.restore_scroll, reader.back_to) == (PHOENIX + "/chapter-7", 0.4, None)


def test_a_second_jump_still_goes_back_to_the_start(reader):
    reader.open_novel(reader.novel)
    reader.answer()
    _type(reader, "11")
    reader.page_url = ""
    reader.answer()
    _type(reader, "2")
    assert reader.back_to[0] == "7"


def test_a_wrong_number_opens_nothing(reader):
    reader.open_novel(reader.novel)
    reader.answer()
    _type(reader, "500")
    assert len(reader.opened) == 1 and reader.back_to is None
    assert "chapters 1 to 12" in reader.messages[-1]


FLAME = "https://flamecomics.xyz/novel/8"


def _flame(reader):
    reader.novel.source_url = FLAME
    reader.positions.positions.clear()


def test_a_site_with_unknown_links_is_asked_before_opening(reader):
    _flame(reader)
    reader.open_novel(reader.novel)
    assert reader.asked == ["7"] and reader.opened == [] and reader._is_finding_start()
    reader._links_answered(reader.question, {"7": FLAME + "/aa07", "9": FLAME + "/aa09"}, "")
    assert reader.opened == [FLAME + "/aa07"]
    reader.chapter, reader.page_url = "7", FLAME + "/aa07"
    _type(reader, "9")                               # known already, so not asked again
    assert reader.opened[-1] == FLAME + "/aa09" and reader.asked == ["7"]


def test_without_an_answer_the_novels_page_opens(reader):
    _flame(reader)
    reader.open_novel(reader.novel)
    reader._links_answered(reader.question, {}, "no connection")
    assert reader.opened == [FLAME]


def test_an_old_answer_is_ignored(reader):
    _flame(reader)
    reader.open_novel(reader.novel)
    old = reader.question
    reader._forget_question()
    reader._links_answered(old, {"7": FLAME + "/aa07"}, "")
    assert reader.opened == []


def test_a_number_typed_while_the_first_link_is_asked(reader):
    _flame(reader)
    reader.open_novel(reader.novel)
    _type(reader, "9")
    assert reader.asked == ["7", "9"] and reader._is_finding_start()
    reader._links_answered(reader.question, {}, "no connection")
    assert reader.opened == [FLAME]                  # not stuck on "Finding chapter 9"


def test_going_on_by_hand_cancels_a_jump(reader):
    from PyQt6.QtCore import QUrl
    _flame(reader)
    reader.links["n1"] = {"7": FLAME + "/aa07"}
    reader.open_novel(reader.novel)
    reader.chapter, reader.page_url = "7", FLAME + "/aa07"
    _type(reader, "11")
    asked = reader.question
    reader._page_changed(QUrl(FLAME + "/aa08"))      # Next, before the site answered
    reader._links_answered(asked, {"11": FLAME + "/aa11"}, "")
    assert reader.opened == [FLAME + "/aa07"]


def test_typing_the_chapter_you_came_from_goes_back_to_its_place(reader):
    reader.open_novel(reader.novel)
    reader.answer()
    reader.scroll = 0.4
    _type(reader, "11")
    reader.page_url = ""
    reader.answer()
    _type(reader, "7")
    assert (reader.opened[-1], reader.restore_scroll, reader.back_to) == (PHOENIX + "/chapter-7", 0.4, None)


def test_a_chapter_that_failed_to_load_can_be_typed_again(reader):
    reader.open_novel(reader.novel)
    reader.loading = False
    _type(reader, "7")
    assert reader.loading and reader.back_to is None


def test_a_failed_jump_stays_where_you_are(reader):
    _flame(reader)
    reader.links["n1"] = {"7": FLAME + "/aa07"}
    reader.open_novel(reader.novel)
    reader.chapter, reader.page_url = "7", FLAME + "/aa07"
    _type(reader, "9")
    reader._links_answered(reader.question, {}, "no connection")
    assert reader.opened == [FLAME + "/aa07"] and reader.back_to is None
    assert "Check your connection" in reader.messages[-1]


@pytest.mark.parametrize("known, chapter, expected", [
    ("https://www.wuxiaworld.com/novel/atg/atg-chapter-1", "2190", "atg/atg-chapter-2190"),
    ("https://www.wuxiaworld.com/novel/x/chapter-1", "20", "x/chapter-20"),
    ("https://www.wuxiaworld.com/novel/cd/cd-book-1-chapter-1", "21.044", "cd/cd-book-21-chapter-44"),
    ("https://www.wuxiaworld.com/novel/cd/cd-book-1-chapter-1", "21.04", "cd/cd-book-21-chapter-40"),
    ("https://www.wuxiaworld.com/novel/cd/cd-book-1-chapter-1", "21", ""),
    ("https://www.wuxiaworld.com/novel/atg/atg-chapter-1", "2.5", ""),
])
def test_wuxiaworld_links_follow_a_known_one(known, chapter, expected):
    source = known.rsplit("/", 1)[0]
    found = reading.chapter_url(source, chapter, known)
    assert found == ("https://www.wuxiaworld.com/novel/" + expected if expected else "")


# The next chapter, loaded ahead

class AheadPage:
    def __init__(self):
        self.address = ""

    def setUrl(self, url):
        self.address = url.toString()

    def url(self):
        from PyQt6.QtCore import QUrl
        return QUrl(self.address)

    def setAudioMuted(self, on):
        pass


@pytest.fixture
def ahead(reader):
    """The reader above, reading chapter 7, with a second page."""
    from ui import reader_window as rw
    del reader._load_ahead, reader._stop_ahead
    reader.ahead = rw.NextChapter(AheadPage())
    reader.ahead_timer = types.SimpleNamespace(start=lambda: None, stop=lambda: None)
    reader.view.setPage = lambda page: None
    reader._run_script = lambda *a: reader.messages.append("followed the page's link")
    for name in ("_load_ahead", "_stop_ahead", "_open_ahead", "_neighbour_link", "_follow", "_check_ahead",
                 "_ahead_loaded", "_prepare_next"):
        setattr(reader, name, types.MethodType(getattr(rw.ReaderWindow, name), reader))
    reader._read_page = lambda page, callback: callback(
        {"url": page.address, "title": "", "heading": "", "blocks": [{"kind": "text", "text": "x"}]})
    reader.open_novel(reader.novel)
    reader.answer()
    return reader


def test_the_next_chapter_is_loaded_but_not_counted_as_read(ahead):
    assert ahead.ahead.page.address == PHOENIX + "/chapter-8"
    ahead._check_ahead()
    assert ahead.ahead.result and ahead.chapter == "7"
    assert ahead.positions.get("n1")["chapter"] == "7"


def test_next_shows_it_at_once_and_loads_one_more(ahead):
    ahead._check_ahead()
    ahead._follow("next")
    assert ahead.chapter == "8" and not ahead.loading and "followed the page's link" not in ahead.messages
    ahead.ahead.page.address = ""
    ahead._load_ahead()
    assert ahead.ahead.url == PHOENIX + "/chapter-9"


def test_next_waits_for_a_page_that_is_still_loading(ahead):
    ahead._follow("next")
    assert ahead.loading and ahead.page.address == PHOENIX + "/chapter-8"


def test_a_page_that_failed_ahead_is_opened_the_ordinary_way(ahead):
    ahead._ahead_loaded(ahead.ahead.page, False)
    ahead._follow("next")
    assert ahead.messages[-1] == "followed the page's link" and ahead.chapter == "7"


def test_nothing_is_loaded_ahead_of_the_latest_chapter(ahead):
    ahead.chapter = "12"
    ahead._load_ahead()
    assert ahead.ahead.url == "" and ahead.ahead.page.address == "about:blank"


# Listening while the page changes

@pytest.fixture
def listening_ahead(ahead):
    """The reader above, reading out loud."""
    from ui import reader_window as rw
    calls = []
    ahead.calls = calls
    ahead.listening = True
    ahead.continue_action = types.SimpleNamespace(isChecked=lambda: True)
    ahead.listener = types.SimpleNamespace(
        active=False,
        clear=lambda: calls.append("clear"),
        start=lambda script, block: calls.append(("start", script, block)),
        prepare=lambda script: calls.append(("prepare", script)))
    ahead._stop_listening = lambda message="": calls.append(("stop", message))
    for name in ("_read_chapter", "_chapter_read", "go_next", "_open_neighbour"):
        setattr(ahead, name, types.MethodType(getattr(rw.ReaderWindow, name), ahead))
    return ahead


def test_the_next_chapter_is_spoken_from_the_page_loaded_ahead(listening_ahead):
    reader = listening_ahead
    reader._check_ahead()
    words = reader.ahead.result["blocks"]
    assert reader.calls == [("prepare", words)]
    reader._chapter_read()
    assert reader.chapter == "8"
    assert ("start", words, None) in reader.calls and "clear" not in reader.calls


def test_listening_goes_on_after_a_page_that_loads_slowly(listening_ahead):
    reader = listening_ahead
    reader._chapter_read()                           # nothing is there yet
    assert reader.loading and reader.calls == ["clear"]
    reader._read_page(reader.page, reader._page_checked)
    assert reader.calls[1][0] == "start"


def test_listening_ends_where_there_is_no_next_chapter(listening_ahead):
    reader = listening_ahead
    reader.chapter = "12"
    reader._open_neighbour("next")
    assert reader.calls == [("stop", "There's no next chapter link on this page.")]


def test_opening_a_novel_stops_listening_but_not_the_open_chapter(listening_ahead):
    reader = listening_ahead
    reader.open_novel(reader.novel)
    assert reader.listening
    reader.novel._id = "n2"
    reader.open_novel(reader.novel)
    assert not reader.listening
