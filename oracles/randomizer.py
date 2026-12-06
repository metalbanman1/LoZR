"""The Oracles randomizer (work in progress).

Step 1: the chests. Within each game the items of the chests are shuffled, without logic yet. Dungeon items (small
keys, boss keys, maps, compasses) stay where they are: a small key counts for the dungeon it is picked up in.
"""
import random

from . import chests as oracles_chests

TREASURE_SMALL_KEY, TREASURE_BOSS_KEY, TREASURE_COMPASS, TREASURE_MAP = 0x30, 0x31, 0x32, 0x33
DUNGEON_ITEMS = {TREASURE_SMALL_KEY, TREASURE_BOSS_KEY, TREASURE_COMPASS, TREASURE_MAP}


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


def shuffleChests(data, rnd, symbols=None):
    """Shuffles the chest items of each game in data (a bytearray of the base ROM). Returns {chest: (treasure, subid)}."""
    checks = chestChecks(oracles_chests.readChests(data, symbols))
    placed = {}
    for game in oracles_chests.GAMES:
        movable = [c for c in checks if c.game == game and c.treasure not in DUNGEON_ITEMS]
        items = [c.contents for c in movable]
        rnd.shuffle(items)
        for chest, (treasure, subid) in zip(movable, items):
            oracles_chests.setContents(data, chest, treasure, subid)
            placed[chest] = (treasure, subid)
    return placed


def generate(base, seed, symbols=None):
    """A randomized ROM from the base game."""
    rnd = random.Random(seed)
    data = bytearray(base)
    placed = shuffleChests(data, rnd, symbols)
    return bytes(data), placed
