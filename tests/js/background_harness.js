// Runs background.js with fake chrome.* and fetch, sends it a scripted list of messages,
// and prints each reply. Input (stdin): {library: [novel...], messages: [{msg, tab}]}.
const fs = require("fs");
const path = require("path");

const src = fs.readFileSync(path.join(__dirname, "..", "..", "Library of Yore Browser Extension", "background.js"), "utf8");
const input = JSON.parse(fs.readFileSync(0, "utf8"));

const storage = {};
const listeners = { message: [], removed: [], updated: [] };
const badges = [];
const posts = [];
const chrome = {
  storage: { local: {
    get: async (k) => (k in storage ? { [k]: JSON.parse(JSON.stringify(storage[k])) } : {}),
    set: async (o) => { Object.assign(storage, JSON.parse(JSON.stringify(o))); },
  } },
  runtime: { onMessage: { addListener: (f) => listeners.message.push(f) } },
  tabs: {
    onRemoved: { addListener: (f) => listeners.removed.push(f) },
    onUpdated: { addListener: (f) => listeners.updated.push(f) },
  },
  action: {
    setBadgeText: async (o) => badges.push(o),
    setBadgeBackgroundColor: async () => {},
  },
};
const json = (status, body) => ({ ok: status < 400, status, json: async () => body });
const fetch = async (url, opts = {}) => {
  const u = new URL(url);
  if (u.pathname === "/health") return json(200, { status: "ok", version: "2.4.0" });
  if (u.pathname === "/find") {
    const n = input.library.find((x) => u.searchParams.get("url").startsWith(x.source_url));
    return json(200, n ? { found: true, novel: n, match: "url" } : { found: false });
  }
  if (u.pathname === "/progress") { posts.push(JSON.parse(opts.body)); return json(200, { success: true }); }
  if (u.pathname === "/add") {
    const body = JSON.parse(opts.body);
    posts.push(body);
    const dup = input.library.find((x) => body.url.startsWith(x.source_url));
    return dup ? json(409, { added: false, duplicate: "link", novel: dup })
               : json(201, { added: true, novel: { id: "new1", title: body.title, current_chapter: body.chapter } });
  }
  return json(404, { error: "Not found" });
};

new Function("chrome", "fetch", src)(chrome, fetch);

(async () => {
  const replies = [];
  for (const step of input.messages) {
    if (step.close !== undefined) { listeners.removed.forEach((f) => f(step.close)); await new Promise((r) => setTimeout(r, 0)); replies.push(null); continue; }
    const reply = await new Promise((resolve) => {
      listeners.message[0](step.msg, step.tab === undefined ? {} : { tab: { id: step.tab } }, resolve);
    });
    replies.push(reply);
  }
  process.stdout.write(JSON.stringify({ replies, badges, posts }));
})();
