# Enemy sanity (setting enemysanity): the enemies world_setup.enemies picked (worldSetup.py pickEnemies), each a check
# in the logic: reached where the enemy is (as the pots, bushes and rocks: logic/pots.py) and killed (its enemy
# requirement; a miniboss's, for a miniboss).
from .requirements import AND, SWORD, POWER_BRACELET, FLIPPERS
from .location import Location
from .pots import dungeonRooms, dungeonClear, SPLIT_ROOMS
from locations.enemy import EnemyDrop
from locations.enemyList import ENEMY_TYPES


def minibossName(room, entity):
    import patches.enemies
    if room in patches.enemies.MINIBOSS_ROOMS.values():
        for name, entities in patches.enemies.MINIBOSS_ENTITIES.items():
            if entities[0][2] == entity and not name.startswith("NIGHTMARE"):
                return name
    return None


# Rooms whose enemies do not stand on the floor of the room's check (SPLIT_ROOMS too): the safe rule
SPLIT_ENEMIES = {0x138, 0x147, 0x14C, 0x150, 0x160, 0x168, 0x16A, 0x16E, 0x175, 0x179, 0x17B, 0x18F, 0x1A0, 0x1B0, 0x1B1, 0x1CF,
                 0x1D1, 0x201, 0x204}


def killRequirement(r, room, entity, x=0):
    name = minibossName(room, entity)
    if name is not None:
        return r.miniboss_requirements[name]
    if entity == 0xBB and x & 1:  # under a rock, not a bush (07:4030): only the bracelet takes it away
        return r.enemy_requirements["ROCK_CRAWLER"]
    return r.enemy_requirements[ENEMY_TYPES[entity]]


def addDungeonEnemies(dungeon_obj, dungeon, enemies, r):
    # r: the dungeon's requirements (with its enemy swaps: patches/enemizer.py dungeonRequirements)
    enemies = [e for e in enemies if e[5] == dungeon]
    if not enemies:
        return
    locs, by_room = dungeonRooms(dungeon_obj, dungeon)
    for room, order, x, y, index, d, entity in enemies:
        kill = killRequirement(r, room, entity, x)
        apart = room in SPLIT_ROOMS or room in SPLIT_ENEMIES or minibossName(room, entity) is not None
        source = by_room.get(room) if not apart else None
        if source is not None:
            req = kill
        else:
            source, req = dungeon_obj.entrance, AND(kill, dungeonClear(dungeon_obj, dungeon, locs))
        source.connect(Location(dungeon=dungeon).add(EnemyDrop(room, order, x, y, index, d, entity)), req, back=False)


def addOverworldEnemies(world, r, enemies, options):
    # An enemy of the overworld, or of a cave or house: reached from the outside of the entrances
    # locations/overworldEnemies.py lists (the inside of those locations/enemyList.py CAVE_ENEMIES lists), with what
    # the way there takes (as the bushes and rocks: logic/pots.py addOverworldSpots), and killed
    from locations.overworldEnemies import overworldEnemies
    from locations.enemyList import CAVE_ENEMIES
    from entranceInfo import ENTRANCE_INFO
    import patches.enemies
    near_of = {(room, order): near for room, order, x, y, e, near in overworldEnemies(options.lostwoods) + CAVE_ENEMIES}
    level_req = {0: None, 1: r.bush, 2: AND(r.bush, POWER_BRACELET), 3: FLIPPERS, 4: AND(r.bush, POWER_BRACELET, FLIPPERS)}
    # the minibosses of caves: the Moblin cave's (past its Moblins) and the Armos temple's, from the cave's inside
    mini_entrance = {patches.enemies.MINIBOSS_ROOMS["moblin_cave"]: ("moblin_cave:inside", AND(r.enemy_requirements["MOBLIN_SWORD"], r.enemy_requirements["MOBLIN"])),
                     patches.enemies.MINIBOSS_ROOMS["armos_temple"]: ("armos_temple:inside", None)}
    for room, order, x, y, index, dungeon, entity in enemies:
        if dungeon is not None:
            continue
        kill = killRequirement(r, room, entity, x)
        if room in mini_entrance and minibossName(room, entity) is not None:
            entrance, way = mini_entrance[room]
            area_room = ENTRANCE_INFO[entrance.split(":")[0]].room
            spot = Location().add(EnemyDrop(room, order, x, y, index, None, entity, area_room))
            world.entrances[entrance].location.connect(spot, kill if way is None else AND(way, kill), back=False)
            continue
        near = near_of[(room, order)]
        area_room = ENTRANCE_INFO[near[0][0].split(":")[0]].room if room >= 0x100 else None
        spot = Location().add(EnemyDrop(room, order, x, y, index, None, entity, area_room))
        for entrance, level in near:
            way = level_req[level]
            if room >= 0x100 and level in (1, 2):
                way = SWORD if level == 1 else AND(SWORD, POWER_BRACELET)
            req = kill if way is None else AND(kill, way)
            world.entrances[entrance].location.connect(spot, req, back=False)

