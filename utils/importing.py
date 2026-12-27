"""Importing a library from CSV, JSON or XML (since 2.4.0).

These kinds of file are understood, recognised by their structure rather
than by their name:

  library-of-yore  this app's own export (utils/exporting.py): every field.
  novelphoenix     the library export of NovelPhoenix (and, as far as is
                   known, other sites on the same template such as Novelfire):
                   id, title, status, favorite, notes. It has no link, so the
                   series link is looked up by title after importing (see
                   scrapers.novelfire.NovelfireScraper.find_series_url).
                   "favorite" is not imported.
  mangafire        MangaFire's library export: CSV (title, chapter, folder and
                   MyAnimeList/AniList/MangaUpdates links), TXT ("### Reading"
                   sections of "# Title" lines) or XML in MyAnimeList's import
                   format (<myanimelist><manga>...). No MangaFire links, so
                   each series is looked up by title on MangaFire afterwards
                   (scrapers.mangafire.find_series_url). A MyAnimeList export
                   from MyAnimeList itself is read the same way.
  generic          any other file with a title column/field; common column
                   names (url, link, author, chapter, status, notes, ...) are
                   recognised.

Nothing here touches the network or Qt: reading a file and building the plan
are instant, and the slow part (finding links, fetching details and covers)
runs afterwards in the background (ui/import_dialog.py, enrich()).
"""
import datetime
import json
import re
import shutil
import unicodedata
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

from utils import chapters as ch
from utils import matching

MAX_FILE_BYTES = 20 * 1024 * 1024
IMPORT_FORMATS = ("csv", "json", "xml", "txt")

KIND_OURS = "library-of-yore"
KIND_NOVELPHOENIX = "novelphoenix"
KIND_MANGAFIRE = "mangafire"
KIND_GENERIC = "generic"

# Sites whose exports carry titles but no links, and where the link can be
# found from the title. Shown as choices in the import preview.
LINKLESS_SITES = {
    "novelphoenix": "NovelPhoenix",
    "novelfire": "Novelfire",
    "mangafire": "MangaFire",
}

_NP_FIELDS = {"id", "title", "status", "favorite", "notes"}


class ImportFileError(Exception):
    """The file can't be read as a library."""


@dataclass
class ImportRow:
    title: str
    source_url: str = ""
    site_hint: str = ""                 # site to find the link on (link-less exports)
    external_id: str = ""               # the site's own id, if the file has one
    status: Optional[str] = None        # one of config.STATUSES, or None = decide later
    status_text: str = ""               # the status as the file wrote it
    author: str = ""
    content_type: str = ""              # "novel" / "manga" / "" = unknown
    site_status: str = ""
    cover_url: str = ""
    current_chapter: Optional[str] = None
    latest_chapter: Optional[str] = None
    chapter_list: str = ""
    locked_list: str = ""
    rating: int = 0
    genres: List[str] = field(default_factory=list)
    synopsis: str = ""
    notes: str = ""
    date_added: Optional[datetime.datetime] = None
    last_read: Optional[datetime.datetime] = None
    read_count: int = 0
    line: int = 0                       # position in the file, for messages


@dataclass
class ImportFile:
    path: str
    kind: str
    fmt: str
    rows: List[ImportRow]
    skipped: List[str] = field(default_factory=list)

    @property
    def needs_site(self) -> bool:
        """True if some rows have no link and must be looked up on a site."""
        return any(r.site_hint and not r.source_url for r in self.rows)


# Reading

def _decode(data: bytes) -> str:
    """UTF-8 (with or without a byte-order mark), else Windows-1252, which is
    what Excel writes when a CSV is saved without choosing UTF-8."""
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")


def _key(name) -> str:
    return re.sub(r"[^a-z0-9]", "", str(name or "").lower())


