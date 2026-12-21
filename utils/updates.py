"""Checking GitHub for a newer release of Library of Yore (since 2.4.0).

The app asks GitHub's public API for the latest release at most once a day
(far below GitHub's limit of 60 anonymous requests an hour) and, when that
release is newer than the running version, offers to open its download page.
Nothing is downloaded or installed by the app itself.

Release tags are expected as vX.Y.Z; older tags such as "1.0.1.2" are read
too. Drafts and pre-releases are ignored (GitHub's "latest" never returns
them). Pure Python, no Qt.
"""
import datetime
import re
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

GITHUB_REPO = "NurAbir/Library-of-Yore"
LATEST_RELEASE_API = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
RELEASES_PAGE = f"https://github.com/{GITHUB_REPO}/releases/latest"
INSTALLER_NAME = "LibraryOfYore_Setup.exe"
CHECK_INTERVAL = datetime.timedelta(hours=24)


@dataclass
class Release:
    tag: str
    name: str = ""
    page_url: str = RELEASES_PAGE
    notes: str = ""
    installer_url: str = ""
    assets: List[str] = field(default_factory=list)


def parse_version(text: str) -> Optional[Tuple[int, ...]]:
    """(2, 4, 0) from "v2.4.0", "2.4", "Library of Yore 2.4.0"; None if no
    version number is found. Trailing zeros are dropped so 2.4 == 2.4.0."""
    m = re.search(r"(\d+(?:\.\d+)*)", text or "")
    if not m:
        return None
    parts = [int(p) for p in m.group(1).split(".")]
    while len(parts) > 1 and parts[-1] == 0:
        parts.pop()
    return tuple(parts)


def is_newer(candidate: str, current: str) -> bool:
    a, b = parse_version(candidate), parse_version(current)
    return a is not None and b is not None and a > b


def fetch_latest_release(timeout: float = 10) -> Release:
    """The latest published release. Raises on network or API errors."""
    import requests
    from config import USER_AGENT
    resp = requests.get(LATEST_RELEASE_API, timeout=timeout, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": USER_AGENT,
        "X-GitHub-Api-Version": "2022-11-28",
    })
    resp.raise_for_status()
    return release_from_json(resp.json())


def release_from_json(data: dict) -> Release:
    assets = data.get("assets") or []
    installer = next((a.get("browser_download_url", "") for a in assets
                      if a.get("name") == INSTALLER_NAME), "")
    return Release(
        tag=str(data.get("tag_name") or ""),
        name=str(data.get("name") or ""),
        page_url=str(data.get("html_url") or RELEASES_PAGE),
        notes=str(data.get("body") or ""),
        installer_url=installer,
        assets=[str(a.get("name") or "") for a in assets],
    )


def check_due(cfg: dict, now: Optional[datetime.datetime] = None) -> bool:
    """True if automatic checking is on and the last check was over a day ago."""
    if not cfg.get("check_for_updates", True):
        return False
    last = cfg.get("last_update_check") or ""
    try:
        last_dt = datetime.datetime.fromisoformat(last)
    except ValueError:
        return True
    return (now or datetime.datetime.utcnow()) - last_dt >= CHECK_INTERVAL


def worth_offering(release: Release, current_version: str, cfg: dict, manual: bool = False) -> bool:
    """True if this release should be offered: newer than the running app and,
    for automatic checks, not a version the user chose to skip."""
    if not is_newer(release.tag, current_version):
        return False
    if not manual and parse_version(cfg.get("skipped_version", "")) == parse_version(release.tag):
        return False
    return True


def short_notes(notes: str, limit: int = 600) -> str:
    """Release notes trimmed for a dialog, Markdown markers stripped."""
    text = re.sub(r"[#*`>]+", "", notes or "").strip()
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + "\u2026"
