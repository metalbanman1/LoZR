"use strict";

var worker;
var spoilerContent;
var romArray;
var storedRomArray;

function ID(s) { return document.getElementById(s); }

function getShareLink(data) {
    var seedProvided = !ID("seed").value == "";
    if(!seedProvided)
        ID("seed").value = data.seed;
    var hash = '#' + generateSettingsString(function(s) { return !s.aesthetic; });
    for(var s of options) {
        if (!s.aesthetic) continue;
        if (typeof(s.default) != 'boolean') continue;
        if (!s.default) continue;
        hash += s.short_key;
    }
    if(!seedProvided)
        ID("seed").value = "";
    var l = document.location;
    return l.origin + l.pathname + l.search + hash;
}

function getRomArray() {
    return romArray;
}

async function seedComplete(data) {
    ID("generatingdialog").checked = false;

    if (data.success)
    {
        ID("seeddonedialog").checked = true;

        var blob = new Blob([data.rom], {type: "application/octet-stream"});
        downloadRom(data.romFilename, blob);

        if (ID("seedSpan"))
            ID("seedSpan").innerText = data.seed;
        if (ID("shareseed")) {
            ID("shareseed").value = getShareLink(data);
        }

        spoilerContent = data.spoiler

        ["spoilerButton", "spoilerViewButton"].forEach(function (id) {
            if (ID(id))
                ID(id).style.display = spoilerContent ? '' : 'none';
        });

        if (ID("magpieLink")) {
            ID("magpieLink").href = `https://magpietracker.us/?shortString=${encodeURIComponent(document.location.hash)}`;
        }
    }
    else
    {
        ID("errordialog").checked = true;
        if (data.message)
            ID("failureMessage").innerText = data.message;
        else if (typeof data === "string")
            ID("failureMessage").innerText = data;
        else
            ID("failureMessage").innerText = JSON.stringify(data, null, 4);
    }
}

function seedStdout(message)
{
    console.log(message);
}

function downloadRom(filename, blob)
{
    var element = document.createElement('a');
    element.href = window.URL.createObjectURL(blob);
    element.download = filename;
    element.click();
}

function downloadSpoilers()
{
    var seed = ID("seedSpan").innerText;
    var fileExtension = ID("spoilerformat").value === "text" ? ".txt" : ".json";

    var element = document.createElement('a');
    element.href = 'data:text/plain;charset=utf-8,' + encodeURIComponent(spoilerContent);
    element.download = "LADXR_" + seed + fileExtension;
    element.click();
}

// Spoiler viewer: areas, then their locations; each item stays hidden until tapped.
function parseSpoilers(content)
{
    var areas = {}, other = [];
    function add(area, location, item, sphere) {
        if (!areas[area]) areas[area] = [];
        areas[area].push({location: location, item: item, sphere: sphere});
    }
    var json = null;
    try { json = JSON.parse(content); } catch (e) {}
    if (json && typeof json === "object") {
        (json.accessibleItems || []).concat(json.inaccessibleItems || []).forEach(function (i) {
            add(i.area || "Other", i.locationName, i.itemName, i.sphere);
        });
        Object.keys(json.entrances || {}).forEach(function (k) { other.push(k + ": " + json.entrances[k]); });
        ["lostWoods", "enemySwaps", "eggPath", "shopPrices"].forEach(function (k) {
            (json[k] || []).forEach(function (line) { other.push(typeof line === "string" ? line : JSON.stringify(line)); });
        });
    } else {
        content.split("\n").forEach(function (line) {
            var m = line.match(/^\s*(\S+) at (.+?) - (.+) \(Sphere (\d+)\)\s*$/);
            if (m) add(m[2], m[3], m[1], m[4]);
            else if (line.trim()) other.push(line.trim());
        });
    }
    return {areas: areas, other: other};
}

function itemName(name)
{
    // POWER_BRACELET -> Power bracelet
    if (!/^[A-Z0-9_]+$/.test(name)) return name;
    var text = name.replace(/_/g, " ").toLowerCase();
    return text.charAt(0).toUpperCase() + text.slice(1);
}

