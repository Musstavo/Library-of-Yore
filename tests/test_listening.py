"""Reading chapters out loud: what is read, finding Paradox, and the order in
which clips are made and played. Paradox itself is replaced by a small server."""
import io
import json
import sys
import threading
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from utils import listening


def test_spoken_text():
    assert listening.spoken_text("The lamp burned <i>low</i> &amp; went out.") == "The lamp burned low & went out."
    assert listening.spoken_text("<table><tr><td>Strength</td><td>7</td></tr></table>") == "Strength 7"
    assert listening.spoken_text("one<br>two") == "one two"
    assert listening.spoken_text("* * *") == ""
    assert listening.spoken_text("") == ""


def test_spoken_heading_says_the_number_once():
    assert listening.spoken_heading("Chapter 449 - 449: Rain") == "Chapter 449: Rain"
    assert listening.spoken_heading("Chapter 44 - 449 Men") == "Chapter 44 - 449 Men"


def test_make_script_keeps_block_numbers():
    blocks = [{"kind": "text", "text": "One."}, {"kind": "rule", "text": ""},
              {"kind": "image", "text": "https://x/a.png"}, {"kind": "text", "text": "***"},
              {"kind": "rich", "text": "<ul><li>Two</li></ul>"}]
    assert listening.make_script("Chapter 1", blocks) == [
        (-1, "Chapter 1", N), (0, "One.", N), (4, "Two", N)]


N, D, T = listening.NARRATOR, listening.DIALOGUE, listening.THOUGHTS


@pytest.mark.parametrize("words,parts", [
    ("The rain kept on.", [("The rain kept on.", N)]),
    ("\u201cRun,\u201d he said. \u201cNow!\u201d", [("Run,", D), ("he said.", N), ("Now!", D)]),
    ('"Run!" he said.', [("Run!", D), ("he said.", N)]),
    ('She said, "I know you"', [("She said,", N), ("I know you", D)]),
    ("\u300cWho is there?\u300d", [("Who is there?", D)]),
    ("''Who is there?''", [("Who is there?", D)]),
    # a speech that goes on in the next paragraph has no closing mark
    ("\u201cIt was long ago. I was young.", [("It was long ago. I was young.", D)]),
    # single words and measures belong to the narrator
    ('The so-called "expert" left.', [('The so-called "expert" left.', N)]),
    ("He was 5'10\" tall and angry.", [("He was 5'10\" tall and angry.", N)]),
    ("\u201c\u2026\u201d", []),
    # thoughts
    ("'How does this make any sense?'", [("How does this make any sense?", T)]),
    ("\u2018I don\u2019t like this,\u2019 he thought. \u2018Not at all.\u2019",
     [("I don\u2019t like this,", T), ("he thought.", N), ("Not at all.", T)]),
    ("'The boys' swords are gone!' he thought.", [("The boys' swords are gone!", T), ("he thought.", N)]),
    ("He froze. 'It's him!' \"Who?\" she asked.",
     [("He froze.", N), ("It's him!", T), ("Who?", D), ("she asked.", N)]),
    ("'I was wrong. It isn't over.", [("I was wrong. It isn't over.", T)]),
    ("'Is this the \"hero\"?'", [('Is this the "hero"?', T)]),
    ("\"He yelled 'run!' and I didn't,\" she said.", [("He yelled 'run!' and I didn't,", D), ("she said.", N)]),
    # apostrophes and names aren't thoughts
    ("The boys' swords and the girls' bows weren't there.",
     [("The boys' swords and the girls' bows weren't there.", N)]),
    ("Get 'em, boys' night is over.", [("Get 'em, boys' night is over.", N)]),
    ("'Tis the end of the '90s.", [("'Tis the end of the '90s.", N)]),
    ("'Flame Slash' was his best skill.", [("'Flame Slash' was his best skill.", N)]),
    ("He knew two skills: 'Slash' and 'Burn'.", [("He knew two skills: 'Slash' and 'Burn'.", N)]),
])
def test_split_speech(words, parts):
    assert listening.split_speech(words) == parts