# Column/field names recognised in generic files, by normalized name.
_ALIASES = {
    "title": ("title", "name", "novel", "noveltitle", "novelname", "series", "seriestitle", "book", "booktitle",
              "mangatitle"),
    "source_url": ("sourceurl", "url", "link", "novelurl", "seriesurl", "source", "href"),
    "author": ("author", "authors", "writer"),
    "status": ("status", "readingstatus", "mystatus", "list", "shelf", "folder"),
    "site_status": ("sitestatus", "publicationstatus"),
    "content_type": ("contenttype", "type"),
    "current_chapter": ("currentchapter", "chapter", "progress", "lastreadchapter", "lastchapterread",
                        "chaptersread", "read", "myreadchapters"),
    "latest_chapter": ("latestchapter", "totalchapters", "chapters", "lastchapter"),
    "chapter_list": ("chapterlist",),
    "locked_list": ("lockedlist",),
    "cover_url": ("coverurl", "cover", "image", "coverimage"),
    "rating": ("rating", "score", "myscore"),
    "genres": ("genres", "genre", "tags"),
    "synopsis": ("synopsis", "description", "summary"),
    "notes": ("notes", "note", "comment", "comments"),
    "date_added": ("dateadded", "added", "addedat", "createdat"),
    "last_read": ("lastread", "lastreadat", "updatedat"),
    "read_count": ("readcount",),
    "external_id": ("id",),
    "source_name": ("sourcename", "site"),
}


def _pick(record: dict, name: str):
    """A field from a record by any of its recognised names."""
    by_key = {_key(k): v for k, v in record.items()}
    for alias in _ALIASES[name]:
        if alias in by_key and by_key[alias] not in (None, ""):
            return by_key[alias]
    return None


_STATUS_WORDS = {
    "ongoing": "ongoing", "reading": "ongoing", "currentlyreading": "ongoing", "inprogress": "ongoing",
    "watching": "ongoing", "current": "ongoing",
    "planned": "planned", "plantoread": "planned", "plan": "planned", "wanttoread": "planned",
    "toread": "planned", "planning": "planned", "readlater": "planned",
    "completed": "completed", "complete": "completed", "finished": "completed",
    "hiatus": "hiatus", "onhold": "hiatus", "paused": "hiatus",
    "dropped": "dropped", "abandoned": "dropped",
}


def map_status(text) -> Optional[str]:
    """A status as written in a file, mapped to this app's statuses. None
    when it says nothing usable ("Unknown", empty): the entry then starts as
    Ongoing and the first refresh fills in what the site says."""
    return _STATUS_WORDS.get(_key(text)) if text else None


def _text(value) -> str:
    return "" if value is None else str(value).strip()


def _int(value, lo: int, hi: int) -> int:
    try:
        n = int(float(str(value).strip()))
    except (TypeError, ValueError):
        return 0
    return max(lo, min(hi, n))


def _date(value) -> Optional[datetime.datetime]:
    text = _text(value)
    if not text:
        return None
    try:
        dt = datetime.datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is not None:      # the app stores naive UTC times
        dt = dt.astimezone(datetime.timezone.utc).replace(tzinfo=None)
    return dt


def _genres(value) -> List[str]:
    if isinstance(value, list):
        items = value
    else:
        items = re.split(r"[;,]", _text(value))
    return [g.strip() for g in (str(i) for i in items) if g.strip()]


def _content_type(value) -> str:
    v = _key(value)
    if v in ("manga", "manhwa", "manhua", "comic", "webtoon"):
        return "manga"
    if v in ("novel", "webnovel", "lightnovel", "book"):
        return "novel"
    return ""


def _row_from_record(record: dict, kind: str, line: int) -> Optional[ImportRow]:
    title = " ".join(_text(_pick(record, "title")).split())
    if not title:
        return None
    status_text = _text(_pick(record, "status"))
    row = ImportRow(
        title=title,
        source_url=_text(_pick(record, "source_url")),
        external_id=_text(_pick(record, "external_id")),
        status=map_status(status_text),
        status_text=status_text,
        author=_text(_pick(record, "author")),
        content_type=_content_type(_pick(record, "content_type")),
        site_status=map_status(_pick(record, "site_status")) or "",
        cover_url=_text(_pick(record, "cover_url")),
        current_chapter=ch.parse_chapter(_pick(record, "current_chapter")),
        latest_chapter=ch.parse_chapter(_pick(record, "latest_chapter")),
        chapter_list=_text(_pick(record, "chapter_list")),
        locked_list=_text(_pick(record, "locked_list")),
        rating=_int(_pick(record, "rating"), 0, 10),
        genres=_genres(_pick(record, "genres"))[:20],
        synopsis=_text(_pick(record, "synopsis")),
        notes=_text(_pick(record, "notes")),
        date_added=_date(_pick(record, "date_added")),
        last_read=_date(_pick(record, "last_read")),
        read_count=_int(_pick(record, "read_count"), 0, 1_000_000),
        line=line,
    )
    if row.source_url and not re.match(r"^https?://", row.source_url, re.IGNORECASE):
        row.source_url = ""            # a relative path or an id is not a link
    # Our own lists are range strings; check they decode before trusting them
    if row.chapter_list and not ch.decode_ranges(row.chapter_list):
        row.chapter_list = ""
    if row.locked_list and not ch.decode_ranges(row.locked_list):
        row.locked_list = ""
    if kind == KIND_OURS and not row.source_url:
        # A link-less entry exported by this app (an import whose link wasn't
        # found yet) keeps the site its link should be looked up on
        site = _text(_pick(record, "source_name"))
        if site in LINKLESS_SITES:
            row.site_hint = site
    if kind == KIND_NOVELPHOENIX:
        row.site_hint = "novelphoenix"
    elif kind == KIND_MANGAFIRE:
        row.site_hint = "mangafire"
        row.content_type = row.content_type or "manga"
        # These exports write 0 for "no chapter recorded", not "read chapter 0"
        if row.current_chapter == "0":
            row.current_chapter = None
    return row


