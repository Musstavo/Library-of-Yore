"""Browser extension changes in 2.4.0, run under Node with scripted pages and a fake browser:
series-page detection (for "Add to Library") and reading state kept per tab."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

JS = Path(__file__).resolve().parent / "js"
pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is not installed")


def _node(script, payload):
    proc = subprocess.run(["node", str(JS / script)], input=json.dumps(payload), capture_output=True,
                          text=True, check=True, timeout=30)
    return json.loads(proc.stdout)


def series(*pages):
    return _node("series_harness.js", list(pages))


@pytest.mark.parametrize("page, url, kind", [
    ({"host": "novelfire.net", "path": "/book/shadow-slave", "h1": "Shadow Slave"},
     "https://novelfire.net/book/shadow-slave", "novel"),
    ({"host": "novelphoenix.com", "path": "/novel/shadow-slave/", "title": "Shadow Slave - Novel Phoenix"},
     "https://novelphoenix.com/novel/shadow-slave", "novel"),
    ({"host": "www.wuxiaworld.com", "path": "/novel/against-the-gods", "h1": "Against the Gods"},
     "https://www.wuxiaworld.com/novel/against-the-gods", "novel"),
    ({"host": "freewebnovel.com", "path": "/novel/lord-of-the-mysteries", "og": "Read Lord of the Mysteries Novel"},
     "https://freewebnovel.com/novel/lord-of-the-mysteries", "novel"),
    ({"host": "flamecomics.xyz", "path": "/series/2", "h1": "Omniscient Reader's Viewpoint"},
     "https://flamecomics.xyz/series/2", "manga"),
    ({"host": "flamecomics.xyz", "path": "/novel/8", "h1": "Some Novel"},
     "https://flamecomics.xyz/novel/8", "novel"),
    ({"host": "mangafire.to", "path": "/title/yqqv0-kaijuu-8-gou", "h1": "Kaiju No. 8"},
     "https://mangafire.to/title/yqqv0-kaijuu-8-gou", "manga"),
])
def test_series_pages_are_recognised(page, url, kind):
    r = series(page)[0]
    assert r["sourceUrl"] == url and r["contentType"] == kind and r["novelTitle"]


def test_series_titles_are_cleaned():
    r = series({"host": "novelphoenix.com", "path": "/novel/x", "title": "Shadow Slave - Novel Phoenix"},
               {"host": "freewebnovel.com", "path": "/novel/lotm", "og": "Read Lord of the Mysteries Novel"},
               {"host": "novelfire.net", "path": "/book/no-title-anywhere"})
    assert [x["novelTitle"] for x in r] == ["Shadow Slave", "Lord of the Mysteries", "no title anywhere"]


@pytest.mark.parametrize("host, path", [
    ("novelfire.net", "/book/shadow-slave/chapter-5"),
    ("novelfire.net", "/book/shadow-slave/chapters"),
    ("novelfire.net", "/"),
    ("flamecomics.xyz", "/series/2/f48067c3fe28e0a0"),
    ("mangafire.to", "/title/yqqv0-kaijuu-8-gou/chapter/8205410"),
    ("mangafire.to", "/browse"),
])
def test_chapter_and_other_pages_are_not_series_pages(host, path):
    assert series({"host": host, "path": path, "h1": "x"})[0] is None


def _chapter(tab, title, chapter, url):
    return {"tab": tab, "msg": {"type": "CHAPTER_DETECTED", "payload": {
        "novelTitle": title, "chapter": chapter, "url": url, "sourceUrl": url.rsplit("/", 1)[0]}}}


def test_each_tab_keeps_its_own_reading_state():
    lib = [{"id": "a", "title": "Novel A", "source_url": "https://novelfire.net/book/novel-a", "current_chapter": "3"}]
    out = _node("background_harness.js", {"library": lib, "messages": [
        _chapter(1, "Novel A", "4", "https://novelfire.net/book/novel-a/chapter-4"),
        _chapter(2, "Novel B", "9", "https://novelfire.net/book/novel-b/chapter-9"),
        {"msg": {"type": "GET_STATE", "tabId": 1}},
        {"msg": {"type": "GET_STATE", "tabId": 2}},
        {"close": 2},
        {"msg": {"type": "GET_STATE", "tabId": 2}},
    ]})
    tab1, tab2, after_close = out["replies"][2], out["replies"][3], out["replies"][5]
    assert tab1["reading"]["chapter"] == "4" and tab1["libraryNovel"]["id"] == "a"
    assert tab2["reading"]["chapter"] == "9" and tab2["libraryNovel"] is None
    assert tab1["appVersion"] == "2.4.0" and tab1["appOnline"]
    assert "reading" not in after_close
    assert {b.get("tabId") for b in out["badges"]} == {1, 2}       # badges are per tab


def test_add_novel_message_reports_added_and_duplicates():
    lib = [{"id": "a", "title": "Novel A", "source_url": "https://novelfire.net/book/novel-a", "current_chapter": "3"}]
    out = _node("background_harness.js", {"library": lib, "messages": [
        {"msg": {"type": "ADD_NOVEL", "url": "https://novelfire.net/book/novel-c/chapter-2", "title": "Novel C",
                 "chapter": "2", "contentType": "novel"}},
        {"msg": {"type": "ADD_NOVEL", "url": "https://novelfire.net/book/novel-a", "title": "Novel A"}},
    ]})
    added, dup = out["replies"]
    assert added["ok"] and added["status"] == 201 and added["novel"]["id"] == "new1"
    assert not dup["ok"] and dup["status"] == 409 and dup["duplicate"] == "link"
    assert out["posts"][0] == {"url": "https://novelfire.net/book/novel-c/chapter-2", "title": "Novel C",
                               "chapter": "2", "ambiguous": False, "content_type": "novel", "force": False}


# Popup (fake DOM)

def popup(**payload):
    payload.setdefault("state", {"appOnline": True, "appVersion": "2.4.0"})
    return _node("popup_harness.js", payload)


STALE = {"appOnline": True, "appVersion": "2.4.0",
         "reading": {"novelTitle": "Old", "chapter": "4", "url": "https://novelfire.net/book/old/chapter-4"},
         "libraryNovel": {"id": "x", "title": "Old", "current_chapter": "3", "percent_complete": 1}}


def test_popup_shows_the_series_page_not_a_stale_chapter():
    r = popup(state=STALE, page={"url": "https://novelfire.net/book/new-one", "info": None,
                                 "series": {"novelTitle": "New One", "sourceUrl": "https://novelfire.net/book/new-one",
                                            "contentType": "novel"}})
    assert r["view"] == "view-series" and r["seriesTitle"] == "New One"


def test_popup_shows_the_chapter_on_the_page_and_looks_the_entry_up_fresh():
    r = popup(state=STALE, page={"url": "https://novelfire.net/book/old/chapter-9",
                                 "info": {"novelTitle": "Old", "chapter": "9"}, "series": None},
              find={"found": False})
    assert r["view"] == "view-reading" and r["readingChapter"] == "Ch 9"
    assert not r["libFound"] and "FIND_NOVEL" in r["sent"]       # deleted in the app since: not found


def test_popup_idle_on_a_non_chapter_page_of_a_supported_site():
    r = popup(state=STALE, page={"url": "https://novelfire.net/", "info": None, "series": None})
    assert r["view"] == "view-idle"


def test_popup_warns_when_versions_differ():
    r = popup(state={"appOnline": True, "appVersion": "2.5.0"}, page=None)
    assert "2.4.0" in r["banner"] and "2.5.0" in r["banner"]
    assert popup(state={"appOnline": True, "appVersion": "2.4.0"}, page=None)["banner"] == ""


def test_freewebnovel_site_pages_are_not_series():
    r = series({"host": "freewebnovel.com", "path": "/home.html", "h1": "x"},
               {"host": "freewebnovel.com", "path": "/some-novel.html", "h1": "Some Novel"})
    assert r[0] is None and r[1]["sourceUrl"] == "https://freewebnovel.com/novel/some-novel"


def test_popup_explains_an_app_too_old_for_add_to_library():
    r = popup(page=None, clickAdd=True, addReply={"ok": False, "status": 404, "error": "Not found"})
    assert "too old" in r["addState"] and "Quit" in r["addState"] and "2.4.0" in r["addState"]
    assert popup(page=None, clickAdd=True)["addState"].startswith("Added")
