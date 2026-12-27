// Runs the extension's chapter-page detectors (content.js DETECTORS) against scripted pages.
// Input (stdin): [{host, path, title, og, h1, link, name}]. Output: one detect() result per page.
const fs = require("fs");
const path = require("path");

const src = fs.readFileSync(path.join(__dirname, "..", "..", "Library of Yore Browser Extension", "content.js"), "utf8");
const head = src.slice(0, src.indexOf("function detect"));

const state = { host: "", path: "/", title: "", og: "", h1: "", link: "" };
const location = {
  get pathname() { return state.path; },
  get href() { return `https://${state.host}${state.path}`; },
  get origin() { return `https://${state.host}`; },
  get hostname() { return state.host; },
};
const document = {
  get title() { return state.title; },
  querySelector: (sel) => {
    if (sel.includes("og:title")) return state.og ? { content: state.og } : null;
    if (sel === "h1") return state.h1 ? { textContent: state.h1 } : null;
    if (sel === "h1.NovelName") return state.name ? { textContent: state.name } : null;
    if (sel === "#novel-link") return state.link ? { getAttribute: () => state.link } : null;
    return null;
  },
  querySelectorAll: () => [],
};

const api = new Function("location", "document", head + "; return DETECTORS;")(location, document);
const pages = JSON.parse(fs.readFileSync(0, "utf8"));
process.stdout.write(JSON.stringify(pages.map((p) => {
  Object.assign(state, { host: p.host, path: p.path, title: p.title || "", og: p.og || "", h1: p.h1 || "", link: p.link || "", name: p.name || "" });
  const d = api[p.host.replace(/^www\./, "")];
  return d ? d() : null;
})));