def _rows(records, kind: str, skipped: List[str]) -> List[ImportRow]:
    rows = []
    for i, record in enumerate(records, start=1):
        if not isinstance(record, dict):
            skipped.append(f"Entry {i}: not a record")
            continue
        row = _row_from_record(record, kind, i)
        if row is None:
            skipped.append(f"Entry {i}: no title")
        else:
            rows.append(row)
    return rows


def _looks_novelphoenix(field_names) -> bool:
    names = {_key(n) for n in field_names}
    return {"id", "title", "status"} <= names and names <= _NP_FIELDS


def _read_json(text: str):
    try:
        data = json.loads(text)
    except ValueError as e:
        raise ImportFileError(f"Not valid JSON: {e}")
    if isinstance(data, dict):
        if data.get("format") == KIND_OURS and isinstance(data.get("library"), list):
            return KIND_OURS, data["library"]
        records = next((data[k] for k in ("library", "novels", "items", "books", "list")
                        if isinstance(data.get(k), list)), None)
        if records is None:
            raise ImportFileError("No list of novels found in this JSON file.")
    elif isinstance(data, list):
        records = data
    else:
        raise ImportFileError("No list of novels found in this JSON file.")
    names = set().union(*(r.keys() for r in records if isinstance(r, dict))) if records else set()
    return (KIND_NOVELPHOENIX if records and _looks_novelphoenix(names) else KIND_GENERIC), records


def _read_csv(text: str):
    import csv
    import io
    first_line = text.split("\n", 1)[0]
    # Only the delimiter is guessed (Excel writes ";" in some regions). The
    # quoting rules stay standard: guessed from a header line without quotes,
    # they came out wrong and broke quoted fields.
    try:
        delimiter = csv.Sniffer().sniff(first_line or ",", delimiters=",;\t").delimiter
    except csv.Error:
        delimiter = ","
    # Read from a stream, not split lines: a quoted field (a synopsis, a note)
    # can hold line breaks, which splitting on lines tore into broken rows.
    reader = csv.DictReader(io.StringIO(text, newline=""), delimiter=delimiter)
    names = reader.fieldnames or []
    if not any(_key(n) in _ALIASES["title"] for n in names):
        raise ImportFileError("This CSV file has no title column (looked for: title, name, novel, series).")
    records = [dict(r) for r in reader]
    keys = {_key(n) for n in names}
    if {"sourceurl", "contenttype", "currentchapter"} <= keys:
        kind = KIND_OURS
    elif {"title", "folder"} <= keys and keys & {"urlmal", "urlal", "urlmu"}:
        kind = KIND_MANGAFIRE
    elif _looks_novelphoenix(names):
        kind = KIND_NOVELPHOENIX
    else:
        kind = KIND_GENERIC
    return kind, records


def _xml_record(el) -> dict:
    record = {}
    for child in el:
        if _key(child.tag) == "genres" and len(child):
            record["genres"] = [_text(g.text) for g in child]
        else:
            record[child.tag] = (child.text or "").strip()
    for k, v in el.attrib.items():        # <novel title="..." url="..."/>
        record.setdefault(k, v)
    return record


