"use strict";
// The LoZR tracker. The seed's data (checks, icons, bingo board, map) comes from its ROM (trackerData.py, run in
// js/trackerWorker.js); the game's state from RetroArch through LoZR.exe (desktop/lozr.py /api/memory). Without a
// connection the items can be clicked instead (right click to go back).
//   tracker.html?view=obs: only the dense panel (items, dungeons, goal, bingo), for a small window or OBS.
//   tracker.html?view=map: only the map and notes.
//   &layout=columns: the panel with the dungeons in columns under the items.

const READS = [[0xD800, 0x200], [0xDA00, 0x200], [0xDC00, 0x20], [0xDDDA, 0x26], [0xB000, 0x20], [0xB300, 0x100], [0xB400, 0x102], [0xBA00, 0x110], [0x134, 0x1C]];
const POLL_MS = 1000;
const KEEP_SEEDS = 4;
const BINGO_ROWS = {"bingo": 1, "bingo-double": 2, "bingo-triple": 3, "bingo-full": 12};  // patches/bingo.py REQUIRED_ROWS
const DUNGEONS = [  // dungeon number in the checks, and its items (map, compass, beak, nightmare key, small keys)
    {n: 1, name: "Tail Cave", items: 0xDB16}, {n: 2, name: "Bottle Grotto", items: 0xDB1B},
    {n: 3, name: "Key Cavern", items: 0xDB20}, {n: 4, name: "Angler's Tunnel", items: 0xDB25},
    {n: 5, name: "Catfish's Maw", items: 0xDB2A}, {n: 6, name: "Face Shrine", items: 0xDB2F},
    {n: 7, name: "Eagle's Tower", items: 0xDB34}, {n: 8, name: "Turtle Rock", items: 0xDB39},
    {n: 0, name: "Color Dungeon", items: 0xDDDA},
];
const BOSSES = ["Moldorm", "Genie", "Slime Eye", "Angler Fish", "Slime Eel", "Facade", "Evil Eagle", "Hot Head"];
const TRADE = ["Yoshi Doll", "Ribbon", "Dog Food", "Bananas", "Stick", "Honeycomb", "Pineapple", "Hibiscus", "Letter",
               "Broom", "Fishing Hook", "Necklace", "Scale", "Magnifying Lens"];
const INSTRUMENTS = ["Full Moon Cello", "Conch Horn", "Sea Lily's Bell", "Surf Harp", "Wind Marimba", "Coral Triangle",
                     "Organ of Evening Calm", "Thunder Drum"];

const view = new URLSearchParams(location.search).get("view");
// The panel: the dungeons in rows beside the items, or (&layout=columns) in columns under them
const layout = new URLSearchParams(location.search).get("layout") === "columns" ? "columns" : "rows";
if (layout === "rows") document.body.classList.add("rows");
if (view === "obs") document.body.classList.add("obs");
if (view === "map") document.body.classList.add("mapOnly");

function ID(s) { return document.getElementById(s); }
function bcd(v) { return (v >> 4) * 10 + (v & 15); }
function toBcd(n) { n = Math.max(0, Math.min(99, n)); return ((n / 10) | 0) << 4 | n % 10; }

// The game's memory: what RetroArch gave, or the clicks without a connection
class Memory {
    constructor() { this.bytes = new Uint8Array(0x10000); this.known = new Uint8Array(0x10000); }
    get(address) { return this.known[address] ? this.bytes[address] : undefined; }
    byte(address) { return this.bytes[address]; }
    set(address, value) { this.bytes[address] = value & 0xFF; this.known[address] = 1; }
    fillReads() { for (const [address, length] of READS) for (let n = 0; n < length; n++) this.known[address + n] = 1; }
    save() {
        return READS.map(([address, length]) => Array.from(this.bytes.slice(address, address + length), (b) => b.toString(16).padStart(2, "0")).join(""));
    }
    load(saved) {
        READS.forEach(([address, length], index) => {
            const hex = saved && saved[index];
            if (!hex) return;
            for (let n = 0; n < length; n++) this.bytes[address + n] = parseInt(hex.substr(n * 2, 2), 16) || 0;
        });
        this.fillReads();
    }
}

// What each tracked item reads, and what a click does to it
function inventory(id) {
    return {
        get: (m) => { for (let a = 0xDB00; a < 0xDB10; a++) if (m.byte(a) === id) return {on: true}; return {on: false}; },
        click: (m) => {
            for (let a = 0xDB00; a < 0xDB10; a++) if (m.byte(a) === id) { m.set(a, 0); return; }
            for (let a = 0xDB02; a < 0xDB10; a++) if (m.byte(a) === 0) { m.set(a, id); return; }
        },
    };
}
function level(address, max, text) {
    return {
        get: (m) => { const v = m.byte(address); return {on: v > 0, text: text ? text(v) : v > 1 ? "L" + v : ""}; },
        click: (m, step) => m.set(address, (m.byte(address) + step + max + 1) % (max + 1)),
    };
}
function flag(address, mask) {
    return {
        get: (m) => ({on: !!(m.byte(address) & mask)}),
        click: (m) => m.set(address, m.byte(address) ^ mask),
    };
}
function nonzero(address) {
    return {
        get: (m) => ({on: m.byte(address) !== 0}),
        click: (m) => m.set(address, m.byte(address) ? 0 : 1),
    };
}
function count(address, max, isBcd) {
    const read = (m) => isBcd ? bcd(m.byte(address)) : m.byte(address);
    return {
        get: (m) => { const v = read(m); return {on: v > 0, text: v > 0 ? String(v) : ""}; },
        click: (m, step) => { const v = Math.max(0, Math.min(max, read(m) + step)); m.set(address, isBcd ? toBcd(v) : v); },
    };
}
function tradeHeld(m) { return TRADE.map((_, n) => n < 8 ? !!(m.byte(0xDB40) & 1 << n) : !!(m.byte(0xDB7F) & 1 << (n - 8))); }
const trade = {  // one cell: the last trade item held
    get: (m) => {
        const held = tradeHeld(m), last = held.lastIndexOf(true);
        return {on: last >= 0, icon: "trade" + (last >= 0 ? last + 1 : 1),
                tip: last >= 0 ? TRADE.filter((_, n) => held[n]).join(", ") : "Trade items"};
    },
    click: (m, step) => {
        const last = tradeHeld(m).lastIndexOf(true), next = Math.max(-1, Math.min(13, last + step));
        m.set(0xDB40, next >= 0 && next < 8 ? 1 << next : 0);
        m.set(0xDB7F, next >= 8 ? 1 << (next - 8) : 0);
    },
};

