"""Chapter numbers, chapter lists and reading-progress logic (since v2.1.0).

Every chapter number in Library of Yore is a short canonical string such as
"12", "2.5" or "0.01", compared exactly with Decimal. They are never floats:
floats can't tell 2.1 from 2.10 apart reliably, and a float sent through a Qt
signal declared as int silently arrives as a garbage number.

A site's full chapter list, when a scraper can read one, is stored compactly
as ranges: "0.01,1-755" instead of 756 separate numbers. Progress is then
based on position in that list (which handles chapter 0, decimals, gaps and
lists that start part-way) instead of dividing chapter numbers. Novels
without a list fall back to "simple mode": whole chapters 1..latest.

Some novels start again at chapter 1 in each book. Such a chapter is kept as
one large number made by book_chapter(), so sorting, ranges and "+1" need no
special case. People never see that number: text for the user goes through
display() or named(), which give "Book 3 Ch. 17".

Pure Python, no Qt, so it is shared by the app, the API server and tests.
"""
import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_FLOOR
from typing import Iterable, List, Optional, Tuple

# Guards against absurd values from a bad page or a typo.
MAX_CHAPTER = Decimal(1_000_000)
MAX_RANGE_SPAN = 200_000

# Chapters numbered per book: kind * 1,000,000,000 + book * 100,000 + chapter.
# Far above MAX_CHAPTER, so an ordinary chapter 3017 can't be mistaken for one.
# The browser extension does the same (content.js, popup.js, background.js).
BOOK_KINDS = ("Book", "Volume")
_KIND_SIZE = 1_000_000_000
_BOOK_SIZE = 100_000
_MAX_BOOK = 9_999
_SHOWN_BOOK_RE = re.compile(r"^(book|volume) (\d+) ch\. (\d+(?:\.\d+)?)$", re.IGNORECASE)
_TYPED_BOOK_RE = re.compile(r"^(b|v)(?:ook|ol\.?|olume)?\s*(\d+)[\s,:.\-]*(?:chapter|ch\.?|c)?\s*(?<!\d)(\d+(?:\.\d+)?)$",
                            re.IGNORECASE)


# Single chapter numbers

def _to_decimal(value) -> Optional[Decimal]:
    if value is None or isinstance(value, bool):
        return None
    try:
        if isinstance(value, float):
            if value != value or value in (float("inf"), float("-inf")):
                return None
            d = Decimal(repr(value))
        else:
            text = str(value).strip().replace(",", "")
            if not text:
                return None
            shown = _SHOWN_BOOK_RE.match(text)     # from the app's own exports
            if shown:
                text = book_chapter(shown.group(1), shown.group(2), shown.group(3)) or ""
            d = Decimal(text)
    except (InvalidOperation, ValueError):
        return None
    if not d.is_finite() or d < 0 or (d > MAX_CHAPTER and not _is_book_number(d)):
        return None
    return d


