"""Tests for the v2.4.0 fixes and features."""
from pathlib import Path

from utils import chapters as C

FIXTURES = Path(__file__).parent / "fixtures"


# Progress: decimal and book.chapter numbering

def test_simple_mode_decimal_latest_is_not_up_to_date():
    p = C.compute_progress("7.1", "7.2")
    assert not p.up_to_date and p.behind == 1
    assert p.next_chapter == "7.2"          # never skips past the latest
    assert p.percent < 100


def test_simple_mode_reaching_decimal_latest_is_up_to_date():
    p = C.compute_progress("7.2", "7.2")
    assert p.up_to_date and p.behind == 0 and p.percent == 100.0


def test_simple_mode_whole_chapters_unchanged():
    p = C.compute_progress("10", "15")
    assert p.behind == 5 and p.next_chapter == "11" and not p.up_to_date
    assert C.compute_progress("15", "15").up_to_date


def test_book_chapter_novel_gets_exact_list_progress(monkeypatch):
    from tests.test_sites_v220 import _wx
    r = _wx(monkeypatch, "coiling-dragon")
    chapter_list = C.encode_ranges(r.chapter_list)
    p = C.compute_progress("21.04", r.latest_chapter, chapter_list)
    assert p.mode == "list" and p.behind == 4 and not p.up_to_date
    assert p.next_chapter == "21.041"
    p = C.compute_progress("1.023", r.latest_chapter, chapter_list)
    assert p.next_chapter == "21.001"       # straight into the next book
    assert p.behind == 44


# Local API: Host check, threading, /add

import http.client
import json
import socket
import threading
import time
from http.server import ThreadingHTTPServer

import pytest

import api_server as api
from database.models import Novel, NovelRepository


@pytest.fixture()
def api_srv():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), api.Handler)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv.server_address[1]
    srv.shutdown()
    srv.server_close()


def _req(port, method, path, body=None, host=None, content_type="application/json"):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    headers = {"Host": host or f"127.0.0.1:{port}"}
    if body is not None:
        headers["Content-Type"] = content_type
        body = json.dumps(body)
    c.request(method, path, body=body, headers=headers)
    r = c.getresponse()
    data = json.loads(r.read() or b"null")
    c.close()
    return r.status, data


def test_foreign_host_header_is_refused(api_srv):
    repo = NovelRepository()
    nid = repo.insert(Novel(title="Host check secret"))
    status, _ = _req(api_srv, "GET", "/novels", host=f"evil.example:{api_srv}")
    assert status == 403
    status, _ = _req(api_srv, "POST", "/progress", {"novel_id": nid, "chapter": "9"},
                     host=f"evil.example:{api_srv}")
    assert status == 403
    assert repo.get_by_id(nid).current_chapter is None
    assert _req(api_srv, "GET", "/health", host=f"localhost:{api_srv}")[0] == 200
    assert _req(api_srv, "GET", "/health", host="127.0.0.1:1")[0] == 403   # wrong port


def test_host_allowed_parsing():
    assert api._host_allowed("127.0.0.1:7337") and api._host_allowed("localhost")
    assert api._host_allowed("[::1]:7337")
    assert not api._host_allowed("") and not api._host_allowed("127.0.0.1.evil.example:7337")


def test_stalled_client_does_not_block_others(api_srv):
    s = socket.create_connection(("127.0.0.1", api_srv))
    s.sendall(b"POST /progress HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Type: application/json\r\n"
              b"Content-Length: 50\r\n\r\n{")
    time.sleep(0.2)
    assert _req(api_srv, "GET", "/health")[0] == 200
    s.close()


def test_negative_content_length_is_rejected(api_srv):
    s = socket.create_connection(("127.0.0.1", api_srv), timeout=5)
    s.sendall(f"POST /progress HTTP/1.1\r\nHost: 127.0.0.1:{api_srv}\r\n"
              "Content-Type: application/json\r\nContent-Length: -1\r\n\r\n{}".encode())
    assert b" 400 " in s.recv(200)
    s.close()


def test_add_creates_entry_and_refuses_duplicates(api_srv, monkeypatch):
    added = []
    monkeypatch.setattr(api, "_added_callback", added.append)
    url = "https://novelfire.net/book/add-test-novel/chapter-12"
    status, data = _req(api_srv, "POST", "/add", {"url": url, "title": "Add Test Novel", "chapter": "12"})
    assert status == 201 and data["added"]
    novel = NovelRepository().get_by_id(data["novel"]["id"])
    assert novel.source_url == "https://novelfire.net/book/add-test-novel"   # series page, not the chapter
    assert novel.current_chapter == "12" and novel.last_read is not None
    assert novel.source_name == "novelfire" and added == [novel._id]

    status, data = _req(api_srv, "POST", "/add", {"url": url, "title": "Add Test Novel"})
    assert status == 409 and data["duplicate"] == "link"

    other_site = "https://freewebnovel.com/novel/add-test-novel"
    status, data = _req(api_srv, "POST", "/add", {"url": other_site, "title": "Add Test Novel"})
    assert status == 409 and data["duplicate"] == "title"
    status, data = _req(api_srv, "POST", "/add", {"url": other_site, "title": "Add Test Novel", "force": True})
    assert status == 201


