"use strict";
// Light or dark page (LoZR). The choice ("system", "dark" or "light") is kept in the browser storage; "system"
// follows the phone's or computer's dark mode. Dark is the html.dark class (style.css).
(function () {
    var KEY = "lozrTheme";
    var LABELS = {system: "Theme: System", dark: "Theme: Dark", light: "Theme: Light"};
    var NEXT = {system: "dark", dark: "light", light: "system"};

    function systemDark() {
        try {
            if (window.LADXRAndroid && window.LADXRAndroid.isSystemDark) return window.LADXRAndroid.isSystemDark();
        } catch (e) {}
        return !!(window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches);
    }
    function mode() {
        try { return LABELS[localStorage.getItem(KEY)] ? localStorage.getItem(KEY) : "system"; } catch (e) { return "system"; }
    }
    function apply() {
        var m = mode();
        document.documentElement.classList.toggle("dark", m === "dark" || (m === "system" && systemDark()));
    }

    window.lozrTheme = {
        label: function () { return LABELS[mode()]; },
        cycle: function () {
            try { localStorage.setItem(KEY, NEXT[mode()]); } catch (e) {}
            apply();
            return LABELS[mode()];
        },
        // A small button that switches the theme
        button: function () {
            var button = document.createElement("button");
            button.type = "button";
            button.className = "small";
            button.style.margin = "0";
            button.textContent = window.lozrTheme.label();
            button.onclick = function () { button.textContent = window.lozrTheme.cycle(); };
            return button;
        }
    };
    apply();
    if (window.matchMedia) {
        var query = window.matchMedia("(prefers-color-scheme: dark)");
        if (query.addEventListener) query.addEventListener("change", apply);
    }

    // In a browser (no Android app bar), the button goes at the top right of the main page
    if (!window.LADXRAndroid) {
        document.addEventListener("DOMContentLoaded", function () {
            if (!/(^|\/)(index\.html)?$/.test(location.pathname)) return;
            var button = window.lozrTheme.button();
            button.style.cssText = "position: absolute; top: 6px; right: 8px; margin: 0; z-index: 10";
            document.body.appendChild(button);
        });
    }
})();
