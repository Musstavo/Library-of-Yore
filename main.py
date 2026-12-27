"""Entry point for LibraryOfYore desktop application."""
import sys
import os
import traceback

# Ensure bundled resources are found when running from PyInstaller
if getattr(sys, "frozen", False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

os.environ.setdefault("LIBRARYOFYORE_BASE", BASE_DIR)


def restore_library_path() -> None:
    """Give programs started by the packaged Linux app their normal libraries.

    PyInstaller points LD_LIBRARY_PATH at the app's own bundled libraries.
    Every program the app starts inherits that, so the web browser could load
    the wrong ones and fail to open. The app has already loaded what it needs.
    """
    if not getattr(sys, "frozen", False) or not sys.platform.startswith("linux"):
        return
    original = os.environ.pop("LD_LIBRARY_PATH_ORIG", None)
    if original is not None:
        os.environ["LD_LIBRARY_PATH"] = original
    else:
        os.environ.pop("LD_LIBRARY_PATH", None)


restore_library_path()

# Crash log path — written next to the exe so it's easy to find
CRASH_LOG = os.path.join(BASE_DIR, "crash_log.txt")

# Name of the local socket used to keep only one copy of the app running.
SINGLE_INSTANCE_NAME = "LibraryOfYore-single-instance"


def running_app_version(timeout: float = 1.5):
    """The version of the Library of Yore already running, read from its
    local extension API (every version since 2.0 answers /health), or None
    if it can't be asked."""
    import json
    import urllib.request
    try:
        with urllib.request.urlopen("http://127.0.0.1:7337/health", timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return str(data.get("version") or "") or None
    except Exception:
        return None


def _acquire_single_instance():
    """Return (server, is_primary, other_version).

    A second launch does not open a second window (two windows would share the
    same library file and fight over the extension API's port). Instead it
    asks the copy that is already running to show its window and then exits.
    If the running copy is a DIFFERENT version (an upgrade started while the
    old version sat in the tray), it is not brought forward: other_version
    says which version it is, so the new copy can tell the user to quit it.
    Before 2.4.0 the old window silently came back and the upgrade seemed to
    do nothing. ``server`` is the QLocalServer the primary copy must keep
    alive; it is None when QtNetwork is unavailable or the socket couldn't be
    created.
    """
    try:
        from PyQt6.QtNetwork import QLocalServer, QLocalSocket
    except ImportError:
        return None, True, None

    from config import APP_VERSION
    probe = QLocalSocket()
    probe.connectToServer(SINGLE_INSTANCE_NAME)
    if probe.waitForConnected(300):
        other = running_app_version()
        if other and other != APP_VERSION:
            probe.disconnectFromServer()
            return None, False, other
        probe.write(b"show")
        probe.flush()
        probe.waitForBytesWritten(300)
        probe.disconnectFromServer()
        return None, False, None

    # Remove a stale socket left behind by a crash, then claim the name.
    QLocalServer.removeServer(SINGLE_INSTANCE_NAME)
    server = QLocalServer()
    if not server.listen(SINGLE_INSTANCE_NAME):
        return None, True, None
    return server, True, None


def _explain_other_version(other: str):
    """Shown when a different version is already running (usually an older
    one hidden in the system tray)."""
    from PyQt6.QtWidgets import QMessageBox
    from config import APP_VERSION
    QMessageBox.warning(
        None, "Library of Yore Is Already Running",
        f"Library of Yore {other} is still running, probably hidden in the system tray "
        f"(bottom-right of the taskbar).\n\n"
        f"Quit it first: right-click its tray icon and choose Quit. Then start "
        f"Library of Yore {APP_VERSION} again.\n\n"
        "Until then the browser extension keeps talking to the old version, so "
        "new features such as Add to Library won't work.")


def _wire_show_handler(server, window):
    """Make a second launch bring the existing window back to the front."""
    def on_new_connection():
        while server.hasPendingConnections():
            connection = server.nextPendingConnection()
            if connection:
                connection.disconnected.connect(connection.deleteLater)
                connection.readAll()
        window._show_window()

    server.newConnection.connect(on_new_connection)


def check_reader() -> int:
    """Open the built-in reader without showing it and return 0 if it works.

    Run by build.py as "LibraryOfYore --check-reader", because a packaged app
    can be missing parts of the browser engine without any warning."""
    from config import APP_DATA_DIR
    try:
        from PyQt6.QtCore import Qt
        from PyQt6.QtWidgets import QApplication
        QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
        app = QApplication(sys.argv)
        from ui.reader_window import self_check
        self_check(app)
        import adblock  # noqa: F401
        import ui.listener  # noqa: F401
        return 0
    except Exception:
        (APP_DATA_DIR / "reader_check.txt").write_text(traceback.format_exc(), encoding="utf-8")
        return 1


def main():
    from PyQt6.QtWidgets import QApplication
    from PyQt6.QtCore import Qt
    from PyQt6.QtGui import QFont
    from ui.main_window import MainWindow

    # Enable high-DPI scaling
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )

    from config import APP_VERSION

    # The reader's browser engine is loaded later and needs this set first
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)

    app = QApplication(sys.argv)
    app.setApplicationName("Library of Yore")
    app.setApplicationVersion(APP_VERSION)
    app.setOrganizationName("LibraryOfYore")
    # Wayland takes the window icon from the .desktop file with this name
    app.setDesktopFileName("library-of-yore")
    # The app lives in the tray, so closing the last window must not end the
    # process. Quitting is explicit: File -> Exit, the tray's Quit item, or a
    # window close when no tray is available.
    app.setQuitOnLastWindowClosed(False)

    font = QFont("Segoe UI", 10)
    app.setFont(font)

    server, primary, other_version = _acquire_single_instance()
    if not primary:
        if other_version:
            _explain_other_version(other_version)
        return 0  # already running; the primary copy was asked to show itself

    start_minimized = any(arg in ("--startup", "--minimized") for arg in sys.argv[1:])
    window = MainWindow(start_minimized=start_minimized)
    if server:
        _wire_show_handler(server, window)

    if start_minimized and window.tray_available:
        window.hide()          # start quietly in the tray at Windows login
    else:
        window.showMaximized()

    print(f"Library of Yore v{APP_VERSION} started successfully.")
    return app.exec()


if __name__ == "__main__":
    if "--check-reader" in sys.argv[1:]:
        sys.exit(check_reader())
    try:
        sys.exit(main())
    except Exception:
        error_text = traceback.format_exc()
        # Write crash log next to the exe
        try:
            with open(CRASH_LOG, "w", encoding="utf-8") as f:
                f.write("Library of Yore — Crash Report\n")
                f.write("=" * 50 + "\n\n")
                f.write(error_text)
        except Exception:
            pass
        # Also try to show a message box if Qt is available
        try:
            from PyQt6.QtWidgets import QApplication, QMessageBox
            _app = QApplication.instance() or QApplication(sys.argv)
            msg = QMessageBox()
            msg.setIcon(QMessageBox.Icon.Critical)
            msg.setWindowTitle("Library of Yore — Startup Error")
            msg.setText("The application failed to start.")
            msg.setDetailedText(error_text)
            msg.exec()
        except Exception:
            pass
        sys.exit(1)