def _fmt(d: Decimal) -> str:
    text = format(d.normalize(), "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"


def parse_chapter(value) -> Optional[str]:
    """Canonical chapter string, or None if the value isn't a chapter number.
    "621.00" -> "621", 2.5 -> "2.5", "0.01" -> "0.01", 7 -> "7", "" -> None."""
    d = _to_decimal(value)
    return None if d is None else _fmt(d)


def _is_book_number(d: Decimal) -> bool:
    return _KIND_SIZE <= d < _KIND_SIZE * (len(BOOK_KINDS) + 1) and d % _KIND_SIZE >= _BOOK_SIZE


def book_chapter(kind: str, book, number) -> Optional[str]:
    """The chapter string for a chapter numbered per book, such as
    ("Book", 3, "17"). None if it can't be one."""
    names = [name.lower() for name in BOOK_KINDS]
    try:
        book, number = int(book), Decimal(str(number))
    except (InvalidOperation, ValueError):
        return None
    if kind.lower() not in names or not 1 <= book <= _MAX_BOOK or not 0 <= number < _BOOK_SIZE:
        return None
    return _fmt((names.index(kind.lower()) + 1) * _KIND_SIZE + book * _BOOK_SIZE + number)


def split_book(chapter: Optional[str]) -> Optional[Tuple[str, int, str]]:
    """("Book", 3, "17"), or None for an ordinary chapter."""
    if chapter is None or not _is_book_number(key(chapter)):
        return None
    kind, rest = divmod(key(chapter), _KIND_SIZE)
    book, number = divmod(rest, _BOOK_SIZE)
    return BOOK_KINDS[int(kind) - 1], int(book), _fmt(number)


def parse_typed(text: str) -> Optional[str]:
    """A chapter as people type it: "12", "Book 3 Ch. 17", "vol 3 ch 17", "b3 17"."""
    chapter = parse_chapter(text)
    if chapter is None:
        match = _TYPED_BOOK_RE.match((text or "").strip())
        if match:
            kind = "Book" if match.group(1).lower() == "b" else "Volume"
            chapter = book_chapter(kind, match.group(2), match.group(3))
    return chapter


def key(chapter: str) -> Decimal:
    """Sort/compare key for a canonical chapter string."""
    return Decimal(chapter)


def floor_chapter(chapter: str) -> str:
    return _fmt(key(chapter).to_integral_value(rounding=ROUND_FLOOR))


def is_newer(new: Optional[str], current: Optional[str]) -> bool:
    """True if `new` is further along than `current`. Any chapter (including
    0) is newer than None, which means "not started"."""
    if new is None:
        return False
    if current is None:
        return True
    return key(new) > key(current)


def display(chapter: Optional[str], empty: str = "–") -> str:
    """The chapter for people to read: "12", or "Book 3 Ch. 17"."""
    if chapter is None:
        return empty
    book = split_book(chapter)
    return f"{book[0]} {book[1]} Ch. {book[2]}" if book else chapter


def named(chapter: Optional[str], word: str = "chapter") -> str:
    """The same inside a sentence: "chapter 12", or "Book 3 Ch. 17"."""
    return display(chapter) if split_book(chapter) else f"{word} {display(chapter)}"


# Chapter lists as compact ranges

def normalize_list(values: Iterable) -> Tuple[List[str], bool]:
    """Parse, de-duplicate and sort chapter numbers ascending.

    Returns (chapters, trusted). trusted is False when two entries turn out to
    be the same number (e.g. "2.1" and "2.10", or a volume restarting at 1),
    because position-based progress can't be relied on for such a list."""
    parsed = [c for c in (parse_chapter(v) for v in values) if c is not None]
    unique = sorted(set(parsed), key=key)
    return unique, len(unique) == len(parsed)


def encode_ranges(chapters: Iterable[str]) -> str:
    """["0.01","1","2","3","5"] -> "0.01,1-3,5". Input needn't be sorted."""
    items = sorted({c for c in (parse_chapter(v) for v in chapters) if c is not None}, key=key)
    out: List[str] = []
    i = 0
    while i < len(items):
        start = items[i]
        if "." not in start:
            j = i
            while (
                j + 1 < len(items)
                and "." not in items[j + 1]
                and int(items[j + 1]) == int(items[j]) + 1
            ):
                j += 1
            out.append(start if j == i else f"{start}-{items[j]}")
            i = j + 1
        else:
            out.append(start)
            i += 1
    return ",".join(out)


def decode_ranges(text: Optional[str]) -> List[str]:
    """Inverse of encode_ranges. Malformed pieces are skipped."""
    if not text:
        return []
    result = set()
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            lo, _, hi = part.partition("-")
            if lo.isdigit() and hi.isdigit() and int(lo) <= int(hi) and int(hi) - int(lo) <= MAX_RANGE_SPAN:
                result.update(str(n) for n in range(int(lo), int(hi) + 1))
            continue
        chapter = parse_chapter(part)
        if chapter is not None:
            result.add(chapter)
    return sorted(result, key=key)


# Reading progress

def _whole_chapters(first: Decimal, last: Decimal) -> int:
    """Whole chapters after `first` up to `last`. When they are in different
    books, only those of the last one's book can be counted."""
    def place(d):
        whole = int(d.to_integral_value(rounding=ROUND_FLOOR))
        return divmod(whole, _BOOK_SIZE) if _is_book_number(d) else (None, whole)

    if last <= first:
        return 0
    (first_book, start), (last_book, end) = place(first), place(last)
    return max(0, end - start) if first_book == last_book else end


@dataclass
class Progress:
    next_chapter: str             # what "+1" moves to
    behind: Optional[int]         # chapters left to read (None = unknown)
    total: Optional[int]          # chapters the site has, as far as known
    percent: float                # 0-100
    up_to_date: bool
    locked_behind: int            # of the chapters left, how many are locked/paid
    mode: str                     # "list" or "simple"


def compute_progress(current: Optional[str], latest: Optional[str],
                     chapter_list: Optional[str] = "", locked_list: Optional[str] = "") -> Progress:
    cur = key(current) if current is not None else None
    lat = key(latest) if latest is not None else None
    chapters = decode_ranges(chapter_list)
    locked = [key(c) for c in decode_ranges(locked_list)]
    locked_behind = sum(1 for k in locked if cur is None or k > cur)

    def after_floor() -> str:
        return "1" if cur is None else _fmt(cur.to_integral_value(rounding=ROUND_FLOOR) + 1)

    if chapters:
        keys = [key(c) for c in chapters]
        last = keys[-1]
        if lat is None or lat < last:
            lat = last
        ahead = [c for c, k in zip(chapters, keys) if cur is None or k > cur]
        read = len(chapters) - len(ahead)
        if cur is not None and cur > last:
            read += _whole_chapters(last, cur)

        # The site has published past the end of the stored list (list is
        # stale until the next refresh): count those as whole chapters.
        extra = 0
        if lat > last:
            base = max(last, cur) if cur is not None else last
            extra = _whole_chapters(base, lat)
        behind = len(ahead) + extra
        total = len(chapters) + _whole_chapters(last, lat)
        percent = round(100.0 * min(read, total) / total, 1) if total else 0.0
        if behind == 0 and cur is not None:
            percent = 100.0
        next_chapter = ahead[0] if ahead else after_floor()
        return Progress(next_chapter, behind, total, percent, behind == 0 and cur is not None,
                        locked_behind, "list")

    # Simple mode: whole chapters 1..latest. Decimal chapters (MangaFire's
    # 7.1 / 7.2) are compared exactly: before 2.4.0 both sides were rounded
    # down first, so 7.1 of 7.2 showed "Up to date" and +1 jumped to 8.
    next_chapter = after_floor()
    if lat is None:
        return Progress(next_chapter, None, None, 0.0, False, locked_behind, "simple")
    if _is_book_number(lat) or (cur is not None and _is_book_number(cur)):
        # Without a list nobody knows how long the books are
        done = cur is not None and cur >= lat
        if cur is None:
            next_chapter = "1"
        elif cur < lat and key(next_chapter) > lat:
            next_chapter = _fmt(lat)
        return Progress(next_chapter, 0 if done else None, None, 100.0 if done else 0.0,
                        done, locked_behind, "simple")
    lat_floor = int(lat.to_integral_value(rounding=ROUND_FLOOR))
    if cur is None:
        behind = max(lat_floor, 1)
        percent = 0.0
    else:
        behind = max(0, lat_floor - int(cur.to_integral_value(rounding=ROUND_FLOOR)))
        if behind == 0 and cur < lat:
            behind = 1          # e.g. on 7.1 with 7.2 out: at least one left
        if cur < lat and key(next_chapter) > lat:
            next_chapter = _fmt(lat)   # never step past the latest chapter
        percent = 100.0 if lat == 0 or cur >= lat else round(min(100.0, float(cur / lat * 100)), 1)
    up_to_date = cur is not None and cur >= lat
    if up_to_date:
        behind = 0
    return Progress(next_chapter, behind, lat_floor or None, percent,
                    up_to_date, locked_behind, "simple")


def resolve_reported(chapter: Optional[str], ambiguous: bool, chapter_list: Optional[str]) -> Optional[str]:
    """A chapter number read from a URL like ".../chapter-2-5" is ambiguous
    (2.5? part 5 of chapter 2?). Keep it only if the stored list has exactly
    that chapter; otherwise fall back to the whole chapter (2)."""
    if chapter is None or not ambiguous:
        return chapter
    if chapter in decode_ranges(chapter_list):
        return chapter
    return floor_chapter(chapter)
