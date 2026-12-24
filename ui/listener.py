"""Plays a chapter out loud with the voice of a local Paradox server.

Each paragraph is its own sound clip. The next ones are made while the current
one plays, so reading starts quickly. The clips are written one after another
into a single sound stream, so there are no gaps between them.
"""
import io
import json
import math
import wave
from array import array

from PyQt6.QtCore import QByteArray, QObject, QProcess, QTimer, QUrl, pyqtSignal
from PyQt6.QtMultimedia import QAudio, QAudioFormat, QAudioSink, QMediaDevices
from PyQt6.QtNetwork import QNetworkAccessManager, QNetworkProxy, QNetworkReply, QNetworkRequest

from config import LOGS_DIR
from utils import listening

CLIPS_AHEAD = 6
CHECK_MS = 1000
START_LIMIT = 180         # seconds to wait for the server and its model
CLIP_LIMIT_MS = 120000
FEED_MS = 40              # how often sound is handed to the sound card
BUFFER_SECONDS = 0.3
PAUSE_SECONDS = 0.25      # silence after a paragraph
CHANGE_SECONDS = 0.12     # and between two voices in one
EDGE_SECONDS = 0.05       # kept when the silence around a voice is cut off
LOUDNESS = 2700           # two voices are brought to this average level
QUIET = 200               # samples below this are silence (the loudest is 32767)


