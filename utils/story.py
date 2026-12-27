"""What has happened in a novel so far: chapter texts, notes and characters.

Each novel has a folder with one small file per chapter. The notes are written
once by a local AI model (ui/story_worker.py) and only read after that.
Everything shown is limited to the chapters before the one you are on.
Pure Python, no Qt.
"""
import json
import os
import re
from functools import lru_cache
from pathlib import Path
from typing import List, Optional

from utils import chapters as ch
from utils import listening

PART_SIZE = 25           # chapters in one part of the recap
SECTION_SIZE = 100       # chapters in one section of the long recap
RECAP_VERSION = 2        # recaps written in an older way are written again
MOST_MOMENTS = 12        # in one part
WHOLE_AFTER = 10         # new chapters before the end of the long recap is written again
MAX_PEOPLE = 20          # per chapter
CAST_SIZE = 40           # names the model is reminded of
# Best first. Anything else that is installed works too.
MODELS = ("qwen3.5:9b", "gemma4:12b", "qwen3:8b", "qwen3:14b", "llama3.1:8b")

_TITLES = {
    "the", "a", "an", "of", "mr", "mrs", "ms", "miss", "sir", "lady", "lord", "master", "mistress", "young", "old",
    "elder", "senior", "junior", "saint", "king", "queen", "prince", "princess", "emperor", "empress", "captain",
    "general", "commander", "instructor", "teacher", "professor", "doctor", "dr", "uncle", "aunt", "brother",
    "sister", "grandpa", "grandma", "great", "little", "big",
}
_NAME_RE = re.compile(r"[A-Z][\w'\u2019-]+(?:\s+(?:of\s+)?[A-Z][\w'\u2019-]+)*")
_SENTENCE_START_RE = re.compile(r"(^|[.!?\u2026\"\u201c'\u2018]\s*)$")
_NOT_NAMES = {
    "i", "it", "he", "she", "they", "we", "you", "this", "that", "these", "those", "there", "here", "what", "why",
    "who", "how", "when", "where", "and", "but", "or", "so", "if", "then", "now", "yes", "no", "not", "his", "her",
    "their", "my", "your", "our", "in", "on", "at", "as", "for", "from", "with", "after", "before", "chapter",
    "well", "oh", "ah", "hey", "just", "all", "some", "one", "two", "even", "still", "however", "of", "to", "is",
    "was", "do", "did", "don't", "didn't", "it's", "that's", "i'm", "i'll", "let", "maybe", "because", "while",
}

SYSTEM = (
    "You take notes on a novel for a reader who will later need reminding of it. "
    "Use only the text you are given. Never add anything you know about this novel from elsewhere, "
    "and never hint at what happens later. Write plain English in the past tense."
)
ONLY_TEXT = "Write only the paragraphs, with an empty line between them: no title, no list and no JSON."
CHAPTER_FORMAT = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "characters": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"name": {"type": "string"}, "what": {"type": "string"}},
                "required": ["name", "what"],
            },
        },
    },
    "required": ["summary", "characters"],
}


# Chapters

def chapters_read(novel) -> List[str]:
    """The chapters before the one you are on, in order."""
    current = novel.current_chapter
    if current is None:
        return []
    listed = ch.decode_ranges(novel.chapter_list)
    if not listed and ch.split_book(current) is not None:
        return []   # numbered per book, so there's no counting up to it
    if not listed:
        listed = []
        for number in range(1, int(ch.key(current)) + 1):
            listed.append(str(number))
    read = []
    for chapter in listed:
        if ch.key(chapter) < ch.key(current):
            read.append(chapter)
    return read


def parts_of(chapters: List[str]) -> List[List[str]]:
    """Full groups of PART_SIZE chapters. The rest is still too short."""
    parts = []
    for start in range(0, len(chapters) - PART_SIZE + 1, PART_SIZE):
        parts.append(chapters[start:start + PART_SIZE])
    return parts


def sections_of(chapters: List[str]) -> List[List[str]]:
    """Groups of SECTION_SIZE. A short end is joined to the group before it."""
    sections = []
    for start in range(0, len(chapters), SECTION_SIZE):
        sections.append(chapters[start:start + SECTION_SIZE])
    if len(sections) > 1 and len(sections[-1]) < PART_SIZE:
        end = sections.pop()
        sections[-1] = sections[-1] + end
    return sections


