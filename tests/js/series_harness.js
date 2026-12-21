// Runs the extension's series-page detectors (content.js SERIES_DETECTORS) against scripted pages.
// Input (stdin): [{host, path, title, og, h1}]. Output: one detectSeries() result per page.
const fs = require("fs");
const path = require("path");

const src = fs.readFileSync(path.join(__dirname, "..", "..", "Library of Yore Browser Extension", "content.js"), "utf8");
const head = src.slice(0, src.indexOf("function detect"));

const state = { host: "", path: "/", title: "", og: "", h1: "" };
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
    return null;
  },
  querySelectorAll: () => [],
};

const api = new Function("location", "document", head + "; return SERIES_DETECTORS;")(location, document);
const pages = JSON.parse(fs.readFileSync(0, "utf8"));
process.stdout.write(JSON.stringify(pages.map((p) => {
  Object.assign(state, { host: p.host, path: p.path, title: p.title || "", og: p.og || "", h1: p.h1 || "" });
  const d = api[p.host.replace(/^www\./, "")];
  return d ? d() : null;
})));
