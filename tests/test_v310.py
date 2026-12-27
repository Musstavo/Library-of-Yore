"""New in 3.1.0: MVLEMPYR and NovelHall, and chapter links asked from the sites.

The pages here are cut down by hand to the parts the scrapers read, with the
structure seen on the live sites in December 2026."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from database.models import Novel
from scrapers import get_scraper_for_url
from scrapers import flamecomics, mvlempyr, novelhall, wuxiaworld
from utils import chapters as ch
from utils import matching, reading

MVL = "https://www.mvlempyr.io/novel/my-game-life"
MVL_PAGE = """<html><body>
<img src="https://assets.mvlempyr.app/images/asset/LogoMage.webp">
<h1>My Game Life</h1>
<div class="textwrapper hide"><div id="novel-code">6155</div></div>
<div class="mobileauthorname">Blue Sky</div>
<a class="w-inline-block"><div class="novelstatustextmedium">Ongoing</div></a>
<img class="novel-image" src="https://assets.mvlempyr.app/images/900/6155.webp">
<a class="g-t-link novelpage" href="/genre/comedy">Comedy</a>
<a class="g-t-link novelpage" href="/genre/comedy">Comedy</a>
<a class="g-t-link novelpage" href="/genre/xianxia">Xianxia</a>
<div class="synopsis w-richtext"><p>Sixteen years later.</p><p>He wakes.</p></div>
<a class="novelreadbutton" href="/chapter/6155-1">Start Reading</a></body></html>"""

HALL = "https://www.novelhall.com/Some-Novel2022-1273/"


def hall_page(labels, first_id=100, newest=(), more_pages=0):
    def rows(items, start):
        return "".join(f'<li><a href="/Some-Novel2022-1273/{start + i}.html">{t}</a></li>' for i, t in enumerate(items))
    ranges = "".join(f'<a class="catalog-range-btn" href="/Some-Novel2022-1273/chapters/{n + 2}/">x</a>'
                     for n in range(more_pages))
    return f"""<html><head><meta property="books:author" content="Shenjian">