function viewSpoilers()
{
    var data = parseSpoilers(spoilerContent || "");
    var overlay = document.createElement("div");
    overlay.style.cssText = "position:fixed;inset:0;z-index:100000;background:var(--back-color);color:var(--fore-color);overflow:auto;padding:12px;box-sizing:border-box;font-size:16px";
    var title = document.createElement("div");
    title.style.cssText = "display:flex;align-items:center;justify-content:space-between;margin-bottom:8px";
    var heading = document.createElement("h3");
    heading.style.margin = "0";
    var close = document.createElement("button");
    close.textContent = "Close";
    close.onclick = function () { overlay.remove(); };
    title.appendChild(heading);
    title.appendChild(close);
    var list = document.createElement("div");
    overlay.appendChild(title);
    overlay.appendChild(list);
    document.body.appendChild(overlay);

    function row(text, onclick) {
        var b = document.createElement("button");
        b.style.cssText = "display:block;width:100%;text-align:left;margin:4px 0;padding:10px;white-space:normal";
        b.textContent = text;
        b.onclick = onclick;
        list.appendChild(b);
        return b;
    }
    function showAreas() {
        heading.textContent = "Spoiler";
        list.innerHTML = "";
        Object.keys(data.areas).sort().forEach(function (area) {
            row(area + " (" + data.areas[area].length + ")", function () { showArea(area); });
        });
        if (data.other.length)
            row("Other (" + data.other.length + ")", showOther);
    }
    function reveal(b, label, value) {
        var shown = false;
        b.textContent = label + ": tap to show";
        b.onclick = function () {
            shown = !shown;
            b.textContent = label + ": " + (shown ? itemName(value) : "tap to show");
        };
    }
    function back() { row("< Areas", showAreas).style.fontWeight = "bold"; }
    function showArea(area) {
        heading.textContent = area;
        list.innerHTML = "";
        back();
        data.areas[area].slice().sort(function (a, b) { return a.location < b.location ? -1 : 1; }).forEach(function (l) {
            reveal(row("", null), l.location, l.item);
        });
        overlay.scrollTop = 0;
    }
    function showOther() {
        heading.textContent = "Other";
        list.innerHTML = "";
        back();
        data.other.forEach(function (line) {
            var i = line.indexOf(":");
            if (i > 0 && i < line.length - 1) reveal(row("", null), line.slice(0, i), line.slice(i + 1).trim());
            else row(line, null);
        });
        overlay.scrollTop = 0;
    }
    showAreas();
}

// Progress reported by the randomizer (see progress.py and worker.js)
var progressState = null;

function startProgress()
{
    progressState = {start: Date.now(), last: Date.now(), percent: 0, text: "", real: false};
    if (ID("generatingprogress")) ID("generatingprogress").value = 0;
    if (ID("generatingstatus")) ID("generatingstatus").innerText = "";
    updateProgressStatus();
}

function seedProgress(data)
{
    if (!progressState) return;
    progressState.real = true;
    progressState.last = Date.now();
    progressState.percent = data.percent;
    progressState.text = data.text;
    if (ID("generatingprogress")) ID("generatingprogress").value = data.percent * 10;
    if (ID("generatingtext")) ID("generatingtext").innerText = data.text + " (" + data.percent + "%)";
    updateProgressStatus();
}

function updateProgressStatus()
{
    if (!progressState || !ID("generatingdialog").checked) return;
    var now = Date.now();
    var elapsed = Math.round((now - progressState.start) / 1000);
    var idle = Math.round((now - progressState.last) / 1000);
    var status = elapsed + " s";
    if (idle >= 30)
        status += " - no progress for " + idle + " s. It may be stuck: if this keeps going, close and restart the app.";
    else if (idle >= 10)
        status += " - still working on this step...";
    if (ID("generatingstatus")) ID("generatingstatus").innerText = status;
    setTimeout(updateProgressStatus, 500);
}