function itemList(options) {
    const items = [
        ["sword", "Sword", level(0xDB4E, options.swords4 ? 4 : 2)],
        ["shield", "Shield", level(0xDB44, 2)],
        ["bracelet", "Power Bracelet", level(0xDB43, 2)],
        ["bow", "Bow", inventory(0x05)],
        ["hookshot", "Hookshot", inventory(0x06)],
        ["rod", "Magic Rod", inventory(0x07)],
        ["boots", "Pegasus Boots", inventory(0x08)],
        ["ocarina", "Ocarina", inventory(0x09)],
        ["feather", "Roc's Feather", inventory(0x0A)],
        ["shovel", "Shovel", inventory(0x0B)],
        ["powder", "Magic Powder", inventory(0x0C)],
        ["bomb", "Bombs", inventory(0x02)],
        ["boomerang", "Boomerang", inventory(0x0D)],
        ["flippers", "Flippers", nonzero(0xDB3E)],
        ["medicine", "Medicine", nonzero(0xDB3F)],
        ["toadstool", "Toadstool", inventory(0x0E)],
        ["trade1", "Trade items", trade],
        ["rooster", "Rooster", inventory(0x0F)],
        ["song1", "Ballad of the Wind Fish", flag(0xDB49, 0x04)],
        ["song2", "Manbo's Mambo", flag(0xDB49, 0x02)],
        ["song3", "Frog's Song of Soul", flag(0xDB49, 0x01)],
        ["tailkey", "Tail Key", nonzero(0xDB11)],
        ["anglerkey", "Angler Key", nonzero(0xDB12)],
        ["facekey", "Face Key", nonzero(0xDB13)],
        ["birdkey", "Bird Key", nonzero(0xDB14)],
        ["slimekey", "Slime Key", nonzero(0xDB15)],
        ["leaf", "Golden Leaves", count(0xDB42, 5)],
        ["seashell", "Secret Seashells", count(0xDB41, 50, true)],
        ["heartcontainer", "Hearts", count(0xDB5B, 14)],
        ["heartpiece", "Pieces of Heart", count(0xDB5C, 3)],
    ];
    if (!options.rooster) items.splice(items.findIndex((i) => i[0] === "rooster"), 1);
    if (options.silverarrows) items.push(["silverarrows", "Silver Arrows", flag(0xDB6D, 0x04)]);
    if (options.wallets) items.push(["rupee", "Wallet", level(0xDB59, 3, (v) => ["", "99", "999", "9999"][v] || "")]);
    if (seed.goal.kind === "triforce" || options.mix_triforce) items.push(["triforce", "Triforce pieces", count(0xD9AE, 99, true)]);
    return items;
}

// State
let seed = null;        // trackerData.fromRom of the seed being tracked (with .map once drawn)
let icons = {};         // icon name: data URL
let bossIcons = [];
let memory = new Memory();
let live = false;       // the memory comes from RetroArch
let bingoMarks = new Set();
let notes = {};
// shuffled entrances: doors linked by hand, the doors and exits taken (the game's warp log), those already noted, and
// the lines on the map hidden or deleted
const NEW_DOOR_STATE = () => ({links: {}, noted: [], seen: [], hidden: [], deleted: [], lines: true});
let doorState = NEW_DOOR_STATE();
let selected = null;    // the selected map room
let worker = null;
let server = false;     // LoZR.exe answers (it keeps the seeds too)

function iconUrl(rgba, width, height) {
    const canvas = document.createElement("canvas");
    canvas.width = width || 16;
    canvas.height = height || 16;
    const bytes = Uint8ClampedArray.from(atob(rgba), (c) => c.charCodeAt(0));
    canvas.getContext("2d").putImageData(new ImageData(bytes, canvas.width, canvas.height), 0, 0);
    return canvas.toDataURL();
}

