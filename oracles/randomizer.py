"""The Oracles randomizer (work in progress).

Now: the chests. In each game the items of the chests are placed again with the logic (oracles/logic.py,
oracles/fill.py), so the game can always be finished. Dungeon items stay in their dungeon. Every other item slot
keeps its original item for now, and items stay in their own game.
"""
import random

from . import chests as oracles_chests
from . import fill as oracles_fill
from . import slots as oracles_slots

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


def placeChests(data, game, rnd, symbols=None):
    """Places the chest items of one game with the logic. Returns {slot name: item name}."""
    slots = oracles_slots.loadSlots(game)
    checks = chestChecks(oracles_chests.readChests(data, symbols))
    chest_of = chestSlots(game, checks, slots)
    # The bytes of each item, as they were in its original chest
    item_bytes = {slots[name]["treasure"]: chest.contents for name, chest in chest_of.items()}
    fixed = {name: info["treasure"] for name, info in slots.items() if name not in chest_of and not info.get("dummy")}
    open_slots = sorted(chest_of)
    items = [slots[name]["treasure"] for name in open_slots]
    for attempt in range(MAX_TRIES):
        try:
            placed = oracles_fill.fill(game, rnd, fixed, open_slots, items)
            break
        except oracles_fill.FillError:
            continue
    else:
        raise oracles_fill.FillError("could not place the %s chests" % game)
    for name, item in placed.items():
        oracles_chests.setContents(data, chest_of[name], *item_bytes[item])
    return placed


def generate(base, seed, symbols=None):
    """A randomized ROM from the base game. Returns (rom, {game: {slot: item}})."""
    rnd = random.Random(seed)
    data = bytearray(base)
    spoiler = {}
    for game in oracles_chests.GAMES:
        spoiler[game] = placeChests(data, game, rnd, symbols)
    return bytes(data), spoiler
