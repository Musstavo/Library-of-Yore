// Runs popup.js against a fake DOM and fake chrome APIs.
// Input: {page, state, find, version}. Output: which view is shown and key texts.
const fs = require("fs");
const path = require("path");
const src = fs.readFileSync(path.join(__dirname, "..", "..", "Library of Yore Browser Extension", "popup.js"), "utf8");
const input = JSON.parse(fs.readFileSync(0, "utf8"));

const els = {};
function el(id) {
  if (!els[id]) {
    const classes = new Set(["hidden"]);
    els[id] = {
      id, textContent: "", className: "", disabled: false, checked: false, style: {}, dataset: {},
      classList: { add: (c) => classes.add(c), remove: (c) => classes.delete(c), toggle: (c) => classes.has(c) ? classes.delete(c) : classes.add(c), contains: (c) => classes.has(c) },
      addEventListener: () => {},
      hidden: () => classes.has("hidden"),
    };
  }
  return els[id];
}
const document = { getElementById: el, querySelectorAll: () => [], addEventListener: () => {} };
const sent = [];
const chrome = {
  runtime: {
    getManifest: () => ({ version: input.extVersion || "2.4.0" }),
    sendMessage: (msg, cb) => {
      sent.push(msg.type);
      if (msg.type === "GET_STATE") return cb({ ...input.state });
      if (msg.type === "FIND_NOVEL") return cb(input.find || { found: false });
      if (msg.type === "GET_SETTINGS") return cb({ autoSync: false });
      if (msg.type === "ADD_NOVEL") return cb(input.addReply || { ok: true, status: 201 });
      return cb({});
    },
  },
  tabs: {
    query: async () => [{ id: 7, url: (input.page && input.page.url) || "https://novelfire.net/" }],
    sendMessage: async () => input.page,
  },
};
const api = new Function("document", "chrome", "URL", src + "; return { init, addToLibrary };")(document, chrome, URL);
(async () => {
  await api.init();
  await new Promise((r) => setTimeout(r, 0));
  if (input.clickAdd) {
    await api.addToLibrary(el("btn-add-series"), el("add-series-state"),
                           { url: "https://novelfire.net/book/x", title: "X", chapter: null, contentType: "novel" });
  }
  const visible = ["view-offline", "view-idle", "view-reading", "view-series"].find((v) => !el(v).hidden());
  process.stdout.write(JSON.stringify({
    view: visible,
    readingChapter: el("reading-chapter").textContent,
    libFound: !el("lib-found").hidden(),
    seriesTitle: el("series-title").textContent,
    banner: el("version-banner").hidden() ? "" : el("version-banner").textContent,
    addState: el("add-series-state").textContent,
    sent,
  }));
})();