// Seeds are kept in IndexedDB (the map is too big for localStorage), and with LoZR.exe for other pages (OBS)
function database() {
    return new Promise((resolve, reject) => {
        const request = indexedDB.open("lozr-tracker", 1);
        request.onupgradeneeded = () => request.result.createObjectStore("seeds");
        request.onsuccess = () => resolve(request.result);
        request.onerror = () => reject(request.error);
    });
}
async function storedSeed(header) {
    try {
        const db = await database();
        const found = await new Promise((resolve) => {
            const request = db.transaction("seeds").objectStore("seeds").get(header);
            request.onsuccess = () => resolve(request.result || null);
            request.onerror = () => resolve(null);
        });
        if (found) return found;
    } catch (e) {}
    if (!server) return null;
    try {
        const response = await fetch("api/seed?header=" + header);
        return response.ok ? await response.json() : null;
    } catch (e) { return null; }
}
async function storeSeed(data) {
    let headers = [];
    try { headers = JSON.parse(localStorage.getItem("lozr-tracker-seeds")) || []; } catch (e) {}
    headers = [data.header].concat(headers.filter((h) => h !== data.header));
    localStorage.setItem("lozr-tracker-seeds", JSON.stringify(headers.slice(0, KEEP_SEEDS)));
    try {
        const db = await database();
        const store = db.transaction("seeds", "readwrite").objectStore("seeds");
        store.put(data, data.header);
        for (const old of headers.slice(KEEP_SEEDS)) {
            store.delete(old);
            localStorage.removeItem("lozr-tracker-state-" + old);
            localStorage.removeItem("lozr-tracker-notes-" + old);
        }
    } catch (e) { console.log("Could not keep the seed:", e); }
    fetch("api/seed", {method: "POST", body: JSON.stringify(data)}).catch(() => {});
}
function lastHeader() {
    try { return (JSON.parse(localStorage.getItem("lozr-tracker-seeds")) || [])[0]; } catch (e) { return null; }
}
function savedState() {
    try { return JSON.parse(localStorage.getItem("lozr-tracker-state-" + seed.header) || "{}"); } catch (e) { return {}; }
}
function saveState() {
    if (!seed) return;
    const state = {...savedState(), bingo: [...bingoMarks]};
    if (!live) state.memory = memory.save();
    localStorage.setItem("lozr-tracker-state-" + seed.header, JSON.stringify(state));
}
function loadNotes() {
    try { notes = JSON.parse(localStorage.getItem("lozr-tracker-notes-" + seed.header) || "{}"); } catch (e) { notes = {}; }
    try { doorState = Object.assign(NEW_DOOR_STATE(), JSON.parse(localStorage.getItem("lozr-tracker-doors-" + seed.header) || "{}")); }
    catch (e) { doorState = NEW_DOOR_STATE(); }
}
function saveNotes() {
    localStorage.setItem("lozr-tracker-notes-" + seed.header, JSON.stringify(notes));
    localStorage.setItem("lozr-tracker-doors-" + seed.header, JSON.stringify(doorState));
}