class StoryStore:
    """The folder of one novel."""

    def __init__(self, folder: Path):
        self.folder = Path(folder)
        self.texts = {}      # chapter -> paragraphs, read when first needed
        self.notes = {}      # chapter -> {"summary", "characters"}
        self.parts = {}      # "1-25" -> recap
        self.big_moments = {}   # "1-25" -> [{"chapter", "what"}]
        self.sections = {}   # "1-100" -> recap
        for file in (self.folder / "notes").glob("*.json"):
            data = _read(file)
            if isinstance(data.get("summary"), str):
                self.notes[file.stem] = data
        for file in (self.folder / "parts").glob("*.json"):
            data = _read(file)
            if isinstance(data.get("recap"), str) and data.get("version") == RECAP_VERSION:
                self.parts[file.stem] = data["recap"]
        for file in (self.folder / "moments").glob("*.json"):
            data = _read(file)
            if data.get("moments"):
                self.big_moments[file.stem] = data["moments"]
        for file in (self.folder / "sections").glob("*.json"):
            data = _read(file)
            if isinstance(data.get("recap"), str) and data.get("version") == RECAP_VERSION:
                self.sections[file.stem] = data["recap"]
        self.whole = _read(self.folder / "whole.json")       # {"sections", "now", "until"}
        self.settings = _read(self.folder / "settings.json")

    def exists(self) -> bool:
        return self.folder.is_dir()

    # Texts

    def has_text(self, chapter: str) -> bool:
        return chapter in self.texts or self._file("texts", chapter).is_file()

    def save_text(self, chapter: str, heading: str, blocks: List[dict]):
        paragraphs = []
        for block in blocks:
            if block.get("kind") in ("text", "rich"):
                words = listening.spoken_text(block.get("text", ""))
                if words:
                    paragraphs.append(words)
        data = {"heading": listening.spoken_heading(heading), "paragraphs": paragraphs}
        _write(self._file("texts", chapter), data)
        self.texts[chapter] = data

    def text(self, chapter: str) -> dict:
        if chapter not in self.texts:
            data = _read(self._file("texts", chapter))
            if not isinstance(data.get("paragraphs"), list):
                data = {"heading": "", "paragraphs": []}
            self.texts[chapter] = data
        return self.texts[chapter]

    # Notes

    def save_notes(self, chapter: str, notes: dict):
        _write(self._file("notes", chapter), notes)
        self.notes[chapter] = notes

    def save_part(self, chapters: List[str], recap: str):
        name = part_name(chapters)
        _write(self._file("parts", name), {"version": RECAP_VERSION, "recap": recap})
        self.parts[name] = recap

    def save_moments(self, chapters: List[str], moments: List[dict]):
        name = part_name(chapters)
        _write(self._file("moments", name), {"moments": moments})
        self.big_moments[name] = moments

    def forget_blank_notes(self):
        """Chapters the model had no usable answer for. They are tried again."""
        for chapter in list(self.notes):
            if not self.notes[chapter]["summary"]:
                del self.notes[chapter]
                self._file("notes", chapter).unlink(missing_ok=True)

    def save_section(self, chapters: List[str], recap: str):
        name = part_name(chapters)
        _write(self._file("sections", name), {"version": RECAP_VERSION, "recap": recap})
        self.sections[name] = recap

    def save_whole(self, chapters: List[str], now: str):
        """The long recap: its sections, and how things stand after them."""
        names = []
        for section in sections_of(chapters):
            names.append(part_name(section))
        self.whole = {"version": RECAP_VERSION, "sections": names, "now": now, "until": chapters[-1]}
        _write(self.folder / "whole.json", self.whole)
        for name in list(self.sections):
            if name not in names:      # an end that has grown since
                del self.sections[name]
                self._file("sections", name).unlink(missing_ok=True)

    def save_bad_answer(self, name: str, answer: str):
        """To find out later why a recap didn't work out."""
        _write(self.folder / "bad_answer.json", {"recap": name, "answer": answer})

    def needs_whole(self, chapters: List[str]) -> bool:
        if self.whole.get("version") != RECAP_VERSION:
            return True
        for name in self.whole["sections"]:
            if name not in self.sections:
                return True
        newer = 0
        for chapter in chapters:
            if ch.is_newer(chapter, self.whole["until"]):
                newer += 1
        return newer >= WHOLE_AFTER

    def long_recap(self, before: Optional[str]) -> List[tuple]:
        """[(title, recap)], without anything that goes further than you."""
        found = []
        if before is None:
            return found
        names = self.whole.get("sections")
        if not names:       # they are still being written
            names = sorted(self.sections, key=lambda name: ch.key(name.partition("-")[0]))
        for name in names:
            first, _, last = name.partition("-")
            if name in self.sections and ch.key(last) < ch.key(before):
                found.append((f"Chapters {first} to {last}", self.sections[name]))
        until = self.whole.get("until")
        if found and self.whole.get("now") and ch.key(until) < ch.key(before):
            found.append((f"How things stood after chapter {until}", self.whole["now"]))
        return found

    def moments(self, chapters: List[str]) -> List[dict]:
        """The big moments of these chapters, in order."""
        found = []
        for part in parts_of(chapters):
            found.extend(self.big_moments.get(part_name(part), []))
        return found

    def change_setting(self, name: str, value):
        self.settings[name] = value
        _write(self.folder / "settings.json", self.settings)

    def forget_notes(self):
        """Drop everything the AI wrote. The chapters' texts stay."""
        self.forget_recaps()
        for file in (self.folder / "notes").glob("*.json"):
            file.unlink(missing_ok=True)
        self.notes = {}

    def forget_recaps(self):
        """Drop the recaps, but not the notes they are made from."""
        for name in ("parts", "moments", "sections"):
            for file in (self.folder / name).glob("*.json"):
                file.unlink(missing_ok=True)
        (self.folder / "whole.json").unlink(missing_ok=True)
        self.parts = {}
        self.big_moments = {}
        self.sections = {}
        self.whole = {}

    # Corrections

    def merge(self, name: str, into: str):
        """From now on these two names are one person."""
        same = dict(self.settings.get("same") or {})
        same[name.casefold()] = into
        self.change_setting("same", same)

    def remove_note(self, chapter: str, name: str):
        notes = self.notes.get(chapter)
        if notes is None:
            return
        kept = []
        for person in notes["characters"]:
            if person["name"] != name:
                kept.append(person)
        self.save_notes(chapter, {"summary": notes["summary"], "characters": kept})

    def _file(self, kind: str, name: str) -> Path:
        return self.folder / kind / (name + ".json")


