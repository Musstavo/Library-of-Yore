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