class Listener(QObject):
    """Reads one chapter at a time."""

    reading = pyqtSignal(int)          # block number, or listening.HEADING
    finished = pyqtSignal()            # the chapter has been read
    status = pyqtSignal(str)
    failed = pyqtSignal(str)
    paradox_missing = pyqtSignal()
    voices_found = pyqtSignal(list)

    def __init__(self, port: int, narrator: tuple, parent=None):
        super().__init__(parent)
        self.address = f"http://127.0.0.1:{port}"
        self.port = port
        self.narrator = narrator   # (voice, speed)
        self.others = {}           # the same for dialogue and thoughts, if someone else reads them
        self.folder = None
        self.script = []           # (block number, words, who says them)
        self.block = None          # the block that is heard now
        self.place = 0             # what is heard now
        self.next_place = 0        # what goes into the stream next
        self.clips = {}            # place -> sound, b"" for nothing to play
        self.upcoming = []         # the next chapter's script, if it is known
        self.early = {}            # its first clips, like self.clips
        self.requests = {}         # (is it for the next chapter, place) -> QNetworkReply
        self.active = False
        self.paused = False
        self.said = ""             # the last status sent
        self.ready = False
        self.waited = 0
        self.process = None
        self.log = None

        self.network = QNetworkAccessManager(self)
        self.network.setProxy(QNetworkProxy(QNetworkProxy.ProxyType.NoProxy))
        self.sink = None           # the open sound stream
        self.stream = None         # where its sound is written
        self.waiting = b""         # sound that didn't fit yet
        self.gain = 1.0            # how much louder to make it
        self.written = 0           # bytes written so far
        self.starts = []           # (bytes before it, place) of clips not heard yet
        self.ending = 0            # milliseconds since the last sound was written
        self.bytes_per_second = 1
        self.sample_bytes = 2
        self.feed_timer = QTimer(self)
        self.feed_timer.setInterval(FEED_MS)
        self.feed_timer.timeout.connect(self._feed)
        self.check_timer = QTimer(self)
        self.check_timer.setSingleShot(True)
        self.check_timer.timeout.connect(self._check_server)

    # Controls

    def start(self, script: list, block: int = None):
        """Read a script, from a block number if given."""
        clips = {}
        if script and script == self.upcoming:
            clips = self.early
            self.upcoming = []
            self.early = {}
        self.clear()
        self.clips = clips
        self.script = script
        self.place = self._place_of(block)
        self.next_place = self.place
        self.active = True
        self.paused = False
        self.said = ""
        if self.ready:
            self._continue()
        else:
            self.waited = 0
            self._say("Looking for the voice\u2026")
            self._check_server()

    def prepare(self, script: list):
        """Make the first clips of the next chapter while this one is read."""
        if script == self.upcoming:
            return
        self.upcoming = script
        self.early = {}
        if self.active and self.ready:
            self._order_clips()

    def clear(self):
        """Drop the current chapter. The server keeps running."""
        self.active = False
        self._drop_clips()
        self._close_stream()

    def jump(self, block: int):
        if self.active:
            self.start(self.script, block)

    def set_paused(self, paused: bool):
        self.paused = paused
        if not self.active or not self.ready:
            return
        if self.sink is not None:
            if paused:
                self.sink.suspend()
            else:
                self.sink.resume()
        self._say("Paused" if paused else "Reading")
        if not paused:
            self._continue()

    def set_readers(self, narrator: tuple, others: dict):
        """Who reads, each as (voice, speed)."""
        self.narrator = narrator
        self.others = others
        self.early = {}
        self._speak_again()

    def close(self):
        """Stop, and stop the server if it was started here."""
        self.clear()
        self.check_timer.stop()
        self.ready = False
        if self.process is not None:
            self.process.finished.disconnect(self._server_ended)
            self.process.terminate()
            if not self.process.waitForFinished(3000):
                self.process.kill()
                self.process.waitForFinished(2000)
            self.process = None

    def current_block(self) -> int:
        return self.script[self.place][0]

    def _place_of(self, block) -> int:
        if block is None:
            return 0
        for place, entry in enumerate(self.script):
            if entry[0] >= block:
                return place
        return max(0, len(self.script) - 1)

    def _speak_again(self):
        """Repeat the current paragraph with a new voice or speed."""
        if not self.active:
            return
        self.next_place = self.place
        self._drop_clips()
        self._close_stream()
        if self.ready:
            self._continue()

    def _drop_clips(self):
        requests = self.requests
        self.requests = {}
        self.clips = {}
        for reply in requests.values():
            reply.abort()

    # Server

    def _check_server(self):
        if not self.active:
            return
        request = QNetworkRequest(QUrl(self.address + "/health"))
        request.setTransferTimeout(5000)
        reply = self.network.get(request)
        reply.finished.connect(lambda: self._server_checked(reply))

    def _server_checked(self, reply):
        failed = reply.error() != QNetworkReply.NetworkError.NoError
        answer = _read_json(reply)
        reply.deleteLater()
        if not self.active or self.ready:
            return
        if not failed and answer.get("service") != "paradox":
            self._fail(f"Another program is using port {self.port}, so Paradox can't.")
            return
        if answer.get("error"):
            self._fail("Paradox couldn't load its voice model: " + str(answer["error"]))
            return
        if answer.get("model_ready"):
            self.ready = True
            self._ask_voices()
            self._continue()
            return
        if failed and self.process is None and not self._start_server():
            self.clear()
            self.paradox_missing.emit()
            return
        self.waited += 1
        if self.waited > START_LIMIT:
            self._fail("Paradox is taking too long to start." + self._log_hint())
            return
        self._say("Loading the voice\u2026")
        self.check_timer.start(CHECK_MS)

    def _start_server(self) -> bool:
        if self.folder is None:
            return False
        command = listening.server_command(self.folder)
        if command is None:
            return False
        self.log = LOGS_DIR / "paradox.log"
        self.process = QProcess(self)
        self.process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.process.setStandardOutputFile(str(self.log))
        self.process.setWorkingDirectory(str(self.folder))
        self.process.finished.connect(self._server_ended)
        self.process.start(command[0], [command[1], "--port", str(self.port), "--format", "wav"])
        return True

    def _server_ended(self):
        self.process = None
        self.ready = False
        if self.active:
            self._fail("Paradox stopped unexpectedly." + self._log_hint())

    def _log_hint(self) -> str:
        if self.log is None:
            return ""
        return f" Its messages are in {self.log}"

    def _ask_voices(self):
        reply = self.network.get(QNetworkRequest(QUrl(self.address + "/voices")))

        def answered():
            voices = _read_json(reply).get("flat")
            reply.deleteLater()
            if isinstance(voices, list):
                self.voices_found.emit(voices)
        reply.finished.connect(answered)

    # Clips

    def _continue(self):
        """Order the next clips, and get the ones that are here playing."""
        if not self.active:
            return
        self._order_clips()
        self._feed()
        if self.active and not self.feed_timer.isActive():
            self.feed_timer.start()

    def _order_clips(self):
        """One at a time and in order. The server makes one clip at a time, so
        several requests would only race for the next place."""
        if self.requests:
            return
        last = self.next_place + CLIPS_AHEAD
        for place in range(self.next_place, min(last, len(self.script))):
            if place not in self.clips:
                self._order_clip(False, place)
                return
        if last < len(self.script):
            return
        for place in range(min(CLIPS_AHEAD, len(self.upcoming))):
            if place not in self.early:
                self._order_clip(True, place)
                return

    def _order_clip(self, is_early: bool, place: int):
        script = self.upcoming if is_early else self.script
        _, words, kind = script[place]
        voice, speed = self.others.get(kind, self.narrator)
        request = QNetworkRequest(QUrl(self.address + "/tts"))
        request.setHeader(QNetworkRequest.KnownHeaders.ContentTypeHeader, "application/json")
        request.setTransferTimeout(CLIP_LIMIT_MS)
        body = {"text": words, "voice": voice, "speed": speed, "format": "wav"}
        reply = self.network.post(request, QByteArray(json.dumps(body).encode("utf-8")))
        self.requests[(is_early, place)] = reply
        reply.finished.connect(lambda: self._clip_arrived(is_early, script, place, reply))

    def _clip_arrived(self, is_early: bool, script: list, place: int, reply):
        # Clips ordered before a jump or a new voice are no longer wanted
        wanted = self.requests.get((is_early, place)) is reply
        if wanted:
            del self.requests[(is_early, place)]
        error = reply.error()
        data = bytes(reply.readAll())
        message = reply.errorString()
        reply.deleteLater()
        if not wanted:
            return
        clips = self.clips
        if is_early:
            clips = self.early
            if script is not self.upcoming:
                self._continue()
                return
        if error == QNetworkReply.NetworkError.NoError:
            clips[place] = data
        else:
            try:
                message = json.loads(data.decode("utf-8")).get("error", message)
            except (ValueError, AttributeError):
                pass
            if "nothing speakable" not in message:
                if is_early:
                    self.upcoming = []   # it's tried again in that chapter
                    return
                self._fail("Paradox couldn't read this paragraph: " + message)
                return
            clips[place] = b""
        self._continue()

    # Sound

    def _feed(self):
        """Write as much sound as fits, and follow what is being heard."""
        if not self.active or self.paused:
            return
        while True:
            if not self.waiting and not self._take_clip():
                break
            size = min(self.sink.bytesFree(), len(self.waiting))
            size -= size % self.sample_bytes
            if size <= 0:
                break
            sent = self.stream.write(_louder(self.waiting[:size], self.gain))
            if sent <= 0:
                break
            self.waiting = self.waiting[sent:]
            self.written += sent
        self._follow()

    def _take_clip(self) -> bool:
        """Get the next clip ready to be written. False if it isn't here yet."""
        while self.clips.get(self.next_place) == b"":
            del self.clips[self.next_place]
            self.next_place += 1
        sound = self.clips.pop(self.next_place, None)
        if sound is None:
            return False
        try:
            with wave.open(io.BytesIO(sound)) as clip:
                rate = clip.getframerate()
                channels = clip.getnchannels()
                width = clip.getsampwidth()
                samples = clip.readframes(clip.getnframes())
        except (wave.Error, EOFError):
            width = 0
        if width != 2:
            self._fail("Paradox sent sound this app can't play.")
            return False
        # Two voices in one paragraph belong closer together than paragraphs
        goes_on = self._same_block(self.next_place, self.next_place + 1)
        self.gain = 1.0
        if self.others:
            self.gain = _gain_for(samples)
        if channels == 1:
            samples = _cut_silence(samples, int(rate * EDGE_SECONDS),
                                   self._same_block(self.next_place, self.next_place - 1), goes_on)
            samples = _both_ears(samples)
            channels = 2
        if self.sink is None and not self._open_stream(rate, channels):
            return False
        pause = CHANGE_SECONDS if goes_on else PAUSE_SECONDS
        silence = int(rate * pause) * self.sample_bytes
        self.waiting = samples + bytes(silence)
        self.starts.append((self.written, self.next_place))
        self.next_place += 1
        self._order_clips()
        return True

    def _same_block(self, place: int, other: int) -> bool:
        if other < 0 or other >= len(self.script):
            return False
        return self.script[place][0] == self.script[other][0]

    def _open_stream(self, rate: int, channels: int) -> bool:
        layout = QAudioFormat()
        layout.setSampleRate(rate)
        # Sets the number of channels, and which one is left and right
        layout.setChannelConfig(QAudioFormat.defaultChannelConfigForChannelCount(channels))
        layout.setSampleFormat(QAudioFormat.SampleFormat.Int16)
        self.sample_bytes = 2 * channels
        self.bytes_per_second = rate * self.sample_bytes
        self.sink = self._make_sink(layout)
        self.sink.setBufferSize(int(rate * BUFFER_SECONDS) * self.sample_bytes)
        self.stream = self.sink.start()
        if self.stream is None or self.sink.error() == QAudio.Error.OpenError:
            self._fail("The sound couldn't be played. Check that a sound output is connected.")
            return False
        return True

    def _make_sink(self, layout):
        return QAudioSink(QMediaDevices.defaultAudioOutput(), layout, self)

    def _close_stream(self):
        self.feed_timer.stop()
        self.waiting = b""
        self.written = 0
        self.starts = []
        self.ending = 0
        self.block = None
        if self.sink is not None:
            self.sink.reset()
            self.sink.deleteLater()
        self.sink = None
        self.stream = None

    def _follow(self):
        """Tell which paragraph is heard now, and notice the end."""
        if not self.active:
            return
        heard = 0
        if self.sink is not None:
            heard = self.sink.processedUSecs() * self.bytes_per_second // 1000000
        while self.starts and heard >= self.starts[0][0]:
            self.place = self.starts.pop(0)[1]
            if self.script[self.place][0] != self.block:
                self.block = self.script[self.place][0]
                self.reading.emit(self.block)
            self._say("Reading")
        # The time is rounded, so the last few bytes may never be counted
        if self.waiting or self.starts or heard < self.written - self.bytes_per_second // 100:
            return
        if self.next_place < len(self.script):
            self._say("Preparing\u2026")
            return
        # Let the sound card play its last bit before going on
        self.ending += FEED_MS
        if self.ending > BUFFER_SECONDS * 1000 + 200:
            self.clear()
            self.finished.emit()

    def _say(self, text: str):
        if text != self.said:
            self.said = text
            self.status.emit(text)

    def _fail(self, message: str):
        self.clear()
        self.ready = False
        self.failed.emit(message)


