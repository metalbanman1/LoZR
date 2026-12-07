"""The Oracles randomizer (work in progress).

In each game the items of the slots that the settings randomize (chests, script gifts: see oracles/hooks.py) are
placed again with the logic (oracles/logic.py, oracles/fill.py), so the game can always be finished. Dungeon items
stay in their dungeon. The other slots keep their original item for now, and items stay in their own game.
"""
import random

from . import chests as oracles_chests
from . import fill as oracles_fill
from . import hooks as oracles_hooks
from . import names as oracles_names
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
    result = {}
    for chest in checks:
        if chest.game != game or chest.roomId not in by_room:
            continue
        names = [n for n in by_room[chest.roomId] if n not in result]
        if len(names) > 1:
            # the slot whose original item is this chest's: rupees by amount, other items by being in a chest
            names = [n for n in names if slots[n]["treasure"].startswith("rupees") == (chest.treasure == 0x28)] or names
        result[names[0]] = chest
    return result


class Place:
    """A slot the randomizer fills, and how to write an item there."""
    def __init__(self, name, original, write):
        self.name, self.original, self.write = name, original, write


def placesOf(data, game, settings, slots, symbols):
    """{slot name: Place} for the slots of a game that the settings randomize. original: the (treasure, subid) of
    the item that is there in the original game."""
    places = {}
    checks = chestChecks(oracles_chests.readChests(data, symbols))
    for name, chest in chestSlots(game, checks, slots).items():
        # the pieces of heart in chests follow the Heart containers setting, the rest the Chests setting
        if settings.heartpieces if slots[name]["treasure"] == "piece of heart" else settings.chests:
            places[name] = Place(name, chest.contents,
                                 lambda data, item, chest=chest: oracles_chests.setContents(data, chest, *item))
    for index, (name, room, treasure, subid, setting) in enumerate(oracles_hooks.SCRIPT_SLOTS[game]):
        if not getattr(settings, setting):
            continue
        offset = oracles_hooks.scriptSlotOffset(game, index, symbols)
        places[name] = Place(name, (data[offset + 2], subid),
                             lambda data, item, game=game, index=index: oracles_hooks.setScriptSlot(data, game, index, item[0], item[1], symbols))
    return places


def placeItems(data, game, rnd, settings, symbols=None):
    """Places the items of one game's randomized slots with the logic. Returns {slot name: item name}."""
    slots = oracles_slots.loadSlots(game)
    places = placesOf(data, game, settings, slots, symbols)
    # The bytes of each item, as they are where it is in the original game
    item_bytes = {slots[name]["treasure"]: place.original for name, place in places.items()}
    fixed = {name: info["treasure"] for name, info in slots.items() if name not in places and not info.get("dummy")}
    open_slots = sorted(places)
    items = [slots[name]["treasure"] for name in open_slots]
    for attempt in range(MAX_TRIES):
        try:
            placed = oracles_fill.fill(game, rnd, fixed, open_slots, items, nologic=settings.logic == "nologic",
                                       hard=settings.logic == "hard")
            break
        except oracles_fill.FillError:
            continue
    else:
        raise oracles_fill.FillError("could not place the %s items" % game)
    for name, item in placed.items():
        places[name].write(data, item_bytes[item])
        if name in oracles_hooks.SHOP_NAME_FIELDS[game]:
            oracles_hooks.setShopName(data, game, name, oracles_names.displayName(item))
    return placed


def generate(base, seed, settings=None, symbols=None):
    """A randomized ROM from the base game. Returns (rom, {game: {slot: item}})."""
    settings = settings or OraclesSettings()
    rnd = random.Random(seed)
    data = bytearray(base)
    spoiler = {}
    for game in oracles_chests.GAMES:
        spoiler[game] = placeItems(data, game, rnd, settings, symbols)
    return bytes(data), spoiler