function randomGenerationString()
{
    if (progressState && progressState.real)
        return;
    if (Math.random() < 0.8)
    {
        var items = ["Power bracelet", "Shield", "Bow", "Hookshot", "Magic Rod", "Pegasus Boots", "Ocarina", "Feather", "Shovel", "Magic Powder", "Bomb", "Sword", "Flippers", "Medicine", "Tail Key", "Angler Key", "Face Key", "Bird Key", "Slime Key", "Gold Leaf", "Rupees", "Seashell", "Message", "Gel", "Boomerang", "Heart Piece", "Bowwow", "Arrows", "Single Arrow", "Max Powder Upgrade", "Max Bombs Upgrade", "Max Arrows Upgrade", "Red Tunic", "Blue Tunic", "Heart Container", "Toadstool", "Small Key", "Nightmare Key", "Map", "Compass", "Stone Beak", "Instrument"];
        var item = items[Math.floor(Math.random() * items.length)];
        var prefixes = ["Placing", "Considering", "Shuffling", "Moving", "Randomizing", "Hiding"];
        var prefix = prefixes[Math.floor(Math.random() * prefixes.length)];
        ID("generatingtext").innerText = prefix + " " + item;
    } else {
        ID("generatingtext").innerText = "Shuffling D" + Math.floor(Math.random() * 8);
    }
    if (ID("generatingdialog").checked)
        setTimeout(randomGenerationString, 1000);
}

function updateSettingsVisibility() {
    for(var s of options) {
        if (!s.visible_if) continue;
        var e = ID(s.key);
        if (!e) continue;
        var p = e.parentNode.parentNode;
        var r = ID(s.visible_if[0]);
        if (!r) continue;
        if (s.visible_if.slice(1).includes(r.value))
            p.classList.remove("hidden");
        else
            p.classList.add("hidden");
    }
}

// Settings that need the LoZR core (the custom SameBoy) for their full effect (settings.py needs_core): a note under them
function updateCoreNotes() {
    for (var s of options) {
        if (!s.needs_core || !ID(s.key) || !ID("corenote-" + s.key)) continue;
        var value = ID(s.key).value;
        var needs = Array.isArray(s.needs_core) ? s.needs_core.includes(value) : value != String(s.default);
        ID("corenote-" + s.key).classList.toggle("hidden", !needs);
    }
}

function updateGfxModImage() {
    if (!ID('gfxmod')) return;
    var gfxmod = ID('gfxmod').value
    if (gfxmod && gfxmod != 'custom') {
        var url = 'LADXR/gfx/' + gfxmod + '.png';
        ID('gfxmodimg').src = url;
        for(var s of options) {
            if (s['key'] == 'gfxmod') {
                ID('gfxmodimg').parentElement.ariaLabel = s['description'];
                for(var o of s["options"]) {
                    if (o["key"] == gfxmod && o["meta"]) {
                        ID('gfxmodimg').parentElement.ariaLabel += "\n\n" + o["label"] + " by " + o["meta"];
                    }
                }
            }
        }
    } else {
        ID('gfxmodimg').src = '';
    }
}

function updateSettingsString(filter_function) {
    var sss = generateSettingsString(filter_function);
    document.location.hash = sss.replace(/%/g, "%25"); // (decodeSettingsHash reads it back)
    if (ID("settingscheck")) scheduleSettingsCheck();
    return sss;
}

function generateSettingsString(filter_function) {
    var sss = "";
    for(var s of options) {
        if (filter_function && typeof filter_function === 'function' && !filter_function(s)) continue;
        var e = ID(s.key);
        if (!e || s.short_key === undefined) continue;
        if (typeof(s.default) == 'boolean') {
            if (e.value == "true") sss += s.short_key;
        } else if (s.options) {
            if (s.default != e.value) {
                for(var o of s.options) { if (o.key == e.value) { sss += s.short_key + o.short; } }
            }
        } else if (s.default != e.value) {
            sss += s.short_key + e.value + "~";
        }
        if(s.key == 'seed' || (s.default == e.value || (s.default && e.value=='true') || (!s.default && e.value=='false'))) {
            e.style['font-weight'] = 'normal'
        } else {
            e.style['font-weight'] = 'bold'
        }
    }
    return sss;
}

// The settings string in the page address (#...). A setting's short key can be "%" (1 golden leaf), which
// decodeURI rejects unless it starts an escape: a lone "%" is kept as it is.
function decodeSettingsHash(hash) {
    return decodeURI(hash.replace(/%(?![0-9A-Fa-f]{2})/g, "%25"));
}