def test_make_script_splits_only_what_is_asked():
    blocks = [{"kind": "text", "text": "&quot;Go &amp; hide!&quot; she <i>said</i>. 'It's too late!'"}]
    whole = "\"Go & hide!\" she said. 'It's too late!'"
    assert listening.make_script("", blocks) == [(0, whole, N)]
    assert listening.make_script("", blocks, (D,)) == [
        (0, "Go & hide!", D), (0, "she said. 'It's too late!'", N)]
    assert listening.make_script("", blocks, (T,)) == [
        (0, '"Go & hide!" she said.', N), (0, "It's too late!", T)]
    # what is said in single quotes inside a speech isn't a thought
    blocks = [{"kind": "text", "text": "\"He yelled 'run!' at me.\""}]
    assert len(listening.make_script("", blocks, (T,))) == 1


def test_voice_label():
    assert listening.voice_label("bm_george") == "George (UK, male)"
    assert listening.voice_label("custom") == "Custom"


def test_mixed_voice():
    assert listening.mixed_voice("af_nicole", "", "Half") == "af_nicole"
    assert listening.mixed_voice("af_nicole", "af_nicole", "Half") == "af_nicole"
    assert listening.mixed_voice("af_nicole", "af_heart", "Half") == "af_nicole,af_heart"
    assert listening.mixed_voice("af_nicole", "af_heart", "Some") == "af_nicole,af_nicole,af_heart"
    assert listening.mixed_voice("af_nicole", "af_heart", "nonsense") == "af_nicole,af_nicole,af_heart"


@pytest.mark.parametrize("value,speed", [
    (1.25, 1.25), ("0.7", 0.7), (None, 0), ("fast", 0), (0, 0), (-1, 0), (9, 2.0), (0.1, 0.5), (float("nan"), 0)])
def test_read_speed(value, speed):
    assert listening.read_speed(value) == speed


def test_speaker_menus():
    pytest.importorskip("PyQt6.QtWidgets", exc_type=ImportError)
    from PyQt6.QtWidgets import QApplication
    from ui.speaker_menus import SAME, SpeakerMenus
    app = QApplication.instance() or QApplication([])
    saved = {}
    narrator = SpeakerMenus("Narrator", "", "v", "n", {"v": "af_nicole", "n_speed": 1.1}, saved.__setitem__)
    thoughts = SpeakerMenus("Thoughts", "", "t", "t", {}, saved.__setitem__, can_be_same=True)
    assert narrator.reader() == ("af_nicole", 1.1)
    assert narrator.button.text().startswith("Narrator: Nicole 1.1\u00d7")
    assert thoughts.reader(narrator.reader()) == ("af_nicole", 1.1)
    assert thoughts.button.text().startswith("Thoughts: same")
    assert not thoughts.mix_menu.isEnabled()

    def choose(menu, text):
        for action in menu.actions():
            if action.text() == text:
                action.trigger()
                return
        raise AssertionError(text)
    thoughts.show_voices(["af_heart", "am_puck"])
    choose(thoughts.speed_menu, "0.5\u00d7")
    assert thoughts.reader(narrator.reader()) == ("af_nicole", 0.5)
    choose(thoughts.voice_menu, "Puck (US, male)")
    choose(thoughts.mix_menu, "Heart (US, female)")
    choose(thoughts.mix_menu, "Half")
    assert thoughts.reader(narrator.reader()) == ("am_puck,af_heart", 0.5)
    assert thoughts.button.text().startswith("Thoughts: Puck + Heart 0.5\u00d7")
    assert saved == {"t": "am_puck", "t_mix": "af_heart", "t_mix_amount": "Half", "t_speed": 0.5}
    choose(thoughts.speed_menu, SAME)
    choose(thoughts.voice_menu, SAME)
    assert thoughts.reader(narrator.reader()) == narrator.reader()
    del app


