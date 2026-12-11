"""The item slots the game code was changed for (beyond chests), and where the randomizer writes their items.

Script gifts (lozrScriptSlots in lozr-oracles-disasm's code/scripting.s): items given by scripts (giveitem,
spawnitem), found by room and original treasure. Each entry: slot name (oracles/logic/<game>_slots.yaml), room
(group<<8 | room), original treasure constant and subid, and the setting that randomizes it (None: always, for the
dungeon items, which the Dungeon items settings place).

  python3 oracles/hooks.py <lozr-oracles-disasm>   writes data/<game>/lozrScriptSlots.s there
"""
import os
import sys

from . import rom as oracles_rom

# Pieces of heart that stand on the ground (Ages: interaction $dc07; Seasons: $6b0a), by room. Their slots are
# LoZR's own (oracles/lozr_slots.yaml): oracles-randomizer-ng does not randomize them.
HEART_PIECES = {
    "ages": [
        ("rolling ridge present heart piece", 0x00d), ("talus peaks present heart piece", 0x011),
        ("yoll graveyard heart piece", 0x08b), ("black tower past heart piece", 0x186),
        ("restoration wall cave heart piece", 0x3af), ("maku path heart piece", 0x406),
        ("deku forest cave heart piece", 0x5b1), ("rolling ridge present cave heart piece", 0x5c1),
    ],
    "seasons": [
        ("mt. cucco heart piece", 0x02d), ("woods of winter heart piece", 0x0af),
        ("spool swamp heart piece", 0x0b1), ("western coast heart piece", 0x0d1),
        ("horon village heart piece", 0x0d8), ("eastern suburbs cave heart piece", 0x5b2),
        ("temple remains cave heart piece", 0x5c7),
    ],
}

# Pieces of heart given to Link directly (lozrGiveHere / lozrGiveMaple / lozrGiveGasha in lozr-oracles-disasm's
# code/lozr/lozr.s): shops by room, the others by a "room" of group $fe (LOZR_GROUP_SPECIAL).
SPECIAL_GROUP = 0xFE00
GIVEN_HEART_PIECES = {
    "ages": [("maple heart piece", SPECIAL_GROUP | 0x00, 0x02), ("gasha heart piece", SPECIAL_GROUP | 0x01, 0x01)],
    "seasons": [("maple heart piece", SPECIAL_GROUP | 0x00, 0x02), ("gasha heart piece", SPECIAL_GROUP | 0x01, 0x01)],
}

# Shop items (lozrShopItemGraphics / lozrGiveHere): found by room and $80 | the shop item's subid (shop items
# $47 in both games, Subrosia Market $81), as a shop can sell the same item twice. Each: slot name, room, shop item
# subid, original treasure and subid (as a treasure object: the item's bytes elsewhere), setting.
SHOP_SLOTS = {
    "ages": [("shop, 150 rupees", 0x25e, 0x0d, "TREASURE_FLUTE", 0x01, "shops"),
             ("secret shop heart piece", 0x27e, 0x15, "TREASURE_HEART_PIECE", 0x01, "heartpieces")],
    "seasons": [("shop, 150 rupees", 0x3a6, 0x0d, "TREASURE_FLUTE", 0x02, "shops"),
                ("member's shop 1", 0x3b0, 0x00, "TREASURE_SEED_SATCHEL", 0x00, "shops"),
                ("member's shop 2", 0x3b0, 0x02, "TREASURE_GASHA_SEED", 0x01, "shops"),
                ("member's shop 3", 0x3b0, 0x05, "TREASURE_TREASURE_MAP", 0x00, "shops"),
                ("subrosia market, 1st item", 0x3a0, 0x00, "TREASURE_RIBBON", 0x00, "shops"),
                ("subrosia market, 2nd item", 0x3a0, 0x04, "TREASURE_HEART_PIECE", 0x01, "heartpieces"),
                ("subrosia market, 5th item", 0x3a0, 0x0d, "TREASURE_MEMBERS_CARD", 0x00, "shops")],
}
# The treasures the shop slots need (constants/treasure.s; the same in both games; build_base.py checks them)
TREASURES = {"TREASURE_FLUTE": 0x0e, "TREASURE_FOOLS_ORE": 0x1e, "TREASURE_SEED_SATCHEL": 0x19, "TREASURE_HEART_PIECE": 0x2b,
             "TREASURE_GASHA_SEED": 0x34, "TREASURE_MEMBERS_CARD": 0x53, "TREASURE_RIBBON": 0x6c,
             "TREASURE_TREASURE_MAP": 0x71}