def _read_xml(text: str):
    if re.search(r"<!\s*(DOCTYPE|ENTITY)", text, re.IGNORECASE):
        # Entity tricks (billion laughs, external files) are never needed by a
        # library export, so a file that declares any is refused outright.
        raise ImportFileError("XML files with a DOCTYPE or entity declarations aren't accepted.")
    try:
        root = ET.fromstring(text)
    except ET.ParseError as e:
        raise ImportFileError(f"Not valid XML: {e}")
    if root.tag == "myanimelist":
        # MyAnimeList's list format (what MangaFire's XML export uses). Only
        # <manga> entries; an anime list has nothing to import here.
        records = [_xml_record(el) for el in root.findall("manga")]
        if not records:
            raise ImportFileError("This MyAnimeList-style file has no manga in it.")
        return KIND_MANGAFIRE, records
    items = list(root)
    if not items:
        raise ImportFileError("No novels found in this XML file.")
    records = [_xml_record(el) for el in items]
    if root.get("format") == KIND_OURS:
        return KIND_OURS, records
    names = set().union(*(r.keys() for r in records))
    if _looks_novelphoenix(names):
        return KIND_NOVELPHOENIX, records
    return KIND_GENERIC, records


def _read_txt(text: str):
    """MangaFire's text export: "### Folder" headings, "# Title" lines, then
    one link per line (MyAnimeList/AniList/MangaUpdates, ignored)."""
    records, folder = [], ""
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("### "):
            folder = line[4:].strip()
        elif line.startswith("# "):
            records.append({"title": line[2:].strip(), "status": folder})
    if not records or not any(r["status"] for r in records):
        raise ImportFileError("This text file isn't a library export (expected \"### Reading\" sections "
                              "with \"# Title\" lines).")
    return KIND_MANGAFIRE, records


def read_import_file(path) -> ImportFile:
    """Read a library file. Raises ImportFileError if it can't be used."""
    path = Path(path)
    fmt = path.suffix.lower().lstrip(".")
    if fmt not in IMPORT_FORMATS:
        raise ImportFileError("Choose a .csv, .json, .xml or .txt file.")
    try:
        size = path.stat().st_size
        if size > MAX_FILE_BYTES:
            raise ImportFileError("This file is too large to be a library export (over 20 MB).")
        text = _decode(path.read_bytes())
    except OSError as e:
        raise ImportFileError(f"Couldn't open the file: {e}")
    reader = {"csv": _read_csv, "json": _read_json, "xml": _read_xml, "txt": _read_txt}[fmt]
    kind, records = reader(text)
    skipped: List[str] = []
    rows = _rows(records, kind, skipped)
    if kind == KIND_NOVELPHOENIX and "novelfire" in path.name.lower():
        for r in rows:              # same export format; the file name says which site
            r.site_hint = "novelfire"
    if not rows:
        raise ImportFileError("No novels with a title were found in this file.")
    return ImportFile(str(path), kind, fmt, rows, skipped)


# Planning: what happens to each row

ACTION_NEW = "new"                # added as a new entry
ACTION_SAME_TITLE = "same_title"  # same title already in the library (maybe another site)
ACTION_UPDATE = "update"          # same series already there; file has further progress
ACTION_SKIP = "skip"              # same series already there, nothing newer; or listed twice


@dataclass
class PlanItem:
    row: ImportRow
    action: str
    existing: object = None
    note: str = ""
    selected: bool = True


def build_plan(import_file: ImportFile, novels) -> List[PlanItem]:
    """Decide what importing each row would do, without changing anything.
    New entries are selected; title-only matches are not (usually the same
    novel saved from another site); exact duplicates are skipped unless the
    file has further progress, which is then offered as an update."""
    plan: List[PlanItem] = []
    seen = set()
    for row in import_file.rows:
        url = matching.canonical_url(row.source_url)
        # The same series twice in one file: same link, or (without links) same title
        file_key = ("url", url) if url else ("title", matching._normalize_title(row.title))
        if file_key in seen:
            plan.append(PlanItem(row, ACTION_SKIP, None, "Listed twice in this file", False))
            continue
        seen.add(file_key)

        dup = matching.find_duplicate(novels, url, row.title, row.content_type)
        if dup is None:
            plan.append(PlanItem(row, ACTION_NEW, None, "New", True))
        elif dup.kind == "link":
            existing = dup.novel
            if ch.is_newer(row.current_chapter, existing.current_chapter):
                before = ch.display(existing.current_chapter, empty="not started")
                plan.append(PlanItem(row, ACTION_UPDATE, existing,
                                     f"Already in library; progress {before} \u2192 {ch.display(row.current_chapter)}", True))
            else:
                plan.append(PlanItem(row, ACTION_SKIP, existing, "Already in library", False))
        else:
            site = existing_site(dup.novel)
            plan.append(PlanItem(row, ACTION_SAME_TITLE, dup.novel,
                                 f"Same title already in library ({site})", False))
    return plan