function loadSettingsString() {
    var sss = decodeSettingsHash(document.location.hash);
    if (!sss.startsWith("#")) return;
    loadShortSettingsString(sss.substr(1));
}

function loadShortSettingsString(sss)
{
    console.log("Loading " + sss);
    for(var s of options) {
        var e = ID(s.key);
        if (!e) continue;
        if (typeof(s.default) == 'boolean') e.value = false;
    }

    // Per setting its key (a letter or digit, or "_"/"-" and one), then its value (settings.py loadShortString)
    var idx = 0;
    while(idx < sss.length) {
        var keyLength = (sss[idx] == "_" || sss[idx] == "-") ? 2 : 1;
        var key = sss.substr(idx, keyLength);
        idx += keyLength;
        for(var s of options) {
            var e = ID(s.key);
            if (s.short_key != key) continue;
            if (typeof(s.default) == 'boolean') {
                if (e) e.value = true;
            } else if (s.options) {
                var found = false;
                for(var o of s.options) {
                    if (o.key != s.default && sss.substr(idx).startsWith(o.short)) {
                        if (e) e.value = o.key;
                        idx += o.short.length;
                        found = true;
                        break;
                    }
                }
                if (!found && s.key == 'superweapons' && e) e.value = 'on';  // older codes: a bare "q"
            } else {
                var end = sss.indexOf("~", idx);
                if (end < 0) end = sss.length;
                if (e) e.value = sss.substr(idx, end - idx);
                idx = end + 1;
            }
        }
    }
    if (typeof syncSuperWeaponBoxes == 'function') syncSuperWeaponBoxes();
}

// Super weapons: Choose (settings superweaponitems, a letter per item, see patches/weapons.py)
var SUPER_WEAPON_ITEMS = [
    ["f", "Roc's Feather: jumps higher"],
    ["b", "Pegasus Boots: charge instantly"],
    ["p", "Power Bracelet: instant pickup, faster throws"],
    ["m", "Bombs: no limit on bombs at once"],
    ["w", "Bow: more arrows, no delay, faster arrows"],
    ["r", "Magic Rod: more fireballs, faster"],
    ["h", "Hookshot: twice as fast"],
    ["g", "Boomerang: throw as many as you want"],
    ["s", "Shovel: every dig finds something"],
    ["d", "Shield: stronger push, less knockback"],
    ["o", "Ocarina: songs play faster"],
];

function syncSuperWeaponBoxes() {
    var input = ID('superweaponitems');
    if (!input) return;
    for (var box of document.querySelectorAll('.superweaponitem')) {
        box.checked = input.value.indexOf(box.dataset.letter) >= 0;
        box.onchange = function() {
            var letters = "";
            for (var b of document.querySelectorAll('.superweaponitem')) if (b.checked) letters += b.dataset.letter;
            input.value = letters;
            updateSettingsString();
        };
    }
}

// Sections can be closed: tap a heading. collapsible: they all start closed.
function toggleSection(n) {
    var body = ID("catbody-" + n);
    var open = body.style.display == "none";
    body.style.display = open ? "" : "none";
    ID("catarrow-" + n).innerHTML = open ? "&#9662;" : "&#9656;";
}

