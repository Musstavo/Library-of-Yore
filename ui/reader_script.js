// Runs inside the site's page for the built-in reader (ui/reader_window.py),
// and in the reader's own page for scrolling. It only copies text that is
// already on the page, so locked chapters stay locked.
(function () {
    const KEEP = new Set(["P", "BR", "EM", "I", "STRONG", "B", "U", "S", "SUP", "SUB", "HR",
        "H1", "H2", "H3", "H4", "H5", "H6", "BLOCKQUOTE", "PRE", "UL", "OL", "LI",
        "TABLE", "THEAD", "TBODY", "TR", "TD", "TH"]);
    const SKIP = new Set(["SCRIPT", "STYLE", "NOSCRIPT", "IFRAME", "INS", "FORM",
        "INPUT", "SELECT", "TEXTAREA", "SVG", "VIDEO", "AUDIO", "NAV", "TEMPLATE"]);
    const MIN_TEXT = 300;
    // The last chapter copied, for sites that change chapters without reloading
    let lastPage = "";
    let lastText = "";

    function isHidden(element) {
        const style = getComputedStyle(element);
        return style.display === "none" || style.visibility === "hidden"
            || parseFloat(style.fontSize) === 0;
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

    function findHeading() {
        for (const heading of document.querySelectorAll("h1, h2, h3, h4, .chapter-title")) {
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
                if (/^https:/.test(node.currentSrc) && sameSite(node.currentSrc)) {
                    const image = document.createElement("img");
                    image.setAttribute("src", node.currentSrc);
                    image.setAttribute("alt", node.alt);
                    target.appendChild(image);
                }
                continue;
            }
            if (!KEEP.has(tag)) {
                copyInto(target, node, chapter);
                continue;
            }
            const copy = document.createElement(tag);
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

    // Smooth scrolling: the page follows a target like a weight on a damped
    // spring, so it starts and stops softly and quick turns of the wheel add up
    const LINE = 110;
    const motion = { stiffness: 0, position: 0, target: 0, speed: 0, time: 0, running: false };

    function moveFrame(now) {
        const box = document.scrollingElement;
        const seconds = Math.min((now - motion.time) / 1000, 0.05);
        if (seconds < 0.002) {
            requestAnimationFrame(moveFrame);
            return;
        }
        // Something else moved the page, such as the scrollbar
        if (Math.abs(box.scrollTop - motion.position) > 2) {
            motion.running = false;
            return;
        }
        motion.time = now;
        const distance = motion.position - motion.target;
        const change = (motion.speed + motion.stiffness * distance) * seconds;
        const fade = Math.exp(-motion.stiffness * seconds);
        motion.position = motion.target + (distance + change) * fade;
        motion.speed = (motion.speed - motion.stiffness * change) * fade;
        if (Math.abs(motion.position - motion.target) < 0.4 && Math.abs(motion.speed) < 8) {
            motion.position = motion.target;
            motion.running = false;
        }
        box.scrollTop = motion.position;
        if (motion.running) { requestAnimationFrame(moveFrame); }
    }

    function moveTo(target) {
        const box = document.scrollingElement;
        if (!motion.running) {
            motion.position = box.scrollTop;
            motion.speed = 0;
        }
        motion.target = Math.max(0, Math.min(target, box.scrollHeight - box.clientHeight));
        if (!motion.running) {
            motion.running = true;
            motion.time = performance.now();
            requestAnimationFrame(moveFrame);
        }
    }

    function moveBy(amount) {
        const from = motion.running ? motion.target : document.scrollingElement.scrollTop;
        moveTo(from + amount);
    }

    function onWheel(event) {
        // Touchpads send many small steps and are smooth already
        const notches = event.wheelDeltaY / 120;
        if (event.ctrlKey || event.shiftKey || notches === 0 || !Number.isInteger(notches)) {
            motion.running = false;
            return;
        }
        event.preventDefault();
        moveBy(-notches * LINE);
    }

    function onKey(event) {
        if (event.ctrlKey || event.altKey || event.metaKey) { return; }
        const page = document.scrollingElement.clientHeight * 0.88;
        const steps = { ArrowDown: LINE * 0.7, ArrowUp: -LINE * 0.7, PageDown: page, PageUp: -page,
            " ": event.shiftKey ? -page : page };
        if (event.key in steps) {
            moveBy(steps[event.key]);
        } else if (event.key === "Home") {
            moveTo(0);
        } else if (event.key === "End") {
            moveTo(document.scrollingElement.scrollHeight);
        } else {
            return;
        }
        event.preventDefault();
    }

    window.loyReader = {
        smoothScroll(stiffness) {
            if (motion.stiffness === 0) {
                window.addEventListener("wheel", onWheel, { passive: false });
                window.addEventListener("keydown", onKey);
            }
            motion.stiffness = stiffness;
        },
        // The chapter on this page as clean HTML ("" if there is none)
        read(options) {
            const answer = { url: location.href, title: document.title, heading: "", html: "" };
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
            // Some sites repeat the title as the first line
            const first = column.firstElementChild;
            if (first && first.textContent.trim() === answer.heading) { first.remove(); }
            answer.html = column.innerHTML;
            return answer;
        },
        scroll() {
            const box = document.scrollingElement;
            const range = box ? box.scrollHeight - box.clientHeight : 0;
            return { url: location.href, scroll: range > 0 ? box.scrollTop / range : 0 };
        },
        scrollTo(part) {
            const box = document.scrollingElement;
            motion.running = false;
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
