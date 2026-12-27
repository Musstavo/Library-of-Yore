// Runs inside the site's page for the built-in reader (ui/reader_window.py).
// It only copies text that is already on the page, so locked chapters stay
// locked.
(function () {
    const KEEP = new Set(["P", "BR", "EM", "I", "STRONG", "B", "U", "S", "SUP", "SUB", "HR",
        "H1", "H2", "H3", "H4", "H5", "H6", "BLOCKQUOTE", "PRE", "UL", "OL", "LI",
        "TABLE", "THEAD", "TBODY", "TR", "TD", "TH"]);
    const SKIP = new Set(["SCRIPT", "STYLE", "NOSCRIPT", "IFRAME", "INS", "FORM",
        "INPUT", "SELECT", "TEXTAREA", "SVG", "VIDEO", "AUDIO", "NAV", "TEMPLATE"]);
    const MIN_TEXT = 300;
    const MIN_BREAKS = 4;
    // The last chapter copied, for sites that change chapters without reloading
    let lastPage = "";
    let lastText = "";

    function isHidden(element) {
        const style = getComputedStyle(element);
        return style.display === "none" || style.visibility === "hidden"
            || parseFloat(style.fontSize) === 0;
    }

    // Text that stands in an element itself, for sites that separate
    // paragraphs with line breaks instead (NovelHall)
    function looseLength(box) {
        let breaks = 0;
        let length = 0;
        for (const node of box.childNodes) {
            if (node.nodeType === Node.TEXT_NODE) {
                length += node.textContent.trim().length;
            } else if (node.tagName === "BR") {
                breaks += 1;
            }
        }
        return breaks >= MIN_BREAKS ? length : 0;
    }

    // The element whose own paragraphs hold the most text
    function findChapter() {
        let best = null;
        let bestLength = 0;
        for (const box of document.querySelectorAll("article, main, section, div, span")) {
            let length = looseLength(box);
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

    function findHeading() {
        for (const heading of document.querySelectorAll("h1, h2, h3, h4, .chapter-title")) {
            for (const line of heading.innerText.split("\n")) {
                const text = line.trim();
                if (/chapter\s*\d/i.test(text) && text.length < 200) { return text; }
            }
        }
        // Titles without the word "chapter", such as "12 The Last Guest"
        const first = document.querySelector("h1");
        const text = first ? first.innerText.trim() : "";
        return text && text.length < 200 && document.title.includes(text) ? text : document.title;
    }

    // The novel's page, on a site whose chapter links don't name the novel
    function findNovel() {
        const link = document.getElementById("novel-link");
        return link && link.href && sameSite(link.href) ? link.href : "";
    }

    // The site's own next/previous chapter link
    function findLink(direction) {
        const words = direction === "next" ? "next" : "prev|previous";
        const wanted = new RegExp("^[^a-z]*(" + words + ")( chapter)?[^a-z]*$", "i");
        const here = location.href.split("#")[0];
        for (const link of document.querySelectorAll("a[href]")) {
            const target = link.href.split("#")[0];
            if (!/^https?:/.test(target) || target === here || !sameSite(target)) { continue; }
            const labels = [link.textContent, link.title, link.getAttribute("aria-label"), link.rel];
            if (labels.some((label) => label && wanted.test(label.trim()))) { return link; }
        }
        return null;
    }

    function sameSite(link) {
        try {
            const host = new URL(link, location.href).hostname;
            return host === location.hostname || host.endsWith("." + location.hostname.replace(/^www\./, ""));
        } catch (error) {
            return false;
        }
    }

    // Buttons hold words in some paragraphs, and comment counts in others
    function isUselessButton(node) {
        return node.tagName === "BUTTON"
            && (!node.closest("p") || /^[\d\s+]*$/.test(node.textContent));
    }

    // A box between paragraphs is an ad unless it holds real text blocks
    function isAdBox(node) {
        return node.tagName === "DIV" && (node.querySelector("iframe, ins") !== null
            || node.querySelector("p, table, li, blockquote, img") === null);
    }

    // Copies text and simple formatting into new elements without attributes
    function copyInto(target, source, chapter) {
        for (const node of source.childNodes) {
            if (node.nodeType === Node.TEXT_NODE) {
                target.appendChild(document.createTextNode(node.textContent));
                continue;
            }
            if (node.nodeType !== Node.ELEMENT_NODE) { continue; }
            const tag = node.tagName.toUpperCase();
            if (SKIP.has(tag) || isUselessButton(node)) { continue; }
            if (tag !== "BR" && isHidden(node)) { continue; }
            if (source === chapter && isAdBox(node)) { continue; }
            if (tag === "IMG") {
                // currentSrc is empty until a picture loads, and in a page that
                // is loaded ahead a "lazy" one never does
                const address = node.currentSrc || node.src;
                if (/^https:/.test(address) && sameSite(address)) {
                    const image = document.createElement("img");
                    image.setAttribute("src", address);
                    image.setAttribute("alt", node.alt);
                    target.appendChild(image);
                }
                continue;
            }
            if (!KEEP.has(tag)) {
                copyInto(target, node, chapter);
                continue;
            }
            // Qt's styled text knows <i> but not <em>
            const copy = document.createElement(tag === "EM" ? "I" : tag);
            copyInto(copy, node, chapter);
            const empty = !copy.textContent.trim() && !copy.querySelector("img, hr");
            if (empty && tag !== "BR" && tag !== "HR") { continue; }
            target.appendChild(copy);
        }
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

        // Pop-up ads attach themselves next to the page's body
        function hideExtras() {
            for (const element of document.documentElement.children) {
                if (element.tagName !== "HEAD" && element.tagName !== "BODY") {
                    element.style.setProperty("display", "none", "important");
                }
            }
        }
        hideExtras();
        new MutationObserver(hideExtras).observe(document.documentElement, { childList: true });
    }

    // Splits the copied chapter into paragraphs, pictures and lines. Kinds:
    // "text", "rich" (tables and lists), "image" (text is its link), "rule"
    function toBlocks(column) {
        const blocks = [];
        let loose = "";

        function add(kind, text) {
            const clean = kind === "image" ? text : text.replace(/\s+/g, " ").trim();
            if (clean || kind === "rule") { blocks.push({ kind: kind, text: clean }); }
        }
        // Text that isn't inside a paragraph
        function addLoose() {
            for (const part of loose.split(/(?:<br>\s*){2,}/)) { add("text", part); }
            loose = "";
        }

        for (const node of [...column.childNodes]) {
            if (node.nodeType === Node.TEXT_NODE) {
                loose += node.textContent.replace(/&/g, "&amp;").replace(/</g, "&lt;");
                continue;
            }
            const tag = node.tagName;
            if (["BR", "I", "STRONG", "B", "U", "S", "SUP", "SUB"].includes(tag)) {
                loose += node.outerHTML;
                continue;
            }
            addLoose();
            if (tag === "HR") { add("rule", ""); continue; }
            const pictures = tag === "IMG" ? [node] : [...node.querySelectorAll("img")];
            for (const picture of pictures) {
                if (picture !== node) { picture.remove(); }
            }
            if (tag === "P") {
                add(node.querySelector("sup, sub") ? "rich" : "text", node.innerHTML);
            } else if (/^H[1-6]$/.test(tag)) {
                add("text", "<b>" + node.innerHTML + "</b>");
            } else if (tag !== "IMG" && node.textContent.trim()) {
                add("rich", node.outerHTML);
            }
            for (const picture of pictures) { add("image", picture.getAttribute("src")); }
        }
        addLoose();
        return blocks;
    }

    window.loyReader = {
        // The chapter on this page (no blocks if there is none)
        read(options) {
            const answer = {
                url: location.href, title: document.title, heading: "", blocks: [], novel: "", next: "",
            };
            if (options.selectors.length && window.loyAdsHidden !== true) {
                window.loyAdsHidden = true;
                hideAds(options.selectors);
            }
            if (document.readyState === "loading" || !document.body) { return answer; }
            const chapter = findChapter();
            if (!chapter) { return answer; }

            const column = document.createElement("div");
            copyInto(column, chapter, chapter);
            answer.heading = findHeading();
            answer.novel = findNovel();
            const next = findLink("next");
            answer.next = next ? next.href : "";
            // Some sites repeat the title as the first line
            const first = column.firstElementChild;
            if (first && first.textContent.trim() === answer.heading) { first.remove(); }
            answer.blocks = toBlocks(column);
            return answer;
        },
        scroll() {
            const box = document.scrollingElement;
            const range = box ? box.scrollHeight - box.clientHeight : 0;
            return { url: location.href, scroll: range > 0 ? box.scrollTop / range : 0 };
        },
        scrollTo(part) {
            const box = document.scrollingElement;
            if (box) { box.scrollTop = part * (box.scrollHeight - box.clientHeight); }
        },
        // Clicks the site's own next/previous chapter link
        follow(direction) {
            const link = findLink(direction);
            if (link) { link.click(); }
            return link !== null;
        },
    };
})();
