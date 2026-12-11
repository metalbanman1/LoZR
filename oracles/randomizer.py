"""The Oracles randomizer (work in progress).

In each game the items of the slots that the settings randomize (chests, script gifts: see oracles/hooks.py) are
placed again with the logic (oracles/logic.py, oracles/fill.py), so the game can always be finished. Dungeon items
stay in their dungeon. The other slots keep their original item for now, and items stay in their own game.
"""
import random

from . import chests as oracles_chests
from . import fill as oracles_fill
from . import hooks as oracles_hooks
from . import logic as oracles_logic
from . import names as oracles_names
from . import rom as oracles_rom
from . import shopprices as oracles_shopprices
from . import slots as oracles_slots
from .settings import OraclesSettings

MAX_TRIES = 100


def chestChecks(all_chests):
    """The chests that are checks: the game reads only the first chest entry of each room."""
    seen, checks = set(), []
    for chest in all_chests:
        key = (chest.game, chest.group, chest.room)
        if key in seen:
            continue
        seen.add(key)
        checks.append(chest)
    return checks


def chestSlots(game, checks, slots):
    """{slot name: chest} for the chests of a game that are item slots of the logic (matched by room; when a room
    has more than one slot, by the item: the slot's original item must be the chest's)."""
    by_room = {}
    for name, info in slots.items():
        if "room" in info:
            by_room.setdefault(info["room"], []).append(name)
    result, used = {}, set()
    for chest in checks:
        if chest.game != game or chest.roomId not in by_room or chest.offset in used:
            continue
        names = [n for n in by_room[chest.roomId] if n not in result]
        if len(names) > 1:
            # the slot whose original item is this chest's: rupees by amount, other items by being in a chest
            names = [n for n in names if slots[n]["treasure"].startswith("rupees") == (chest.treasure == 0x28)] or names
        if names:
            result[names[0]] = chest
            used.add(chest.offset)
    return result


class Place:
    """A slot the randomizer fills, and how to write an item there."""
    def __init__(self, name, original, write):
        self.name, self.original, self.write = name, original, write


def inDungeon(slot):
    """Whether an item slot is in a dungeon (Ages' d0 is the Maku Path)."""
    return slot[:1] == "d" and slot[1:2].isdigit() or slot.startswith("maku path ")


def placesOf(data, game, settings, slots, symbols):
    """{slot name: Place} for the slots of a game that the settings randomize. original: the (treasure, subid) of
    the item that is there in the original game."""
    places = {}
    checks = chestChecks(oracles_chests.readChests(data, symbols))
    for name, chest in chestSlots(game, checks, slots).items():
        # The pieces of heart in chests follow the Heart containers setting; the chests outside dungeons the Chests
        # setting. Dungeon chests are always random: ng's key logic needs the dungeon's items to move (with a
        # dungeon's main item where it is, its keys have no valid places), and dungeon items follow the Dungeon
        # items settings.
        treasure = slots[name]["treasure"]
        if oracles_fill.dungeonOf(treasure) or inDungeon(name):
            randomized = True
        elif treasure == "piece of heart":
            randomized = settings.heartpieces
        else:
            randomized = settings.chests
        if randomized:
            places[name] = Place(name, chest.contents,
                                 lambda data, item, chest=chest: oracles_chests.setContents(data, chest, *item))
    # A slot can have more than one entry (the same gift in more than one room): the item goes in each
    entries = {}
    for index, (name, room, treasure, subid, setting) in enumerate(oracles_hooks.SCRIPT_SLOTS[game]):
        if setting and not getattr(settings, setting):
            continue
        entries.setdefault(name, []).append((index, subid))
    for name, indices in entries.items():
        index, subid = indices[0]
        offset = oracles_hooks.scriptSlotOffset(game, index, symbols)
        original = oracles_hooks.SHOP_ORIGINALS.get((game, name), (data[offset + 2], subid))

        def write(data, item, game=game, indices=indices):
            for index, subid in indices:
                oracles_hooks.setScriptSlot(data, game, index, item[0], item[1], symbols)
        places[name] = Place(name, original, write)
    return places


COMPANIONS = ["ricky", "dimitri", "moosh"]
COMPANION_IDS = {"ricky": 0x0b, "dimitri": 0x0c, "moosh": 0x0d}  # SPECIALOBJECTID_X
FLUTE_SLOT = "shop, 150 rupees"  # the Strange Flute: here the flute of the seed's companion


def setCompanion(data, game, companion, slots, places, symbols):
    """The seed's animal companion: Link starts with it (lozr-oracles-disasm: lozrStartCompanion; the natzu or
    nuun region is laid out for it), and the flute the shop sells is its flute (TREASURE_FLUTE, subid 0-2; picking
    up a flute makes its animal the companion), wherever the randomizer puts that flute."""
    bank, address = symbols[game]["lozrStartCompanion"]
    data[oracles_rom.romOffset(game, bank, address)] = COMPANION_IDS[companion]
    flute = (oracles_hooks.TREASURES["TREASURE_FLUTE"], COMPANIONS.index(companion))
    slots[FLUTE_SLOT] = dict(slots[FLUTE_SLOT], treasure="%s's flute" % companion)
    if FLUTE_SLOT in places:
        places[FLUTE_SLOT].original = flute
    else:
        # not randomized: the shop still sells the companion's flute
        index = [n for n, *_ in oracles_hooks.SCRIPT_SLOTS[game]].index(FLUTE_SLOT)
        oracles_hooks.setScriptSlot(data, game, index, flute[0], flute[1], symbols)