def part_name(chapters: List[str]) -> str:
    return chapters[0] + "-" + chapters[-1]


def _read(file: Path) -> dict:
    try:
        data = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _write(file: Path, data: dict):
    file.parent.mkdir(parents=True, exist_ok=True)
    temporary = file.with_name(file.name + ".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(temporary, file)


# People

class Person:
    def __init__(self, name: str):
        self.name = name
        self.names = [name]
        self.notes = []      # (chapter, what, the name used there), in order


def find_people(store: StoryStore, chapters: List[str]) -> List[Person]:
    """Everyone in the notes of these chapters, the most present first."""
    people = {}      # name in lower case -> Person
    same = store.settings.get("same") or {}
    entries = []
    for chapter in chapters:
        for person in store.notes.get(chapter, {}).get("characters", []):
            entries.append((chapter, person["name"], person["what"]))

    names = []
    for _, name, _ in entries:
        if name not in names:
            names.append(name)
    for name in names:
        main = name
        for _ in range(5):   # a merged name can have been merged again
            if main.casefold() not in same:
                break
            main = same[main.casefold()]
        if main == name:
            main = _full_name(name, names, same)
        people.setdefault(main.casefold(), Person(main))
        if name != main:
            people[main.casefold()].names.append(name)
        people[name.casefold()] = people[main.casefold()]
    for chapter, name, what in entries:
        people[name.casefold()].notes.append((chapter, what, name))

    found = []
    for person in people.values():
        if person not in found:
            found.append(person)
    found.sort(key=lambda person: -len(person.notes))
    return found


@lru_cache(maxsize=4000)
def _key_words(name: str) -> tuple:
    words = []
    for word in re.findall(r"[\w'\u2019-]+", name):
        word = re.sub(r"['\u2019]s$", "", word).casefold()
        if word not in _TITLES:
            words.append(word)
    return tuple(words)


def _full_name(name: str, names: List[str], same: dict) -> str:
    """"Yan" or "Lady Yan" belongs to "Xiao Yan" if no one else is called that."""
    words = _key_words(name)
    if not words:
        return name
    longer = []
    alike = [name]       # the same but for a title
    for other in names:
        others = _key_words(other)
        if other.casefold() in same or not set(words) <= set(others):
            continue
        if set(others) == set(words):
            alike.append(other)
        else:
            longer.append(other)
    different = []
    for other in longer:
        if set(_key_words(other)) not in different:
            different.append(set(_key_words(other)))
    if len(different) == 1:
        return min(longer, key=len)
    return min(alike, key=len)


def names_in(text: str, people: List[Person]) -> List[str]:
    """Who is mentioned in a paragraph: known people first, then other names."""
    found = []
    seen = set()
    for person in people:
        for name in person.names:
            if _name_re([name]).search(text):
                if person.name not in found:
                    found.append(person.name)
                for each in person.names:
                    seen.update(_key_words(each))
                break
    for match in _NAME_RE.finditer(text):
        words = match.group().split()
        while words and _bare(words[0]) in _NOT_NAMES:
            words = words[1:]
        name = re.sub(r"['\u2019]s$", "", " ".join(words))
        # The first word of a sentence has a capital anyway
        starts = match.group().split() == words and _SENTENCE_START_RE.search(text[:match.start()])
        if not name or len(name) < 3 or (starts and len(words) == 1):
            continue
        if name not in found and not set(_key_words(name)) <= seen:
            found.append(name)
    return found


def _bare(word: str) -> str:
    return word.casefold().replace("\u2019", "'")


def _name_re(names: List[str]):
    pieces = []
    for name in sorted(names, key=len, reverse=True):
        pieces.append(re.escape(name))
    return re.compile(r"(?<!\w)(?:" + "|".join(pieces) + r")(?!\w)")


def find_mentions(store: StoryStore, names: List[str], chapters: List[str]) -> List[tuple]:
    """(chapter, paragraph) for every paragraph with one of these names."""
    wanted = _name_re(names)
    mentions = []
    for chapter in chapters:
        if not store.has_text(chapter):
            continue
        for paragraph in store.text(chapter)["paragraphs"]:
            if wanted.search(paragraph):
                mentions.append((chapter, paragraph))
    return mentions


def around_name(paragraph: str, names: List[str], length: int) -> str:
    """A piece of a long paragraph with the name in it."""
    match = _name_re(names).search(paragraph)
    middle = match.start() if match else 0
    start = max(0, middle - length // 2)
    end = min(len(paragraph), start + length)
    piece = paragraph[start:end].strip()
    if start > 0:
        piece = "\u2026" + piece
    if end < len(paragraph):
        piece += "\u2026"
    return piece


# What the model is asked

def pick_model(installed: List[str], wanted: str) -> str:
    if wanted in installed:
        return wanted
    for model in MODELS:
        if model in installed:
            return model
    return installed[0] if installed else ""


def _request(model: str, question: str, longest: int, answer_format: Optional[dict] = None) -> dict:
    """The format is only a help. Ollama ignores it for some models, so the
    question has to say it too, and the answer is read with care."""
    # Roughly three and a half letters are a token
    size = 8192
    if len(question) / 3.5 + longest > 7800:
        size = 16384
    request = {
        "model": model,
        "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": question}],
        "stream": False,
        "think": False,
        "options": {"temperature": 0.2, "num_ctx": size, "num_predict": longest},
    }
    if answer_format is not None:
        request["format"] = answer_format
    return request


