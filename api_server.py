"""
Local HTTP API server for Library of Yore.
Listens on 127.0.0.1:7337 so the browser extension can read and update
progress, and (since 2.4.0) add a novel to the library.
Uses only stdlib (http.server) — no extra dependencies.
"""
import datetime
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Optional
from urllib.parse import urlparse, parse_qs

from database.connection import get_lock
from database.models import Novel, NovelRepository
from utils import chapters as ch
from utils import matching
# URL and title matching lives in utils/matching.py (shared with the add
# dialog and the importer since 2.4.0); these names are kept for callers.
from utils.matching import (  # noqa: F401
    _domain, _path_segments, _series_segments, _is_distinctive_slug, _series_key,
    _find_by_url, _normalize_title, _find_by_title,
)
from config import APP_VERSION

PORT = 7337
_server_instance = None
_progress_callback = None  # Called with (novel_id: str, chapter: str, latest: str|None) after a successful update
_added_callback = None     # Called with (novel_id: str) after the extension adds a novel (2.4.0)


def set_progress_callback(fn):
    """Register a thread-safe callback invoked whenever the extension updates progress."""
    global _progress_callback
    _progress_callback = fn


def set_added_callback(fn):
    """Register a thread-safe callback invoked when the extension adds a novel,
    so the app can show it and fetch its details in the background."""
    global _added_callback
    _added_callback = fn


# CORS & extension origins
#
# Only the browser extension (and pages served from this machine itself) may
# read or write through this API from a browser. Before v2.0.2 this was a
# plain string-prefix check, so an origin like "http://localhost.example.com"
# passed as if it were localhost.

EXTENSION_SCHEMES = ("chrome-extension", "moz-extension", "safari-web-extension")
LOCAL_HOSTNAMES = ("localhost", "127.0.0.1", "::1")
MAX_BODY_BYTES = 64 * 1024
# Seconds a connection may sit idle before it is dropped, so one stalled
# client can't hold a worker forever (2.4.0).
REQUEST_TIMEOUT_S = 10


def _host_allowed(host_header: str, port: int = PORT) -> bool:
    """True if the Host header names this machine on our port.

    A web page can point its own domain at 127.0.0.1 (DNS rebinding); the
    browser then treats this API as that page's own origin, so CORS no
    longer protects it. The Host header still carries the page's domain,
    so anything but localhost / 127.0.0.1 on our port is refused. Before
    2.4.0 such a page could read the whole library and change progress.
    """
    host = (host_header or "").strip().lower()
    if not host:
        return False
    try:
        parsed = urlparse("//" + host)
        hostname, port_in_header = parsed.hostname, parsed.port
    except ValueError:
        return False
    return hostname in LOCAL_HOSTNAMES and port_in_header in (None, port)


def _cors_origin(origin: str) -> Optional[str]:
    """Return the origin to echo back in Access-Control-Allow-Origin, or None
    to send no CORS header at all (the browser then blocks the response)."""
    if not origin:
        return None
    try:
        parsed = urlparse(origin)
    except ValueError:
        return None
    if parsed.scheme in EXTENSION_SCHEMES and parsed.netloc:
        return origin
    if parsed.scheme in ("http", "https") and parsed.hostname in LOCAL_HOSTNAMES:
        return origin
    return None


# Request handler