function buildUI(filter_function, collapsible) {
    var last_cat = "";
    var html = "";
    var section = 0;
    for(var s of options) {
        if (filter_function && !filter_function(s)) continue;
        if (last_cat != s.category) {
            if (last_cat != "") html += `</div>`;
            if (collapsible) {
                section++;
                html += `<div class="row"><div class="col-sm-12"><h1 onclick="toggleSection(${section})" style="cursor:pointer;user-select:none"><span id="catarrow-${section}">&#9656;</span> ${s.category}</h1></div></div>`;
                html += `<div class="row" id="catbody-${section}" style="display:none">`;
            } else {
                html += `<div class="row"><div class="col-sm-12"><h1>${s.category}</h1></div>`
            }
            last_cat = s.category;
        }
        html += `<div class="col-sm-12 col-md-6 col-lg-4 inputcontainerparent${s.needs_core ? " hascorenote" : ""}">`;
        html += `<div class="inputcontainer tooltip bottom" aria-label="${s.description.trim().replace(/&/g, "&amp;").replace(/"/g, "&quot;").replace(/</g, "&lt;")}">`;
        html += `<label for='${s.key}'>${s.label}:</label>`;
        var opts = s.options
        if (typeof(s.default) == 'boolean') {
            opts = [{key: true, label: "Yes"}, {key: false, label: "No"}]
        }
        if (opts) {
            if (s.key == 'gfxmod') {
                html += '<input type="file" name="customgfxfile" id="customgfxfile" style="display: none">';
                html += '<img id="gfxmodimg">';
            }
            html += `<select id='${s.key}' name='${s.key}'>`;
            for(var o of opts) {
                html += `<option value='${o.key}' ${s.default==o.key?"selected":""}>${o.label}</option>`;
            }
            if (s.key == 'gfxmod') {
                html += `<option value='custom'>Custom...</option>`;
            }
            html += `</select>`;
        } else if (s.key == 'superweaponitems') {
            html += `<input type='hidden' id='${s.key}' name='${s.key}'>`;
            html += `<div style='display:flex;flex-direction:column;align-items:flex-start;flex:1 1 100%'>`;
            for (var w of SUPER_WEAPON_ITEMS) {
                html += `<label style='display:flex;align-items:center;gap:6px;font-weight:normal;margin:2px 0;white-space:normal;text-align:left'><input type='checkbox' class='superweaponitem' data-letter='${w[0]}' style='margin:0'>${w[1]}</label>`;
            }
            html += `</div>`;
        } else {
            html += `<input id='${s.key}' name='${s.key}' placeholder='${s.placeholder?s.placeholder:""}'>`;
        }
        html += `</div>`;
        if (s.needs_core)
            html += `<div class="corenote hidden" id="corenote-${s.key}">Needs the LoZR core for the full effect.</div>`;
        html += `</div>`;
    }
    html += `</div>`;
    ID("settings").innerHTML += html;
    loadSettingsString();
    syncSuperWeaponBoxes();
    for(var s of options) {
        if (ID(s.key)) {
            ID(s.key).oninput = function() { updateSettingsString(); updateSettingsVisibility(); updateCoreNotes(); }
            if (s.key == 'gfxmod') ID(s.key).oninput = function(e) {
                if (ID('gfxmod').value == 'custom') ID('customgfxfile').click();
                updateGfxModImage();
                updateSettingsString();
            };
        }
    }
    updateGfxModImage();
    updateSettingsString();
    updateSettingsVisibility();
    updateCoreNotes();
    checkStoredRom();
    if (!storedRomArray) updateForm();

    ID("rom").onchange = updateForm

    ID("submitbutton").onclick = startRomGeneration;
}

function checkStoredRom()
{
    try
    {
        var storedRom = localStorage.getItem("ladx_rom");
        if (storedRom)
        {
            var bin = atob(storedRom);
            var array = new Uint8Array(bin.length);
            for (var k = 0; k < bin.length; k++)
            {
                array[k] = bin.charCodeAt(k);
            }
            if (getRomChecksum(array) == 89122269)
            {
                romArray = array;
                storedRomArray = array;
                setValidRom(true, "ROM loaded &#10003; (tap to change)");
            }
            else
            {
                localStorage.removeItem("ladx_rom");
            }
        }
    }
    catch(e)
    {
        console.log("Error while loading stored ROM:")
        console.log(e);
    }
}