def chapter_request(model: str, chapter: str, text: dict, people: List[Person]) -> dict:
    cast = []
    for person in people[:CAST_SIZE]:
        cast.append(person.name)
    question = ""
    if cast:
        question += ("Characters the reader has met: " + ", ".join(cast) + ".\n"
                     "Use exactly these names when it is clearly the same person.\n\n")
    title = text["heading"]
    if not title.casefold().startswith("chapter"):
        title = f"Chapter {chapter}. {title}"
    question += title + "\n\n" + "\n".join(text["paragraphs"]) + "\n\n"
    question += (
        "Now write as JSON:\n"
        "summary: 3 to 5 sentences with what happens and what is decided or found out in this chapter. "
        "Never leave out a secret that is told or discovered, a true or hidden name, a death, a betrayal, "
        "a promise, or a new power, and say who learns of it.\n"
        "characters: each character with a name who matters in this chapter. name: only their name. "
        "what: one sentence with what they do, or what the reader learns about them, here. "
        "Leave out people without a name, places and groups.\n"
        'Answer only with JSON in this form: '
        '{"summary": "...", "characters": [{"name": "...", "what": "..."}, {"name": "...", "what": "..."}]}')
    return _request(model, question, 1800, CHAPTER_FORMAT)


def _notes_text(store: StoryStore, chapters: List[str]) -> str:
    """The summaries, and what was noted about each character."""
    text = ""
    for chapter in chapters:
        notes = store.notes.get(chapter) or {}
        if not notes.get("summary"):
            continue
        text += f"Chapter {chapter}: {notes['summary']}\n"
        for person in notes.get("characters", []):
            text += f"- {person['name']}: {person['what']}\n"
    return text