def test_find_paradox(tmp_path, monkeypatch):
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    assert listening.find_paradox() is None
    folder = tmp_path / "Paradox"
    (folder / "server").mkdir(parents=True)
    (folder / "server" / "server.py").write_text("", encoding="utf-8")
    assert listening.find_paradox() is None      # not set up yet
    python = folder / ".venv" / "bin" / "python"
    if sys.platform == "win32":
        python = folder / ".venv" / "Scripts" / "python.exe"
    python.parent.mkdir(parents=True)
    python.write_text("", encoding="utf-8")
    assert listening.find_paradox() == folder
    assert listening.find_paradox(str(tmp_path / "gone")) == folder


def make_wave(samples):
    """A quiet clip whose length tells which text it was made from."""
    file = io.BytesIO()
    with wave.open(file, "wb") as clip:
        clip.setnchannels(1)
        clip.setsampwidth(2)
        clip.setframerate(24000)
        clip.writeframes(bytes(2 * samples))
    return file.getvalue()


class FakeSink:
    """A sound card that plays at once whatever it gets, unless held."""

    def __init__(self):
        self.taken = 0
        self.hold = False

    def setBufferSize(self, size):
        pass

    def start(self):
        return self

    def error(self):
        return None

    def bytesFree(self):
        return 0 if self.hold else 4096

    def write(self, data):
        self.taken += len(data)
        return len(data)

    def processedUSecs(self):
        return self.taken * 1000000 // 96000

    def reset(self):
        pass

    def deleteLater(self):
        pass

    def suspend(self):
        pass

    def resume(self):
        pass


class FakeParadox(BaseHTTPRequestHandler):
    service = "paradox"
    orders = []
    speeds = []

    def answer(self, code, data):
        self.send_response(code)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/voices":
            self.answer(200, json.dumps({"flat": ["af_heart"]}).encode())
        else:
            self.answer(200, json.dumps({"service": self.service, "model_ready": True}).encode())

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.orders.append((body["text"], body["voice"]))
        self.speeds.append(body["speed"])
        if body["text"] == "silent":
            self.answer(500, json.dumps({"error": "nothing speakable in this text"}).encode())
        else:
            self.answer(200, make_wave(len(body["text"])))

    def log_message(self, *args):
        pass


@pytest.fixture
def listener(monkeypatch):
    pytest.importorskip("PyQt6.QtMultimedia", exc_type=ImportError)
    from PyQt6.QtWidgets import QApplication
    from ui.listener import Listener
    app = QApplication.instance() or QApplication([])
    FakeParadox.orders = []
    FakeParadox.speeds = []
    FakeParadox.service = "paradox"
    server = ThreadingHTTPServer(("127.0.0.1", 0), FakeParadox)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    listener = Listener(server.server_address[1], ("af_heart", 1.0))
    listener.app = app
    listener.heard = []
    listener.problems = []
    listener.sinks = []
    listener.hold = False
    listener.failed.connect(listener.problems.append)
    listener.reading.connect(listener.heard.append)

    def make_sink(layout):
        sink = FakeSink()
        listener.sinks.append(sink)
        return sink
    monkeypatch.setattr(listener, "_make_sink", make_sink)
    yield listener
    listener.close()
    server.shutdown()


def wait_until(listener, condition):
    from PyQt6.QtTest import QTest
    for _ in range(200):
        if condition():
            return True
        QTest.qWait(20)
    return False


def test_reads_in_order_and_skips_silence(listener):
    done = []
    listener.finished.connect(lambda: done.append(True))
    listener.start([(-1, "title", N), (0, "one", N), (1, "silent", N), (2, "two", N)])
    assert wait_until(listener, lambda: done)
    assert listener.heard == [-1, 0, 2]
    texts = []
    for text, _ in FakeParadox.orders:
        texts.append(text)
    assert texts == ["title", "one", "silent", "two"]
    # one stream, with a short pause after each paragraph
    assert len(listener.sinks) == 1
    assert listener.sinks[0].taken == 4 * (len("title") + len("one") + len("two") + 3 * 6000)