// Shuffled entrances (trackerData.py entrances). A door or a place's exit is known once taken (the game's warp log,
// patches/warplog.py: the room left and where the warp went), once you have been in the place behind a door (its
// visited flag, for seeds without the log), or once you link a door by hand. A place's checks show in the map room of
// a known door that leads there (through other places too); a door or exit that comes out at another door gets an
// arrow, which you can hide or delete; each one found adds a line to the notes once (yours to edit).
const WARP_LOG = 0xBA00;
function doors() { return (seed && seed.entrances && seed.entrances.doors) || []; }
function exits() { return (seed && seed.entrances && seed.entrances.exits) || []; }
function placeName(place) { return (seed.entrances.places[place] || {name: place}).name; }
function reaches(place, other) {
    // can you walk from one place to the other inside (one-way passages only go one way)
    const info = seed.entrances.places[place];
    return place === other || !!(info && info.reach && info.reach.includes(other));
}
function warpKey(indoor, map, room) {
    const hex = (n) => n.toString(16).padStart(2, "0");
    return indoor ? "i:" + hex(map) + ":" + hex(room) : "o:" + hex(room);
}
function readWarpLog() {
    // the last 16 warps: any that is a shuffled door or exit, taken
    if (!seed.entrances || memory.get(WARP_LOG + 1) !== 0xA9) return false;
    let found = false;
    for (let n = 0; n < 16; n++) {
        const at = WARP_LOG + 0x10 + n * 16, e = [];
        for (let i = 0; i < 6; i++) e.push(memory.get(at + i));
        if (e.some((v) => v === undefined)) continue;
        const from = warpKey(e[0], e[1], e[2]), to = warpKey(e[3], e[4], e[5]);
        for (const source of doors().concat(exits())) {
            if (source.from === from && source.warp === to && !doorState.seen.includes(source.id)) {
                doorState.seen.push(source.id);
                found = true;
            }
        }
    }
    return found;
}
function doorFound(door) {
    // the place behind it visited (when only this door leads there)
    if (door.room === null || door.room === undefined) return false;
    const address = door.room >= 0x300 ? 0xDDE0 + door.room - 0x300 : 0xD800 + door.room;
    return memory.known[address] && (memory.get(address) & 0x80) !== 0;
}
function destination(source) {
    // where a door or exit leads, if known: a place's name, or "@" and the door it comes out at
    const dest = source.to || "@" + source.out;
    if (source.id in doorState.links) return doorState.links[source.id];
    if (doorState.seen.includes(source.id)) return dest;
    if (source.to && source.cell !== undefined && doorFound(source)) return dest;
    return null;
}
function destName(dest) {
    if (!dest) return "?";
    if (dest[0] === "@") {
        const door = doors().find((d) => d.id === dest.substr(1));
        const named = doors().concat(exits()).find((d) => d.out === dest.substr(1));
        return "the " + (door ? door.name : named ? named.outName : dest.substr(1)) + " door";
    }
    return placeName(dest);
}
function destCell(dest) {
    if (!dest || dest[0] !== "@") return null;
    const id = dest.substr(1), door = doors().find((d) => d.id === id);
    if (door) return door.cell;
    const named = doors().concat(exits()).find((d) => d.out === id);
    return named ? named.outCell : null;
}
function entryCells() {
    // place -> the map rooms of known doors that lead into it (through places and their exits); and the arrows
    const known = {};
    for (const exit of exits()) {
        const dest = destination(exit);
        if (dest) known[exit.place] = dest;
    }
    const cells = {}, arrows = [];
    for (const door of doors()) {
        const dest = destination(door);
        if (!dest) continue;
        if (dest[0] === "@") {
            arrows.push({key: door.id, from: door.cell, to: destCell(dest), fromDoor: door.id, toDoor: dest.substr(1),
                         label: door.name + " \u2192 " + destName(dest)});
            continue;
        }
        const seen = new Set(), todo = [dest];
        while (todo.length) {  // the places reached from this door, without going out
            const place = todo.pop();
            if (seen.has(place)) continue;
            seen.add(place);
            (cells[place] = cells[place] || []).includes(door.cell) || cells[place].push(door.cell);
            for (const other of (seed.entrances.places[place] || {}).reach || []) todo.push(other);
            const out = known[place];
            if (out && out[0] !== "@") todo.push(out);
            else if (out && !seed.entrances.twoWay) {
                arrows.push({key: place + ":inside|" + door.id, from: door.cell, to: destCell(out), fromDoor: door.id,
                             toDoor: out.substr(1),
                             label: door.name + " \u2192 " + placeName(place) + " \u2192 out at " + destName(out)});
            }
        }
    }
    return {cells, arrows: arrows.filter((a) => a.to !== null && a.toDoor !== a.fromDoor)};
}
let entryCache = null;
function entries() { return entryCache || (entryCache = entryCells()); }
function checkCell(check) {
    if (!check.inside) return check.cell;
    for (const place of check.inside) if (entries().cells[place]) return entries().cells[place][0];
    return null;
}
function noteFound() {
    // each door or exit found by going through it: a line in the notes of the map room it is about, once
    let changed = false;
    const add = (cell, line) => {
        const text = notes[cell] || "";
        if (!text.includes(line)) notes[cell] = text ? text.replace(/\s*$/, "") + "\n" + line : line;
        if (cell === selected && document.activeElement === ID("note")) ID("note").value = notes[cell];
        changed = true;
    };
    for (const door of doors()) {
        if (doorState.noted.includes(door.id) || door.id in doorState.links) continue;
        const dest = destination(door);
        if (!dest) continue;
        const oneWay = dest[0] === "@" && !seed.entrances.twoWay ? " (one way)" : "";
        add(door.cell, door.name + (dest[0] === "@" ? " comes out at " : " leads to ") + destName(dest) + oneWay);
        doorState.noted.push(door.id);
    }
    for (const line of mapLines()) {  // a connector you can only cross one way
        if (!line.note || doorState.noted.includes(line.key)) continue;
        add(line.from, line.label);
        doorState.noted.push(line.key);
    }
    if (!seed.entrances.twoWay) {
        for (const exit of exits()) {
            if (doorState.noted.includes(exit.id) || !doorState.seen.includes(exit.id)) continue;
            const dest = destination(exit);
            if (dest[0] === "@") add(destCell(dest), exit.name + " comes out here");
            else {
                const cells = entries().cells[exit.place];
                if (!cells) continue;  // (once a door into it is known)
                for (const cell of cells) add(cell, exit.name + " leads to " + destName(dest));
            }
            doorState.noted.push(exit.id);
        }
    }
    if (changed) saveNotes();
}
function mapLines() {
    // the lines on the map: two-way (gold) or one way (a red arrow). Arrows: doors that come out at another door
    // (two-way with coupled entrances, or once found both ways); lines: the ends of a connector cave, an arrow
    // past a one-way passage
    const lines = [], arrows = entries().arrows, used = new Set();
    for (const a of arrows) {
        if (used.has(a)) continue;
        used.add(a);
        const back = arrows.find((b) => !used.has(b) && b.fromDoor === a.toDoor && b.toDoor === a.fromDoor);
        if (back) {
            used.add(back);
            lines.push({key: a.key + "&" + back.key, from: a.from, to: a.to, fromDoor: a.fromDoor, toDoor: a.toDoor,
                        arrow: false, label: a.label + "\n" + back.label});
        } else if (seed.entrances.twoWay) {
            lines.push(Object.assign({}, a, {arrow: false, label: a.label.replace(" \u2192 ", " \u2194 ")}));
        } else {
            lines.push(Object.assign({}, a, {arrow: true, label: a.label + " (one way)"}));
        }
    }
    if (seed.entrances.twoWay) {
        const groups = {};
        for (const door of doors()) {
            const dest = destination(door);
            if (!dest || dest[0] === "@" || !seed.entrances.places[dest]) continue;
            const group = seed.entrances.places[dest].group;
            (groups[group] = groups[group] || []).push(door);
        }
        for (const list of Object.values(groups)) {
            const ends = [];  // (doors you can walk between both ways: one end)
            for (const door of list) {
                const place = destination(door);
                const end = ends.find((e) => reaches(destination(e), place) && reaches(place, destination(e)));
                if (!end) ends.push(door);
                else {
                    lines.push({key: end.id + "~" + door.id, from: end.cell, to: door.cell, fromDoor: end.id,
                                toDoor: door.id, arrow: false, label: end.name + " \u2194 " + door.name});
                }
            }
            for (const x of ends) {
                for (const y of ends) {
                    const [px, py] = [destination(x), destination(y)];
                    if (x === y || !reaches(px, py)) continue;
                    if (ends.some((z) => z !== x && z !== y && reaches(px, destination(z)) && reaches(destination(z), py))) continue;
                    lines.push({key: x.id + ">" + y.id, from: x.cell, to: y.cell, fromDoor: x.id, toDoor: y.id,
                                arrow: true, note: true, label: x.name + " \u2192 " + y.name + " (one way)"});
                }
            }
        }
    }
    return lines.filter((l) => l.to !== null && l.toDoor !== l.fromDoor && !doorState.deleted.includes(l.key));
}
function doorSpot(id, cell) {
    // a door's spot on the map, in map pixels (a map room is 160 by 128): where you come out, half a tile up to the
    // door; or the middle of its room
    const spot = seed.entrances.spots && seed.entrances.spots[id];
    return spot ? [spot[0], spot[1] - 8] : [cell % 16 * 160 + 80, (cell >> 4) * 128 + 64];
}
function renderLinks() {
    const svg = ID("links");
    svg.textContent = "";
    if (!seed || !seed.entrances || !doorState.lines) return;
    const ns = "http://www.w3.org/2000/svg";
    const defs = document.createElementNS(ns, "defs");
    defs.innerHTML = '<marker id="arrowHead" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="4" markerHeight="4" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#f0564a"/></marker>';
    svg.appendChild(defs);
    for (const l of mapLines()) {
        if (doorState.hidden.includes(l.key)) continue;
        const line = document.createElementNS(ns, "line");
        const [x1, y1] = doorSpot(l.fromDoor, l.from), [x2, y2] = doorSpot(l.toDoor, l.to);
        line.setAttribute("x1", x1); line.setAttribute("y1", y1);
        line.setAttribute("x2", x2); line.setAttribute("y2", y2);
        if (l.arrow) { line.setAttribute("marker-end", "url(#arrowHead)"); line.classList.add("arrow"); }
        svg.appendChild(line);
    }
}

