"""Build script to package Library of Yore with PyInstaller.

Usage:
    python build.py              # Build single-file app (.exe on Windows)
    python build.py --folder     # Build folder (faster startup)
    python build.py --release    # Build everything a release needs, into release/
    python build.py --clean      # Clean then build

On Windows, build.bat and build_release.bat do this in one click: they install
the packages and then run this script.

Every build is opened once to check that the built-in reader works in it.
"""
import os
import sys
import shutil
import hashlib
import zipfile
import tempfile
import subprocess
import importlib

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DIST_DIR = os.path.join(BASE_DIR, "dist")
BUILD_DIR = os.path.join(BASE_DIR, "build")
INSTALLER_DIR = os.path.join(BASE_DIR, "installer")
RELEASE_DIR = os.path.join(BASE_DIR, "release")
EXTENSION_DIR = os.path.join(BASE_DIR, "Library of Yore Browser Extension")
SPEC_FILE = os.path.join(BASE_DIR, "LibraryOfYore.spec")

COMMON_HIDDEN_IMPORTS = [
    "scrapers.novelfire",
    "scrapers.novelphoenix",
    "scrapers.wuxiaworld",
    "scrapers.freewebnovel",
    "scrapers.flamecomics",
    "scrapers.mangafire",
    "scrapers.mvlempyr",
    "scrapers.novelhall",
    "utils.chapters",
    "utils.matching",
    "utils.importing",
    "utils.exporting",
    "utils.updates",
    "utils.reading",
    "utils.adblock",
    "utils.listening",
    "utils.story",
    "ui.reader_window",
    "ui.listener",
    "ui.speaker_menus",
    "ui.story_window",
    "ui.story_worker",
    "ui.import_dialog",
    "database.connection",
    "database.models",
    "database.legacy_mongo",
    "startup",
    "PyQt6.QtNetwork",
    "PyQt6.QtMultimedia",
    "PyQt6.QtQml",
    "PyQt6.QtQuick",
    "PyQt6.QtWebEngineCore",
    "PyQt6.QtWebEngineWidgets",
    "tinydb",
    "pymongo",
    "gridfs",
    "openpyxl",
    "PIL",
    "playwright",
    "requests",
    "bs4",
    "dateutil",
    "adblock",
]

# The subset of COMMON_HIDDEN_IMPORTS that come from pip (as opposed to
# scrapers.*/database.* which are just local source files, always present).
# --hidden-import only tells PyInstaller to *try* bundling these — if one
# isn't actually installed, PyInstaller prints a warning and keeps going,
# producing an exe that builds cleanly but crashes with ModuleNotFoundError
# the moment it's run. Checking these up front turns that into a build-time
# error instead of a runtime surprise.
PIP_HIDDEN_IMPORTS = [
    "tinydb", "pymongo", "gridfs", "openpyxl", "PIL",
    "playwright", "requests", "bs4", "dateutil",
    "PyQt6.QtWebEngineWidgets", "adblock",
]

# openpyxl optionally uses numpy/pandas if present, but this app never needs
# them and PyInstaller frequently bundles numpy incompletely (missing C
# extension attributes at runtime -- e.g. "module 'numpy' has no attribute
# 'short'"). Excluding them outright avoids that failure mode entirely.
COMMON_EXCLUDES = [
    "numpy",
    "pandas",
    "matplotlib",
]

COMMON_ADD_DATA = [
    f"scrapers{os.pathsep}scrapers",
    f"database{os.pathsep}database",
    f"ui{os.pathsep}ui",
    f"utils{os.pathsep}utils",
    f"assets{os.pathsep}assets",
    f"config.py{os.pathsep}.",
]


def clean():
    """Remove previous build artifacts."""
    for d in [DIST_DIR, BUILD_DIR, INSTALLER_DIR, RELEASE_DIR]:
        if os.path.exists(d):
            print(f"Removing {d}...")
            try:
                shutil.rmtree(d)
            except PermissionError as e:
                print(f"ERROR: Can't remove {e.filename}")
                print("Library of Yore is probably still running from there. Right-click its")
                print("tray icon, choose Quit, and build again.")
                sys.exit(1)
    if os.path.exists(SPEC_FILE):
        os.remove(SPEC_FILE)
    print("Cleaned.")


