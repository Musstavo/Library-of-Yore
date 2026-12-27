/**
 * popup.js — drives the Library of Yore extension popup UI.
 */

// DOM references

const $ = (id) => document.getElementById(id);

const dot            = $("connection-dot");
const viewOffline    = $("view-offline");
const viewIdle       = $("view-idle");
const viewReading    = $("view-reading");
const viewSeries     = $("view-series");
const versionBanner  = $("version-banner");
const btnAdd         = $("btn-add");
const addState       = $("add-state");
const btnAddSeries   = $("btn-add-series");
const addSeriesState = $("add-series-state");

// The tab the popup was opened on, and what its page is (filled in by init)
let activeTab = null;
let pageSeries = null;
let shownState = {};      // the state the popup is showing, used by its buttons

const readingTitle   = $("reading-title");
const readingChapter = $("reading-chapter");
const readingSite    = $("reading-site");

const libraryCard    = $("library-card");
const libFound       = $("lib-found");
const libNotFound    = $("lib-not-found");
const libTitle       = $("lib-title");
const libChapter     = $("lib-chapter");
const libProgress    = $("lib-progress");
const syncState      = $("sync-state");

const btnSync        = $("btn-sync");
const btnSettings    = $("btn-settings");
const btnSettingsClose = $("btn-settings-close");
const btnSaveSettings  = $("btn-save-settings");
const settingsPanel  = $("settings-panel");
const settingAutoSync = $("setting-autosync");

// Helpers

function showView(name) {
  viewOffline.classList.add("hidden");
  viewIdle.classList.add("hidden");
  viewReading.classList.add("hidden");
  viewSeries.classList.add("hidden");
  if (name === "offline")  viewOffline.classList.remove("hidden");
  if (name === "idle")     viewIdle.classList.remove("hidden");
  if (name === "reading")  viewReading.classList.remove("hidden");
  if (name === "series")   viewSeries.classList.remove("hidden");
}

async function currentTab() {
  try {
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    return tab || null;
  } catch (_) {
    return null;
  }
}

async function askPage(tab) {
  if (!tab) return null;
  try {
    return await chrome.tabs.sendMessage(tab.id, { type: "PING_CONTENT" });
  } catch (_) {
    return null;   // not a supported page, or the extension was reloaded since it opened
  }
}

// The extension and the app are released together; different versions can
// disagree about what a page means, so say so (2.4.0).
function showVersionCheck(state) {
  const mine = chrome.runtime.getManifest().version;
  const app = state.appVersion;
  if (state.appOnline && app && app !== mine) {
    versionBanner.textContent =
      `This extension is version ${mine} but Library of Yore is ${app}. ` +
      "Download the matching extension from the same release on GitHub, then reload it at " +
      "chrome://extensions so they match.";
    versionBanner.classList.remove("hidden");
  } else {
    versionBanner.classList.add("hidden");
  }
}

function send(msg) {
  return new Promise((resolve) =>
    chrome.runtime.sendMessage(msg, resolve)
  );
}

function setDot(state) {
  dot.className = "dot";
  if (state === "online")  dot.className += " dot--online";
  if (state === "offline") dot.className += " dot--offline";
  if (state === "connecting") dot.className += " dot--connecting";
  dot.title = state === "online"
    ? "Library of Yore is running"
    : state === "offline"
    ? "Library of Yore is not running"
    : "Connecting…";
}

function capitalize(s) { return s ? s[0].toUpperCase() + s.slice(1) : s; }

// Why a supported site's page wasn't recognised

async function showIdleDebug() {
  const el = $("idle-debug");
  el.classList.add("hidden");
  try {
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    if (!tab || !tab.url) return;
    const u = new URL(tab.url);
    const sites = [...document.querySelectorAll(".site-badge")].map((b) => b.textContent.trim());
    if (!sites.some((s) => u.hostname === s || u.hostname.endsWith("." + s))) return;
    let hint = "";
    try {
      const reply = await chrome.tabs.sendMessage(tab.id, { type: "PING_CONTENT" });
      if (reply && reply.debug) hint = ` ${reply.debug}`;
    } catch (_) { /* no content script in this tab: the extension needs a reload */ }
    el.textContent =
      `This page wasn't recognised as a chapter: ${u.pathname}.${hint} ` +
      "If it is a chapter, reload the extension at chrome://extensions, then refresh the page.";
    el.classList.remove("hidden");
  } catch (_) { /* no access to the tab's URL: say nothing */ }
}

// Render