function useSeed(data) {
    seed = data;
    icons = {};
    for (const [name, rgba] of Object.entries(seed.icons)) icons[name] = iconUrl(rgba);
    bossIcons = (seed.bosses || []).map((b) => iconUrl(b.rgba, b.w, b.h));
    if (seed.bingo) {
        for (const square of seed.bingo.squares) square.url = iconUrl(square.color || square.icon);
        seed.bingo.bank = Uint8Array.from(atob(seed.bingo.code), (c) => c.charCodeAt(0));
    }
    const state = savedState();
    bingoMarks = new Set(state.bingo || []);
    if (!live) { memory = new Memory(); memory.load(state.memory); }
    loadNotes();
    ID("empty").hidden = true;
    ID("main").hidden = false;
    ID("seedText").textContent = "Seed " + seed.seed.substr(0, 8) + (seed.race ? " (race)" : "");
    build();
    showMap();
    render();
}

// The dense panel
function makeItem(icon, tip, className) {
    const div = document.createElement("div");
    div.className = "item off" + (className ? " " + className : "");
    const img = document.createElement("img");
    img.src = icons[icon] || icon || "";
    div.appendChild(img);
    const badge = document.createElement("span");
    badge.className = "badge";
    div.appendChild(badge);
    if (tip) div.dataset.tip = tip;
    return div;
}
function clickable(element, kind) {
    const act = (step) => { if (!live) { kind.click(memory, step); saveState(); render(); } };
    element.addEventListener("click", () => act(1));
    element.addEventListener("contextmenu", (event) => { event.preventDefault(); act(-1); });
}
function showItem(div, state) {
    div.classList.toggle("off", !state.on);
    div.querySelector(".badge").textContent = state.text || "";
    if (state.icon) div.querySelector("img").src = icons[state.icon];
    if (state.tip) div.dataset.tip = state.tip;
}

let views = [];
function build() {
    views = [];
    const items = ID("items"), dungeons = ID("dungeons");
    items.textContent = dungeons.textContent = "";
    for (const [icon, name, kind] of itemList(seed.options)) {
        const div = makeItem(icon, name);
        clickable(div, kind);
        items.appendChild(div);
        views.push(() => showItem(div, kind.get(memory)));
    }

    // Dungeons: name and checks left, instrument, boss soul, nightmare key and beak, small keys, map and compass.
    // One per row beside the items, or one per column (&layout=columns).
    const cell = (icon, tip, kind, className) => {
        const div = makeItem(icon, tip, className);
        clickable(div, kind);
        views.push(() => showItem(div, kind.get(memory)));
        return div;
    };
    const blank = () => { const div = document.createElement("div"); div.className = "item"; div.style.visibility = "hidden"; return div; };
    const pair = (d, halves) => {  // two 8x16 sprites at 2x in one cell
        const div = document.createElement("div");
        div.className = "item pair";
        div.dataset.tip = halves.map((h) => h[1]).join(", ");
        for (const [icon, , offset] of halves) {
            const img = document.createElement("img");
            img.src = icons[icon];
            const kind = nonzero(d.items + offset);
            clickable(img, kind);
            div.appendChild(img);
            views.push(() => img.classList.toggle("off", !kind.get(memory).on));
        }
        return div;
    };
    const parts = DUNGEONS.map((dungeon) => {
        const label = document.createElement("div");
        label.className = "label";
        label.innerHTML = (dungeon.n ? "D" + dungeon.n : "D0") + "<b></b>";
        const checks = seed.checks.filter((c) => c.dungeon === dungeon.n);
        views.push(() => {
            const n = checks.filter((c) => !checkDone(c)).length;
            label.querySelector("b").textContent = n ? String(n) : "✓";
            label.querySelector("b").className = n ? "" : "none";
            label.dataset.tip = dungeon.name + ": " + n + " of " + checks.length + " checks left";
        });
        const d = dungeon;
        return [label,
                d.n ? cell("instrument" + d.n, INSTRUMENTS[d.n - 1], flag(0xDB65 + d.n - 1, 0x02)) : blank()]
            .concat(seed.options.bosssouls ? [d.n ? cell(bossIcons[d.n - 1], BOSSES[d.n - 1] + "'s soul", flag(0xDAFF, 1 << (d.n - 1)), "boss") : blank()] : [])
            .concat([pair(d, [["nightmarekey", "Nightmare Key", 3], ["beak", "Stone Beak", 2]]),
                     cell("smallkey", "Small keys", count(d.items + 4, 9)),
                     pair(d, [["map", "Map", 0], ["compass", "Compass", 1]])]);
    });
    if (layout === "rows") {
        dungeons.style.gridTemplateColumns = "auto repeat(" + (parts[0].length - 1) + ", var(--c))";
        for (const row of parts) for (const element of row) dungeons.appendChild(element);
    } else {
        for (let k = 0; k < parts[0].length; k++) for (const row of parts) dungeons.appendChild(row[k]);
    }

    // Bingo: each square's goal shows on hover
    const bingo = ID("bingo");
    bingo.textContent = "";
    bingo.hidden = !seed.bingo;
    if (seed.bingo) {
        seed.bingo.squares.forEach((square, n) => {
            const div = document.createElement("div");
            div.className = "square";
            const names = (square.item || "").split("+").filter((name) => icons[name]);
            if (names.length > 1) div.classList.add("pair");
            const box = document.createElement("span");
            box.className = "icons";
            if (square.picture) {  // a whole enemy, in colour
                const img = document.createElement("img");
                const { w, h, rgba } = square.picture;
                img.src = iconUrl(rgba, w, h);
                img.className = "picture";
                const scale = Math.floor(30 / Math.max(w, h));
                if (scale >= 2) {  // a small sprite: whole pixels
                    img.classList.add("pixel");
                    img.style.width = w * scale + "px";
                    img.style.height = h * scale + "px";
                }
                box.appendChild(img);
            } else {
                for (const name of names.length ? names : [null]) {
                    const img = document.createElement("img");
                    img.src = name ? icons[name] : square.url;
                    if (!name && !square.color) img.className = "grey";  // the board's own grey tile
                    box.appendChild(img);
                }
            }
            div.appendChild(box);
            if (square.badge) {
                const badge = document.createElement("span");
                badge.className = "badge";
                badge.textContent = square.badge;
                div.appendChild(badge);
            }
            div.dataset.tip = square.text;
            div.addEventListener("click", () => {
                if (bingoMarks.has(n)) bingoMarks.delete(n); else bingoMarks.add(n);
                saveState();
                render();
            });
            bingo.appendChild(div);
        });
    }
    buildMap();
}