def existing_site(novel) -> str:
    from urllib.parse import urlparse
    if novel.source_url:
        return (urlparse(novel.source_url).hostname or "").removeprefix("www.") or novel.source_name
    return "no link"


# Applying the plan

def snapshot_library() -> Optional[Path]:
    """Copy library.json aside before an import, so it can be undone by hand."""
    from config import LIBRARY_FILE, BACKUPS_DIR
    if not LIBRARY_FILE.exists():
        return None
    BACKUPS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    target = BACKUPS_DIR / f"library-before-import-{stamp}.json"
    shutil.copyfile(LIBRARY_FILE, target)
    return target


def novel_from_row(row: ImportRow, site_hint: str = ""):
    """A new Novel for an imported row. The link is the series page when the
    row has a supported link; a link-less row from a known site keeps that
    site in source_name so its link can be looked up afterwards."""
    from database.models import Novel
    from scrapers import get_scraper_for_url

    url = row.source_url.strip()
    scraper = get_scraper_for_url(url) if url else None
    source_url = scraper.canonical_page_url(url) if scraper else url
    if scraper:
        source_name = scraper.SOURCE_NAME
    elif not url and (site_hint or row.site_hint):
        source_name = site_hint or row.site_hint
    else:
        source_name = "manual"
    content_type = row.content_type or ("manga" if source_name == "mangafire" else "novel")
    novel = Novel(
        title=row.title, author=row.author, source_name=source_name, source_url=source_url,
        cover_url=row.cover_url, current_chapter=row.current_chapter,
        latest_chapter=row.latest_chapter, chapter_list=row.chapter_list,
        locked_list=row.locked_list, content_type=content_type,
        status=row.status or "ongoing", site_status=row.site_status,
        rating=row.rating, genres=list(row.genres), synopsis=row.synopsis, notes=row.notes,
        last_read=row.last_read, read_count=row.read_count,
    )
    if row.date_added:
        novel.date_added = row.date_added
    return novel


@dataclass
class ApplyResult:
    created: list
    updated: list
    snapshot: Optional[Path]


def apply_plan(repo, plan: List[PlanItem], site_hint: str = "") -> ApplyResult:
    """Carry out the selected plan items: add new entries (one file write for
    all of them) and move progress forward on updates. Progress never moves
    backwards, and your own status, notes and rating on existing entries are
    left alone (empty notes are filled in)."""
    import datetime as _dt
    snapshot = snapshot_library()
    created = []
    for item in plan:
        if item.selected and item.action in (ACTION_NEW, ACTION_SAME_TITLE):
            created.append(novel_from_row(item.row, site_hint))
    if created:
        repo.insert_many(created)

    updated = []
    for item in plan:
        if not (item.selected and item.action == ACTION_UPDATE and item.existing is not None):
            continue
        novel = repo.get_by_id(item.existing._id)
        if novel is None or not ch.is_newer(item.row.current_chapter, novel.current_chapter):
            continue
        novel.current_chapter = item.row.current_chapter
        novel.last_read = item.row.last_read or _dt.datetime.utcnow()
        if not novel.notes and item.row.notes:
            novel.notes = item.row.notes
        updated.append(novel)
    if updated:
        repo.update_many(updated)
    return ApplyResult(created, updated, snapshot)


# After importing: find links, fetch details and covers (runs in a worker)

@dataclass
class EnrichResult:
    novel_id: str
    title: str
    source_url: str = ""
    source_name: str = ""
    scrape_result: object = None
    cover_bytes: Optional[bytes] = None
    cover_url: str = ""
    error: str = ""            # "" = fine; otherwise why nothing (or not everything) was found