SHOP_ORIGINALS = {(game, name): (TREASURES[treasure], subid)
                  for game, slots in SHOP_SLOTS.items() for name, room, shop_subid, treasure, subid, setting in slots}
# The Temple of Seasons gives the Rod of Seasons, which comes with the seasons in the randomizer (as in
# oracles-randomizer-ng): its item there is fool's ore
SHOP_ORIGINALS[("seasons", "temple of seasons")] = (TREASURES["TREASURE_FOOLS_ORE"], 0x00)

# Dungeon keys that are not in chests: dropped by enemies or puzzles (scripts' spawnitem, or lozrCreateTreasure in
# the puzzles' code). Always placed again, in their own dungeon (the Dungeon items settings).
KEY_DROPS = {
    "ages": [("d1 ghini drop", 0x41e, "TREASURE_SMALL_KEY", 0x01), ("d2 basement drop", 0x42e, "TREASURE_SMALL_KEY", 0x01),
             ("d2 moblin drop", 0x439, "TREASURE_SMALL_KEY", 0x01), ("d2 statue puzzle", 0x442, "TREASURE_SMALL_KEY", 0x01),
             ("d3 moldorm drop", 0x44b, "TREASURE_SMALL_KEY", 0x01), ("d3 armos drop", 0x45e, "TREASURE_SMALL_KEY", 0x01),
             ("d3 statue drop", 0x461, "TREASURE_SMALL_KEY", 0x01), ("d3 six-block drop", 0x464, "TREASURE_SMALL_KEY", 0x01),
             ("d4 color tile drop", 0x47b, "TREASURE_SMALL_KEY", 0x01), ("d7 flower room", 0x54b, "TREASURE_SMALL_KEY", 0x01),
             ("d7 diamond puzzle", 0x555, "TREASURE_SMALL_KEY", 0x01), ("d8 stalfos", 0x598, "TREASURE_SMALL_KEY", 0x00)],
    "seasons": [("d1 stalfos drop", 0x41b, "TREASURE_SMALL_KEY", 0x01), ("d2 rope drop", 0x434, "TREASURE_SMALL_KEY", 0x01),
                ("d4 pot puzzle", 0x47b, "TREASURE_SMALL_KEY", 0x01), ("d4 pool", 0x475, "TREASURE_SMALL_KEY", 0x01),
                ("d4 dive spot", 0x46c, "TREASURE_BOSS_KEY", 0x02), ("d5 armos chest", 0x491, "TREASURE_SMALL_KEY", 0x03),
                ("d5 basement", 0x68b, "TREASURE_BOSS_KEY", 0x00), ("d6 magnet ball drop", 0x4ab, "TREASURE_SMALL_KEY", 0x01),
                ("d7 zol button", 0x545, "TREASURE_SMALL_KEY", 0x01), ("d7 armos puzzle", 0x535, "TREASURE_SMALL_KEY", 0x01),
                ("d7 B2F drop", 0x53d, "TREASURE_SMALL_KEY", 0x01), ("d8 eye drop", 0x582, "TREASURE_SMALL_KEY", 0x01),
                ("d8 hardhat drop", 0x575, "TREASURE_SMALL_KEY", 0x01), ("d8 ghost armos drop", 0x57f, "TREASURE_SMALL_KEY", 0x01)],
}