class Handler(BaseHTTPRequestHandler):

    timeout = REQUEST_TIMEOUT_S

    def log_message(self, fmt, *args):
        pass  # Silence default access log

    def _guard(self) -> bool:
        """Refuse a request whose Host isn't this machine (see _host_allowed).
        Returns True if the request may go on."""
        if _host_allowed(self.headers.get("Host", ""), self.server.server_address[1]):
            return True
        self._error("Forbidden host", 403)
        return False

    # Shared helpers

    def _send_cors_headers(self):
        allowed = _cors_origin(self.headers.get("Origin", ""))
        if allowed:
            self.send_header("Access-Control-Allow-Origin", allowed)
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Vary", "Origin")

    def _send(self, data, status=200):
        body = json.dumps(data, default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self._send_cors_headers()
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _error(self, msg, status=400):
        self._send({"error": msg}, status)

    def _read_json(self):
        length = int(self.headers.get("Content-Length", 0) or 0)
        if length < 0:
            # read(-1) would wait for the client to close the connection
            raise ValueError("invalid Content-Length")
        if not length:
            return {}
        if length > MAX_BODY_BYTES:
            raise ValueError("request body too large")
        data = json.loads(self.rfile.read(length).decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("request body must be a JSON object")
        return data

    # OPTIONS (preflight)

    def do_OPTIONS(self):
        if not self._guard():
            return
        self.send_response(204)
        self._send_cors_headers()
        self.end_headers()

    # GET

    def do_GET(self):
        if not self._guard():
            return
        parsed = urlparse(self.path)
        params = parse_qs(parsed.query)

        if parsed.path == "/health":
            self._send({"status": "ok", "app": "Library of Yore", "version": APP_VERSION})

        elif parsed.path == "/novels":
            repo = NovelRepository()
            novels = repo.get_all()
            self._send([_novel_dict(n) for n in novels])

        elif parsed.path == "/find":
            url   = params.get("url",   [""])[0].strip()
            title = params.get("title", [""])[0].strip()
            ctype = params.get("type",  [""])[0].strip().lower()
            repo  = NovelRepository()
            novels = repo.get_all()

            match, match_type = None, None
            if url:
                match = _find_by_url(novels, url)
                match_type = "url" if match else None
            if not match and title:
                match = _find_by_title(novels, title, _domain(url) if url else "", ctype)
                match_type = "title" if match else None

            if match:
                # "match" tells the extension how sure this is: it only
                # auto-syncs on a "url" match; a "title" match needs a click.
                self._send({"found": True, "novel": _novel_dict(match), "match": match_type})
            else:
                self._send({"found": False, "novel": None, "match": None})

        else:
            self._error("Not found", 404)

    # POST

    def do_POST(self):
        if not self._guard():
            return
        parsed = urlparse(self.path)
        if parsed.path not in ("/progress", "/add"):
            return self._error("Not found", 404)

        # Requiring a JSON content type forces browsers to send a CORS
        # preflight first, so an arbitrary web page can't fire a "simple"
        # text/plain POST at these endpoints.
        content_type = self.headers.get("Content-Type", "").split(";")[0].strip().lower()
        if content_type != "application/json":
            return self._error("Content-Type must be application/json", 415)
        try:
            data = self._read_json()
        except (ValueError, UnicodeDecodeError) as e:
            return self._error(f"invalid JSON body: {e}")

        if parsed.path == "/add":
            return self._add_novel(data)

        if parsed.path == "/progress":
            novel_id   = str(data.get("novel_id") or "").strip()
            chapter    = data.get("chapter")
            if not novel_id or chapter is None:
                return self._error("novel_id and chapter are required")
            # Chapters are numbers with an optional decimal ("12", "2.5",
            # 0.01), sent as a string or a number.
            if ch.parse_chapter(chapter) is None:
                return self._error("chapter must be a chapter number such as 12 or 2.5")
            ambiguous = bool(data.get("ambiguous"))

            repo = NovelRepository()
            novel, updated, previous, recorded = repo.advance_progress(novel_id, chapter, ambiguous)
            if not novel:
                return self._error("Novel not found", 404)

            if updated:
                # Notify the UI (callback is a Qt signal emit — thread-safe)
                if _progress_callback:
                    _progress_callback(novel_id, recorded, novel.latest_chapter)
                self._send({"success": True, "updated": True,
                            "previous": previous, "current": recorded,
                            "novel": _novel_dict(novel)})
            else:
                self._send({"success": True, "updated": False,
                            "message": "Chapter not newer than stored value",
                            "stored": previous, "reported": recorded})

    def _add_novel(self, data: dict):
        """POST /add {url, title, chapter?, content_type?, force?} (2.4.0).

        Creates an entry for a series on a supported site right away, using
        what the page shows (title, the chapter being read), and leaves the
        rest (cover, synopsis, latest chapter, chapter list) to a background
        fetch in the app. Refuses a second copy: 409 with duplicate="link"
        for the same series, or duplicate="title" for the same title saved
        from another site (send force=true to add it anyway)."""
        from scrapers import get_scraper_for_url

        url = str(data.get("url") or "").strip()
        scraper = get_scraper_for_url(url) if url else None
        if not scraper:
            return self._error("url must be a novel or chapter link on a supported site")
        source_url = scraper.canonical_page_url(url)
        title = " ".join(str(data.get("title") or "").split())[:300]
        if not title:
            return self._error("title is required")
        content_type = str(data.get("content_type") or "").strip().lower()
        if content_type not in ("novel", "manga"):
            content_type = _type_from_url(scraper.SOURCE_NAME, source_url)
        chapter = ch.parse_chapter(data.get("chapter"))
        if chapter is not None and data.get("ambiguous"):
            # "chapter-2-5" may be part 5 of chapter 2; with no chapter list yet,
            # record the whole chapter (as /progress does without a list)
            chapter = ch.floor_chapter(chapter)
        force = bool(data.get("force"))

        repo = NovelRepository()
        with get_lock():   # check and insert together, so a double click can't add two
            dup = matching.find_duplicate(repo.get_all(), source_url, title, content_type)
            if dup and (dup.kind == "link" or not force):
                return self._send({"added": False, "duplicate": dup.kind,
                                   "novel": _novel_dict(dup.novel)}, 409)
            novel = Novel(title=title, source_url=source_url, source_name=scraper.SOURCE_NAME,
                          content_type=content_type, current_chapter=chapter)
            if chapter is not None:
                novel.last_read = datetime.datetime.utcnow()
                novel.read_count = 1
            repo.insert(novel)

        if _added_callback:
            _added_callback(novel._id)
        self._send({"added": True, "novel": _novel_dict(novel)}, 201)


# Helpers

def _type_from_url(source_name: str, source_url: str) -> str:
    """novel or manga, from where the link points: MangaFire is manga, and a
    Flame Comics /series/ page is the manhwa (its /novel/ pages are novels)."""
    if source_name == "mangafire":
        return "manga"
    if source_name == "flamecomics" and "/series/" in source_url:
        return "manga"
    return "novel"


def _novel_dict(n) -> dict:
    p = n.progress
    return {
        "id":              n._id,
        "title":           n.title,
        "author":          n.author,
        "content_type":    n.content_type,
        # chapter numbers are strings ("12", "2.5"); current is null when not started
        "current_chapter": n.current_chapter,
        "latest_chapter":  n.latest_chapter,
        "total_chapters":  n.latest_chapter,   # pre-2.1.0 name, kept for older extensions
        "next_chapter":    p.next_chapter,
        "chapters_behind": p.behind,
        "locked_behind":   p.locked_behind,
        "is_up_to_date":   p.up_to_date,
        "status":          n.status,
        "source_url":      n.source_url,
        "percent_complete": p.percent,
    }


# Server lifecycle

def start():
    """Start the API server in a daemon thread. Safe to call multiple times.

    Raises OSError when 127.0.0.1:7337 is already in use, so the caller can
    warn and keep the rest of the app working instead of crashing at startup.
    """
    global _server_instance
    if _server_instance:
        return

    try:
        # Threaded since 2.4.0: one slow or stalled client used to block every
        # other request (the extension's included). Storage access is
        # serialized by database.connection.get_lock().
        server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
        server.daemon_threads = True
    except OSError as e:
        raise OSError(
            f"Could not start the browser-extension API on 127.0.0.1:{PORT} "
            f"(is another copy of Library of Yore already running?): {e}"
        ) from e
    _server_instance = server

    t = threading.Thread(target=server.serve_forever, daemon=True, name="LoY-API")
    t.start()
    return t


def stop():
    global _server_instance
    if _server_instance:
        _server_instance.shutdown()
        _server_instance = None
