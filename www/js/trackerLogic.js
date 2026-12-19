"use strict";
// Go Mode: can the Wind Fish be reached with what Link holds now? The seed's logic graph (trackerData.py
// logicGraph) explored as explorer.py does, from the start, with only the items held (and the events on the way).

function logicTest(req, inventory, buy) {
    if (req === 1) return true;
    if (req === 0) return false;
    if (typeof req === "string") return (inventory[req] || 0) > 0;
    switch (req[0]) {
        case "&": for (let n = 1; n < req.length; n++) if (!logicTest(req[n], inventory, buy)) return false; return true;
        case "|": for (let n = 1; n < req.length; n++) if (logicTest(req[n], inventory, buy)) return true; return false;
        case "#": return (inventory[req[1]] || 0) >= req[2];
        case "+": return req[1].reduce((sum, item) => sum + (inventory[item] || 0), 0) >= req[2];
        case "f": return (inventory[req[1]] || 0) + (inventory[req[1] + "_USED"] || 0) >= req[2];
        case "$": return buy(req[1], inventory);
    }
    return false;
}

// A purchase (logic/requirements.py BUY): the rupees held, or farming them (not with Casual logic)
function logicBuy(options) {
    const farming = options.logic !== "casual", wallets = !!options.wallets, start = options.wallets === "on" ? 1 : 0;
    const caps = [0, 99, 999, 9999], farmItems = ["SWORD", "BOMB", "BOW", "MAGIC_ROD", "BOOMERANG"];
    return (amount, inventory) => {
        if (wallets && caps[Math.min((inventory.WALLET || 0) + start, 3)] < amount) return false;
        const held = inventory.RUPEES || 0;
        if (held >= amount) return true;
        if (!farmItems.some((item) => inventory[item])) return false;
        return farming || held + Math.min(inventory.RUPOOR_LOSS || 0, 100) >= amount;
    };
}

// The locations reached (a Uint8Array) from the start with these items
function logicReach(graph, items, options) {
    const inventory = {...items}, buy = logicBuy(options), locations = graph.locations;
    const reached = new Uint8Array(locations.length);
    const visit = (n) => { reached[n] = 1; for (const event of locations[n].e || []) inventory[event] = (inventory[event] || 0) + 1; };
    visit(graph.start);
    for (let changed = true; changed;) {
        changed = false;
        for (let n = 0; n < locations.length; n++) {
            if (!reached[n]) continue;
            for (const [target, req] of locations[n].c) {
                if (!reached[target] && logicTest(req, inventory, buy)) { visit(target); changed = true; }
            }
        }
    }
    return reached;
}

// The items the game's memory shows, by their logic names (locations/items.py). Small keys count as all found:
// the game keeps the keys held, not the keys used.
function logicItems(m, options) {
    const items = {};
    const give = (name, count) => { if (count > 0) items[name] = count; };
    const bcd = (v) => (v >> 4) * 10 + (v & 15);
    const inventory = new Set();
    for (let a = 0xDB00; a < 0xDB10; a++) inventory.add(m.byte(a));
    const slots = {BOMB: 0x02, BOW: 0x05, HOOKSHOT: 0x06, MAGIC_ROD: 0x07, PEGASUS_BOOTS: 0x08, OCARINA: 0x09,
                   FEATHER: 0x0A, SHOVEL: 0x0B, MAGIC_POWDER: 0x0C, BOOMERANG: 0x0D, TOADSTOOL: 0x0E, ROOSTER: 0x0F,
                   HAMMER: 0x10};
    for (const [name, id] of Object.entries(slots)) give(name, inventory.has(id) ? 1 : 0);
    give("SWORD", m.byte(0xDB4E));
    give("SHIELD", m.byte(0xDB44));
    give("POWER_BRACELET", m.byte(0xDB43));
    give("FLIPPERS", m.byte(0xDB3E) ? 1 : 0);
    give("MEDICINE", m.byte(0xDB3F) ? 1 : 0);
    ["TAIL_KEY", "ANGLER_KEY", "FACE_KEY", "BIRD_KEY", "SLIME_KEY"].forEach((name, n) => give(name, m.byte(0xDB11 + n) ? 1 : 0));
    give("GOLD_LEAF", m.byte(0xDB42) === 0xFF ? 5 : m.byte(0xDB42));
    give("SEASHELL", bcd(m.byte(0xDB41)));
    give("SONG1", m.byte(0xDB49) & 4 ? 1 : 0);
    give("SONG2", m.byte(0xDB49) & 2 ? 1 : 0);
    give("SONG3", m.byte(0xDB49) & 1 ? 1 : 0);
    for (let n = 1; n <= 8; n++) give("INSTRUMENT" + n, m.byte(0xDB65 + n - 1) & 2 ? 1 : 0);
    const trade = ["YOSHI_DOLL", "RIBBON", "DOG_FOOD", "BANANAS", "STICK", "HONEYCOMB", "PINEAPPLE", "HIBISCUS", "LETTER",
                   "BROOM", "FISHING_HOOK", "NECKLACE", "SCALE", "MAGNIFYING_GLASS"];
    trade.forEach((name, n) => give("TRADING_ITEM_" + name, n < 8 ? m.byte(0xDB40) >> n & 1 : m.byte(0xDB7F) >> (n - 8) & 1));
    for (let n = 0; n <= 8; n++) {
        const base = n ? 0xDB16 + (n - 1) * 5 : 0xDDDA;
        give("MAP" + n, m.byte(base) ? 1 : 0);
        give("COMPASS" + n, m.byte(base + 1) ? 1 : 0);
        give("STONE_BEAK" + n, m.byte(base + 2) ? 1 : 0);
        give("NIGHTMARE_KEY" + n, m.byte(base + 3) ? 1 : 0);
        give("KEY" + n, 9);
        if (n) give("BOSS_SOUL" + n, m.byte(0xDAFF) >> (n - 1) & 1);
    }
    give("TRIFORCE_PIECE", bcd(m.byte(0xD9AE)));
    give("RUPEES", bcd(m.byte(0xDB5D)) * 100 + bcd(m.byte(0xDB5E)));
    give("WALLET", m.byte(0xDB59) - (options.wallets === "on" ? 1 : 0));
    give("BOWWOW", m.byte(0xDB56) === 1 ? 1 : 0);
    give("RED_TUNIC", m.byte(0xDB6D) & 1);
    give("BLUE_TUNIC", m.byte(0xDB6D) >> 1 & 1);
    give("SILVER_ARROWS", m.byte(0xDB6D) >> 2 & 1);
    return items;
}