# Items that lie on the ground or fall from somewhere (Seasons: interaction $6b's _misc1_spawnTreasureBC; Ages: the
# dungeon scripts' spawnitem), and the green joy ring, which is TREASURE_RING $11 in LoZR's base game (a treasure
# for it alone). The dungeon ones are always random (the Dungeon items settings).
STANDING = {
    "ages": [("maku path basement", 0x605, "TREASURE_RUPEES", 0x0c, None),
             ("d2 thwomp shelf", 0x627, "TREASURE_RUPEES", 0x0c, None),
             ("d2 thwomp tunnel", 0x628, "TREASURE_FEATHER", 0x00, None),
             ("cheval's test", 0x5bf, "TREASURE_FLIPPERS", 0x00, "standing"),
             ("cheval's invention", 0x5b6, "TREASURE_CHEVAL_ROPE", 0x00, "standing"),
             ("grave under tree", 0x5ed, "TREASURE_GRAVEYARD_KEY", 0x00, "standing")],
    "seasons": [("floodgate keeper's house", 0x3b5, "TREASURE_FLOODGATE_KEY", 0x00, "standing"),
                ("goron mountain, across pits", 0x01a, "TREASURE_DRAGON_KEY", 0x00, "standing"),
                ("samasa desert pit", 0x5d2, "TREASURE_PIRATES_BELL", 0x00, "standing"),
                ("spring banana tree", 0x00f, "TREASURE_SPRING_BANANA", 0x00, "standing"),
                ("mt. cucco, platform cave", 0x5bb, "TREASURE_RING", 0x11, "standing"),
                ("d1 basement", 0x609, "TREASURE_SEED_SATCHEL", 0x00, None)],
}

# Ages' minigame prizes and the goron trades (lozr-oracles-disasm: the goron dance and the target carts remember
# their prizes with GLOBALFLAG_LOZR_ flags; the lava juice trade does not wait for the mermaid key). The first goron
# dance can be danced in both eras: two entries, one slot.
MINIGAMES_AND_TRADES = {
    "ages": [("first goron dance", 0x2ed, "TREASURE_BROTHER_EMBLEM", 0x00, "minigames"),
             ("first goron dance", 0x2ef, "TREASURE_BROTHER_EMBLEM", 0x00, "minigames"),
             ("goron dance, with letter", 0x2ef, "TREASURE_OLD_MERMAID_KEY", 0x00, "minigames"),
             ("target carts 1", 0x5d8, "TREASURE_ROCK_BRISKET", 0x00, "minigames"),
             ("target carts 2", 0x5d8, "TREASURE_BOOMERANG", 0x02, "minigames"),
             ("big bang game", 0x33e, "TREASURE_MERMAID_KEY", 0x00, "minigames"),
             ("goron shooting gallery", 0x3e7, "TREASURE_LAVA_JUICE", 0x00, "minigames"),
             ("wild tokay game", 0x2de, "TREASURE_SCENT_SEEDLING", 0x00, "minigames"),
             ("trade rock brisket", 0x2fd, "TREASURE_GORON_VASE", 0x00, "trading"),
             ("trade goron vase", 0x2ff, "TREASURE_GORONADE", 0x00, "trading"),
             ("trade lava juice", 0x31f, "TREASURE_GORON_LETTER", 0x00, "trading")],
}