def test_add_rejects_unsupported_site_and_missing_title(api_srv):
    assert _req(api_srv, "POST", "/add", {"url": "https://example.com/x", "title": "X"})[0] == 400
    assert _req(api_srv, "POST", "/add", {"url": "https://novelfire.net/book/x"})[0] == 400
    assert _req(api_srv, "POST", "/add", {"url": "https://novelfire.net/book/x", "title": "X"},
                content_type="text/plain")[0] == 415


def test_add_manga_type_from_site(api_srv):
    status, data = _req(api_srv, "POST", "/add", {"url": "https://mangafire.to/title/zz9x1-some-manga",
                                                   "title": "Some Manga"})
    assert status == 201 and data["novel"]["content_type"] == "manga"


# Matching: duplicates and tie-break

def test_find_by_url_prefers_most_recently_read_duplicate():
    import datetime
    from utils import matching
    old = Novel(title="Dup", source_url="https://novelfire.net/book/dup-series", _id="a")
    new = Novel(title="Dup", source_url="https://novelfire.net/book/dup-series", _id="b",
                last_read=datetime.datetime(2026, 12, 1))
    assert matching._find_by_url([old, new], "https://novelfire.net/book/dup-series/chapter-3")._id == "b"
    assert matching._find_by_url([new, old], "https://novelfire.net/book/dup-series/chapter-3")._id == "b"


def test_find_duplicate_kinds():
    from utils import matching
    lib = [Novel(title="Shadow Slave", source_url="https://novelfire.net/book/shadow-slave", _id="s")]
    d = matching.find_duplicate(lib, "https://novelfire.net/book/shadow-slave/chapter-9", "x")
    assert d.kind == "link" and d.novel._id == "s"
    d = matching.find_duplicate(lib, "https://novelphoenix.com/novel/shadow-slave", "Shadow  Slave")
    assert d.kind == "title"
    assert matching.find_duplicate(lib, "", "Shadow Slave", exclude_id="s") is None
    assert matching.find_duplicate(lib, "https://novelphoenix.com/novel/other", "Other") is None


# Locked chapters that become free

def test_locked_list_clears_when_site_reports_none_locked():
    from database.models import apply_scrape_result
    from scrapers.base import ScraperResult
    n = Novel(title="W", latest_chapter="100", current_chapter="95")
    apply_scrape_result(n, ScraperResult(source_name="wuxiaworld", success=True, latest_chapter="105",
                                         locked_list=["101", "102", "103", "104", "105"], locked_known=True))
    assert n.progress.locked_behind == 5
    apply_scrape_result(n, ScraperResult(source_name="wuxiaworld", success=True, latest_chapter="105",
                                         locked_list=[], locked_known=True))
    assert n.locked_list == "" and n.progress.locked_behind == 0


def test_unknown_locked_state_keeps_stored_list():
    from database.models import apply_scrape_result
    from scrapers.base import ScraperResult
    n = Novel(title="W", latest_chapter="100", current_chapter="95", locked_list="99-100")
    apply_scrape_result(n, ScraperResult(source_name="wuxiaworld", success=True, latest_chapter="100"))
    assert n.locked_list == "99-100"     # a fallback parse that knows nothing changes nothing


def test_real_scrapers_mark_locked_known(monkeypatch):
    from tests.test_sites_v220 import _wx
    assert _wx(monkeypatch, "against-the-gods").locked_known


# Edit dialog keeps changes made while it was open; duplicates refused

@pytest.fixture(scope="module")
def qapp():
    from PyQt6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture
def quiet_boxes(monkeypatch):
    from PyQt6.QtWidgets import QMessageBox
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: None)
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: None)


def test_edit_dialog_keeps_progress_saved_while_open(qapp, quiet_boxes):
    from database.models import apply_scrape_result
    from scrapers.base import ScraperResult
    from ui.add_novel_dialog import AddNovelDialog
    repo = NovelRepository()
    nid = repo.insert(Novel(title="Open Dialog Novel", current_chapter="10", latest_chapter="20",
                            source_url="https://novelfire.net/book/open-dialog-novel"))
    d = AddNovelDialog(repo, repo.get_by_id(nid))
    # While the dialog is open: the extension records chapter 15, a refresh finds chapter 25
    repo.advance_progress(nid, "15")
    fresh = repo.get_by_id(nid)
    apply_scrape_result(fresh, ScraperResult(source_name="novelfire", success=True, latest_chapter="25"))
    repo.update(fresh)
    d.notes_input.setPlainText("edited in the dialog")
    d._save_novel()
    saved = repo.get_by_id(nid)
    assert saved.current_chapter == "15" and saved.latest_chapter == "25"
    assert saved.notes == "edited in the dialog"


def test_edit_dialog_still_applies_a_chapter_you_typed(qapp, quiet_boxes):
    from ui.add_novel_dialog import AddNovelDialog
    repo = NovelRepository()
    nid = repo.insert(Novel(title="Typed Chapter Novel", current_chapter="3"))
    d = AddNovelDialog(repo, repo.get_by_id(nid))
    d.current_chapter_input.setText("7")
    d._save_novel()
    saved = repo.get_by_id(nid)
    assert saved.current_chapter == "7" and saved.read_count == 1 and saved.last_read