function checkDone(check) {
    return !!(memory.byte(check.address) & check.mask) || !!(check.alt && memory.byte(check.alt) & check.mask);
}

function bingoState() {
    const squares = seed.bingo.squares.map((square, n) => {
        const result = runBankCheck(seed.bingo.bank, square.check, (a) => memory.get(a));
        return {done: result === true || bingoMarks.has(n), unknown: result === null};
    });
    const lines = [];
    for (let n = 0; n < 5; n++) {
        lines.push([0, 1, 2, 3, 4].map((x) => n * 5 + x));
        lines.push([0, 1, 2, 3, 4].map((y) => y * 5 + n));
    }
    lines.push([0, 6, 12, 18, 24], [4, 8, 12, 16, 20]);
    return {squares, lines: lines.filter((line) => line.every((n) => squares[n].done)).length};
}

function goalText() {
    const options = seed.options, goal = seed.goal, kind = goal.kind;
    const instruments = INSTRUMENTS.filter((_, n) => memory.byte(0xDB65 + n) & 0x02).length;
    const parts = [];
    const progress = (label, have, need) => parts.push(`${label} <b class="${have >= need ? "met" : ""}">${have}/${need}</b>`);
    if (kind === "open") parts.push("Egg open");
    else if (kind === "seashells") progress("Shells", bcd(memory.byte(0xDB41)), 20);
    else if (kind === "triforce") progress("Triforce", bcd(memory.byte(0xD9AE)), goal.needed || 20);
    else if (kind === "maze") parts.push("Sign maze");
    else if (kind.startsWith("bingo")) progress("Bingo", bingoState().lines, BINGO_ROWS[kind]);
    else if (kind === "mix") {
        if (options.mix_instruments) progress("Inst.", instruments, parseInt(options.mix_instruments));
        if (options.mix_seashells) progress("Shells", bcd(memory.byte(0xDB41)), parseInt(options.mix_seashells));
        if (options.mix_triforce) progress("Triforce", bcd(memory.byte(0xD9AE)), goal.needed || 20);
        if (options.mix_bingo) progress("Bingo", bingoState().lines, BINGO_ROWS[options.mix_bingo]);
        if (options.mix_need === "any") parts.push("(any)");
    } else progress("Egg", instruments, goal.needed === null ? 8 : goal.needed);
    return parts.join(" ");
}