# The Maku Tree's rooms (one per stage; lozr-oracles-disasm keeps it at its first stage until its item is picked up)
# Fixed dig spots that LoZR adds (lozr-oracles-disasm: interactionCode6b's ore chunk and ring dig spots; the item
# comes out when the spot is dug): slot name, room, item name (for the logic and the spoiler), original treasure,
# subid. The ring spots give a random ring in the original game: here a fixed one stands for it, as in the
# Archipelago world for Seasons.
DIG_SPOTS = {
    "seasons": [
        ("subrosia temple dig spot", 0x13a, "ore chunks, 50", "TREASURE_ORE_CHUNKS", 0x00),
        ("subrosia northern volcanoes dig spot", 0x107, "ore chunks, 50", "TREASURE_ORE_CHUNKS", 0x00),
        ("subrosia hot bath dig spot", 0x106, "ore chunks, 50", "TREASURE_ORE_CHUNKS", 0x00),
        ("subrosia market portal dig spot", 0x157, "ore chunks, 50", "TREASURE_ORE_CHUNKS", 0x00),
        ("subrosia hard-working subrosian dig spot", 0x147, "ore chunks, 50", "TREASURE_ORE_CHUNKS", 0x00),
        ("subrosia d8 portal dig spot", 0x120, "ore chunks, 50", "TREASURE_ORE_CHUNKS", 0x00),
        ("subrosia western volcanoes dig spot", 0x142, "ore chunks, 50", "TREASURE_ORE_CHUNKS", 0x00),
        ("spool swamp dig spot", 0x082, "armor ring L-2", "TREASURE_RING", 0x0b),
        ("subrosian wilds dig spot", 0x140, "power ring L-1", "TREASURE_RING", 0x0e),
    ],
    "ages": [],
}

# The essences on their pedestals (lozr-oracles-disasm: interactionCode7f, lozr.lozrEssencePedestal): slot name,
# room, item name (for the logic and the spoiler), which essence. With the Essences setting, the essences are
# items like the others and the pedestals hold random items.
ESSENCES = {
    "seasons": [("d%d essence" % (n + 1), room, item, n) for n, (room, item) in enumerate([
        (0x413, "fertile soil"), (0x42c, "gift of time"), (0x440, "bright sun"), (0x460, "soothing rain"),
        (0x488, "nurturing warmth"), (0x398, "blowing wind"), (0x54f, "seed of life"), (0x55f, "changing seasons")])],
    "ages": [("d%d essence" % (n + 1), room, item, n) for n, (room, item) in enumerate([
        (0x411, "eternal spirit"), (0x438, "ancient wood"), (0x449, "echoing howl"), (0x469, "burning flame"),
        (0x4b8, "sacred soil"), (0x537, "lonely peak"), (0x561, "rolling sea"), (0x577, "falling star")])],
}

# Maple's special drops (lozr-oracles-disasm: lozr.lozrMapleSpecialDrop): once her heart piece is taken, the first
# item she drops in each encounter is the next of these that holds its item. Her ring drops are random rings of a
# tier in the original game: here a fixed one of that tier stands for each.
MAPLE_DROPS = [("maple gasha seed drop", SPECIAL_GROUP | 0x11, "gasha seed", "TREASURE_GASHA_SEED", 0x01),
               ("maple ring drop", SPECIAL_GROUP | 0x12, "heart ring L-2", "TREASURE_RING", 0x14),
               ("maple rare ring drop", SPECIAL_GROUP | 0x13, "maple's ring", "TREASURE_RING", 0x0f),
               ("maple potion drop", SPECIAL_GROUP | 0x14, "potion", "TREASURE_POTION", 0x00)]

# The gasha nuts (lozr-oracles-disasm: lozr.lozrGashaNut): the 1st to 16th nut harvested, in any spot, but the
# 2nd (the "gasha heart piece" slot). The prizes are random in the original game (the 1st a tier-3 ring): here a
# ring of its own stands for each.
GASHA_NUT_RINGS = {
    "seasons": ["blue holy ring", "power ring L-2", "power ring L-3", "armor ring L-1", "armor ring L-3", "red ring",
                "blue ring", "green ring", "expert's ring", "pegasus ring", "toss ring", "heart ring L-1",
                "swimmer's ring", "charge ring", "light ring L-1"],
    "ages": ["blue holy ring", "power ring L-3", "armor ring L-2", "armor ring L-3", "red ring", "green ring",
             "expert's ring", "blast ring", "rang ring L-1", "steadfast ring", "heart ring L-1", "swimmer's ring",
             "charge ring", "light ring L-2", "bomber's ring"],
}