def test_add_dialog_refuses_same_link(qapp, quiet_boxes, monkeypatch):
    from ui.add_novel_dialog import AddNovelDialog
    repo = NovelRepository()
    repo.insert(Novel(title="Dup Link Novel", source_url="https://novelfire.net/book/dup-link-novel"))
    before = len(repo.get_all())
    d = AddNovelDialog(repo)
    asked = []
    monkeypatch.setattr(d, "_confirm_duplicate", lambda dup: asked.append(dup.kind) or False)
    d.title_input.setText("Something Else")
    d.url_input.setText("https://novelfire.net/book/dup-link-novel/chapter-4")
    d._save_novel()
    assert asked == ["link"] and len(repo.get_all()) == before


def test_add_dialog_title_duplicate_can_be_added_anyway(qapp, quiet_boxes, monkeypatch):
    from ui.add_novel_dialog import AddNovelDialog
    repo = NovelRepository()
    repo.insert(Novel(title="Same Title Elsewhere", source_url="https://novelfire.net/book/same-title-elsewhere"))
    before = len(repo.get_all())
    d = AddNovelDialog(repo)
    monkeypatch.setattr(d, "_confirm_duplicate", lambda dup: dup.kind == "title")
    d.title_input.setText("Same Title Elsewhere")
    d.url_input.setText("https://novelphoenix.com/novel/same-title-elsewhere")
    d._save_novel()
    assert len(repo.get_all()) == before + 1


def test_plus_button_disabled_at_latest_chapter(qapp):
    from ui.novel_card import NovelCard
    card = NovelCard(Novel(title="Level", current_chapter="100", latest_chapter="100", chapter_list="1-100"))
    assert not card.plus_btn.isEnabled()
    card.set_novel(Novel(title="Level", current_chapter="99", latest_chapter="100", chapter_list="1-100"))
    assert card.plus_btn.isEnabled()
    card.set_novel(Novel(title="Unknown latest", current_chapter="5"))
    assert card.plus_btn.isEnabled()


# Import / export

from utils import exporting, importing as IM   # noqa: E402


@pytest.mark.parametrize("fmt", ["json", "csv", "xml"])
def test_novelphoenix_export_is_recognised(fmt):
    f = IM.read_import_file(FIXTURES / f"novelphoenix_library.{fmt}")
    assert f.kind == IM.KIND_NOVELPHOENIX and len(f.rows) == 6 and f.needs_site
    by_title = {r.title: r for r in f.rows}
    assert by_title["Shadow Slave"].status == "ongoing"
    assert by_title["Kumo Desu ga, Nani ka?"].status is None          # "Unknown"
    assert by_title["A Stay-at-home Dad\u2019s Restaurant In An Alternate World"].status == "planned"
    assert all(r.site_hint == "novelphoenix" and not r.source_url for r in f.rows)
    assert by_title["Shadow Slave"].external_id == "101"


def test_novelfire_named_file_uses_novelfire(tmp_path):
    p = tmp_path / "Novelfire-library.json"
    p.write_text((FIXTURES / "novelphoenix_library.json").read_text(encoding="utf-8"), encoding="utf-8")
    assert {r.site_hint for r in IM.read_import_file(p).rows} == {"novelfire"}


def test_status_mapping():
    assert IM.map_status("Plan to Read") == "planned" and IM.map_status("Reading") == "ongoing"
    assert IM.map_status("On Hold") == "hiatus" and IM.map_status("Completed") == "completed"
    assert IM.map_status("Unknown") is None and IM.map_status("") is None


def _lib_novels():
    import datetime as dt
    return [
        Novel(title="Exported One", author="A. Writer", source_name="novelfire",
              source_url="https://novelfire.net/book/exported-one", current_chapter="12", latest_chapter="40",
              chapter_list="1-40", locked_list="39-40", status="hiatus", site_status="ongoing", rating=8,
              genres=["Fantasy", "Action"], synopsis="Line one\nline two", notes="=reread from vol 3",
              read_count=4, last_read=dt.datetime(2026, 12, 1, 10, 0), date_added=dt.datetime(2026, 1, 2)),
        Novel(title="Caf\u00e9 \u2019Manga\u2019", content_type="manga", source_name="mangafire",
              source_url="https://mangafire.to/title/zz9x1-cafe", current_chapter="7.5"),
    ]


class _ListRepo:
    def __init__(self, novels):
        self.novels = novels

    def get_all(self, **kw):
        return list(self.novels)

    def export_to_list(self):
        return [{"Title": n.title, "Notes": n.notes} for n in self.novels]


@pytest.mark.parametrize("fmt", ["json", "csv", "xml"])
def test_own_export_round_trips(tmp_path, fmt):
    path = tmp_path / f"lib.{fmt}"
    assert exporting.export_library(_ListRepo(_lib_novels()), path) == 2
    f = IM.read_import_file(path)
    assert f.kind == IM.KIND_OURS and not f.needs_site
    a = {r.title: r for r in f.rows}["Exported One"]
    assert a.source_url == "https://novelfire.net/book/exported-one" and a.author == "A. Writer"
    assert a.current_chapter == "12" and a.latest_chapter == "40"
    assert a.chapter_list == "1-40" and a.locked_list == "39-40"
    assert a.status == "hiatus" and a.site_status == "ongoing" and a.rating == 8
    assert a.genres == ["Fantasy", "Action"] and a.notes == "=reread from vol 3"
    assert a.read_count == 4 and a.last_read.year == 2026 and a.date_added.month == 1
    b = {r.title: r for r in f.rows}["Caf\u00e9 \u2019Manga\u2019"]
    assert b.content_type == "manga" and b.current_chapter == "7.5"