// The map: a cell per overworld room, with the checks you reach from there and your notes
function roomChecks(room) { return seed.checks.filter((c) => checkCell(c) === room); }
function roomDoors(room) { return doors().filter((d) => d.cell === room); }
function roomLines(room) { return seed.entrances ? mapLines().filter((l) => l.from === room || l.to === room) : []; }
function buildMap() {
    const cells = ID("cells");
    cells.textContent = "";
    for (let room = 0; room < 256; room++) {
        const div = document.createElement("div");
        div.className = "cell";
        const left = document.createElement("span");
        left.className = "left";
        div.appendChild(left);
        const door = document.createElement("span");
        door.className = "door";
        div.appendChild(door);
        div.addEventListener("click", () => { select(room); ID("note").focus(); });
        div.dataset.tip = "";
        div.tipText = () => {
            const checks = roomChecks(room), open = checks.filter((c) => !checkDone(c)).length;
            const lines = [];
            if (checks.length) lines.push(open ? open + " of " + checks.length + " checks left" : "All checks done");
            for (const door of roomDoors(room)) {  // (a found door's line is in the notes already)
                const dest = destination(door);
                if (!dest || !(notes[room] || "").includes(door.name)) lines.push(door.name + " \u2192 " + destName(dest));
            }
            if (notes[room]) lines.push(notes[room]);
            return lines.join("\n");
        };
        cells.appendChild(div);
    }
    if (selected === null) selected = 0x92;  // Mabe Village
}
function showMap() {
    ID("mapWait").hidden = !!seed.map;
    if (seed.map) ID("mapImage").src = "data:image/png;base64," + seed.map;
    else ID("mapImage").removeAttribute("src");
}
function select(room) {
    selected = (room + 256) % 256;
    renderRoom();
}
function renderMap() {
    const cells = ID("cells").children;
    for (let room = 0; room < 256; room++) {
        const checks = roomChecks(room), open = checks.filter((c) => !checkDone(c)).length;
        const div = cells[room];
        div.querySelector(".left").textContent = open ? String(open) : "";
        const unknown = roomDoors(room).filter((d) => !destination(d)).length;
        div.querySelector(".door").textContent = unknown ? "?".repeat(Math.min(unknown, 3)) : "";
        div.classList.toggle("cleared", checks.length > 0 && open === 0);
        div.classList.toggle("noted", !!notes[room]);
        div.classList.toggle("selected", room === selected);
    }
}
function renderRoom() {
    if (!seed) return;
    const checks = roomChecks(selected);
    const areas = [...new Set(checks.map((c) => c.area).filter(Boolean))];
    ID("roomTitle").textContent = (areas.length ? areas.join(", ") : "Room") + " (" + selected.toString(16).toUpperCase().padStart(2, "0") + ")";
    const doorList = ID("roomDoors");
    if (!doorList.contains(document.activeElement)) {
        doorList.textContent = "";
        const places = seed.entrances ? Object.keys(seed.entrances.places).sort((a, b) => placeName(a).localeCompare(placeName(b))) : [];
        const outs = seed.entrances && !seed.entrances.twoWay ? doors().slice().sort((a, b) => a.name.localeCompare(b.name)) : [];
        for (const door of roomDoors(selected)) {
            const li = document.createElement("li");
            const label = document.createElement("span");
            label.textContent = door.name + " leads to:";
            const pick = document.createElement("select");
            pick.add(new Option("?", ""));
            for (const place of places) pick.add(new Option(placeName(place), place));
            for (const out of outs) pick.add(new Option("Out at the " + out.name + " door", "@" + out.id));
            pick.value = destination(door) || "";
            pick.title = door.id in doorState.links ? "Linked by hand" : destination(door) ? "Found" : "Not found yet";
            pick.addEventListener("change", () => {
                if (pick.value) doorState.links[door.id] = pick.value; else delete doorState.links[door.id];
                entryCache = null;
                saveNotes();
                pick.blur();
                render();
            });
            li.append(label, pick);
            doorList.appendChild(li);
        }
        for (const line of roomLines(selected)) {  // the lines here: hide or show, or delete
            const li = document.createElement("li");
            li.className = "line";
            const label = document.createElement("span");
            label.textContent = line.label;
            const hidden = doorState.hidden.includes(line.key);
            const toggle = document.createElement("button");
            toggle.textContent = hidden ? "Show" : "Hide";
            toggle.addEventListener("click", () => {
                doorState.hidden = hidden ? doorState.hidden.filter((k) => k !== line.key) : doorState.hidden.concat([line.key]);
                toggle.blur(); saveNotes(); render();
            });
            const remove = document.createElement("button");
            remove.textContent = "Delete";
            remove.addEventListener("click", () => { doorState.deleted.push(line.key); remove.blur(); saveNotes(); render(); });
            const buttons = document.createElement("span");
            buttons.append(toggle, remove);
            li.append(label, buttons);
            doorList.appendChild(li);
        }
    }
    ID("lineControls").hidden = !seed.entrances;
    ID("showLines").checked = doorState.lines;
    ID("restoreLines").hidden = !doorState.deleted.length && !doorState.hidden.length;
    const hidden = seed.checks.filter((c) => c.inside && checkCell(c) === null && !checkDone(c)).length;
    ID("unknownDoors").hidden = !seed.entrances;
    ID("unknownDoors").textContent = hidden + " checks behind doors not found yet";
    const list = ID("roomChecks");
    list.textContent = "";
    for (const check of checks) {
        const li = document.createElement("li");
        li.textContent = check.name;
        li.className = checkDone(check) ? "done" : "";
        list.appendChild(li);
    }
    if (document.activeElement !== ID("note")) ID("note").value = notes[selected] || "";
    renderMap();
}
ID("note").addEventListener("input", () => {
    const text = ID("note").value;
    if (text.trim()) notes[selected] = text; else delete notes[selected];
    saveNotes();
    renderMap();
});
ID("note").addEventListener("blur", () => { ID("note").value = notes[selected] || ""; });
ID("showLines").addEventListener("change", () => { doorState.lines = ID("showLines").checked; saveNotes(); renderLinks(); });
ID("restoreLines").addEventListener("click", () => { doorState.deleted = []; doorState.hidden = []; saveNotes(); render(); });
document.addEventListener("keydown", (event) => {
    if (!seed || view === "obs") return;
    const typing = document.activeElement === ID("note");
    const moves = {ArrowLeft: -1, ArrowRight: 1, ArrowUp: -16, ArrowDown: 16};
    if (event.key in moves && (!typing || event.ctrlKey || event.altKey)) {
        event.preventDefault();
        const x = selected % 16, y = selected >> 4, move = moves[event.key];
        select(move === -1 ? y * 16 + (x + 15) % 16 : move === 1 ? y * 16 + (x + 1) % 16 : (selected + move + 256) % 256);
        if (typing) ID("note").value = notes[selected] || "";
    } else if (event.key === "Enter" && !typing) {
        event.preventDefault();
        ID("note").focus();
    } else if (event.key === "Escape" && typing) {
        ID("note").blur();
    }
});
window.addEventListener("storage", (event) => {  // notes typed in another window
    if (seed && (event.key === "lozr-tracker-notes-" + seed.header || event.key === "lozr-tracker-doors-" + seed.header)) {
        loadNotes(); entryCache = null; renderRoom(); renderLinks();
    }
});

