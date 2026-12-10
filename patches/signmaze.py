"""Random signpost maze south of Animal Village (the way to Mamu's cave).

The 14 signs in rooms $C4, $C5, $D4 and $D5 have to be read in order; each tells the direction of the next one,
the last one opens Mamu's cave. Reading a sign out of order sends you back to the start (room $B4).

Here the signs get new places along a random path: each sign's arrow points along its row or column, and the next
sign is the first sign on that line (with walkable ground between them), so following the arrows is never a guess.
The first sign is the first one you meet going down into the maze, the last one stays next to the cave. Each room
keeps its number of signs (the signs are moved, so the room data keeps its size), and the signs never cut off a
part of the area that was reachable before.

The order is in three tables of the maze signpost code (bank $18): the sign's tile position, its room and the
arrow text.
"""
from roomEditor import RoomEditor, Object

ROOMS = {0xC4: (0, 0), 0xC5: (10, 0), 0xD4: (0, 8), 0xD5: (10, 8)}  # room: offset in the 20x16 area
LAST_SIGN = (1, 10)  # room $D4, $21: next to Mamu's cave (RevealMamuCave opens it)
ENTRANCE_ROWS = 0  # the maze is entered from room $B4, at the top of room $C4
TEXT_DOWN, TEXT_UP, TEXT_RIGHT, TEXT_LEFT, TEXT_DONE = 0xA9, 0xAA, 0xAB, 0xAC, 0xAE  # texts $1A9-$1AE
DIRECTIONS = {(1, 0): TEXT_RIGHT, (-1, 0): TEXT_LEFT, (0, 1): TEXT_DOWN, (0, -1): TEXT_UP}
SIGN = 0xD4
FLOOR_PHYSICS = {0x00, 0x06}  # signs go on flat ground (not on stairs or in water)
NO_SIGN_TILES = {0x44}  # stairs
WALKABLE_PHYSICS = {0x00, 0x05, 0x06, 0x07, 0x08}

POSITION_TABLE = 0x2268  # bank $18 (18:6268)
ROOM_TABLE = 0x2276
TEXT_TABLE = 0x2284


def _roomOf(pos):
    x, y = pos
    for room, (ox, oy) in ROOMS.items():
        if ox <= x < ox + 10 and oy <= y < oy + 8:
            return room


def _local(pos):
    ox, oy = ROOMS[_roomOf(pos)]
    return pos[0] - ox, pos[1] - oy