def test_excel_export_keeps_equals_text_as_text(tmp_path):
    import openpyxl
    path = tmp_path / "lib.xlsx"
    exporting.export_library(_ListRepo(_lib_novels()), path)
    ws = openpyxl.load_workbook(path).active
    note = ws.cell(row=2, column=2)
    assert note.value == "=reread from vol 3" and note.data_type == "s"


def test_export_rejects_unknown_extension_and_empty(tmp_path):
    with pytest.raises(ValueError):
        exporting.export_library(_ListRepo(_lib_novels()), tmp_path / "lib.txt")
    with pytest.raises(ValueError):
        exporting.export_library(_ListRepo([]), tmp_path / "lib.json")


def test_generic_csv_with_other_column_names_and_cp1252(tmp_path):
    p = tmp_path / "list.csv"
    p.write_bytes("Name;Link;Chapter;Status;Comment\n"
                  "Caf\u00e9 Novel;https://www.wuxiaworld.com/novel/cafe-novel/cafe-novel-chapter-3;3;Reading;nice\n"
                  "No Link Here;;;Plan to read;\n".encode("cp1252"))
    f = IM.read_import_file(p)
    assert f.kind == IM.KIND_GENERIC and len(f.rows) == 2
    r = f.rows[0]
    assert r.title == "Caf\u00e9 Novel" and r.current_chapter == "3" and r.status == "ongoing" and r.notes == "nice"
    novel = IM.novel_from_row(r)
    assert novel.source_url == "https://www.wuxiaworld.com/novel/cafe-novel" and novel.source_name == "wuxiaworld"
    assert IM.novel_from_row(f.rows[1]).source_name == "manual"


def test_bad_files_are_refused(tmp_path):
    cases = {
        "x.xml": '<?xml version="1.0"?><!DOCTYPE l [<!ENTITY a "aaaa">]><library><item><title>&a;</title></item></library>',
        "y.json": '{"nothing": 1}',
        "z.csv": "foo,bar\n1,2\n",
        "w.txt": "title\nX\n",
        "v.json": "{not json",
    }
    for name, text in cases.items():
        p = tmp_path / name
        p.write_text(text, encoding="utf-8")
        with pytest.raises(IM.ImportFileError):
            IM.read_import_file(p)


def test_plan_flags_duplicates_and_updates():
    existing = [
        Novel(title="Shadow Slave", source_url="https://novelfire.net/book/shadow-slave", _id="ss"),
        Novel(title="Exported One", source_url="https://novelfire.net/book/exported-one",
              current_chapter="5", _id="eo"),
    ]
    f = IM.read_import_file(FIXTURES / "novelphoenix_library.json")
    plan = {p.row.title: p for p in IM.build_plan(f, existing)}
    assert plan["Shadow Slave"].action == IM.ACTION_SAME_TITLE and not plan["Shadow Slave"].selected
    assert plan["Lord of the Truth"].action == IM.ACTION_NEW and plan["Lord of the Truth"].selected

    rows = [IM.ImportRow(title="Exported One", source_url="https://novelfire.net/book/exported-one/chapter-2",
                         current_chapter="9"),
            IM.ImportRow(title="Exported One", source_url="https://novelfire.net/book/exported-one",
                         current_chapter="9"),
            IM.ImportRow(title="Exported One Again", source_url="https://novelfire.net/book/exported-one",
                         current_chapter="3")]
    plan = IM.build_plan(IM.ImportFile("x", IM.KIND_GENERIC, "csv", rows), existing)
    assert [p.action for p in plan] == [IM.ACTION_UPDATE, IM.ACTION_SKIP, IM.ACTION_SKIP]
    assert plan[1].note == "Listed twice in this file"


def test_apply_plan_inserts_once_and_moves_progress_forward_only():
    repo = NovelRepository()
    eid = repo.insert(Novel(title="Apply Existing", source_url="https://novelfire.net/book/apply-existing",
                            current_chapter="5", notes=""))
    rows = [IM.ImportRow(title="Apply New One", site_hint="novelphoenix", status="planned"),
            IM.ImportRow(title="Apply Existing", source_url="https://novelfire.net/book/apply-existing",
                         current_chapter="8", notes="from file")]
    plan = IM.build_plan(IM.ImportFile("x", IM.KIND_GENERIC, "csv", rows), repo.get_all())
    result = IM.apply_plan(repo, plan)
    assert result.snapshot is not None and result.snapshot.exists()
    new = repo.get_by_id(result.created[0]._id)
    assert new.title == "Apply New One" and new.status == "planned"
    assert new.source_name == "novelphoenix" and new.source_url == "" and IM.needs_enrich(new)
    ex = repo.get_by_id(eid)
    assert ex.current_chapter == "8" and ex.notes == "from file"


def test_slug_candidates():
    from scrapers.novelfire import slug_candidates
    assert slug_candidates("A Stay-at-home Dad\u2019s Restaurant") == [
        "a-stay-at-home-dads-restaurant", "a-stay-at-home-dad-s-restaurant"]
    assert slug_candidates("Kumo Desu ga, Nani ka?") == ["kumo-desu-ga-nani-ka"]


