# Pot sanity (settings potsanity): the pots world_setup.pots picked (worldSetup.py), each a check in the logic.
# A pot in a room with another check is reached with that check (and the Power Bracelet, to lift it); a pot in a
# room with none, once every check of its dungeon can be reached (safe: never too soon).
from .requirements import AND, OR, POWER_BRACELET, FLIPPERS, SWORD, BOOMERANG, MAGIC_ROD, HOOKSHOT, PEGASUS_BOOTS, FEATHER, ROOSTER, TRADING_ITEM_SCALE
from .location import Location
from locations.pot import Pot
from locations.keyLocation import KeyLocation


def dungeonLocations(entrance, dungeon):
    # (in the order they are found, not a set: a set's order is another one on each device, and so would the seed be)
    seen = {entrance: True}
    todo = [entrance]
    while todo:
        loc = todo.pop()
        for other, req in loc.connections:
            if other not in seen and other.dungeon == dungeon:
                seen[other] = True
                todo.append(other)
    return list(seen)


# Rooms whose pots are cut off from the room's check (switch blocks, pits, deep water or walls between): the safe rule
# (found by flooding every pot room's floor from its chest or owl statue)
SPLIT_ROOMS = {0x122, 0x139, 0x171, 0x176, 0x188, 0x18E, 0x199, 0x1BE, 0x1CE, 0x23A, 0x25F}


def dungeonRooms(dungeon_obj, dungeon):
    # The dungeon's Locations, and per room the Location of a check there
    locs = dungeonLocations(dungeon_obj.entrance, dungeon)
    by_room = {}
    for loc in sorted(locs, key=lambda l: repr(l.items)):
        for ii in loc.items:
            if ii.room is not None and not isinstance(ii, KeyLocation):
                by_room.setdefault(ii.room, loc)
    return locs, by_room


def dungeonClear(dungeon_obj, dungeon, locs):
    # The safe rule: every check of the dungeon can be reached (a mark at each; shared by pots and enemies)
    if getattr(dungeon_obj, "spot_clear", None) is None:
        names = []
        for n, loc in enumerate(sorted((l for l in locs if any(not isinstance(ii, KeyLocation) for ii in l.items)), key=lambda l: repr(l.items))):
            name = "D%d_POT_CLEAR%d" % (dungeon, n)
            loc.add(KeyLocation(name))
            names.append(name)
        dungeon_obj.spot_clear = AND(*names)
    return dungeon_obj.spot_clear


def addDungeonPots(dungeon_obj, dungeon, pots):
    pots = [p[:5] for p in pots if p[4] == dungeon and p[5] == "pot"]
    if not pots:
        return
    locs, by_room = dungeonRooms(dungeon_obj, dungeon)
    for room, x, y, index, d in pots:
        source = by_room.get(room) if room not in SPLIT_ROOMS else None
        if source is not None:
            req = POWER_BRACELET
        else:
            source, req = dungeon_obj.entrance, AND(POWER_BRACELET, dungeonClear(dungeon_obj, dungeon, locs))
        source.connect(Location(dungeon=dungeon).add(Pot(room, x, y, index, d, "pot")), req, back=False)


def addHouses(world, pots):
    # The inside of a house the logic has no place for (nothing in it but its pots), before the doors are connected
    from locations.indoorSpots import INDOOR_SPOTS
    from .location import Location
    rooms = {pot[0] for pot in pots if pot[4] is None}
    for room, x, y, kind, near in INDOOR_SPOTS:
        for entrance, way in near:
            if room in rooms and entrance.endswith(":inside") and world.entrances[entrance].location is None:
                world.updateIndoorLocation(entrance[:-7], Location("Inside " + entrance[:-7]))


def addOverworldSpots(world, r, pots, options):
    # A bush or rock of the overworld, or a pot, rock or bush of a cave or house: reached from the outside of the
    # entrances locations/overworldSpots.py lists (the inside of those locations/indoorSpots.py lists)
    # (found by flooding the overworld's tiles), with what the way there takes (level 1: bushes cut, 2: rocks lifted
    # too, 3: swimming, 4: all of them; 5: a bush across a gap, cut and its item fetched from afar, in hard logic; the
    # others: locations/moreSpots.py)
    # and what the spot takes (a bush cut, a rock lifted, a tree rammed: locations/overworldTrees.py)
    from locations.overworldSpots import overworldSpots
    from locations.indoorSpots import INDOOR_SPOTS
    from locations.overworldTrees import overworldTrees
    near_of = {(room, x, y): near for room, x, y, kind, near in overworldSpots(options.lostwoods) + INDOOR_SPOTS}
    trees = {(room, x, y): near for room, x, y, near in overworldTrees(options.lostwoods)}
    level_req = {0: None, 1: r.bush, 2: AND(r.bush, POWER_BRACELET), 3: FLIPPERS, 4: AND(r.bush, POWER_BRACELET, FLIPPERS),
                 # as the seashell there, the way to Mamu, to the mermaid statue and into it (logic/overworld.py)
                 "bridge": OR(FEATHER, ROOSTER), "holes": OR(AND(FEATHER, PEGASUS_BOOTS), ROOSTER), "rock": HOOKSHOT,
                 "statue": AND(TRADING_ITEM_SCALE, HOOKSHOT)}
    for room, x, y, index, dungeon, kind in pots:
        if dungeon is not None:
            continue
        spot = Location().add(Pot(room, x, y, index, None, kind))
        cut = r.bush if room < 0x100 else SWORD  # (indoor "bushes" are crystals: only the sword breaks them)
        take = {"bush": cut, "tree": PEGASUS_BOOTS}.get(kind, POWER_BRACELET)
        for entrance, level in (trees if kind == "tree" else near_of)[(room, x, y)]:
            if level == 5:
                # across a gap: the bush cut from there and its item fetched (hard logic)
                if options.logic in ("hard", "glitched", "hell"):
                    world.entrances[entrance].location.connect(spot, OR(BOOMERANG, AND(MAGIC_ROD, HOOKSHOT)), back=False)
                continue
            way = level_req[level]
            if room >= 0x100 and level in (1, 2):
                way = SWORD if level == 1 else AND(SWORD, POWER_BRACELET)
            req = take if way is None else AND(take, way)
            world.entrances[entrance].location.connect(spot, req, back=False)