<meta property="og:image" content="https://www.novelhall.com/upload/a.jpg"></head><body>
<div class="book-info"><h1>Some Novel</h1><a href="/Some-Novel2022-1273/1.html">Read First Chapter</a>
<div class="total booktag"><a class="red" href="/genre/game20233/">Game</a>
<span class="blue">Author\uff1aShenjian</span><span class="blue">Status\uff1aCompleted</span></div>
<div class="intro"><span class="js-open-wrap">The strong... <button>more</button></span>
<span class="js-close-wrap"><p>The strong are lonesome.</p><button>less</button></span></div></div>
<div class="book-catalog inner"><ul>{rows(newest, 9000)}</ul></div>
<div class="book-catalog inner mt20" id="morelist">{ranges}<ul>{rows(labels, first_id)}</ul></div></body></html>"""


def test_mvlempyr_novel_page(monkeypatch):
    feed = [{"acf": {"chapter_number": str(n)}} for n in (865, 866, 864)] + [{"acf": None}, {}]
    asked = {}
    monkeypatch.setattr(mvlempyr, "fetch_html", lambda url, **kw: MVL_PAGE)
    monkeypatch.setattr(mvlempyr, "fetch_json", lambda url, params, page: asked.update(params) or feed)
    r = get_scraper_for_url(MVL).scrape(MVL + "?x=1")
    assert r.success and (r.title, r.author, r.status) == ("My Game Life", "Blue Sky", "ongoing")
    assert r.cover_url.endswith("/900/6155.webp") and r.genres == ["Comedy", "Xianxia"]
    assert r.synopsis == "Sixteen years later.\nHe wakes."
    assert r.latest_chapter == "866" and len(r.chapter_list) == 866
    assert asked["tags"] == 196341532        # what the live page asks for this novel


def test_mvlempyr_without_its_feed_keeps_the_rest(monkeypatch):
    def fail(*args):
        raise OSError("down")
    monkeypatch.setattr(mvlempyr, "fetch_html", lambda url, **kw: MVL_PAGE)
    monkeypatch.setattr(mvlempyr, "fetch_json", fail)
    r = get_scraper_for_url(MVL).scrape(MVL)
    assert r.success and r.latest_chapter is None and r.chapter_list == []


def test_mvlempyr_chapter_links_explain_themselves():
    r = get_scraper_for_url(MVL).scrape("https://www.mvlempyr.io/chapter/6155-2")
    assert not r.success and "novel's page" in r.error_message


def test_mvlempyr_links(monkeypatch):
    monkeypatch.setattr(mvlempyr, "fetch_html", lambda url, **kw: MVL_PAGE)
    links = reading.look_up_links(MVL, "500")
    assert reading.find_link(MVL, "500", links) == "https://www.mvlempyr.io/chapter/6155-500"
    assert reading.chapter_from_page("https://www.mvlempyr.io/chapter/6155-500") == ("500", False)
    assert reading.chapter_from_page(MVL) == (None, False)


@pytest.mark.parametrize("label, number", [
    ("Chapter 497", "497"), ("Chapter 1: Running", "1"), ("1 Starting Over", "1"),
    ("Chapter 343 - 290: If Not", "343"), ("Ch. 12.5 Extra", "12.5"), ("12. The Door", "12"),
    ("C41", "41"), ("Chapter - 5 Episode 5. What's going on?", "5"), ("Chapters 1008 Information", "1008"),
    ("Chpater 3818 Whale", "3818"), ("Chaptet 1583 <Anima>", "1583"), ("Chapter The 408th chapter", "408"),
    ("Chapter No. 463: no", "463"), ("Chapter \u200b4040 The Eye", "4040"),
    ("Prologue", None), ("The 7 Kings", None), ("", None), ("Chapter -1 - Ranks", None),
    ("Children 5", None), ("City 9", None),
    ("Volume 2 is out", None), ("Booked 3 Chapter 4", None), ("Chapter 3017", "3017"),
])
def test_novelhall_labels(label, number):
    assert novelhall.label_number(label) == number


def test_novelhall_short_novel_gets_its_whole_list(monkeypatch):
    page = hall_page(["1 Prologue", "2 Humiliated", "Chapter 3"], newest=["Chapter 3", "2 Humiliated"])
    monkeypatch.setattr(novelhall, "fetch_html", lambda url, **kw: page)
    r = get_scraper_for_url(HALL).scrape(HALL + "102.html")
    assert r.success and (r.title, r.author, r.status) == ("Some Novel", "Shenjian", "completed")
    assert r.synopsis == "The strong are lonesome." and r.genres == ["Game"]
    assert r.chapter_list == ["1", "2", "3"] and r.raw_data["url"] == HALL


@pytest.fixture(autouse=True)
def no_kept_pages():
    novelhall._full_pages.clear()


def _long_novel(monkeypatch, last=1204):
    """A novel of three list pages. Returns (pages, asked links)."""
    pages, asked = {}, []
    for page in (1, 2, 3):
        labels = [f"C{n}" for n in range(page * 500 - 499, min(page * 500, last) + 1)]
        address = HALL if page == 1 else f"{HALL}chapters/{page}/"
        pages[address] = hall_page(labels, page * 1000, newest=[f"C{last}"], more_pages=2)

    def fetch(url, **kw):
        asked.append(url)
        if url not in pages:
            raise novelhall.FetchError("no connection")
        return pages[url]

    monkeypatch.setattr(novelhall, "fetch_html", fetch)
    return pages, asked


def test_novelhall_long_novel_gets_its_whole_list_too(monkeypatch):
    pages, asked = _long_novel(monkeypatch)
    r = get_scraper_for_url(HALL).scrape(HALL)
    assert r.latest_chapter == "1204" and len(r.chapter_list) == 1204
    assert sorted(asked) == sorted(pages)
    asked.clear()
    assert get_scraper_for_url(HALL).scrape(HALL).chapter_list == r.chapter_list
    assert asked == [HALL, HALL + "chapters/3/"]              # full pages aren't loaded again
    asked.clear()
    assert reading.look_up_links(HALL, "700")["700"] == HALL + "2199.html" and asked == []


def test_novelhall_with_a_page_missing_keeps_the_saved_list(monkeypatch):
    pages, _ = _long_novel(monkeypatch)
    del pages[HALL + "chapters/2/"]
    r = get_scraper_for_url(HALL).scrape(HALL)
    assert r.success and r.latest_chapter == "1204" and r.chapter_list == []


def test_novelhall_small_mistakes_are_fine_but_a_messy_list_is_not(monkeypatch):
    good = [f"Chapter {n}" for n in range(1, 101)]
    for labels, latest, count in (
            (good[:40] + good[45:] + ["Chapter 100 scam", "Extra: Images"], "100", 95),
            (["Chapter 2", "Chapter 1", "Chapter 2", "Chapter 504"], "504", 0),
            (good + [f"Special {n}" for n in range(20)], "100", 0),
            (["Chapter 7"] + [f"Special {n}" for n in range(9)], None, 0),
            (good + [f"Book 2, Chapter {n}" for n in range(1, 31)], ch.book_chapter("Book", 2, 30), 130)):
        monkeypatch.setattr(novelhall, "fetch_html", lambda url, page=hall_page(labels), **kw: page)
        r = get_scraper_for_url(HALL).scrape(HALL)
        assert (r.latest_chapter, len(r.chapter_list)) == (latest, count)


def test_novelhall_links_come_from_the_right_list_page(monkeypatch):
    pages = {HALL: hall_page([f"Chapter {n}" for n in range(1, 501)], 1000, more_pages=1),
             HALL + "chapters/2/": hall_page([f"Chapter {n}" for n in range(504, 1004)], 2000, more_pages=1)}
    asked = []

    def fetch(url, **kw):
        asked.append(url)
        if url not in pages:
            raise novelhall.FetchError("404")
        return pages[url]

    monkeypatch.setattr(novelhall, "fetch_html", fetch)
    assert reading.look_up_links(HALL, "700")["700"] == HALL + "2196.html"
    assert asked == [HALL + "chapters/2/"]
    asked.clear()
    novelhall._full_pages.clear()
    assert "1003" in reading.look_up_links(HALL, "1003")      # the list skips numbers
    assert asked == [HALL + "chapters/3/", HALL, HALL + "chapters/2/"]
    pages.clear()
    novelhall._full_pages.clear()
    with pytest.raises(novelhall.FetchError):
        reading.look_up_links(HALL, "700")


def test_novelhall_is_matched_by_its_id():
    novel = Novel(title="Some Novel", source_url=HALL)
    renamed = "https://www.novelhall.com/some-novel-new-name-1273/3558536.html"
    assert matching._find_by_url([novel], renamed) is novel
    assert matching._find_by_url([novel], "https://www.novelhall.com/other-12730/1.html") is None
    title = "12 The Last Guest - Some Novel - Novelhall"
    assert reading.chapter_from_page(HALL + "3558536.html", title) == ("12", False)
    assert reading.chapter_from_page(HALL, title) == (None, False)


def _next_data(props):
    return ('<script id="__NEXT_DATA__" type="application/json">'
            + json.dumps({"props": {"pageProps": props}}) + "</script>")


def test_flame_links(monkeypatch):
    page = _next_data({"chapters": [
        {"chapter": "621.00", "token": "f48067c3fe28e0a0"}, {"chapter": "16.50", "token": "0123456789abcdef"},
        {"chapter": "16.50", "token": "aaaaaaaaaaaaaaaa"}, {"chapter": "5", "token": "../x"}, None]})
    monkeypatch.setattr(flamecomics, "fetch_html", lambda url, **kw: page)
    assert reading.look_up_links("https://flamecomics.xyz/novel/8", "621") == {
        "621": "https://flamecomics.xyz/novel/8/f48067c3fe28e0a0",
        "16.5": "https://flamecomics.xyz/novel/8/0123456789abcdef"}


@pytest.mark.parametrize("page, chapter, slug", [
    ("against-the-gods", "2000", "atg-chapter-2000"),
    ("the-second-coming-of-gluttony", "3", "scog-chapter-3"),
    ("coiling-dragon", "21.044", "cd-book-21-chapter-44"),
])
def test_wuxiaworld_links_from_the_saved_pages(monkeypatch, page, chapter, slug):
    html = (Path(__file__).parent / "fixtures" / f"wuxiaworld_{page}.html").read_text(encoding="utf-8")
    monkeypatch.setattr(wuxiaworld, "fetch_html", lambda url, **kw: html)
    source = "https://www.wuxiaworld.com/novel/" + page
    assert reading.find_link(source, chapter, reading.look_up_links(source, chapter)) == f"{source}/{slug}"


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is not installed")
def test_extension_reads_both_sites():
    def run(script, pages):
        path = Path(__file__).parent / "js" / script
        return json.loads(subprocess.run(["node", str(path)], input=json.dumps(pages), capture_output=True,
                                         text=True, check=True, timeout=30, encoding="utf-8").stdout)
    chapters = run("chapter_harness.js", [
        {"host": "www.mvlempyr.io", "path": "/chapter/6155-12", "h1": "MVLEMPYR", "link": "/novel/my-game-life",
         "title": "My Game Life | Chapter: 12 | MVLEMPYR"},
        {"host": "www.mvlempyr.io", "path": "/chapter/6155-12", "h1": "MVLEMPYR", "name": "My Game Life"},
        {"host": "www.novelhall.com", "path": "/Some-Novel2022-1273/3558536.html",
         "title": "12 The Last Guest - Some Novel - Novelhall"},
        {"host": "www.novelhall.com", "path": "/genre/adult/", "title": "Adult - Novelhall"},
        {"host": "www.novelhall.com", "path": "/a-1/2.html", "title": "C41 - CEO's Secret - Novelhall"},
        {"host": "www.novelhall.com", "path": "/a-1/2.html",
         "title": "Chapter - 5 Episode 5. What's going on? (5) - Return - Novelhall"},
        {"host": "www.novelhall.com", "path": "/a-1/2.html", "title": "Chapter -1 - Ranks - Some - Novelhall"},
        {"host": "www.novelhall.com", "path": "/a-1/2.html",
         "title": "Book 3, Chapter 2.1: Arcane Palace (Part One) - Roadmap - Novelhall"},
        {"host": "www.novelhall.com", "path": "/a-1/2.html",
         "title": "Chapter Volume 4: family care (223) - CEO Hubby - Novelhall"}])
    first, no_link, hall, other, short, dash, minus, book, volume = chapters
    assert ch.display(book["chapter"]) == "Book 3 Ch. 2.1" and ch.display(volume["chapter"]) == "Volume 4 Ch. 223"
    assert (short["chapter"], dash["chapter"], minus) == ("41", "5", None)
    assert (first["chapter"], first["url"], first["novelTitle"]) == ("12", MVL, "My Game Life")
    assert no_link["novelTitle"] == "My Game Life" and no_link["chapter"] == "12" and "url" not in no_link
    assert (hall["chapter"], hall["sourceUrl"], hall["novelTitle"]) == ("12", HALL, "Some Novel")
    assert other is None
    series = run("series_harness.js", [
        {"host": "www.mvlempyr.io", "path": "/novel/my-game-life", "h1": "My Game Life"},
        {"host": "www.novelhall.com", "path": "/Some-Novel2022-1273/", "h1": "Some Novel"},
        {"host": "www.novelhall.com", "path": "/genre/adult/", "h1": "Adult"}])
    assert [s and s["sourceUrl"] for s in series] == [MVL, HALL, None]


def test_every_list_of_sites_has_the_new_ones():
    root = Path(__file__).resolve().parent.parent
    extension = root / "Library of Yore Browser Extension"
    for name in ("mvlempyr.io", "novelhall.com"):
        for file in ("manifest.json", "background.js", "content.js", "popup.html"):
            assert name in (extension / file).read_text(encoding="utf-8"), (name, file)
    build = (root / "build.py").read_text(encoding="utf-8")
    assert "scrapers.mvlempyr" in build and "scrapers.novelhall" in build


# From the extension to the library, through the app's own server

@pytest.mark.parametrize("chapter_page, novel_page, title, chapter", [
    ("https://www.mvlempyr.io/novel/served-game-life", "https://www.mvlempyr.io/novel/served-game-life",
     "Served Game Life", "12"),
    ("https://www.novelhall.com/Served-Master2022-990001/4256789.html",
     "https://www.novelhall.com/Served-Master2022-990001/", "Served Master", "700"),
])
def test_new_sites_through_the_local_server(monkeypatch, chapter_page, novel_page, title, chapter):
    import threading
    import urllib.error
    import urllib.parse
    import urllib.request
    from http.server import ThreadingHTTPServer

    import api_server

    # Windows that other tests made are gone by now
    monkeypatch.setattr(api_server, "_added_callback", None)
    monkeypatch.setattr(api_server, "_progress_callback", None)

    server = ThreadingHTTPServer(("127.0.0.1", 0), api_server.Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"

    def ask(path, body=None):
        request = urllib.request.Request(base + path, data=json.dumps(body).encode() if body else None,
                                         headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=5) as answer:
                return answer.status, json.loads(answer.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    try:
        page = {"url": chapter_page, "title": title, "chapter": chapter, "content_type": "novel"}
        status, answer = ask("/add", page)
        assert status == 201 and answer["novel"]["source_url"] == novel_page
        assert ask("/add", page)[0] == 409           # not twice
        found = ask("/find?" + urllib.parse.urlencode({"url": chapter_page, "title": "Other"}))[1]
        assert found["match"] == "url"
        later = str(int(chapter) + 1)
        saved = ask("/progress", {"novel_id": found["novel"]["id"], "chapter": later})[1]
        assert saved["current"] == later
    finally:
        server.shutdown()
        server.server_close()


# Novels that start again at chapter 1 in each book

BOOKS = [f"Chapter {n}" for n in range(1, 231)] + [f"Book 3, Chapter {n}: x" for n in range(1, 381)] \
    + [f"Book 4, Chapter {n}: x" for n in range(1, 352)]


@pytest.mark.parametrize("label, shown", [
    ("Book 3, Chapter 17: Restraint", "Book 3 Ch. 17"),
    ("Book 3, Chapter 2.1: Arcane Palace (Part One)", "Book 3 Ch. 2.1"),
    ("Chapter Volume 4 family care (83) - CEO Hubby", "Volume 4 Ch. 83"),
    ("Chapter Volume 4: family care (223)", "Volume 4 Ch. 223"),
    ("Volume 12 Chapter 5", "Volume 12 Ch. 5"), ("Book 3, Chapter 1200", "Book 3 Ch. 1200"),
])
def test_book_chapters_are_shown_like_on_the_site(label, shown):
    chapter = novelhall.label_number(label)
    assert ch.display(chapter) == ch.named(chapter) == shown
    assert ch.parse_chapter(chapter) == ch.parse_chapter(shown) == chapter    # saved, exported and imported


def test_an_ordinary_chapter_is_never_taken_for_a_book():
    assert ch.display("3017") == "3017" and ch.named("3017") == "chapter 3017" and ch.split_book("3017") is None
    for junk in ("1e9", "1000001", "1000000000", "3000000000", "Vol. 3 Ch. 17", "Book 3"):
        assert ch.parse_chapter(junk) is None, junk


@pytest.mark.parametrize("typed, shown", [
    ("b3 17", "Book 3 Ch. 17"), ("book 3 chapter 17", "Book 3 Ch. 17"), ("Book 3, Ch 2.1", "Book 3 Ch. 2.1"),
    ("vol. 4 ch. 83", "Volume 4 Ch. 83"), ("V4 83", "Volume 4 Ch. 83"), ("12", "12"),
    ("book 3", None), ("b317", None), ("abc", None),
])
def test_typing_a_book_chapter(typed, shown):
    assert ch.display(ch.parse_typed(typed), empty=None) == shown


@pytest.fixture
def book_novel(monkeypatch):
    pages = {HALL: hall_page(BOOKS[:500], 1000, more_pages=1), HALL + "chapters/2/": hall_page(BOOKS[500:], 1500)}

    def fetch(url, **kw):
        if url not in pages:
            raise novelhall.FetchError("404")
        return pages[url]

    monkeypatch.setattr(novelhall, "fetch_html", fetch)
    r = get_scraper_for_url(HALL).scrape(HALL)
    novelhall._full_pages.clear()
    return Novel(title="Roadmap", source_url=HALL, latest_chapter=r.latest_chapter,
                 chapter_list=ch.encode_ranges(r.chapter_list))


def test_progress_through_the_books(book_novel):
    def at(chapter):
        book_novel.current_chapter = ch.parse_chapter(chapter)
        p = book_novel.progress
        return ch.display(p.next_chapter), p.behind, p.total

    assert ch.display(book_novel.latest_chapter) == "Book 4 Ch. 351"
    assert at("230") == ("Book 3 Ch. 1", 731, 961)
    assert at("Book 3 Ch. 380") == ("Book 4 Ch. 1", 351, 961)
    assert at("Book 4 Ch. 351")[1] == 0 and book_novel.is_up_to_date
    # The extension can be ahead of the saved list, and a list can be missing
    assert at("Book 5 Ch. 3") == ("Book 5 Ch. 4", 0, 961)
    book_novel.chapter_list = ""
    assert at("Book 3 Ch. 17") == ("Book 3 Ch. 18", None, None)
    assert at("Book 4 Ch. 351")[1] == 0


def test_the_number_box_with_books(book_novel):
    def check(typed, current=None):
        chapter, problem = reading.check_chapter(typed, book_novel.chapter_list, book_novel.latest_chapter, current)
        return ch.display(chapter, empty="") or problem

    in_book_3 = ch.parse_chapter("Book 3 Ch. 5")
    assert check("b3 17") == check("Book 3, Chapter 17") == check("vol 3 ch 17") == "Book 3 Ch. 17"
    assert check("17", in_book_3) == "17"                        # the novel has a chapter 17 before the books
    assert check("300", in_book_3) == "Book 3 Ch. 300"
    assert check("300") == "The site has no chapter 300."
    assert check("b9 1") == "There's no Book 9 Ch. 1. This novel has chapters 1 to Book 4 Ch. 351."


@pytest.mark.parametrize("shown", ["12", "Book 3 Ch. 17", "Book 4 Ch. 351"])
def test_links_of_book_chapters_are_found(book_novel, shown):
    chapter = ch.parse_chapter(shown)
    labels = [ch.display(novelhall.label_number(label)) for label in BOOKS]
    assert reading.look_up_links(HALL, chapter)[chapter] == f"{HALL}{1000 + labels.index(shown)}.html"


def test_links_are_found_where_the_list_skips_many_numbers(monkeypatch):
    page = hall_page([f"Chapter {n}" for n in (*range(1, 300), *range(2900, 2975))])

    def fetch(url, **kw):
        if url != HALL:
            raise novelhall.FetchError("404")
        return page

    monkeypatch.setattr(novelhall, "fetch_html", fetch)
    assert "2974" in reading.look_up_links(HALL, "2974")


def test_exports_show_books_and_can_be_imported(book_novel, tmp_path):
    from utils import exporting, importing
    book_novel.current_chapter = ch.parse_chapter("Book 3 Ch. 17")
    for name, export in (("a.csv", exporting.export_csv), ("a.json", exporting.export_json),
                         ("a.xml", exporting.export_xml)):
        export([book_novel], tmp_path / name)
        assert "Book 3 Ch. 17" in (tmp_path / name).read_text(encoding="utf-8")
        row = importing.read_import_file(tmp_path / name).rows[0]
        assert (row.current_chapter, row.latest_chapter, row.chapter_list) == (
            book_novel.current_chapter, book_novel.latest_chapter, book_novel.chapter_list)


def test_popup_shows_books():
    chapter = ch.parse_chapter("Book 3 Ch. 2.1")
    novel = {"id": "x", "title": "Roadmap", "current_chapter": "230", "percent_complete": 24}
    source = (Path(__file__).resolve().parent.parent / "Library of Yore Browser Extension" / "popup.js").read_text(
        encoding="utf-8")
    code = source[source.index("function chapterText"):]
    code = code[:code.index("\n}\n") + 3]
    values = [chapter, ch.parse_chapter("Volume 12 Ch. 1200"), novel["current_chapter"], "3017", "2.5"]
    out = subprocess.run(["node", "-e", code + f"console.log(JSON.stringify({json.dumps(values)}.map(chapterText)))"],
                         capture_output=True, text=True, check=True, timeout=30, encoding="utf-8").stdout
    assert json.loads(out) == ["Book 3 Ch. 2.1", "Volume 12 Ch. 1200", "Ch 230", "Ch 3017", "Ch 2.5"]


def test_the_edit_window_shows_and_reads_books(monkeypatch):
    from PyQt6.QtWidgets import QApplication, QMessageBox
    from database.models import NovelRepository
    from ui.add_novel_dialog import AddNovelDialog
    app = QApplication.instance() or QApplication([])
    warned = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: warned.append(a[2]))
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: None)
    repo = NovelRepository()
    nid = repo.insert(Novel(title="Edit books", current_chapter=ch.parse_chapter("Volume 12 Ch. 345"),
                            latest_chapter=ch.parse_chapter("Volume 13 Ch. 1")))
    dialog = AddNovelDialog(repo, repo.get_by_id(nid))
    box = dialog.current_chapter_input
    assert box.text() == "Volume 12 Ch. 345" and box.hasAcceptableInput()
    box.setText("Volume 12")                          # half typed: not saved as "not started"
    dialog._save_novel()
    assert "Volume 12" in warned[0]
    assert ch.display(repo.get_by_id(nid).current_chapter) == "Volume 12 Ch. 345"
    box.setText("vol 12 ch 346")
    dialog._save_novel()
    assert ch.display(repo.get_by_id(nid).current_chapter) == "Volume 12 Ch. 346" and len(warned) == 1
    dialog.deleteLater()
    app.processEvents()


# Names: MVLEMPYR's logo is the first heading on its chapter pages

def test_an_entry_named_after_its_site_is_repaired():
    from database.models import apply_scrape_result
    from scrapers.base import ScraperResult
    wrong = Novel(title="MVLEMPYR", source_url=MVL)
    fresh = ScraperResult(source_name="mvlempyr", success=True, title="My Game Life")
    assert apply_scrape_result(wrong, fresh) and wrong.title == "My Game Life"
    renamed = Novel(title="My own name", source_url=MVL)
    apply_scrape_result(renamed, fresh)
    assert renamed.title == "My own name"
    assert not matching.is_site_name("MVLEMPYR", "") and not matching.is_site_name("Novel Hall Tales", HALL)


def test_a_sites_name_never_matches_a_novel():
    wrong = Novel(title="MVLEMPYR", source_url=MVL)
    assert matching._find_by_title([wrong], "MVLEMPYR", "mvlempyr.io") is None
    assert matching._find_by_url([wrong], MVL) is wrong       # its link still does


def test_auto_sync_on_a_mvlempyr_chapter():
    js = Path(__file__).parent / "js"

    def run(script, data):
        return json.loads(subprocess.run(["node", str(js / script)], input=json.dumps(data), capture_output=True,
                                         text=True, check=True, timeout=30, encoding="utf-8").stdout)
    info = run("chapter_harness.js", [{
        "host": "www.mvlempyr.io", "path": "/chapter/6155-4", "h1": "MVLEMPYR", "link": "/novel/my-game-life",
        "title": "My Game Life | Chapter: 4 | MVLEMPYR"}])[0]
    out = run("background_harness.js", {
        "library": [{"id": "a", "title": "My Game Life", "source_url": MVL, "current_chapter": "3"}],
        "messages": [{"msg": {"type": "SAVE_SETTINGS", "settings": {"autoSync": True}}},
                     {"tab": 1, "msg": {"type": "CHAPTER_DETECTED", "payload": info}}]})
    assert out["posts"] == [{"novel_id": "a", "chapter": "4", "ambiguous": False}]