def _ringId(name):
    import yaml
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "logic", "ring_list.yaml"), encoding="utf-8") as f:
        return yaml.safe_load(f).index(name)


GASHA_NUTS = {game: [("gasha nut %d" % n, SPECIAL_GROUP | (0x20 + n), ring, "TREASURE_RING", _ringId(ring))
                     for n, ring in zip([1] + list(range(3, 17)), rings)]
              for game, rings in GASHA_NUT_RINGS.items()}

# The slots LoZR adds that hold an item named here: name, room, item name (for the logic and the spoiler),
# original treasure, subid, setting
EXTRA_SLOTS = {
    game: [(name, room, item, treasure, subid, "dig") for name, room, item, treasure, subid in DIG_SPOTS[game]] +
          [(name, room, item, "TREASURE_ESSENCE", n, "essences") for name, room, item, n in ESSENCES[game]] +
          [(name, room, item, treasure, subid, "maple") for name, room, item, treasure, subid in MAPLE_DROPS] +
          [(name, room, item, treasure, subid, "gasha") for name, room, item, treasure, subid in GASHA_NUTS[game]]
    for game in ("ages", "seasons")
}

MAKU_TREE_ROOMS = {"seasons": [0x20b, 0x20c, 0x22b, 0x22c, 0x22d, 0x25b, 0x25c, 0x25d, 0x27b]}

_BOSSES = {
    "ages": [0x413, 0x62b, 0x44a, 0x46b, 0x4bf, 0x536, 0x562, 0x578],
    "seasons": [0x412, 0x429, 0x453, 0x45f, 0x48c, 0x4d5, 0x550, 0x564],
}

