"""Ad blocking for the built-in reader, using the EasyList filter list.

The filtering is done by the `adblock` package (Brave's engine, also used by
qutebrowser). The list is downloaded to the app's data folder and renewed
once a week. Pure Python, no Qt.
"""
import os
import time
from pathlib import Path
from typing import List

LIST_URL = ("https://raw.githubusercontent.com/uBlockOrigin/uAssets/master/"
            "thirdparties/easylist/easylist.txt")
MAX_AGE_SECONDS = 7 * 24 * 60 * 60


def available() -> bool:
    """True if the adblock package is installed."""
    try:
        import adblock  # noqa: F401
    except ImportError:
        return False
    return True


def needs_update(path: Path) -> bool:
    """True if there is no saved filter engine or it is over a week old."""
    try:
        age = time.time() - Path(path).stat().st_mtime
    except OSError:
        return True
    return age > MAX_AGE_SECONDS


def build(filter_text: str, path: Path) -> None:
    """Turn a filter list into an engine and save it."""
    import adblock
    filters = adblock.FilterSet()
    filters.add_filter_list(filter_text)
    engine = adblock.Engine(filters)
    path = Path(path)
    temporary = path.with_name(path.name + ".tmp")
    engine.serialize_to_file(str(temporary))
    os.replace(temporary, path)


def download(path: Path, timeout: float = 30) -> None:
    """Download the filter list and save its engine. Raises on failure."""
    import requests
    response = requests.get(LIST_URL, timeout=timeout)
    response.raise_for_status()
    text = response.content.decode("utf-8")
    if not text.startswith("[Adblock"):
        raise ValueError("the downloaded file isn't a filter list")
    build(text, path)


class Blocker:
    """Answers whether a request is an ad. Use it only on the thread that
    created it."""

    def __init__(self):
        self.engine = None

    def load(self, path: Path) -> bool:
        """Load a saved engine. False if there is none that can be used."""
        try:
            import adblock
            data = Path(path).read_bytes()
            engine = adblock.Engine(adblock.FilterSet())
            engine.deserialize(data)
        except Exception:
            return False
        self.engine = engine
        return True

    def is_ad(self, url: str, page_url: str, kind: str) -> bool:
        if self.engine is None:
            return False
        try:
            return self.engine.check_network_urls(url, page_url, kind).matched
        except Exception:
            return False

    def hidden_selectors(self, page_url: str) -> List[str]:
        """CSS selectors of ad boxes to hide on a page."""
        if self.engine is None:
            return []
        try:
            return sorted(self.engine.url_cosmetic_resources(page_url).hide_selectors)
        except Exception:
            return []