def test_starts_at_a_block_and_makes_only_a_few_clips_ahead(listener):
    script = []
    for number in range(20):
        script.append((number, f"line {number}", N))
    listener.start(script, 5)
    listener.set_paused(True)
    from PyQt6.QtTest import QTest
    QTest.qWait(600)
    texts = []
    for text, _ in FakeParadox.orders:
        texts.append(text)
    assert texts == ["line 5", "line 6", "line 7", "line 8", "line 9", "line 10"]


def test_new_voice_repeats_the_paragraph(listener):
    long_text = "word " * 400
    listener.start([(0, long_text, N), (1, long_text, N)])
    assert wait_until(listener, lambda: listener.heard)
    first = listener.heard[-1]
    listener.set_readers(("bm_george", 1.0), {})
    assert wait_until(listener, lambda: len(listener.sinks) == 2 and len(listener.heard) >= 2)
    assert (long_text, "bm_george") in FakeParadox.orders
    assert first in listener.heard[1:]


def test_sound_goes_to_both_ears():
    pytest.importorskip("PyQt6.QtMultimedia", exc_type=ImportError)
    from ui.listener import _both_ears
    assert _both_ears(b"\x01\x02\x03\x04") == b"\x01\x02\x01\x02\x03\x04\x03\x04"
    assert _both_ears(b"") == b""


def test_dialogue_has_its_own_voice(listener):
    done = []
    listener.finished.connect(lambda: done.append(True))
    listener.others = {D: ("am_puck", 0.8)}
    listener.narrator = ("af_heart", 1.2)
    listener.start([(0, "she said", N), (0, "go", D), (1, "one", N)])
    assert wait_until(listener, lambda: done)
    assert FakeParadox.speeds == [1.2, 0.8, 1.2]
    assert FakeParadox.orders == [("she said", "af_heart"), ("go", "am_puck"), ("one", "af_heart")]
    assert listener.heard == [0, 1]   # a paragraph is marked once


def test_next_chapter_is_made_early(listener):
    done = []
    listener.finished.connect(lambda: done.append(True))
    following = [(-1, "title", N), (0, "next", N)]
    listener.start([(0, "one", N)])
    listener.prepare(following)
    assert wait_until(listener, lambda: done)
    assert len(FakeParadox.orders) == 3
    listener.start(list(following))
    assert wait_until(listener, lambda: len(done) == 2)
    assert listener.heard == [0, -1, 0]
    assert len(FakeParadox.orders) == 3   # nothing was made twice


def test_silence_between_voices_is_cut():
    pytest.importorskip("PyQt6.QtMultimedia", exc_type=ImportError)
    from array import array
    from ui.listener import _cut_silence
    sound = array("h", [0] * 100 + [5000] * 10 + [0] * 100).tobytes()
    assert len(_cut_silence(sound, 5, True, True)) == 2 * 20
    assert len(_cut_silence(sound, 5, False, True)) == 2 * 115
    assert _cut_silence(sound, 5, False, False) == sound


def test_loud_and_quiet_voices_become_alike():
    pytest.importorskip("PyQt6.QtMultimedia", exc_type=ImportError)
    from array import array
    from ui import listener as module
    loud = array("h", [4500, -4500] * 800).tobytes()
    evened = array("h", module._louder(loud, module._gain_for(loud)))
    assert abs(max(evened) - module.LOUDNESS) <= 1
    assert module._gain_for(bytes(3200)) == 1.0
    assert max(array("h", module._louder(array("h", [30000]).tobytes(), 1.5))) == 32767


def test_broken_sound_is_explained(listener, monkeypatch):
    monkeypatch.setitem(globals(), "make_wave", lambda samples: b"not a wave file")
    listener.start([(0, "one", N)])
    assert wait_until(listener, lambda: listener.problems)
    assert not listener.active


def test_another_program_on_the_port_is_explained(listener):
    FakeParadox.service = "something else"
    listener.start([(0, "one", N)])
    assert wait_until(listener, lambda: listener.problems)
    assert "Another program" in listener.problems[0]
    assert not listener.active