SCRIPT_SLOTS = {
    "ages": [("d%d boss" % (n + 1), room, "TREASURE_HEART_CONTAINER", 0x00, "heartpieces") for n, room in enumerate(_BOSSES["ages"])] + [
        (name, room, "TREASURE_HEART_PIECE", 0x00, "heartpieces") for name, room in HEART_PIECES["ages"]] + [
        (name, room, "TREASURE_HEART_PIECE", subid, "heartpieces") for name, room, subid in GIVEN_HEART_PIECES["ages"]] + [
        (name, room, 0x80 | shop_subid, subid, setting) for name, room, shop_subid, treasure, subid, setting in SHOP_SLOTS["ages"]] + [
        (name, room, treasure, subid, None) for name, room, treasure, subid in KEY_DROPS["ages"]] + [
        ("d1 basement", 0x610, "TREASURE_BRACELET", 0x00, "npcgifts"),
        ("nayru's house", 0x3ae, "TREASURE_TUNE_OF_ECHOES", 0x00, "npcgifts"),
        ("balloon guy's gift", 0x079, "TREASURE_ISLAND_CHART", 0x00, "npcgifts"),
        ("balloon guy's upgrade", 0x079, "TREASURE_SEED_SATCHEL", 0x04, "npcgifts"),
        ("defeat great moblin", 0x009, "TREASURE_BOMB_FLOWER", 0x00, "npcgifts"),
        ("goron elder", 0x5c3, "TREASURE_CROWN_KEY", 0x00, "npcgifts"),
        ("rescue nayru", 0x038, "TREASURE_TUNE_OF_AGES", 0x00, "npcgifts"),
        ("king zora", 0x5ab, "TREASURE_LIBRARY_KEY", 0x00, "npcgifts"),
        ("library present", 0x5c8, "TREASURE_BOOK_OF_SEALS", 0x00, "npcgifts"),
        ("zora's reward", 0x2a0, "TREASURE_ZORA_SCALE", 0x00, "npcgifts"),
        ("piratian captain", 0x5f8, "TREASURE_TOKAY_EYEBALL", 0x00, "npcgifts"),
        ("black tower worker", 0x4e1, "TREASURE_SHOVEL", 0x00, "npcgifts"),
        ("deku forest soldier", 0x181, "TREASURE_BOMBS", 0x02, "npcgifts"),
        ("symmetry city brother", 0x36e, "TREASURE_TUNI_NUT", 0x00, "npcgifts"),
        ("tokkey's composition", 0x38f, "TREASURE_TUNE_OF_CURRENTS", 0x00, "npcgifts"),
        ("library past", 0x5e4, "TREASURE_FAIRY_POWDER", 0x00, "npcgifts"),
        ("hidden tokay cave", 0x5e9, "TREASURE_SHIELD", 0x01, "npcgifts"),
        ("maku tree", 0x038, "TREASURE_SEED_SATCHEL", 0x02, "npcgifts"),
        ("south shore dirt", 0x098, "TREASURE_RICKY_GLOVES", 0x00, "dig"),
    ] + MINIGAMES_AND_TRADES["ages"] + STANDING["ages"] + [
        (name, room, treasure, subid, setting) for name, room, item, treasure, subid, setting in EXTRA_SLOTS["ages"]],
    "seasons": [("d%d boss" % (n + 1), room, "TREASURE_HEART_CONTAINER", 0x00, "heartpieces") for n, room in enumerate(_BOSSES["seasons"])] + [
        (name, room, "TREASURE_HEART_PIECE", 0x00, "heartpieces") for name, room in HEART_PIECES["seasons"]] + [
        (name, room, "TREASURE_HEART_PIECE", subid, "heartpieces") for name, room, subid in GIVEN_HEART_PIECES["seasons"]] + [
        (name, room, 0x80 | shop_subid, subid, setting) for name, room, shop_subid, treasure, subid, setting in SHOP_SLOTS["seasons"]] + [
        (name, room, treasure, subid, None) for name, room, treasure, subid in KEY_DROPS["seasons"]] + [
        ("diving spot outside D4", 0x7e5, "TREASURE_PYRAMID_JEWEL", 0x00, "npcgifts"),
        ("holly's house", 0x3a3, "TREASURE_SHOVEL", 0x00, "npcgifts"),
        ("blaino prize", 0x3b4, "TREASURE_S_RICKY_GLOVES", 0x00, "npcgifts"),
        ("master diver's reward", 0x5bd, "TREASURE_FLIPPERS", 0x00, "npcgifts"),
        ("old man in treehouse", 0x394, "TREASURE_ROUND_JEWEL", 0x00, "npcgifts"),
        ("tower of spring", 0x5f5, "TREASURE_ROD_OF_SEASONS", 0x02, "npcgifts"),
        ("tower of summer", 0x5f8, "TREASURE_ROD_OF_SEASONS", 0x03, "npcgifts"),
        ("tower of autumn", 0x5fb, "TREASURE_ROD_OF_SEASONS", 0x04, "npcgifts"),
        ("tower of winter", 0x5f2, "TREASURE_ROD_OF_SEASONS", 0x05, "npcgifts"),
        ("great furnace", 0x38e, "TREASURE_HARD_ORE", 0x00, "npcgifts"),
        ("lost woods", 0x0c9, "TREASURE_SWORD", 0x01, "npcgifts"),
        ("subrosian dance hall", 0x395, "TREASURE_BOOMERANG", 0x00, "npcgifts"),
        ("subrosian smithy", 0x397, "TREASURE_SHIELD", 0x01, "npcgifts"),
        ("subrosia seaside", 0x166, "TREASURE_STAR_ORE", 0x00, "dig"),
    ] + [
        ("temple of seasons", 0x3ac, "TREASURE_ROD_OF_SEASONS", 0x07, "npcgifts"),
    ] + [("maku tree", room, "TREASURE_GNARLED_KEY", 0x00, "npcgifts") for room in MAKU_TREE_ROOMS["seasons"]] + [
    ] + STANDING["seasons"] + [
        (name, room, treasure, subid, setting) for name, room, item, treasure, subid, setting in EXTRA_SLOTS["seasons"]],
}
SCRIPT_SLOT_SIZE = 6  # group, room, original treasure, new treasure, new subid, graphics of the new item


