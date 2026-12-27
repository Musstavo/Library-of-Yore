/**
 * background.js — service worker for Library of Yore extension.
 * Manages reading state and communicates with the desktop app on localhost:7337.
 */

const API = "http://127.0.0.1:7337";
// Reading state is kept per browser tab (since 2.4.0): before, one shared
// state meant the popup showed (and synced) whichever tab reported last, not
// the tab you were looking at.
const TABS_KEY = "loy_tabs";
const TAB_STATE_MAX_AGE_MS = 24 * 60 * 60 * 1000;

const SUPPORTED_HOSTS = ["novelfire.net", "novelphoenix.com", "freewebnovel.com", "wuxiaworld.com", "flamecomics.xyz", "mangafire.to",
                         "mvlempyr.io", "novelhall.com"];

// API helpers

async function apiGet(path) {
  const res = await fetch(`${API}${path}`, { method: "GET" });
  if (!res.ok) throw new Error(`API ${path} -> ${res.status}`);
  return res.json();
}

async function apiPostRaw(path, body) {
  const res = await fetch(`${API}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  let data = null;
  try { data = await res.json(); } catch { /* empty or non-JSON body */ }
  return { status: res.status, ok: res.ok, data };
}

async function apiPost(path, body) {
  const { status, ok, data } = await apiPostRaw(path, body);
  if (!ok) throw new Error((data && data.error) || `API ${path} -> ${status}`);
  return data;
}

// The app's version, or null when it isn't running
async function appVersion() {
  try {
    const health = await apiGet("/health");
    return health.version || "";
  } catch {
    return null;
  }
}

async function isAppRunning() {
  return (await appVersion()) !== null;
}

// State helpers

async function _allTabs() {
  const data = await chrome.storage.local.get(TABS_KEY);
  return data[TABS_KEY] || {};
}

async function getState(tabId) {
  return (await _allTabs())[String(tabId)] || {};
}

async function setState(tabId, patch) {
  const all = await _allTabs();
  const key = String(tabId);
  const next = { ...(all[key] || {}), ...patch, lastSeen: Date.now() };
  all[key] = next;
  // Forget tabs that haven't reported in a day (closed while the browser was off)
  for (const [k, v] of Object.entries(all)) {
    if (!v.lastSeen || Date.now() - v.lastSeen > TAB_STATE_MAX_AGE_MS) delete all[k];
  }
  await chrome.storage.local.set({ [TABS_KEY]: all });
  return next;
}

async function clearState(tabId) {
  const all = await _allTabs();
  delete all[String(tabId)];
  await chrome.storage.local.set({ [TABS_KEY]: all });
}

// Find the library entry for a detected chapter
//
// One lookup sends both the chapter URL and the novel title. The app matches
// by URL first and only falls back to the title (restricted to the same site)
// if the URL doesn't match. Returns { novel, match } where match is "url" or
// "title", or null when nothing matched.

async function findNovel(info) {
  try {
    const params = new URLSearchParams({
      url: info.url || info.sourceUrl || "",
      title: info.novelTitle || "",
    });
    if (info.contentType) params.set("type", info.contentType);
    const res = await apiGet(`/find?${params.toString()}`);
    if (res.found) return { novel: res.novel, match: res.match || "url" };
    return null;
  } catch {
    return null;
  }
}

// Chapter numbers
// Chapters are strings ("12", "2.5", "0.01"). null means "not started", and
// any chapter (including 0) is newer than that. The app makes the final,
// exact decision; this is only a pre-check to avoid pointless requests.

function isNewer(a, b) {
  if (a === null || a === undefined || a === "") return false;
  if (b === null || b === undefined || b === "") return true;
  return parseFloat(a) > parseFloat(b);
}

// Update badge

// Per-tab badge: Chrome shows each tab's own text and clears it when the tab
// navigates, so switching tabs needs no clean-up.
async function updateBadge(tabId, chapter) {
  const opts = tabId === undefined || tabId === null ? {} : { tabId };
  try {
    if (chapter) {
      // Numbered per book: the badge has room for the chapter only
      const n = Number(chapter);
      const text = n >= 1e9 ? String(Math.floor(n % 1e5)) : String(chapter);
      await chrome.action.setBadgeText({ ...opts, text: text.slice(0, 4) });
      await chrome.action.setBadgeBackgroundColor({ ...opts, color: "#d4af37" });
    } else {
      await chrome.action.setBadgeText({ ...opts, text: "" });
    }
  } catch {
    // Tab closed meanwhile
  }
}

// Message handler

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  (async () => {
    switch (msg.type) {

      // Content script detected a chapter page
      case "CHAPTER_DETECTED": {
        const info = msg.payload;
        const tabId = sender.tab ? sender.tab.id : "none";
        const appOnline = await isAppRunning();
        let found = null;

        if (appOnline) {
          found = await findNovel(info);
        }
        const libraryNovel = found ? found.novel : null;
        const libraryMatch = found ? found.match : null;

        const state = await setState(tabId, {
          reading: info,
          libraryNovel,
          libraryMatch,
          appOnline,
        });

        await updateBadge(sender.tab ? sender.tab.id : null, info.chapter);

        // Auto-sync only when the novel was matched by its URL. A title-only
        // match could be the wrong entry (e.g. a novel and its manhwa with
        // the same name), so that case waits for a manual Sync click.
        const settings = await getSettings();
        if (
          settings.autoSync &&
          appOnline &&
          libraryNovel &&
          libraryMatch === "url" &&
          isNewer(info.chapter, libraryNovel.current_chapter)
        ) {
          try {
            await apiPost("/progress", {
              novel_id: libraryNovel.id,
              chapter: String(info.chapter),
              ambiguous: !!info.ambiguous,
            });
            // Refresh library novel data
            const updated = await findNovel(info);
            await setState(tabId, {
              libraryNovel: updated ? updated.novel : null,
              libraryMatch: updated ? updated.match : null,
            });
          } catch (e) {
            console.error("Auto-sync failed:", e);
          }
        }

        sendResponse({ ok: true, state });
        break;
      }

      // Popup requests the state of the tab it was opened on
      case "GET_STATE": {
        const state = msg.tabId === undefined ? {} : await getState(msg.tabId);
        const version = await appVersion();
        sendResponse({ ...state, appOnline: version !== null, appVersion: version });
        break;
      }

      // Popup looks up a series page (not a chapter) in the library
      case "FIND_NOVEL": {
        const found = await findNovel({ url: msg.url, novelTitle: msg.title, contentType: msg.contentType });
        sendResponse(found ? { found: true, ...found } : { found: false });
        break;
      }

      // Popup adds the novel on this page to the library (2.4.0)
      case "ADD_NOVEL": {
        try {
          const { status, data } = await apiPostRaw("/add", {
            url: msg.url,
            title: msg.title,
            chapter: msg.chapter === undefined || msg.chapter === null ? null : String(msg.chapter),
            ambiguous: !!msg.ambiguous,
            content_type: msg.contentType || "",
            force: !!msg.force,
          });
          if (status === 201 && msg.tabId !== undefined) {
            const state = await getState(msg.tabId);
            if (state.reading) {
              await setState(msg.tabId, { libraryNovel: data.novel, libraryMatch: "url" });
            }
          }
          sendResponse({ ok: status === 201, status, ...(data || {}) });
        } catch (e) {
          sendResponse({ ok: false, status: 0, error: e.message });
        }
        break;
      }

      // Popup requests manual sync
      case "SYNC_NOW": {
        const { novelId, chapter, ambiguous, tabId } = msg;
        try {
          const result = await apiPost("/progress", {
            novel_id: novelId,
            chapter: String(chapter),
            ambiguous: !!ambiguous,
          });
          // Refresh the stored library novel
          const state = await getState(tabId);
          if (state.reading) {
            const updated = await findNovel(state.reading);
            await setState(tabId, {
              libraryNovel: updated ? updated.novel : null,
              libraryMatch: updated ? updated.match : null,
            });
          }
          sendResponse({ ok: true, result });
        } catch (e) {
          sendResponse({ ok: false, error: e.message });
        }
        break;
      }

      // Popup requests settings
      case "GET_SETTINGS": {
        sendResponse(await getSettings());
        break;
      }

      // Popup saves settings
      case "SAVE_SETTINGS": {
        await chrome.storage.local.set({ loy_settings: msg.settings });
        sendResponse({ ok: true });
        break;
      }

      // Popup requests full novel list
      case "GET_NOVELS": {
        try {
          const novels = await apiGet("/novels");
          sendResponse({ ok: true, novels });
        } catch (e) {
          sendResponse({ ok: false, error: e.message });
        }
        break;
      }

      default:
        sendResponse({ ok: false, error: "Unknown message type" });
    }
  })();
  return true; // Keep channel open for async response
});

// Settings helpers

async function getSettings() {
  const data = await chrome.storage.local.get("loy_settings");
  return {
    autoSync: false,
    port: 7337,
    ...data.loy_settings,
  };
}

// A closed tab's reading state is no longer needed
chrome.tabs.onRemoved.addListener((tabId) => {
  clearState(tabId).catch(() => {});
});

// A tab that leaves the supported sites forgets what it was reading
chrome.tabs.onUpdated.addListener((tabId, changeInfo) => {
  if (!changeInfo.url) return;
  try {
    const host = new URL(changeInfo.url).hostname.replace(/^www\./, "");
    if (!SUPPORTED_HOSTS.some((h) => host === h || host.endsWith("." + h))) {
      clearState(tabId).catch(() => {});
    }
  } catch {
    // not a normal URL
  }
});
