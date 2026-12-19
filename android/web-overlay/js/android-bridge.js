"use strict";
// Injected into every page of the Android build by prepare_assets.py.
// WebView cannot handle <a download> links, so hand downloads to the native app instead.
(function () {
    // The settings string in an address (#...): a lone "%" (a setting's short key) is kept as it is,
    // where decodeURI would throw.
    function decodeSettings(text) {
        return decodeURI(text.replace(/%(?![0-9A-Fa-f]{2})/g, "%25"));
    }
    if (!window.LADXRAndroid) {
        // In a browser (desktop/lozr.py): keep the settings (the page's #...) in the browser's storage instead.
        if (!/(^|\/)(index\.html)?$/.test(location.pathname) || !window.localStorage) return;
        try {
            if (!location.hash || location.hash === "#") {
                var stored = localStorage.getItem("lozrSettings");
                if (stored) history.replaceState(null, "", "#" + stored);
            }
        } catch (e) {}
        window.addEventListener("hashchange", function () {
            try { localStorage.setItem("lozrSettings", decodeSettings(location.hash.replace(/^#/, ""))); } catch (e) {}
        });
        return;
    }

    // Settings: the page keeps them in the address (#...), which is lost when the app closes.
    // Save them in the app on every change and restore them on start (main page only).
    var onMainPage = /(^|\/)(index\.html)?$/.test(location.pathname);
    if (onMainPage && window.LADXRAndroid.loadSettings) {
        try {
            if (!location.hash || location.hash === "#") {
                var saved = window.LADXRAndroid.loadSettings();
                if (saved) history.replaceState(null, "", "#" + saved);
            }
        } catch (e) {
            console.log("Restoring settings failed: " + e);
        }
        window.addEventListener("hashchange", function () {
            window.LADXRAndroid.saveSettings(decodeSettings(location.hash.replace(/^#/, "")));
        });
    }

    function toBase64(buffer) {
        var bytes = new Uint8Array(buffer);
        var chunks = [];
        for (var i = 0; i < bytes.length; i += 0x8000) {
            chunks.push(String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000)));
        }
        return btoa(chunks.join(""));
    }

    async function saveUrl(url, filename) {
        try {
            var response = await fetch(url);
            var blob = await response.blob();
            var buffer = await blob.arrayBuffer();
            window.LADXRAndroid.saveFile(filename || "download", toBase64(buffer), blob.type || "application/octet-stream");
        } catch (e) {
            alert("Saving " + filename + " failed: " + e);
        }
    }

    function isDownloadLink(a) {
        return a && a.hasAttribute("download") && /^(blob|data):/i.test(a.href);
    }

    var originalClick = HTMLAnchorElement.prototype.click;
    HTMLAnchorElement.prototype.click = function () {
        if (isDownloadLink(this)) {
            saveUrl(this.href, this.download);
            return;
        }
        return originalClick.call(this);
    };

    // File inputs: the app opens the file picker, reads the file and hands its bytes back through
    // ladxrReceiveFile, which puts the file in the input as if it had been picked normally.
    function pickWithApp(input) {
        if (!window.LADXRAndroid.pickFile || !input || input.type !== "file" || !input.id) return false;
        window.LADXRAndroid.pickFile(input.id);
        return true;
    }
    var originalInputClick = HTMLInputElement.prototype.click;
    HTMLInputElement.prototype.click = function () {
        if (pickWithApp(this)) return;
        return originalInputClick.call(this);
    };
    document.addEventListener("click", function (event) {
        var target = event.target;
        if (!target || !target.closest) return;
        var input = null;
        if (target.matches && target.matches("input[type=file]")) {
            input = target;
        } else {
            var label = target.closest("label[for]");
            if (label) input = document.getElementById(label.htmlFor);
        }
        if (input && input.type === "file" && pickWithApp(input)) {
            event.preventDefault();
        }
    }, true);
    window.ladxrReceiveFile = function (inputId, name, base64) {
        var input = document.getElementById(inputId);
        if (!input) return;
        var binary = atob(base64);
        var bytes = new Uint8Array(binary.length);
        for (var i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
        var transfer = new DataTransfer();
        transfer.items.add(new File([bytes], name));
        input.files = transfer.files;
        input.dispatchEvent(new Event("change", { bubbles: true }));
    };

    // A small bar at the top of the page showing where generated ROMs are saved.
    function addSaveFolderBar() {
        if (!window.LADXRAndroid.getSaveFolderName || document.getElementById("androidSaveFolder")) return;
        var bar = document.createElement("div");
        bar.id = "androidSaveFolder";
        bar.style.cssText = "font-size: 0.85em; padding: 4px 8px; margin: 0 0 4px 0; background: var(--lozr-bar-back); border-bottom: 1px solid var(--lozr-bar-border); display: flex; gap: 8px; align-items: center; flex-wrap: wrap";
        var text = document.createElement("span");
        var choose = document.createElement("button");
        var clear = document.createElement("button");
        [choose, clear].forEach(function (b) { b.className = "small"; b.style.margin = "0"; });
        choose.onclick = function () { window.LADXRAndroid.chooseSaveFolder(); };
        clear.textContent = "Ask each time";
        clear.onclick = function () { window.LADXRAndroid.clearSaveFolder(); };
        bar.appendChild(text);
        bar.appendChild(choose);
        bar.appendChild(clear);
        if (onMainPage) {
            var spacer = document.createElement("span");
            spacer.style.flex = "1 1 auto";
            var share = document.createElement("button");
            share.className = "small";
            share.style.margin = "0";
            share.textContent = "Share settings";
            share.onclick = function () { showSettingsCode(currentSettingsCode(), "Settings code"); };
            var enter = document.createElement("button");
            enter.className = "small";
            enter.style.margin = "0";
            enter.textContent = "Enter code";
            enter.onclick = enterSettingsCode;
            bar.appendChild(spacer);
            if (window.LADXRAndroid.showRetroArchSetup) {
                var setup = document.createElement("button");
                setup.className = "small";
                setup.style.margin = "0";
                setup.textContent = "RetroArch setup";
                setup.onclick = function () { window.LADXRAndroid.showRetroArchSetup(); };
                bar.appendChild(setup);
            }
            bar.appendChild(share);
            bar.appendChild(enter);
            if (window.lozrTheme) bar.appendChild(window.lozrTheme.button());
        }
        document.body.insertBefore(bar, document.body.firstChild);
        // The music pack (Music: Music pack): copied into the ROM folder by the app
        var music = null, musicText, musicAdd, musicRemove;
        if (onMainPage && window.LADXRAndroid.getMusicPackName) {
            music = document.createElement("div");
            music.style.cssText = bar.style.cssText;
            musicText = document.createElement("span");
            musicAdd = document.createElement("button");
            musicRemove = document.createElement("button");
            [musicAdd, musicRemove].forEach(function (b) { b.className = "small"; b.style.margin = "0"; });
            musicAdd.onclick = function () { window.LADXRAndroid.addMusicPack(); };
            musicRemove.textContent = "Remove";
            musicRemove.onclick = function () { window.LADXRAndroid.removeMusicPack(); };
            music.appendChild(musicText);
            music.appendChild(musicAdd);
            music.appendChild(musicRemove);
            bar.parentNode.insertBefore(music, bar.nextSibling);
        }
        window.ladxrRefreshSaveFolder = function () {
            var name = window.LADXRAndroid.getSaveFolderName();
            text.textContent = name ? "Saving ROMs to: " + name : "Saving ROMs: asks each time";
            choose.textContent = name ? "Change folder" : "Choose a folder";
            clear.style.display = name ? "" : "none";
            if (music) {
                var pack = window.LADXRAndroid.getMusicPackName();
                musicText.textContent = pack ? "Music pack: " + pack : "Music pack: none";
                musicAdd.textContent = pack ? "Change" : "Add music pack";
                musicRemove.style.display = pack ? "" : "none";
                music.style.display = name ? "" : "none";
            }
        };
        window.ladxrRefreshSaveFolder();
    }
    // Hints: on a touch screen a tap shows a hover hint over the controls next to it. Instead, each
    // hint gets a small "?" button that shows it in a popup.
    // A popup: content element plus buttons [{label, primary, action}]; an action returning false keeps it open.
    function showPopup(content, buttons) {
        var overlay = document.createElement("div");
        overlay.style.cssText = "position: fixed; inset: 0; background: rgba(0,0,0,0.45); z-index: 10000; display: flex; align-items: center; justify-content: center; padding: 16px";
        var box = document.createElement("div");
        box.style.cssText = "background: var(--back-color); color: var(--fore-color); border-radius: 8px; padding: 16px; width: 100%; max-width: 560px; max-height: 85vh; overflow: auto; box-shadow: 0 4px 16px rgba(0,0,0,0.3)";
        var row = document.createElement("div");
        row.style.cssText = "display: flex; gap: 8px; justify-content: flex-end; flex-wrap: wrap; margin-top: 12px";
        function close() { overlay.remove(); }
        buttons.forEach(function (b) {
            var button = document.createElement("button");
            button.type = "button";
            button.textContent = b.label;
            if (b.primary) button.className = "primary";
            button.style.margin = "0";
            button.onclick = function () { if (!b.action || b.action() !== false) close(); };
            row.appendChild(button);
        });
        box.appendChild(content);
        box.appendChild(row);
        overlay.appendChild(box);
        overlay.onclick = function (event) { if (event.target === overlay) close(); };
        document.body.appendChild(overlay);
        return close;
    }

    // --- Share settings: a short code (the #... settings string, including the seed if one is typed) ---
    function currentSettingsCode() {
        return decodeSettings(location.hash.replace(/^#/, ""));
    }
    function copyText(text) {
        if (window.LADXRAndroid.copyText) window.LADXRAndroid.copyText(text);
    }
    function showSettingsCode(code, title) {
        var content = document.createElement("div");
        var heading = document.createElement("h4");
        heading.textContent = title;
        heading.style.margin = "0 0 8px 0";
        var codeBox = document.createElement("input");
        codeBox.readOnly = true;
        codeBox.value = code || "(all default settings)";
        codeBox.style.cssText = "width: 100%; box-sizing: border-box; font-family: monospace; margin: 0";
        codeBox.onclick = function () { codeBox.select(); };
        var note = document.createElement("p");
        note.style.cssText = "font-size: 0.85em; color: var(--lozr-muted); margin: 8px 0 0 0";
        note.textContent = "Load it with \"Enter code\" in the LADXR app, or add it after # in the web randomizer's address.";
        content.appendChild(heading);
        content.appendChild(codeBox);
        content.appendChild(note);
        showPopup(content, [
            {label: "Copy", action: function () { copyText(code); }},
            {label: "Share\u2026", action: function () { window.LADXRAndroid.shareText && window.LADXRAndroid.shareText("LADXR settings: " + code); }},
            {label: "Close", primary: true}
        ]);
    }
    function enterSettingsCode() {
        var content = document.createElement("div");
        var heading = document.createElement("h4");
        heading.textContent = "Enter a settings code";
        heading.style.margin = "0 0 8px 0";
        var input = document.createElement("input");
        input.placeholder = "Paste the code here";
        input.style.cssText = "width: 100%; box-sizing: border-box; font-family: monospace; margin: 0";
        var error = document.createElement("p");
        error.style.cssText = "color: var(--lozr-error); font-size: 0.85em; margin: 6px 0 0 0";
        content.appendChild(heading);
        content.appendChild(input);
        content.appendChild(error);
        showPopup(content, [
            {label: "Cancel"},
            {label: "Load", primary: true, action: function () {
                // Accept a bare code, "LADXR settings: <code>", or a web address ending in #<code>
                var text = input.value.trim();
                var code = text.indexOf("#") >= 0 ? text.substring(text.lastIndexOf("#") + 1) : text.split(/\s+/).pop();
                if (!code) { error.textContent = "Paste a code first."; return false; }
                try {
                    loadShortSettingsString(code);
                    updateSettingsString();
                    if (window.updateSettingsVisibility) updateSettingsVisibility();
                    if (window.updateCoreNotes) updateCoreNotes();
                    if (window.updateGfxModImage) updateGfxModImage();
                } catch (e) {
                    error.textContent = "That code could not be loaded: " + e;
                    return false;
                }
            }}
        ]);
        setTimeout(function () { input.focus(); }, 50);
    }

    // After a seed is generated, the page offers a link to this app's internal address, which only
    // works inside the app. Offer the settings code (with the seed) instead.
    function fixSeedShareBox() {
        if (typeof window.getShareLink !== "function" || window.getShareLink.androidFixed) return;
        var original = window.getShareLink;
        window.getShareLink = function (data) {
            var link = original(data);
            return decodeSettings(link.substring(link.indexOf("#") + 1));
        };
        window.getShareLink.androidFixed = true;
        var button = document.getElementById("shareseedbutton");
        if (button) {
            button.onclick = function () { showSettingsCode(document.getElementById("shareseed").value, "Seed and settings code"); };
        }
    }

    // --- Sprite picker: the Graphics setting as a grid of sprite previews ---
    function addSpritePicker() {
        var select = document.getElementById("gfxmod");
        if (!select || document.getElementById("gfxbrowse")) return;
        var browse = document.createElement("button");
        browse.type = "button";
        browse.id = "gfxbrowse";
        browse.textContent = "Browse";
        browse.className = "small";
        browse.style.cssText = "flex: 0 0 auto; margin: auto 4px";
        browse.onclick = function (event) { event.preventDefault(); showSpritePicker(select); };
        select.insertAdjacentElement("afterend", browse);
    }
    function showSpritePicker(select) {
        var content = document.createElement("div");
        var heading = document.createElement("h4");
        heading.textContent = "Graphics";
        heading.style.margin = "0 0 8px 0";
        var grid = document.createElement("div");
        grid.style.cssText = "display: grid; grid-template-columns: repeat(auto-fill, minmax(96px, 1fr)); gap: 8px";
        var closePopup = null;
        Array.prototype.forEach.call(select.options, function (option) {
            if (option.value === "custom") return;
            var cell = document.createElement("button");
            cell.type = "button";
            cell.style.cssText = "margin: 0; padding: 6px 2px; display: flex; flex-direction: column; align-items: center; gap: 4px; height: auto; line-height: 1.2; font-size: 0.8em; white-space: normal; border: 2px solid " + (option.value === select.value ? "#1976d2" : "transparent");
            if (option.value) {
                var img = document.createElement("img");
                img.src = "LADXR/gfx/" + option.value + ".png";
                img.alt = option.textContent;
                img.style.cssText = "width: 64px; height: 64px; image-rendering: pixelated";
                cell.appendChild(img);
            } else {
                var placeholder = document.createElement("div");
                placeholder.textContent = "Original";
                placeholder.style.cssText = "width: 64px; height: 64px; display: flex; align-items: center; justify-content: center; border: 1px dashed #999";
                cell.appendChild(placeholder);
            }
            var label = document.createElement("span");
            label.textContent = option.textContent;
            cell.appendChild(label);
            cell.onclick = function () {
                select.value = option.value;
                select.dispatchEvent(new Event("input", { bubbles: true }));
                select.dispatchEvent(new Event("change", { bubbles: true }));
                if (closePopup) closePopup();
            };
            grid.appendChild(cell);
        });
        content.appendChild(heading);
        content.appendChild(grid);
        closePopup = showPopup(content, [{label: "Close", primary: true}]);
    }

    function showHint(text) {
        var overlay = document.createElement("div");
        overlay.style.cssText = "position: fixed; inset: 0; background: rgba(0,0,0,0.45); z-index: 10000; display: flex; align-items: center; justify-content: center; padding: 16px";
        var box = document.createElement("div");
        box.style.cssText = "background: var(--back-color); color: var(--fore-color); border-radius: 8px; padding: 16px; max-width: 520px; max-height: 80vh; overflow: auto; box-shadow: 0 4px 16px rgba(0,0,0,0.3)";
        var body = document.createElement("div");
        body.style.cssText = "white-space: pre-line; margin-bottom: 12px";
        body.textContent = text;
        var ok = document.createElement("button");
        ok.textContent = "OK";
        ok.className = "primary";
        ok.style.cssText = "margin: 0; float: right";
        box.appendChild(body);
        box.appendChild(ok);
        overlay.appendChild(box);
        function close() { overlay.remove(); }
        ok.onclick = close;
        overlay.onclick = function (event) { if (event.target === overlay) close(); };
        document.body.appendChild(overlay);
    }
    function convertHints(root) {
        var hinted = (root.matches && root.matches(".tooltip[aria-label]")) ? [root] : [];
        if (root.querySelectorAll) hinted = hinted.concat(Array.prototype.slice.call(root.querySelectorAll(".tooltip[aria-label]")));
        hinted.forEach(function (element) {
            var text = (element.getAttribute("aria-label") || "").trim();
            element.classList.remove("tooltip");
            if (!text || element.querySelector(":scope > .hint-button")) return;
            var button = document.createElement("button");
            button.type = "button";
            button.className = "hint-button";
            button.textContent = "?";
            button.setAttribute("aria-label", "Explain");
            button.style.cssText = "flex: 0 0 auto; width: 2em; min-width: 2em; height: 2em; margin: auto 4px; padding: 0; border-radius: 50%; font-weight: bold; line-height: 2em; align-self: center";
            button.onclick = function (event) { event.preventDefault(); event.stopPropagation(); showHint(text); };
            if (element.querySelector("#romlabel, #submitbutton")) {
                // The two big buttons: put the "?" on the same line
                element.style.display = "flex";
                element.style.alignItems = "center";
                var control = element.querySelector("#romlabel, #submitbutton");
                control.style.flex = "1 1 auto";
                control.style.width = "auto";
            } else {
                if (getComputedStyle(element).display !== "flex") {
                    element.style.display = "flex";
                    element.style.alignItems = "center";
                }
                // Let the setting's field fill the row, as before
                Array.prototype.forEach.call(element.querySelectorAll(":scope > select, :scope > input:not([type=checkbox])"), function (field) {
                    field.style.flex = "1 1 auto";
                    field.style.minWidth = "0";
                });
            }
            element.appendChild(button);
        });
    }
    function onReady() {
        addSaveFolderBar();
        fixSeedShareBox();
        addSpritePicker();
        convertHints(document.body);
        // Settings are built after the page loads
        new MutationObserver(function (mutations) {
            mutations.forEach(function (mutation) {
                mutation.addedNodes.forEach(function (node) { if (node.nodeType === 1) convertHints(node); });
                addSpritePicker();
            });
        }).observe(document.body, { childList: true, subtree: true });
    }
    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", onReady);
    } else {
        onReady();
    }

    // Download links that the user taps directly.
    document.addEventListener("click", function (event) {
        var a = event.target && event.target.closest ? event.target.closest("a") : null;
        if (isDownloadLink(a)) {
            event.preventDefault();
            saveUrl(a.href, a.download);
        }
    }, true);
})();
