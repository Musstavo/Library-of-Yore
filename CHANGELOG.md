# Changelog

All notable changes to Library of Yore.

## [Unreleased]

### Added
- **Listen in the reader** (#16): with [Paradox](https://github.com/NurAbir/Paradox) installed, **Listen** reads the chapter out loud with a local voice. The paragraph being read is marked and the page follows it, clicking a paragraph reads from there, and it can go on to the next chapter by itself. The narrator, the dialogue and the thoughts can each have their own voice, mix of two voices, and speed. The app starts Paradox's server when it's needed and stops it when the reader closes. Paradox isn't included: if it's missing, **Listen** shows where to download it.
- **Story so far.** For coming back to a novel after a long time: a recap of the chapters you've finished and what each character did, never from later chapters. Right-click a paragraph to ask who someone is. A local AI model writes the notes once, through [Ollama](https://ollama.com), and they're kept in the app's data folder.

## [3.1.0] - 2026-12-26

Go to any chapter by its number in the reader, and two new sites. The built-in reader these changes build on is by [@Musstavo](https://github.com/Musstavo) ([#15](https://github.com/NurAbir/Library-of-Yore/pull/15)).

### Added
- **Go to a chapter by its number in the reader:** the box between **Previous** and **Next** shows the chapter that's open. Type a number and press `Enter` (`Ctrl+G` puts the cursor there). Going to a chapter this way doesn't change your progress, unless it's the very next one, and **Back to chapter N** takes you back to where you were. A number the novel doesn't have is answered with the chapters it does have.
- **The reader loads the next chapter while you read**, so **Next** opens it at once. Your progress changes only when you go there.
- **The reader opens in full screen.** `F11`, `Esc` or **Exit full screen** makes it an ordinary window.
- **MVLEMPYR** (mvlempyr.io) and **NovelHall** (novelhall.com) (#14): adding novels, checking for new chapters, the reader and the browser extension. Both give the full chapter list.

- **Novels that start again at chapter 1 in each book** (a few on NovelHall) show their chapters as **Book 3 Ch. 17** or **Volume 4 Ch. 83** everywhere: cards, Edit window, reader, extension and exports. You can type them like that, or shorter (`b3 17`).

### Changed
- **Reader: Wuxiaworld and Flame Comics novels open at your chapter the first time too.** The reader now asks the site for the chapter's link. Before, it opened the novel's page and you had to find the chapter there.
- **A site's name is never used as a novel's name.** An entry that was saved under its site's name gets the novel's real name at the next check for new chapters, and the extension no longer matches chapters to such a name.
- The Edit window says so when a chapter you typed can't be read, instead of saving the novel as not started.
- The build says when it starts packing the installer, which takes a few minutes and shows nothing until it's done.
- README and manual: the sizes of the downloads are corrected (about 250 MB for the portable app, about 170 MB for the installer).
- Version bumped to 3.1.0 everywhere (app, extension manifest, installer, README, manual and changelog).

## [3.0.0] - 2026-12-25

Read your novels inside the app. The built-in reader was contributed by [@Musstavo](https://github.com/Musstavo). Thank you!

### Added
- **Built-in reader** (#8): **Read** on a novel's card opens the chapter you're on inside the app. It loads the site's own page and shows its text without the rest of the page, with previous/next buttons, text size, column width, seven color themes and smooth scrolling. Going on to the next chapter updates your progress, and the reader remembers where you stopped. For novels, not manga. By [@Musstavo](https://github.com/Musstavo) in [#15](https://github.com/NurAbir/Library-of-Yore/pull/15).
- **Block ads** in the reader, for when you look at a site's own page (EasyList filter list). Off by default. By [@Musstavo](https://github.com/Musstavo) in [#15](https://github.com/NurAbir/Library-of-Yore/pull/15).
- **The reader is part of both downloads**, the portable `.exe` and the installer, so there is nothing extra to install. Both are larger because of it: they now contain a browser engine.
- **One-click release build:** `build_release.bat` installs the packages and puts the portable app, the installer, the extension's zip and their SHA-256 checksums in `release\`. `build.bat` makes only the portable app.

### Fixed
- **Reader: clicking Read on a chapter that is already open** no longer loses the chapter number and your place, or makes the next chapter open partway down.
- **Reader: a page that failed to load can be opened again** with **Read**, and a page that reloads by itself (after a check that you're human, for example) is picked up.
- **Reader: the chapter number and Set as my progress are always visible.** They moved to the bottom of the window, because the toolbar hid them when it was too narrow.
- **Reader: turning Block ads on or off keeps your place** in the chapter, and **Read** brings back a minimized reader.
- **A build without the reader is no longer possible by accident.** PyInstaller only warned when a package was missing, and the finished app then said the reader wasn't installed. Every build is now opened once to check that its reader works.

### Changed
- `build.bat` and `build_release.bat` now run `build.py`, so there is one list of modules to maintain instead of three. They install the packages into `.build_env` and leave your own Python alone.
- Version bumped to 3.0.0 everywhere (app, extension manifest, installer, README, manual and changelog).

## [2.5.0] - 2026-12-24

Linux support, and a choice of what closing the window does. Both were contributed by [@Musstavo](https://github.com/Musstavo). Thank you!

### Added
- **Linux support from source** (#7): the README explains running, building and adding the app to the application menu (`tools/install_linux.sh`). CI now runs the tests and builds the app on Linux too. By [@Musstavo](https://github.com/Musstavo) in [#11](https://github.com/NurAbir/Library-of-Yore/pull/11).
- **File -> Keep Running in Tray When Closed.** On by default, as before. Turn it off and closing the window quits the app. By [@Musstavo](https://github.com/Musstavo) in [#13](https://github.com/NurAbir/Library-of-Yore/pull/13).

### Fixed
- **Linux: the library is kept in `~/.local/share/LibraryOfYore`** instead of a Windows-style `~/AppData/Local` folder. A library already in the old folder stays in use.
- **Linux: the packaged app no longer passes its own libraries on to the web browser**, which could stop links or the browser fallback from opening.
- **Linux: "Start with Windows" is hidden**, since it could never be turned on there.
- **Linux: `build.py` reports the right file name.**

All of these Linux fixes are by [@Musstavo](https://github.com/Musstavo) in [#11](https://github.com/NurAbir/Library-of-Yore/pull/11).

### Changed
- Version bumped to 2.5.0 everywhere (app, extension manifest, installer, README, manual and changelog).

## [2.4.0] - 2026-12-21

Import and export, adding novels from the browser extension, a new-version check, and fixes for eleven bugs.

### Added
- **Import a library** (**File -> Import Library…**, `Ctrl+I`, or the new **Import** button) from CSV, JSON, XML or TXT. Understood formats, recognised by their content:
  - Library of Yore's own export (every field).
  - **NovelPhoenix's library export** (JSON, CSV, XML: id, title, status, favorite, notes). Novelfire runs the same template; a file of the same shape named after Novelfire is looked up there. "favorite" is not imported.
  - **MangaFire's export**: CSV (title, chapter, folder, MyAnimeList/AniList/MangaUpdates links), XML in MyAnimeList's format, and TXT ("### Reading" sections). The CSV is the most complete. A MyAnimeList export is read the same way.
  - Any other list with a title column; common column names (url, link, author, chapter, status, notes, rating, genres) are recognised.
- **Import preview.** Every entry shows what will happen: new (ticked), same title already in the library (not ticked), same series with further progress (an update that only moves progress forward), or nothing to do. Statuses are translated (Reading -> Ongoing, Plan to Read -> Planned, On-Hold -> Hiatus); "Unknown" is left for the next refresh.
- **Links found after importing.** Site exports carry titles but no links, so each title is looked up in the background (NovelPhoenix/Novelfire: the page made from the title, then the site's search; MangaFire: its `/browse` search). A page is used only if its title matches exactly; anything not found is listed for a manual link. Covers, latest chapters and details are filled in at the same time, with a progress window and a Stop button.
- **A copy of the library before every import**, in `backups\library-before-import-<date>.json`.
- **Export to CSV, JSON or XML** alongside Excel (**File -> Export Library…**). These keep every field and can be imported again on another PC; covers are re-downloaded.
- **Add to Library from the browser extension.** On a series page or a chapter page that isn't in your library, the popup's **Add to Library** creates the entry at once (with the chapter you're on) and the app fetches its cover and chapters in the background. A same-title entry from another site needs a second click (**Add anyway**); the same series is never added twice. New local API endpoint: `POST /add`.
- **New-version check.** Once a day the app asks GitHub for the latest release and offers **Download** (opens the release page), **Skip This Version** or **Later**; **Help -> Check for Updates…** checks now; **Help -> Check for Updates Automatically** turns it off. When the app is hidden in the tray, a tray notification appears instead and the question waits for the window.
- **Extension/app version warning** in the popup when the two differ.
- **Check for new chapters while the app runs:** every 6 hours, plus **View -> Check for New Chapters** (`Ctrl+Shift+R`).
- One headless browser is reused for a whole refresh or import instead of one per page, which makes sites that need it (MangaFire) much quicker to work through.

### Fixed
- **Saving the Edit dialog no longer undoes progress made while it was open.** It used to write back everything it had loaded, so a chapter the extension recorded (or new chapters the refresh found) in the meantime was lost. Save now applies only the fields you changed, on top of what is stored at that moment.
- **Wuxiaworld novels numbered book.chapter (Coiling Dragon's 21.044) show real progress.** They had no chapter list, so 21.040 and 21.044 both rounded to 21: "Up to date" with four chapters unread, +1 jumping to chapter 22, and "chapters behind" counting books. Their chapter list is now built from the site's book groups.
- **Decimal latest chapters are compared exactly** (MangaFire's 7.1 of 7.2 is one behind, not up to date), and +1 never steps past the latest chapter.
- **The same series can't be added twice** (Add dialog, import, extension). Before, the second copy never received progress from the extension. For duplicates left by older versions, the most recently read copy now gets the progress.
- **The extension popup shows the tab you're on.** It used to show, and sync, whichever tab had reported last. The toolbar badge is per tab too.
- **Chapters that stop being locked are no longer counted as locked** on Wuxiaworld novels without a full chapter list.
- **Excel export: text starting with "=" stays text.** A note such as "=reread from vol 3" was saved as a broken formula.
- **New chapters are picked up while the app runs** (see Added). Before, a library sitting in the tray for days only refreshed at launch, and a refresh at Windows sign-in, before the network was up, reached nothing and wasn't retried.
- **The local API refuses requests for any host but this machine.** A web page could point its own domain at 127.0.0.1 (DNS rebinding) and then read the library and change progress, because the browser treated the API as that page's own origin.
- **One stalled connection no longer freezes the API.** It now serves requests in parallel with a timeout per connection, and rejects a negative Content-Length (which made it wait for data forever).
- **+1 is disabled (and greyed out) at the site's latest chapter.** It used to move progress past it, so reading the real next chapter later counted as "not newer".
- **Starting a new version while an older one runs in the tray now says so.** The new copy used to bring the old window forward and quit, so an upgrade seemed to do nothing (and the extension kept talking to the old version). It now names the running version and asks you to quit it from the tray first. The installer also closes a running copy before replacing its files.
- **The extension explains an app that's too old** for Add to Library, instead of showing "Not found".

### Changed
- URL and title matching moved to `utils/matching.py`, shared by the extension API, the Add dialog and the importer.
- The toolbar's **Export Excel** button is now **Export**, with an **Import** button beside it.
- Version bumped to 2.4.0 everywhere (app, extension manifest, installer, README, manual and changelog).

## [2.3.2] - 2026-11-16

A MangaFire correctness and cleanup release.

### Fixed
- **MangaFire: a lone "read first chapter" button no longer hides another language's real chapter list.** The scraper preferred the English list even when English held only the single first-chapter button while another language held the full list, so the latest chapter came back unknown (or from the site's prose). A language with a real list is now preferred.
- **The extension reads the series title correctly on MangaFire's current reader pages.** The tab title is "Title - Chapter N"; the detector only understood "Title Manga, Chapter N" and fell back to the URL slug, so the popup (and the title fallback) showed the slug instead of the series name.

### Changed
- Verified the MangaFire scraper against a real, rendered series page: the title, author, cover, synopsis and latest chapter are all read correctly (genres keep the app-wide five-item cap).
- Version bumped to 2.3.2 everywhere (app, extension manifest, installer, README, manual and changelog).

## [2.3.1] - 2026-11-04

A correctness and reliability release: quitting, startup with Windows, duplicate imports, locked chapters, URL matching, filtering and cover files.

### Added
- **Start with Windows (opt-in).** On the first normal launch the app asks whether it may start automatically when you sign in. The answer is remembered and is also available any time under **File -> Start with Windows**. It uses the per-user `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` key, so no administrator rights are needed. At login the app starts hidden in the system tray.
- **One running copy.** Launching the app again now brings the existing hidden window back instead of opening a second copy that shares the same library file and fights over port 7337.

### Fixed
- **File -> Exit now exits.** It used to call `close()`, which the close-to-tray handler turned into a hide. Exit (and the tray's Quit) now flush pending refresh results, stop the extension API, close the library and remove the tray icon. Closing the window still hides to an active tray, as before.
- **Closing with no usable system tray** now quits instead of leaving an invisible process with no way back.
- **A port-7337 collision no longer crashes startup.** If another copy or program owns the port, the app warns and keeps working without extension sync.
- **Re-importing a MongoDB library no longer duplicates every novel.** Inserts are idempotent by id, and duplicate rows left by older builds are collapsed when that id is saved again.
- **Wuxiaworld's locked (paid advance) chapters are kept even when the site gives no full chapter list.** They were dropped before, so "locked behind" showed nothing for those novels.
- **Chapter links saved as Source URL no longer break extension matching.** Source URLs are stored as the series page (for example `/book/shadow-slave`), and existing entries saved with a `/chapter-5` URL now match later chapters too.
- **Unchecking every status filter shows an empty list** with a "check at least one status" note, instead of unexpectedly showing the whole library.
- **Unknown site status is left unknown** instead of being guessed as "ongoing", so a novel you marked Hiatus isn't flipped back on refresh. A site reporting "dropped" is recorded separately and no longer becomes a reader-only status that can never update again.
- **The extension's Sync button is disabled after a successful sync** instead of remaining clickable and re-posting the same update.
- **Cover files match their content.** Covers are re-encoded as JPEG, or kept with their real `.png`/`.webp`/`.gif` extension when they can't be decoded, instead of every file being named `.jpg`.
- Scraper detection matches the URL's hostname, so `https://novelfire.net.evil.example/...` is no longer treated as Novelfire.
- **Title sorting is A -> Z** (it was always descending, so Title sorted Z -> A).
- **`config.json` is written atomically**, so a crash during a settings save can't leave a truncated file.
- **MangaFire's readiness check** no longer relies on the meaningless substring `"hap"` (part of the word "chapter"); it waits for a real chapter list.
- **`last_scraped` is saved even when a refresh changes nothing visible**, so "last checked" stays accurate.
- **Fetch Metadata can't be started twice at once** by pressing Enter repeatedly; a duplicate-fetch guard covers metadata and cover downloads.

### Changed
- Documentation covers the new startup prompt/menu, the corrected exit behaviour, the meaning of an empty status filter, and the current MangaFire limitations.
- Version bumped to 2.3.1 everywhere (app, extension manifest, installer, README, manual and changelog).

## [2.3.0] - 2026-11-04

MangaFire (mangafire.to) joins the supported sites, for manga, manhwa and manhua. Tested by the maintainer on real MangaFire pages.

### Added
- **MangaFire in the scraper pool.** Paste a series link, `https://mangafire.to/title/{id}-{slug}`. Older `/manga/{slug}.{id}` and `/read/...` links work too, because the site redirects them to the series page.
- **Series are identified by their short id** (for example `zkw8p`), which stays the same when the slug changes (the site redirected `/read/lag.zl363/...` to `/title/zl363-lagg`). The app, the scraper and the browser extension all match on the id, so a saved series keeps matching whichever URL format or language you read it in.
- **Browser extension tracking for MangaFire.** MangaFire's reader URL is `/title/{id}-{slug}/chapter/{internal chapter id}`, and that last part (for example `8205410`) is an internal id, not the chapter number. The extension identifies the series from the URL and reads the chapter number from the page (tab title, `og:title`, headings, then the selected item). Right after you move to another chapter, while the page may still show the previous one, the old value is skipped for a few seconds instead of being reported. Older reader URLs ending in `chapter-{N}` still work. If no chapter number is found, the popup shows the page's path and what the page offered, to tell an outdated extension apart from an unfamiliar page.
- **Scraper details.** Title, author, genres, synopsis, cover and the latest chapter, read from links, structured data and the page's visible text, so nothing depends on one markup shape. The latest chapter is found by four fallbacks: chapter-shaped links, links to the series whose text reads "Chapter N", the page's "Chapter N: ..." lines, and the site's own "latest chapter N" sentence. A site-wide genre list in a menu is never taken as the series' genres, and a bare number in a URL is never taken as a chapter. Whatever can't be found is left empty rather than guessed.
- **Loaded in a real browser.** MangaFire fills its chapter list in with JavaScript from an API that other open-source tools report is gated by a per-session token, so a plain request only gets the page shell. `fetch_html` takes an optional `ready` check: a plain response that isn't ready is retried in the browser (Microsoft Edge or Google Chrome, then Playwright's Chromium), which waits for it; a page that loads but never becomes ready is still used. Without `ready`, every other site behaves as before.
- **Easier troubleshooting.** After a fetch the add dialog lists what wasn't found (including a cover that was found but couldn't be downloaded) and where the page the app received was saved: `mangafire_last_page.html` in the app's `logs` folder (`%LOCALAPPDATA%\LibraryOfYore\logs`). `tools/capture_mangafire.py` does the same from the command line, saves a test fixture and prints what the scraper extracted.
- Cover images that the image host refuses are retried once with the series page as the Referer, the way a browser requests them.
- Tests: `tests/test_mangafire.py`, `tests/test_fetch_ready.py`, `tests/test_cover_download.py`, `tests/test_mangafire_dialog.py`, and `tests/test_extension_detector.py`, which runs the extension's detector under Node with scripted pages (skipped when Node isn't installed). One test checks that every site the extension detects is also registered in its manifest, background script and popup.

### Changed
- A refresh may now correct an entry's Novel/Manga type for MangaFire as well as Flame Comics (`TYPE_AWARE_SOURCES` in `database/models.py`); the add/edit dialog reads the same list, so the two can't drift apart.
- MangaFire pages that haven't rendered carry the same generic title ("MangaFire - Read Manga Online Free") on every route; the scraper and the extension reject it instead of saving it as a series title.
- Docs: the User Manual's auto-refresh section and FAQ list all six sites (they named only three); the README and manual no longer describe the browser fallback as Novelfire-only, explain that after updating you must also reload the browser extension, and note that MangaFire is the one site without a stored full chapter list; the README's setup steps and project tree use the real repo folder name `Library-of-Yore`; CONTRIBUTING's "Adding a New Scraper" steps cover manga sites, JavaScript-filled pages and sites whose chapter URLs carry only an internal id.

### Known limitations
- Only the newest MangaFire chapter is stored, not the full chapter list, so **+1** moves to the next whole chapter. MangaFire reportedly redesigned its site in mid-2026, and an older open-source downloader reports its chapter list was split into pages of 20, so one rendered page may not hold every chapter; a partial list would skew progress.
- MangaFire's Completed/Releasing status is not read: its filter menu uses the same words, and a wrong match would overwrite your own status. Set the status yourself.
- A MangaFire fetch needs Microsoft Edge or Google Chrome installed and can take around 20 seconds. If the site shows an automated-browser verification page the fetch fails with a message; the extension still tracks your progress.
- A series page that shows only one chapter is treated as "latest chapter unknown".
- MangaFire changes its layout from time to time. If a field comes back empty or the extension stops recognising chapters, the saved `mangafire_last_page.html` and the popup's hint show exactly what the app received.

## [2.2.0] - 2026-09-30

Every supported site now has browser-extension tracking, startup auto-refresh and a full chapter list. NovelUpdates support is removed.

### Added
- **Full chapter lists for Novelfire, NovelPhoenix, FreeWebNovel and Wuxiaworld** (Flame Comics already had one), so +1, "chapters behind" and % follow each site's real chapters. How each is known, verified against the live sites:
  - **Novelfire / NovelPhoenix:** chapter links are numbered by position, 1 … N with no gaps (checked on 11 novels, including ones whose last chapter is titled "Epilogue"), so the chapter count on the novel page is the whole list. No extra requests.
  - **FreeWebNovel:** same numbering (checked on 7 novels); the total comes from the site's own chapter-list endpoint in one small request.
  - **Wuxiaworld:** read from the data the novel page already carries (chapter ranges and counts per book). When a novel's books don't add up exactly, or it uses old book.chapter numbering (Coiling Dragon: 21.044), it falls back to the next whole chapter.
- **Locked chapters on Wuxiaworld:** paid "advance" chapters are counted, like Flame's.
- **Startup auto-refresh for Wuxiaworld and FreeWebNovel.** Every title from a supported site is now refreshed (except ones the site marks Completed).
- **Real-browser fallback for every scraper.** If a site blocks a plain request (e.g. a Cloudflare "Just a moment..." page), the page is loaded in a hidden browser instead: Microsoft Edge (on every Windows 10/11 PC), then Google Chrome, then Playwright's Chromium. Before, only Novelfire and NovelPhoenix had a fallback, and it needed Playwright's own browser, which the packaged app doesn't include.

### Changed
- **Novelfire / NovelPhoenix** parsing reads the page's header stats (chapter count, status), genres and cover directly instead of scanning the whole page text. NovelPhoenix now reuses the Novelfire scraper (same site template).
- **FreeWebNovel** reads its metadata tags (status, author, genres, latest chapter) and the real synopsis (it used to pick up the site's generic "Read … online" description). Old `/{slug}.html` links still work.
- **Wuxiaworld** status comes from the novel's tags ("Ongoing"/"Completed"); the numeric status field doesn't match what the site shows (it's 0 for Emperor's Domination, which is ongoing).
- **Browser extension:** Wuxiaworld URLs like `cd-book-21-chapter-44` are recorded as 21.044, matching the site's numbering; FreeWebNovel chapter pages link to `/novel/{slug}` entries.

### Removed
- **NovelUpdates support**, completely: scraper, build entries, extension permissions and site lists, and documentation. NovelUpdates hosts no chapters, its release lists are per translator group, and its full list needs a signed-in session. Existing library entries with a NovelUpdates link stay in the library; they just won't auto-fill or sync. Change their Source URL to the site you read on.

## [2.1.0] - 2026-09-28

Decimal chapters, a real "Not started" state, progress based on each site's actual chapter list, and **Flame Comics** support for both web novels and manga.

> **Library format change.** Your library is converted automatically the first time 2.1.0 opens. Versions before 2.1.0 can't read the converted file, so keep the dated copies in `backups\` if you might go back.

### Added
- **Flame Comics (flamecomics.xyz), novels and manga.** Paste a `/novel/N` or `/series/N` link (a chapter link works too). The scraper reads the page's embedded data, which includes every chapter, locked ones too, instead of the page text: flattened text runs a chapter number into its price ("Chapter 621" + "50 embers" reads as "Chapter 62150 embers").
- **Browser extension support for Flame Comics.** Flame's chapter links carry no chapter number, so the number comes from the page title. Flame also changes chapters without reloading the page (Previous/Next), which the extension previously couldn't see at all: it now watches for in-page chapter changes on every supported site.
- **Novel / Manga type** on every entry (set automatically for Flame, editable in the dialog), shown as a MANGA tag on cards. Title-based matching only considers entries of the same type, so a manhwa chapter never updates the novel of the same name.
- **Chapter lists.** Where a site provides its full chapter list (Flame Comics), it's stored compactly as ranges (`"0.01,1-755"`, not 756 numbers) and progress follows it: +1 goes 2 -> 2.5 -> 3 and skips gaps; "chapters behind" and % count real entries, so chapter 0, decimals, missing numbers and lists that start part-way are all handled.
- **Locked chapters** (Flame's paid chapters) are counted: still "behind", with the locked count shown separately (card tooltip, Excel export).
- **Excel export** columns: Type, Latest Chapter, Chapters Behind, Locked Behind.
- `utils/chapters.py`: one place for chapter parsing, range storage and progress, with tests.

### Changed
- **Chapter numbers are decimals** everywhere: model, Add/Edit dialog, API, extension. Stored as canonical strings ("12", "2.5", "0.01") and compared exactly, never as floats.
- **"Not started" is its own state.** An empty Current Chapter means not started; chapter 0 is a real chapter. Existing entries at 0 are converted to Not started (the old format couldn't tell the two apart).
- **"Total chapters" is now "Latest chapter"**, the highest chapter number the site lists. Before, scrapers returned a chapter *count*, so a novel with chapters 0-755 ("756 Chapters") was never "up to date" after reading 755.
- **+1** records the real next chapter from the site's list when known, otherwise the next whole chapter.
- **Startup auto-refresh** now includes Flame Comics, skips titles the site marks Completed, and saves all changes in one write instead of rewriting the file once per novel. It re-reads each novel before saving, so progress recorded meanwhile isn't overwritten.
- **Extension progress is forward-only and exact.** The app decides with exact decimal comparison; any chapter (including 0) counts from Not started. A number read from a URL like `chapter-2-5` is marked ambiguous: kept as 2.5 only if the site's list has 2.5, otherwise recorded as chapter 2.
- **App logo is easier to see.** The icon (window, taskbar, tray) is now cropped to the logo's circle with a clean edge instead of a fuzzy dark margin, so the badge fills its space; new sizes 24 px added. The sidebar logo is larger (46 px, was 30 px). The full-size artwork is kept as `assets/logo.png`; the cropped version is `assets/logo_icon.png`.
- The API's `/progress` accepts decimal chapters; novel data returned by the API now includes `latest_chapter`, `next_chapter`, `chapters_behind`, `locked_behind` and `content_type` (`total_chapters` is kept as an alias of `latest_chapter`).

### Fixed
- **Decimal chapters were garbled or lost.** Qt signals typed as int turn any float (even 2.0) into a garbage number without an error; chapter signals now carry strings or whole scrape results. The extension's `parseInt` turned "2.5" into 2.
- **Shared chapter parser** (used by the five text-based scrapers): "Chapter 45.5" became 45; any word starting with "ch" after a number matched ("Reads 2024 chess" gave 2024); the first match on the page won even when it was a count or someone else's chapter; and as a last resort it took the biggest number anywhere on the page. It now keeps decimals, prefers an explicit "Latest Chapter N", accepts only whole-word "N Chapters", reads chapter-link labels by highest number regardless of page order, ignores Prologue/Extra/Epilogue labels, and returns nothing rather than a guess.
- NovelUpdates' fallback took the first number in any info row mentioning "chapter".
- **Card layout:** the status row was squeezed until badges were clipped ("ONGOING" showed as "NGOIN") and long titles ran into the cover. Cards are now a little taller, titles take exactly two lines (ending in "…" if longer; the full title is in the tooltip), the status badge is never squeezed, and the chapter text shortens itself ("Ch 1234.5 / 2100.5" -> "1234.5 / 2100.5") when space is tight. The MANGA tag moved onto the cover's top-left corner, styled neutrally so it reads on any cover.
- **Status badge colors were wrong.** Qt reads 8-digit hex colors as #AARRGGBB, not CSS's #RRGGBBAA, so tinted colors built by appending an alpha came out as different colors (the blue Ongoing badge rendered olive green). All tinted colors now use rgba().

## [2.0.2] - 2026-09-28

Bug-fix release. No new features and no change to the library file format beyond one added field; 2.0.x libraries open as-is.

### Fixed
- **Library file could be corrupted by a background read.** The browser-extension API thread read `library.json` without the lock, through the same open file handle the app writes with. A read landing mid-save moved that shared handle and could leave the file truncated or with stale bytes at the end (invalid JSON), which the startup repair then "fixed" by rolling back to `library.json.bak`. `library.json` is now written atomically (temp file, then swapped into place), no file handle is shared, and every read and write goes through one lock. A regression test reproduces the old failure.
- **Editing a novel wiped fields the form doesn't show.** Every save from the Edit dialog reset **Date Added** to now and **Read Count** to 0, and dropped the cover's source URL and scrape info. Edits now change only the fields on the form. The cover file is only rewritten when you actually change the cover, and **Clear Cover** now deletes the old file instead of leaving it behind.
- **"Last Read" was set by every save**, including the startup auto-refresh and plain edits, so sorting by Last Read was scrambled on every launch. It now changes only on real reading progress: **+1**, the browser extension, or changing Current Chapter in the Edit dialog.
- **Auto-refresh overwrote your own status.** A novel you marked **Dropped** or **Planned** flipped back to the site's status (e.g. Ongoing) on the next launch. The site's status is now stored separately (`site_status`); your Dropped/Planned is never overwritten, while other statuses still follow the site (e.g. Ongoing -> Completed) as before.
- **Wrong novel matched from a chapter URL.** The extension's URL matching compared raw string prefixes and looked for the stored slug anywhere in the path, so `/series/1` matched `/series/12/…`, and a slug like `2` matched any chapter URL containing the digit 2. Matching is now by whole path segments; the slug fallback ignores numeric ids and hex chapter tokens.
- **Title fallback was too loose.** It searched author and notes as well as titles and took whichever hit was read most recently. It now compares titles only, stays on the same site, and refuses to guess when two entries share a title (e.g. a novel and its manhwa).
- **Local API origin check.** `http://localhost.<anything>` passed the check meant for `http://localhost`. Origins are now matched exactly (extension origins, `localhost`, `127.0.0.1`), and progress updates must be sent as JSON, which stops an ordinary web page from firing a silent cross-site update.
- **Add/Edit dialog froze while downloading a cover.** Cover downloads now run in the background.
- **Search re-read the library and every cover file on each keystroke.** Search now waits for a short pause in typing, and cover images are cached in memory.
- **Keyboard shortcuts documented in the manual didn't exist.** Added **Ctrl+N** (Add Novel), **Ctrl+E** (Export), **Ctrl+R** / **F5** (Refresh). The manual's "Delete selected novel" shortcut was removed (the grid has no selection).
- About dialog listed Webnovel.com (removed long ago) and omitted three supported sites.
- The "still running in the tray" notification now shows once per session instead of on every close.

### Changed
- **Browser extension:** looks up a novel with one request carrying both the chapter URL and the title. **Auto-sync now only happens when the novel was matched by its URL**; a title-only match shows a note in the popup and waits for you to press Sync.
- **Startup auto-refresh** pauses 1.5 s between novels instead of requesting them back to back.
- The **+1** button now also counts toward Read Count, the same as an extension update.
- `source_name` is now set correctly for all five supported sites (Wuxiaworld, FreeWebNovel and NovelUpdates entries were saved as "manual").

### Added
- **Daily backups:** besides `library.json.bak` (the previous save), one dated snapshot per day is kept in `%LOCALAPPDATA%\LibraryOfYore\backups\`, newest 7.
- **Tests** (`tests/`, run with `python -m pytest tests`) covering storage concurrency, edit field preservation, status handling, URL/title matching and the API's origin and content-type checks.
- **`tools/check_version.py`:** fails if the version in `config.py`, the extension manifest, `installer.iss`, README, user manual and this changelog disagree. Both the tests and the version check now run in CI.

> Note: v2.0.1 was tagged on GitHub without a changelog entry.

## [2.0.0] - 2026-09-26

### Removed
- **MongoDB dependency.** The app no longer requires an external database server of any kind.

### Added
- **Local JSON storage.** Novels now live in `library.json` inside the app's data folder (`%LOCALAPPDATA%\LibraryOfYore\`), backed by TinyDB — same "insert/query a dict" model as before, just without a server to install or keep running. A `library.json.bak` snapshot is written before every save as a crash safety net.
- **Local cover images.** Cover files are now saved directly under a `covers\` folder next to `library.json`, instead of MongoDB's GridFS.
- **One-time MongoDB import.** On first launch, if a pre-2.0 MongoDB library is detected on the machine, an import wizard offers to copy every novel and cover image into the new local store before you continue — skippable, and safe to leave MongoDB uninstalled afterward. Also available any time from **File -> Import Existing MongoDB Library…**.
- **New app logo/icon** — `assets/logo.png` and `assets/logo.ico` replaced with a new circular emblem (open book + archway design); the `.ico` was regenerated at the same six sizes as before (16/32/48/64/128/256) so the taskbar, window, and installer icons stay crisp.

### Changed
- `database/connection.py` and `database/models.py` rewritten around TinyDB + local cover files; `NovelRepository`'s public methods (`insert`, `update`, `delete`, `get_by_id`, `get_all`, `save_cover`, `get_cover`, `update_chapter_progress`, `export_to_list`) keep the same signatures, so the API server, Add/Edit dialog, and novel cards needed no changes.
- The first-run **Setup Wizard** is now an **Import Wizard** (`ui/setup_wizard.py`) — it no longer asks anyone to install or start anything; it only appears when an old MongoDB library is actually found.
- `requirements.txt` / `build.py` / `build.bat` / `build_release.bat`: added `tinydb`. `pymongo` and `gridfs` are kept for now, solely to power the one-time legacy import inside the built `.exe`.
- Version bumped to **2.0.0** (major bump reflecting the storage-engine change) across `config.py`, `installer.iss`, and the browser extension's `manifest.json`.

### Fixed
- Deleting a novel's cover image when replacing it in the Add/Edit dialog previously reached directly into the database layer (`self.repo.fs.delete(...)`) with a raw string id, which GridFS silently rejected. Replaced with a proper `NovelRepository.delete_cover()` method that actually removes the file.
- `library.json` writes now explicitly use UTF-8 (`database/connection.py`). Without this, TinyDB opens the file using the OS's default locale encoding — a legacy codepage like `cp1252` on many Windows machines — which cannot represent many characters that real scraped novel titles/authors/synopses contain (CJK, accented letters, smart quotes, emoji), crashing with `'charmap' codec can't encode character...`. This affected both normal saves and the MongoDB import wizard.
- An unreadable `library.json` (most commonly a file saved by a build with the encoding bug above, still holding raw `cp1252` bytes on Windows) no longer hard-crashes the app on every launch, and no longer requires re-importing from MongoDB either: startup now re-decodes it as `cp1252` and, if that parses cleanly, repairs it in place as proper UTF-8 — the exact same novels, losslessly. Only if that isn't possible does it fall back to the automatic `.bak` snapshot (repairing that the same way if needed), and only as a last resort does it quarantine the file as `library.json.broken-<timestamp>` so the app can at least start. The quarantine step also no longer claims success if the move itself fails (e.g. a locked file) — it now says so plainly instead.
- `ui/__init__.py` still imported the old `SetupWizard` name after it was renamed to `ImportWizard` — fixed.

## [1.5.0] - 2026-07-20

### Added
- **Screen-aware launch** — the app now detects the primary screen's available geometry on startup and opens maximized (windowed full-screen) to fill it, instead of a hardcoded 1300x850 window
- **Responsive grid** — the novel grid's column count is now computed from the actual scroll-viewport width and recalculated (debounced) on window resize, so the layout adapts whether you're on a small laptop screen or an ultrawide monitor
- **`ui/theme.py`** — a centralized design-system module (palette, radii, typography, shared QSS fragments) used by the main window, novel cards, Add Novel dialog, and setup wizard, so all four stay visually consistent going forward
- Refined dark theme: antique-gold accent on a charcoal-slate palette, drop-shadowed novel cards, a branded sidebar header, and a primary-styled "+ Add Novel" button

### Changed
- **List view removed** — the app now only offers the cover grid; the Grid/List toggle button and the `View -> Grid View / List View` menu items have been removed
- First-run **setup wizard** now uses the shared dark theme (previously it had no styling at all and looked out of place next to the rest of the app)
- App version is now read from `config.APP_VERSION` everywhere (window title/about dialog, `main.py`, browser extension manifest, installer) instead of being hardcoded separately in each place

### Fixed
- **Version drift** — `config.py` reported `1.0.0`, the installer reported `1.4.0`, and the About dialog reported `v1.0`, all simultaneously; now a single source of truth
- **Tray restore bug** — reopening the window from the system tray called `showNormal()` unconditionally, silently un-maximizing it every time even if it had been maximized before being hidden
- **Fixed 5-column grid** — the novel grid previously always laid out 5 columns regardless of window size, wasting space on large screens and risking clipped/overlapping cards on narrow ones (the horizontal scrollbar is intentionally disabled); columns are now computed from the real available width
- Removed the orphaned `grid_view` config default, which was never actually read by the app

## [1.4.0] - 2026-07-10

### Added
- **NovelPhoenix.com scraper** (`scrapers/novelphoenix.py`) — NovelPhoenix runs on the same underlying site template as Novelfire, so this mirrors `novelfire.py`'s parsing strategy (title/author/cover/synopsis/status/genre selector cascade, chapter-count regex); registered in `scrapers/__init__.py` and added to PyInstaller hidden-imports in `build.bat`, `build_release.bat`, and `build.py`
- **Browser extension support for NovelPhoenix.com** — new detector in `content.js` matching NovelPhoenix's `/novel/{slug}/chapter-{N}` URL pattern (Novelfire uses `/book/{slug}/chapter-{N}` — similar but not identical); domain added to `manifest.json` content-script matches, `background.js`'s tab-tracking host list, and the popup's supported-sites badge list
- **`installer.iss` build-mode auto-detection** — the installer script now detects whether `dist\LibraryOfYore\LibraryOfYore.exe` (folder build) or `dist\LibraryOfYore.exe` (onefile build) exists and adapts automatically, instead of hardcoding one layout; a build living elsewhere can be pointed to manually with `ISCC.exe installer.iss /DMyDistDir=<folder containing LibraryOfYore.exe>`

### Changed
- Startup auto-refresh (previously Novelfire-only) now also re-scrapes NovelPhoenix novels in the background
- `add_novel_dialog.py` now tags novels added from a NovelPhoenix URL with `source_name = "novelphoenix"`
- `installer.iss`'s build-detection checks are now anchored to ISPP's `SourcePath` instead of plain relative paths

### Fixed
- **`AttributeError: module 'numpy' has no attribute 'short'` crash on startup** — `openpyxl`'s compat layer optionally imports `numpy` if present, but PyInstaller frequently bundles a broken/partial copy of it. Library of Yore never uses numpy directly, so `build.bat`, `build_release.bat`, and `build.py` now pass `--exclude-module numpy` (plus `pandas` and `matplotlib`, also unused) so `openpyxl` cleanly falls back to `NUMPY = False` instead of crashing on a half-imported module
- **`installer.iss` failing to find `LibraryOfYore.exe` when compiled standalone** — Inno Setup's preprocessor resolves relative `FileExists()` checks against the compiler's *current working directory*, not the script's own folder. This made the installer work when `build_release.bat` called `ISCC.exe` from the project root, but fail with a false "exe not found" error when the script was compiled on its own (e.g. via the Inno Setup IDE) from a different working directory
- `build.bat` and `build_release.bat` were each missing `--hidden-import scrapers.novelphoenix` — hidden imports are now consistent across all three build paths (`build.py`'s shared list, `build.bat`, `build_release.bat`)

## [1.3.0] - 2026-05-22

### Added
- **Auto-refresh on startup** — all Novelfire novels are silently re-scraped in a background thread when the app opens; latest chapter count, status, and synopsis are written to the database and reflected on cards immediately, with no UI blocking
- **Updated badge** — cards that received new data during auto-refresh display a gold badge in the top-right corner of their cover image for the duration of the session
- **`NovelRefreshWorker` (QThread)** — dedicated background worker that drives the startup refresh; emits `novel_updated(novel_id, total_chapters, status, synopsis)` per novel and `finished(count)` when done; status bar shows progress and completion message
- **`update_status()` on `NovelCard`** — updates the status badge label and colour in place without rebuilding the card
- **`update_latest_chapter()` on `NovelCard`** — updates total chapters and recalculates the progress bar percentage live
- **`mark_updated()` on `NovelCard`** — shows the gold Updated badge overlay

### Fixed
- **Synopsis shows "Summary..." prefix** — `novelfire.py` now strips any leading `Summary`, `Description`, or `Synopsis` label (with or without a colon) from the scraped synopsis text
- **Synopsis includes "Show More" button text** — trailing `Show More`, `Show Less`, `Read More`, and `...more` strings are stripped from the synopsis after extraction
- **Novel status detected incorrectly** — status is now extracted using targeted CSS selectors (`.status`, `.novel-status`, `.label-status`, etc.) rather than scanning the entire page text, preventing synopsis words like "completed his journey" from false-matching as a Completed status
- **"Title is required" fires before the form is filled** — `keyPressEvent` is now overridden on the Add Novel dialog to fully block Enter/Return from triggering any button; Enter in the Source URL field still triggers Fetch Metadata via `returnPressed`
- **`QMessageBox` confirmation after scrape leaks Enter key to Save** — the blocking information pop-up after a successful scrape has been replaced with an inline green status label below the URL field
- **`setDefault(True)` / `autoDefault` on dialog buttons** — `setDefault` removed and `setAutoDefault(False)` applied to all seven buttons in the Add Novel dialog as a secondary safeguard

## [1.0.1] - 2026-04-25

### Fixed
- **Chapter numbers with 4+ digits** (e.g. 2111) no longer truncate to the last 3 digits — `novelfire.py` was using `\d{1,3}` regex (max 3 digits); now uses the shared `_extract_chapter_number()` method from `BaseScraper` which handles any digit length
- **Read count never incremented** — `update_chapter_progress()` in `models.py` was nesting `$inc` inside `$set`, making MongoDB treat it as a literal field value; fixed to use `$inc` as a top-level update operator
- **`build.bat` missing hidden imports** — `database.connection` and `database.models` were absent, causing `ModuleNotFoundError` on launch of the built `.exe`
- **`build.py` inverted `--folder` flag** — passing `--folder` was triggering the single-file build and vice versa; logic corrected
- **`build.py` `build_folder()` missing hidden imports** — `scrapers.wuxiaworld`, `scrapers.freewebnovel`, `scrapers.novelupdates`, `database.connection`, `database.models` were absent from the folder build path
- **`build_release.bat` broken echo lines** — two pairs of `echo` statements were concatenated on one line, garbling console output
- **`installer.iss` build mode mismatch** — `[Files]` section pointed to `dist\LibraryOfYore.exe` (single-file) while `build_release.bat` uses `--onedir`; switched to folder-mode source line
- **`novelupdates.py` status fallback unreachable** — `if not result.status` was always `False` because `ScraperResult` initialises `status = "ongoing"`; replaced with a `status_found` flag

### Changed
- **`build.bat` now produces a single portable `.exe`** — switched from `--onedir` (folder + `_internal/`) to `--onefile`; output is `dist\LibraryOfYore.exe` with no extra files
- **`build.py` hidden imports unified** — both `build()` and `build_folder()` now share a single `COMMON_HIDDEN_IMPORTS` list to prevent future drift
- **`main.py` startup crash logging** — uncaught exceptions now write a full traceback to `crash_log.txt` next to the `.exe` and show an error dialog, making silent startup failures diagnosable

### Added
- Wuxiaworld.com scraper
- FreeWebNovel.com scraper
- NovelUpdates.com scraper

## [1.0.0] - 2026-04-24

### Added
- Initial release
- Visual library grid with cover images and progress bars
- Auto-scrape metadata from Novelfire.net
- Chapter tracking with +1 quick button
- Status management: Ongoing, Completed, Hiatus, Dropped, Planned
- Search, filter, and sort
- MongoDB GridFS cover storage
- Excel export
- Dark theme with gold/navy palette
- First-time MongoDB setup wizard
- Windows installer (Inno Setup)