function updateForm()
{
    romArray = storedRomArray;

    var rom = ID("rom");

    if (rom.files.length < 1)
    {
        setValidRom(false);
    }
    else if (rom.files[0].size != 1024 * 1024)
    {
        var ext = rom.files[0].name.substr(rom.files[0].name.lastIndexOf(".")).toUpperCase();
        if (ext == ".ZIP")
            setValidRom(false, "Rom needs to be unzipped.");
        else
            setValidRom(false, "Invalid ROM size, needs to be 1048576 bytes.");
    }
    else
    {
        rom.files[0].arrayBuffer().then(function(buffer) {
            var a = new Uint8Array(buffer);
            var checksum = getRomChecksum(a);
            console.log("Checksum: " + rom.files[0].name + ": " + checksum);
            if (checksum != 89122269)
            {
                if (checksum == 89139089)
                    setValidRom(false, "Supplied English 1.1 instead of 1.0");
                else if (checksum == 89653611)
                    setValidRom(false, "Supplied English 1.2 instead of 1.0");
                else if (checksum == 89199617 || checksum == 89757956)
                    setValidRom(false, "Supplied French instead of English version");
                else if (checksum == 89992511 || checksum == 90082342)
                    setValidRom(false, "Supplied German instead of English version");
                else if (checksum == 87464316 || checksum == 87479931 || checksum == 87503721)
                    setValidRom(false, "Supplied Japanese instead of English version");
                else
                    setValidRom(false, "Invalid ROM");
            }
            else
            {
                romArray = a;
                setValidRom(true);
                try
                {
                    var s = "";
                    for(var b of a) { s += String.fromCharCode(b); }
                    localStorage.setItem("ladx_rom", btoa(s));
                }
                catch(e)
                {
                    console.log("Error while storing ROM:")
                    console.log(e);
                }
            }
        });
    }
}

function setValidRom(valid, msg)
{
    ID("submitbutton").disabled = !valid && !storedRomArray;
    if (valid)
        ID("romlabel").classList.remove("selectromwarning");
    else
        ID("romlabel").classList.add("selectromwarning");
    if (msg)
        ID("romlabel").innerHTML = msg;
    else if (valid)
        ID("romlabel").innerHTML = "ROM loaded &#10003; (tap to change)";
    else
        ID("romlabel").innerHTML = "Select input ROM";
}

function getRomChecksum(array)
{
    var checksum = 0;
    for(var b of array) { checksum += b; }
    return checksum;
}

async function startRomGeneration()
{
    ID("generatingdialog").checked = true;
    startProgress();
    randomGenerationString();
    var args = ["--short", updateSettingsString()];
    var data = {"input.gbc": romArray, "args": args, "id": 0};
    var e = ID("spoilerformat");
    if (e && e.value != 'none') {
        args.push("--spoilerformat");
        args.push(e.value);
    }

    e = ID("plan");
    if (e && e.value != "") {
        args.push("--plan");
        args.push('/plan.txt');
        data['plan.txt'] = new Uint8Array(await e.files[0].arrayBuffer());
    }
    e = ID("gfxmod")
    if (e.value == "custom" && ID('customgfxfile').value) {
        args.push("-s");
        args.push("gfxmod=custom.png");
        data['gfx.png'] =  new Uint8Array(await ID("customgfxfile").files[0].arrayBuffer());
    }

    await postToWorker(data);
}

// The settings check (settingsCheck.py, in the worker): red text under the Randomize button when no seed can be made
// with the settings, and the settings that will be changed. Run a moment after the last change.
var checkTimer = null;
function scheduleSettingsCheck()
{
    clearTimeout(checkTimer);
    checkTimer = setTimeout(function () { postToWorker({type: "check", short: generateSettingsString()}); }, 500);
}

function showSettingsCheck(data)
{
    var box = ID("settingscheck");
    if (!box || data.short != generateSettingsString()) return;  // (settings changed since: a newer check comes)
    box.innerHTML = "";
    data.result.errors.forEach(function (text) {
        var line = document.createElement("div");
        line.className = "checkerror";
        line.textContent = text;
        box.appendChild(line);
    });
    if (data.result.changes.length) {
        var line = document.createElement("div");
        line.className = "checkchange";
        line.textContent = "Changed when generating: " + data.result.changes.join("; ") + ".";
        box.appendChild(line);
    }
}

async function postToWorker(data)
{
    if (!worker) {
        worker = new Worker("js/worker.js");
        worker.onmessage = function(event) {
            if (event.data.type == "check")
                showSettingsCheck(event.data);
            else if (event.data.type == "done")
                seedComplete(event.data);
            else if (event.data.type == "stdout")
                seedStdout(event.data.message);
            else if (event.data.type == "progress")
                seedProgress(event.data);
            else
                console.log(event.data);
        }
        worker.onerror = console.log;
    }
    worker.postMessage(data);
}