def needs_enrich(novel, complete: bool = False) -> bool:
    """True if an imported entry still needs work from the network.
    `complete` marks entries from this app's own export, which already carry
    their details: those only need a cover, or a fetch if the latest chapter
    is missing."""
    from scrapers import get_scraper_for_url
    supported = bool(novel.source_url and get_scraper_for_url(novel.source_url))
    if not novel.source_url and novel.source_name in LINKLESS_SITES:
        return True
    if complete:
        return bool(novel.cover_url and not novel.cover_image_id) or (supported and not novel.latest_chapter)
    return supported or bool(novel.cover_url and not novel.cover_image_id)


def enrich(novel, full_scrape: bool = True) -> EnrichResult:
    """Find the link (link-less entries), then fetch the site's details and the
    cover. `full_scrape=False` only downloads the cover (entries from this
    app's own export already have everything else)."""
    from scrapers import get_scraper_for_url
    from scrapers.novelfire import linkless_resolver
    from utils.helpers import download_image

    out = EnrichResult(novel._id, novel.title, novel.source_url, novel.source_name)
    url = novel.source_url
    result = None
    if not url and novel.source_name in LINKLESS_SITES:
        resolver = linkless_resolver(novel.source_name)
        try:
            url, result = resolver.find_series_url(novel.title)
        except Exception as e:     # network trouble etc.; the entry stays as it is
            url, result = None, None
            out.error = f"Couldn't search {LINKLESS_SITES[novel.source_name]}: {e}"
        if not url:
            out.error = out.error or (f"No matching page found on {LINKLESS_SITES[novel.source_name]}; "
                                      "paste the series link in Edit")
            return out
        out.source_url, out.source_name = url, resolver.SOURCE_NAME

    scraper = get_scraper_for_url(out.source_url) if out.source_url else None
    # A search card without a cover (the series page has one): refreshes never
    # download covers, so fetch the page now rather than leave it coverless.
    if result is not None and not result.cover_url and not novel.cover_image_id and full_scrape \
            and (result.raw_data or {}).get("from") == "search":
        result = None
    if scraper and full_scrape and result is None:
        try:
            result = scraper.scrape(out.source_url)
        except Exception as e:
            out.error = f"Couldn't fetch details: {e}"
        if result is not None and not result.success:
            out.error = result.error_message or "Couldn't fetch details"
            result = None
    out.scrape_result = result

    cover_url = (result.cover_url if result is not None and result.cover_url else "") or novel.cover_url
    if cover_url and not novel.cover_image_id:
        try:
            out.cover_bytes = download_image(cover_url, fallback_referer=out.source_url or "")
            out.cover_url = cover_url
        except Exception:
            pass               # the entry is fine without a cover
    return out


def apply_enrich(repo, outcome: EnrichResult) -> Optional[object]:
    """Save what enrich() found onto the stored entry (re-read first, so a
    change made meanwhile isn't lost). Fills in empty fields only, plus the
    site data a refresh would update; never touches your progress."""
    from database.models import apply_scrape_result
    novel = repo.get_by_id(outcome.novel_id)
    if novel is None:
        return None
    if outcome.source_url and not novel.source_url:
        novel.source_url = outcome.source_url
        novel.source_name = outcome.source_name
    r = outcome.scrape_result
    if r is not None:
        apply_scrape_result(novel, r)
        if not novel.author and r.author:
            novel.author = r.author
        if not novel.genres and r.genres:
            novel.genres = list(r.genres)
        if r.content_type in ("novel", "manga") and novel.source_name in ("flamecomics", "mangafire"):
            novel.content_type = r.content_type
    if outcome.cover_bytes and not novel.cover_image_id:
        novel.cover_image_id = repo.save_cover(outcome.cover_bytes)
        novel.cover_url = outcome.cover_url
    novel.scrape_error = outcome.error or None
    repo.update(novel)
    return novel


def titles_match(a: str, b: str) -> bool:
    """Same title, ignoring case, punctuation, accents and apostrophe styles."""
    def norm(t):
        t = unicodedata.normalize("NFKD", t or "")
        t = "".join(c for c in t if not unicodedata.combining(c))
        t = re.sub(r"['\u2019\u2018`]", "", t)
        return matching._normalize_title(t)
    return bool(norm(a)) and norm(a) == norm(b)
