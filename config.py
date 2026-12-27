"""Application configuration and constants."""
import os
import sys
import json
from pathlib import Path

APP_NAME = "LibraryOfYore"
DISPLAY_NAME = "Library of Yore"
APP_VERSION = "3.1.0"

# Paths


def find_data_dir() -> Path:
    """The folder that holds the library, covers, settings and backups.

    Windows uses %LOCALAPPDATA%. Linux uses $XDG_DATA_HOME, normally
    ~/.local/share. Up to 2.4.0 the app also created ~/AppData/Local on Linux,
    so a library that is already there stays in use.
    """
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        return Path(local_app_data) / APP_NAME

    old_dir = Path.home() / "AppData" / "Local" / APP_NAME
    if not sys.platform.startswith("linux"):
        return old_dir
    if (old_dir / "library.json").exists():
        return old_dir

    # The XDG spec says a relative path here must be ignored
    xdg_data_home = os.environ.get("XDG_DATA_HOME", "")
    if os.path.isabs(xdg_data_home):
        return Path(xdg_data_home) / APP_NAME
    return Path.home() / ".local" / "share" / APP_NAME


APP_DATA_DIR = find_data_dir()
APP_DATA_DIR.mkdir(parents=True, exist_ok=True)

EXPORTS_DIR = APP_DATA_DIR / "exports"
EXPORTS_DIR.mkdir(exist_ok=True)

LOGS_DIR = APP_DATA_DIR / "logs"
LOGS_DIR.mkdir(exist_ok=True)

CONFIG_FILE = APP_DATA_DIR / "config.json"

# Local library storage (since v2.0)
# Replaces MongoDB: novels live in one JSON file, covers live in a folder next
# to it. No server, no separate install, no service to keep running.
LIBRARY_FILE = APP_DATA_DIR / "library.json"
LIBRARY_BACKUP_FILE = APP_DATA_DIR / "library.json.bak"

# Dated daily snapshots of library.json (since v2.0.2), newest N kept.
BACKUPS_DIR = APP_DATA_DIR / "backups"
DAILY_BACKUPS_TO_KEEP = 7

COVERS_DIR = APP_DATA_DIR / "covers"
COVERS_DIR.mkdir(exist_ok=True)

# Legacy MongoDB settings (pre-2.0 only)
# Used solely by database/legacy_mongo.py to detect and one-time-import a
# library created by a version of Library of Yore before 2.0. Nothing else in
# the app touches these, and a machine with no MongoDB installed is completely
# unaffected by their presence here.
LEGACY_MONGO_URI = "mongodb://localhost:27017"
LEGACY_DB_NAME = "libraryofyore"
LEGACY_GRIDFS_BUCKET = "covers"

# Scraping
SCRAPER_CACHE_DURATION_HOURS = 24
REQUEST_TIMEOUT = 30
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)

# UI
COVER_GRID_SIZE = 180  # pixels
COVER_THUMB_SIZE = 300

# Novel statuses
STATUSES = ["ongoing", "completed", "hiatus", "dropped", "planned"]


def load_config():
    """Load user config from JSON."""
    defaults = {
        "theme": "dark",
        "window_size": [1200, 800],
        "default_sort": "last_read",
        # Set once the first-run "start with Windows?" question has been
        # answered, so the app never asks again.
        "startup_prompt_shown": False,
        # The answer, mirrored here for reference. The real switch is the
        # per-user Windows Run registry value (see startup.py).
        "run_at_startup": False,
        # Closing the window hides the app in the tray. False makes it quit.
        "close_to_tray": True,
        # Built-in reader
        "reader_mode": True,
        "reader_block_ads": False,
        "reader_font_size": 20,
        "reader_width": 760,
        "reader_theme": "Night",
        "reader_scrolling": "Smooth",
        # Reading out loud with Paradox
        "paradox_folder": "",
        "paradox_port": 8756,
        "listen_voice": "af_heart",
        "listen_mix": "",
        "listen_mix_amount": "Some",
        "listen_speed": 1.0,
        "listen_dialogue": "",
        "listen_dialogue_mix": "",
        "listen_dialogue_mix_amount": "Some",
        "listen_dialogue_speed": 0,
        "listen_thoughts": "",
        "listen_thoughts_mix": "",
        "listen_thoughts_mix_amount": "Some",
        "listen_thoughts_speed": 0,
        "listen_continue": True,
    }
    if CONFIG_FILE.exists():
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                saved = json.load(f)
            defaults.update(saved)
        except Exception:
            pass
    return defaults


def save_config(cfg):
    """Save user config to JSON atomically.

    A crash or power cut during a plain open/write could leave a truncated
    config.json behind. It is only a settings file (the library has its own
    backups), but writing a temp file and swapping it into place costs nothing
    and keeps that from happening.
    """
    tmp = CONFIG_FILE.with_name(CONFIG_FILE.name + ".tmp")
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, CONFIG_FILE)
    finally:
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            pass


def get_asset_path(filename: str) -> str:
    """Get path to an asset file. Works in dev and PyInstaller onefile/onedir bundle."""
    if getattr(sys, "frozen", False):
        # PyInstaller onefile: files are extracted to sys._MEIPASS temp folder
        # PyInstaller onedir: files are next to exe in _internal folder
        base = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    else:
        # Development mode
        base = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base, "assets", filename)