// Go Mode: the Wind Fish can be reached with what is held now (bingo: enough lines)
function goMode() {
    if (!seed.logic) return false;
    const options = seed.options, kind = seed.goal.kind;
    const lines = () => bingoState().lines;
    if (kind.startsWith("bingo")) return lines() >= BINGO_ROWS[kind];
    const reach = logicReach(seed.logic, logicItems(memory, options), options)[seed.logic.windfish] === 1;
    if (kind === "mix" && options.mix_bingo) {
        const bingo = lines() >= BINGO_ROWS[options.mix_bingo];
        return options.mix_need === "any" ? reach || bingo : reach && bingo;
    }
    return reach;
}

function render() {
    if (!seed) return;
    for (const update of views) update();
    const go = goMode();
    ID("goalText").innerHTML = go ? '<span class="go">GO MODE</span> ' + goalText() : goalText();
    ID("obs").classList.toggle("go", go);
    ID("goPill").hidden = !go;
    const done = seed.checks.filter(checkDone).length;
    ID("checksText").textContent = `${done}/${seed.checks.length} checks`;
    if (seed.bingo) {
        const state = bingoState();
        Array.from(ID("bingo").children).forEach((div, n) => {
            div.classList.toggle("done", state.squares[n].done);
            div.classList.toggle("unknown", state.squares[n].unknown && !state.squares[n].done);
        });
    }
    if (seed.entrances) {
        entryCache = null;
        if (live && readWarpLog()) saveNotes();
        entryCache = null;
        noteFound();
    }
    renderRoom();
    renderLinks();
    ID("main").classList.toggle("manual", !live);
}

// Live: RetroArch through LoZR.exe
function setLive(text, kind) {
    ID("liveText").textContent = text;
    ID("live").className = "pill " + (kind || "");
}
async function poll() {
    let reply = null;
    try {
        const response = await fetch("api/memory", {method: "POST", body: JSON.stringify({reads: READS})});
        if (response.ok) reply = await response.json();
    } catch (e) {}
    server = !!reply;
    const wasLive = live;
    if (!reply) {
        live = false;
        setLive("Not connected: click the items", "");
    } else if (!reply.status) {
        live = false;
        setLive("RetroArch: no game", "warn");
    } else if (reply.data.some((d) => d === null)) {
        live = false;
        setLive("RetroArch: can't read memory", "warn");
    } else {
        const fresh = new Memory();
        READS.forEach(([address], index) => {
            const hex = reply.data[index];
            for (let n = 0; n < hex.length / 2; n++) fresh.set(address + n, parseInt(hex.substr(n * 2, 2), 16));
        });
        const header = reply.data[READS.length - 1];
        if (!seed || seed.header !== header) {
            const known = await storedSeed(header);
            if (known) { live = true; memory = fresh; useSeed(known); }
            else { live = false; setLive("RetroArch runs another seed: load its ROM", "warn"); }
        } else {
            live = true;
            memory = fresh;
        }
        if (live) setLive("Live" + (reply.status.state === "PAUSED" ? " (paused)" : ""), "live");
    }
    if (wasLive && !live && seed && !savedState().memory) {  // back to clicking, from where the game was
        memory.fillReads();
        saveState();
    }
    render();
    setTimeout(poll, POLL_MS);
}

// Loading a ROM
function loadRom(file) {
    ID("loading").textContent = "Reading the seed (the first time takes a few seconds)...";
    if (seed) setLive("Reading the seed...", "warn");
    file.arrayBuffer().then((buffer) => {
        if (!worker) worker = new Worker("js/trackerWorker.js");
        worker.onmessage = (event) => {
            if (!event.data.success) {
                ID("loading").textContent = "That ROM is not a LoZR seed.";
                ID("empty").hidden = false;
                console.log(event.data.message);
                return;
            }
            ID("loading").textContent = "";
            if (event.data.seed) {
                const data = JSON.parse(event.data.seed);
                if (seed && seed.header === data.header && seed.map) data.map = seed.map;  // drawn already
                useSeed(data);
                storeSeed(data);
            } else if (event.data.map && seed && seed.header === event.data.header) {
                seed.map = event.data.map;
                showMap();
                storeSeed(seed);
            }
        };
        worker.postMessage({rom: new Uint8Array(buffer)});
    });
}
ID("romInput").addEventListener("change", (event) => { if (event.target.files[0]) loadRom(event.target.files[0]); event.target.value = ""; });
document.addEventListener("dragover", (event) => { event.preventDefault(); document.body.classList.add("dragging"); });
document.addEventListener("dragleave", () => document.body.classList.remove("dragging"));
document.addEventListener("drop", (event) => {
    event.preventDefault();
    document.body.classList.remove("dragging");
    if (event.dataTransfer.files[0]) loadRom(event.dataTransfer.files[0]);
});

// Tips
document.addEventListener("mousemove", (event) => {
    const target = event.target.closest("[data-tip]");
    const tip = ID("tip");
    const text = target && (target.tipText ? target.tipText() : target.dataset.tip);
    if (!text) { tip.hidden = true; return; }
    tip.textContent = text;
    tip.hidden = false;
    tip.style.left = Math.min(event.clientX + 14, window.innerWidth - tip.offsetWidth - 8) + "px";
    tip.style.top = Math.min(event.clientY + 16, window.innerHeight - tip.offsetHeight - 8) + "px";
});

// Start with the last seed
(async () => {
    const header = lastHeader();
    if (header) { const data = await storedSeed(header); if (data && !seed) useSeed(data); }
    poll();
})();