def _cut_silence(samples: bytes, edge: int, at_start: bool, at_end: bool) -> bytes:
    """The clip without the silence before and after the voice."""
    sound = array("h", samples)
    first = 0
    last = len(sound)
    if at_start:
        while first < last and abs(sound[first]) < QUIET:
            first += 1
        first = max(0, first - edge)
    if at_end:
        while last > first and abs(sound[last - 1]) < QUIET:
            last -= 1
        last = min(len(sound), last + edge)
    return sound[first:last].tobytes()


def _gain_for(samples: bytes) -> float:
    """What brings a clip to the usual loudness. Some voices are much louder
    than others. A part of the samples is enough to tell."""
    total = 0
    count = 0
    for sample in array("h", samples)[::16]:
        if abs(sample) >= QUIET:
            total += sample * sample
            count += 1
    if count == 0:
        return 1.0
    return max(0.5, min(1.5, LOUDNESS / math.sqrt(total / count)))


def _louder(samples: bytes, gain: float) -> bytes:
    if gain == 1.0:
        return samples
    sound = array("h", samples)
    for i in range(len(sound)):
        sound[i] = max(-32768, min(32767, int(sound[i] * gain)))
    return sound.tobytes()


def _both_ears(samples: bytes) -> bytes:
    """One channel copied to left and right. Some systems play a sound with a
    single channel on the left side only."""
    one = array("h", samples)
    two = array("h", bytes(2 * len(samples)))
    two[0::2] = one
    two[1::2] = one
    return two.tobytes()


def _read_json(reply) -> dict:
    try:
        data = json.loads(bytes(reply.readAll()).decode("utf-8"))
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}
