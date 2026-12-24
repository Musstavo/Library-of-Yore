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
    assert listening.make_script("Chapter 1", blocks) == [(-1, "Chapter 1"), (0, "One."), (4, "Two")]


def test_voice_label():
    assert listening.voice_label("bm_george") == "George (UK, male)"
    assert listening.voice_label("custom") == "Custom"


def test_mixed_voice():
    assert listening.mixed_voice("af_nicole", "", "Half") == "af_nicole"
    assert listening.mixed_voice("af_nicole", "af_nicole", "Half") == "af_nicole"
    assert listening.mixed_voice("af_nicole", "af_heart", "Half") == "af_nicole,af_heart"
    assert listening.mixed_voice("af_nicole", "af_heart", "Some") == "af_nicole,af_nicole,af_heart"
    assert listening.mixed_voice("af_nicole", "af_heart", "nonsense") == "af_nicole,af_nicole,af_heart"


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
    FakeParadox.service = "paradox"
    server = ThreadingHTTPServer(("127.0.0.1", 0), FakeParadox)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    listener = Listener(server.server_address[1], "af_heart", 1.0)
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
    listener.start([(-1, "title"), (0, "one"), (1, "silent"), (2, "two")])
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
        script.append((number, f"line {number}"))
    listener.start(script, 5)
    listener.set_paused(True)
    from PyQt6.QtTest import QTest
    QTest.qWait(600)
    texts = []
    for text, _ in FakeParadox.orders:
        texts.append(text)
    assert texts == ["line 5", "line 6", "line 7"]


def test_new_voice_repeats_the_paragraph(listener):
    long_text = "word " * 400
    listener.start([(0, long_text), (1, long_text)])
    assert wait_until(listener, lambda: listener.heard)
    first = listener.heard[-1]
    listener.set_voice("bm_george")
    assert wait_until(listener, lambda: len(listener.sinks) == 2 and len(listener.heard) >= 2)
    assert (long_text, "bm_george") in FakeParadox.orders
    assert first in listener.heard[1:]


def test_sound_goes_to_both_ears():
    pytest.importorskip("PyQt6.QtMultimedia", exc_type=ImportError)
    from ui.listener import _both_ears
    assert _both_ears(b"\x01\x02\x03\x04") == b"\x01\x02\x01\x02\x03\x04\x03\x04"
    assert _both_ears(b"") == b""


def test_broken_sound_is_explained(listener, monkeypatch):
    monkeypatch.setitem(globals(), "make_wave", lambda samples: b"not a wave file")
    listener.start([(0, "one")])
    assert wait_until(listener, lambda: listener.problems)
    assert not listener.active


def test_another_program_on_the_port_is_explained(listener):
    FakeParadox.service = "something else"
    listener.start([(0, "one")])
    assert wait_until(listener, lambda: listener.problems)
    assert "Another program" in listener.problems[0]
    assert not listener.active