class _Area:
    def __init__(self, rom):
        physics = rom.banks[8][0x0AD4:0x0AD4 + 0x100]
        self.tiles = {}
        self.entities = set()
        for room, (ox, oy) in ROOMS.items():
            re = RoomEditor(rom, room)
            tiles = re.getTileArray()
            for n in range(80):
                self.tiles[(ox + n % 10, oy + n // 10)] = tiles[n]
            for x, y, _ in re.entities:
                self.entities.add((ox + x, oy + y))
        self.walkable = {pos for pos, tile in self.tiles.items() if physics[tile] in WALKABLE_PHYSICS}
        self.flat = {pos for pos, tile in self.tiles.items() if physics[tile] in FLOOR_PHYSICS and tile not in NO_SIGN_TILES}
        self.old_signs = {pos for pos, tile in self.tiles.items() if tile == SIGN}
        # Without the signs, the ground under them is plain floor
        self.ground = self.walkable | self.old_signs
        self.entrance = [(x, 0) for x in range(10) if (x, 0) in self.walkable]

    def reachable(self, signs):
        todo = [pos for pos in self.entrance if pos not in signs]
        seen = set(todo)
        while todo:
            x, y = todo.pop()
            for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                p = (nx, ny)
                if p not in seen and p in self.ground and p not in signs:
                    seen.add(p)
                    todo.append(p)
        return seen

    def edges(self, reachable):
        return {(x, y) for x, y in reachable if x in (0, 19) or y in (0, 15)}


def _line(a, b):
    """Direction from a to b and the tiles between them, if they are in one row or column."""
    if a[0] == b[0]:
        step = (0, 1 if b[1] > a[1] else -1)
    elif a[1] == b[1]:
        step = (1 if b[0] > a[0] else -1, 0)
    else:
        return None, None
    between = []
    p = (a[0] + step[0], a[1] + step[1])
    while p != b:
        between.append(p)
        p = (p[0] + step[0], p[1] + step[1])
    return step, between


def _band(a, b, between):
    """The tiles between two signs and the tiles beside them: no other sign may be there, so the next sign is
    the first one you meet whichever side of the line you walk on."""
    band = set(between)
    for x, y in between + [a, b]:
        if a[0] == b[0]:
            band.update(((x - 1, y), (x + 1, y)))
        else:
            band.update(((x, y - 1), (x, y + 1)))
    return band - {a, b}


def randomPath(area, rnd):
    """14 sign places: every sign is the first one on the line its predecessor points along."""
    counts = {room: 0 for room in ROOMS}
    for pos in area.old_signs:
        counts[_roomOf(pos)] += 1
    counts[_roomOf(LAST_SIGN)] -= 1  # the last sign stays
    candidates = [pos for pos in area.ground
                  if (pos in area.flat or pos in area.old_signs) and pos != LAST_SIGN and pos not in area.entities
                  and 1 <= _local(pos)[0] <= 8 and 1 <= _local(pos)[1] <= 6
                  and (pos[0], pos[1] + 1) in area.ground]  # a sign is read from below
    original_edges = area.edges(area.reachable(area.old_signs))
    total = sum(counts.values())

    def valid_step(signs, a, b):
        step, between = _line(a, b)
        if step is None or len(between) < 2:
            return False
        return all(p in area.ground and p not in signs for p in between)

    # The sign before the last one: one the last sign can be reached from in a straight line
    before_last = {pos for pos in candidates if valid_step(set(), pos, LAST_SIGN)}
    # Where each place can point to (a straight line over walkable ground); the first sign from the entrance
    targets = {pos: [other for other in candidates if other != pos and valid_step(set(), pos, other)] for pos in candidates}
    first_signs = [pos for pos in candidates if _roomOf(pos) == 0xC4 and (pos[0], 0) in area.entrance
                   and all((pos[0], y) in area.ground for y in range(0, pos[1]))]

    first_set = set(first_signs)
    sources = {pos: [] for pos in candidates}  # where each place can be pointed at from
    for pos, others in targets.items():
        for other in others:
            sources[other].append(pos)
    sources[LAST_SIGN] = sorted(before_last)

    def entry_band(pos):
        between = [(pos[0], y) for y in range(0, pos[1])]
        return _band((pos[0], -1), pos, between)

    # Built backwards from the last sign: the place before it is the tight end, the first sign (any place in $C4
    # with a clear way down from the entrance) the loose one.
    for _ in range(300):
        path = [LAST_SIGN]  # reversed
        corridors = set()
        left = dict(counts)
        budget = [400]  # steps tried in this attempt, then start over

        def extend():
            budget[0] -= 1
            if budget[0] < 0:
                return False
            if len(path) == total + 1:
                if path[-1] not in first_set or any(p in path for p in entry_band(path[-1])):
                    return False
                signs = set(path)
                reach = area.reachable(signs)
                if not original_edges <= reach:
                    return False
                # every sign can be read: Link stands below it, facing up
                if not all((s[0], s[1] + 1) in reach for s in signs):
                    return False
                return True
            last_one = len(path) == total
            options = sources[path[-1]][:]
            rnd.shuffle(options)
            tries = 0
            for pos in options:
                room = _roomOf(pos)
                if pos in path or left[room] <= 0 or pos in corridors:
                    continue
                if last_one and pos not in first_set:
                    continue
                if not last_one and room == 0xC4 and left[room] == 1:
                    continue  # keep a sign of $C4 for the first one
                if not valid_step(path, pos, path[-1]):
                    continue
                _, between = _line(pos, path[-1])
                band = _band(pos, path[-1], between)
                if any(p in path for p in band):
                    continue
                tries += 1
                if tries > 6:
                    break
                path.append(pos)
                left[room] -= 1
                added = band - corridors
                corridors.update(added)
                if extend():
                    return True
                corridors.difference_update(added)
                left[room] += 1
                path.pop()
            return False

        if extend():
            return path[::-1]
    raise RuntimeError("no sign maze path found")


def randomizeSignMaze(rom, rnd):
    area = _Area(rom)
    path = randomPath(area, rnd)

    # Move the signs of each room to the new places in that room. The signs go to the end of the object list,
    # so the ground drawn by later objects does not cover them.
    for room in ROOMS:
        re = RoomEditor(rom, room)
        old = [(o.x, o.y) for o in re.objects if type(o) is Object and o.type_id == SIGN]
        new = [_local(pos) for pos in path if _roomOf(pos) == room]
        assert len(old) == len(new), (hex(room), old, new)
        re.objects = [o for o in re.objects if not (type(o) is Object and o.type_id == SIGN)]
        re.objects += [Object(x, y, SIGN) for x, y in new]
        if re.overlay is not None:
            tiles = re.getTileArray()
            for x, y in old + new:
                re.overlay[x + y * 10] = tiles[x + y * 10]
        re.store(rom)

    bank = rom.banks[0x18]
    for n, pos in enumerate(path):
        x, y = _local(pos)
        bank[POSITION_TABLE + n] = (y << 4) | x
        bank[ROOM_TABLE + n] = _roomOf(pos)
        if n + 1 < len(path):
            step, _ = _line(pos, path[n + 1])
            bank[TEXT_TABLE + n] = DIRECTIONS[step]
        else:
            bank[TEXT_TABLE + n] = TEXT_DONE
    return path