SEED_TYPES = ["ember", "scent", "pegasus", "gale", "mystery"]  # the seed type numbers of the games
# The seed trees (the logic's tree slots): the index of each in lozrSeedTreeTypes (lozr-oracles-disasm:
# enemyCode5a). Ages' South Lynna and Zora Village trees are also in the past (indexes $0c, $0e): kept the same.
SEED_TREES = {
    "seasons": {"horon village tree": [0], "woods of winter tree": [1], "north horon tree": [2],
                "spool swamp tree": [3], "sunken city tree": [4], "tarm ruins tree": [5]},
    "ages": {"symmetry city tree": [0x5], "south lynna tree": [0x6, 0xc], "crescent island tree": [0x7],
             "zora village tree": [0x8, 0xe], "rolling ridge west tree": [0x9], "ambi's palace tree": [0xa],
             "rolling ridge east tree": [0xb], "deku forest tree": [0xd]},
}


def shuffleSeedTrees(game, rnd, slots):
    """Seed trees setting: each tree grows a random kind of seed, each kind on at least one tree (in slots)."""
    trees = sorted(SEED_TREES[game])
    kinds = list(SEED_TYPES) + [rnd.choice(SEED_TYPES) for _ in range(len(trees) - len(SEED_TYPES))]
    rnd.shuffle(kinds)
    for tree, kind in zip(trees, kinds):
        slots[tree] = dict(slots[tree], treasure="%s tree seeds" % kind)


def writeSeedTrees(data, game, slots, symbols):
    """Writes the trees' kinds of seeds (lozr-oracles-disasm: lozrSeedTreeTypes)."""
    bank, address = symbols[game]["lozrSeedTreeTypes"]
    table = oracles_rom.romOffset(game, bank, address)
    for tree, indexes in SEED_TREES[game].items():
        kind = SEED_TYPES.index(slots[tree]["treasure"].split()[0])
        for index in indexes:
            data[table + (index * 3 if game == "seasons" else index)] = kind


def placeItems(data, game, rnd, settings, symbols=None, companion="ricky"):
    """Places the items of one game's randomized slots with the logic (and their shop prices).
    Returns ({slot name: item name}, {slot: (original price, price, code)})."""
    slots = oracles_slots.loadSlots(game)
    places = placesOf(data, game, settings, slots, symbols)
    setCompanion(data, game, companion, slots, places, symbols)
    # The bytes of each item, as they are where it is in the original game
    item_bytes = {slots[name]["treasure"]: place.original for name, place in places.items()}
    open_slots = sorted(places)
    items = [slots[name]["treasure"] for name in open_slots]
    prices = oracles_shopprices.pickPrices(data, game, rnd, settings.shopprices, places, symbols)
    first = []  # the items that got stuck go first in the next tries
    for attempt in range(MAX_TRIES):
        if settings.seedtrees == "shuffled":
            shuffleSeedTrees(game, rnd, slots)  # (again on each try: some layouts can't be finished)
        # (Ages' seed trees are "dummy" slots in ng's list, as they can't be set like item slots: they still give
        # their seeds to the logic)
        fixed = {name: info["treasure"] for name, info in slots.items()
                 if name not in places and (not info.get("dummy") or name in SEED_TREES[game])}
        graph = oracles_logic.worldGraph(game, companion=companion, hard=settings.logic == "hard")
        oracles_shopprices.adjustLogic(graph, game, prices)
        try:
            placed = oracles_fill.fill(game, rnd, fixed, open_slots, items, graph=graph,
                                       nologic=settings.logic == "nologic", first=first)
            break
        except oracles_fill.FillError as e:
            if e.item and e.item not in first:
                first.append(e.item)
            continue
    else:
        raise oracles_fill.FillError("could not place the %s items" % game)
    name_offsets = oracles_hooks.shopNameOffsets(data, game)
    for name, item in placed.items():
        places[name].write(data, item_bytes[item])
        if name in name_offsets:
            oracles_hooks.setShopName(data, name_offsets[name], oracles_names.displayName(item))
    oracles_shopprices.setPrices(data, game, prices, symbols)
    writeSeedTrees(data, game, slots, symbols)
    return placed, prices


def generate(base, seed, settings=None, symbols=None, prices=None, world=None):
    """A randomized ROM from the base game. Returns (rom, {game: {slot: item}}); prices, if a dict is given, gets
    the shop prices: {game: {slot: (original price, price, code)}}; world, if a dict is given, gets how the world
    is set up: {game: {"companion": name}}."""
    settings = settings or OraclesSettings()
    rnd = random.Random(seed)
    data = bytearray(base)
    spoiler = {}
    for game in oracles_chests.GAMES:
        companion = settings.companion or rnd.choice(COMPANIONS)
        spoiler[game], game_prices = placeItems(data, game, rnd, settings, symbols, companion)
        if world is not None:
            world[game] = {"companion": companion}
        if prices is not None:
            prices[game] = game_prices
    return bytes(data), spoiler