def test_find_series_url_verifies_title(monkeypatch):
    from scrapers import novelfire as nf
    from scrapers.base import ScraperResult
    from scrapers.novelphoenix import NovelPhoenixScraper
    pages = {
        "https://novelphoenix.com/novel/kumo-desu-ga-nani-ka":
            ScraperResult(success=True, title="Kumo Desu Ga, Nani Ka?", source_name="novelphoenix"),
        "https://novelphoenix.com/novel/mark-of-the-fool":
            ScraperResult(success=True, title="Some Other Novel", source_name="novelphoenix"),
    }
    monkeypatch.setattr(nf, "_page_missing", lambda url: url not in pages)
    monkeypatch.setattr(NovelPhoenixScraper, "scrape", lambda self, url: pages[url])
    search_html = ('<a href="/novel/mark-of-the-fool-x">Mark of the Fool</a>'
                   '<a href="/novel/elsewhere">Unrelated</a>')
    monkeypatch.setattr(nf, "fetch_html", lambda url, **kw: search_html)
    s = NovelPhoenixScraper()
    url, result = s.find_series_url("Kumo Desu ga, Nani ka?")
    assert url == "https://novelphoenix.com/novel/kumo-desu-ga-nani-ka" and result.success
    # slug page has another title; search finds the right one
    pages["https://novelphoenix.com/novel/mark-of-the-fool-x"] = ScraperResult(
        success=True, title="Mark of the Fool", source_name="novelphoenix")
    assert s.find_series_url("Mark of the Fool")[0] == "https://novelphoenix.com/novel/mark-of-the-fool-x"
    assert s.find_series_url("Not On The Site") == (None, None)


def test_enrich_and_apply_fill_in_a_linkless_entry(monkeypatch):
    from scrapers.base import ScraperResult
    from scrapers.novelphoenix import NovelPhoenixScraper
    repo = NovelRepository()
    nid = repo.insert(Novel(title="Enrich Me", source_name="novelphoenix", status="planned"))
    found = ScraperResult(success=True, title="Enrich Me", author="Someone", latest_chapter="30",
                          chapter_list=[str(i) for i in range(1, 31)], genres=["Drama"],
                          cover_url="https://img.example/c.jpg", source_name="novelphoenix", status="ongoing")
    monkeypatch.setattr(NovelPhoenixScraper, "find_series_url",
                        lambda self, title: ("https://novelphoenix.com/novel/enrich-me", found))
    monkeypatch.setattr("utils.helpers.download_image", lambda url, **kw: b"\xff\xd8\xff")
    outcome = IM.enrich(repo.get_by_id(nid))
    assert outcome.error == "" and outcome.source_url.endswith("/enrich-me")
    novel = IM.apply_enrich(repo, outcome)
    assert novel.source_url == "https://novelphoenix.com/novel/enrich-me" and novel.author == "Someone"
    assert novel.latest_chapter == "30" and novel.chapter_list == "1-30" and novel.genres == ["Drama"]
    assert novel.status == "planned"                  # your status is kept (Planned is reader-only)
    assert novel.cover_image_id and novel.scrape_error is None


def test_enrich_reports_when_no_link_is_found(monkeypatch):
    from scrapers.novelphoenix import NovelPhoenixScraper
    monkeypatch.setattr(NovelPhoenixScraper, "find_series_url", lambda self, title: (None, None))
    outcome = IM.enrich(Novel(title="Lost", source_name="novelphoenix", _id="lost"))
    assert "paste the series link" in outcome.error


# Update checker

def test_version_parsing_and_compare():
    from utils import updates as U
    assert U.parse_version("v2.4.0") == (2, 4) == U.parse_version("2.4")
    assert U.parse_version("1.0.1.2") == (1, 0, 1, 2) and U.parse_version("nightly") is None
    assert U.is_newer("v2.4.1", "2.4.0") and U.is_newer("v2.10.0", "2.9.9")
    assert not U.is_newer("v2.0.1", "2.4.0") and not U.is_newer("v2.4.0", "2.4.0")
    assert not U.is_newer("junk", "2.4.0")


def test_release_from_github_json_and_offer_rules():
    import datetime as dt
    from utils import updates as U
    rel = U.release_from_json({"tag_name": "v2.5.0", "name": "2.5.0", "html_url": "https://github.com/x/r",
                               "body": "## New\n* thing", "assets": [
                                   {"name": "LibraryOfYore_Setup.exe", "browser_download_url": "https://dl/x.exe"},
                                   {"name": "extension.zip", "browser_download_url": "https://dl/e.zip"}]})
    assert rel.installer_url == "https://dl/x.exe" and rel.page_url == "https://github.com/x/r"
    assert U.short_notes(rel.notes) == "New\n thing"
    assert U.worth_offering(rel, "2.4.0", {})
    assert not U.worth_offering(rel, "2.4.0", {"skipped_version": "2.5.0"})
    assert U.worth_offering(rel, "2.4.0", {"skipped_version": "2.5.0"}, manual=True)
    assert not U.worth_offering(rel, "2.5.0", {})
    now = dt.datetime(2026, 12, 21, 12)
    assert U.check_due({}, now) and not U.check_due({"check_for_updates": False}, now)
    assert not U.check_due({"last_update_check": "2026-12-21T01:00:00"}, now)
    assert U.check_due({"last_update_check": "2026-12-20T11:00:00"}, now)