function render(state) {
  shownState = state || {};
  if (!state.appOnline) {
    setDot("offline");
    showView("offline");
    return;
  }

  setDot("online");

  if (!state.reading) {
    if (pageSeries) {
      renderSeries(pageSeries);
      return;
    }
    showView("idle");
    showIdleDebug();
    return;
  }

  showView("reading");

  // Reading card
  readingTitle.textContent   = state.reading.novelTitle || "Unknown Novel";
  readingChapter.textContent = chapterText(state.reading.chapter);
  readingSite.textContent    = state.reading.hostname || "";

  // Library card
  const novel = state.libraryNovel;

  if (novel) {
    libFound.classList.remove("hidden");
    libNotFound.classList.add("hidden");
    libraryCard.style.borderLeftColor = "#d4af37";

    libTitle.textContent    = novel.title;
    const storedCh  = novel.current_chapter;              // string, or null = not started
    const browserCh = String(state.reading.chapter);
    libChapter.textContent  = storedCh === null || storedCh === undefined ? "Not started" : chapterText(storedCh);
    libProgress.textContent = `${novel.percent_complete}%`;

    const byTitle = state.libraryMatch === "title";
    const newer = storedCh === null || storedCh === undefined || parseFloat(browserCh) > parseFloat(storedCh);
    const same  = !newer && parseFloat(browserCh) === parseFloat(storedCh);

    if (newer) {
      syncState.textContent  = (storedCh === null || storedCh === undefined
          ? "Not started in your library"
          : `Ahead of your library (${chapterText(storedCh)})`)
        + (byTitle ? " - matched by title only: check it's the right entry" : "");
      syncState.className    = "sync-state";
      btnSync.disabled       = false;
      btnSync.textContent    = `Sync to ${chapterText(browserCh)}`;
    } else if (same) {
      syncState.textContent  = "Up to date";
      syncState.className    = "sync-state sync-state--already";
      btnSync.disabled       = true;
      btnSync.textContent    = "Already synced";
    } else {
      syncState.textContent  = `Library is ahead (${chapterText(storedCh)})`;
      syncState.className    = "sync-state sync-state--already";
      btnSync.disabled       = true;
      btnSync.textContent    = "Library is ahead";
    }
  } else {
    libFound.classList.add("hidden");
    libNotFound.classList.remove("hidden");
    libraryCard.style.borderLeftColor = "#333";
    resetAddButton(btnAdd, addState);
  }
}

/** "Ch 12", or "Book 3 Ch. 17" for a novel numbered per book: the app keeps
 *  such a chapter as one large number (book_chapter in utils/chapters.py). */
function chapterText(chapter) {
  const [whole, part] = String(chapter).split(".");
  const n = Number(whole);
  if (!(n >= 1e9)) return `Ch ${chapter}`;
  const kind = n >= 2e9 ? "Volume" : "Book";
  return `${kind} ${Math.floor((n % 1e9) / 1e5)} Ch. ${n % 1e5}${part ? "." + part : ""}`;
}

// Series pages

async function renderSeries(series) {
  showView("series");
  $("series-title").textContent = series.novelTitle || "Unknown series";
  try {
    $("series-site").textContent = new URL(series.sourceUrl).hostname.replace(/^www\./, "");
  } catch (_) {
    $("series-site").textContent = "";
  }
  const found = await send({ type: "FIND_NOVEL", url: series.sourceUrl, title: series.novelTitle,
                             contentType: series.contentType });
  // A title-only match on a series page could be another site's copy; show it, but still offer Add
  if (found && found.found && found.match === "url") {
    $("series-found").classList.remove("hidden");
    $("series-not-found").classList.add("hidden");
    $("series-lib-title").textContent = found.novel.title;
    const storedCh = found.novel.current_chapter;
    $("series-lib-chapter").textContent =
      storedCh === null || storedCh === undefined ? "Not started" : chapterText(storedCh);
  } else {
    $("series-found").classList.add("hidden");
    $("series-not-found").classList.remove("hidden");
    resetAddButton(btnAddSeries, addSeriesState);
  }
}

// Add to Library (2.4.0)

function resetAddButton(button, stateEl) {
  button.disabled = false;
  button.textContent = "Add to Library";
  button.dataset.force = "";
  stateEl.textContent = "";
  stateEl.className = "sync-state";
}

