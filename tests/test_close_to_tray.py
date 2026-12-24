"""File -> Keep Running in Tray When Closed."""
import pytest

pytest.importorskip("PyQt6")

import config


class FakeTray:
    def showMessage(self, *args):
        pass

    def hide(self):
        pass


@pytest.fixture
def make_window(monkeypatch):
    from PyQt6.QtWidgets import QApplication
    import api_server
    import ui.main_window as mw

    app = QApplication.instance() or QApplication([])
    quits = []
    windows = []

    def fake_setup_tray(self):
        self.tray_icon = FakeTray()
        self._tray_available = True

    monkeypatch.setenv("LIBRARYOFYORE_NO_STARTUP_PROMPT", "1")
    monkeypatch.setattr(api_server, "start", lambda: None)
    # Otherwise the API would keep calling these windows in later tests
    monkeypatch.setattr(api_server, "set_progress_callback", lambda fn: None)
    monkeypatch.setattr(api_server, "set_added_callback", lambda fn: None)
    monkeypatch.setattr(mw.MainWindow, "_setup_tray", fake_setup_tray)
    monkeypatch.setattr(mw.MainWindow, "_start_site_refresh", lambda self, manual=False: None)
    monkeypatch.setattr(mw.MainWindow, "_maybe_check_updates", lambda self: None)
    monkeypatch.setattr(mw.QApplication, "quit", lambda: quits.append(True))

    def make():
        window = mw.MainWindow(start_minimized=True)
        window.quits = quits
        windows.append(window)
        return window

    yield make

    for window in windows:
        window._force_quit = True
        window.close()
    cfg = config.load_config()
    cfg["close_to_tray"] = True
    config.save_config(cfg)
    app.processEvents()


def test_closing_hides_to_tray_by_default(make_window):
    window = make_window()
    assert window.close_to_tray_action.isChecked()
    window.show()
    window.close()
    assert not window.isVisible()
    assert window.quits == []


def test_closing_quits_when_turned_off(make_window):
    window = make_window()
    window.close_to_tray_action.setChecked(False)
    window.show()
    window.close()
    assert window.quits == [True]


def test_choice_is_remembered(make_window):
    window = make_window()
    window.close_to_tray_action.setChecked(False)
    assert config.load_config()["close_to_tray"] is False
    assert not make_window().close_to_tray_action.isChecked()


def test_option_is_hidden_without_a_tray(make_window, monkeypatch):
    import ui.main_window as mw
    monkeypatch.setattr(mw.MainWindow, "_setup_tray", lambda self: None)
    window = make_window()
    assert not window.close_to_tray_action.isVisible()
    window.show()
    window.close()
    assert window.quits == [True]
