"""Shop prices (the Shop prices setting): the shop items the randomizer places get a random price, fixed per seed.

Prices are codes into the game's list of amounts (RUPEEVAL_ in lozr-oracles-disasm's constants/rupeeValues.s), so
a price is one of these amounts within the range. Shops with rupees: _shopItemPrices (one code per shop item subid);
the Subrosia Market trades for ore chunks: byte 3 of each 4-byte entry of interactionCode81@table_779e.

The logic follows (as in LADXR): each item's rupee requirement in oracles-randomizer-ng's rules moves by its price
change (the Member's Shop items share the rule of the first one).
"""
from . import rom as oracles_rom

RUPEE_AMOUNTS = [0, 1, 2, 5, 10, 20, 40, 30, 60, 70, 25, 50, 100, 200, 400, 150, 300, 500, 900, 80, 999]
PRICE_RANGES = {"cheap": (10, 100), "mid": (100, 300), "expensive": (300, 999), "random": (0, 999)}

# slot: (price table, shop item subid); the slots of oracles/hooks.py SHOP_SLOTS that are bought with money
PRICED_SLOTS = {
    "ages": {"shop, 150 rupees": ("rupees", 0x0d), "secret shop heart piece": ("rupees", 0x15)},
    "seasons": {"shop, 150 rupees": ("rupees", 0x0d), "member's shop 1": ("rupees", 0x00),
                "member's shop 2": ("rupees", 0x02), "member's shop 3": ("rupees", 0x05),
                "subrosia market, 2nd item": ("ore", 0x04), "subrosia market, 5th item": ("ore", 0x0d)},
}
# Slots whose rupee requirement is in another slot's rule
SHARED_RULE = {"member's shop 2": "member's shop 1", "member's shop 3": "member's shop 1"}


def _offset(game, table, subid, symbols):
    if table == "rupees":
        bank, address = symbols[game]["_shopItemPrices"]
        return oracles_rom.romOffset(game, bank, address) + subid
    bank, address = symbols[game]["interactionCode81@table_779e"]
    return oracles_rom.romOffset(game, bank, address) + subid * 4 + 3


def pickPrices(data, game, rnd, setting, slots, symbols):
    """{slot: (original amount, new amount, code)} for the priced slots among `slots` (the randomized ones)."""
    if not setting:
        return {}
    low, high = PRICE_RANGES[setting]
    codes = [code for code, amount in enumerate(RUPEE_AMOUNTS) if low <= amount <= high]
    prices = {}
    for slot, (table, subid) in sorted(PRICED_SLOTS[game].items()):
        if slot not in slots:
            continue
        original = RUPEE_AMOUNTS[data[_offset(game, table, subid, symbols)]]
        code = rnd.choice(codes)
        prices[slot] = (original, RUPEE_AMOUNTS[code], code)
    return prices


def setPrices(data, game, prices, symbols):
    for slot, (original, amount, code) in prices.items():
        table, subid = PRICED_SLOTS[game][slot]
        data[_offset(game, table, subid, symbols)] = code


def adjustLogic(graph, game, prices):
    """Moves the rupee requirement of each priced slot's rule by its price change."""
    changes = {}
    for slot, (original, amount, code) in prices.items():
        if PRICED_SLOTS[game][slot][0] != "rupees":
            continue  # (ore chunks: the logic only asks for a way to get them)
        rule = SHARED_RULE.get(slot, slot)
        changes[rule] = changes.get(rule, 0) + amount - original
    for rule, change in changes.items():
        counts = [node for name, node in graph.nodes.items()
                  if name.startswith(rule + " ") and node.kind == "count" and node.parents == ["fixed rupees"]]
        assert counts, "no rupee requirement in the rule of %s" % rule
        for node in counts:
            node.min_count = max(0, node.min_count + change)


def spoilerLines(game, prices):
    return ["%s: %d %s" % (slot, amount, "ore chunks" if PRICED_SLOTS[game][slot][0] == "ore" else "rupees")
            for slot, (original, amount, code) in sorted(prices.items())]