async function addToLibrary(button, stateEl, page) {
  button.disabled = true;
  button.textContent = "Adding…";
  stateEl.className = "sync-state";
  stateEl.textContent = "";
  const reply = await send({
    type: "ADD_NOVEL",
    tabId: activeTab ? activeTab.id : undefined,
    url: page.url,
    title: page.title,
    chapter: page.chapter,
    ambiguous: !!page.ambiguous,
    contentType: page.contentType,
    force: button.dataset.force === "1",
  });
  if (reply && reply.ok) {
    stateEl.className = "sync-state sync-state--success";
    stateEl.textContent = "Added. The app is fetching its cover and chapters now.";
    button.textContent = "Added";
    return;
  }
  if (reply && reply.status === 409 && reply.duplicate === "title") {
    // Same title already saved, probably from another site: one more click adds it anyway
    stateEl.className = "sync-state sync-state--already";
    stateEl.textContent = `"${reply.novel.title}" is already in your library from another site.`;
    button.dataset.force = "1";
    button.textContent = "Add anyway";
    button.disabled = false;
    return;
  }
  if (reply && reply.status === 409) {
    stateEl.className = "sync-state sync-state--already";
    stateEl.textContent = `Already in your library as "${reply.novel.title}".`;
    button.textContent = "Already added";
    return;
  }
  stateEl.className = "sync-state sync-state--error";
  if (reply && reply.status === 404) {
    // The running app has no /add: it's a version from before 2.4.0
    stateEl.textContent = "The Library of Yore app that's running is too old for this. Quit it from the " +
      "system tray (right-click its icon, Quit) and start version " +
      chrome.runtime.getManifest().version + ".";
    button.textContent = "Add to Library";
    button.disabled = false;
    return;
  }
  stateEl.textContent = (reply && reply.error) || "Couldn't add it. Is Library of Yore running?";
  button.textContent = "Retry";
  button.disabled = false;
}

btnAdd.addEventListener("click", async () => {
  const state = shownState;
  if (!state || !state.reading) return;
  await addToLibrary(btnAdd, addState, {
    url: state.reading.url || state.reading.sourceUrl,
    title: state.reading.novelTitle,
    chapter: state.reading.chapter,
    ambiguous: state.reading.ambiguous,
    contentType: state.reading.contentType,
  });
});

btnAddSeries.addEventListener("click", async () => {
  if (!pageSeries) return;
  await addToLibrary(btnAddSeries, addSeriesState, {
    url: pageSeries.sourceUrl,
    title: pageSeries.novelTitle,
    chapter: null,
    contentType: pageSeries.contentType,
  });
});

// Init

async function init() {
  setDot("connecting");

  activeTab = await currentTab();
  const page = await askPage(activeTab);
  pageSeries = page && !page.info && page.series ? page.series : null;
  const state = (await send({ type: "GET_STATE", tabId: activeTab ? activeTab.id : undefined })) || {};
  if (page) {
    // What the page says now wins over what the tab reported earlier: the tab
    // may have moved to another chapter, a series page or the home page
    state.reading = page.info
      ? { ...page.info, url: page.info.url || page.url, hostname: new URL(page.url).hostname.replace(/^www\./, "") }
      : null;
  }
  if (state.reading && state.appOnline) {
    // Look the entry up now: it may have been added, edited or deleted in the
    // app since the tab last reported
    const found = await send({ type: "FIND_NOVEL", url: state.reading.url || state.reading.sourceUrl,
                               title: state.reading.novelTitle, contentType: state.reading.contentType });
    state.libraryNovel = found && found.found ? found.novel : null;
    state.libraryMatch = found && found.found ? found.match : null;
  }
  showVersionCheck(state);
  render(state);

  // Load settings
  const settings = await send({ type: "GET_SETTINGS" });
  if (settings) {
    settingAutoSync.checked = settings.autoSync || false;
  }
}

// Sync button

btnSync.addEventListener("click", async () => {
  const state = shownState;
  if (!state?.reading || !state?.libraryNovel) return;

  btnSync.disabled    = true;
  btnSync.textContent = "Syncing…";
  syncState.textContent = "";

  const result = await send({
    type:    "SYNC_NOW",
    novelId:   state.libraryNovel.id,
    chapter:   String(state.reading.chapter),
    ambiguous: !!state.reading.ambiguous,
    tabId:     activeTab ? activeTab.id : undefined,
  });

  if (result?.ok) {
    syncState.className   = "sync-state sync-state--success";
    syncState.textContent = `Synced to ${chapterText(state.reading.chapter)}`;
    btnSync.textContent   = "Already synced";
    btnSync.disabled      = true;
    // Refresh lib chapter display
    libChapter.textContent = chapterText(state.reading.chapter);
  } else {
    syncState.className   = "sync-state sync-state--error";
    syncState.textContent = `${result?.error || "Sync failed"}`;
    btnSync.disabled      = false;
    btnSync.textContent   = "Retry Sync";
  }
});

// Settings panel

btnSettings.addEventListener("click", () => {
  settingsPanel.classList.toggle("hidden");
});

btnSettingsClose.addEventListener("click", () => {
  settingsPanel.classList.add("hidden");
});

btnSaveSettings.addEventListener("click", async () => {
  await send({
    type:     "SAVE_SETTINGS",
    settings: { autoSync: settingAutoSync.checked },
  });
  settingsPanel.classList.add("hidden");

  // Refresh display (auto-sync may have changed behaviour)
  await init();
});

// Boot

document.addEventListener("DOMContentLoaded", init);
