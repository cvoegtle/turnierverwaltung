/* Visitor name modal dialog controls */
(function () {
    "use strict";

    function openVisitorNameModal() {
        const siteMenu = document.getElementById("site-menu");
        if (siteMenu && siteMenu.hasAttribute("popover") && typeof siteMenu.hidePopover === "function") {
            try {
                if (siteMenu.matches(":popover-open")) {
                    siteMenu.hidePopover();
                }
            } catch (_) {}
        }

        const dialog = document.getElementById("visitor-name-modal");
        if (!dialog) return;
        if (typeof dialog.showModal === "function") {
            if (!dialog.open) {
                dialog.showModal();
            }
        } else {
            dialog.setAttribute("open", "open");
        }

        const input = document.getElementById("visitor-name-input");
        if (input) {
            input.focus();
            if (input.value && typeof input.select === "function") {
                input.select();
            }
        }
    }

    function closeVisitorNameModal() {
        const dialog = document.getElementById("visitor-name-modal");
        if (!dialog) return;
        if (typeof dialog.close === "function") {
            dialog.close();
        } else {
            dialog.removeAttribute("open");
        }
    }

    document.addEventListener("click", function (event) {
        const target = event.target;
        if (!target || typeof target.closest !== "function") return;
        if (target.closest("[data-open-visitor-modal]")) {
            event.preventDefault();
            openVisitorNameModal();
        } else if (target.closest("[data-close-visitor-modal]")) {
            event.preventDefault();
            closeVisitorNameModal();
        }
    });

    // Fallback light-dismiss for browsers without native closedby support (e.g. Safari)
    if (typeof HTMLDialogElement !== "undefined" && !("closedBy" in HTMLDialogElement.prototype)) {
        const outside = function (e, dlg) {
            const r = dlg.getBoundingClientRect();
            return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
        };
        const dialog = document.getElementById("visitor-name-modal");
        if (dialog) {
            let pressedOutside = false;
            dialog.addEventListener("pointerdown", function (e) {
                pressedOutside = outside(e, dialog);
            });
            dialog.addEventListener("pointerup", function (e) {
                if (pressedOutside && outside(e, dialog)) {
                    closeVisitorNameModal();
                }
                pressedOutside = false;
            });
        }
    }
})();
