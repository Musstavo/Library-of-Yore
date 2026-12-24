"""Text and settings for reading chapters out loud with Paradox.

Paradox (https://github.com/NurAbir/Paradox) is a separate local program that
turns text into speech. The reader sends it one paragraph at a time.
Pure Python, no Qt.
"""
import html
import re
import sys
from pathlib import Path
from typing import List, Optional, Tuple

DEFAULT_PORT = 8756
DEFAULT_VOICE = "af_heart"
SPEEDS = (0.8, 0.9, 1.0, 1.1, 1.25, 1.5, 1.75, 2.0)
# How many parts of the main voice go with one part of the mixed in one
MIX_AMOUNTS = {"A little": 4, "Some": 2, "Half": 1}
DEFAULT_MIX_AMOUNT = "Some"
HEADING = -1   # stands for the chapter title in a list of block numbers

_ACCENTS = {
    "a": "US", "b": "UK", "e": "Spanish", "f": "French", "h": "Hindi",
    "i": "Italian", "j": "Japanese", "p": "Portuguese", "z": "Chinese",
}
_GENDERS = {"f": "female", "m": "male"}


def spoken_text(markup: str) -> str:
    """The words of a paragraph, or "" if there is nothing to say in it."""
    text = re.sub(r"</(td|th|li|tr|p)>|<br>", " ", markup or "")
    text = re.sub(r"<[^>]*>", "", text)
    text = html.unescape(text)
    text = re.sub(r"[\u200b\u200c\u200d\ufeff]", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    for character in text:
        if character.isalnum():
            return text
    return ""


def spoken_heading(heading: str) -> str:
    """The chapter title without a repeated number: "Chapter 449 - 449: Rain"
    becomes "Chapter 449: Rain"."""
    return spoken_text(html.escape(re.sub(r"\b(\d+)\s*-\s*\1\b", r"\1", heading or "")))


def make_script(heading: str, blocks: List[dict]) -> List[Tuple[int, str]]:
    """What to read, in order: (block number, words)."""
    script = []
    title = spoken_heading(heading)
    if title:
        script.append((HEADING, title))
    for number, block in enumerate(blocks):
        if block.get("kind") not in ("text", "rich"):
            continue
        words = spoken_text(block.get("text", ""))
        if words:
            script.append((number, words))
    return script


def voice_label(voice: str) -> str:
    """"bm_george" -> "George (UK, male)"."""
    prefix, _, name = voice.partition("_")
    label = (name or prefix).replace("_", " ").title()
    details = []
    if name and prefix[:1] in _ACCENTS:
        details.append(_ACCENTS[prefix[:1]])
    if name and prefix[1:2] in _GENDERS:
        details.append(_GENDERS[prefix[1:2]])
    if details:
        label += " (" + ", ".join(details) + ")"
    return label


def mixed_voice(voice: str, other: str, amount: str) -> str:
    """The voice to ask Paradox for. It takes the average of a list of voices,
    so naming one several times makes it count for more."""
    if not other or other == voice:
        return voice
    parts = MIX_AMOUNTS.get(amount, MIX_AMOUNTS[DEFAULT_MIX_AMOUNT])
    names = [voice] * parts
    names.append(other)
    return ",".join(names)


def server_command(folder: Path) -> Optional[List[str]]:
    """The command that starts Paradox's server, or None if this folder isn't
    a Paradox that has been set up."""
    folder = Path(folder)
    server = folder / "server" / "server.py"
    if sys.platform == "win32":
        python = folder / ".venv" / "Scripts" / "python.exe"
    else:
        python = folder / ".venv" / "bin" / "python"
    if server.is_file() and python.exists():
        return [str(python), str(server)]
    return None


def find_paradox(chosen: str = "") -> Optional[Path]:
    """The Paradox folder: the one you chose, else a few usual places."""
    home = Path.home()
    places = [home / "Paradox", home / "paradox", home / "Desktop" / "Paradox", home / "Documents" / "Paradox"]
    if chosen:
        places.insert(0, Path(chosen))
    for place in places:
        if server_command(place) is not None:
            return place
    return None