# Main window wiring (offscreen, no network)

@pytest.fixture
def window(qapp, monkeypatch, quiet_boxes):
    from PyQt6.QtWidgets import QMessageBox
    import ui.main_window as mw
    monkeypatch.setenv("LIBRARYOFYORE_NO_STARTUP_PROMPT", "1")
    monkeypatch.setattr(api, "start", lambda: None)
    monkeypatch.setattr(mw.MainWindow, "_start_site_refresh", lambda self, manual=False: None)
    monkeypatch.setattr(mw.MainWindow, "_maybe_check_updates", lambda self: None)
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: None)
    w = mw.MainWindow(start_minimized=True)
    yield w
    w._force_quit = True
    monkeypatch.setattr(mw.QApplication, "quit", lambda: None)
    w.close()


def test_window_import_flow_adds_entries_and_queues_enrichment(window, monkeypatch):
    import ui.main_window as mw
    started = []
    monkeypatch.setattr(mw.QFileDialog, "getOpenFileName",
                        lambda *a, **k: (str(FIXTURES / "novelphoenix_library.csv"), ""))
    monkeypatch.setattr(mw.ImportPreviewDialog, "exec", lambda self: mw.ImportPreviewDialog.DialogCode.Accepted)
    monkeypatch.setattr(mw.EnrichWorker, "start", lambda self: started.append(len(self.novels)))
    before = len(window.repo.get_all())
    window._import_library()
    added = len(window.repo.get_all()) - before
    assert added >= 1 and started == [added]
    assert window._enrich_progress is not None
    window.enrich_worker.finished_all.emit(0, added)      # as if stopped straight away
    assert window._enrich_progress is None


def test_window_export_writes_chosen_format(window, tmp_path):
    import ui.main_window as mw
    window.repo.insert(Novel(title="Window Export Novel"))
    path = tmp_path / "out.json"
    worker = mw.ExportWorker(window.repo, str(path))
    got = []
    worker.finished.connect(got.append)
    worker.run()
    assert got == [str(path)] and IM.read_import_file(path).kind == IM.KIND_OURS


def test_window_update_offer_waits_for_hidden_window(window, monkeypatch):
    from utils import updates as U
    shown = []
    monkeypatch.setattr(window, "_show_update_dialog", lambda rel: shown.append(rel.tag))
    window._update_check_manual = False
    rel = U.Release(tag="v99.0.0")
    window._on_update_result(rel)
    if window.tray_available:
        assert window._pending_release is rel and shown == []
    else:
        assert shown == ["v99.0.0"]
    window._update_check_manual = True
    window._on_update_result(U.Release(tag="v1.0.0"))     # older: "up to date", no dialog
    assert "v1.0.0" not in shown


def test_window_extension_add_queues_details(window, monkeypatch):
    import ui.main_window as mw
    started = []
    monkeypatch.setattr(mw.EnrichWorker, "start", lambda self: started.append([n.title for n in self.novels]))
    nid = window.repo.insert(Novel(title="From The Extension", source_url="https://novelfire.net/book/from-ext",
                                   source_name="novelfire"))
    window._on_extension_novel_added(nid)
    assert started == [["From The Extension"]] and nid in window.novel_cards


# MangaFire exports and title search

@pytest.mark.parametrize("fmt", ["csv", "xml", "txt"])
def test_mangafire_exports_are_recognised(fmt):
    f = IM.read_import_file(FIXTURES / f"mangafire_export.{fmt}")
    assert f.kind == IM.KIND_MANGAFIRE and f.needs_site
    rows = {r.title: r for r in f.rows}
    k = rows["Kaiju No. 8"]
    assert k.status == "ongoing" and k.content_type == "manga" and k.site_hint == "mangafire"
    assert rows["Some Dropped Series"].status == "dropped" and rows["Paused Series"].status == "hiatus"
    if fmt == "csv":
        assert len(f.rows) == 4 and k.current_chapter == "12"
        assert rows["The Apothecary Diaries"].current_chapter is None      # 0 = nothing recorded
        assert rows["The Apothecary Diaries"].status == "planned"
        assert rows["Some Dropped Series"].current_chapter == "3.5"
    if fmt == "xml":
        assert len(f.rows) == 3 and k.current_chapter == "12" and k.rating == 8
    if fmt == "txt":
        assert len(f.rows) == 4 and k.current_chapter is None


def test_txt_that_is_not_an_export_is_refused(tmp_path):
    p = tmp_path / "notes.txt"
    p.write_text("just some notes\nnothing here\n", encoding="utf-8")
    with pytest.raises(IM.ImportFileError):
        IM.read_import_file(p)


def test_mangafire_search_page_is_parsed():
    from scrapers import mangafire as mf
    html = (FIXTURES / "mangafire_search.html").read_text(encoding="utf-8")
    assert mf.search_results_rendered(html) and not mf.search_results_rendered("<html>shell</html>")
    items = mf.parse_search_results(html)
    assert [i["url"] for i in items] == ["https://mangafire.to/title/yqqv0-kaijuu-8-gou",
                                         "https://mangafire.to/title/1q88x-kaijuu-8-gou-relax"]
    assert items[0]["title"] == "Kaiju No. 8" and items[0]["latest_chapter"] == "129.5"
    assert items[0]["cover_url"] == "https://static.mangafire.to/c/kaiju.jpg"


