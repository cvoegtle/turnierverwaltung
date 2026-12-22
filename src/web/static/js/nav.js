/* Adaptive site navigation (popover when narrow, inline when wide) */
(function () {
    "use strict";

    const header = document.querySelector(".app-header");
    const inner = header ? header.querySelector(".header-container") : null;
    const menu = document.getElementById("site-menu");
    const menuButton = header ? header.querySelector(".menu-button") : null;

    if (!header || !inner || !menu || !menuButton) {
        return;
    }

    const dropdown = menu.querySelector(".nav-dropdown");
    const trigger = dropdown ? dropdown.querySelector(".dropdown-trigger") : null;
    const submenu = document.getElementById("rounds-submenu");

    let lastHeaderWidth = 0;
    let isInitialized = false;
    let wasWide = false;
    let hoverPreview = false;

    function safeMatches(el, selector) {
        try {
            return el.matches(selector);
        } catch (_) {
            return false;
        }
    }

    function isPopoverOpen(el) {
        return Boolean(el && el.hasAttribute("popover") && safeMatches(el, ":popover-open"));
    }

    function positionSubmenuFallback() {
        if (!trigger || !submenu) return;
        const tRect = trigger.getBoundingClientRect();
        const sRect = submenu.getBoundingClientRect();
        const gap = 8;

        let top = tRect.bottom + gap;
        if (top + sRect.height > window.innerHeight - gap && tRect.top - sRect.height - gap >= gap) {
            top = tRect.top - sRect.height - gap;
        }

        let left = tRect.left;
        const maxLeft = Math.max(gap, window.innerWidth - sRect.width - gap);
        if (left > maxLeft) left = maxLeft;
        if (left < gap) left = gap;

        submenu.style.top = top + "px";
        submenu.style.left = left + "px";
    }

    function updateNavLayout(force) {
        const currentWidth = header.clientWidth;

        // Avoid layout thrashing: when collapsed, only remeasure if the header grew
        if (!force && isInitialized && !header.classList.contains("is-wide") && currentWidth <= lastHeaderWidth) {
            return;
        }
        lastHeaderWidth = currentWidth;

        const menuWasOpen = !header.classList.contains("is-wide") && isPopoverOpen(menu);
        const prevWide = header.classList.contains("is-wide");

        header.classList.add("is-measuring", "is-wide");
        menu.removeAttribute("popover");
        if (submenu) {
            submenu.setAttribute("popover", "auto");
            submenu.hidden = false;
        }

        const wide = inner.scrollWidth <= inner.clientWidth;

        if (wide) {
            header.classList.add("is-wide");
            menu.removeAttribute("popover");
            menuButton.setAttribute("aria-expanded", "false");
            if (submenu && trigger) {
                submenu.setAttribute("popover", "auto");
                submenu.hidden = false;
                if (!prevWide || !isInitialized) {
                    trigger.setAttribute("aria-expanded", "false");
                }
            }
        } else {
            header.classList.remove("is-wide");
            menu.setAttribute("popover", "auto");
            if (submenu && trigger) {
                submenu.removeAttribute("popover");
                submenu.style.top = "";
                submenu.style.left = "";
                if (prevWide || !isInitialized) {
                    submenu.hidden = true;
                    trigger.setAttribute("aria-expanded", "false");
                }
                hoverPreview = false;
            }
            if (menuWasOpen && typeof menu.showPopover === "function") {
                try {
                    menu.showPopover();
                } catch (_) {}
            }
        }

        wasWide = wide;
        isInitialized = true;

        window.requestAnimationFrame(function () {
            header.classList.remove("is-measuring");
        });
    }

    // Keep menu button aria-expanded synchronized with native popover toggle
    menu.addEventListener("toggle", function (event) {
        if (!header.classList.contains("is-wide")) {
            menuButton.setAttribute("aria-expanded", event.newState === "open" ? "true" : "false");
        }
    });

    // Nested rounds submenu behavior (disclosure when narrow, floating popover when wide)
    if (dropdown && trigger && submenu) {
        trigger.addEventListener("click", function (event) {
            if (!header.classList.contains("is-wide")) {
                event.preventDefault();
                submenu.hidden = !submenu.hidden;
                trigger.setAttribute("aria-expanded", String(!submenu.hidden));
                return;
            }
            if (hoverPreview) {
                hoverPreview = false;
                event.preventDefault();
            }
        });

        submenu.addEventListener("toggle", function (event) {
            if (!header.classList.contains("is-wide")) return;
            const isOpen = event.newState === "open";
            trigger.setAttribute("aria-expanded", isOpen ? "true" : "false");
            if (!isOpen) {
                hoverPreview = false;
                submenu.style.top = "";
                submenu.style.left = "";
            } else if (typeof CSS !== "undefined" && typeof CSS.supports === "function" && !CSS.supports("position-area", "block-end")) {
                positionSubmenuFallback();
            }
        });

        dropdown.addEventListener("pointerenter", function (event) {
            if (!header.classList.contains("is-wide")) return;
            if (!window.matchMedia("(hover: hover)").matches || event.pointerType === "touch") return;
            if (isPopoverOpen(submenu)) return;
            if (typeof submenu.showPopover === "function") {
                try {
                    hoverPreview = true;
                    submenu.showPopover({ source: trigger });
                } catch (_) {
                    try {
                        submenu.showPopover();
                    } catch (__) {
                        hoverPreview = false;
                    }
                }
            }
        });

        dropdown.addEventListener("pointerleave", function () {
            if (!header.classList.contains("is-wide")) return;
            if (!hoverPreview) return;
            if (typeof submenu.hidePopover === "function" && isPopoverOpen(submenu)) {
                try {
                    submenu.hidePopover();
                } catch (_) {}
            }
            hoverPreview = false;
        });

        dropdown.addEventListener("focusout", function (event) {
            if (!header.classList.contains("is-wide")) return;
            if (event.relatedTarget && dropdown.contains(event.relatedTarget)) return;
            if (typeof submenu.hidePopover === "function" && isPopoverOpen(submenu)) {
                try {
                    submenu.hidePopover();
                } catch (_) {}
            }
        });
    }

    // Run immediately to avoid desktop layout flicker
    updateNavLayout(true);

    if (typeof ResizeObserver === "function") {
        const ro = new ResizeObserver(function () {
            updateNavLayout(false);
        });
        ro.observe(header);
        ro.observe(menu);
    } else {
        window.addEventListener("resize", function () {
            updateNavLayout(false);
        });
    }

    if (document.fonts && document.fonts.ready) {
        document.fonts.ready.then(function () {
            updateNavLayout(true);
        }).catch(function () {});
    }
})();
