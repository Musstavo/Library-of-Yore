# Library of Yore — User Manual

**Version 3.1.0**

A complete guide to installing, using, and troubleshooting Library of Yore, your personal desktop tracker for web novels and manga.

---

## Table of Contents

1. [System Requirements](#1-system-requirements)
2. [Data Storage](#2-data-storage)
3. [Installing Library of Yore](#3-installing-library-of-yore)
4. [First Launch & Import Wizard](#4-first-launch--import-wizard)
5. [Adding a Novel](#5-adding-a-novel)
6. [The Main Library](#6-the-main-library)
7. [Editing a Novel](#7-editing-a-novel)
8. [Tracking Reading Progress](#8-tracking-reading-progress)
9. [Auto-Refresh](#9-auto-refresh)
10. [Browser Extension](#10-browser-extension)
11. [System Tray & Background Mode](#11-system-tray--background-mode)
12. [Search, Filter & Sort](#12-search-filter--sort)
13. [Importing & Exporting Your Library](#13-importing--exporting-your-library)
14. [Settings & Configuration](#14-settings--configuration)
15. [Data Backup & Migration](#15-data-backup--migration)
16. [Building from Source](#16-building-from-source)
17. [Troubleshooting](#17-troubleshooting)
18. [Keyboard Shortcuts](#18-keyboard-shortcuts)
19. [FAQ](#19-faq)

---

## 1. System Requirements

| Component | Minimum |
|-----------|---------|
| **OS** | Windows 10 or Windows 11 (64-bit) |
| **RAM** | 4 GB (8 GB recommended) |
| **Storage** | 1 GB for the app + space for cover images |
| **Internet** | Required for scraping metadata and downloading covers |
| **Database** | None — your library is stored locally in a JSON file, no separate install |
| **Browser** | Chrome, Edge, Brave, or Firefox (for the browser extension) |

Python is **not** required to run the portable `.exe` or the installer build.

---

## 2. Data Storage

Library of Yore stores your entire library locally on your machine — no database server to install, start, or keep running. Since v2.0 this replaces the MongoDB-based storage earlier versions used.

### Where Your Data Lives

```
%LOCALAPPDATA%\LibraryOfYore\
|-- library.json        <- all novel metadata and reading history
|-- library.json.bak     <- automatic snapshot written before every save
|-- backups\             <- one dated snapshot per day, newest 7 kept (since 2.0.2)
|-- covers\              <- one cover image file per novel
|-- config.json          <- app settings (see Section 14)
`-- exports\             <- Excel exports land here by default
```

### Upgrading from Before 2.0?

If you previously used Library of Yore with MongoDB, nothing is lost. On first launch, the app checks for an existing MongoDB library and — if it finds one — offers to import every novel and cover image into the new local format. See [Section 4](#4-first-launch--import-wizard).

---

## 3. Installing Library of Yore

### Option A — Portable Executable (Recommended)

The portable version is a **single `.exe` file** — no installer, no admin rights needed.

1. Download `LibraryOfYore.exe` from the [Releases](https://github.com/NurAbir/Library-of-Yore/releases) page
2. Place it anywhere (Desktop, a USB drive, a folder of your choice)
3. Double-click to run

> **Start-up note:** The portable exe is about 250 MB, because the built-in reader is included, and it unpacks itself every time you open it. That takes a few seconds or more, depending on your disk. The installed version (Option B) starts faster.

If the app crashes silently on startup, look for a file called `crash_log.txt` in the same folder as the `.exe`. It contains the full error message.

### Option B — Windows Installer

1. Download `LibraryOfYore_Setup.exe` from the [Releases](https://github.com/NurAbir/Library-of-Yore/releases) page
2. Double-click and follow the wizard
3. Launch from the Start Menu or the optional Desktop shortcut

---

## 4. First Launch & Import Wizard

On the very first launch, Library of Yore checks whether a local library file (`library.json`) already exists.

### Typical Case — Fresh Install, No Previous MongoDB Library

The main window opens immediately with an empty library, and titles from the supported sites (once you've added some) begin auto-refreshing in the background on future launches (see [Section 9](#9-auto-refresh)). Skip ahead to [Section 5](#5-adding-a-novel).

### If an Existing MongoDB Library Is Found

If no local library exists yet, the app briefly checks `localhost:27017` for a pre-2.0 MongoDB library. If one is found, the **Import Wizard** appears:

| Button | What It Does |
|--------|--------------|
| **Import Now ->** | Copies every novel and cover image from MongoDB into your new local library, with progress shown live |
| **Skip — Start Fresh** | Closes the wizard and starts with an empty local library instead |

This check only happens once — after your local library exists (even if you skipped), the app never probes MongoDB automatically again. If you skipped by mistake and haven't added any novels yet, you can trigger the same import at any time from **File -> Import Existing MongoDB Library…**.

---

## 5. Adding a Novel

Click **Add Novel** in the toolbar to open the Add Novel dialog.

### Method 1 — Auto-Scrape from URL (Recommended)

This is the fastest way to add a novel with full metadata.

1. Paste the novel's page URL into the **Source URL** field
2. Press **Enter** or click **Fetch Metadata**
3. Wait a few seconds while the app downloads and extracts data
4. The following fields fill in automatically:
   - Title
   - Author
   - Cover image
   - Latest chapter (the highest chapter number the site lists, decimals included)
   - For Flame Comics: the full chapter list, which chapters are locked, and whether it's a novel or manga
   - For MangaFire: the newest chapter (not the full list), and that it's a manga
   - Synopsis (any leading "Summary" or "Description" label is stripped automatically)
   - Genres
   - Status (Ongoing / Completed / Hiatus)
5. A green confirmation line appears below the URL field — no pop-up dialog
6. Enter your **Current Chapter**, the last chapter you read (decimals such as `2.5` are fine; for a novel numbered per book, type `Book 3 Ch. 17`). Leave it empty if you haven't started: that's different from chapter 0
7. Adjust any fields if needed
8. Click **Save Novel**

**Supported URLs:**

| Site | Example URL |
|------|-------------|
| Novelfire | `https://novelfire.net/book/shadow-slave` |
| NovelPhoenix | `https://novelphoenix.com/novel/shadow-slave` |
| Wuxiaworld | `https://www.wuxiaworld.com/novel/renegade-immortal` |
| FreeWebNovel | `https://freewebnovel.com/novel/lord-of-the-mysteries` |
| MVLEMPYR | `https://www.mvlempyr.io/novel/my-immortal-cultivation-game-life` |
| NovelHall | `https://www.novelhall.com/Martial-Master-16537/` |
| Flame Comics (novel) | `https://flamecomics.xyz/novel/8` |
| Flame Comics (manga) | `https://flamecomics.xyz/series/2` |
| MangaFire (manga) | `https://mangafire.to/title/zl363-lagg` |

> **MVLEMPYR:** use the link of the novel's own page (`/novel/...`). Its chapter links don't say which novel they belong to.
>
> **NovelHall:** the full chapter list is read, 500 chapters to a page, so adding a very long novel can take some seconds. A few novels start again at chapter 1 in each book or volume. There every chapter is shown with its book, such as **Book 3 Ch. 17** or **Volume 4 Ch. 83**, on the cards, in the reader, in the extension and in exports. You can type them the same way, or shorter: `b3 17`, `v4 83`.

> **Flame Comics:** pasting a chapter link (e.g. `https://flamecomics.xyz/novel/8/f48067c3fe28e0a0`) works too; it's turned into the title's main page. Flame hosts some titles as both a novel and a manhwa: add each as its own entry. Manga are tracked for progress only; pages aren't downloaded.

> **MangaFire:** paste the series page (`https://mangafire.to/title/{id}-{slug}`). Older links (`/manga/{slug}.{id}` or a `/read/...` chapter link) still work, because the site redirects them to the series page. Each series has a short **id** (such as `zl363`) that never changes, and the app recognises a series by it, so your saved entry still matches if MangaFire changes the slug. MangaFire keeps a separate chapter list per language: the app uses the language in the link you pasted (or English), and skips a language that shows only a single chapter in favour of one with a full list. MangaFire is loaded in a real browser, so **Microsoft Edge or Google Chrome must be installed** and **Fetch Metadata** can take about 20 seconds; if the site shows a verification page to automated browsers, the fetch reports an error (you can still save the entry yourself, and the extension tracks progress). If the cover, author, genres or latest chapter come back empty, the page the app received is saved at `%LOCALAPPDATA%\LibraryOfYore\logs\mangafire_last_page.html`; send that file along with the link so it can be fixed. The newest chapter is recorded, but not the full list, so **+1** moves to the next whole chapter and the site's Completed/Releasing status isn't read (set the status yourself). Volumes aren't tracked.

### Method 2 — Manual Entry

Use this when a site isn't supported or scraping fails.

1. Click **Add Novel**
2. Leave the URL field empty (or fill it as a reference link)
3. Fill in:
   - **Title** *(required)*
   - Author
   - Current chapter (empty = not started) / Latest chapter
   - Type (Novel or Manga)
   - Status, Rating, Genres
   - Synopsis and personal Notes
4. Optionally add a cover (see below)
5. Click **Save Novel**

### Cover Images

| Method | How |
|--------|-----|
| **Auto** | Fetched automatically when you use Fetch Metadata |
| **From File** | Click **Load from File** and pick a `.jpg`, `.png`, `.webp`, or `.bmp` |
| **From URL** | Paste a direct image link (or a novel page on a supported site) into the **Source URL** field, then click **Download from URL** |
| **Clear** | Click **Clear Cover** to remove the current image |

All covers are saved as local files in your `covers\` folder (see [Section 2](#2-data-storage)) — they travel along whenever you back up the `%LOCALAPPDATA%\LibraryOfYore\` folder.

### Keyboard Behaviour in the Add Novel Dialog

Pressing **Enter** anywhere in the dialog does **not** trigger Save. This is intentional — it prevents accidentally saving an incomplete form. The only place Enter has an action is the **Source URL field**, where it triggers Fetch Metadata (same as clicking the button). To save, always click **Save Novel** directly.

---

## 6. The Main Library

The main window has three sections.

### Left Sidebar

| Control | Purpose |
|---------|---------|
| **Search box** | Filter by title, author, or notes content |
| **Status checkboxes** | Show/hide novels by status |
| **Sort By dropdown** | Change the ordering of results |

### Top Toolbar

| Button | Action |
|--------|--------|
| **+ Add Novel** | Open the Add Novel dialog |
| **Import** | Bring in a library file (CSV, JSON, XML or TXT), see [Section 13](#13-importing--exporting-your-library) |
| **Export** | Save your full library as Excel, CSV, JSON or XML |

> To reload the cards from your library file, use **View -> Refresh**. To check the sites for new chapters right now, use **View -> Check for New Chapters**.

### Novel Cards

The library is always shown as a responsive cover grid — the number of columns adapts automatically to your window size, so resizing or maximizing the window rearranges cards rather than clipping them.

Each novel card shows:

- **Cover image** (or a "No Cover" placeholder)
- **Updated badge** — a small gold badge in the top-right corner of the cover, visible on cards that received new data during the current session's auto-refresh
- **Title**
- **Status badge** — colour coded:

| Colour | Status |
|--------|--------|
| Blue | Ongoing |
| Gold | Completed |
| Orange | Hiatus |
| Red | Dropped |
| Purple | Planned |

- **MANGA tag** for manga entries, so a novel and its manhwa are easy to tell apart
- **Chapter**: current / latest, e.g. "Ch 120 / 621" ("Ch – / 621" when not started). Shown in green when you're up to date
- **Progress bar**: how far through the site's chapters you are
- **Tooltip** (hover the card): chapters behind, how many of those are locked, and how many chapters the site lists

### Card Actions

| Action | How |
|--------|-----|
| Open full details / edit | Left-click the card |
| Mark the next chapter read | Click the **+1** button on the card (hover it to see which chapter it will record). It's greyed out when you're already at the site's latest chapter |
| Open source URL in browser | Click the **Link** button |
| Edit or Delete | Right-click for context menu |

---

## 7. Editing a Novel

1. Left-click any card, or right-click -> **Edit**
2. The Edit dialog opens pre-filled with all current data
3. Change whatever you need:
   - Chapter progress
   - Status, rating, notes
   - Cover image
   - Title, author, synopsis
4. Click **Save Novel**

Saving an edit changes only the fields **you changed** in the dialog. Anything else is kept as it is stored at the moment you click Save, so a chapter the browser extension recorded, or new chapters the auto-refresh found while the dialog was open, are not undone (before 2.4.0 they were). **Date Added**, **Read Count** and the cover are kept as they were unless you change them, and **Last Read** only moves if you changed **Current Chapter**.

If you change the **Source URL** to a series that's already in your library, the save is refused: a second copy of the same series wouldn't receive progress from the extension. A different entry with the **same title** (often the same novel from another site) asks before saving.

To delete a novel: right-click its card -> **Delete**. This also removes its cover image file from the `covers\` folder.

---

## 8. Tracking Reading Progress

### Updating Your Chapter

**Quick (one click):** Click the **+1** button on any card. It records the *next* chapter and updates the last-read timestamp:
- When the site's chapter list is known (every supported site except MangaFire, which stores only the newest chapter), +1 follows that list: 2 -> 2.5 -> 3, skips numbers the site doesn't have, and from **Not started** goes to the first chapter the site lists (0 or 0.01 if it has one)
- Otherwise it goes to the next whole chapter (45.5 -> 46), and from Not started to chapter 1. It never goes past the latest chapter the site lists: on 7.1 with 7.2 out, +1 records 7.2
- When you're already at the site's latest chapter, +1 is greyed out (Edit still lets you type any chapter)

**Precise:** Open the novel -> change the **Current Chapter** number -> Save. Decimals are allowed, and `Book 3 Ch. 17` for a novel numbered per book; clear the field to mark the novel as not started.

**Automatic (browser extension):** If you have the browser extension installed, your chapter updates as you read in the browser — see [Section 10](#10-browser-extension).

### Progress Indicators

| Indicator | Meaning |
|-----------|---------|
| Progress bar | With a chapter list: chapters read / chapters the site lists (so gaps, chapter 0 and decimals count correctly). Without one: current / latest |
| Chapters behind | How many chapters are left (card tooltip, Excel export) |
| Locked | How many of the chapters left are locked/paid on the site (Flame Comics); they still count as "behind" |
| Up to date | Nothing left to read: the chapter label turns green. Decimal chapters count exactly (7.1 of 7.2 is one behind, not up to date) |
| Percentage | Exact completion %, shown in the browser extension popup and the Excel export |

> **Upgrading from 2.0.x:** your library is converted automatically the first time 2.1.0 opens. Novels that were at chapter 0 become **Not started**, and the old "total chapters" becomes the latest chapter. After that, the library can't be opened by an older version: keep the dated copies in `backups\` if you might go back.

### Reading History

Every change to your reading progress (the **+1** button, the browser extension, or changing **Current Chapter** in the Edit dialog) records:
- **Last Read**: the timestamp of that update
- **Read Count**: total number of progress updates

Other edits and the startup auto-refresh don't change either value, so sorting by **Last Read** reliably brings back whatever you were reading most recently.

### Reading in the App

Click **Read** on a novel's card to open the chapter you're on. The reader is part of the app, so there is nothing extra to install. It loads the chapter's page from the site and shows only its text.

- **Full screen:** the reader always opens in full screen. `F11`, `Esc` or **Exit full screen** at the bottom makes it an ordinary window, and **Close** closes it.
- **Previous / Next** (`Alt+Left` / `Alt+Right`) change chapter. While you read, the next chapter is loaded in the background, so **Next** opens it at once. It counts as read only when you go there. (If you are signed in to the site inside the reader, the site itself may note that the next chapter was opened.) With Reader mode off, nothing is loaded ahead.
- **Chapter number:** the box between Previous and Next shows the chapter that's open. Type another number and press `Enter` to go there; `Ctrl+G` puts the cursor in the box, and `Esc` cancels. If the novel has no such chapter, the bottom of the window says which chapters it has. In a novel numbered per book, type `Book 3 Ch. 17` or just `b3 17`.
- **Back to chapter N** appears at the bottom after you go to a chapter this way, and takes you back to where you were. Typing the number of the chapter you came from does the same.
- **A− / A+** (`Ctrl+-` / `Ctrl+=`) and **Narrower / Wider** change the text, and **Reset** goes back to the normal size and width. **Theme** has seven color themes, and **More > Scrolling** sets how long the page glides. Your choices are remembered.
- **Reader mode** off shows the site's own page. The reader also does this by itself when it finds no chapter text, for example on the novel's own page, or on a check that asks you to confirm you're human.
- **More > Block ads** is off by default, since ads pay for the sites. It matters when you look at a site's own page: Reader mode shows only the chapter's text either way. Turned on, it uses the EasyList filter list, which is downloaded then and renewed once a week.
- **Progress:** going on to the next chapter updates your progress, also when you type its number. Opening any other chapter doesn't, so you can look ahead or back without losing your place. **Set as my progress**, at the bottom of the window next to the chapter number, saves the chapter that's open.
- When you come back to a novel, the reader continues where you stopped.

On Novelfire, NovelPhoenix and FreeWebNovel the reader opens any chapter at once. On Wuxiaworld, Flame Comics, MVLEMPYR and NovelHall it first asks the site for the chapter's link, which takes a few seconds. If the site doesn't give one, the reader opens the novel's page: pick your chapter there, and the reader continues from it next time. Manga aren't supported.

The next chapter is loaded in the background while you read, so **Next** opens it at once. This doesn't change your progress until you go there.

### The Story So Far

**Story** in the reader is for coming back to a novel after a long time. It covers the chapters before the one you're on, never later ones.

- **Story so far**: a recap with one section for every 100 chapters and how things stood where you stopped, the last ten chapters one by one, and a more detailed recap for every 25 chapters.
- **Big moments**: secrets, true names, deaths, betrayals and other things you shouldn't have forgotten, in order.
- **Characters**: what everyone did, chapter by chapter, and where their name stands in the text. You can also **right-click a paragraph** and choose **Who is…?**
- **Listen** reads the story so far out loud with the narrator's voice, like a "previously on". The small **Listen** next to a heading starts there.
- Click a chapter number to open that chapter. Your progress stays where it is, and **Back to chapter N** returns to where you were.

The notes are written once, by an AI model on your own computer, and kept in `story` in the app's data folder. This needs [Ollama](https://ollama.com) and a model, for example `ollama pull qwen3.5:9b` for a graphics card with 12 GB. Without it, chapters are still collected and you can search them for a name.

1. **Try 10 chapters** first to see if you like the notes. With several models installed you can choose another one and press **Start over**, for only the recaps or for everything.
2. **Do all chapters** loads your old chapters slowly, one every few seconds, and writes the notes. It can take hours for a long novel. Keep the reader open. You can stop at any time, and it goes on from there.
3. After that, each chapter you finish is added by itself.

An AI writes the notes, so there can be mistakes. **×** removes a wrong one, and **Same person as…** joins two names of one character. While you're listening the notes wait, because the voice needs the graphics card too. Old chapters can only be loaded where links have numbers: Novelfire, NovelPhoenix, FreeWebNovel and most of Wuxiaworld.

### Listening to a Chapter

**Listen** in the reader reads the chapter out loud. The voices come from [Paradox](https://github.com/NurAbir/Paradox), a separate free program that runs on your own computer, so install that first. The app looks for it in `Paradox` in your home, Desktop or Documents folder and asks if it isn't there.

- Reading starts with the first paragraph on the screen. **Click a paragraph** to read from there.
- The paragraph being read is marked, and the page follows it. Scroll away and it stops following until the marked paragraph is on the screen again.
- **Pause** (`Ctrl+P`) and **Stop** are at the bottom of the window, with the voices.
- **Narrator**, **Dialogue** and **Thoughts** each have their own **Voice**, **Mix** and **Speed** (0.5× to 2×). Dialogue is what stands between "double quotes" and thoughts between 'single quotes'. Both are read like the rest until you choose something else for them. A quoted name or single word stays with the narrator.
- Some novels put normal speech in single quotes. Choose the same voice for both there.
- **Mix** blends a second voice into the first. For example, the voice **Nicole** with some **Heart** in it is still soft, but easier to understand.
- **Continue to next chapter** goes on by itself when a chapter ends. This updates your progress, so turn it off if you listen to fall asleep.
- The first start takes a little while because the voice model has to load. The app stops Paradox again when you close the reader, unless you started it yourself.

If it doesn't start, look at `logs/paradox.log` in the app's data folder.

---

## 9. Auto-Refresh

Every time Library of Yore opens, and then **every 6 hours while it runs** (it can sit in the tray for days), it silently re-scrapes your **Novelfire, NovelPhoenix, Wuxiaworld, FreeWebNovel, MVLEMPYR, NovelHall, Flame Comics and MangaFire** titles in the background to check for new chapters, status changes, or updated synopsis text. No action is required: it happens automatically. Titles the site already marks **Completed** are skipped, since they won't get new chapters.

To check right away, use **View -> Check for New Chapters** (`Ctrl+Shift+R`). If a refresh couldn't reach a single site (typically at Windows sign-in, before the network is up), it tries again 10 minutes later, up to three times.

### What Gets Updated

| Field | Updated? |
|-------|---------|
| Latest chapter | Yes: the highest chapter the site lists |
| Chapter list and locked chapters | Yes (every supported site except MangaFire; see the README's Supported Sites table for how). Chapters that stop being locked are no longer counted as locked |
| Status | Yes: picks up Ongoing -> Completed transitions automatically. A novel you marked **Dropped** or **Planned** keeps your status |
| Synopsis | Yes — pulls the current synopsis text from the novel page |
| Cover image | No — covers are not re-downloaded on auto-refresh |
| Your current chapter | No — your reading progress is never overwritten |

### The Updated Badge

Any card that received a change during auto-refresh shows a small gold **Updated** badge in the top-right corner of its cover image. The badge stays visible for the rest of the session and disappears the next time the library is fully reloaded.

### Status Bar

While auto-refresh is running, the status bar at the bottom of the window shows:

> *Auto-refreshing 3 novel(s) in background…*

When complete, it changes to:

> *Auto-refresh complete — 3 novel(s) checked.*

Cards that changed show the Updated badge. All changes are saved together once the refresh finishes.

### Notes

- Auto-refresh runs entirely in the background — the UI stays fully responsive
- Titles from every supported site (Novelfire, NovelPhoenix, Wuxiaworld, FreeWebNovel, MVLEMPYR, NovelHall, Flame Comics, MangaFire) are refreshed
- If a site blocks plain requests (for example a Cloudflare "Just a moment..." check), the app loads the page in Microsoft Edge or Google Chrome in the background instead. Nothing opens on screen
- If a scrape fails for an individual novel (network error, site unavailable), it is silently skipped and the rest continue
- Novels are refreshed one at a time with a short pause between them, so a large library takes a little while to finish. When pages need the hidden browser, one browser is reused for the whole refresh instead of starting one per page

---

## 10. Browser Extension

The **Library of Yore Browser Extension** tracks the chapter you are reading in your browser and automatically updates your progress in the app — no clicking +1, no manual entry.

It works on **Novelfire**, **NovelPhoenix**, **Wuxiaworld**, **FreeWebNovel**, **MVLEMPYR**, **NovelHall**, **Flame Comics** (both novels and manga) and **MangaFire** (manga).

> **Download:** The extension is available in the [Releases](https://github.com/NurAbir/Library-of-Yore/releases) section on GitHub. Download `Library.of.Yore.Browser.Extension.zip` from the latest release.

### How It Works

The extension communicates with Library of Yore through a small local API server the app runs on `localhost:7337`. When you navigate to a new chapter, the extension:

1. Reads the current page URL and the novel title
2. Matches the URL against the novels stored in your library (same site, and the saved novel page's path must lead into the chapter's path). Only if that fails does it try the title, among novels saved from the same site
3. Extracts the chapter number from the URL or page content (on Flame Comics, from the page title, because Flame's chapter links contain no number; on MangaFire, from the chapter shown on the page, because its reader URL ends in an internal chapter id such as `8205410`, not the chapter number; NovelHall is read the same way). Decimal chapters such as 2.5 are kept. A number read from a URL like `chapter-2-5` could mean 2.5 or part 5 of chapter 2: the app keeps 2.5 only if the site's chapter list has it, otherwise it records chapter 2
4. If **Auto-sync** is on (it's off by default, see the popup's Settings) and the novel was matched **by URL**, sends a progress update when the chapter is newer than what is stored. A match by title alone is shown in the popup with a note, and waits for you to press **Sync**
5. The app updates the card immediately: chapter label and progress bar refresh in real time

Progress only ever moves forward: opening an older chapter never lowers what's stored. From **Not started**, any chapter counts, including chapter 0.

On sites that change chapters without reloading the page (Flame Comics' Previous/Next buttons), the extension notices each change and reports the new chapter too.

The card updates **live** even if the main window is hidden in the system tray.

### Adding a Novel from the Browser

On a series page or a chapter page that isn't in your library yet, open the popup and click **Add to Library**. The entry is created straight away with the page's title and link (and, on a chapter page, the chapter you're on as your progress); the app then fetches its cover, latest chapter and chapter list in the background and the card appears in the grid. You don't need to open the app.

- If the series is already in your library, the popup says so and nothing is added
- If a novel with the **same title** is already in your library from another site, the popup tells you, and the button changes to **Add anyway** in case you really want both

### One State per Tab

The extension remembers what each browser tab is reading, so the popup always describes the tab you opened it on, and **Sync** sends that tab's chapter (before 2.4.0 it showed whichever tab had reported last). The toolbar badge is per tab too.

### Version Check

If the extension and the app are different versions, the popup shows a note at the top. After updating Library of Yore, reload the extension (`chrome://extensions` -> reload, or **Load unpacked** the new folder) so they match.

### Installing the Extension

**Chrome, Edge, or Brave:**

1. Download and unzip `Library.of.Yore.Browser.Extension.zip` from the [Releases](https://github.com/NurAbir/Library-of-Yore/releases) page
2. Open your browser and go to:
   - Chrome: `chrome://extensions/`
   - Edge: `edge://extensions/`
   - Brave: `brave://extensions/`
3. Turn on **Developer mode** using the toggle in the top-right corner
4. Click **Load unpacked**
5. Select the unzipped `Library of Yore Browser Extension` folder
6. The Library of Yore icon appears in your browser toolbar

**Firefox:**

1. Go to `about:debugging#/runtime/this-firefox`
2. Click **Load Temporary Add-on**
3. Browse into the unzipped folder and select `manifest.json`

> **Firefox note:** Temporary add-ons are removed when Firefox restarts. For a permanent install the extension would need to be submitted to Mozilla Add-ons (AMO).

### Checking the Connection

Click the extension icon in your browser toolbar. The popup shows:

| Status | Meaning |
|--------|---------|
| Green dot | Library of Yore is running and the API server is reachable |
| Red dot, "App not running" | The app is not running. Launch Library of Yore first |

### Matching Novels

For the extension to update a novel, that novel must be saved in your library with a **Source URL** that matches the site you are reading on. The extension matches by domain and URL path — for example, if you saved `https://novelfire.net/book/shadow-slave`, reading any chapter URL under that path will be recognised as the same novel. The same applies to NovelPhoenix, e.g. `https://novelphoenix.com/novel/shadow-slave`, to MangaFire, e.g. `https://mangafire.to/title/zl363-lagg` (matched by the series id, so any language's chapter of that series matches), and to Flame Comics, e.g. `https://flamecomics.xyz/series/2` for the manhwa and `https://flamecomics.xyz/novel/8` for the novel (a manhwa chapter never updates the novel entry, and vice versa). On NovelHall the number at the end of the novel's link is what counts. MVLEMPYR's chapter links don't name the novel, so the extension takes the novel's link from the chapter page.

If a novel is not being detected, open the Edit dialog and confirm the Source URL is set to the novel's main page on the supported site.

---

## 11. System Tray & Background Mode

Library of Yore is designed to run quietly in the background so the browser extension always has somewhere to send updates — even when you are not actively using the app.

### Hiding to the Tray

When you click the **close button** on the main window, the app does **not** quit. Instead it hides to the Windows system tray (bottom-right corner of the taskbar, near the clock). The API server keeps running, so the browser extension continues working normally.

The first time you close the window in a session, a notification balloon appears:

> *"Still tracking in the background. Right-click the tray icon to quit."*

### Tray Icon Actions

| Action | Result |
|--------|--------|
| **Single-click** the tray icon | Reopens the main window |
| **Double-click** the tray icon | Reopens the main window |
| **Right-click -> Open Library** | Reopens the main window |
| **Right-click -> Quit** | Fully exits the app, stops the API server, and flushes the local library file |

### Fully Quitting

To stop Library of Yore completely:

- **File -> Exit** (or `Ctrl+Q`), or
- right-click its icon in the system tray and choose **Quit**.

Either one flushes any pending startup-refresh results, stops the API server, closes the library file, and removes the tray icon. Simply closing the window is not enough — that only hides it to the tray, unless you change the setting below.

### Quitting When You Close the Window

Turn off **File -> Keep Running in Tray When Closed** and closing the window quits the app completely. The browser extension can then only update your progress while the window is open or minimized. The option isn't shown if your desktop has no system tray, because closing the window always quits there.

### Starting with Windows (Optional)

On the first normal launch, Library of Yore asks whether it may start automatically when you sign in to Windows. Answering stores your choice, and the app never asks again. You can change it at any time from **File -> Start with Windows**.

When enabled, Windows launches the app at login using your own account's startup settings (the per-user `Run` key), so **no administrator rights are needed**. The app starts hidden in the system tray — it does not open a window at login — so the browser extension is ready to sync as soon as you start reading. Turning the option off removes the startup entry cleanly.

---

## 12. Search, Filter & Sort

### Search

Type in the search box (left sidebar). Matches novels where the search text appears in the **title**, **author**, or **notes** fields. Case-insensitive. Results update as soon as you pause typing.

### Filter by Status

Toggle the checkboxes to show or hide novels in each status:

- Ongoing
- Completed
- Hiatus
- Dropped
- Planned

Only checked statuses are displayed. If you uncheck **all** of them the library shows an empty list with a reminder to check at least one status — it does not fall back to showing everything.

### Sort Options

| Option | Order |
|--------|-------|
| **Last Read** | Most recently updated first |
| **Title** | A -> Z alphabetical |
| **Rating** | Highest rated first |
| **Date Added** | Newest additions first |
| **Progress %** | Most complete first |

---

## 13. Importing & Exporting Your Library

### Exporting

Click **Export** in the toolbar (or **File -> Export Library…**, `Ctrl+E`), choose a location and pick the file type:

| Type | Best for |
|------|----------|
| **Excel (.xlsx)** | Reading, sharing, sorting in a spreadsheet. Not meant for importing back |
| **JSON (.json)** | A complete copy of your list: every field (link, chapters, chapter list, progress, dates, notes) and can be imported again on any PC |
| **CSV (.csv)** | The same fields as JSON in a table; opens in Excel with accented and CJK titles intact |
| **XML (.xml)** | The same fields as JSON, for other tools |

Covers aren't inside any export; an import re-downloads them from their links.

### Importing

Click **Import** in the toolbar (or **File -> Import Library…**, `Ctrl+I`) and choose a file. These are understood, recognised by their content, not by their name:

| File | Where it comes from | What's in it |
|------|---------------------|--------------|
| JSON, CSV or XML exported by Library of Yore | **Export**, above | Everything |
| NovelPhoenix library export (JSON, CSV or XML) | Your NovelPhoenix library page | Titles and your reading status (Reading, Plan to Read, ...). No links |
| MangaFire export: CSV | MangaFire's export | Titles, your status (folder) and the chapter you're on. No MangaFire links. **The best of MangaFire's three files** |
| MangaFire export: XML (MyAnimeList format) | MangaFire's export, or MyAnimeList itself | Titles, status, chapter, score. Only series that have a MyAnimeList entry, so it can hold fewer than the CSV |
| MangaFire export: TXT | MangaFire's export | Titles and status only |
| Any other CSV, JSON or XML | Another tracker, a spreadsheet | Anything with a **title** column. Columns named like url/link, author, chapter/progress, status, notes, rating, genres are picked up too |

A Novelfire export (if Novelfire offers one) has the same format as NovelPhoenix's: the app reads it the same way, and a file whose name contains "novelfire" is looked up on Novelfire. Wuxiaworld and FreeWebNovel don't offer a library export.

**The preview.** Before anything changes, a window lists every entry and what will happen to it:

| Shown as | Meaning | Ticked? |
|----------|---------|:--:|
| New | Not in your library yet | Yes |
| Same title already in library (site) | You have a novel with this title, often the same one from another site | No (tick to add it anyway) |
| Already in library; progress X -> Y | The same series, and the file has you further along | Yes (updates your chapter; never moves it back) |
| Already in library / Listed twice in this file | Nothing to do | Can't be ticked |

Statuses are translated: Reading -> Ongoing, Plan to Read -> Planned, On-Hold -> Hiatus, Dropped, Completed. "Unknown" becomes Ongoing until the next refresh fills in what the site says. NovelPhoenix's "favorite" flag isn't imported.

**Files without links** (NovelPhoenix, MangaFire): pick the site to look the titles up on (the preview suggests one). After you click **Import**:

1. Your library is copied to `backups\library-before-import-<date>.json` first, so an import can always be undone by putting that file back as `library.json`
2. The entries are added at once and appear in the grid
3. In the background, each title is looked up on the site; a page is used only if its title matches **exactly** (ignoring case and punctuation), so a wrong guess never becomes a wrong link. Its cover, latest chapter and details are filled in. A progress window shows how far it is, and **Stop** halts it (what's done stays done)
4. At the end, entries whose page couldn't be found are listed: open each with **Edit**, paste its series link and click **Fetch Metadata**

MangaFire's search only works in a real browser, so each MangaFire title takes several seconds (Microsoft Edge or Google Chrome must be installed): a few hundred titles can take an hour or more. You can keep using the app meanwhile. Titles in MyAnimeList's romanized form (e.g. Korean titles) may not match MangaFire's English titles and will be listed for a manual link.

### Excel Columns

| Column | Description |
|--------|-------------|
| Title | Novel title |
| Author | Author name |
| Status | ongoing / completed / hiatus / dropped / planned |
| Type | Novel / Manga |
| Current Chapter | Your last read chapter ("Not started" if none; "Book 3 Ch. 17" in a novel numbered per book) |
| Latest Chapter | Highest chapter the site lists (blank if unknown) |
| Chapters Behind | Chapters left to read (blank if unknown) |
| Locked Behind | How many of those are locked on the site |
| % Complete | Calculated completion percentage |
| Source URL | Link to the novel page |
| Source | novelfire / novelphoenix / wuxiaworld / freewebnovel / mvlempyr / novelhall / flamecomics / mangafire / manual |
| Last Read | ISO 8601 timestamp |
| Date Added | When you first added it |
| Rating | Your 0–10 rating |
| Genres | Comma-separated |
| Notes | Your personal notes |

Notes or titles that begin with "=" are written as text, so Excel doesn't try to treat them as formulas.

### Uses

- Human-readable backup alongside your local library file
- Share your reading list
- Analyse your reading history in Excel/Sheets
- Reference when setting up on a new machine

---

## 14. Settings & Configuration

Settings are saved to:

```
%LOCALAPPDATA%\LibraryOfYore\config.json
```

Open this file in any text editor to edit manually.

### Available Settings

| Key | Default | Description |
|-----|---------|-------------|
| `theme` | `dark` | Reserved for future use, not currently read (the app always uses its dark theme) |
| `window_size` | `[1200, 800]` | Reserved for future use — the app now detects your screen size on launch and opens maximized automatically, so this value isn't currently read |
| `default_sort` | `last_read` | Reserved for future use, not currently read (the app always starts sorted by Last Read) |
| `startup_prompt_shown` | `false` | Set to `true` once the first-run "Start with Windows?" question has been answered |
| `run_at_startup` | `false` | Remembers your answer. The real switch is the per-user Windows `Run` key, which **File -> Start with Windows** edits |
| `close_to_tray` | `true` | Closing the window hides the app in the system tray. `false` quits instead. **File -> Keep Running in Tray When Closed** switches it |
| `reader_mode`, `reader_block_ads` | `true`, `false` | The reader's **Reader mode** and **Block ads** buttons |
| `reader_font_size`, `reader_width` | `20`, `760` | Text size and column width in the reader, in pixels |
| `reader_theme` | `Night` | The reader's colors: `Night`, `Black`, `Nord`, `Forest`, `Plum`, `Sepia` or `Paper` |
| `reader_scrolling` | `Smooth` | `Quick`, `Smooth` or `Extra smooth` |
| `paradox_folder`, `paradox_port` | (empty), `8756` | Where Paradox is, and the port of its server |
| `listen_voice`, `listen_mix`, `listen_mix_amount`, `listen_speed` | `af_heart`, (empty), `Some`, `1.0` | The narrator's voice, what is mixed into it, and its speed |
| `listen_dialogue`, `listen_dialogue_mix`, `listen_dialogue_mix_amount`, `listen_dialogue_speed` | (empty), (empty), `Some`, `0` | The same for the dialogue. Empty and `0` mean like the narrator |
| `listen_thoughts`, `listen_thoughts_mix`, `listen_thoughts_mix_amount`, `listen_thoughts_speed` | (empty), (empty), `Some`, `0` | The same for thoughts |
| `listen_continue` | `true` | Go on to the next chapter when one ends |
| `check_for_updates` | `true` | Check GitHub for a new version once a day. **Help -> Check for Updates Automatically** switches it |
| `last_update_check` | (empty) | When the last automatic check ran |
| `skipped_version` | (empty) | A version you chose **Skip This Version** for; it isn't offered again (a manual check still shows it) |

### Update Check

Once a day (about 30 seconds after the app starts, and again while it runs) Library of Yore asks GitHub whether a newer release exists. If one does, it shows what's new with three choices: **Download** opens the release page in your browser, **Skip This Version** never mentions that version again, and **Later** asks next time. Nothing is downloaded or installed by the app itself: install the new version over the old one (your library is kept) and reload the browser extension. When the app is hidden in the tray, a tray notification appears instead and the question waits until you open the window. **Help -> Check for Updates…** checks right away, and also tells you when you're already up to date.

### Reset to Defaults

Delete `config.json` and restart the app. It recreates the file with all defaults. (Your startup choice is also stored in Windows itself; the next launch will simply ask again.)

---

## 15. Data Backup & Migration

### Full Backup

Copy the entire folder:

```
%LOCALAPPDATA%\LibraryOfYore\
```

This includes `library.json` (all novel metadata and reading history), the `covers\` folder (every cover image) and the `backups\` folder (daily snapshots).

### Restore

Copy that same folder back to `%LOCALAPPDATA%\LibraryOfYore\` — on the same PC or a new one — and launch Library of Yore.

### Moving to Another PC

1. On the old PC: copy the `%LOCALAPPDATA%\LibraryOfYore\` folder to a USB drive or cloud folder
2. On the new PC: install Library of Yore
3. Copy the folder to `%LOCALAPPDATA%\LibraryOfYore\` on the new PC (overwriting the empty one created on first launch)
4. Launch Library of Yore — your full library appears

### Upgrading from a Pre-2.0 (MongoDB) Install

You don't need to do this manually — see [Section 4](#4-first-launch--import-wizard). If you skipped the import and want to run it again, use **File -> Import Existing MongoDB Library…** from the menu bar (as long as MongoDB is still installed and running).

### Portable Backup (Export)

**Export** as JSON for a single file holding your whole list (every field except the cover images). **Import** it on another PC to get everything back; covers are re-downloaded. Excel is for reading only.

---

## 16. Building from Source

This section is for developers who want to modify and rebuild the app.

### Prerequisites

```cmd
pip install -r requirements.txt
playwright install chromium
```

`playwright install chromium` is optional if Microsoft Edge or Google Chrome is installed: the browser fallback (Novelfire, NovelPhoenix, MangaFire) tries those first and only uses Playwright's own Chromium as a last resort.

### Running in Development

```cmd
python main.py
```

### Build Commands

| Command | Output |
|---------|--------|
| `build.bat` | One click: installs the packages, then builds `dist\LibraryOfYore.exe`, the single portable file |
| `build_release.bat` | One click: everything for a release in `release\` (portable app, installer, extension zip, `SHA256.txt`). Needs Inno Setup 6 |
| `python build.py` | `dist\LibraryOfYore.exe`, with the packages you have installed |
| `python build.py --release` | Same as `build_release.bat`, with the packages you have installed |
| `python build.py --folder` | `dist\LibraryOfYore\` — folder build, faster startup |
| `python build.py --clean` | Cleans build artifacts, then builds |

> **Single-file vs folder build:**
> `--onefile` (default for `build.bat`) packs everything into one `.exe`. It extracts itself to a temp folder on each launch, which adds several seconds to startup. `--folder` is faster to launch but produces a folder with many files. Choose `--onefile` for distribution, `--folder` for development/debugging.

> **Note on `--exclude-module`:** as of v1.4.0, the build passes `--exclude-module numpy --exclude-module pandas --exclude-module matplotlib`. None of these are used by the app — `openpyxl` only imports numpy *optionally*, and PyInstaller has a history of bundling numpy incompletely, which can crash the built exe with `AttributeError: module 'numpy' has no attribute 'short'`. Excluding it lets openpyxl's own fallback handle the missing import cleanly.

> **The reader is checked in every build.** The build opens the finished app once as `LibraryOfYore --check-reader` and stops with an error if the built-in reader doesn't work in it. PyInstaller itself only warns when a package such as `PyQt6-WebEngine` is missing.

### Adding a New Scraper

1. Create `scrapers/mysite.py` inheriting from `BaseScraper`
2. Implement `SOURCE_NAME`, `DOMAIN_PATTERNS`, and `scrape(url)`
3. Register it in `scrapers/__init__.py` -> `get_scraper_for_url()`
4. Add `scrapers.mysite` to `COMMON_HIDDEN_IMPORTS` in `build.py`. The batch files use that list too. A scraper missing from it still works when run from source but silently breaks in the built `.exe`
5. Set `result.latest_chapter` as a chapter string (use `utils.chapters.parse_chapter`). If the site shows its full chapter list, also fill `result.chapter_list` (and `locked_list`) so progress follows the real list; see `scrapers/flamecomics.py`. For a manga site whose list can't be trusted, `scrapers/mangafire.py` shows the simpler approach (newest chapter only)
6. If the site should also support the browser extension's live chapter tracking, add its domain to `Library of Yore Browser Extension/manifest.json` (content-script matches), a detector function in `content.js`, and the domain to `background.js`'s `novelHosts` list
7. If the site has novels and the reader can't work out a chapter's link from its number, implement `chapter_links(url, chapter)` in the scraper and add the domain to `LOOKUP_SITES` in `utils/reading.py`

---

## 17. Troubleshooting

### App Won't Open (Silent Crash)

If double-clicking the `.exe` does nothing or the window flashes and disappears:

1. Look for **`crash_log.txt`** in the same folder as `LibraryOfYore.exe`
2. Open it — the full Python traceback is there
3. The most common causes are listed below

| Error in crash_log.txt | Fix |
|------------------------|-----|
| `ModuleNotFoundError` | Rebuild with the latest `build.bat` (v1.0.1+) |
| `AttributeError: module 'numpy' has no attribute 'short'` | Rebuild with v1.4.0+ — `numpy`/`pandas`/`matplotlib` are now excluded from the build since they're unused and PyInstaller was bundling numpy incompletely |
| `UnicodeDecodeError` / `charmap codec` / `PermissionError` / `FileNotFoundError` on `library.json` | Since v2.0, this is repaired automatically on the next launch (see below) — only worth checking `%LOCALAPPDATA%\LibraryOfYore\` isn't read-only or locked by a sync tool if the automatic repair itself reports failure |
| `FileNotFoundError: assets/logo.ico` | Make sure the `assets/` folder is present when building |
| Qt platform plugin error | Reinstall from a fresh build |

### Library File Won't Load / Looks Corrupted

**Symptom:** The app used to crash right on startup with an error about `library.json` (e.g. `UnicodeDecodeError` or `charmap`), or opens with an unexpectedly empty library.

Since v2.0, Library of Yore checks `library.json` on every startup and repairs it automatically — you shouldn't need to do anything by hand:

1. **Wrong-encoding file** (the most common cause — usually a file saved by an early 2.0 build on Windows): re-decoded and repaired **in place**. Nothing is lost; you'll see a one-time message confirming this.
2. **Genuinely unreadable main file, but the automatic backup is fine**: restored from `library.json.bak` (a snapshot taken before every save). A few very recent changes might be missing.

If you need to go back further than the last save (for example, to undo a change you regret), the `backups\` folder holds one dated copy of `library.json` per day for the last 7 days. Quit the app from the tray, copy the dated file over `library.json`, and relaunch.
3. **Neither the file nor the backup can be read**: set aside as `library.json.broken-<timestamp>` so the app can still start with an empty library. If you have an existing MongoDB library, use **File -> Import Existing MongoDB Library…** to bring your novels back (see [Section 4](#4-first-launch--import-wizard)).

If you ever see a message saying the file **couldn't** be moved or repaired automatically (rare — usually because something else has it locked, e.g. a cloud-sync tool actively writing to it):

1. Close Library of Yore completely (right-click the tray icon -> Quit)
2. Make sure nothing else has `%LOCALAPPDATA%\LibraryOfYore\library.json` open (check antivirus/sync-tool activity)
3. Relaunch — the same automatic repair described above will run again

If a cloud-sync tool (OneDrive, Dropbox, etc.) is set to sync `%LOCALAPPDATA%`, it can occasionally lock the file mid-write — excluding that folder from sync avoids this.

### Existing MongoDB Library Not Detected

**Symptom:** You upgraded from a pre-2.0 version, but the Import Wizard never appeared.

- The check only looks at `localhost:27017` (or a custom URI saved in an old `config.json`) — make sure MongoDB is installed **and running** the first time you launch 2.0
- The automatic check only runs once, before `library.json` exists. If you already have an (empty) local library, use **File -> Import Existing MongoDB Library…** instead

### Extension Shows "Disconnected"

**Symptom:** The extension popup shows a red Disconnected status.

- Library of Yore is not running. Launch it from your Start Menu, Desktop shortcut, or the startup folder.
- Check the Windows system tray — the app may already be running hidden there. Click the tray icon to confirm.
- If the app is running and the extension still shows disconnected, check Windows Firewall isn't blocking `localhost:7337`.

### Card Not Updating from the Extension

**Symptom:** You read a new chapter in the browser but the card in the app does not update.

- Open the novel's Edit dialog and confirm the **Source URL** is set to the novel's main page URL on the reading site (not a chapter URL)
- Verify the URL domain matches — e.g. the novel must be saved with a `novelfire.net` source URL if you are reading on Novelfire
- Check the extension popup: it should show the novel title it detected. If it says "This novel isn't in your library yet", neither the URL nor the title matched a saved novel
- **After updating Library of Yore, reload the extension** too: open `chrome://extensions/` (or `edge://extensions/`), click the reload icon on the extension (or **Load unpacked** the new folder again), then refresh the browser tab. An old copy of the extension doesn't know about newer sites such as MangaFire
- If the popup shows *This page wasn't recognised as a chapter* followed by a path, that is what the extension saw on a supported site: for MangaFire the popup also shows what the page offered as a chapter label (tab title, headings, selected chapter); send that text so the detector can be fixed
- Auto-sync is **off** by default: turn it on in the popup's **Settings**. It only syncs automatically when the novel was matched by its URL; a title-only match needs a click on **Sync**

### Scraping Fails

**Symptom:** "Scrape Failed" or "Could not extract title" message.

- Verify the URL opens correctly in your browser
- The website may have changed its layout — use **Manual Entry** instead
- When a site blocks plain requests, the app retries in a hidden browser: Microsoft Edge (preinstalled on Windows 10/11) or Google Chrome. If neither is installed, the error says so; install one of them
- Webnovel.com is not supported — it uses aggressive anti-bot protection

### Synopsis Shows a "Summary" Prefix

**Symptom:** Synopsis text starts with "SummaryThe story begins..." or "DescriptionIn a world where...".

Update to **v1.3.0** — the scraper now strips leading `Summary`, `Description`, and `Synopsis` labels automatically, including variants with or without a colon separator.

### Novel Status Is Wrong (Shows Ongoing When Completed)

**Symptom:** A completed novel is still marked Ongoing after adding.

Update to **v1.3.0** — earlier versions read status from the entire page text blob, which caused story synopsis words like "completed his journey" to false-match. v1.3.0 uses targeted CSS selectors on the status badge element only.

### Chapter Count Is Wrong

**Symptom:** A novel with 2111 chapters shows as 111, or shows 0.

- Update to **v1.0.1** — this was a regex bug in `novelfire.py` where `\d{1,3}` capped at 3 digits
- After updating, delete and re-add the novel to re-scrape the correct count

### App Crashes on Launch with a numpy AttributeError

**Symptom:** `crash_log.txt` shows `AttributeError: module 'numpy' has no attribute 'short'`, traced through `openpyxl\compat\numbers.py`.

- `openpyxl` optionally uses numpy if it's present, but PyInstaller can bundle numpy incompletely, leaving a broken copy that crashes on import
- Update to **v1.4.0** — the build now excludes numpy, pandas, and matplotlib entirely (none of which the app actually uses), so `openpyxl` falls back cleanly instead
- If you're building from source yourself, do a clean rebuild (`python build.py --clean` or delete `dist\`/`build\` first) so the excluded modules actually drop out of the new build

### Installer Says "LibraryOfYore.exe Not Found" Even Though It's There

**Symptom:** Compiling `installer.iss` directly (not via `build_release.bat`) fails at compile time with a "could not find LibraryOfYore.exe" error, even though the exe is sitting right there in `dist\`.

- This was an Inno Setup preprocessor quirk — its relative `FileExists()` checks resolve against the compiler's *current working directory*, not the script's own folder, so it could fail depending on how you launched the compile
- Update to **v1.4.0** — `installer.iss` now anchors those checks to its own folder and also auto-detects onefile vs. folder builds, so it finds the exe regardless of how or where you compile from
- If you still hit this (e.g. a build living in a completely different location), pass the folder containing the exe manually: `ISCC.exe installer.iss /DMyDistDir="C:\path\to\folder"`

### Cover Image Won't Load

- Check your internet connection
- Click **Fetch Metadata** again — the cover URL may have expired
- Use **Load from File** to manually set a local image

### After Updating, the App Looks the Same (No Import Button) or Add to Library Fails

The previous version is still running, usually hidden in the system tray, and only one copy can run at a time. From 2.4.0 on, starting the new version tells you which version is running; an older one simply brought its own window back. Right-click the tray icon, choose **Quit**, then start the new version. To see which version is running, open `http://127.0.0.1:7337/health` in your browser. After updating the app, also reload the browser extension at `chrome://extensions`.

### Import Says the File Can't Be Used

- The file must be a `.csv`, `.json`, `.xml` or `.txt` library export. A CSV needs a **title** column
- XML files that declare a DOCTYPE or entities are refused on purpose (no library export needs them)
- Saved by Excel in an old format? Save the CSV again as "CSV UTF-8"; a Windows-1252 file is still read, but UTF-8 keeps every character

### Imported Entries Have No Link

The title couldn't be matched exactly on the site. Open the entry with **Edit**, paste the series link, and click **Fetch Metadata**. The next refresh keeps it up to date from then on.

### Excel Export Fails

- Make sure the target folder is writable (try Desktop or Documents)
- Check that the file isn't already open in Excel
- Ensure you have at least one novel in your library

### App Is Slow to Start

This is normal for the single-file portable `.exe`: it holds a whole browser engine for the reader, and unpacks itself to a temporary folder every time it starts. For a faster start, use the installer (`LibraryOfYore_Setup.exe`) instead; your library stays the same.

### "Title is required" Error When Saving

**Symptom:** Clicking Save Novel immediately shows a "Title is required" validation error before any data is filled in.

Update to **v1.3.0** — earlier versions had Qt's `autoDefault` button behaviour triggered when pressing Enter in any field (including the URL input after scraping), which fired Save before the form was populated. v1.3.0 fully blocks Enter from triggering any button in the dialog.

---

## 18. Keyboard Shortcuts

| Shortcut | Action |
|----------|--------|
| `Ctrl + N` | Add new novel |
| `Ctrl + R` | Refresh library |
| `Ctrl + E` | Export the library (Excel, CSV, JSON or XML) |
| `Ctrl + I` | Import a library file |
| `Ctrl + Shift + R` | Check the sites for new chapters now |
| `Ctrl + Q` | Exit the app completely |
| `F5` | Refresh library |
| `Enter` (in Add/Edit dialog URL field) | Trigger Fetch Metadata |
| `Ctrl + G` (in the reader) | Type a chapter number to go to |
| `Alt + Left` / `Alt + Right` (in the reader) | Previous / next chapter |
| `F11` (in the reader) | Full screen on or off; `Esc` leaves it too |

---

## 19. FAQ

**Q: Is my data stored online or shared with anyone?**
No. Everything is stored locally in a JSON file on your own machine. There are no accounts, no cloud sync, and no telemetry.

**Q: Can I run this on macOS or Linux?**
On Linux, yes: run it from source or build a standalone file, see [Linux](README.md#linux) in the README. macOS isn't tested, but `python main.py` should work after installing the dependencies. The `.bat` build scripts and the installer are Windows-only.

**Q: How many novels can I store?**
Comfortably into the thousands — a personal reading list is tiny by JSON-file standards. Your practical limit is disk space for cover images.

**Q: The exe is slow to open. Is something wrong?**
No, this is expected with the portable `.exe`. It unpacks itself to `%TEMP%` every time it starts. The installed version doesn't need to, so it opens faster.

**Q: Does it work with manga?**
Yes, on Flame Comics and MangaFire. On MangaFire, add a series link such as `https://mangafire.to/title/zl363-lagg`: it's saved as a **Manga** entry and the extension tracks the chapter you're reading, in any language. MangaFire's full chapter list isn't stored, so **+1** moves to the next whole chapter. On Flame Comics, add a series link such as `https://flamecomics.xyz/series/2`: it's saved as a **Manga** entry (with a MANGA tag on its card), the full chapter list is fetched, and the browser extension tracks the chapter you're reading, including when you use Flame's Previous/Next buttons. Progress is tracked; chapter pages aren't downloaded. If you follow both a novel and its manhwa (e.g. Omniscient Reader's Viewpoint), add each separately: they're kept apart and never update each other.

**Q: Can I add support for other novel sites?**
Yes. See [Section 16 — Adding a New Scraper](#adding-a-new-scraper).

**Q: Why was Webnovel.com removed?**
Webnovel uses Cloudflare and JavaScript-heavy anti-bot protection that makes reliable scraping impossible without constant maintenance.

**Q: How do I back up my library?**
Copy the `%LOCALAPPDATA%\LibraryOfYore\` folder for a complete backup (includes covers), or **Export** as JSON for a single file you can import again anywhere (covers are re-downloaded). See [Section 15](#15-data-backup--migration).

**Q: Can I edit the config file directly?**
Yes. `%LOCALAPPDATA%\LibraryOfYore\config.json` is plain JSON. Edit with any text editor. Delete it to reset all settings to defaults.

**Q: Do I need to keep the app window open for the browser extension to work?**
No. Close the window and Library of Yore hides to the system tray. The API server stays running and the extension keeps tracking your chapters. Use **File -> Exit** (or **Quit** from the tray menu) when you want to fully stop the app.

**Q: How do I make the app start automatically with Windows?**
On the first launch the app asks. You can also turn it on or off at any time from **File -> Start with Windows**. It starts hidden in the tray at login and needs no administrator rights. See [Section 11](#11-system-tray--background-mode).

**Q: Where do I download the browser extension?**
From the [Releases](https://github.com/NurAbir/Library-of-Yore/releases) page on GitHub. Download `Library.of.Yore.Browser.Extension.zip` from the latest release and follow the instructions in [Section 10](#10-browser-extension).

**Q: Can I bring in my library from NovelPhoenix or MangaFire?**
Yes. Export it on the site, then **Import** it here; see [Section 13](#13-importing--exporting-your-library). Wuxiaworld and FreeWebNovel have no export to import.

**Q: Will the app tell me about new versions?**
Yes, once a day it checks GitHub and offers the download page. Turn it off under **Help -> Check for Updates Automatically**.

**Q: Which novels get auto-refreshed?**
At startup and every 6 hours: titles from every supported site (**Novelfire**, **NovelPhoenix**, **Wuxiaworld**, **FreeWebNovel**, **MVLEMPYR**, **NovelHall**, **Flame Comics** and **MangaFire**), except those the site marks Completed. MangaFire's own Completed status isn't read, so its titles are always re-checked.

**Q: Why does a Flame title show chapters as "behind" that I can't read for free?**
Locked (paid) chapters still exist on the site, so they count as behind. The card tooltip shows how many of them are locked, e.g. "12 behind, 8 locked".

**Q: Can I turn off auto-refresh?**
There is no toggle yet. The refresh runs in the background and is non-intrusive — the UI remains fully responsive throughout. A setting to disable it is planned for a future release.

**Q: The synopsis still shows "Summary..." after updating.**
Make sure you replaced `scrapers/novelfire.py` with the v1.3.0 version and rebuilt (or replaced the `.exe`). For novels already in your library, trigger a re-fetch by opening Edit and clicking Fetch Metadata again.

---

<div align="center">

**Happy Reading!**

*Library of Yore v3.1.0*

The built-in reader, Linux support and the **Keep Running in Tray When Closed** option were contributed by [@Musstavo](https://github.com/Musstavo).

</div>