def test_mangafire_find_series_url_takes_exact_title_only():
    from scrapers import mangafire as mf
    html = (FIXTURES / "mangafire_search.html").read_text(encoding="utf-8")
    asked = []
    url, result = mf.find_series_url("Kaiju No. 8", fetch=lambda u: asked.append(u) or html)
    assert url == "https://mangafire.to/title/yqqv0-kaijuu-8-gou"
    assert asked == ["https://mangafire.to/browse?keyword=Kaiju%20No.%208&sort=relevance:desc"]
    assert result.latest_chapter == "129.5" and result.content_type == "manga" and result.success
    assert mf.find_series_url("Kaiju No. 9", fetch=lambda u: html) == (None, None)


def test_mangafire_import_enrich_uses_search_card_without_loading_series_page(monkeypatch):
    from scrapers import mangafire as mf
    html = (FIXTURES / "mangafire_search.html").read_text(encoding="utf-8")
    monkeypatch.setattr(mf, "fetch_html", lambda url, **kw: html)
    monkeypatch.setattr(mf.MangaFireScraper, "scrape", lambda self, url: pytest.fail("series page not needed"))
    monkeypatch.setattr("utils.helpers.download_image", lambda url, **kw: b"\xff\xd8\xff")
    repo = NovelRepository()
    f = IM.read_import_file(FIXTURES / "mangafire_export.csv")
    plan = IM.build_plan(f, repo.get_all())
    for p in plan:
        p.selected = p.row.title == "Kaiju No. 8"
    created = IM.apply_plan(repo, plan, "mangafire").created
    assert len(created) == 1 and created[0].source_name == "mangafire" and created[0].current_chapter == "12"
    novel = IM.apply_enrich(repo, IM.enrich(created[0]))
    assert novel.source_url == "https://mangafire.to/title/yqqv0-kaijuu-8-gou"
    assert novel.latest_chapter == "129.5" and novel.cover_image_id and novel.content_type == "manga"


# One browser per batch

def test_browser_session_reuses_one_browser(monkeypatch):
    import sys
    import types
    from scrapers import base
    launches, closed = [], []

    class _Ctx:
        def new_page(self):
            return types.SimpleNamespace(goto=lambda *a, **k: None, content=lambda: "<html>ok page</html>",
                                         wait_for_timeout=lambda ms: None)

        def close(self):
            pass

    class _Browser:
        def new_context(self, **k):
            return _Ctx()

        def close(self):
            closed.append(1)

    class _PW:
        def __enter__(self):
            return object()

        def __exit__(self, *a):
            return False

    mod = types.ModuleType("playwright.sync_api")
    mod.sync_playwright = lambda: _PW()
    monkeypatch.setitem(sys.modules, "playwright", types.ModuleType("playwright"))
    monkeypatch.setitem(sys.modules, "playwright.sync_api", mod)
    monkeypatch.setattr(base, "_launch_browser", lambda p: launches.append(1) or _Browser())
    with base.browser_session():
        for _ in range(3):
            assert "ok page" in base._browser_fetch("https://x.test/")
    assert launches == [1] and closed == [1]
    base._browser_fetch("https://x.test/")          # outside a session: its own browser
    assert launches == [1, 1] and closed == [1, 1]


def test_mangafire_import_loads_series_page_when_the_card_has_no_cover(monkeypatch):
    from scrapers import mangafire as mf
    from scrapers.base import ScraperResult
    html = (FIXTURES / "mangafire_search.html").read_text(encoding="utf-8").replace(
        '<img src="https://static.mangafire.to/c/kaiju.jpg" alt="Kaiju No. 8">', "")
    monkeypatch.setattr(mf, "fetch_html", lambda url, **kw: html)
    pages = []
    monkeypatch.setattr(mf.MangaFireScraper, "scrape", lambda self, url: pages.append(url) or ScraperResult(
        success=True, title="Kaiju No. 8", cover_url="https://static.mangafire.to/c/k.jpg",
        latest_chapter="129.5", source_name="mangafire", content_type="manga"))
    monkeypatch.setattr("utils.helpers.download_image", lambda url, **kw: b"\xff\xd8\xff")
    outcome = IM.enrich(Novel(title="Kaiju No. 8", source_name="mangafire", _id="k8"))
    assert pages == ["https://mangafire.to/title/yqqv0-kaijuu-8-gou"] and outcome.cover_bytes


# Second review fixes

def test_csv_round_trip_keeps_line_breaks_and_quotes(tmp_path):
    n = Novel(title="Multi", synopsis="Line one\nline two, with comma", notes='He said "hi"\nbye',
              source_url="https://novelfire.net/book/multi")
    path = tmp_path / "x.csv"
    exporting.export_library(_ListRepo([n]), path)
    rows = IM.read_import_file(path).rows
    assert len(rows) == 1
    assert rows[0].synopsis == "Line one\nline two, with comma" and rows[0].notes == 'He said "hi"\nbye'


