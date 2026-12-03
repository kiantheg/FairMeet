export default function addressField({parentElement, data, setStateValue}) {
    const input = parentElement.querySelector("input");
    const popup = parentElement.querySelector("[popover]");
    const menu = parentElement.querySelector("ul");
    const status = parentElement.querySelector("small");
    parentElement.querySelector("label").textContent = data.label;
    input.placeholder = "Street address, borough or ZIP";
    if (!input.dataset.initialized) {
        input.value = data.initial;
        input.dataset.initialized = "true";
    }

    let timer;
    let pending;
    let active = -1;

    function position() {
        const rect = input.getBoundingClientRect();
        const below = window.innerHeight - rect.bottom;
        const above = below < 180 && rect.top > below;
        popup.style.left = rect.left + "px";
        popup.style.width = rect.width + "px";
        popup.style.top = above ? "auto" : rect.bottom + 3 + "px";
        popup.style.bottom = above ? window.innerHeight - rect.top + 3 + "px" : "auto";
        popup.style.maxHeight = Math.max(0, (above ? rect.top : below) - 8) + "px";
    }

    function open() {
        position();
        popup.showPopover();
        window.addEventListener("scroll", position, true);
        window.addEventListener("resize", position);
    }

    function close() {
        clearTimeout(timer);
        pending?.abort();
        popup.hidePopover();
        window.removeEventListener("scroll", position, true);
        window.removeEventListener("resize", position);
        menu.replaceChildren();
        active = -1;
        input.setAttribute("aria-expanded", "false");
        input.removeAttribute("aria-activedescendant");
        status.textContent = "";
    }

    function choose(option) {
        input.value = option.textContent;
        setStateValue("value", input.value);
        close();
    }

    async function suggest(query) {
        const controller = new AbortController();
        pending = controller;
        const url = new URL("https://geosearch.planninglabs.nyc/v2/autocomplete");
        url.search = new URLSearchParams({text: query, size: "5", private: "true"});
        try {
            const response = await fetch(url, {
                signal: controller.signal, cache: "no-store", credentials: "omit", referrerPolicy: "no-referrer",
            });
            if (!response.ok) throw new Error();
            const {features} = await response.json();
            if (controller.signal.aborted) return;
            const labels = new Set();
            for (const feature of features) {
                const {name, borough, postalcode} = feature?.properties ?? {};
                if (typeof name !== "string" || !name.trim() || !data.boroughs.includes(borough)) continue;
                const zip = /^\d{5}$/.test(postalcode) ? " " + postalcode : "";
                labels.add(name + ", " + borough + ", NY" + zip);
            }
            for (const label of labels) {
                const option = document.createElement("li");
                option.id = "match-" + menu.children.length;
                option.setAttribute("role", "option");
                option.setAttribute("aria-selected", "false");
                option.textContent = label;
                menu.append(option);
            }
            input.setAttribute("aria-expanded", String(labels.size > 0));
            if (!labels.size) status.textContent = "No suggestions. You can still enter the full address.";
            open();
        } catch {
            if (!controller.signal.aborted) {
                status.textContent = "Suggestions unavailable. You can still enter the full address.";
                open();
            }
        }
    }

    function search() {
        close();
        // The apartment or suite does not affect the starting street entrance.
        const query = input.value.split(/(?:[\s,]+(?:apt\.?|apartment|unit|suite|ste\.?)\b|\s*#)/i)[0].trim();
        if (query.length >= 3) timer = setTimeout(() => suggest(query), 300);
    }

    input.onfocus = search;
    input.oninput = () => {
        setStateValue("value", input.value);
        search();
    };
    input.onblur = close;
    input.onkeydown = (event) => {
        if (event.isComposing) return;
        if (event.key === "Escape") {
            close();
        } else if (menu.children.length && (event.key === "ArrowDown" || event.key === "ArrowUp")) {
            event.preventDefault();
            const step = event.key === "ArrowDown" ? 1 : -1;
            active = active === -1 && step === -1 ? menu.children.length - 1
                : (active + step + menu.children.length) % menu.children.length;
            for (const [i, option] of Array.from(menu.children).entries())
                option.setAttribute("aria-selected", String(i === active));
            input.setAttribute("aria-activedescendant", menu.children[active].id);
            menu.children[active].scrollIntoView({block: "nearest"});
        } else if (event.key === "Enter" && active >= 0) {
            event.preventDefault();
            event.stopPropagation();
            choose(menu.children[active]);
        }
    };
    menu.onpointerdown = (event) => event.preventDefault(); // Keep focus until click commits the selection.
    menu.onclick = (event) => {
        const option = event.target.closest('[role="option"]');
        if (option) choose(option);
    };
    return close;
}