def check_dependencies():
    """Verify every pip-installed hidden-import is actually importable in
    *this* Python environment before handing off to PyInstaller. Catches the
    "build succeeded, exe crashes with ModuleNotFoundError" failure mode at
    build time, with a clear fix, instead of at runtime with a stack trace."""
    missing = []
    for name in PIP_HIDDEN_IMPORTS:
        try:
            importlib.import_module(name)
        except ImportError:
            missing.append(name)

    if missing:
        print("ERROR: The following packages are required but not installed")
        print(f"in this Python environment ({sys.executable}):")
        for name in missing:
            print(f"  - {name}")
        print("\nInstall them, then re-run the build:")
        print("  pip install -r requirements.txt")
        print("On Windows, build.bat does both.")
        sys.exit(1)


def _base_cmd(onefile=False):
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--name", "LibraryOfYore",
        "--onefile" if onefile else "--onedir",
        "--windowed",
        "--noconfirm",
        "--clean",
        "--icon", os.path.join(BASE_DIR, "assets", "logo.ico"),
    ]
    for data in COMMON_ADD_DATA:
        cmd += ["--add-data", data]
    for imp in COMMON_HIDDEN_IMPORTS:
        cmd += ["--hidden-import", imp]
    for exc in COMMON_EXCLUDES:
        cmd += ["--exclude-module", exc]
    cmd.append(os.path.join(BASE_DIR, "main.py"))
    return cmd


def _run_pyinstaller(onefile: bool) -> str:
    """Build the app, check its reader and return the path of the program."""
    check_dependencies()
    cmd = _base_cmd(onefile=onefile)
    print("Running PyInstaller (" + ("single-file" if onefile else "folder") + " mode)...")
    print(" ".join(cmd), flush=True)
    result = subprocess.run(cmd, cwd=BASE_DIR)
    if result.returncode != 0:
        print("PyInstaller failed!")
        sys.exit(1)
    folder = DIST_DIR if onefile else os.path.join(DIST_DIR, "LibraryOfYore")
    file_name = "LibraryOfYore.exe" if sys.platform == "win32" else "LibraryOfYore"
    app_path = os.path.join(folder, file_name)
    check_reader(app_path)
    return app_path


def check_reader(app_path: str) -> None:
    """Open the built app's reader once, and stop if it doesn't work.

    PyInstaller only warns about packages it can't find, so without this a
    build could look fine and say "Reader Not Available" to everyone."""
    print("Checking that the reader works in " + app_path + "...", flush=True)
    # The app keeps its data here instead of touching your own library
    with tempfile.TemporaryDirectory(prefix="loy-check-", ignore_cleanup_errors=True) as folder:
        env = dict(os.environ, LOCALAPPDATA=folder)
        if sys.platform.startswith("linux"):
            env.setdefault("QT_QPA_PLATFORM", "offscreen")
            env["QTWEBENGINE_DISABLE_SANDBOX"] = "1"   # not available as root or in CI
        process = subprocess.Popen([app_path, "--check-reader"], env=env)
        try:
            code = process.wait(timeout=300)
        except subprocess.TimeoutExpired:
            code = "no answer"
            if sys.platform == "win32":   # the single-file app runs as two processes
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)], capture_output=True)
            process.kill()
            process.wait()
        if code == 0:
            print("The reader works.", flush=True)
            return
        details = os.path.join(folder, "LibraryOfYore", "reader_check.txt")
        print(f"ERROR: The built-in reader doesn't work in this build ({code}).")
        if os.path.exists(details):
            with open(details, encoding="utf-8") as f:
                print(f.read())
    print("Install the packages again and rebuild:")
    print("  pip install --upgrade -r requirements.txt")
    sys.exit(1)


def build() -> str:
    """Create the standalone single-file app."""
    out_path = _run_pyinstaller(onefile=True)
    print("\nBuild complete! Output: " + out_path)
    return out_path


