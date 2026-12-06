"""Placing items in slots so that the game can be finished (an "assumed fill").

Items are placed one by one, the most restricted first: each one goes into a random empty slot that can be reached
while assuming that all the items still to place have been found. At the end the goal ("done") must be reachable
with the items where they are.
"""
from . import logic as oracles_logic

DUNGEON_ITEM_SUFFIXES = (" small key", " boss key", " compass", " dungeon map")


def dungeonOf(item):
    """'d3' for 'd3 small key', 'd6 present' for 'd6 present small key'; None for other items."""
    for suffix in DUNGEON_ITEM_SUFFIXES:
        if item.endswith(suffix):
            return item[:-len(suffix)]
    return None


# Dungeons whose slots are not named "dN ..."
DUNGEON_SLOT_PREFIXES = {"d0": ("d0 ", "maku path ")}  # Ages' d0 is the Maku Path


def allowed(item, slot):
    dungeon = dungeonOf(item)
    return dungeon is None or slot.startswith(DUNGEON_SLOT_PREFIXES.get(dungeon, (dungeon + " ",)))


class FillError(Exception):
    pass


def fill(game, rnd, fixed, open_slots, items, *, graph=None, nologic=False, hard=False):
    """fixed: {slot: item} that stay as they are; open_slots: slot names to fill; items: item names to place
    (one per open slot). Returns {slot: item} for the open slots. Raises FillError when it gets stuck."""
    assert len(open_slots) == len(items)
    g = graph or oracles_logic.worldGraph(game, hard=hard)
    for slot, item in fixed.items():
        g.attach(item, slot)

    # Items the logic asks for go first (dungeon items before the rest, they have the fewest places)
    used_in_logic = {p for node in g.nodes.values() for p in node.parents}
    order = list(items)
    rnd.shuffle(order)
    order.sort(key=lambda item: 0 if dungeonOf(item) else (1 if item in used_in_logic else 2))

    # Every item still to place counts as found (once per copy)
    for item in order:
        g.attach(item, "start")

    empty = list(open_slots)
    placed = {}
    for item in order:
        g.nodes[item].parents.remove("start")
        if not nologic and (item in used_in_logic or dungeonOf(item)):
            reached = g.reachable({"start"})
            candidates = [slot for slot in empty if slot in reached and allowed(item, slot)]
        else:
            candidates = [slot for slot in empty if allowed(item, slot)]  # junk: anywhere
        if not candidates:
            raise FillError("no place for %s" % item)
        slot = rnd.choice(candidates)
        empty.remove(slot)
        placed[slot] = item
        g.attach(item, slot)

    if not nologic and "done" not in g.reachable({"start"}):
        raise FillError("the game cannot be finished")
    return placed