def moments_request(model: str, chapters: List[str], store: StoryStore) -> dict:
    question = "These are notes on some chapters of a novel, in order:\n\n" + _notes_text(store, chapters)
    question += (
        f"\nList the {MOST_MOMENTS - 4} to {MOST_MOMENTS} moments in these chapters that a reader must not have "
        "forgotten later. Above all secrets that are told or discovered and who knows them now, true or hidden "
        "names and who learns them, deaths, betrayals, promises and debts, new powers and important objects, and "
        "people who become friends or enemies.\n"
        "Write one moment per line, in order, and nothing else. Start each line with the number of the chapter and "
        "a colon, then one full sentence that names everyone involved. Like this:\n"
        f"{chapters[0]}: Someone finds out something about someone else.")
    return _request(model, question, 1500)


def part_request(model: str, chapters: List[str], store: StoryStore) -> dict:
    question = "These are notes on some chapters of a novel, in order:\n\n" + _notes_text(store, chapters)
    question += _must_mention(store, chapters)
    question += (
        "\nWrite a recap of these chapters in 3 to 5 paragraphs, 300 to 400 words together. Tell it as a story, "
        "with the reasons why things happen, and not chapter by chapter. " + ONLY_TEXT)
    return _request(model, question, 2500)


def _must_mention(store: StoryStore, chapters: List[str]) -> str:
    moments = store.big_moments.get(part_name(chapters))
    if not moments:
        return ""
    text = "\nThese moments must be mentioned:\n"
    for moment in moments:
        text += f"- {moment['what']}\n"
    return text


def section_request(model: str, chapters: List[str], store: StoryStore) -> dict:
    question = "These are recaps and notes on a stretch of a novel, in order:\n\n"
    rest = list(chapters)
    for part in parts_of(chapters):
        rest = rest[len(part):]
        recap = store.parts.get(part_name(part))
        question += f"Chapters {part[0]} to {part[-1]}:\n"
        question += (recap or shortened(store, part)) + "\n" + _must_mention(store, part) + "\n"
    question += _notes_text(store, rest)
    question += (
        "\nWrite one recap of this whole stretch, in 4 to 6 paragraphs and 400 to 600 words together, for "
        "someone who read it years ago. Tell it as a story that makes sense by itself: who is involved, what they "
        "want, what happens and why. Secrets, true or hidden names and who knows them, deaths, betrayals and "
        "changes between people must be in it. Leave out small fights and travel. Don't mention chapter numbers. "
        + ONLY_TEXT)
    return _request(model, question, 3500)


def now_request(model: str, chapters: List[str], store: StoryStore) -> dict:
    """How things stand at the end of what has been read."""
    question = "This is the last stretch of a novel that a reader has read:\n\n"
    question += store.sections.get(part_name(sections_of(chapters)[-1]), "") + "\n\n"
    question += "The last chapters:\n" + _notes_text(store, chapters[-10:])
    question += (
        "\nWrite how things stand right after the last chapter, in 2 or 3 paragraphs and at most 250 words: "
        "where the main characters are, what they are about to do, how they stand to each other, who knows which "
        "secret, and which questions are still open. " + ONLY_TEXT)
    return _request(model, question, 2000)


def read_chapter_answer(answer: str, text: dict) -> Optional[dict]:
    """The notes from the model's answer, or None if it isn't usable. People
    whose name isn't in the chapter were made up, or come from elsewhere."""
    data = _load(answer)
    summary = data.get("summary")
    if not isinstance(summary, str) or not summary.strip():
        return None
    chapter_words = set()
    for paragraph in [text["heading"]] + text["paragraphs"]:
        chapter_words.update(_key_words(paragraph))
    people = []
    used = set()
    characters = data.get("characters") or []
    if isinstance(characters, dict):
        people_found = []
        for name, what in characters.items():
            people_found.append({"name": name, "what": what})
        characters = people_found
    for person in characters:
        if not isinstance(person, dict):
            continue
        name = re.sub(r"\s+", " ", str(person.get("name") or "")).strip(" .,\"'")
        what = re.sub(r"\s+", " ", _what(person)).strip()
        words = _key_words(name)
        if not what or not words or name.casefold() in used or not name[0].isupper():
            continue
        if not set(words) & chapter_words:
            continue
        used.add(name.casefold())
        people.append({"name": name, "what": what})
        if len(people) == MAX_PEOPLE:
            break
    return {"summary": summary.strip(), "characters": people}


