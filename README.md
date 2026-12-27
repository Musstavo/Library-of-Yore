<div align="center">

<img src="assets/logo_icon.png" width="120" alt="Library of Yore Logo">

# Library of Yore

**A desktop bookmark tracker for web novels and manga.**

Built with Python and PyQt6 — stored locally, no database server required.

[![Python](https://img.shields.io/badge/Python-3.10+-blue.svg)](https://python.org)
[![PyQt6](https://img.shields.io/badge/PyQt6-6.4+-green.svg)](https://riverbankcomputing.com/software/pyqt)
[![Storage](https://img.shields.io/badge/Storage-Local%20JSON-lightgrey.svg)]()
[![License](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Version](https://img.shields.io/badge/Version-3.1.0-orange.svg)](CHANGELOG.md)

</div>

---

## Description

**Library of Yore** is a desktop application for tracking your web novel and manga reading progress. Paste a novel or series URL and it automatically fetches the title, author, cover, synopsis, and latest chapter. Track where you left off, filter by status, export your library (Excel, CSV, JSON or XML), and import a library from a file, including the library exports of NovelPhoenix and MangaFire.

A companion **browser extension** lets your reading progress update automatically as you read, on every supported reading site, even when the app window is closed, since Library of Yore runs quietly in the system tray.

Supports **Novelfire**, **NovelPhoenix**, **Wuxiaworld**, **FreeWebNovel**, **MVLEMPYR**, **NovelHall**, **Flame Comics** (web novels and manga), and **MangaFire** (manga).

---

## Features

| Feature | Description |
|---------|-------------|
| **Visual Library** | Responsive grid view with cover images, progress bars, and status badges — column count adapts to your window size |
| **Auto-Scrape Metadata** | Paste a URL and fetch title, author, cover, synopsis, and chapter count automatically |
| **Auto-Refresh** | Every title from a supported site is silently re-scraped in the background when the app opens and every 6 hours while it runs (or now, via **View -> Check for New Chapters**): latest chapter, chapter list, status, and synopsis update automatically |
| **Updated Badge** | Cards that received new data during auto-refresh show a gold Updated badge |
| **Chapter Tracking** | Decimal chapters (2.5, 0.01), a real "Not started" state, chapters behind, and completion %. +1 and progress follow each site's full chapter list, including gaps, chapter 0 and locked (paid) chapters |
| **Novels and Manga** | Each entry is a novel or a manga; a novel and its manhwa adaptation are tracked separately and never mixed up |
| **Built-in Reader** | **Read** opens your current chapter in full screen as clean text, and loads the next chapter while you read, so **Next** opens it at once. It has previous/next buttons, a box to go to any chapter by its number, text size and width controls, color themes and optional ad blocking (off by default). Moving on to the next chapter updates your progress. Included in both downloads, nothing extra to install. For novels, not manga |
| **Listen** | The reader can read chapters out loud with [Paradox](https://github.com/NurAbir/Paradox), a separate local text-to-speech program. Voices, speed, pause, and going on to the next chapter |
| **Story So Far** | Coming back after months? A recap of the chapters you've finished and who everyone is, without spoilers. Written by an AI model on your own computer with [Ollama](https://ollama.com) |
| **Status Management** | Ongoing, Completed, Hiatus, Dropped, Planned. Auto-refresh never overrides a novel you marked Dropped or Planned |
| **Search & Filter** | Filter by status, search by title/author/notes, sort by last read / rating / progress |
| **Cover Storage** | Images stored as local files — your entire library lives in one JSON file plus a covers folder, no server required |
| **Import & Export** | Export to Excel, CSV, JSON or XML. Import CSV, JSON, XML or TXT: this app's own exports, NovelPhoenix's library export, MangaFire's (CSV, MyAnimeList-style XML or TXT), or any list with a title column. A preview shows what will be added, duplicates are skipped, and links, covers and chapters are found in the background |
| **No Duplicates** | Adding a series that's already in your library (by hand, by import or from the extension) is refused, and a same-title entry from another site is only added if you say so |
| **Update Check** | Once a day the app checks GitHub for a newer release and offers to open its download page (**Help -> Check for Updates**; can be turned off) |
| **Dark Theme** | Antique-gold accent on a charcoal slate palette — easy on the eyes for long reading sessions |
| **Opens Maximized** | Detects your screen size on launch and opens windowed full-screen, so you're never stuck with a cramped default window |
| **System Tray** | Closing the window hides the app to the tray — the API server keeps running in the background. **File -> Exit** or the tray's **Quit** fully exits. Turn off **File -> Keep Running in Tray When Closed** to quit on close instead |
| **Start with Windows** | Optional, asks permission on first launch. Starts hidden in the tray at login; toggle it any time under **File -> Start with Windows** (no admin rights) |
| **Browser Extension** | Auto-updates your chapter progress as you read on Novelfire, NovelPhoenix, Wuxiaworld, FreeWebNovel, MVLEMPYR, NovelHall, Flame Comics (novels and manga) and MangaFire, even with the window hidden. **Add to Library** straight from a series or chapter page |
| **Single-File Portable** | Distributes as one standalone `.exe` — no installation required |

---

## Supported Sites

| Site | Type | Extension tracking | Auto-refresh | Full chapter list | Import the site's library export |
|------|------|:--:|:--:|:--:|:--:|
| [Novelfire](https://novelfire.net) | Novels | Yes | Yes | Yes | Same format as NovelPhoenix (not confirmed) |
| [NovelPhoenix](https://novelphoenix.com) | Novels | Yes | Yes | Yes | Yes (JSON, CSV, XML) |
| [Wuxiaworld](https://www.wuxiaworld.com) | Novels | Yes | Yes | Yes | The site has no export |
| [FreeWebNovel](https://freewebnovel.com) | Novels | Yes | Yes | Yes | The site has no export |
| [MVLEMPYR](https://www.mvlempyr.io) | Novels | Yes | Yes | Yes | Not known |
| [NovelHall](https://www.novelhall.com) | Novels | Yes | Yes | Yes | Not known |
| [Flame Comics](https://flamecomics.xyz) | Novels | Yes | Yes | Yes | Not known |
| [Flame Comics](https://flamecomics.xyz) | Manga / manhwa | Yes | Yes | Yes | Not known |
| [MangaFire](https://mangafire.to) | Manga / manhwa / manhua | Yes | Yes | No (latest chapter only) | Yes (CSV, XML, TXT) |

- **Extension tracking:** the browser extension records the chapter you're reading. On Flame Comics it reads the chapter number from the page title and also catches chapter changes made with Flame's Previous/Next buttons, which don't reload the page. On MangaFire the reader URL (`/title/{id}-{slug}/chapter/{internal id}`) identifies the series but its last part is an internal id, not the chapter number, so the extension reads the number from the page (tab title, headings, the selected chapter); a chapter read in any language counts toward the same series.
- **Auto-refresh:** every title from these sites is re-checked when the app starts and every 6 hours while it runs (titles the site marks Completed are skipped). If no site could be reached at all (for example right after Windows sign-in, before the network is up), it tries again 10 minutes later.
- **Importing a site's library export:** these exports list titles but no links, so after importing, each title is looked up on that site in the background (NovelPhoenix/Novelfire: the page made from the title, then the site's search; MangaFire: the site's search). A page is used only if its title matches exactly; anything not found is listed so you can paste its link in Edit. MangaFire's search needs a real browser, so a large MangaFire import takes a while (several seconds per title).
- **Full chapter list:** (every site except MangaFire, see below) the app knows every chapter the site has, so **+1** follows the real list (2 -> 2.5 -> 3, gaps skipped), progress counts real chapters, and locked (paid) chapters are counted separately. How it's known:
  - **Flame Comics** and **Wuxiaworld** send their chapter data with the novel page.
  - **NovelHall** lists 500 chapters to a page. The app reads all the pages, so adding a very long novel can take some seconds; later checks load only the first and the last page. Chapters the site skips are skipped by **+1** too. A few novels start again at chapter 1 in each book or volume; those chapters are shown as **Book 3 Ch. 17**, and **+1** goes from the last chapter of a book to the first of the next.
  - **Novelfire, NovelPhoenix, FreeWebNovel** and **MVLEMPYR** number chapter links 1, 2, 3 … with no gaps, so the site's chapter count is the whole list (no need to download dozens of list pages).
  - **Wuxiaworld** novels numbered "book.chapter" (Coiling Dragon's 21.044 is book 21, chapter 44) get their list from the books too, since 2.4.0. Only when a novel's books don't add up exactly does it fall back to the next whole chapter; paid advance chapters are still counted as locked.
- **Sites that block plain requests** (for example with a Cloudflare "Just a moment..." check) are loaded in a real browser automatically: Microsoft Edge, which every Windows 10/11 PC has, or Google Chrome.
- **MangaFire** identifies a series by a short id that never changes (`/title/{id}-{slug}`; older `/manga/...` and `/read/...` links redirect to it), so a saved series keeps matching even if the slug changes. It lists chapters per language; the app reads the list in the language you saved (or English), records the newest chapter, and ignores a language that shows only a single chapter in favour of one with a full list. It loads the page in a real browser (Microsoft Edge or Google Chrome must be installed), so fetching can take about 20 seconds. It doesn't keep the full list yet, so progress uses whole chapters up to the latest, and the site's Completed/Releasing status isn't read.
- **Manga** are tracked for progress only (chapter pages aren't downloaded). This applies to Flame Comics and MangaFire. A novel and its manhwa adaptation, such as ORV on Flame, are separate entries and never update each other.

---

## Browser Extension

The **Library of Yore Browser Extension** detects which chapter you are reading and automatically updates your progress in the app — no manual entry needed.

> **Download:** The extension is available in the [Releases](https://github.com/NurAbir/Library-of-Yore/releases) section of this repository. Look for `Library.of.Yore.Browser.Extension.zip` attached to the latest release.

### How It Works

1. Library of Yore runs a small local API server on `localhost:7337`
2. The extension watches the current tab and detects the chapter number, from the URL or, on Flame Comics, from the page title (on MangaFire and NovelHall, from the chapter shown on the page, because their chapter links carry only an internal id). It also notices chapter changes that happen without a page reload (Flame's Previous/Next buttons)
3. When you advance to a new chapter it sends the update to the app (with **Auto-sync** turned on in the popup's settings, and only for novels matched by their URL; otherwise press **Sync**)
4. The app writes it to your local library file and refreshes the card — even if the main window is hidden
5. On a series or chapter page that isn't in your library yet, the popup offers **Add to Library**: the entry is created at once (with the chapter you're on) and the app fetches its cover and chapters in the background

Each browser tab keeps its own state, so the popup always shows the page you're looking at. If the extension and the app are different versions, the popup says so: reload the extension after every update.

### Background Tracking (System Tray)

You do **not** need to keep the Library of Yore window open. When you click the close button, the app hides itself to the **Windows system tray** instead of quitting. The API server stays alive in the background, so the extension keeps working normally.

| Tray Action | Result |
|-------------|--------|
| Single or double-click the tray icon | Reopens the main window |
| Right-click -> **Open Library** | Reopens the main window |
| Right-click -> **Quit** | Fully exits the app and stops the server |

**File -> Exit** (or `Ctrl+Q`) also fully exits. Closing the window itself only hides it.

A notification balloon appears the first time you close the window to let you know it is still running.

### Start with Windows

On the first normal launch, Library of Yore asks whether it may start automatically when you sign in to Windows. Say **Yes** to have it start hidden in the system tray at login, ready for the browser extension; say **No** and it won't. Change your mind any time under **File -> Start with Windows**. The setting is stored in your own Windows account's `Run` key, so it needs no administrator rights. When launched at login the app stays in the tray instead of opening a window.

### Installing the Extension

**Chrome / Edge / Brave:**

1. Download and unzip `Library.of.Yore.Browser.Extension.zip` from the [Releases](https://github.com/NurAbir/Library-of-Yore/releases) page
2. Go to `chrome://extensions/` (or `edge://extensions/`)
3. Enable **Developer mode** (toggle, top-right)
4. Click **Load unpacked** and select the unzipped folder
5. The extension icon appears in your toolbar. Click it: a green dot means it's connected to the app

**Firefox:**

1. Go to `about:debugging#/runtime/this-firefox`
2. Click **Load Temporary Add-on**
3. Select the `manifest.json` file inside the unzipped folder

> Firefox temporary add-ons are removed on browser restart. For permanent install, the extension must be submitted to AMO or side-loaded via a policy.

---

## Requirements

- **Windows 10/11**, or **Linux** from source (see [Linux](#linux))
- **Python 3.10+** (development only — not needed to run the `.exe`)

No database server to install — everything is stored locally in a JSON file.

---

## Quick Start

### 1. Get Library of Yore

**Option A — Portable (Recommended)**
Download `LibraryOfYore.exe` from the [Releases](https://github.com/NurAbir/Library-of-Yore/releases) page. Drop it anywhere and run it. No installation needed, and the built-in reader is included.

**Option B — Installer**
Download `LibraryOfYore_Setup.exe` and run it to install to Program Files with a Start Menu shortcut.

### 2. First Launch

The main window opens immediately — there's nothing to install or configure first. On the first launch the app also asks whether it may start automatically with Windows (you can change this later under **File -> Start with Windows**). Titles from every supported site begin auto-refreshing in the background.

Already keep a list on NovelPhoenix or MangaFire? Export it there and bring it in with **File -> Import Library…** (see the [User Manual](USER_MANUAL.md#13-importing--exporting-your-library)).

> **Upgrading to 2.1.0?** Your library is converted automatically on first launch (chapter 0 becomes "Not started"). Older versions can't open it afterwards; the dated copies in `backups\` are your way back.

> **Upgrading from a version before 2.0?** If Library of Yore finds an existing MongoDB library on your machine, it offers to import it automatically on first launch (or any time from **File -> Import Existing MongoDB Library…**). See the [Changelog](CHANGELOG.md).

### 3. Install the Browser Extension (Optional)

Download `Library.of.Yore.Browser.Extension.zip` from the same [Releases](https://github.com/NurAbir/Library-of-Yore/releases) page and follow the [installation steps](#installing-the-extension) above.

See the [User Manual](USER_MANUAL.md) for detailed instructions.

---

## Development Setup

```bash
# Clone the repository
git clone https://github.com/NurAbir/Library-of-Yore
cd Library-of-Yore

# Create virtual environment
python -m venv venv
venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Optional: Playwright's own Chromium. The browser fallback (Novelfire, NovelPhoenix, MangaFire)
# uses Microsoft Edge or Google Chrome first, so this only matters if neither is installed
playwright install chromium

# Run the app
python main.py

# Run the tests
pip install pytest
python -m pytest tests
```

---

## Building from Source

```bash
# Build single-file portable .exe (default)
python build.py

# Build as folder — faster startup, useful for debugging
python build.py --folder

# Clean old build artifacts first
python build.py --clean

# Everything a release needs, in release/ (needs Inno Setup 6 on Windows)
python build.py --release
```

On Windows you only need Python. Double-click one of these, and it installs the packages (into `.build_env`, so your own Python isn't changed), builds, and checks that the built-in reader works:

- **`build.bat`**: the portable app, `dist\LibraryOfYore.exe`
- **`build_release.bat`**: everything for a release, in the `release\` folder: the portable app, the installer, the browser extension's zip and `SHA256.txt`

> **Note:** the portable app is one large file (about 250 MB; the installer is about 170 MB), because the reader needs a browser engine. It unpacks itself to a temporary folder every time it starts, so it opens more slowly than the installed app.

### Linux

There's no Linux download yet, but the app runs from source and builds into a single file:

```bash
git clone https://github.com/NurAbir/Library-of-Yore
cd Library-of-Yore
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

python main.py     # run from source
python build.py    # or build dist/LibraryOfYore
```

To add the app you built to your application menu, run this from the project folder:

```bash
bash tools/install_linux.sh
```

It copies the app to `~/.local/bin` and adds a menu entry with an icon, without `sudo`. `bash tools/install_linux.sh --remove` undoes it and leaves your library alone.

- **Your library** is in `~/.local/share/LibraryOfYore` (or `$XDG_DATA_HOME/LibraryOfYore`). If version 2.4.0 or older already made one in `~/AppData/Local/LibraryOfYore`, the app keeps using it.
- **Sites that block plain requests** need Google Chrome or Microsoft Edge installed. When running from source, `playwright install chromium` works too.
- **System tray:** if your desktop has no tray, closing the window quits the app. **Start with Windows** isn't shown on Linux.
- **On X11**, Qt needs the `libxcb-cursor` library (`libxcb-cursor0` on Debian/Ubuntu, `xcb-util-cursor` on Arch).
- A build only runs on systems with the same or a newer glibc than the one it was built on.

### Creating a Windows Installer (optional)

1. Install [Inno Setup 6](https://jrsoftware.org/isdl.php)
2. Double-click `build_release.bat`: it builds the app and then calls Inno Setup automatically
3. Output: `release\LibraryOfYore_Setup.exe`

---

## Project Structure

```
Library-of-Yore/
|-- main.py                 # Entry point — single-instance guard, crash log, --startup tray launch
|-- api_server.py           # Local HTTP server (localhost:7337) for the browser extension: progress, find, add
|-- config.py               # App configuration, paths, asset loader
|-- startup.py              # Opt-in "Start with Windows" via the per-user Run registry key
|-- requirements.txt        # Python dependencies
|-- build.py                # PyInstaller build script (default onefile / --folder / --release), checks the reader in every build
|-- build.bat               # One click: installs the packages and builds the portable app
|-- build_release.bat       # One click: portable app, installer, extension zip and checksums in release\
|-- installer.iss           # Inno Setup installer config (folder-mode build)
|-- .gitignore
|-- LICENSE
|-- README.md               # This file
|-- USER_MANUAL.md          # Detailed user guide
|
|-- assets/
|   |-- logo.png            # App logo
|   `-- logo.ico            # Windows icon
|
|-- Library of Yore Browser Extension/   # Browser extension source (also in Releases as a zip)
|   |-- manifest.json
|   |-- background.js
|   |-- content.js
|   |-- popup.html
|   |-- popup.css
|   |-- popup.js
|   `-- icons/
|
|-- database/
|   |-- connection.py       # Local JSON storage (TinyDB) singleton, write lock, auto-repair on read failure
|   |-- models.py           # Novel dataclass + NovelRepository (CRUD + local cover files)
|   `-- legacy_mongo.py     # One-time MongoDB -> local import, for pre-2.0 upgraders only
|
|-- scrapers/
|   |-- __init__.py         # Scraper factory (get_scraper_for_url)
|   |-- base.py             # BaseScraper + ScraperResult; fetch_html/fetch_json (plain request, then a real browser; optional `ready` check for JavaScript-filled pages)
|   |-- novelfire.py        # Novelfire.net scraper (requests + Playwright fallback)
|   |-- novelphoenix.py     # NovelPhoenix.com scraper (requests + Playwright fallback)
|   |-- wuxiaworld.py       # Wuxiaworld.com scraper
|   |-- freewebnovel.py     # FreeWebNovel.com scraper
|   |-- mvlempyr.py         # MVLEMPYR scraper (novel page + the site's chapter feed)
|   |-- novelhall.py        # NovelHall scraper
|   |-- flamecomics.py      # Flame Comics scraper (novels + manga, reads the page's embedded chapter data)
|   `-- mangafire.py        # MangaFire scraper (manga; identifies a series by its stable id, reads the rendered chapter links)
|
|-- ui/
|   |-- setup_wizard.py     # Import Wizard — only shown if a pre-2.0 MongoDB library is found
|   |-- main_window.py      # Primary window (grid, sidebar, toolbar, system tray, refresh/update timers)
|   |-- novel_card.py       # Individual novel card widget
|   |-- add_novel_dialog.py # Add/Edit novel with live scraping
|   |-- import_dialog.py    # Import preview + background worker that finds links, details and covers
|   |-- reader_window.py    # Built-in reader: loads a chapter's page and shows its text, chapter number box, loads the next chapter ahead
|   |-- reader_script.js    # Runs in the site's page and copies the chapter's text out of it
|   `-- reader_text.qml     # Draws the text, with smooth scrolling
|
|-- utils/
|   |-- helpers.py          # Image download, resize, bytes-to-pixmap
|   |-- chapters.py         # Chapter numbers, chapter-list ranges, progress (next / behind / %)
|   |-- matching.py         # Matching a URL or title to a saved entry; duplicate check
|   |-- importing.py        # Reading CSV/JSON/XML/TXT library files, import plan, filling in imported entries
|   |-- exporting.py        # Excel, CSV, JSON and XML export
|   |-- updates.py          # GitHub "new version available" check
|   |-- reading.py          # Chapter links (built, or asked from the site) and saved positions for the reader
|   `-- adblock.py          # Optional ad blocking for the reader (EasyList)
|
|-- tests/                  # pytest suite: python -m pytest tests
`-- tools/
    |-- capture_mangafire.py # Saves a real MangaFire page as a test fixture and shows what the scraper extracts
    `-- check_version.py    # Fails if the version differs between config.py, manifest, installer, docs
```

---

## Data Storage

All data is stored **locally** — nothing leaves your machine, and no database server is required.

| | |
|---|---|
| **Library file** | `%LOCALAPPDATA%\LibraryOfYore\library.json` — metadata, progress, reading history |
| **Cover images** | `%LOCALAPPDATA%\LibraryOfYore\covers\` — one file per novel cover |
| **Crash safety** | `library.json` is written atomically; `library.json.bak` holds the previous save |
| **Daily backups** | `%LOCALAPPDATA%\LibraryOfYore\backups\`: one dated snapshot per day, newest 7 kept |

**Backup:** Copy the entire `%LOCALAPPDATA%\LibraryOfYore\` folder.
**Restore:** Copy it back to the same location on any machine.
**Portable backup:** **File -> Export Library…** as JSON keeps every field and can be imported again on any machine (covers are re-downloaded). Excel is for reading, not for importing back.
**Before every import** a copy of your library is saved in `backups\` as `library-before-import-<date>.json`.

> Upgrading from before 2.0? See [Quick Start](#quick-start) — Library of Yore can import your existing MongoDB library automatically.

---

## Troubleshooting

| Issue | Solution |
|-------|----------|
| Scraping fails | Site layout may have changed: use Manual Entry instead. If the site blocks plain requests, the app retries in Microsoft Edge or Google Chrome; make sure one of them is installed |
| Covers don't load | Check internet; try Fetch Metadata again |
| App won't start (no window) | Check `crash_log.txt` next to the `.exe` for the error |
| App settings corrupted | Delete `%LOCALAPPDATA%\LibraryOfYore\config.json` to reset |
| Library looks empty / won't load on startup | Since v2.0 this is repaired automatically on next launch (wrong-encoding files are fixed in place, then `.bak`, then quarantine as a last resort) — see [User Manual](USER_MANUAL.md#17-troubleshooting) if you see a message saying the automatic repair itself failed |
| Existing MongoDB library not detected | The import check only looks at `localhost:27017` (or a custom URI from an old `config.json`) — make sure MongoDB is still running the first time you launch 2.0, then use **File -> Import Existing MongoDB Library…** |
| Chapters show wrong number | Update to v1.0.1+ — the 4-digit chapter bug is fixed |
| Extension shows "Disconnected" | Make sure Library of Yore is running (check the system tray). If the status bar says the API is unavailable, another program is using port 7337 — close it and restart the app |
| Launching the app again does nothing / opens no window | It is already running. A second launch brings the existing window to the front; the app never opens two copies |
| Card not updating from extension | Confirm the novel's Source URL matches the site you are reading on, and that Auto-sync is on in the extension's settings. If the popup warns that the extension and app versions differ, reload the extension |
| New version shows the old window, no **Import** button, or the extension's Add to Library says the app is too old | The old version is still running in the tray and is answering in place of the new one. Right-click the tray icon -> **Quit**, then start the new version. Open `http://127.0.0.1:7337/health` in a browser to see which version is running |
| Imported entries say no link was found | The title in the export differs from the site's title (common for romanized Korean titles in MangaFire/MyAnimeList exports). Open the entry with Edit, paste its series link, and Fetch Metadata |
| Import shows "Same title already in library" | You already have that title, often from another site. It's left unticked; tick it if you really want a second entry |
| Flame Comics chapter not detected | Save the title with its main page URL (`/novel/N` for the novel, `/series/N` for the manga), and reload the extension after updating it. The novel and the manga are separate entries |
| MangaFire chapter not detected | Reload the extension after updating it (`chrome://extensions` -> reload), then refresh the page. If the popup says *This page wasn't recognised as a chapter* it shows the page's path and what the page offered as a chapter label (title, headings, selected chapter): send that text in an issue, since the number is read from the page and MangaFire's layout can change. The saved title's Source URL should be its series page (`https://mangafire.to/title/{id}-{slug}`) |
| MangaFire title shows no latest chapter, or no cover/author/genres | Needs Microsoft Edge or Google Chrome installed. Open Edit and click **Fetch Metadata** (it can take ~20 s). The app saves the page it received to `%LOCALAPPDATA%\LibraryOfYore\logs\mangafire_last_page.html`; attach that file to an issue and the parser can be fixed against the real page. The extension tracks your progress either way |
| Card shows chapters "behind" that I can't read for free | Locked (paid) chapters on Flame still count as behind; hover the card to see how many are locked |
| Synopsis shows "Summary..." prefix | Update to v1.3.0 — the leading label is now stripped automatically |
| `AttributeError: module 'numpy' has no attribute 'short'` on startup | Update to v1.4.0 — the build now excludes numpy/pandas/matplotlib, which openpyxl only used optionally and which PyInstaller was bundling incompletely |
| Compiling `installer.iss` says exe not found even though it's there | Update to v1.4.0 — the installer script now anchors its path checks to the script's own folder instead of the compiler's working directory |

---

## Contributing

1. Fork the repository
2. Create a feature branch: `git checkout -b feature/my-feature`
3. Commit your changes: `git commit -am 'Add new feature'`
4. Push to the branch: `git push origin feature/my-feature`
5. Open a Pull Request

To add a new scraper site, inherit from `BaseScraper` in `scrapers/`, implement `scrape()`, and register it in `scrapers/__init__.py`.

See [CONTRIBUTING.md](CONTRIBUTING.md) for full details.

### Contributors

Thanks to everyone who has helped build Library of Yore:

- [@Musstavo](https://github.com/Musstavo): Linux support ([#11](https://github.com/NurAbir/Library-of-Yore/pull/11)) and the option to quit when the window is closed ([#13](https://github.com/NurAbir/Library-of-Yore/pull/13)), both in 2.5.0; the built-in reader ([#15](https://github.com/NurAbir/Library-of-Yore/pull/15)) in 3.0.0

---

## Changelog

See [CHANGELOG.md](CHANGELOG.md) for version history.

---

## License

[MIT](LICENSE) — free to use, modify, and distribute.

---

<div align="center">

Made with care for readers everywhere.

</div>