def build_folder() -> str:
    """Alternative: build as folder (faster startup, easier to debug)."""
    out_path = _run_pyinstaller(onefile=False)
    print("\nBuild complete! Output: " + os.path.dirname(out_path) + os.sep)
    return out_path


def find_inno_setup() -> str:
    """The path of Inno Setup's compiler, or "" if it isn't installed."""
    found = shutil.which("ISCC")
    if found:
        return found
    for variable in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
        folder = os.environ.get(variable)
        if not folder:
            continue
        if variable == "LOCALAPPDATA":
            folder = os.path.join(folder, "Programs")
        for name in ("Inno Setup 6", "Inno Setup 7"):
            path = os.path.join(folder, name, "ISCC.exe")
            if os.path.exists(path):
                return path
    return ""


def zip_extension(path: str) -> None:
    """Pack the browser extension, inside a folder of its own."""
    top = os.path.basename(EXTENSION_DIR)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for folder, folders, files in os.walk(EXTENSION_DIR):
            folders.sort()
            for name in sorted(files):
                if name in ("Thumbs.db", ".DS_Store"):
                    continue
                full = os.path.join(folder, name)
                archive.write(full, os.path.join(top, os.path.relpath(full, EXTENSION_DIR)))


def write_checksums(folder: str) -> str:
    """Write SHA256.txt for the files in a folder and return its text."""
    lines = []
    for name in sorted(os.listdir(folder)):
        if name == "SHA256.txt":
            continue
        digest = hashlib.sha256()
        with open(os.path.join(folder, name), "rb") as f:
            for block in iter(lambda: f.read(1024 * 1024), b""):
                digest.update(block)
        lines.append(digest.hexdigest() + "  " + name)
    text = "\n".join(lines) + "\n"
    with open(os.path.join(folder, "SHA256.txt"), "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return text


def build_release() -> None:
    """Build the portable app, the installer and the extension's zip."""
    if subprocess.run([sys.executable, os.path.join(BASE_DIR, "tools", "check_version.py")]).returncode != 0:
        sys.exit(1)
    inno = ""
    if sys.platform == "win32":
        inno = find_inno_setup()
        if not inno:
            print("ERROR: Inno Setup 6 isn't installed, and the installer needs it.")
            print("Get it from https://jrsoftware.org/isdl.php and run this again.")
            print("For only the portable app, use build.bat.")
            sys.exit(1)
    clean()
    os.makedirs(RELEASE_DIR)

    print("\n=== Portable app ===")
    shutil.copy2(build(), RELEASE_DIR)
    if inno:
        print("\n=== Installer ===")
        build_folder()
        print("Packing the installer. This takes a few minutes and shows nothing until it's done...", flush=True)
        if subprocess.run([inno, "/Q", os.path.join(BASE_DIR, "installer.iss")], cwd=BASE_DIR).returncode != 0:
            print("ERROR: Inno Setup couldn't make the installer.")
            sys.exit(1)
        shutil.copy2(os.path.join(INSTALLER_DIR, "LibraryOfYore_Setup.exe"), RELEASE_DIR)

    print("\n=== Browser extension ===")
    zip_extension(os.path.join(RELEASE_DIR, "Library.of.Yore.Browser.Extension.zip"))
    checksums = write_checksums(RELEASE_DIR)

    print("\nDone. Everything for the release is in " + RELEASE_DIR + ":\n")
    for name in sorted(os.listdir(RELEASE_DIR)):
        size = os.path.getsize(os.path.join(RELEASE_DIR, name)) / (1024 * 1024)
        print(f"  {name}  ({size:.1f} MB)")
    print("\nSHA-256 (also in SHA256.txt):\n")
    print(checksums)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Build LibraryOfYore")
    parser.add_argument("--clean", action="store_true", help="Clean build dirs first")
    parser.add_argument("--folder", action="store_true", help="Build as folder instead of single file")
    parser.add_argument("--release", action="store_true", help="Build everything for a release into release/")
    args = parser.parse_args()

    if args.clean and not args.release:
        clean()

    if args.release:
        build_release()  # cleans first by itself
    elif args.folder:
        build_folder()   # --folder -> folder build (was inverted before)
    else:
        build()          # default -> single-file .exe