def _what(person: dict) -> str:
    """Under "what", or under another name the model came up with."""
    texts = _texts(person.get("what"))
    if not texts:
        for key, value in person.items():
            if key != "name":
                texts.extend(_texts(value))
    return " ".join(texts)


def read_recap_answer(answer: str) -> str:
    """The recap in paragraphs. Models are asked for plain text, but some give
    JSON anyway, or an answer that is cut off in the middle."""
    answer = answer[answer.rfind("</think>") + 1:].removeprefix("/think>").strip()
    if re.search(r'[{\[]\s*"', answer) is None:
        pieces = re.split(r"\n\s*\n", answer)
    else:
        data = _load(answer)
        pieces = _texts(data.get("paragraphs") or data.get("recap")) or _cut_off_pieces(answer)
    paragraphs = []
    for piece in pieces:
        piece = " ".join(piece.replace("**", "").split())
        # Titles, and remarks such as "Here is the recap:"
        if piece.startswith("#") or piece.endswith(":") or not re.search(r"[.!?\u2026\"\u201d')]$", piece):
            piece = _full_sentences(piece)
        if piece and not piece.startswith("#") and piece not in paragraphs:
            paragraphs.append(piece)
    return "\n\n".join(paragraphs)


def _full_sentences(text: str) -> str:
    return text[:max(text.rfind("."), text.rfind("!"), text.rfind("?")) + 1]


def _texts(value) -> List[str]:
    """All texts in a piece of JSON, whatever its shape."""
    if isinstance(value, str):
        return [value]
    texts = []
    if isinstance(value, dict):
        value = list(value.values())
    if isinstance(value, list):
        for each in value:
            texts.extend(_texts(each))
    return texts


def read_moments(answer: str, chapters: List[str]) -> List[dict]:
    """The moments that belong to one of the chapters, from lines like
    "12: She dies." with whatever a model puts around the number."""
    moments = []
    for line in answer[answer.rfind("</think>") + 1:].splitlines():
        line = line.replace("**", "").strip()
        match = re.match(r"(?:[-*\u2022]\s*)?(?:\d+[.)]\s+(?=ch|\d))?(?:chapter|ch\.?)?\s*"
                         r"(\d+(?:\.\d+)?)\s*[:.)\u2013\u2014-]+\s*(.+)", line, re.IGNORECASE)
        if match is None or match.group(1) not in chapters:
            continue
        what = " ".join(match.group(2).split())
        moment = {"chapter": match.group(1), "what": what}
        if len(what.split()) >= 3 and moment not in moments:
            moments.append(moment)
    moments.sort(key=lambda moment: ch.key(moment["chapter"]))
    return moments[:MOST_MOMENTS + 4]


def _cut_off_pieces(answer: str) -> List[str]:
    start = answer.find("{", answer.rfind("</think>") + 1)
    if start < 0:
        return []
    start = max(start, answer.find('"paragraphs"', start))
    pieces = []
    for match in re.finditer(r'"((?:[^"\\]|\\.)*)("?)', answer[start:], re.DOTALL):
        try:
            text = json.loads('"' + match.group(1) + '"', strict=False)
        except ValueError:
            continue
        if text in ("paragraphs", "recap"):
            continue
        if not match.group(2):
            # The last one has no end, so stop after its last full sentence
            text = _full_sentences(text)
        pieces.append(text)
    return pieces


def shortened(store: StoryStore, chapters: List[str]) -> str:
    """The first sentence of each chapter, where a part has no recap."""
    sentences = []
    for chapter in chapters:
        summary = store.notes.get(chapter, {}).get("summary") or ""
        sentence = re.split(r"(?<=[.!?])\s", summary.strip())[0]
        if sentence:
            sentences.append(sentence)
    return " ".join(sentences)


def _load(answer: str) -> dict:
    """Some models put words or code marks around the JSON."""
    start = answer.find("{", answer.rfind("</think>") + 1)
    end = answer.rfind("}")
    try:
        data = json.loads(answer[max(0, start):end + 1], strict=False)
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}
