"""The menu that chooses a voice, what is mixed into it, and its speed.

The reader has one each for the narrator, the dialogue and the thoughts.
"""
from PyQt6.QtCore import QObject, pyqtSignal
from PyQt6.QtGui import QAction, QActionGroup
from PyQt6.QtWidgets import QMenu, QToolButton

from utils import listening

SAME = "Same as narrator"


class SpeakerMenus(QObject):
    """A toolbar button that shows the choice and opens the menus."""

    changed = pyqtSignal()

    def __init__(self, title: str, tip: str, voice_key: str, prefix: str, cfg: dict, save, parent=None,
                 can_be_same: bool = False):
        super().__init__(parent)
        self.title = title
        self.save = save
        self.can_be_same = can_be_same
        # The settings' names
        self.keys = {"voice": voice_key, "mix": prefix + "_mix",
                     "amount": prefix + "_mix_amount", "speed": prefix + "_speed"}
        self.voice = str(cfg.get(self.keys["voice"]) or "")   # "" for the same as the narrator
        if not self.voice and not can_be_same:
            self.voice = listening.DEFAULT_VOICE
        self.mix = str(cfg.get(self.keys["mix"]) or "")
        self.amount = str(cfg.get(self.keys["amount"]) or "")
        if self.amount not in listening.MIX_AMOUNTS:
            self.amount = listening.DEFAULT_MIX_AMOUNT
        self.speed = listening.read_speed(cfg.get(self.keys["speed"]))   # 0 for the same
        if not self.speed and not can_be_same:
            self.speed = 1.0

        self.button = QToolButton()
        self.button.setToolTip(tip)
        self.button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.menu = QMenu(self.button)
        self.voice_menu = self.menu.addMenu("Voice")
        self.mix_menu = self.menu.addMenu("Mix")
        self.speed_menu = self.menu.addMenu("Speed")
        self.button.setMenu(self.menu)
        known = []
        for voice in (self.voice, self.mix):
            if voice and voice not in known:
                known.append(voice)
        self.show_voices(known)
        self._fill_speeds()

    def show_voices(self, voices: list):
        """Fill the menus, once Paradox has told which voices it has."""
        menu = self.voice_menu
        menu.clear()
        group = QActionGroup(menu)
        if self.can_be_same:
            self._add_choice(menu, group, SAME, not self.voice, lambda: self._choose("voice", ""))
            menu.addSeparator()
        for voice in voices:
            self._add_choice(menu, group, listening.voice_label(voice), voice == self.voice,
                             lambda chosen=voice: self._choose("voice", chosen))

        menu = self.mix_menu
        menu.clear()
        group = QActionGroup(menu)
        amounts = QActionGroup(menu)
        self._add_choice(menu, group, "Nothing", not self.mix, lambda: self._choose("mix", ""))
        menu.addSeparator()
        for amount in listening.MIX_AMOUNTS:
            self._add_choice(menu, amounts, amount, amount == self.amount,
                             lambda chosen=amount: self._choose("amount", chosen))
        menu.addSeparator()
        for voice in voices:
            self._add_choice(menu, group, listening.voice_label(voice), voice == self.mix,
                             lambda chosen=voice: self._choose("mix", chosen))
        self._show_choice()

    def reader(self, narrator: tuple = None) -> tuple:
        """(voice for Paradox, speed). The narrator's fill in for "the same"."""
        voice = listening.mixed_voice(self.voice, self.mix, self.amount)
        speed = self.speed
        if not self.voice:
            voice = narrator[0]
        if not speed:
            speed = narrator[1]
        return voice, speed

    def _fill_speeds(self):
        menu = self.speed_menu
        group = QActionGroup(menu)
        if self.can_be_same:
            self._add_choice(menu, group, SAME, not self.speed, lambda: self._choose("speed", 0))
            menu.addSeparator()
        for speed in listening.SPEEDS:
            self._add_choice(menu, group, f"{speed:g}\u00d7", speed == self.speed,
                             lambda chosen=speed: self._choose("speed", chosen))

    def _choose(self, what: str, value):
        setattr(self, what, value)
        self.save(self.keys[what], value)
        self._show_choice()
        self.changed.emit()

    def _show_choice(self):
        """For example "Narrator: Nicole + Heart 1.2x"."""
        # The narrator's mix comes with the narrator's voice
        self.mix_menu.setEnabled(bool(self.voice))
        text = "same"
        if self.voice:
            text = _first_name(self.voice)
            if self.mix and self.mix != self.voice:
                text += " + " + _first_name(self.mix)
        if self.speed and (self.can_be_same or self.speed != 1):
            text += f" {self.speed:g}\u00d7"
        self.button.setText(f"{self.title}: {text} \u25be")

    def _add_choice(self, menu, group, text: str, is_chosen: bool, slot):
        action = QAction(text, menu)
        action.setCheckable(True)
        action.setChecked(is_chosen)
        action.triggered.connect(lambda checked=False: slot())
        group.addAction(action)
        menu.addAction(action)


def _first_name(voice: str) -> str:
    return listening.voice_label(voice).split(" (")[0]