def treasureIds(disasm):
    """{TREASURE_X: id} from the disassembly's constants/treasure.s."""
    import re
    ids = {}
    with open(os.path.join(disasm, "constants", "treasure.s"), encoding="utf-8") as f:
        for line in f:
            m = re.match(r"\s*(TREASURE_\w+)\s+db\s*;\s*\$([0-9a-fA-F]+)", line)
            if m:
                ids[m.group(1)] = int(m.group(2), 16)
    return ids


def writeScriptSlotTables(disasm):
    for game, slots in SCRIPT_SLOTS.items():
        lines = ["; Generated by LoZR's oracles/hooks.py: the items given by scripts that the randomizer can change.",
                 "; group, room, original treasure, new treasure ($00: keep the original), new subid, graphics"]
        for name, room, treasure, subid, setting in slots:
            if isinstance(treasure, int):  # a shop item: $80 | its subid
                treasure = "$%02x" % treasure
            lines.append("\t.db $%02x $%02x %s $00 $00 $00 ; %s" % (room >> 8, room & 0xFF, treasure, name))
        path = os.path.join(disasm, "data", game, "lozrScriptSlots.s")
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")


def scriptSlotOffset(game, index, symbols):
    bank, address = symbols[game]["lozrScriptSlots"]
    return oracles_rom.romOffset(game, bank, address) + index * SCRIPT_SLOT_SIZE


def treasureGraphics(data, game, treasure, subid, symbols):
    """The graphics of a treasure object holding this item (subid of INTERACID_TREASURE), from treasureObjectData:
    4 bytes per treasure, or bit 7 set and a pointer to 4 bytes per subid."""
    bank, address = symbols[game]["treasureObjectData"]
    entry = oracles_rom.romOffset(game, bank, address) + treasure * 4
    if data[entry] & 0x80:
        pointer = data[entry + 1] | (data[entry + 2] << 8)
        entry = oracles_rom.romOffset(game, bank, pointer) + subid * 4
    return data[entry + 3]


# Shop texts that name the item for sale (lozr-oracles-disasm's text/<game>/text.yaml, "compress: False"): the
# name is these 16 bytes, found once in the game's half of the ROM.
SHOP_NAME_FIELDS = {
    "ages": {"secret shop heart piece": b"Piece of Heart  ", "shop, 150 rupees": b"Strange Flute   "},
    "seasons": {"subrosia market, 2nd item": b"Rare Peach Stone", "shop, 150 rupees": b"Strange Flute   ",
                "member's shop 1": b"Seed Satchel    ", "member's shop 2": b"Gasha Seed      ",
                "member's shop 3": b"Treasure Map    ", "subrosia market, 1st item": b"Ribbon          ",
                "subrosia market, 5th item": b"Member's Card   "},
}


def shopNameOffsets(data, game):
    """{slot: where its name field is}, found in the base game (before any name is written)."""
    start = oracles_rom.GAME_BANK_OFFSET[game] * 0x4000
    half = bytes(data[start:start + 0x100 * 0x4000])
    offsets = {}
    for slot, field in SHOP_NAME_FIELDS[game].items():
        offset = half.find(field)
        assert offset >= 0 and half.find(field, offset + 1) < 0, "the shop text of %s is not in the ROM once" % slot
        offsets[slot] = start + offset
    return offsets


def setShopName(data, offset, name):
    """Writes the name of the item a shop sells into the text that asks whether to buy it."""
    from .names import NAME_LENGTH
    data[offset:offset + NAME_LENGTH] = name.ljust(NAME_LENGTH).encode("ascii")


def setScriptSlot(data, game, index, treasure, subid, symbols):
    offset = scriptSlotOffset(game, index, symbols)
    data[offset + 3] = treasure
    data[offset + 4] = subid
    data[offset + 5] = treasureGraphics(data, game, treasure, subid, symbols)


if __name__ == "__main__":
    writeScriptSlotTables(sys.argv[1])
