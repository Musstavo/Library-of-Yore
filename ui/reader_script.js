// Runs inside the chapter page for the built-in reader (ui/reader_window.py).
// It shows the chapter text of the page that is already open. It doesn't
// load anything itself, so locked chapters stay locked.
(function () {
    const ID = "loy-reader";
    const KEEP = new Set(["P", "BR", "EM", "I", "STRONG", "B", "U", "S", "SUP", "SUB", "HR",
        "H1", "H2", "H3", "H4", "H5", "H6", "BLOCKQUOTE", "PRE", "UL", "OL", "LI",
        "TABLE", "THEAD", "TBODY", "TR", "TD", "TH"]);
    const SKIP = new Set(["SCRIPT", "STYLE", "NOSCRIPT", "IFRAME", "INS", "BUTTON", "FORM",
        "INPUT", "SELECT", "TEXTAREA", "SVG", "VIDEO", "AUDIO", "NAV", "TEMPLATE"]);
    const MIN_TEXT = 300;
    // The last chapter shown, for sites that change chapters without reloading
    let lastPage = "";
    let lastText = "";

    function isHidden(element) {
        const style = getComputedStyle(element);
        return style.display === "none" || style.visibility === "hidden"
            || parseFloat(style.fontSize) === 0;
    }

    function showPage() {
        const old = document.getElementById(ID);
        if (old) { old.remove(); }
        if (document.body) { document.body.style.removeProperty("display"); }
    }

    // The element whose own paragraphs hold the most text
    function findChapter() {
        let best = null;
        let bestLength = 0;
        for (const box of document.querySelectorAll("article, main, section, div")) {
            let length = 0;
            for (const child of box.children) {
                if (child.tagName === "P") { length += child.textContent.trim().length; }
            }
            if (length > bestLength) {
                best = box;
                bestLength = length;
            }
        }
        if (bestLength < MIN_TEXT) { return null; }
        const text = best.textContent.slice(0, 500);
        // The address changes before the text does
        if (lastPage && lastPage !== location.href && lastText === text) { return null; }
        lastPage = location.href;
        lastText = text;
        return best;
    }

    function findTitle() {
        for (const heading of document.querySelectorAll("h1, h2, h3, .chapter-title")) {
            for (const line of heading.innerText.split("\n")) {
                const text = line.trim();
                if (/chapter\s*\d/i.test(text) && text.length < 200) { return text; }
            }
        }
        return document.title;
    }

    function sameSite(link) {
        try {
            const host = new URL(link, location.href).hostname;
            return host === location.hostname || host.endsWith("." + location.hostname.replace(/^www\./, ""));
        } catch (error) {
            return false;
        }
    }

    // Copies text and simple formatting, never the page's own elements
    function copyInto(target, source) {
        for (const node of source.childNodes) {
            if (node.nodeType === Node.TEXT_NODE) {
                target.appendChild(document.createTextNode(node.textContent));
                continue;
            }
            if (node.nodeType !== Node.ELEMENT_NODE) { continue; }
            const tag = node.tagName.toUpperCase();
            if (SKIP.has(tag) || (tag !== "BR" && isHidden(node))) { continue; }
            if (tag === "IMG") {
                if (node.currentSrc && sameSite(node.currentSrc)) {
                    const image = document.createElement("img");
                    image.src = node.currentSrc;
                    image.alt = node.alt;
                    image.style.maxWidth = "100%";
                    target.appendChild(image);
                }
                continue;
            }
            // Boxes between paragraphs are ads unless they hold real text blocks
            if (tag === "DIV" && (node.querySelector("iframe, ins")
                    || !node.querySelector("p, table, li, blockquote, img"))) {
                if (source.dataset.loyBox === "1") { continue; }
            }
            if (KEEP.has(tag)) {
                const copy = document.createElement(tag);
                copyInto(copy, node);
                const empty = !copy.textContent.trim() && !copy.querySelector("img, hr");
                if (empty && tag !== "BR" && tag !== "HR") { continue; }
                target.appendChild(copy);
            } else {
                copyInto(target, node);
            }
        }
    }

    function applyStyle(reader, options) {
        const column = reader.firstElementChild;
        column.style.maxWidth = options.width + "px";
        column.style.fontSize = options.fontSize + "px";
    }

    function show(options) {
        const existing = document.getElementById(ID);
        if (existing && existing.dataset.page === location.href) {
            applyStyle(existing, options);
            return true;
        }
        showPage();
        const chapter = findChapter();
        if (!chapter) { return false; }

        const reader = document.createElement("div");
        reader.id = ID;
        reader.dataset.page = location.href;
        reader.style.cssText = "position:fixed; inset:0; z-index:2147483647; overflow:auto; text-align:left;"
            + "outline:none; color-scheme:dark;";
        reader.style.scrollbarColor = options.scrollbar + " " + options.background;
        reader.style.background = options.background;
        reader.style.color = options.color;

        const column = document.createElement("div");
        column.style.cssText = "margin:0 auto; padding:48px 24px 120px; line-height:1.75; font-family:serif;";
        reader.appendChild(column);

        const title = document.createElement("h1");
        title.textContent = findTitle();
        title.style.cssText = "font-size:1.4em; line-height:1.4; margin:0 0 1.6em; font-family:inherit;";
        title.style.color = options.accent;
        column.appendChild(title);

        chapter.dataset.loyBox = "1";
        copyInto(column, chapter);
        delete chapter.dataset.loyBox;
        for (const paragraph of column.querySelectorAll("p")) {
            paragraph.style.cssText = "margin:0 0 1.1em; color:inherit; font:inherit;";
        }

        applyStyle(reader, options);
        document.documentElement.appendChild(reader);
        // Hide the page itself, or its own menus can show on top
        document.body.style.setProperty("display", "none", "important");
        reader.tabIndex = -1;
        reader.focus();
        return true;
    }

    function hideAds(selectors) {
        const sheet = new CSSStyleSheet();
        for (const selector of selectors) {
            try {
                sheet.insertRule(selector + " { display: none !important; }");
            } catch (error) {
                // a selector this browser doesn't know
            }
        }
        document.adoptedStyleSheets = [...document.adoptedStyleSheets, sheet];
    }

    function scroller() {
        return document.getElementById(ID) || document.scrollingElement;
    }

    window.loyReader = {
        update(options) {
            if (options.selectors.length && window.loyAdsHidden !== true) {
                window.loyAdsHidden = true;
                hideAds(options.selectors);
            }
            let shown = false;
            if (document.readyState !== "loading" && document.body) {
                if (options.readerMode) {
                    shown = show(options);
                } else {
                    showPage();
                }
            }
            return { url: location.href, title: document.title, shown: shown,
                hasText: shown || (document.readyState !== "loading" && findChapter() !== null) };
        },
        scroll() {
            const box = scroller();
            const range = box ? box.scrollHeight - box.clientHeight : 0;
            return { url: location.href, scroll: range > 0 ? box.scrollTop / range : 0 };
        },
        scrollTo(part) {
            const box = scroller();
            if (box) { box.scrollTop = part * (box.scrollHeight - box.clientHeight); }
        },
        // Clicks the site's own next/previous chapter link
        follow(direction) {
            const words = direction === "next" ? "next" : "prev|previous";
            const wanted = new RegExp("^[^a-z]*(" + words + ")( chapter)?[^a-z]*$", "i");
            const here = location.href.split("#")[0];
            for (const link of document.querySelectorAll("a[href]")) {
                const target = link.href.split("#")[0];
                if (!/^https?:/.test(target) || target === here || !sameSite(target)) { continue; }
                const labels = [link.textContent, link.title, link.getAttribute("aria-label"), link.rel];
                for (const label of labels) {
                    if (label && wanted.test(label.trim())) {
                        link.click();
                        return true;
                    }
                }
            }
            return false;
        },
    };
})();