def test_same_series_twice_in_one_file_is_added_once():
    rows = [IM.ImportRow(title="One Name", source_url="https://novelfire.net/book/same-series"),
            IM.ImportRow(title="Other Name", source_url="https://novelfire.net/book/same-series/chapter-3"),
            IM.ImportRow(title="No Link"), IM.ImportRow(title="no  link")]
    plan = IM.build_plan(IM.ImportFile("x", IM.KIND_GENERIC, "csv", rows), [])
    assert [p.action for p in plan] == [IM.ACTION_NEW, IM.ACTION_SKIP, IM.ACTION_NEW, IM.ACTION_SKIP]


def test_complete_own_export_entries_skip_needless_fetches():
    full = Novel(title="Done", source_url="https://novelfire.net/book/done", latest_chapter="40")
    assert not IM.needs_enrich(full, complete=True)          # nothing to fetch, no pointless wait
    assert IM.needs_enrich(full)                              # from another file: fetch details
    full.cover_url = "https://img.example/c.jpg"
    assert IM.needs_enrich(full, complete=True)               # needs its cover
    assert IM.needs_enrich(Novel(title="X", source_url="https://novelfire.net/book/x"), complete=True)


def test_own_export_keeps_the_site_of_a_linkless_entry(tmp_path):
    path = tmp_path / "x.json"
    exporting.export_library(_ListRepo([Novel(title="Unlinked", source_name="novelphoenix")]), path)
    f = IM.read_import_file(path)
    assert f.rows[0].site_hint == "novelphoenix" and f.needs_site


def test_add_endpoint_types_flame_series_as_manga_and_floors_ambiguous(api_srv):
    status, data = _req(api_srv, "POST", "/add", {"url": "https://flamecomics.xyz/series/77", "title": "Flame Manhwa"})
    assert status == 201 and data["novel"]["content_type"] == "manga"
    status, data = _req(api_srv, "POST", "/add", {"url": "https://flamecomics.xyz/novel/78", "title": "Flame Novel"})
    assert data["novel"]["content_type"] == "novel"
    status, data = _req(api_srv, "POST", "/add", {"url": "https://novelfire.net/book/amb-x/chapter-2-5",
                                                   "title": "Ambiguous X", "chapter": "2.5", "ambiguous": True})
    assert status == 201 and data["novel"]["current_chapter"] == "2"


def test_mangafire_search_waits_for_the_wanted_title(monkeypatch):
    from scrapers import mangafire as mf
    html = (FIXTURES / "mangafire_search.html").read_text(encoding="utf-8")
    seen = {}
    monkeypatch.setattr(mf, "fetch_html", lambda url, ready=None, **kw: seen.setdefault("ready", ready) and html)
    mf.find_series_url("Kaiju No. 8")
    ready = seen["ready"]
    assert ready(html)
    only_popular = '<a href="/title/aaaa1-popular-thing"><span>Popular Thing</span></a>'
    assert not ready(only_popular)        # some series link isn't enough


def test_edit_dialog_cover_change_removes_the_stored_cover(qapp, quiet_boxes):
    from ui.add_novel_dialog import AddNovelDialog
    repo = NovelRepository()
    nid = repo.insert(Novel(title="Cover Swap"))
    d = AddNovelDialog(repo, repo.get_by_id(nid))
    stored = repo.get_by_id(nid)
    stored.cover_image_id = repo.save_cover(b"\\xff\\xd8\\xffold")      # set by a background import meanwhile
    repo.update(stored)
    d._set_new_cover(b"\\xff\\xd8\\xffnew", "https://x/new.jpg")
    d._save_novel()
    from config import COVERS_DIR
    assert not (COVERS_DIR / stored.cover_image_id).exists()
    assert repo.get_by_id(nid).cover_image_id != stored.cover_image_id


# Starting a new version while another runs

def test_second_launch_reports_a_different_running_version(qapp, monkeypatch):
    import main
    from PyQt6.QtNetwork import QLocalServer
    name = "LibraryOfYore-test-instance"
    monkeypatch.setattr(main, "SINGLE_INSTANCE_NAME", name)
    QLocalServer.removeServer(name)
    server = QLocalServer()
    assert server.listen(name)
    try:
        monkeypatch.setattr(main, "running_app_version", lambda timeout=1.5: "2.3.2")
        assert main._acquire_single_instance() == (None, False, "2.3.2")
        from config import APP_VERSION
        monkeypatch.setattr(main, "running_app_version", lambda timeout=1.5: APP_VERSION)
        assert main._acquire_single_instance() == (None, False, None)    # same version: just show it
        monkeypatch.setattr(main, "running_app_version", lambda timeout=1.5: None)
        assert main._acquire_single_instance() == (None, False, None)    # can't tell: old behaviour
    finally:
        server.close()


def test_running_app_version_reads_health(api_srv, monkeypatch):
    import main
    import urllib.request
    real = urllib.request.urlopen
    monkeypatch.setattr(urllib.request, "urlopen",
                        lambda url, timeout=None: real(url.replace(":7337", f":{api_srv}"), timeout=timeout))
    from config import APP_VERSION
    assert main.running_app_version() == APP_VERSION


def test_installer_closes_a_running_copy():
    text = (Path(__file__).resolve().parent.parent / "installer.iss").read_text(encoding="utf-8")
    assert "CloseApplications=force" in text
