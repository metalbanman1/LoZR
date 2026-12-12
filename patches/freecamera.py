"""Free camera (proof of concept): in a block of 3x3 overworld rooms around Mabe Village the view follows Link
and shows the neighbouring rooms, instead of one screen per room.

How it works:
- The tiles and CGB attributes of the whole block are worked out here from the ROM and stored in a free bank,
  as one big map (60x48 tiles).
- Every frame (bank $3E MainLoop) the camera moves towards Link. The camera is an offset from the room's
  origin, added to the BG scroll (wScrollXOffset, wScreenShakeVertical) and subtracted from every sprite
  in the OAM buffer, so the game itself still works one room at a time.
- When the view moves onto a new tile column or row, that column/row of the neighbouring rooms is copied into
  the BG map with the game's draw commands (the current room's own tiles are left alone: the game draws them).
"""
from assembler import ASM
import binascii

ROOM_W, ROOM_H = 20, 16  # in tiles
MAP_W, MAP_H = ROOM_W * 3, ROOM_H * 3  # the window: the 3x3 rooms around the current one

OVERWORLD_TILEMAP = (0x1A, 0x6B1D)  # OverworldObjectsTilemapCGB: 4 tiles per object (TL, TR, BL, BR)
ATTR_BANKS = (0x1A, 0x6476)  # OverworldBGAttributesBanks[room]
ATTR_POINTERS = (0x1A, 0x5E76)  # BGAttributesPointers_Overworld[room]: 4 attribute bytes per object


def _read(rom, bank, addr, size=1):
    return rom.banks[bank][addr - 0x4000:addr - 0x4000 + size]


def roomObjects(rom, room):
    """The 10x8 object ids the CGB game shows for an overworld room (its RoomGBCOverlay)."""
    if room < 0xCC:
        return rom.banks[0x26][room * 0x50:room * 0x50 + 0x50]
    return rom.banks[0x27][(room - 0xCC) * 0x50:(room - 0xCC) * 0x50 + 0x50]


def roomTiles(rom, room, objects=None):
    """(tiles, attributes) of a room, 20x16 each, row by row (objects: other display objects than its own)."""
    if objects is None:
        objects = roomObjects(rom, room)
    attr_bank = _read(rom, *ATTR_BANKS[:1], ATTR_BANKS[1] + room)[0]
    pointer = _read(rom, ATTR_POINTERS[0], ATTR_POINTERS[1] + room * 2, 2)
    attr_addr = pointer[0] | (pointer[1] << 8)
    tiles = bytearray(ROOM_W * ROOM_H)
    attrs = bytearray(ROOM_W * ROOM_H)
    for n, obj in enumerate(objects):
        x, y = (n % 10) * 2, (n // 10) * 2
        t = _read(rom, OVERWORLD_TILEMAP[0], OVERWORLD_TILEMAP[1] + obj * 4, 4)
        a = _read(rom, attr_bank, attr_addr + obj * 4, 4)
        for i, (dx, dy) in enumerate(((0, 0), (1, 0), (0, 1), (1, 1))):
            tiles[(y + dy) * ROOM_W + x + dx] = t[i]
            attrs[(y + dy) * ROOM_W + x + dx] = a[i]
    return tiles, attrs


def _cond(rom, addr, code):
    """The room loader's check at 00:addr is still code (bytes): another patch may have removed it."""
    return bytes(rom.banks[0][addr:addr + len(code)]) == bytes(code)


def roomVariant(rom, room):
    """The other layout the game loads for an overworld room once its status says so (LoadRoom): one of the
    alternate rooms (Eagle's Tower open...), or objects replaced (a bombed cave entrance, an opened gate, the monkey
    bridge, stairs under a cut bush, the pushed weather vane). None, or (status room, status mask, display
    objects, logic objects); mask 0: always (the check was patched out)."""
    from roomEditor import RoomEditor
    # 00:31C1: six checks of 16 bytes: cp room / jr nz / ld a, [wOverworldRoomStatus + room] / and $10 / ...
    for n, name in enumerate(("Alt0E", "Alt8C", "Alt79", "Alt06", "Alt1B", "Alt2B")):
        at = 0x31C1 + n * 16
        if rom.banks[0][at] == 0xFE and rom.banks[0][at + 4] == 0xFA and rom.banks[0][at + 6] == 0xD8 \
                and rom.banks[0][at + 1] == room:
            alt = RoomEditor(rom, name)
            alt.room = room
            return rom.banks[0][at + 5], OW_CHANGED, bytes(alt.overlay), bytes(alt.getTileArray())
    re = RoomEditor(rom, room)
    logic = list(re.getTileArray())
    rules = {}  # object -> (new object, mask)
    def rule(addr, code, mask, objects, new):
        if _cond(rom, addr, code):
            for o in objects:
                rules[o] = (new, mask)
        elif _cond(rom, addr, b"\x00" * len(code)):
            for o in objects:
                rules[o] = (new, 0)
    rule(0x3313, b"\xCB\x6B", 0x20, (0x5E,), 0xC6)  # weather vane pushed: base -> stairs
    rule(0x331B, b"\xCB\x6B", 0x20, (0x91,), 0x5E)  # top -> base
    rule(0x3328, b"\xCB\x6B", 0x20, (0xDC,), 0x91)  # above -> top
    rule(0x333D, b"\xCB\x63", OW_CHANGED, (0xD8, 0xD9, 0xDA), 0xDB)  # monkey bridge built
    rule(0x334A, b"\xCB\x63", OW_CHANGED, (0xC2,), 0xE3)  # gate opened
    rule(0x3358, b"\xCB\x53", 0x04, (0xBA,), 0xE1)  # cave entrance bombed
    if room in (rom.banks[0][0x336D], rom.banks[0][0x3371], rom.banks[0][0x3375], rom.banks[0][0x3379]):
        rule(0x3366, b"\xCB\x63", OW_CHANGED, (0xD3,), 0xC6)  # stairs under the cut bush
    masks = set(rules[o][1] for o in logic if o in rules)
    if not masks:
        return None
    assert len(masks) == 1, "room %02X: objects that change with different status bits" % room
    display = bytearray(re.overlay)
    for n, o in enumerate(logic):
        if o in rules:
            logic[n] = display[n] = rules[o][0]
    return room, masks.pop(), bytes(display), bytes(logic)


OW_CHANGED = 0x10  # OW_ROOM_STATUS_CHANGED


# Indoors: caves (and Kanalet Castle) whose rooms are joined by walking off the edge, like the overworld
INDOOR_MAPS = (0x0A, 0x11, 0x14, 0x1F)  # cave tilesets A, B, Kanalet Castle, the water caves (WORLD 1-4)
INDOOR_TILEMAP = (0x08, 0x43B0)  # IndoorObjectsTilemapCGB: 4 tiles per object
INDOOR_ATTR_POINTERS = (0x1A, 0x5E76 + 0x400)  # BGAttributesPointers_IndoorsB, by map * 2 (bank $24)
INDOOR_ATTR_BANK = 0x24
INDOOR_ATTR_SPECIAL = {(0x0A, 0xFD), (0x11, 0xC0), (0x11, 0xC1), (0x1F, 0xEB), (0x1F, 0xEC)}  # other tables
INDOOR_TILESETS = (0x20, 0x6EB3)  # IndoorsTilesetsTable by room, +$100 for the indoors B rooms; $FF: keep
INDOOR_PALETTE_MAPS = (0x21, 0x4413)  # IndoorPaletteMaps by map - $0A: a palette per room
INDOOR_PHYSICS = (0x08, 0x4AD4 + 0x100)  # Indoors1ObjectPhysicFlags
OBJECT_TORCH_UNLIT = 0xAB  # its room is dark until lit
ROOM_TEMPLATES = (0x14, 0x4881)  # LoadRoomTemplate's handlers: ld bc, offsets / ld de, object ids


def indoorRoom(map_id, low):
    return (0x200 if 0x06 <= map_id < 0x1A else 0x100) + low


def roomTemplate(rom, template):
    """{row * 16 + column: object} of an indoor room template (the walls)."""
    if template > 8:
        return {}
    handler = int.from_bytes(_read(rom, ROOM_TEMPLATES[0], ROOM_TEMPLATES[1] + template * 2, 2), "little")
    code = _read(rom, ROOM_TEMPLATES[0], handler, 10)
    assert code[0] == 0xC5 and code[1] == 0x21 and code[4] == 0x01 and code[7] == 0x11, code.hex()
    offsets, ids = code[5] | code[6] << 8, code[8] | code[9] << 8
    result = {}
    for n in range(80):
        position = _read(rom, ROOM_TEMPLATES[0], offsets + n)[0]
        if position == 0xFF:
            break
        result[position] = _read(rom, ROOM_TEMPLATES[0], ids + n)[0]
    return result


def indoorObjects(rom, room):
    """The 10x8 objects of an indoor room as LoadRoom builds them: floor, template walls, objects."""
    from roomEditor import RoomEditor
    re = RoomEditor(rom, room)
    header = re.floor_object
    runs = []
    for floor in (0, 1):  # a cell that changes with the floor is floor
        re.floor_object = (header & 0xF0) | floor
        runs.append(re.getTileArray())
    re.floor_object = header
    template = roomTemplate(rom, header >> 4)
    return [template.get((n // 10) * 16 + n % 10, header & 0x0F) if runs[0][n] != runs[1][n] else runs[0][n]
            for n in range(80)]


# LoadRoom's changes to indoor objects by the room's status (hRoomStatus): object -> (status bit, object then)
INDOOR_STATUS_OBJECTS = {
    0x3F: (0x04, 0x3D), 0x47: (0x04, 0x3D),  # bombable walls (and hidden ones): top, bombed passage
    0x40: (0x08, 0x3D), 0x48: (0x08, 0x3D),  # bottom
    0x41: (0x02, 0x3E), 0x49: (0x02, 0x3E),  # left
    0x42: (0x01, 0x3E), 0x4A: (0x01, 0x3E),  # right
    0xA0: (0x10, 0xA1),  # chest opened
}
INDOOR_STATUS_APPEAR = {0xA1: 0x10, 0xBF: 0x10}  # a chest, hidden stairs: only once the bit is set (else floor)


def indoorStatusObjects(objects, floor, status):
    """The objects LoadRoom shows for a room status."""
    result = []
    for o in objects:
        if o in INDOOR_STATUS_OBJECTS and status & INDOOR_STATUS_OBJECTS[o][0]:
            o = INDOOR_STATUS_OBJECTS[o][1]
        elif o in INDOOR_STATUS_APPEAR and not status & INDOOR_STATUS_APPEAR[o]:
            o = floor
        result.append(o)
    return result


def indoorStatusMask(objects):
    return sum(set(INDOOR_STATUS_OBJECTS[o][0] for o in objects if o in INDOOR_STATUS_OBJECTS) |
               set(INDOOR_STATUS_APPEAR[o] for o in objects if o in INDOOR_STATUS_APPEAR))


def indoorAttrAddress(rom, map_id):
    return int.from_bytes(_read(rom, INDOOR_ATTR_POINTERS[0], INDOOR_ATTR_POINTERS[1] + map_id * 2, 2), "little")


def indoorTiles(rom, map_id, objects):
    """(tiles, attributes) of an indoor room of map map_id, 20x16 each."""
    base = indoorAttrAddress(rom, map_id)
    tiles, attrs = bytearray(ROOM_W * ROOM_H), bytearray(ROOM_W * ROOM_H)
    for n, obj in enumerate(objects):
        x, y = (n % 10) * 2, (n // 10) * 2
        t = _read(rom, INDOOR_TILEMAP[0], INDOOR_TILEMAP[1] + obj * 4, 4)
        a = _read(rom, INDOOR_ATTR_BANK, base + obj * 4, 4)
        for i, (dx, dy) in enumerate(((0, 0), (1, 0), (0, 1), (1, 1))):
            tiles[(y + dy) * ROOM_W + x + dx] = t[i]
            attrs[(y + dy) * ROOM_W + x + dx] = a[i]
    return tiles, attrs


def _walkable(rom, obj):
    flags = rom.banks[INDOOR_PHYSICS[0]][INDOOR_PHYSICS[1] - 0x4000 + obj]
    return flags not in (0x01, 0x04, 0x50, 0x51, 0x60, 0xFE) and flags & 0xF0 not in (0x80, 0xD0)


def caveMembers(rom, objects):
    """{map: rooms} reachable on foot (inside rooms too) from the warps into each of INDOOR_MAPS, and the room
    edges crossed {(room, direction)}. objects: room -> its objects."""
    from roomEditor import RoomEditor, ObjectWarp
    areas = {}
    def area(room, cell):  # the walkable area of a room with that cell (a frozenset), or None
        if room not in areas:
            found = []
            objs = objects(room)
            seen = set()
            for start in range(80):
                if objs is None or start in seen or not _walkable(rom, objs[start]):
                    continue
                comp, todo = {start}, [start]
                seen.add(start)
                while todo:
                    y, x = divmod(todo.pop(), 10)
                    for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                        n = ny * 10 + nx
                        if 0 <= nx < 10 and 0 <= ny < 8 and n not in seen and _walkable(rom, objs[n]):
                            seen.add(n)
                            comp.add(n)
                            todo.append(n)
                found.append(frozenset(comp))
            areas[room] = found
        for comp in areas[room]:
            if cell in comp:
                return comp
        return None
    edges = {"R": (1, lambda i: i * 10 + 9, lambda i: i * 10, 8), "L": (-1, lambda i: i * 10, lambda i: i * 10 + 9, 8),
             "D": (16, lambda i: 70 + i, lambda i: i, 10), "U": (-16, lambda i: i, lambda i: 70 + i, 10)}
    members, crossed = {}, set()
    for room in range(0x300):
        try:
            warps = [o for o in RoomEditor(rom, room).objects if isinstance(o, ObjectWarp)]
        except Exception:
            continue
        for warp in warps:
            if warp.warp_type == 0 or warp.map_nr not in INDOOR_MAPS or objects(warp.room) is None:
                continue
            x, y = min(9, max(0, (warp.target_x - 8) // 16)), min(7, max(0, (warp.target_y - 16) // 16))
            start = None
            for cx, cy in ((x, y), (x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if 0 <= cx < 10 and 0 <= cy < 8 and area(warp.room, cy * 10 + cx):
                    start = area(warp.room, cy * 10 + cx)
                    break
            if start is None:
                continue
            seen, todo = {(warp.room, start)}, [(warp.room, start)]
            while todo:
                r, comp = todo.pop()
                for direction, (step, mine, theirs, count) in edges.items():
                    n = r + step
                    if n >> 8 != r >> 8 or (direction in "RL" and n >> 4 != r >> 4) or objects(n) is None:
                        continue
                    for i in range(count):
                        if mine(i) in comp:
                            other = area(n, theirs(i))
                            if other is not None:
                                crossed.add((r, direction))
                                if (n, other) not in seen:
                                    seen.add((n, other))
                                    todo.append((n, other))
            members.setdefault(warp.map_nr, set()).update(r for r, _ in seen)
    return members, crossed


def indoorWorlds(rom):
    """Per world (INDOOR_MAPS): {room low byte: (objects, tiles, attributes)} of the rooms the free camera works in
    (theirs alone, not dark, not side-scrolling), and their OpenMask (as the overworld's)."""
    cache = {}
    def objects(room):
        if room not in cache:
            try:
                cache[room] = indoorObjects(rom, room)
            except Exception:
                cache[room] = None
        return cache[room]
    members, crossed = caveMembers(rom, objects)
    owners = {}
    for m, rooms in members.items():
        for r in rooms:
            owners.setdefault(r, set()).add(m)
    pages = rom.banks[ANIMATED_TILES[0]]
    def frames(group):
        page = ANIMATED_PAGES.get(group)
        if page is None:
            return None
        start = ANIMATED_TILES[1] - 0x4000 + page * 0x100
        return pages[start:start + 0x100]
    def same(a, b):
        if a == b:
            return 0x0F
        fa, fb = frames(a), frames(b)
        if fa is None or fb is None:
            return 0
        return sum(1 << t for t in range(4) if all(fa[f * 64 + t * 16:f * 64 + t * 16 + 16] == fb[f * 64 + t * 16:f * 64 + t * 16 + 16] for f in range(4)))
    from roomEditor import RoomEditor
    worlds = []
    for m in INDOOR_MAPS:
        rooms = {}
        for r in sorted(members.get(m, ())):
            objs = objects(r)
            if owners[r] != {m} or (m, r & 0xFF) in INDOOR_ATTR_SPECIAL or OBJECT_TORCH_UNLIT in objs:
                continue
            tiles, attrs = indoorTiles(rom, m, objs)
            rooms[r] = (objs, tiles, attrs)
        palette_map = int.from_bytes(_read(rom, INDOOR_PALETTE_MAPS[0], INDOOR_PALETTE_MAPS[1] + (m - 0x0A) * 2, 2), "little")
        def palette(r):
            return _read(rom, INDOOR_PALETTE_MAPS[0], palette_map + (r & 0xFF))[0]
        def tileset(r):
            return _read(rom, INDOOR_TILESETS[0], INDOOR_TILESETS[1] + (0x100 if r >= 0x200 else 0) + (r & 0xFF))[0]
        def effective(r):  # $FF keeps the tiles of the room Link comes from: the same from every side, or None
            t = tileset(r)
            if t != 0xFF:
                return t
            seen = set(tileset(r + s) for d, s in (("R", 1), ("L", -1), ("D", 16), ("U", -16))
                       if (r, d) in crossed and r + s in rooms and tileset(r + s) != 0xFF)
            return seen.pop() if len(seen) == 1 else None
        animation = {r: RoomEditor(rom, r).animation_id for r in rooms}
        animated = {r: sum(1 << (t - 0x6C) for t in set(t for t, a in zip(rooms[r][1], rooms[r][2]) if 0x6C <= t <= 0x6F and not a & 0x08)) for r in rooms}
        def fits(shown, r):  # (the animated tiles: per area)
            return palette(shown) == palette(r) and effective(r) is not None and effective(r) == effective(shown)
        masks = {}
        for r in rooms:
            x, y = r & 0x0F, (r >> 4) & 0x0F
            mask = 0
            for bit, index in enumerate((0, 1, 2, 3, 5, 6, 7, 8)):
                nx, ny = x + index % 3 - 1, y + index // 3 - 1
                n = (r & 0xF00) + ny * 16 + nx
                # a side: only where Link walks from one room to the other (rooms next to each other on the map
                # can be other caves); a corner: the rectangles of areaMasks need its sides open too
                side = {1: ("U", "D"), 3: ("L", "R"), 5: ("R", "L"), 7: ("D", "U")}.get(index)
                if side and (r, side[0]) not in crossed and (n, side[1]) not in crossed:
                    continue
                if 0 <= nx < 16 and 0 <= ny < 16 and n in rooms and fits(r, n) and fits(n, r):
                    mask |= 1 << bit
            masks[r] = mask
        areas, groups = {}, {}
        for high in set(r & 0xF00 for r in masks):  # one 16x16 map at a time
            low, group = areaMasks({r & 0xFF: mask for r, mask in masks.items() if r & 0xF00 == high},
                                   animationGroups({r & 0xFF: animated[r] for r in rooms if r & 0xF00 == high},
                                                   {r & 0xFF: animation[r] for r in rooms if r & 0xF00 == high}, same))
            areas.update({high + r: mask for r, mask in low.items()})
            groups.update({high + r: g for r, g in group.items()})
        worlds.append((m, rooms, areas, groups))
    return worlds


AREA_UNIONS = (  # overworld areas made by hand (areaMasks): rectangles, so the view stays level along every edge
    (None, (0x82, 0x83, 0x92, 0x93)),  # Mabe Village's north end: the rooster, the shop and up the stairs
    (None, (0x81, 0x91)),  # the fishing pond and the room below it, on their own
)


def areaMasks(masks, groups, unions=(), tileset=None):
    """ALttP-style areas: {room: OpenMask} (rooms of one 16x16 map) cut into rectangles whose rooms all fit in the
    view together (each pair next to each other, both ways), the biggest first. The returned masks keep only the
    rooms of the same rectangle: the camera follows Link within his area, and stops at its edges (the game scrolls to
    the next area itself). A rectangle never has a closed corner, so the view never jumps from one side to another.
    groups(rooms): the animated tiles groups that show all these rooms right: per room and side the camera looks
    to (bit 0: right, bit 1: down), one has to show the rooms of its area the view shows then (2x2 at most).
    Next to a corner of the area that is another area's (a union's), a room whose neighbour along it cannot look
    that way does not look that way either (the view would slide as Link walks along): the link to the room there is
    cut (the game's own scroll goes there), so the view stays level along that edge.
    Returns the masks and, per room, those 4 groups (None: its own one for all)."""
    INDEX = (0, 1, 2, 3, 5, 6, 7, 8)
    def joined(a, b):  # a and b are next to each other (or the same): they fit together
        if a == b:
            return True
        dx, dy = (b & 0x0F) - (a & 0x0F), (b >> 4) - (a >> 4)
        return bool(masks.get(a, 0) & (1 << INDEX.index((dy + 1) * 3 + dx + 1)))
    def valid(x0, y0, x1, y1):
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                r = y * 16 + x
                if r not in masks or r in area:
                    return False
                for dx, dy in ((1, 0), (0, 1), (1, 1), (-1, 1)):
                    nx, ny = x + dx, y + dy
                    if x0 <= nx <= x1 and ny <= y1 and not joined(r, ny * 16 + nx):
                        return False
        rooms = set(y * 16 + x for y in range(y0, y1 + 1) for x in range(x0, x1 + 1))
        return all(g is None or g for r in rooms for g in sideGroups(r, rooms, ()))
    def sideGroups(r, rooms, closed):
        """Per side the camera looks to (AreaAnimation: bit 0 CAM_X > 0, bit 1 CAM_Y > 0): the groups that show
        every view it can have then (None: it never looks there). A closed corner (closed: its pairs of rooms)
        the view never shows (CornerClamp): then it shows one side or the other."""
        x, y = r & 0x0F, r >> 4
        def at(nx, ny):
            return ny * 16 + nx if 0 <= nx < 16 and 0 <= ny < 16 and ny * 16 + nx in rooms else None
        result = []
        for dx, dy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
            sx, sy, corner = at(x + dx, y), at(x, y + dy), at(x + dx, y + dy)
            if corner is not None and frozenset((r, corner)) in closed:
                corner = None
            shown = None  # every room some view on that side shows (a group shows each room or not)
            for showX in ((True,) if dx > 0 else (False, True)):
                for showY in ((True,) if dy > 0 else (False, True)):
                    if (showX and sx is None) or (showY and sy is None) or (showX and showY and corner is None):
                        continue
                    shown = (shown or {r}) | ({sx} if showX else set()) | ({sy} if showY else set()) \
                        | ({corner} if showX and showY else set())
            result.append(None if shown is None else groups(sorted(shown)))
        return result
    area = {}
    rects = []
    for y0 in range(16):
        for x0 in range(16):
            for y1 in range(y0, 16):
                for x1 in range(x0, 16):
                    rects.append(((x1 - x0 + 1) * (y1 - y0 + 1), -(y1 - y0), x0, y0, x1, y1))
    rects.sort(key=lambda r: (-r[0], r[1], r[3], r[2]))
    for size, _, x0, y0, x1, y1 in rects:
        if (y0 * 16 + x0) in area or not valid(x0, y0, x1, y1):
            continue
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                area[y * 16 + x] = (x0, y0, x1, y1)
    member = {}  # per room: the rooms of its area
    for r, rect in area.items():
        member.setdefault(rect, set()).add(r)
    member = {r: frozenset(member[rect]) for r, rect in area.items()}
    # unions: (a room, more rooms): those join its area (they leave theirs), when all of them fit together (its
    # corners can be closed: the camera keeps away from those, MoveCamera). (None, rooms): an area of their own.
    closed = set()  # corners closed in an area: the diagonal pairs of rooms the view never shows together
    for anchor, more in unions:
        rooms = (set(member[anchor]) if anchor is not None else set()) | set(more)
        def near(a, b, diagonal):
            dx, dy = abs((a & 0x0F) - (b & 0x0F)), abs((a >> 4) - (b >> 4))
            return (dx == 1 and dy == 1) if diagonal else (dx + dy == 1)
        if not all(joined(a, b) for a in rooms for b in rooms if near(a, b, False)):
            continue
        # a corner closes where its rooms do not fit together, or the four of them need different animated tiles
        shut = set(frozenset((a, b)) for a in rooms for b in rooms
                   if near(a, b, True) and not (joined(a, b) and joined(b, a)))
        for r in rooms:
            block = [r, r + 1, r + 16, r + 17]
            if (r & 0x0F) < 15 and all(b in rooms for b in block) and not groups(block):
                shut |= {frozenset((r, r + 17)), frozenset((r + 1, r + 16))}
        if not all(g is None or g for r in rooms for g in sideGroups(r, rooms, shut)):
            continue
        closed |= shut
        for r in more:
            rest = member[r] - set(more)
            for o in rest:
                member[o] = rest
        rooms = frozenset(rooms)
        for r in rooms:
            member[r] = rooms
    cut = set()  # (room, room next to it) whose link is cut for the first (locks)
    def cutSide(r, n):  # r and its neighbour n: that side both ways, and each one's corners across it
        cut.update(((r, n), (n, r)))
        across = (1, -1) if abs(n - r) == 16 else (16, -16)
        for o in across:
            for a, b in ((r, n + o), (n, r + o)):
                if 0 <= b < 256 and abs((b & 0x0F) - (a & 0x0F)) <= 1:
                    cut.add((a, b))
    for r in masks:
        x, y = r & 0x0F, r >> 4
        for dx, dy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
            if not (0 <= x + dx < 16 and 0 <= y + dy < 16):
                continue
            c, sx, sy = (y + dy) * 16 + x + dx, y * 16 + x + dx, (y + dy) * 16 + x
            if sx not in member[r] or sy not in member[r]:
                continue
            if c in member[r] and frozenset((r, c)) not in closed:
                continue
            if not (c in member[sx] and frozenset((sx, c)) not in closed):
                cutSide(r, sy)  # the room beside it cannot look up/down there: neither does r
            elif not (c in member[sy] and frozenset((sy, c)) not in closed):
                cutSide(r, sx)
    result, group = {}, {}
    for r, mask in masks.items():
        own = groups.own[r]
        sides = tuple(own if good is None or own in good else min(good)
                      for good in sideGroups(r, member[r], closed))
        group[r] = None if all(g == own for g in sides) else sides  # None: the room's own group shows them all
        x, y = r & 0x0F, r >> 4
        keep = 0
        for bit, index in enumerate(INDEX):
            nx, ny = x + index % 3 - 1, y + index // 3 - 1
            n = ny * 16 + nx
            if 0 <= nx < 16 and 0 <= ny < 16 and n in member[r] and frozenset((r, n)) not in closed and (r, n) not in cut:
                keep |= 1 << bit
        result[r] = mask & keep
    return result, group


def wallMask(rom, physics):
    """32 bytes, bit n of byte o/8 for object o: a plain wall (bank 8 physics flags at physics: $01, $30 bushes and
    rocks, $60 are walls to 02:6F5F; not $E9, the cliffs' jump, 02:6E8A)"""
    flags = rom.banks[0x08][physics:physics + 0x100]
    walls = [o for o in range(256) if flags[o] in (0x01, 0x30, 0x60) and o != 0xE9]
    return [sum(1 << b for b in range(8) if n * 8 + b in walls) for n in range(32)]


def areaRooms(open_mask):
    """Per overworld room: the rooms of its area (by OpenMask: its sides)"""
    area = [None] * 256
    for room in range(256):
        if area[room] is None:
            rooms, todo = {room}, [room]
            while todo:
                r = todo.pop()
                x, y = r & 0x0F, r >> 4
                for bit, index in enumerate((0, 1, 2, 3, 5, 6, 7, 8)):
                    if open_mask[r] >> bit & 1 and index in (1, 3, 5, 7):
                        n = (y + index // 3 - 1) * 16 + x + index % 3 - 1
                        if n not in rooms:
                            rooms.add(n)
                            todo.append(n)
            for r in rooms:
                area[r] = rooms
    return area


def animationGroups(animated, animation, same):
    """groups(rooms) for areaMasks: the rooms' groups with which the animated tiles each room uses look the same as
    with its own group (animated: per room, those tiles; animation: its group; same(a, b): the tiles that look the
    same with groups a and b)"""
    def groups(rooms):
        return set(g for g in set(animation[r] for r in rooms)
                   if all(not (animated[r] & ~same(g, animation[r])) for r in rooms))
    groups.own = animation
    return groups


TILESET_TABLE = (0x20, 0x6E73)  # OverworldTilesetsTable: per 2x2 rooms
TILESET_ROOMS = (0x3F, 0x7F00)  # per room, with patches.overworld.patchOverworldTilesets
PALETTE_MAP = (0x21, 0x42EF)  # OverworldPaletteMap: per room
PALETTE_POINTERS = (0x21, 0x42B1)  # per palette set (of PALETTE_MAP): its 8 BG palettes (64 bytes), then 2 OBJ ones
ANIMATED_TILES = (0x2C, 0x6A00)  # AnimatedTiles (CGB bank): 4 frames of 4 tiles ($100) per group
ANIMATED_PAGES = {0x0B: 0, 0x02: 1, 0x03: 2, 0x04: 3, 0x05: 4, 0x06: 5, 0x08: 6, 0x09: 7, 0x0A: 8, 0x0C: 9,
                  0x0F: 10, 0x0D: 11, 0x0E: 12, 0x10: 13}  # animated tiles group -> its page
TILESET_KEEP, TILESET_CAMERA_SHOP = 0x0F, 0x1A


def perRoomTilesets(rom):
    """patches.overworld.patchOverworldTilesets is in: the game reads TILESET_ROOMS"""
    return _cond(rom, 0x0D5B, b"\x21\x00\x21\x36\x3F")  # ld hl, $2100 / ld [hl], $3F


def keepTilesets(rom, variants):
    """(per room the tileset the game loads, per room TILESET_KEEP or 0): rooms that use none of the tiles of their
    tileset (BG tiles $00-$1F, bank 0) keep an overworld one that is loaded (TilesetPick): next to rooms of another
    tileset they fit in the view with them."""
    tilesets = [roomTileset(rom, room) for room in range(256)]
    keep = [0] * 256
    for room in range(256):
        tiles, attrs = roomTiles(rom, room)
        if variants[room]:
            more = roomTiles(rom, room, variants[room][2])
            tiles, attrs = tiles + more[0], attrs + more[1]
        if tilesets[room] != TILESET_KEEP and not any(t < 0x20 and not a & 0x08 for t, a in zip(tiles, attrs)):
            keep[room] = TILESET_KEEP
    return tilesets, keep


def roomTileset(rom, room):
    """The tileset the game loads for an overworld room (TILESET_KEEP: it keeps the one it has)."""
    if perRoomTilesets(rom):
        return rom.banks[TILESET_ROOMS[0]][TILESET_ROOMS[1] - 0x4000 + room]
    r = 0x08 if room == 0x07 else room  # the game's hack for the room right of the Egg
    tileset = _read(rom, TILESET_TABLE[0], TILESET_TABLE[1] + (((r >> 2) & 0xF8) | ((r >> 1) & 0x07)))[0]
    if tileset == TILESET_CAMERA_SHOP and room != 0x37:
        tileset = TILESET_KEEP
    return tileset


OVERWORLD_PHYSICS = (0x08, 0x4AD4)  # per object: its physics (1: solid)


def exitMask(rom, room, variants):
    """The sides Link can leave an overworld room by (bits 0-3: up, left, right, down; window index >> 1): an object
    of that edge that is not solid, in either of its layouts (the objects the game uses for collision: the display
    ones of some rooms are other graphics, bushes shown as $F9...)."""
    from roomEditor import RoomEditor
    physics = _read(rom, OVERWORLD_PHYSICS[0], OVERWORLD_PHYSICS[1], 0x100)
    layouts = [RoomEditor(rom, room).getTileArray()]
    if variants[room]:
        layouts.append(variants[room][3])
    mask = 0
    for objects in layouts:
        for bit, cells in enumerate((range(0, 10), range(0, 80, 10), range(9, 80, 10), range(70, 80))):
            if any(physics[objects[n]] != 0x01 for n in cells):
                mask |= 1 << bit
    return mask


def roomKeys(rom, variants, tileset):
    """Per room: (OpenMask, NeedTs, TsKey). Bit n of OpenMask: the room next to it in direction n (window index
    0-8 without 4) fits in the view with it, both ways: same palettes, and the animated tiles each one uses look the
    same with the other's animation; and tilesets that do not clash. NeedTs: only if the loaded tileset is the
    other room's (this one keeps the tileset of an earlier room)."""
    from roomEditor import RoomEditor
    pages = rom.banks[ANIMATED_TILES[0]]
    def frames(group):
        page = ANIMATED_PAGES.get(group)
        if page is None:
            return None
        start = ANIMATED_TILES[1] - 0x4000 + page * 0x100
        return pages[start:start + 0x100]
    def same(a, b):  # tiles $6C-$6F that look the same with animated tiles groups a and b (mask)
        if a == b:
            return 0x0F
        fa, fb = frames(a), frames(b)
        if fa is None or fb is None:
            return 0
        mask = 0
        for tile in range(4):
            if all(fa[f * 64 + tile * 16:f * 64 + tile * 16 + 16] == fb[f * 64 + tile * 16:f * 64 + tile * 16 + 16] for f in range(4)):
                mask |= 1 << tile
        return mask
    palette = [_read(rom, PALETTE_MAP[0], PALETTE_MAP[1] + room)[0] for room in range(256)]
    animation = [RoomEditor(rom, room).animation_id for room in range(256)]
    def colours(index):  # the 8 BG palettes of a palette set
        pointer = _read(rom, PALETTE_POINTERS[0], PALETTE_POINTERS[1] + index * 2, 2)
        return _read(rom, PALETTE_POINTERS[0], pointer[0] | (pointer[1] << 8), 64)
    animated = []  # animated tiles ($6C-$6F of VRAM bank 0) a room uses
    used = []  # the BG palettes a room uses
    for room in range(256):
        tiles, attrs = roomTiles(rom, room)
        if variants[room]:  # its other layout too
            more = roomTiles(rom, room, variants[room][2])
            tiles, attrs = tiles + more[0], attrs + more[1]
        animated.append(sum(1 << (t - 0x6C) for t in set(t for t, a in zip(tiles, attrs) if 0x6C <= t <= 0x6F and not a & 0x08)))
        used.append(set(a & 0x07 for a in attrs))
    def samePalettes(a, b):  # the palettes rooms a and b use have the same colours in both palette sets
        if palette[a] == palette[b]:
            return True
        ca, cb = colours(palette[a]), colours(palette[b])
        return all(ca[p * 8:p * 8 + 8] == cb[p * 8:p * 8 + 8] for p in used[a] | used[b])
    def fits(shown, room):  # room shown with the tiles and palettes of room shown (the animated tiles: per area)
        return samePalettes(shown, room)
    open_mask, need_ts = [], []
    for room in range(256):
        x, y = room & 0x0F, room >> 4
        mask = need = 0
        for bit, index in enumerate((0, 1, 2, 3, 5, 6, 7, 8)):
            nx, ny = x + index % 3 - 1, y + index // 3 - 1
            if not (0 <= nx < 16 and 0 <= ny < 16):
                continue
            other = ny * 16 + nx
            if not (fits(room, other) and fits(other, room)):
                continue
            if tileset[other] == TILESET_KEEP or tileset[other] == tileset[room]:
                mask |= 1 << bit
            elif tileset[room] == TILESET_KEEP:
                mask |= 1 << bit
                need |= 1 << bit
        open_mask.append(mask)
        need_ts.append(need)
    groups = animationGroups(animated, animation, same)
    areas, group = areaMasks(dict(enumerate(open_mask)), groups, AREA_UNIONS, tileset)
    keep_edge, glide_edge, keep_anim = keepEdges(open_mask, tileset, groups, animation, areas, group)
    open_mask = [areas[room] for room in range(256)]
    need_ts = [need & mask for need, mask in zip(need_ts, open_mask)]
    return open_mask, need_ts, tileset, [group[room] for room in range(256)], keep_edge, glide_edge, keep_anim


def keepEdges(masks, tileset, groups, animation, areas, area_group):
    """KeepEdge, per room: bit direction * 2 + side (direction: right 0, left 1, up 2, down 3, as
    wRoomTransitionDirection; side: up/left 0, down/right 1): the game's own room change (its scroll) that way can
    keep the view's offset to that side (KeepDraw draws the new room's neighbour there as it scrolls): the room, the
    new one and the two next to them that side all fit together (masks: OpenMask before the areas), with one
    tileset and the new room's animated tiles group for that side (area_group: AreaAnimation's); and the new room
    can look that way (areas: OpenMask, its area's).
    GlideEdge: the same without the last: the view glides back to the new room as the game scrolls, the rooms next
    to them get drawn as they show."""
    INDEX = (0, 1, 2, 3, 5, 6, 7, 8)
    def joined(a, b):
        dx, dy = (b & 0x0F) - (a & 0x0F), (b >> 4) - (a >> 4)
        return bool(masks[a] & (1 << INDEX.index((dy + 1) * 3 + dx + 1)))
    result, glide, anim = [], [], []
    for room in range(256):
        x, y = room & 0x0F, room >> 4
        bits = glides = 0
        for direction, (dx, dy) in enumerate(((1, 0), (-1, 0), (0, -1), (0, 1))):
            for side, (sx, sy) in enumerate(((0, -1), (0, 1)) if dy == 0 else ((-1, 0), (1, 0))):
                cells = [(x, y), (x + dx, y + dy), (x + sx, y + sy), (x + dx + sx, y + dy + sy)]
                if not all(0 <= cx < 16 and 0 <= cy < 16 for cx, cy in cells):
                    continue
                block = [cy * 16 + cx for cx, cy in cells]
                if not all(joined(a, b) for a in block for b in block if a != b):
                    continue
                if len(set(tileset[r] for r in block if tileset[r] != TILESET_KEEP)) > 1:
                    continue
                # the new room's animated tiles group for that side (KeepStart sets it: AreaAnimation's)
                look = side << (1 if dy == 0 else 0)
                shown = area_group[block[1]][look] if area_group.get(block[1]) else animation[block[1]]
                if shown not in groups(block):
                    if not groups(block):
                        continue
                    anim += [room, direction * 2 + side, min(groups(block))]  # for the scroll (KeepAnim)
                glides |= 1 << (direction * 2 + side)
                ax, ay = block[3] % 16 - block[1] % 16, block[3] // 16 - block[1] // 16
                if not areas[block[1]] >> INDEX.index((ay + 1) * 3 + ax + 1) & 1:
                    continue
                bits |= 1 << (direction * 2 + side)
        result.append(bits)
        glide.append(glides)
    return result, glide, anim


BANK = 0x40  # the ROM grows to 2 MB (MBC5): the free camera has bank $40 to itself
MAPS_BANK = 0x41  # then per room: tiles, attributes (20x16 each), objects (10x8): ROOM_DATA bytes
ROOM_DATA = ROOM_W * ROOM_H * 2 + 80
ROOMS_PER_BANK = 0x4000 // ROOM_DATA
CODE_ADDR = 0x4000

# WRAM $DD40-$DD5F (unused): camera state
CODE = """
SPRITE_NEED := $7B00       ; bank $40: per overworld room, the sprite sheet of each slot its entities use ($FF: none)
TYPE_SLOTS := $7F00        ; bank $40: per entity type, the sprite slots it uses on the overworld (bits 0-3)
SPR_TYPE  := $DDAE         ; the entity type for SpritesMissing
WORLD     := $DDAF         ; 0: the overworld, 1-4: the caves of IndoorMapIds (their rooms: IndoorSlot, SlotOpen)
INDOOR_BANK := $%(indoor_bank)02X ; the indoor rooms' maps: 16 a bank, by slot (IndoorSlot)
INDOOR_ATTR_BANK := $24    ; IndoorsBObjectsAttrmaps
; Rooms Link left keep what was done to them (dug holes, cut grass, lifted rocks...) until he is a full room away
; (or the game changes rooms its own way): up to 8 records in WRAM bank 6 (the game uses banks 1-3 and 5) of their
; objects (logic and shown, 10x8 each) and the attributes of each object's 4 tiles (from the room's table)
REC_BANK  := $06
REC0      := $D000          ; 8 x REC_SIZE: $D000-$DEFF (the stack is at the top of the bank)
REC_SIZE  := $01E0
REC_COUNT := 8
REC_SHOWN := $50
REC_ATTRS := $A0
REC_STATIC := $DC00         ; WRAM bank 7: the objects of a room's map, to compare (RecordRoom)
REC_ROOM  := $DC80         ; WRAM bank 7, 8 bytes: the records' rooms
REC_USED  := $DC88         ; WRAM bank 7, 8 bytes: non-zero: in use
REC_NEXT  := $DDC9          ; the record to reuse when all are in use
LIVE_REC  := $DDCE          ; EmitLive: $FF the current room, else the record drawn
REC_INDEX := $DDCF
REC_CELL  := $DD4B          ; EmitLive with a record: the object's cell (0-79), the tile's quarter
REC_Q     := $DD4C
CAM_X     := $DD40 ; camera offset from the room origin (signed pixels)
CAM_Y     := $DD41
DRAWN_L   := $DD42 ; block tile columns/rows shown and drawn (left, right, top, bottom)
DRAWN_R   := $DD43
DRAWN_T   := $DD44
DRAWN_B   := $DD45
ACTIVE    := $DD46 ; 0 off, 1 on, 2 room transition (view locked)
ROOM_X0   := $DD47 ; block tile column/row of the room origin
ROOM_Y0   := $DD48
LOCK_X    := $DD49 ; BG scroll kept during a room transition
LOCK_Y    := $DD4A
OLD_X     := $DD4D
OLD_Y     := $DD4E
SEG_C     := $DD4F ; segment to draw: start column/row in the block, count, mode ($00 row, $80 column)
SEG_R     := $DD50
SEG_N     := $DD51
SEG_MODE  := $DD52
BG_X      := $DD53
BG_Y      := $DD54
STEP      := $DD55 ; camera speed (pixels a frame)
ADVANCED  := $DDCD          ; AdvanceTransition ran the room change's first states: no scroll step moved the entities
DASH_RUN  := $DE0D          ; wIsRunningWithPegasusBoots and wPegasusBootsChargeMeter in the last frame before a room
DASH_CHARGE := $DE0E        ; change (the game clears them for it; a quick room change gives them back: the run goes on)
DASH_SX   := $DE0F          ; and hLinkSpeedX/Y (the boots set them when the run starts only)
DASH_SY   := $DE14
ANIM_SIDE := $DE16          ; AreaAnimation: the side the camera looked to
KEEP_MODE := $DE1E          ; the game's scroll keeps the view's offset across it (KeepStart): non-zero
KEEP_CAM  := $DE1F          ; that offset
LEDGE     := $DE15          ; a ledge jump: the game's bottom edge until Link has landed (bank 2 LedgeLanding)
BORDER_ROOM := $DE17        ; FillBorders: the room whose borders are filled, and with which neighbours (OPENB 5/7/8)
BORDER_OPEN := $DE18        ; ($FF: fill them again). $DE0C-$DE0F, $DE14-$DE1F: WRAM bank 1 nothing uses (the stack's
B_DST     := $DE19          ; 2 bytes: BorderCopy's destination        bottom; $DE10-$DE13: bank $3E's; $C1D0-$C1FF: the entity slots')
B_W       := $DE1B
B_R       := $DE1C
B_ROOM    := $DE1D
CTX_ROOM  := $DD6A          ; the room whose context is in place for the entity loop (0: the current room)
CTX_DX    := $DD6B          ; what was taken from Link's position for it
CTX_DY    := $DD6C
OAM_START := $DD6D          ; wOAMNextAvailableSlot before the entity drew
CTX_CODE  := $DD6E          ; the context's room for ROOMCODE: 1 + (dx + 1) * 4 + (dy + 1)
SORT_TIME := $DD6F          ; Sort: which quarter of the slots and shadows (0-3)
OBJ_ROOM  := $DDD0          ; the room whose objects are in wRoomObjects (0: the current room's)
HOME_SAVED := $DDA7         ; the current room's objects are in OBJ_SAVE (this entity loop)
HOME_ROOM := $DDA8          ; EntityLoop: the current room (hMapRoom changes with the contexts)
HELPERS   := $DDA9          ; non-zero: the emulator has the LoZR engine extensions (FF7E reads $5A)
PARAMS    := $DDB0          ; their parameters; FF7F: the command
LOOP_ROOM := $DDA6          ; EntityLoop: the room whose entities run (0: the current room's pass)
ROOMCODE  := $DD80          ; 24 bytes: the room of each wDynamicOAMBuffer sprite (CTX_CODE; 0 the current room)
BIAS_X    := $DD98          ; 3 x 2 bytes: dx * 160 - CAM_X (dx = -1, 0, 1)
BIAS_Y    := $DDA0          ; 3 x 2 bytes: dy * 128 - CAM_Y

BANK_SELF := $%(bank)02X
ADVANCE   := $%(advance)04X  ; bank 2 AdvanceTransition (HOOK_CODE)
MAP_W     := %(map_w)d     ; the window: the 3x3 rooms around the current one, in tiles
MAP_H     := %(map_h)d
ROOM_W    := 20
ROOM_H    := 16

FARCOPY   := $DD00          ; FarCopyCode, in WRAM banks 1 and 7 (it switches ROM banks)
OPENB     := $DD24          ; 9 bytes: the window's rooms that fit in the view (by window index)
CENTER    := $DD2D          ; the room the window is around
CENTER_COL := $DD2E
CENTER_ROW := $DD2F
SLOW      := $DD30          ; this room change is the game's (scrolling)
TX        := $DD31          ; camera targets (MoveCamera), then the tile being drawn (EmitLive)
TY        := $DD32
P_C       := $DD33          ; EmitCommands: the part being drawn
P_R       := $DD34
P_N       := $DD35
P_BX      := $DD36
P_BY      := $DD37
LOC_X     := $DD38          ; its first tile in its room
LOC_Y     := $DD39
PART_N    := $DD3A
PART_ROOM := $DD3B
PART_BANK := $DD3C
OLD_LOADED := $DD3D         ; 2 bytes
GLIDE_T   := $DD3F          ; EdgeAhead: the camera target across, for GlideBit when the view looks straight on
TILE_PTR  := $DDAA          ; 2 bytes
ATTR_PTR  := $DDAC          ; 2 bytes
WINROOMS  := $DDC0          ; 9 bytes: the window's rooms
; ($DD70-$DD7B: patches/chestcolors.py, chest.asm)
PREV_LX   := $DD7C          ; Link's position in the last frame (the camera follows his moves only)
PREV_LY   := $DD7D
ROW_LATER := $DD7E          ; non-zero: a column was drawn this frame, a new row waits for the next one
CAM0_X    := $DD7F          ; the camera when the game's own room change (scrolling) started
CAM0_Y    := $DD9E
ANIM_ROOM := $DD9F          ; the room whose area's animated tiles group is set ($FF: none yet)
MOVE_X    := $DDBE          ; how Link moved this frame (signed)
MOVE_Y    := $DDBF
EDGE      := $DDBD          ; EdgeAhead: bit 0 Link heads for a closed left/right side, bit 1 for a closed top/bottom
EDGE_TX   := $DDBA          ; EdgeAhead: frames Link walked across (up/down) since bit 0 was set
EDGE_TY   := $DDBB          ; and left/right since bit 1 was set
ATTR_CACHE := $D400         ; WRAM bank 7: the current room's attribute table (1 KB)

    jp   FreeCamera         ; CODE_ADDR: every frame (bank $3E MainLoop)
    jp   EntityLoop         ; +3: the entity loop (00:39EE)

FreeCamera:
    ; called with the game's Farcall from bank $3E: the game routines run here change wCurrentBank and the
    ; Farcall return bank
    ld   a, [$DBAF]         ; wCurrentBank
    push af
    ; the emulator's engine extensions: more CPU time when a frame is late (the entities of several rooms)
    ldh  a, [$FF7E]
    sub  $5A
    jr   z, .helpers
    xor  a
    jr   .noHelpers
.helpers:
    ld   a, $03             ; overclock 3x
    ld   [PARAMS], a
    ld   a, $01
    ldh  [$FF7F], a
.noHelpers:
    ld   [HELPERS], a
    call RestoreHome
    call FreeCameraMain
    pop  af
    ld   [$DBAF], a
    ld   a, $3E
    ld   [$DE04], a         ; wFarcallReturnBank
    ret

FreeCameraMain:
    ld   a, [$DB95]         ; world gameplay only (other screens keep the scroll they have, without the view's
    cp   $0B                ; offsets: the map, the inventory... are drawn with them; ApplyCamera sets them again)
    jr   z, .gameplay
    xor  a
    ld   [$C1BF], a         ; wScrollXOffset
    ld   [$C156], a         ; wScreenShakeVertical
    ret
.gameplay:
    ld   a, [$DB96]
    cp   $07
    jp   nz, CameraOff
    ld   a, [$DBA5]         ; the overworld, or a room of the caves it knows (IndoorSlot: not dark...)
    and  a
    jr   z, .world
    ldh  a, [$FFF9]         ; not side-scrolling
    and  a
    jp   nz, CameraOff
    ldh  a, [$FFF7]         ; hMapId
    ld   hl, IndoorMapIds
    ld   b, $01
.findMap:
    cp   [hl]
    jr   z, .mapFound
    inc  hl
    inc  b
    ld   c, a
    ld   a, b
    cp   $05
    ld   a, c
    jr   nz, .findMap
    jp   CameraOff
.mapFound:
    ld   a, b
    dec  a
    ld   hl, IndoorSlot
    add  a, h
    ld   h, a
    ldh  a, [$FFF6]
    ld   e, a
    ld   d, $00
    add  hl, de
    ld   a, [hl]
    inc  a
    jp   z, CameraOff
    ld   a, b
.world:
    ld   [WORLD], a
    ld   a, [$C124]         ; room transition?
    and  a
    jr   z, .noTransition
    ld   a, [ACTIVE]
    and  a
    ret  z                  ; the camera starts once the transition is done
    cp   $02
    jr   z, .locked
    ; first frame of the transition: keep the view where it is, and the room as it is
    call ClearBorders
    call RecordRoom
    ldh  a, [$FF96]
    ld   hl, CAM_X
    add  a, [hl]
    ld   [LOCK_X], a
    ldh  a, [$FF97]
    ld   hl, CAM_Y
    add  a, [hl]
    ld   [LOCK_Y], a
    ld   a, $02
    ld   [ACTIVE], a
.locked:
    call AdvanceTransition
    call QuickRoomChange
    ld   a, [SLOW]
    and  a
    jp   z, ApplyLocked
    ; the game's own room change (it scrolls to the new room): the view goes there from where it was along
    ; with the game's scroll (the camera's offset shrinks as the scroll goes), instead of waiting and jumping to
    ; the new room at the end
    call SlowCamera
    jp   ApplyCamera

.noTransition:
    ld   a, [ACTIVE]
    and  a
    jr   z, .start
    cp   $02
    jp   nz, .active
    ld   a, [SLOW]
    and  a
    jr   z, .quickDone
    call CameraReset        ; the game changed room its own way (a room that does not fit in the view): start over
    jr   .start
.quickDone:
    call LockedCamera       ; the room change is done: the view stays where it was, from the new room's origin
    ld   a, [DASH_RUN]      ; running with the boots: at the same speed (the room change's end cleared it)
    and  a
    jp   z, .active
    ld   a, [DASH_SX]
    ldh  [$FF9A], a
    ld   a, [DASH_SY]
    ldh  [$FF9B], a
    jp   .active
.start:
    call ClearRecords       ; no rooms kept from before
    xor  a
    ld   [SLOW], a
    call InstallFarCopy
    call ResetEntities      ; the room's entities are the game's; the neighbours' get loaded as they come
    call SetCenter
    ld   hl, $DD56          ; LOADED
    set  4, [hl]            ; the room itself (window index 4)
    ; start: the room is drawn by the game, the view is the room
    xor  a
    ld   [CAM_X], a
    ld   [CAM_Y], a
    ld   [ROW_LATER], a
    ld   [EDGE], a
    dec  a
    ld   [ANIM_ROOM], a
    ldh  a, [$FF98]
    ld   [PREV_LX], a
    ldh  a, [$FF99]
    ld   [PREV_LY], a
    ld   a, $FF
    ld   [BORDER_OPEN], a
    xor  a
    ld   [LEDGE], a
    ld   a, ROOM_W
    ld   [ROOM_X0], a
    ld   a, ROOM_H
    ld   [ROOM_Y0], a
    ld   a, ROOM_W
    ld   [DRAWN_L], a
    add  a, ROOM_W - 1
    ld   [DRAWN_R], a
    ld   a, ROOM_H
    ld   [DRAWN_T], a
    add  a, ROOM_H - 1
    ld   [DRAWN_B], a
    ld   a, [GLIDE_T]       ; KeepStart showed another animated tiles group as it scrolled: back to the area's
    bit  7, a
    jr   z, .keptAnim
    and  $7F
    ldh  [$FFA4], a
    xor  a
    ld   [GLIDE_T], a
.keptAnim:
    ld   a, [KEEP_MODE]     ; after a scroll that kept the view's offset: it stays
    and  a
    call nz, KeepEnd
.active:
    ld   a, $01
    ld   [ACTIVE], a
    ld   a, [$C14A]         ; wIsRunningWithPegasusBoots
    ld   [DASH_RUN], a
    ld   a, [$C14B]         ; wPegasusBootsChargeMeter
    ld   [DASH_CHARGE], a
    ldh  a, [$FF9A]         ; hLinkSpeedX
    ld   [DASH_SX], a
    ldh  a, [$FF9B]
    ld   [DASH_SY], a
    call LedgeCountdown
    call AreaAnimation
    call FillBorders
    call MoveCamera
    call ApplyCamera
    jp   Neighbours

; After a jump off a ledge the bottom edge is the game's while Link is in the air and for 3 frames after (he lands
; in the bottom row: the room below, with the game's hop over its top row, as without the camera)
LedgeCountdown:
    ld   hl, LEDGE
    ld   a, [hl]
    and  a
    ret  z
    ld   a, [$C146]         ; wIsLinkInTheAir
    and  a
    jr   z, .landed
    ld   [hl], 4
    ret
.landed:
    dec  [hl]
    ret

; The right and bottom borders of wRoomObjects ($FF: nothing) get the objects of the rooms next to the current one
; there when the view shows them (its first column, its first row, the corner): BOUNDS_CODE lets Link go 12-14 pixels
; past those edges, where he collides with what is drawn there.
FillBorders:
    ld   a, [OPENB + 5]
    and  a
    jr   z, .noRight
    ld   a, $01
.noRight:
    ld   b, a
    ld   a, [OPENB + 7]
    and  a
    jr   z, .noBelow
    ld   a, $02
.noBelow:
    or   b
    ld   b, a
    ld   a, [OPENB + 8]
    and  a
    jr   z, .noCorner
    ld   a, $04
.noCorner:
    or   b
    ld   b, a
    ldh  a, [$FFF6]
    ld   hl, BORDER_ROOM
    cp   [hl]
    jr   nz, .fill
    ld   a, [BORDER_OPEN]
    cp   b
    ret  z
.fill:
    push bc
    call ClearBorders
    pop  bc
    ldh  a, [$FFF6]
    ld   [BORDER_ROOM], a
    ld   a, b
    ld   [BORDER_OPEN], a
    ld   a, [BORDER_OPEN]
    rra
    jr   nc, .below
    ld   a, [WINROOMS + 5]
    ld   de, $D71B
    ld   bc, $0108          ; its first column
    call BorderCopy
.below:
    ld   a, [BORDER_OPEN]
    and  $02
    jr   z, .corner
    ld   a, [WINROOMS + 7]
    ld   de, $D791
    ld   bc, $0A01          ; its first row
    call BorderCopy
.corner:
    ld   a, [BORDER_OPEN]
    and  $04
    jr   z, BorderWalls
    ld   a, [WINROOMS + 8]
    ld   de, $D79B
    ld   bc, $0101
    call BorderCopy
; The borders keep the neighbours' walls only (WallMask): the rest is $FF, as the game has them. Link goes past
; it into the room change, and meets it in that room (ledges, the cliffs' jump $E9, doors, stairs, pits...).
BorderWalls:
    ld   hl, $D71B
    ld   de, 16
    ld   c, 8
    call .cells
    ld   hl, $D791
    ld   de, 1
    ld   c, 11
.cells:
    push de
    push hl
    ld   a, [hl]
    ld   e, a
    rrca
    rrca
    rrca
    and  $1F
    ld   hl, WallMask       ; 32 bytes overworld, 32 indoors
    add  a, l
    ld   l, a
    jr   nc, .noCarry
    inc  h
.noCarry:
    ld   a, [WORLD]
    and  a
    jr   z, .overworld
    ld   a, l
    add  a, 32
    ld   l, a
    jr   nc, .overworld
    inc  h
.overworld:
    ld   a, e
    and  $07
    inc  a
    ld   d, a
    ld   a, [hl]
.bit:
    dec  d
    jr   z, .got
    rrca
    jr   .bit
.got:
    pop  hl
    pop  de
    rra                     ; carry: a wall
    jr   c, .next
    ld   [hl], $FF
.next:
    add  hl, de
    dec  c
    jr   nz, .cells
    ret

; The borders as the game has them ($FF): before a room change (the game loads the new room into them, and looks
; at what is around it), and before they are filled again
ClearBorders:
    ld   a, $FF
    ld   [BORDER_OPEN], a   ; (FillBorders fills them again)
    ld   hl, $D71B
    ld   de, 16
    ld   c, 8
.clearColumn:
    ld   [hl], a
    add  hl, de
    dec  c
    jr   nz, .clearColumn
    ld   hl, $D791
    ld   c, 11
.clearRow:
    ld   [hl+], a
    dec  c
    jr   nz, .clearRow
    ret

; Objects of room a (from its first one, b wide, c rows) -> de (rows 16 apart): from its record when Link changed
; it, else from its map
BorderCopy:
    ld   [B_ROOM], a
    ld   a, e
    ld   [B_DST], a
    ld   a, d
    ld   [B_DST + 1], a
    ld   a, b
    ld   [B_W], a
    ld   a, c
    ld   [B_R], a
    ld   a, [B_ROOM]
    call FindRecord
    jr   nc, .map
    call RecordAddr         ; de = the record: its 80 objects first (10 a row, REC_BANK)
    ld   h, d
    ld   l, e
    ld   a, [B_DST]
    ld   e, a
    ld   a, [B_DST + 1]
    ld   d, a
    ld   a, [B_R]
    ld   c, a
.row:
    ld   a, [B_W]
    ld   b, a
    push hl
    push de
.byte:
    ld   a, REC_BANK
    ldh  [$FF70], a
    ld   a, [hl+]
    ldh  [$FFD9], a
    ld   a, $01
    ldh  [$FF70], a
    ldh  a, [$FFD9]
    ld   [de], a
    inc  de
    dec  b
    jr   nz, .byte
    pop  de
    pop  hl
    ld   a, l
    add  a, 10
    ld   l, a
    jr   nc, .source
    inc  h
.source:
    ld   a, e
    add  a, 16
    ld   e, a
    jr   nc, .destination
    inc  d
.destination:
    dec  c
    jr   nz, .row
    ret
.map:
    ld   a, [B_ROOM]
    call RoomMap
    push af
    ld   hl, ROOM_W * ROOM_H * 2
    add  hl, de
    ld   a, [B_DST]
    ld   e, a
    ld   a, [B_DST + 1]
    ld   d, a
    ld   a, [B_W]
    ld   b, a
    ld   a, 10
    sub  b
    ldh  [$FFD7], a         ; source: rows 10 apart
    ld   a, 16
    sub  b
    ldh  [$FFD8], a         ; destination: 16 apart
    ld   a, [B_R]
    ld   c, a
    pop  af
    jp   FARCOPY

; Once a room is loaded: the animated tiles group of its area (one that shows all of its rooms right), when it is
; not the room's own (AreaAnim: $FF). Only then, so that what the game sets later (events) stays.
AreaAnimation:
    ld   c, $00             ; the side the camera looks to: bit 0 right (CAM_X > 0), bit 1 down (CAM_Y > 0)
    ld   a, [CAM_X]
    and  a
    jr   z, .left
    bit  7, a
    jr   nz, .left
    inc  c
.left:
    ld   a, [CAM_Y]
    and  a
    jr   z, .up
    bit  7, a
    jr   nz, .up
    set  1, c
.up:
    ldh  a, [$FFF6]
    ld   hl, ANIM_ROOM
    cp   [hl]
    jr   nz, .changed
    ld   a, [ANIM_SIDE]
    cp   c
    ret  z
.changed:
    ldh  a, [$FFF6]
    ld   [hl], a
    ld   e, a
    ld   a, c
    ld   [ANIM_SIDE], a
    ld   a, [WORLD]
    ld   d, a
    ld   hl, AreaAnim       ; (world, room, group per side)..., $FF
.look:
    ld   a, [hl+]
    cp   $FF
    ret  z
    cp   d
    jr   nz, .next
    ld   a, [hl]
    cp   e
    jr   nz, .next
    inc  hl
    ld   b, $00
    add  hl, bc
    ld   a, [hl]
    ldh  [$FFA4], a
    ret
.next:
    ld   a, l
    add  a, 5
    ld   l, a
    jr   nc, .look
    inc  h
    jr   .look

; 00:0D5B (bank 0 maps this bank for it), e = an overworld room: a = the tileset to load (TILESET_KEEP: the one
; loaded stays), e = the one loaded (hWorldTileset). A room that uses none of its tileset's tiles (TsKey bit 7) keeps
; an overworld one ($1C-$3E; indoors: $00-$1A), else its own.
TilesetPick:
    ld   d, $00
    ld   hl, TsKey
    add  hl, de
    ldh  a, [$FF94]
    ld   e, a
    ld   a, [hl]
    bit  7, a
    ret  z
    and  $7F
    ld   d, a
    ld   a, e
    cp   $1C
    jr   c, .own
    cp   $40
    jr   nc, .own
    ld   a, $0F             ; TILESET_KEEP
    ret
.own:
    ld   a, d
    ret

; A room change that started this frame: its first states (room, tiles, scroll targets) now, in bank 2 (they
; would take a frame each)
AdvanceTransition:
    ld   a, [$C124]
    and  a
    ret  z
    cp   $04
    ret  nc
    ld   [ADVANCED], a
    ld   a, [$DBAF]         ; wCurrentBank: the bank the game's routines go back to (bank 2's, as callsw does)
    push af
    ld   a, $02
    ld   [$DBAF], a
    call .call
    pop  af
    ld   [$DBAF], a
    ret
.call:
    ld   a, BANK_SELF
    push af
    ld   de, $0973          ; pop af / ld [rSelectROMBank], a / ret
    push de
    ld   hl, ADVANCE
    ld   a, $02
    jp   $3AA6              ; ld [rSelectROMBank], a / jp hl

; The game's room change scrolls 160/128 pixels in 40/32 frames. Between two rooms of the block it is not needed
; (the view does not move): once the new room is loaded and the scroll targets are set (state 4), put the scroll
; one step before its target and Link at the same place in the new room's coordinates (BOUNDS_CODE lets him go a
; little further before the room changes, so he does not land on the edge that changes it back). The game
; finishes the room change (music, entry position...) in the next frame.
QuickRoomChange:
    ld   a, [$C124]
    cp   $04
    ret  nz
    ld   a, [SLOW]
    and  a
    ret  nz
    ; the room next door the view shows? (not when it does not fit, or when the game sent Link elsewhere)
    ld   a, [$C125]
    ld   e, a
    ld   d, $00
    ld   hl, RoomStep
    add  hl, de
    ld   a, [CENTER]
    add  a, [hl]
    ld   b, a
    ldh  a, [$FFF6]
    cp   b
    jr   nz, .slow
    ld   hl, RoomStepIndex
    add  hl, de
    ld   e, [hl]
    ld   hl, OPENB
    add  hl, de
    ld   a, [hl]
    and  a
    jr   nz, .quick
.slow:
    call SlowReload
    call KeepStart
    xor  a
    ld   [ADVANCED], a
    ld   a, $01
    ld   [SLOW], a
    ld   a, [CAM_X]
    ld   [CAM0_X], a
    ld   a, [CAM_Y]
    ld   [CAM0_Y], a
    ret
.quick:
    ; the view has to look towards the new room: the camera's offset from it fits in a byte (a closed corner
    ; can keep it looking the other way)
    ld   a, [$C125]
    add  a, a
    add  a, a
    ld   e, a
    ld   d, $00
    ld   hl, QuickCamRange
    add  hl, de
    ld   c, [hl]            ; CAM_X or CAM_Y
    inc  hl
    ld   b, HIGH(CAM_X)
    ld   a, [bc]
    xor  $80                ; signed -> 0-255
    cp   [hl]
    jr   c, .slow           ; below the range
    inc  hl
    ld   b, a
    ld   a, [hl]
    cp   b
    jr   c, .slow           ; above it
    call QuickViewClosed
    jr   c, .slow
    ld   a, [$C125]         ; wRoomTransitionDirection: right, left, up, down
    add  a, a
    add  a, a
    ld   e, a
    ld   d, $00
    ld   hl, QuickRoomChangeTable
    add  hl, de
    ld   a, [hl+]           ; target scroll (wRoomTransitionTargetScrollX/Y) and its HRAM register
    ld   c, a
    ld   a, [$C12C]
    bit  0, c
    jr   z, .x
    ld   a, [$C12D]
.x:
    add  a, [hl]            ; one step before the target
    inc  hl
    ldh  [c], a
    inc  c
    inc  c                  ; Link's position: hLinkPositionX/Y = scroll register + 2
    ldh  a, [c]
    add  a, [hl]            ; the same place in the new room (the game moves him 3.6 more in the last step)
    ldh  [c], a
    ld   a, [LEDGE]         ; off a ledge down: the game's scroll takes him 8 more over the top row (its hop)
    and  a
    jr   z, .noLedge
    ld   a, [$C125]
    cp   $03
    jr   nz, .noLedge
    ldh  a, [$FF99]
    add  a, 8
    ldh  [$FF99], a
.noLedge:
    ld   a, [DASH_RUN]      ; a run with the boots goes on
    ld   [$C14A], a
    ld   a, [DASH_CHARGE]
    ld   [$C14B], a
    jp   ConvertEntities

; The game's own room change (its scroll) to a room whose entities the camera had loaded (LoadRoomEntitiesHook:
; the game loaded none): the camera's go, the game loads them as it does (the camera starts over after the scroll)
SlowReload:
    ldh  a, [$FFF6]
    call BlockIndex
    ret  c
    call LoadedBit
    and  [hl]
    ret  z
    ld   e, $00             ; the room's live entities
.live:
    ld   d, $00
    ld   hl, $C3E0
    add  hl, de
    ldh  a, [$FFF6]
    cp   [hl]
    jr   nz, .liveNext
    ld   hl, $C3A0
    add  hl, de
    ld   a, [hl]
    cp   $09                ; (Link's things stay)
    jr   c, .liveNext
    ld   hl, $C280
    add  hl, de
    ld   [hl], d
.liveNext:
    inc  e
    ld   a, e
    cp   16
    jr   nz, .live
    ld   a, $04             ; its shadows (PAGE_BANK, PAGES: the room rows)
    ldh  [$FF70], a
    ld   hl, $D000 + $1E0
    ld   c, 32
.page:
    ldh  a, [$FFF6]
    cp   [hl]
    jr   nz, .pageNext
    push hl
    ld   de, $FEA0          ; (the status row: $80 - $1E0)
    add  hl, de
    ld   [hl], $00
    pop  hl
.pageNext:
    inc  l
    ld   a, l
    and  $0F
    jr   nz, .samePage
    ld   de, $300 - 16      ; page 1 -> page 2
    add  hl, de
.samePage:
    dec  c
    jr   nz, .page
    ld   a, $01
    ldh  [$FF70], a
    ld   hl, $37FE          ; LoadRoomEntities (moved a room the way of the change, as the game does)
    jp   CallBank0

; a = a direction (right 0, left 1, up 2, down 3): carry when the view can keep its offset across that axis as the
; game scrolls that way: it can glide (GlideBit), and the new room can look that way (its OpenMask). b = that
; offset. Keeps de (changes hl, c).
KeepBit:
    push af
    call GlideBit
    pop  hl                 ; h: the direction
    ret  nc
    push de
    ld   e, h
    ld   d, $00
    ld   hl, RoomStep
    add  hl, de
    ld   a, [CENTER]
    add  a, [hl]
    ld   l, a               ; the new room
    ld   a, e
    cp   $02
    ld   c, 1 << 1          ; across a scroll right/left: up (bit 1) / down (bit 6); up/down: left 3 / right 4
    ld   d, 1 << 6
    jr   c, .bits
    ld   c, 1 << 3
    ld   d, 1 << 4
.bits:
    bit  7, b
    jr   nz, .side
    ld   c, d
.side:
    ld   a, l
    ld   hl, OpenMask
    add  a, l
    ld   l, a
    jr   nc, .mask
    inc  h
.mask:
    ld   a, [hl]
    pop  de
    and  c
    ret  z
    scf
    ret
; a = a direction (right 0, left 1, up 2, down 3): carry when the view can glide back to the new room as the game
; scrolls that way (GlideEdge of the room Link leaves, on the side the view looks to); b = that offset. Keeps de.
GlideBit:
    ld   hl, GlideEdge
    ld   c, a
    ld   a, [WORLD]
    and  a
    ret  nz
    ld   a, c
    cp   $02
    ld   a, [CAM_Y]
    jr   c, .across
    ld   a, [CAM_X]
.across:
    ld   b, a
    and  a
    jr   nz, .offset
    ld   a, [GLIDE_T]       ; looking straight on: where it goes (EdgeAhead), else nothing to keep
    ld   b, a
.offset:
    ld   a, b
    and  a
    ret  z
    rlca
    cpl
    and  $01                ; 1: the down/right side
    sla  c
    add  a, c
    inc  a
    ld   c, a
    ld   a, $80
.bit:
    rlca
    dec  c
    jr   nz, .bit
    push de
    ld   e, a               ; the bit
    ld   a, [CENTER]        ; the room Link leaves (the window's: hMapRoom can be the new one already)
    add  a, l
    ld   l, a
    jr   nc, .table
    inc  h
.table:
    ld   a, [hl]
    and  e
    pop  de
    ret  z
    scf
    ret

; The game's own room change starts (QuickRoomChange): the view keeps its offset across it when it can (KeepBit),
; the room of the window in that corner gets drawn as the scroll shows it (KeepDraw)
KeepStart:
    xor  a
    ld   [KEEP_MODE], a
    ld   a, [$C125]         ; only into the room next door (not when the game sent Link elsewhere)
    ld   e, a
    ld   d, a
    ld   hl, RoomStep
    add  a, l
    ld   l, a
    jr   nc, .step
    inc  h
.step:
    ld   a, [CENTER]
    add  a, [hl]
    ld   b, a
    ldh  a, [$FFF6]
    cp   b
    ret  nz
    ld   a, d
    call KeepBit
    jr   c, .keep
    ld   a, d               ; it cannot keep it: it glides back as the game scrolls (what shows gets drawn)
    call GlideBit
    ret  nc
    ld   a, $80
    ld   [KEEP_MODE], a
.keep:
    ld   a, b
    ld   [KEEP_CAM], a
    ld   a, [$C125]
    ld   e, a
    ld   d, $00
    ld   hl, KeepCorner     ; the corner: by the direction, + by the side
    add  hl, de
    ld   c, [hl]
    bit  7, b
    jr   nz, .corner
    ld   a, e
    cp   $02
    ld   a, 6               ; below (a scroll right or left)
    jr   c, .side
    ld   a, 2               ; on the right (a scroll up or down)
.side:
    add  a, c
    ld   c, a
.corner:
    ld   a, c
    inc  a
    ld   hl, KEEP_MODE      ; (bit 7: gliding)
    or   [hl]
    ld   [hl], a
    push bc                 ; the new room's animated tiles for the side the view looks to (AreaAnimation)
    push de
    ld   a, [$C125]
    cp   $02
    ld   c, $00
    ld   a, [KEEP_CAM]
    jr   nc, .animX
    bit  7, a
    jr   nz, .anim
    ld   c, $02             ; below (CAM_Y > 0)
    jr   .anim
.animX:
    bit  7, a
    jr   nz, .anim
    ld   c, $01             ; to the right
.anim:
    call AreaAnimation.up
    ld   a, [$C125]         ; a group that shows the rooms the scroll shows, for that scroll (KeepAnim): GLIDE_T
    add  a, a               ; keeps the area's (bit 7) till it ends (MoveCamera does not run, nor EdgeAhead)
    ld   e, a
    ld   a, [KEEP_CAM]
    rlca
    cpl
    and  $01
    add  a, e
    ld   e, a               ; direction * 2 + side
    ld   a, [CENTER]
    ld   d, a
    ld   hl, KeepAnim       ; (room, direction * 2 + side, group)..., $FF
.look:
    ld   a, [hl+]
    cp   $FF
    jr   z, .done
    cp   d
    ld   a, [hl+]
    jr   nz, .next
    cp   e
    jr   nz, .next
    ldh  a, [$FFA4]
    or   $80
    ld   [GLIDE_T], a
    ld   a, [hl]
    ldh  [$FFA4], a
    jr   .done
.next:
    inc  hl
    jr   .look
.done:
    pop  de
    pop  bc
    ld   e, c
    ld   hl, OPENB
    add  hl, de
    ld   [hl], $01
    ; the game's BG origin (wBGOrigin) is the new room's already: the block's too (DrawSegment; .start resets it)
    ld   a, [$C125]
    ld   e, a
    ld   hl, KeepOrigin
    add  hl, de
    ld   a, [hl]
    cp   $02
    ld   hl, ROOM_X0
    jr   c, .origin
    ld   hl, ROOM_Y0
.origin:
    ld   a, e
    ld   e, ROOM_W
    and  a
    jr   z, .add
    ld   e, $100 - ROOM_W
    dec  a
    jr   z, .add
    ld   e, $100 - ROOM_H
    dec  a
    jr   z, .add
    ld   e, ROOM_H
.add:
    ld   a, [hl]
    add  a, e
    ld   [hl], a
    ret

; a = how far the game's scroll went (pixels): the columns (a scroll right/left) or rows (up/down) of the corner
; room the view shows by now get drawn (block coordinates: the old room at 20-39, 16-31)
KeepDraw:
    ld   d, a
    ; the game's column/row of the scroll (UpdateBGRegion) is at the start of both draw buffers without their size
    ; (the size can be an older command's, the game writes over it): after it, not over it
    ld   hl, $D600
    call .after
    ld   hl, $DC90
    call .after
    ld   a, [$C125]
    and  a
    jr   z, .right
    dec  a
    jr   z, .left
    dec  a
    jr   z, .up
    ld   a, [CAM_Y]         ; down: rows to (128 + CAM_Y + done + 127) / 8
    ld   bc, 255
    call .need
    cp   MAP_H
    jr   c, .downNeed
    ld   a, MAP_H - 1
.downNeed:
    ld   e, a
.downLoop:
    ld   a, [DRAWN_B]
    cp   e
    ret  nc
    inc  a
    call .row
    ret  nc
    ld   hl, DRAWN_B
    inc  [hl]
    jr   .downLoop
.up:
    ld   a, 128             ; up: rows from (128 + CAM_Y - done) / 8
    sub  d
    ld   c, a
    ld   b, $00
    ld   d, b
    ld   a, [CAM_Y]
    call .need
    ld   e, a
.upLoop:
    ld   a, [DRAWN_T]
    cp   e
    ret  z
    ret  c
    dec  a
    call .row
    ret  nc
    ld   hl, DRAWN_T
    dec  [hl]
    jr   .upLoop
.right:
    ld   a, [CAM_X]         ; right: columns to (160 + CAM_X + done + 159) / 8
    ld   bc, 319
    call .need
    cp   MAP_W
    jr   c, .rightNeed
    ld   a, MAP_W - 1
.rightNeed:
    ld   e, a
.rightLoop:
    ld   a, [DRAWN_R]
    cp   e
    ret  nc
    inc  a
    call .column
    ret  nc
    ld   hl, DRAWN_R
    inc  [hl]
    jr   .rightLoop
.left:
    ld   a, 160             ; left: columns from (160 + CAM_X - done) / 8
    sub  d
    ld   c, a
    ld   b, $00
    ld   d, b
    ld   a, [CAM_X]
    call .need
    ld   e, a
.leftLoop:
    ld   a, [DRAWN_L]
    cp   e
    ret  z
    ret  c
    dec  a
    call .column
    ret  nc
    ld   hl, DRAWN_L
    dec  [hl]
    jr   .leftLoop
; hl = a draw buffer's size: $17 when the game's command is in it (3 + 20 tiles, $13/$93, the end at $17)
.after:
    push hl
    inc  hl
    ld   a, [hl+]
    and  a
    jr   z, .notGame
    inc  hl
    ld   a, [hl]
    and  $7F
    cp   $13
    jr   nz, .notGame
    ld   bc, $17 - 2        ; (keeps d)
    add  hl, bc
    ld   a, [hl]
    and  a
    jr   nz, .notGame
    pop  hl
    ld   [hl], $17
    ret
.notGame:
    pop  hl
    ret
; a = a signed offset: a = (bc + a + d) / 8 (keeps de)
.need:
    ld   l, a
    ld   h, $00
    bit  7, a
    jr   z, .positive
    dec  h
.positive:
    add  hl, bc
    ld   c, d
    ld   b, $00
    add  hl, bc
    srl  h
    rr   l
    srl  h
    rr   l
    srl  h
    rr   l
    ld   a, l
    ret
; block column a, in the corner room's rows only (DrawColumn); carry: done. Keeps e.
.column:
    ld   c, a
    ld   a, [DRAWN_T]
    ld   b, a
    ld   a, [DRAWN_B]
    push af
    push bc
    ld   a, [KEEP_CAM]
    bit  7, a
    jr   z, .rowsBelow
    ld   a, ROOM_H - 1
    ld   [DRAWN_B], a
    jr   .drawColumn
.rowsBelow:
    ld   a, ROOM_H * 2
    ld   [DRAWN_T], a
.drawColumn:
    ld   a, c
    push de
    call DrawColumn
    pop  de
    sbc  a, a
    ld   c, a
    pop  hl                 ; (h: DRAWN_T)
    ld   a, h
    ld   [DRAWN_T], a
    pop  af
    ld   [DRAWN_B], a
    ld   a, c
    rla
    ret
; block row a, in the corner room's columns only (DrawRow); carry: done. Keeps e.
.row:
    ld   c, a
    ld   a, [DRAWN_L]
    ld   b, a
    ld   a, [DRAWN_R]
    push af
    push bc
    ld   a, [KEEP_CAM]
    bit  7, a
    jr   z, .columnsRight
    ld   a, ROOM_W - 1
    ld   [DRAWN_R], a
    jr   .drawRow
.columnsRight:
    ld   a, ROOM_W * 2
    ld   [DRAWN_L], a
.drawRow:
    ld   a, c
    push de
    call DrawRow
    pop  de
    sbc  a, a
    ld   c, a
    pop  hl
    ld   a, h
    ld   [DRAWN_L], a
    pop  af
    ld   [DRAWN_R], a
    ld   a, c
    rla
    ret

; The camera starts over after a scroll that kept the view's offset (.start): that offset, and the rows/columns of
; the room next to the new one there are drawn (KeepDraw)
KeepEnd:
    ld   a, [KEEP_MODE]
    ld   b, a
    xor  a
    ld   [KEEP_MODE], a
    bit  7, b
    ret  nz                 ; it glided back: the view is the room's
    ld   a, [$C125]
    cp   $02
    ld   a, [KEEP_CAM]
    jr   nc, .vertical
    ld   [CAM_Y], a
    bit  7, a
    jr   z, .below
    sra  a
    sra  a
    sra  a
    add  a, ROOM_H
    ld   [DRAWN_T], a
    ret
.below:
    add  a, 7
    sra  a
    sra  a
    sra  a
    add  a, ROOM_H * 2 - 1
    ld   [DRAWN_B], a
    ret
.vertical:
    ld   [CAM_X], a
    bit  7, a
    jr   z, .right
    sra  a
    sra  a
    sra  a
    add  a, ROOM_W
    ld   [DRAWN_L], a
    ret
.right:
    add  a, 7
    sra  a
    sra  a
    sra  a
    add  a, ROOM_W * 2 - 1
    ld   [DRAWN_R], a
    ret

SideStep:                   ; by the window index of a side: the room there
    db   0, $F0, 0, $FF, 0, $01, 0, $10
KeepDir:                    ; EdgeAhead's side index -> direction
    db   0, 2, 0, 1, 0, 0, 0, 3
KeepCorner:                 ; per direction: the corner's column (a scroll right/left) or row * 3 (up/down)
    db   2, 0, 0, 6
KeepOrigin:                 ; per direction: (the axis: below 2 X)
    db   0, 1, 2, 3

; The game's own room change: CAM = CAM0 * (scroll left to go) / (whole scroll), so that the view goes from where
; it was to the new room as the game scrolls (the camera is 0 when the scroll ends)
SlowCamera:
    ld   a, [$C125]         ; wRoomTransitionDirection: right, left, up, down
    ld   e, a
    cp   $02
    ld   c, 160
    ld   a, [$C12C]         ; wRoomTransitionTargetScrollX
    ld   hl, $FF96
    jr   c, .axis
    ld   c, 128
    ld   a, [$C12D]         ; wRoomTransitionTargetScrollY
    ld   hl, $FF97
.axis:
    ld   b, a
    ld   a, e
    and  a
    jr   z, .increasing
    cp   $03
    jr   z, .increasing
    ld   a, [hl]            ; left, up: the scroll goes down to the target
    sub  b
    jr   .left
.increasing:
    ld   a, b
    sub  [hl]
.left:
    cp   c
    jr   c, .inRange
    ld   a, c               ; (not started, or beyond)
.inRange:
    ld   b, a               ; scroll left to go
    ld   a, [CAM0_X]
    call ScaleOffset
    ld   [CAM_X], a
    ld   a, [CAM0_Y]
    call ScaleOffset
    ld   [CAM_Y], a
    ld   a, [KEEP_MODE]     ; keeping the offset across the scroll: it stays, what comes into view gets drawn
    and  a
    ret  z
    bit  7, a
    jr   nz, .keepDraw      ; gliding back: as scaled
    ld   a, [$C125]
    cp   $02
    ld   a, [KEEP_CAM]
    jr   nc, .keepX
    ld   [CAM_Y], a
    jr   .keepDraw
.keepX:
    ld   [CAM_X], a
.keepDraw:
    ld   a, c
    sub  b
    jp   KeepDraw
; a = a signed offset: a * b / c (signed), keeps b, c
ScaleOffset:
    push bc
    bit  7, a
    push af
    jr   z, .positive
    cpl
    inc  a
.positive:
    ld   e, a
    ld   d, $00
    ld   hl, $0000
    ld   a, b
.mul:
    and  a
    jr   z, .div
    srl  a
    jr   nc, .noAdd
    add  hl, de
.noAdd:
    sla  e
    rl   d
    jr   .mul
.div:
    ld   b, $FF
.sub:
    inc  b
    ld   a, l
    sub  c
    ld   l, a
    ld   a, h
    sbc  $00
    ld   h, a
    jr   nc, .sub
    pop  af
    ld   a, b
    jr   z, .done
    cpl
    inc  a
.done:
    pop  bc
    ret

RoomStep:                   ; the room next door: right, left, up, down
    db   $01, $FF, $F0, $10
RoomStepIndex:              ; its window index
    db   5, 3, 1, 7
QuickCamRange:              ; the camera byte and its range (+$80) that works: right >= 32, left <= -33, up <= -1, down >= 0
    db   LOW(CAM_X), $80 + 32, $FF, 0
    db   LOW(CAM_X), $00, $80 - 33, 0
    db   LOW(CAM_Y), $00, $80 - 1, 0
    db   LOW(CAM_Y), $80, $FF, 0
OldRoomX:
    db   160, 256 - 160, 0, 0
OldRoomY:
    db   0, 0, 128, 128
QuickRoomChangeTable:
    db   $96, $FC, 256 - (160 - 4), 0      ; right
    db   $96, $04, 160 - 4, 0              ; left
    db   $97, $04, 128 - 4, 0              ; up
    db   $97, $FC, 256 - (128 - 4), 0      ; down

ApplyLocked:
    call LockedCamera
    ld   a, [SLOW]
    and  a
    jp   nz, ApplyCamera
    ld   a, [$C124]
    cp   $04
    jp   nz, ApplyCamera
    ; a quick room change's frame: the sprites were drawn by an entity loop that ran in the old room
    ; (HOME_ROOM: the room change started after it) or in the new one; the background, Link (drawn in the VBlank
    ; interrupt) and the view go by the scroll, a step short of its target (QuickRoomChange). The sprites go by
    ; the target in the new room's coordinates (the view the next frame has: the entities are where they are
    ; in their rooms), or in the old room's: a room further
    ld   a, [$C12C]         ; wRoomTransitionTargetScrollX/Y
    ld   b, a
    ldh  a, [$FF96]
    sub  b
    ld   d, a               ; the step to come, X
    ld   a, [$C12D]
    ld   b, a
    ldh  a, [$FF97]
    sub  b
    ld   e, a
    ld   a, [HOME_ROOM]
    ld   b, a
    ldh  a, [$FFF6]
    cp   b
    jr   z, .sprites
    ld   a, [$C125]         ; direction: right, left, up, down
    ld   c, a
    ld   b, $00
    ld   hl, OldRoomX
    add  hl, bc
    ld   a, [hl]
    add  a, d
    ld   d, a
    ld   hl, OldRoomY
    add  hl, bc
    ld   a, [hl]
    add  a, e
    ld   e, a
.sprites:
    push de
    ld   hl, CAM_X
    ld   a, [hl]
    add  a, d
    ld   [hl+], a
    ld   a, [hl]
    add  a, e
    ld   [hl], a
    call ApplyCamera
    pop  de
    ld   hl, CAM_X
    ld   a, [hl]
    sub  d
    ld   [hl+], a
    ld   [$C1BF], a         ; wScrollXOffset
    ld   a, [hl]
    sub  e
    ld   [hl], a
    ld   [$C156], a         ; wScreenShakeVertical
    ld   hl, $C13C          ; Link's offsets (ApplyCamera)
    ld   a, [hl]
    add  a, d
    ld   [hl], a
    ld   hl, $C13B
    ld   a, [hl]
    add  a, e
    ld   [hl], a
    jp   CameraBias         ; the next frame's entity loop: by the view

LockedCamera:
    ld   a, [LOCK_X]
    ld   hl, $FF96
    sub  [hl]
    ld   [CAM_X], a
    ld   a, [LOCK_Y]
    ld   hl, $FF97
    sub  [hl]
    ld   [CAM_Y], a
    ret

CameraOff:
    ld   a, [ACTIVE]
    and  a
    ret  z
    cp   $02                ; leaving the block in a transition: keep the view until it is done
    jr   nz, .off
    ld   a, [$C124]
    and  a
    jp   nz, ApplyLocked
.off:
CameraReset:
    call ClearRecords       ; the game changes rooms its own way: rooms grow back
    call ResetEntities
    call DropNeighbours
    xor  a
    ld   [ACTIVE], a
    ld   [CAM_X], a
    ld   [CAM_Y], a
    ld   [$C1BF], a         ; wScrollXOffset
    ld   [$C156], a         ; wScreenShakeVertical
    ret

; Move the camera towards Link (4 pixels a frame at most), and draw the column/row of the neighbouring rooms
; that comes into view (one a frame). With a text box open the camera goes back to the room (the game draws
; the box in the room's place), fast: the room itself is always drawn.
MoveCamera:
    ld   a, [CAM_X]
    ld   [OLD_X], a
    ld   a, [CAM_Y]
    ld   [OLD_Y], a
    ld   a, $04
    ld   [STEP], a
    ld   a, [$C19F]         ; wDialogState
    and  a
    jr   z, .noDialog
    ld   a, $10
    ld   [STEP], a
    ld   b, $00
    ld   hl, CAM_X
    call StepTowards
    ld   b, $00
    ld   hl, CAM_Y
    call StepTowards
    jp   .moved
.noDialog:
    ; target X = Link X - 80, Y = Link Y - 72: the view is centred on Link (0 on a side without a room that fits
    ; in the view: it stops at that edge, and the game scrolls to that room itself)
    ldh  a, [$FF98]
    ld   hl, PREV_LX
    sub  [hl]
    ld   [MOVE_X], a
    ldh  a, [$FF98]
    sub  80
    ld   de, (3 << 8) | 5   ; window index of the room on the left, on the right
    call Target
    ld   [TX], a
    ldh  a, [$FF99]
    ld   hl, PREV_LY
    sub  [hl]
    ld   [MOVE_Y], a
    ldh  a, [$FF99]
    sub  72
    ld   de, (1 << 8) | 7   ; up, down
    call Target
    ld   [TY], a
    ldh  a, [$FF98]
    ld   [PREV_LX], a
    ldh  a, [$FF99]
    ld   [PREV_LY], a
    call EdgeAhead
    ld   a, [TY]
    ; looking into a corner: the room there must fit too, or the smaller move goes
    and  a
    jr   z, .targets
    ld   b, a
    ld   a, [TX]
    and  a
    jr   z, .targets
    ld   c, a
    xor  a                  ; corner index: up-left 0, up-right 2, down-left 6, down-right 8
    bit  7, b
    jr   nz, .up
    ld   a, 6
.up:
    bit  7, c
    jr   nz, .left
    add  a, 2
.left:
    ld   e, a
    ld   d, $00
    ld   hl, OPENB
    add  hl, de
    ld   a, [hl]
    and  a
    jr   nz, .targets
    ; the axis on which Link walks towards the side it looks at goes on, before one he stands still on, before one
    ; he walks away from it on: the other goes back (0 towards, 1 still, 2 away)
    ld   a, [MOVE_Y]
    ld   d, $01
    and  a
    jr   z, .yStill
    xor  b
    rlca
    and  $01
    add  a, a
    ld   d, a
.yStill:
    ld   a, [MOVE_X]
    ld   e, $01
    and  a
    jr   z, .xStill
    xor  c
    rlca
    and  $01
    add  a, a
    ld   e, a
.xStill:
    ld   a, d
    cp   e
    jr   c, .keepY
    jr   nz, .noVertical
.stillOrBoth:
    ; the camera already looks along one side: that stays, the other waits
    ld   a, [CAM_X]
    and  a
    jr   z, .camXZero
    xor  c
    bit  7, a
    jr   z, .noVertical     ; same side as TX
.camXZero:
    ld   a, [CAM_Y]
    and  a
    jr   z, .smaller
    xor  b
    bit  7, a
    jr   z, .keepY          ; same side as TY
.smaller:
    ld   a, b               ; |TY| < |TX|: no vertical move, else no horizontal one
    bit  7, a
    jr   z, .absY
    cpl
    inc  a
.absY:
    ld   e, a
    ld   a, c
    bit  7, a
    jr   z, .absX
    cpl
    inc  a
.absX:
    cp   e
    jr   c, .keepY
.noVertical:
    xor  a
    ld   [TY], a
    jr   .targets
.keepY:
    xor  a
    ld   [TX], a
.targets:
    ld   a, [TX]
    ld   b, a
    ld   hl, CAM_X
    call StepTowards
    ld   a, [TY]
    ld   b, a
    ld   hl, CAM_Y
    call StepTowards
.moved:
    call CornerClamp

    ; Columns: left = ROOM_X0 + (CAM_X >> 3), right = ROOM_X0 + ((CAM_X + 159) >> 3)
    ld   a, [CAM_X]
    sra  a
    sra  a
    sra  a
    ld   hl, ROOM_X0
    add  a, [hl]
    ld   d, a               ; new left
    ld   a, [CAM_X]
    add  a, 159
    srl  a
    srl  a
    srl  a
    add  a, [hl]
    ld   e, a               ; new right
    ld   a, [DRAWN_L]
    cp   d
    ld   a, d               ; new column on the left
    jr   z, .leftSame
    jr   nc, .newColumn
.leftSame:
    ld   a, [DRAWN_R]
    cp   e
    ld   a, e               ; new column on the right
    jr   c, .newColumn
    call .storeColumns
    jr   .rows
.newColumn:
    call DrawColumn
    jr   nc, .columnFailed
    call .storeColumns
    jr   .columnDone
.storeColumns:
    ld   a, d
    ld   [DRAWN_L], a
    ld   a, e
    ld   [DRAWN_R], a
    ret
.columnFailed:
    ld   a, [OLD_X]
    ld   [CAM_X], a
.columnDone:
    ; a column was drawn (or not): the vertical move goes on unless it needs a new row (that waits for the next
    ; frame: one draw a frame)
    ld   a, $01
    ld   [ROW_LATER], a
    call .rows
    xor  a
    ld   [ROW_LATER], a
    ret

.rows:
    ld   a, [CAM_Y]
    sra  a
    sra  a
    sra  a
    ld   hl, ROOM_Y0
    add  a, [hl]
    ld   d, a               ; new top
    ld   a, [CAM_Y]
    add  a, 127
    srl  a
    srl  a
    srl  a
    add  a, [hl]
    ld   e, a               ; new bottom
    ld   a, [DRAWN_T]
    cp   d
    jr   z, .topSame
    jr   c, .topSame
    ld   a, [ROW_LATER]
    and  a
    jr   nz, .rowFailed
    ld   a, d
    call DrawRow
    jr   nc, .rowFailed
    jr   .rowDone
.topSame:
    ld   a, [DRAWN_B]
    cp   e
    jr   nc, .rowDone
    ld   a, [ROW_LATER]
    and  a
    jr   nz, .rowFailed
    ld   a, e
    call DrawRow
    jr   nc, .rowFailed
.rowDone:
    ld   a, d
    ld   [DRAWN_T], a
    ld   a, e
    ld   [DRAWN_B], a
    ret
.rowFailed:
    ld   a, [OLD_Y]
    ld   [CAM_Y], a
    ret

; The view never shows a closed corner of an area that is not a rectangle (AREA_UNIONS): when it would, the
; smaller of the two offsets goes (the one that just started to grow, as the other goes back)
CornerClamp:
    ld   a, [CAM_X]
    and  a
    ret  z
    ld   b, a
    ld   a, [CAM_Y]
    and  a
    ret  z
    ld   c, a
    xor  a                  ; corner index: up-left 0, up-right 2, down-left 6, down-right 8
    bit  7, c
    jr   nz, .up
    ld   a, 6
.up:
    bit  7, b
    jr   nz, .left
    add  a, 2
.left:
    ld   e, a
    ld   d, $00
    ld   hl, OPENB
    add  hl, de
    ld   a, [hl]
    and  a
    ret  nz
    ld   a, b
    bit  7, a
    jr   z, .xPositive
    cpl
    inc  a
.xPositive:
    ld   d, a
    ld   a, c
    bit  7, a
    jr   z, .yPositive
    cpl
    inc  a
.yPositive:
    cp   d
    ld   hl, CAM_Y
    jr   c, .zero
    ld   hl, CAM_X
.zero:
    ld   [hl], $00
    ret

; Link walks towards a side whose room does not fit in the view (the game will scroll there itself): in the last
; 40 pixels the other axis goes back to the room, so that the game's scroll starts from a view of the room only
; (during the scroll the game copies the new room a line a frame, in the frames the draw buffers are empty: the
; side strip of the new room could not be drawn). It stays so while Link stands still or gets nudged along a wall,
; until he walks away from that side, or along it for 16 frames.
EdgeAhead:
    ld   a, [MOVE_X]
    ld   b, a
    ld   a, [MOVE_Y]
    ld   c, a
    ldh  a, [$FF98]
    ld   d, a
    ld   e, $00             ; bit 0, EDGE_TX: left/right
    call .axis
    ld   a, c
    ld   c, b
    ld   b, a
    ldh  a, [$FF99]
    ld   d, a
    ld   e, $01             ; bit 1, EDGE_TY: up/down
    call .axis
    ; the other axis goes back to the room as he nears that side's exit: by his distance to it, in the last 36
    ; pixels (the view gets there as he does, not all at once)
    ld   hl, EDGE
    bit  0, [hl]
    jr   z, .noX
    ldh  a, [$FF98]         ; left/right: exits at X < 4 / >= 156
    cp   80
    jr   c, .left
    ld   b, a
    ld   a, 156
    sub  b
    jr   .xDistance
.left:
    sub  4
.xDistance:
    ld   hl, TY
    call .scaleTarget
.noX:
    ld   hl, EDGE
    bit  1, [hl]
    ret  z
    ldh  a, [$FF99]         ; up/down: exits at Y < 12 / >= 132
    cp   72
    jr   c, .up
    ld   b, a
    ld   a, 132
    sub  b
    jr   .yDistance
.up:
    sub  12
.yDistance:
    ld   hl, TX
; [hl] = [hl] * a / 36 (a: Link's distance to the exit, 0-36)
.scaleTarget:
    bit  7, a
    jr   z, .notBelow
    xor  a
.notBelow:
    cp   36
    jr   c, .inZone
    ld   a, 36
.inZone:
    ld   b, a
    ld   c, 36
    ld   a, [hl]
    push hl
    call ScaleOffset
    pop  hl
    ld   [hl], a
    ret
; b = the move along the axis, c = across, d = Link's position on it, e = 0 (X) / 1 (Y). Keeps bc.
.axis:
    ld   a, b
    and  a
    jr   nz, .moving
    ld   a, c
    and  a
    ret  z                  ; standing still: as it was
    ld   hl, EDGE_TX        ; walking across: 16 frames, then that side is let go
    ld   a, l
    add  a, e
    ld   l, a
    inc  [hl]
    ld   a, [hl]
    cp   16
    ret  c
    jp   .clear
.moving:
    ; towards a side in its last 40 pixels (X: < 40 / >= 120, Y: < 48 / >= 96)?
    bit  7, b
    jr   nz, .negative
    ld   a, e
    and  a
    ld   a, 160 - 40
    jr   z, .positiveLimit
    ld   a, 136 - 40
.positiveLimit:
    ld   l, a
    ld   a, d
    cp   l
    jp   c, .clear
    ld   a, e
    and  a
    ld   a, 5               ; right
    jr   z, .side
    ld   a, 7               ; down
    jr   .side
.negative:
    ld   a, e
    and  a
    ld   a, 40
    jr   z, .negativeLimit
    ld   a, 8 + 40
.negativeLimit:
    ld   l, a
    ld   a, d
    cp   l
    jp   nc, .clear
    ld   a, e
    and  a
    ld   a, 3               ; left
    jr   z, .side
    ld   a, 1               ; up
.side:
    push de
    ld   e, a
    ld   d, $00
    ld   hl, OPENB
    add  hl, de
    ld   a, [hl]
    and  a
    jr   z, .closedSide
    ; that room fits, but the view looks along the other axis towards a closed corner (an area that is not a
    ; rectangle, AREA_UNIONS), or that room cannot look that way (its side there is another area's): as from a
    ; closed side, the other axis goes back (the room change is quick then, the view level with that room)
    push bc
    ld   a, e
    cp   3
    jr   z, .horizontal
    cp   5
    jr   z, .horizontal
    ld   a, [CAM_X]         ; up 1 / down 7: corner -1 / +1, its side left (bit 3) / right (bit 4)
    ld   bc, ($FF << 8) | (1 << 3)
    bit  7, a
    jr   nz, .across
    ld   bc, ($01 << 8) | (1 << 4)
    jr   .across
.horizontal:
    ld   a, [CAM_Y]         ; left 3 / right 5: corner -3 / +3, its side up (bit 1) / down (bit 6)
    ld   bc, ($FD << 8) | (1 << 1)
    bit  7, a
    jr   nz, .across
    ld   bc, ($03 << 8) | (1 << 6)
.across:
    and  a
    jr   z, .noExitBC       ; looking straight on
    ld   a, e
    add  a, b
    add  a, LOW(OPENB)
    ld   l, a
    ld   h, HIGH(OPENB)
    ld   a, [hl]
    and  a
    jr   z, .exitBC         ; the corner does not fit
    ld   a, [WORLD]
    and  a
    jr   nz, .noExitBC
    ld   hl, SideStep       ; that room: hMapRoom + -16, -1, +1, +16 (by the side 1, 3, 5, 7)
    ld   a, e
    add  a, l
    ld   l, a
    jr   nc, .step
    inc  h
.step:
    ldh  a, [$FFF6]
    add  a, [hl]
    add  a, LOW(OpenMask)
    ld   l, a
    ld   a, HIGH(OpenMask)
    adc  a, $00
    ld   h, a
    ld   a, [hl]
    and  c
    jr   z, .exitBC
.noExitBC:
    pop  bc                 ; heading for a room that fits: the other axis no longer goes back for a closed side
    xor  a                  ; (the view has to look into that room for a quick change)
    ld   [EDGE], a
    jr   .noExit
.exitBC:
    pop  bc
    jr   .exit
.closedSide:
    push bc                 ; the game will scroll that way: the view keeps the other axis when the rooms on that
    ld   hl, KeepDir        ; side fit with the new one (KeepEdge, GlideEdge: KeepDraw draws them as it scrolls)
    add  hl, de
    ld   a, [hl]
    push af
    cp   $02                ; where the view goes across (TY for a scroll right/left, TX up/down)
    ld   a, [TY]
    jr   c, .target
    ld   a, [TX]
.target:
    ld   [GLIDE_T], a
    pop  af
    call GlideBit           ; (keeping it: gliding too)
    push af
    xor  a
    ld   [GLIDE_T], a
    pop  af
    pop  bc
    jp   c, .noExit
    ld   a, [WORLD]
    and  a
    jr   nz, .exit          ; indoors: any side
    srl  e                  ; can Link leave the room that way? (ExitMask: bit = window index >> 1)
    inc  e
    ld   a, $80
.bit:
    rlca
    dec  e
    jr   nz, .bit
    ld   e, a
    ldh  a, [$FFF6]
    ld   hl, ExitMask
    add  a, l
    ld   l, a
    jr   nc, .noCarry
    inc  h
.noCarry:
    ld   a, [hl]
    and  e
    jr   nz, .exit
.noExit:
    pop  de
    jp   .clear
.exit:
    pop  de
    ld   hl, EDGE_TX        ; that side is closed: the other axis goes back to the room
    ld   a, l
    add  a, e
    ld   l, a
    ld   [hl], $00
    ld   a, e
    inc  a
    ld   hl, EDGE
    or   [hl]
    ld   [hl], a
    ret
.clear:
    ld   a, e
    inc  a
    cpl
    ld   hl, EDGE
    and  [hl]
    ld   [hl], a
    ret

; a = WORLD (1-4), de = a room (low byte): its OpenMask indoors (SlotOpen of its first slot; 0: none). Keeps bc.
IndoorOpen:
    ld   hl, IndoorSlot
    dec  a
    add  a, h
    ld   h, a
    add  hl, de
    ld   a, [hl]
    cp   $FF
    jr   z, .none
    ld   e, a
    ld   d, $00
    ld   hl, SlotOpen
    add  hl, de
    ld   a, [hl]
    ret
.none:
    xor  a
    ret

; a = a target offset, d/e = window index of the room before/after: a, or 0 when that room is not in the view
Target:
    ld   b, a
    bit  7, a
    ld   a, d
    jr   nz, .side
    ld   a, e
.side:
    ld   e, a
    ld   d, $00
    ld   hl, OPENB
    add  hl, de
    ld   a, [hl]
    and  a
    ld   a, b
    ret  nz
    xor  a
    ret

; [hl] moves towards b by STEP at most (signed)
StepTowards:
    ld   a, b
    sub  [hl]               ; difference (signed, small)
    ret  z
    ld   c, a
    ld   a, [STEP]
    ld   d, a
    bit  7, c
    jr   nz, .negative
    ld   a, c
    cp   d
    jr   c, .add
    ld   a, d
    jr   .add
.negative:
    ld   a, c
    cpl
    inc  a                  ; distance
    cp   d
    ld   a, c
    jr   c, .add
    ld   a, d
    cpl
    inc  a                  ; -STEP
.add:
    add  a, [hl]
    ld   [hl], a
    ret

; Draw block column a, rows DRAWN_T..DRAWN_B (the current room too: after a quick room change the game does
; not draw it). Carry set when done.
DrawColumn:
    push de
    cp   MAP_W
    jr   nc, .skip          ; outside the block: nothing to draw
    ld   [SEG_C], a
    ld   a, $80
    ld   [SEG_MODE], a
    call CheckSpace
    jr   nc, .full
    ld   a, [DRAWN_T]
    ld   b, a
    ld   a, [DRAWN_B]
.draw:
    call DrawSegmentRange
.skip:
    pop  de
    scf
    ret
.full:
    pop  de
    and  a
    ret

; Draw block row a, columns DRAWN_L..DRAWN_R. Carry set when done.
DrawRow:
    push de
    cp   MAP_H
    jr   nc, DrawColumn.skip
    ld   [SEG_R], a
    xor  a
    ld   [SEG_MODE], a
    call CheckSpace
    jr   nc, DrawColumn.full
    ld   a, [DRAWN_L]
    ld   b, a
    ld   a, [DRAWN_R]
    jr   DrawColumn.draw

; Room in both draw command buffers for a column or row (split up to 4 times: BG wrap, rooms)? Carry set when
; there is.
CheckSpace:
    ld   a, [KEEP_MODE]     ; KeepDraw: the corner's strip (11 tiles at most, split once), after the game's own
    and  a
    jr   z, .free
    ld   a, [$DC90]
    cp   $2C - 18
    ret  nc
    ld   a, [$D600]
    cp   $F4 - 18
    ret
.free:
    ld   a, [$DC90]         ; wDrawCommandsVRAM1Size
    cp   $2C - 21 - 12
    ret  nc                 ; no carry: full
    ld   a, [$D600]         ; wDrawCommandsSize
    cp   $F4 - 21 - 12
    ret

; Draw from b to a (block rows for a column, columns for a row), clipped to the block. Nothing when a < b.
DrawSegmentRange:
    ; a = last, b = first: clip last to the block, first to 0 (b is never negative: block coordinates)
    ld   c, a
    bit  7, c
    ret  nz                 ; last < 0
    ld   a, [SEG_MODE]
    and  a
    ld   a, MAP_W - 1
    jr   z, .clipRow
    ld   a, MAP_H - 1
.clipRow:
    cp   c
    jr   nc, .clipped
    ld   c, a
.clipped:
    ld   a, c
    sub  b
    ret  c                  ; empty
    inc  a
    ld   [SEG_N], a
    ld   a, [SEG_MODE]
    and  a
    jr   z, .row
    ld   a, b
    ld   [SEG_R], a
    jr   DrawSegment
.row:
    ld   a, b
    ld   [SEG_C], a
    ; fall through

; Draw SEG_N tiles from block (SEG_C, SEG_R) along SEG_MODE, split where the BG map wraps
DrawSegment:
    ; BG position of the start: room origin in the BG map + offset from the room origin
    ld   a, [$C12F]         ; wBGOriginLow
    and  $1F
    ld   hl, ROOM_X0
    sub  [hl]
    ld   hl, SEG_C
    add  a, [hl]
    and  $1F
    ld   [BG_X], a
    ld   a, [$C12F]
    ld   b, a
    ld   a, [$C12E]         ; wBGOriginHigh
    and  $03
    ld   c, a
    ; origin row = (high << 3) | (low >> 5)
    ld   a, b
    swap a
    srl  a
    and  $07
    ld   b, a
    ld   a, c
    add  a, a
    add  a, a
    add  a, a
    or   b
    ld   hl, ROOM_Y0
    sub  [hl]
    ld   hl, SEG_R
    add  a, [hl]
    and  $1F
    ld   [BG_Y], a
    ; tiles before the wrap: 32 - position along the direction
    ld   a, [SEG_MODE]
    and  a
    ld   a, [BG_X]
    jr   z, .alongRow
    ld   a, [BG_Y]
.alongRow:
    ld   b, a
    ld   a, 32
    sub  b
    ld   b, a
    ld   a, [SEG_N]
    cp   b
    jr   c, .noWrap
    jr   z, .noWrap
    ; first part
    ld   c, a               ; total
    ld   a, b
    ld   [SEG_N], a
    push bc
    call EmitCommands
    pop  bc
    ; second part, from position 0
    ld   a, c
    sub  b
    ld   [SEG_N], a
    ld   a, [SEG_MODE]
    and  a
    jr   z, .wrapRow
    ld   a, [SEG_R]
    add  a, b
    ld   [SEG_R], a
    xor  a
    ld   [BG_Y], a
    jr   EmitCommands
.wrapRow:
    ld   a, [SEG_C]
    add  a, b
    ld   [SEG_C], a
    xor  a
    ld   [BG_X], a
    jr   EmitCommands
.noWrap:
    ; fall through

; Draw SEG_N tiles from window (SEG_C, SEG_R) to BG (BG_X, BG_Y) along SEG_MODE (no BG wrap in between): one
; command to each draw buffer per room crossed. Rooms that do not fit in the view are left alone.
EmitCommands:
    ld   a, [SEG_C]
    ld   [P_C], a
    ld   a, [SEG_R]
    ld   [P_R], a
    ld   a, [SEG_N]
    ld   [P_N], a
    ld   a, [BG_X]
    ld   [P_BX], a
    ld   a, [BG_Y]
    ld   [P_BY], a
.part:
    ; the window room of the first tile, and the tile in it
    ld   a, [P_C]
    ld   b, $00
.col:
    cp   ROOM_W
    jr   c, .colDone
    sub  ROOM_W
    inc  b
    jr   .col
.colDone:
    ld   [LOC_X], a
    ld   a, [P_R]
    ld   c, $00
.row:
    cp   ROOM_H
    jr   c, .rowDone
    sub  ROOM_H
    inc  c
    jr   .row
.rowDone:
    ld   [LOC_Y], a
    ld   a, c
    add  a, a
    add  a, c
    add  a, b
    ld   c, a               ; window index
    ; how many tiles in that room
    ld   a, [SEG_MODE]
    and  a
    jr   z, .alongRow
    ld   a, [LOC_Y]
    ld   b, a
    ld   a, ROOM_H
    jr   .space
.alongRow:
    ld   a, [LOC_X]
    ld   b, a
    ld   a, ROOM_W
.space:
    sub  b
    ld   b, a
    ld   a, [P_N]
    cp   b
    jr   c, .fits
    ld   a, b
.fits:
    ld   [PART_N], a
    ld   b, $00
    ld   hl, OPENB
    add  hl, bc
    ld   a, [hl]
    and  a
    jr   z, .skip
    ld   hl, WINROOMS
    add  hl, bc
    ld   a, [hl]
    call EmitRoomPart
.skip:
    ld   a, [PART_N]
    ld   b, a
    ld   a, [P_N]
    sub  b
    ret  z
    ld   [P_N], a
    ld   a, [SEG_MODE]
    and  a
    jr   z, .nextInRow
    ld   a, [P_R]
    add  a, b
    ld   [P_R], a
    ld   a, [P_BY]
    add  a, b
    ld   [P_BY], a
    jp   .part
.nextInRow:
    ld   a, [P_C]
    add  a, b
    ld   [P_C], a
    ld   a, [P_BX]
    add  a, b
    ld   [P_BX], a
    jp   .part

; PART_N tiles of room a from (LOC_X, LOC_Y) to BG (P_BX, P_BY), along SEG_MODE. The current room from its live
; objects (WRAM bank 2: what the game shows), the others from their maps (ROOM_MAPS).
EmitRoomPart:
    ld   [PART_ROOM], a
    ld   hl, $D601          ; wDrawCommand
    ld   a, [$D600]
    call EmitHeader
    ld   a, l
    ld   [TILE_PTR], a
    ld   a, h
    ld   [TILE_PTR + 1], a
    ld   hl, $DC91          ; wDrawCommandsVRAM1
    ld   a, [$DC90]
    call EmitHeader
    ld   a, l
    ld   [ATTR_PTR], a
    ld   a, h
    ld   [ATTR_PTR + 1], a
    ; the new sizes, and the ends of the commands
    ld   a, [PART_N]
    add  a, $03
    ld   b, a
    ld   a, [$D600]
    add  a, b
    ld   [$D600], a
    ld   e, a
    ld   d, $00
    ld   hl, $D601
    add  hl, de
    ld   [hl], d
    ld   a, [$DC90]
    add  a, b
    ld   [$DC90], a
    ld   e, a
    ld   hl, $DC91
    add  hl, de
    ld   [hl], d
    ld   a, [PART_ROOM]
    ld   hl, CENTER
    cp   [hl]
    jr   nz, .notLive
    ld   a, $FF
    ld   [LIVE_REC], a
    jp   EmitLive
.notLive:
    call FindRecord         ; a room Link left: as it is now
    jr   nc, .map
    ld   [LIVE_REC], a
    jp   EmitLive
.map:
    ; a room's map: tiles (20x16), then attributes. Source = map + LOC_Y * 20 + LOC_X.
    ld   a, [PART_ROOM]
    call RoomMap
    ld   [PART_BANK], a
    ld   a, [LOC_Y]
    ld   l, a
    ld   h, $00
    add  hl, hl
    add  hl, hl
    ld   b, h
    ld   c, l
    add  hl, hl
    add  hl, hl
    add  hl, bc             ; LOC_Y * 20
    ld   a, [LOC_X]
    ld   c, a
    ld   b, $00
    add  hl, bc
    add  hl, de
    push hl
    ld   a, [TILE_PTR]
    ld   e, a
    ld   a, [TILE_PTR + 1]
    ld   d, a
    call CopyPart
    pop  hl
    ld   bc, ROOM_W * ROOM_H
    add  hl, bc
    ld   a, [ATTR_PTR]
    ld   e, a
    ld   a, [ATTR_PTR + 1]
    ld   d, a
; Copy PART_N bytes of a room map from hl (bank PART_BANK) to de: a column (20 apart) or a row
CopyPart:
    ld   a, [SEG_MODE]
    and  a
    jr   z, .row
    ld   a, ROOM_W - 1
    ldh  [$FFD7], a         ; source skip
    xor  a
    ldh  [$FFD8], a
    ld   a, [PART_N]
    ld   c, a
    ld   b, $01
    jr   .copy
.row:
    xor  a
    ldh  [$FFD7], a
    ldh  [$FFD8], a
    ld   a, [PART_N]
    ld   b, a
    ld   c, $01
.copy:
    ld   a, [PART_BANK]
    jp   FARCOPY

; The current room: object (WRAM bank 2, rows 16 apart) -> its 4 tiles (ObjTiles) and their attributes (the room's
; attribute table, ATTR_CACHE in WRAM bank 7)
EmitLive:
    ld   a, [LOC_X]
    ld   [TX], a
    ld   a, [LOC_Y]
    ld   [TY], a
    ld   a, [PART_N]
.tile:
    push af
    ; object address: $D711 + (y / 2) * 16 + x / 2; quarter: (y & 1) * 2 + (x & 1)
    ld   a, [LIVE_REC]
    inc  a
    jr   nz, .record
    ld   a, [TY]
    ld   b, a
    and  $FE
    add  a, a
    add  a, a
    add  a, a               ; (y / 2) * 16
    ld   c, a
    ld   a, [TX]
    ld   e, a
    srl  a
    add  a, c
    add  a, $11
    ld   l, a
    ld   h, $D7
    ld   a, [WORLD]         ; the objects shown: WRAM bank 2 (the CGB overlay), indoors bank 1
    and  a
    ld   a, $02
    jr   z, .liveBank
    dec  a
.liveBank:
    ldh  [$FF70], a
    ld   a, [hl]            ; the object
    ld   c, a
    ld   a, $01
    ldh  [$FF70], a
    jr   .object
.record:
    ; a room Link left: its shown objects in record LIVE_REC (WRAM bank 7), cell (y / 2) * 10 + x / 2
    ld   a, [TY]
    ld   b, a
    srl  a
    ld   c, a
    add  a, a
    add  a, a
    add  a, c
    add  a, a
    ld   c, a
    ld   a, [TX]
    ld   e, a
    srl  a
    add  a, c
    ld   [REC_CELL], a
    ld   l, a
    ld   h, $00
    ld   a, [LIVE_REC]
    call RecordAddr         ; de = the record
    add  hl, de
    ld   de, REC_SHOWN
    add  hl, de
    ld   a, REC_BANK
    ldh  [$FF70], a
    ld   c, [hl]
    ld   a, $01
    ldh  [$FF70], a
    ld   a, [TY]
    ld   b, a
    ld   a, [TX]
    ld   e, a
.object:
    ld   a, b
    and  $01
    add  a, a
    ld   b, a
    ld   a, e
    and  $01
    or   b
    ld   e, a               ; quarter
    ld   [REC_Q], a
    ld   l, c
    ld   h, $00
    add  hl, hl
    add  hl, hl
    ld   d, $00
    add  hl, de             ; object * 4 + quarter
    push hl
    ld   de, ObjTiles
    ld   a, [WORLD]
    and  a
    jr   z, .tiles
    ld   de, IndoorObjTiles
.tiles:
    add  hl, de
    ld   a, [hl]
    ld   hl, TILE_PTR
    call PutByte
    pop  hl
    ld   de, ATTR_CACHE
    ld   a, [LIVE_REC]
    inc  a
    jr   z, .attr
    ld   a, [REC_CELL]      ; a record: its attributes by cell
    ld   l, a
    ld   h, $00
    add  hl, hl
    add  hl, hl
    ld   a, [REC_Q]
    ld   e, a
    ld   d, $00
    add  hl, de
    ld   a, [LIVE_REC]
    call RecordAddr
    add  hl, de
    ld   de, REC_ATTRS
.attr:
    add  hl, de
    ld   a, [LIVE_REC]      ; ATTR_CACHE is in bank 7, the records in REC_BANK
    inc  a
    ld   a, $07
    jr   z, .attrBank
    ld   a, REC_BANK
.attrBank:
    ldh  [$FF70], a
    ld   b, [hl]
    ld   a, $01
    ldh  [$FF70], a
    ld   a, b
    ld   hl, ATTR_PTR
    call PutByte
    ; next tile
    ld   hl, TY
    ld   a, [SEG_MODE]
    and  a
    jr   nz, .down
    ld   hl, TX
.down:
    inc  [hl]
    pop  af
    dec  a
    jp   nz, .tile
    ret

; [[hl]] = a, [hl] += 1 (a 2-byte pointer)
PutByte:
    ld   e, [hl]
    inc  hl
    ld   d, [hl]
    ld   [de], a
    inc  de
    ld   [hl], d
    dec  hl
    ld   [hl], e
    ret

; hl = a draw buffer, a = its size: write a command header for PART_N tiles at BG (P_BX, P_BY) along SEG_MODE,
; hl = where its data goes
EmitHeader:
    ld   c, a
    ld   b, $00
    add  hl, bc
    ; VRAM address = $9800 + P_BY * 32 + P_BX
    ld   a, [P_BY]
    swap a
    rlca                    ; P_BY * 32: low 3 bits go to the high byte
    ld   b, a
    and  $E0
    ld   c, a
    ld   a, b
    and  $03
    or   $98
    ld   [hl+], a           ; high
    ld   a, [P_BX]
    or   c
    ld   [hl+], a           ; low
    ld   a, [PART_N]
    dec  a
    ld   b, a
    ld   a, [SEG_MODE]
    or   b
    ld   [hl+], a
    ret


; ---------------------------------------------------------------------------------------------------------------
; Neighbour rooms' entities. The game has 16 entity slots and runs them in the current room's coordinates. The
; entities of the rooms next to the current one live outside the slots, in WRAM bank 7 ("shadows", each a copy of
; the 48 entity tables $C200-$C4F0 for one slot), in their own room's coordinates (the game tags every entity with
; its room, wEntitiesRoomTable). Every frame each shadow is copied into a free slot and run by the game's
; AnimateEntity, with its room as the current one: hMapRoom, hRoomStatus, Link's position in that room's
; coordinates and that room's objects for collisions. Its sprites are then moved to where that room is on screen.
; When Link changes room, the old room's entities become shadows and the new room's shadows the room's entities.
; ---------------------------------------------------------------------------------------------------------------
PAGES     := $D000          ; WRAM bank 4: entity pages 1 and 2 ($D000, $D300), laid out like the 48 tables at
PAGE_BANK := $04            ; $C200 (16 slots each): they run every frame (EntityLoop), the slots' tables swapped
PAGE_NO   := $DDBC          ; EntityLoop: the page whose entities are in the slots' tables (0: the game's own)
PAGE_OAM  := $DDCA          ; RunPages: wOAMNextAvailableSlot before the last page entity drew
PAGE_USED := $DDCB          ; and wC3C1 (the dynamic sprite bytes used this frame)
FLUSH_ON  := $DDCC          ; EntityLoop: what each entity draws goes to the extra sprites (helper 4)
HIDE      := $DE0C          ; the entity that drew last has sprite sheets that are not loaded: its sprites go
OBJ_SAVE  := $C0A0          ; the current room's 80 objects while a shadow runs (unused WRAM, fixed bank)
SLOT_SAVE := $C0F0          ; slot statuses before loading a room's entities

LOADED    := $DD56          ; 2 bytes: block rooms whose entities exist (bit = block index)
LAST_ROOM := $DD58
SH_ROOM   := $DD59
SH_DX     := $DD5A          ; the shadow's room - the current room (-1, 0, 1)
SH_DY     := $DD5B
SAVE_ROOM := $DD5C
SAVE_RST  := $DD5D
SAVE_LX   := $DD5E
SAVE_LY   := $DD5F
SH_SLOT   := $DD60
SH_ENTRY  := $DD61
OFF_X     := $DD62          ; 2 bytes: sprite offset of the shadow's room on screen
OFF_Y     := $DD64          ; 2 bytes
SAVE_FX   := $DD66
SAVE_FY   := $DD67
CUR_INDEX := $DD68
SH_INDEX  := $DD69

; a = room -> a = block index (0-8), no carry. Carry: not a room of the block.
BlockIndex:
    ; a = a room: its window index (the 3x3 rooms around CENTER), carry when it is not one of them or does not fit
    ; in the view. Changes b, c.
    push hl
    ld   c, a
    swap a
    and  $0F
    ld   hl, CENTER_ROW
    sub  [hl]
    inc  a
    cp   $03
    jr   nc, .no
    ld   b, a
    add  a, a
    add  a, b
    ld   b, a               ; (dy + 1) * 3
    ld   a, c
    and  $0F
    ld   hl, CENTER_COL
    sub  [hl]
    inc  a
    cp   $03
    jr   nc, .no
    add  a, b
    ld   c, a
    ld   b, $00
    ld   hl, OPENB
    add  hl, bc
    ld   a, [hl]
    and  a
    ld   a, c
    pop  hl
    jr   z, .closed
    and  a
    ret
.no:
    pop  hl
.closed:
    scf
    ret

; a = block index -> hl = LOADED byte, a = bit mask
LoadedBit:
    ld   hl, LOADED
    cp   $08
    jr   c, .low
    inc  hl
    sub  $08
.low:
    ld   b, a
    ld   a, $01
    inc  b
.shift:
    dec  b
    ret  z
    add  a, a
    jr   .shift

; The window is now around the current room: its 9 rooms (WINROOMS), the ones that fit in the view (OPENB: same
; palettes, animated tiles that look the same, a tileset that works; OpenMask from the build, NeedTs: only with the
; loaded tileset), and the room's attribute table (for its live objects, see EmitLive)
SetCenter:
    ldh  a, [$FFF6]
    ld   [CENTER], a
    ld   b, a
    and  $0F
    ld   [CENTER_COL], a
    ld   a, b
    swap a
    and  $0F
    ld   [CENTER_ROW], a
    ld   c, $00
.room:
    ld   a, [CENTER]
    call WindowRoom
    ld   d, a               ; the room
    ld   a, $00             ; (keeps the carry: closed)
    jr   c, .closed
    inc  a
.closed:
    ld   b, $00
    ld   hl, OPENB
    add  hl, bc
    ld   [hl], a
    ld   hl, WINROOMS
    add  hl, bc
    ld   [hl], d
    inc  c
    ld   a, c
    cp   9
    jr   nz, .room
    ; the room's attribute table (1 KB) into ATTR_CACHE, WRAM bank 7 (indoors: its map's)
    ld   a, [WORLD]
    and  a
    jr   z, .overworldAttr
    dec  a
    ld   c, a
    ld   b, $00
    ld   hl, IndoorAttrLo
    add  hl, bc
    ld   e, [hl]
    ld   hl, IndoorAttrHi
    add  hl, bc
    ld   d, [hl]
    ld   a, INDOOR_ATTR_BANK
    jr   .attrBank
.overworldAttr:
    ld   a, [CENTER]
    ld   c, a
    ld   b, $00
    ld   hl, AttrHi
    add  hl, bc
    ld   d, [hl]
    ld   hl, AttrBank       ; bits 6-7: the address' low byte >> 5
    add  hl, bc
    ld   a, [hl]
    and  $C0
    rrca
    ld   e, a
    ld   a, [hl]
    and  $3F
.attrBank:
    ldh  [$FFD9], a         ; (no push: the stack is in the WRAM bank that switches)
    ld   h, d
    ld   l, e
    ld   de, ATTR_CACHE
    xor  a
    ldh  [$FFD7], a
    ldh  [$FFD8], a
    ld   bc, $0004          ; 4 rows of 256
    ld   a, $07
    ldh  [$FF70], a
    ldh  a, [$FFD9]
    call FARCOPY            ; (it is in WRAM banks 1 and 7)
    ld   a, $01
    ldh  [$FF70], a
    ret

; FarCopy (FARCOPY_CODE) into WRAM, at the same place in banks 1 and 7
InstallFarCopy:
    ld   b, $01
    call .copy
    ld   b, $07
.copy:
    ld   a, b
    ldh  [$FF70], a
    ld   hl, FarCopyCode
    ld   de, FARCOPY
    ld   c, FarCopyCodeEnd - FarCopyCode
.loop:
    ld   a, [hl+]
    ld   [de], a
    inc  de
    dec  c
    jr   nz, .loop
    ld   a, $01
    ldh  [$FF70], a
    ret

; No shadows, no room loaded
ResetEntities:
    xor  a
    ld   [LOADED], a
    ld   [LOADED + 1], a
    ld   [CTX_ROOM], a
    inc  a
    ld   [SORT_TIME], a
    ld   a, PAGE_BANK
    ldh  [$FF70], a
    ld   hl, PAGES + $80    ; the status rows (wEntitiesStatusTable = table 8)
    ld   de, PAGES + $380
    xor  a
    ld   c, 16
.clear:
    ld   [hl+], a
    ld   [de], a
    inc  de
    dec  c
    jr   nz, .clear
    ld   a, $01
    ldh  [$FF70], a
    ret

; Every frame with the camera on: load one neighbour room's entities (as shadows), then make the entities of
; rooms in view live and the others shadows
Neighbours:
    ldh  a, [$FFF6]
    ld   [LAST_ROOM], a
    call BlockIndex
    ld   [CUR_INDEX], a
    ld   a, [$C19F]         ; not while a text box is open (the game stops entities then)
    and  a
    ret  nz
    call LoadOneNeighbour
; Entities of neighbour rooms run live when they are in view or close to it, and wait as shadows otherwise. A
; quarter of the slots and shadows a frame.
Sort:
    ld   a, [SORT_TIME]
    inc  a
    and  $03
    ld   [SORT_TIME], a
    ; live entities further than 40 pixels from the view -> shadows
    ld   c, a
.live:
    ld   b, $00
    ld   hl, $C280
    add  hl, bc
    ld   a, [hl]
    and  a
    jr   z, .liveNext
    ld   hl, $C3E0
    add  hl, bc
    ldh  a, [$FFF6]
    cp   [hl]
    jr   z, .liveNext       ; the current room's
    ld   hl, $C3A0
    add  hl, bc
    ld   a, [hl]
    cp   $09                ; Link's things (arrows, boomerang, bombs...) stay
    jr   c, .liveNext
    ld   [SPR_TYPE], a
    ld   hl, $C3E0
    add  hl, bc
    ld   a, [hl]
    ld   hl, $C200
    add  hl, bc
    ld   d, [hl]
    ld   hl, $C210
    add  hl, bc
    ld   e, [hl]
    push bc
    ld   b, 40
    call EntityActive
    pop  bc
    jr   c, .liveNext
    push bc
    ld   a, c
    call SlotToShadow
    pop  bc
.liveNext:
    ld   a, c
    add  a, 4
    ld   c, a
    cp   16
    jr   c, .live
    ; shadows within 24 pixels of the view -> live (while there are free slots)
    ld   a, [SORT_TIME]
.shadow:
    ld   [SH_ENTRY], a
    call ShadowEntry
    ld   a, PAGE_BANK
    ldh  [$FF70], a
    push hl
    ld   de, $80
    add  hl, de
    ld   a, [hl]            ; status
    and  a
    jr   z, .shadowFree
    ld   de, $1A0 - $80
    add  hl, de
    ld   b, [hl]            ; type
    ld   de, $40
    add  hl, de
    ld   c, [hl]            ; room
    pop  hl
    ld   d, [hl]            ; X
    set  4, l
    ld   e, [hl]            ; Y
    res  4, l
    ld   a, $01
    ldh  [$FF70], a
    ld   a, b
    ld   [SPR_TYPE], a
    push hl
    ld   a, c
    ld   b, 24
    call EntityActive
    pop  hl
    jr   nc, .shadowNext
    push hl
    call FreeSlot
    pop  hl
    jr   nc, .shadowNext
    call ShadowToSlot
    jr   .shadowNext
.shadowFree:
    pop  hl
    ld   a, $01
    ldh  [$FF70], a
.shadowNext:
    ld   a, [SH_ENTRY]
    add  a, 4
    cp   32
    jr   c, .shadow
    ret

; a = an entity's room, d = its X, e = its Y, b = a margin (40 at most). Carry: it runs live (an entity of the
; current room or of a room out of the block, or of a room next to it within the margin of the view; BIAS_X/Y
; from ApplyCamera)
EntityActive:
    ld   c, a
    ldh  a, [$FFF6]
    cp   c
    jr   z, .yes
    ld   a, c
    push bc
    push de
    call BlockIndex
    pop  de
    pop  bc
    jr   c, .yes
    ld   a, c
    call SpritesMissing
    ccf
    ret  nc                 ; its sprite sheets are not loaded: it waits
    ; X + the room's bias + margin, in 0 to 160 + 2 * margin
    ldh  a, [$FFF6]
    and  $0F
    ld   h, a
    ld   a, c
    and  $0F
    sub  h
    inc  a                  ; dx + 1
    cp   3
    ret  nc
    add  a, a
    add  a, LOW(BIAS_X)
    ld   l, a
    ld   h, HIGH(BIAS_X)
    ld   a, [hl+]
    add  a, d
    ld   d, a
    ld   a, [hl]
    adc  $00
    ld   h, a
    ld   a, d
    add  a, b
    ld   d, a
    ld   a, h
    adc  $00
    and  a
    ret  nz
    ld   a, b
    add  a, a
    add  a, 160
    ld   h, a
    ld   a, d
    cp   h
    ret  nc
    ; Y the same, in 0 to 128 + 2 * margin
    ldh  a, [$FFF6]
    swap a
    and  $0F
    ld   h, a
    ld   a, c
    swap a
    and  $0F
    sub  h
    inc  a                  ; dy + 1
    cp   3
    ret  nc
    add  a, a
    add  a, LOW(BIAS_Y)
    ld   l, a
    ld   h, HIGH(BIAS_Y)
    ld   a, [hl+]
    add  a, e
    ld   e, a
    ld   a, [hl]
    adc  $00
    ld   h, a
    ld   a, e
    add  a, b
    ld   e, a
    ld   a, h
    adc  $00
    and  a
    ret  nz
    ld   a, b
    add  a, a
    add  a, 128
    ld   h, a
    ld   a, e
    cp   h
    ret
.yes:
    scf
    ret

; Leaving the block: entities of the block's other rooms go (the room Link was in is the game's)
DropNeighbours:
    ld   c, 15
.loop:
    ld   b, $00
    ld   hl, $C3E0
    add  hl, bc
    ld   a, [hl]
    ld   e, a
    ldh  a, [$FFF6]
    cp   e
    jr   z, .next
    ld   a, [LAST_ROOM]
    cp   e
    jr   z, .next
    ld   a, e
    push bc
    call BlockIndex
    pop  bc
    jr   c, .next
    ld   hl, $C280
    add  hl, bc
    ld   [hl], b
.next:
    dec  c
    bit  7, c
    jr   z, .loop
    ret

; Is the neighbour room SH_DX/SH_DY in view (a pixel of it at least)? Carry: yes.
RoomInView:
    ld   a, [SH_DX]
    and  a
    jr   z, .yCheck
    ld   b, a
    ld   a, [CAM_X]
    xor  $80                ; signed -> unsigned order
    bit  7, b
    jr   nz, .left
    cp   $80 + 1            ; right room: CAM_X >= 1
    jr   c, .no
    jr   .yCheck
.left:
    cp   $80                ; left room: CAM_X <= -1
    jr   nc, .no
.yCheck:
    ld   a, [SH_DY]
    and  a
    jr   z, .yes
    ld   b, a
    ld   a, [CAM_Y]
    xor  $80
    bit  7, b
    jr   nz, .up
    cp   $80 + 1
    jr   c, .no
    jr   .yes
.up:
    cp   $80
    jr   nc, .no
.yes:
    scf
    ret
.no:
    and  a
    ret

; Is block index a next to the current room (not the room itself)? Carry: yes. Sets SH_DX, SH_DY.
IsNeighbour:
    ld   e, a
    ld   d, $00
    ld   hl, BlockX
    add  hl, de
    ld   b, [hl]
    ld   hl, BlockY
    add  hl, de
    ld   c, [hl]
    ld   a, [CUR_INDEX]
    ld   e, a
    ld   hl, BlockX
    add  hl, de
    ld   a, b
    sub  [hl]
    ld   [SH_DX], a
    inc  a
    cp   $03
    ret  nc                 ; |dx| > 1
    ld   hl, BlockY
    add  hl, de
    ld   a, c
    sub  [hl]
    ld   [SH_DY], a
    inc  a
    cp   $03
    ret  nc
    ld   a, [SH_DX]
    ld   b, a
    ld   a, [SH_DY]
    or   b
    ret  z                  ; the room itself: no carry
    scf
    ret

BlockX:
    db   0, 1, 2, 0, 1, 2, 0, 1, 2
BlockY:
    db   0, 0, 0, 1, 1, 1, 2, 2, 2

; Load the entities of one neighbour room that has none yet, with the game's LoadRoomEntities, into shadows
LoadOneNeighbour:
    ld   c, $00
.find:
    ld   b, $00
    ld   hl, OPENB
    add  hl, bc
    ld   a, [hl]
    and  a
    jr   z, .next
    push bc
    ld   a, c
    call IsNeighbour
    pop  bc
    jr   nc, .next
    ld   a, c
    push bc
    call LoadedBit
    pop  bc
    and  [hl]
    jr   z, .load
.next:
    inc  c
    ld   a, c
    cp   9
    jr   nz, .find
    ret
.load:
    ld   a, c
    push bc
    call LoadedBit
    or   [hl]
    ld   [hl], a
    pop  bc
    ld   b, $00
    ld   hl, WINROOMS
    add  hl, bc
    ld   a, [hl]
    ld   [SH_ROOM], a
    ; which slots are in use now
    ld   hl, $C280
    ld   de, SLOT_SAVE
    ld   c, 16
.save:
    ld   a, [hl+]
    ld   [de], a
    inc  de
    dec  c
    jr   nz, .save
    ; load them as if the room were the current one
    ldh  a, [$FFF6]
    ld   [SAVE_ROOM], a
    ldh  a, [$FFF8]
    ld   [SAVE_RST], a
    ld   a, [SH_ROOM]
    ldh  [$FFF6], a
    ld   e, a
    call StatusHi           ; wOverworldRoomStatus (indoors wIndoorA/BRoomStatus) + room
    ld   d, a
    ld   a, [de]
    ldh  [$FFF8], a
    ld   a, [$C125]         ; wRoomTransitionDirection: the game moves new entities a room that way (for a room
    push af                 ; change's scroll); 4: where they are
    ld   a, $04
    ld   [$C125], a
    ld   hl, $37FE          ; LoadRoomEntities
    call CallBank0
    pop  af
    ld   [$C125], a
    ld   a, [SAVE_ROOM]
    ldh  [$FFF6], a
    ld   a, [SAVE_RST]
    ldh  [$FFF8], a
    ; the new ones become shadows
    ld   c, $00
.move:
    ld   b, $00
    ld   hl, SLOT_SAVE
    add  hl, bc
    ld   a, [hl]
    and  a
    jr   nz, .moveNext
    ld   hl, $C280
    add  hl, bc
    ld   a, [hl]
    and  a
    jr   z, .moveNext
    push bc
    ld   a, c
    call SlotToShadow
    pop  bc
.moveNext:
    inc  c
    ld   a, c
    cp   16
    jr   nz, .move
    scf
    ret

; Call hl, a routine in bank 0, and come back to this bank whatever banks it switches to (it returns through
; 00:0973: pop af / ld [rSelectROMBank], a / ret). bc is kept.
CallBank0:
    ld   a, BANK_SELF
    push af
    ld   de, $0973
    push de
    jp   hl

; Slot a -> a free page entry (or gone when there is none); the slot becomes free
SlotToShadow:
    ld   c, a
    ld   b, $00
    call FreeShadow
    jr   nc, .clear
    ld   e, c
    ld   d, $C2             ; slot c's 48 tables -> the entry's
    call CopyRows48
.clear:
    ld   b, $00
    ld   hl, $C280
    add  hl, bc
    ld   [hl], b
    ret

; hl = a free page entry, carry. No carry: none. bc kept.
FreeShadow:
    ld   a, PAGE_BANK
    ldh  [$FF70], a
    push bc
    ld   hl, PAGES + $80    ; the status rows
    ld   c, 32
.find:
    ld   a, [hl]
    and  a
    jr   z, .found
    inc  l
    ld   a, l
    and  $0F
    jr   nz, .next
    ld   a, l               ; past page 1's: page 2's
    sub  $10
    ld   l, a
    inc  h
    inc  h
    inc  h
.next:
    dec  c
    jr   nz, .find
    pop  bc
    ld   a, $01
    ldh  [$FF70], a
    and  a
    ret
.found:
    ld   a, l
    sub  $80
    ld   l, a
    pop  bc
    ld   a, $01
    ldh  [$FF70], a
    scf
    ret

; 48 bytes 16 apart, de -> hl (one side in a page: WRAM bank 4). bc kept.
CopyRows48:
    ld   a, PAGE_BANK
    ldh  [$FF70], a
    push bc
    ld   b, 48
.copy:
    ld   a, [de]
    ld   [hl], a
    ld   a, e
    add  a, $10
    ld   e, a
    jr   nc, .de
    inc  d
.de:
    ld   a, l
    add  a, $10
    ld   l, a
    jr   nc, .hl
    inc  h
.hl:
    dec  b
    jr   nz, .copy
    pop  bc
    ld   a, $01
    ldh  [$FF70], a
    ret

; Page entry hl -> slot c (the entry becomes free). Table $C3C0 is not an entity table (the game's variables:
; wOAMNextAvailableSlot, the light level at $C3CC...): its byte stays as it was.
ShadowToSlot:
    ld   b, $00
    ld   d, h
    ld   e, l
    ld   hl, $C3C0
    add  hl, bc
    ld   a, [hl]
    push af
    push de
    ld   hl, $C200
    add  hl, bc
    call CopyRows48
    pop  hl
    ld   a, PAGE_BANK
    ldh  [$FF70], a
    ld   de, $80
    add  hl, de
    ld   [hl], $00          ; the entry is free
    ld   a, $01
    ldh  [$FF70], a
    pop  af
    ld   hl, $C3C0
    add  hl, bc
    ld   [hl], a
    ret

; c = a free slot (counting down, like the game), carry. No carry: none.
FreeSlot:
    ld   c, 15
.find:
    ld   b, $00
    ld   hl, $C280
    add  hl, bc
    ld   a, [hl]
    and  a
    jr   z, .found
    dec  c
    bit  7, c
    jr   z, .find
    and  a
    ret
.found:
    scf
    ret

; hl = page entry SH_ENTRY (0-31): page 1 + SH_ENTRY / 16, slot SH_ENTRY mod 16
ShadowEntry:
    ld   a, [SH_ENTRY]
    ld   l, a
    and  $0F
    bit  4, l
    ld   l, a
    ld   h, HIGH(PAGES)
    ret  z
    ld   h, HIGH(PAGES) + 3
    ret

; The entity loop (00:39EE, through bank $3E FreeCameraLoop), instead of the game's: the current room's entities
; first, as the game runs them (all of them with the camera off). Then, room by room, the entities of the neighbour
; rooms, in their room's context: hMapRoom, hRoomStatus, Link's position in its coordinates, its objects (one
; context switch a room). Their sprites are then moved to where the room is (MoveForeignSprites, ApplyCamera).
EntityLoop:
    ld   a, BANK_SELF
    ld   [$DBAF], a
    xor  a
    ld   [HOME_SAVED], a
    ld   a, [ACTIVE]
    and  a
    jr   z, .all
    ldh  a, [$FFF6]
    call BlockIndex
    jr   c, .all            ; leaving the block: the game's
    ld   [CUR_INDEX], a
    ldh  a, [$FFF6]
    ld   [HOME_ROOM], a
    xor  a
    ld   [LOOP_ROOM], a
    ld   a, [HELPERS]       ; with the helpers, every entity's sprites become extra sprites: no flicker
    ld   [FLUSH_ON], a
    call FlushStart
    call LoopPass
    call RoomPasses
    call RestoreHome
    call FlushLast
    call RunPages
    xor  a
    ld   [FLUSH_ON], a
    ret
.all:
    xor  a
    ld   [FLUSH_ON], a
    ld   a, $FF
    ld   [LOOP_ROOM], a
    jp   LoopPass

; The passes of the neighbour rooms' entities
RoomPasses:
    ld   c, $00
.room:
    ld   b, $00
    ld   hl, OPENB
    add  hl, bc
    ld   a, [hl]
    and  a
    jr   z, .nextRoom
    push bc
    ld   a, c
    call IsNeighbour
    pop  bc
    jr   nc, .nextRoom
    ld   b, $00
    ld   hl, WINROOMS
    add  hl, bc
    ld   a, [hl]
    ld   [LOOP_ROOM], a
    push bc
    call LoopPass
    pop  bc
.nextRoom:
    inc  c
    ld   a, c
    cp   9
    jr   nz, .room
    ret

; Pages 1 and 2 (with the emulator's helpers, not during a room transition): each page's tables are swapped with
; the slots' (helper 5) and its entities run like the slots' (the current room's pass, then room by room). What
; each draws goes to the extra sprites (helper 4): no limit of 24 sprites, or 10 a line.
RunPages:
    ld   a, [HELPERS]
    and  a
    ret  z
    ld   a, [$C124]
    and  a
    jr   z, .run0
    cp   $04                ; a room change's first frame (the camera still free): the entities stay in view
    ret  nz
    ld   a, [ACTIVE]
    dec  a
    ret  nz
.run0:
    ld   a, $01
.page:
    ld   [PAGE_NO], a
    call PageStatus
    ld   a, PAGE_BANK
    ldh  [$FF70], a
    ld   c, 16
.any:
    ld   a, [hl+]
    and  a
    jr   nz, .run
    dec  c
    jr   nz, .any
    ld   a, $01
    ldh  [$FF70], a
    jr   .nextPage
.run:
    ld   a, $01
    ldh  [$FF70], a
    call ExchangePage
    call FlushStart
    xor  a
    ld   [LOOP_ROOM], a
    call LoopPass
    call RoomPasses
    call RestoreHome
    call FlushLast
    call ExchangePage
.nextPage:
    ld   a, [PAGE_NO]
    inc  a
    cp   3
    jr   c, .page
    xor  a
    ld   [PAGE_NO], a
    ret

; hl = the status row of page PAGE_NO
PageStatus:
    ld   hl, PAGES + $80
    ld   a, [PAGE_NO]
    dec  a
    ret  z
    ld   hl, PAGES + $380
    ret

; Swap page PAGE_NO's tables with the slots' (not table $C3C0: the game's variables)
ExchangePage:
    call PageStatus
    xor  a
    ld   [PARAMS], a
    ld   [PARAMS + 2], a
    ld   [PARAMS + 8], a
    ld   a, $C2
    ld   [PARAMS + 1], a
    ld   a, h
    ld   [PARAMS + 3], a
    ld   a, 16
    ld   [PARAMS + 4], a
    ld   [PARAMS + 6], a
    ld   [PARAMS + 7], a
    ld   a, 28              ; tables $C200-$C3B0
    ld   [PARAMS + 5], a
    ld   a, PAGE_BANK
    ld   [PARAMS + 9], a
    ld   a, $05
    ldh  [$FF7F], a
    ld   a, $D0             ; tables $C3D0-$C4F0
    ld   [PARAMS], a
    ld   [PARAMS + 2], a
    ld   a, $C3
    ld   [PARAMS + 1], a
    inc  h
    ld   a, h
    ld   [PARAMS + 3], a
    ld   a, 19
    ld   [PARAMS + 5], a
    ld   a, $05
    ldh  [$FF7F], a
    ret

; A page entity runs (AnimateSlot, bc = the slot): what the one before drew goes to the extra sprites first. Its
; sprite sheets not loaded: it waits.
PageAnimate:
    ld   a, [FLUSH_ON]
    and  a
    jp   z, AnimateSlot
    call FlushLast
    ld   hl, $C3E0
    add  hl, bc
    ld   a, [hl]
    and  a
    jr   z, .run            ; (0: the current room's)
    ld   a, [HOME_ROOM]     ; (hMapRoom is the context's: the entity's room)
    cp   [hl]
    jr   z, .run
    ld   e, [hl]
    ld   hl, $C3A0
    add  hl, bc
    ld   a, [hl]
    ld   [SPR_TYPE], a
    ld   a, e
    call SpritesMissing
    jr   nc, .run
    ld   a, $01             ; its sprite sheets are not loaded: it runs, unseen (one that waits can hold up
    ld   [HIDE], a          ; the game: a bomb that does not explode...)
.run:
    ld   a, [$C3C0]
    ld   [PAGE_OAM], a
    ld   [OAM_START], a     ; (MoveForeignSprites)
    ld   a, [$C3C1]
    ld   [PAGE_USED], a
    jp   AnimateSlot

; Before the entities draw (FLUSH_ON): what the dynamic sprites hold goes to the extra sprites, and each entity
; draws from the first one (its sprites never go past the end of the buffer: the game would put the second of a pair
; at sprite 36, outside it)
FlushStart:
    ld   a, [FLUSH_ON]
    and  a
    ret  z
    jp   FlushAll

; The dynamic sprites the last entity drew (from PAGE_OAM to wOAMNextAvailableSlot, around the end of the buffer)
; -> the extra sprites, and their slots free again. bc kept.
FlushLast:
    ld   a, [FLUSH_ON]
    and  a
    ret  z
    ld   a, [PAGE_OAM]
    ld   e, a
    ld   a, [$C3C0]
    sub  e
    jr   z, .reset
    jr   nc, .bytes
    add  a, $60
.bytes:
    ld   d, a               ; bytes
    ld   a, [PAGE_OAM]
    ld   e, a
    ld   a, $60
    sub  e                  ; bytes to the end of the buffer
    cp   d
    jr   nc, .one
    push af
    call FlushRange         ; e .. the end
    pop  af
    ld   e, a
    ld   a, d
    sub  e
    ld   d, a
    ld   e, $00             ; then from the start
.one:
    ld   a, d
    call FlushRange
.reset:
    xor  a
    ld   [HIDE], a
    ld   a, [PAGE_OAM]
    ld   [$C3C0], a
    ld   a, [PAGE_USED]
    ld   [$C3C1], a
    ret

; All 24 dynamic sprites -> the extra sprites. bc kept.
FlushAll:
    xor  a
    ld   [HIDE], a
    ld   e, $00
    ld   a, $60
    call FlushRange
    xor  a
    ld   [$C3C0], a
    ld   [$C3C1], a
    ld   [PAGE_OAM], a
    ld   [PAGE_USED], a
    ret

; Dynamic sprites from byte e, a bytes -> the extra sprites (helper 4, with their ROOMCODE); with HIDE, gone (and
; their ROOMCODE). bc, de kept.
FlushRange:
    srl  a
    srl  a
    ld   [PARAMS + 3], a
    ld   a, [HIDE]
    and  a
    jr   nz, .hide
    ld   a, e
    srl  a
    srl  a
    add  a, 12
    ld   [PARAMS + 2], a
    ld   a, LOW(ROOMCODE)
    ld   [PARAMS], a
    ld   a, HIGH(ROOMCODE)
    ld   [PARAMS + 1], a
    ld   a, $04
    ldh  [$FF7F], a
    ret
.hide:
    push bc
    push de
    ld   a, [PARAMS + 3]
    and  a
    jr   z, .hidden
    ld   b, a               ; sprites
    ld   a, e
    srl  a
    srl  a
    ld   c, a               ; the first one in the dynamic buffer
.hideOne:
    ld   a, c
    cp   24
    jr   nc, .hidden
    add  a, LOW(ROOMCODE)
    ld   l, a
    ld   h, HIGH(ROOMCODE)
    ld   [hl], $00
    ld   a, c
    add  a, a
    add  a, a
    add  a, $30
    ld   l, a
    ld   h, $C0             ; wDynamicOAMBuffer + 4 * index: Y = 0
    ld   [hl], $00
    inc  c
    dec  b
    jr   nz, .hideOne
.hidden:
    pop  de
    pop  bc
    ret

; Run the entities of LOOP_ROOM (0: the current room's pass, $FF: all of them), slot 15 to 0 like the game
LoopPass:
    ld   c, 15
.loop:
    ld   b, $00
    ld   hl, $C280
    add  hl, bc
    ld   a, [hl]
    and  a
    jr   z, .next
    ld   hl, $C3E0
    add  hl, bc
    ld   a, [LOOP_ROOM]
    inc  a
    jr   z, .run
    dec  a
    jr   nz, .foreign
    ; the current room's pass: its entities, and those of rooms out of the block
    ldh  a, [$FFF6]
    cp   [hl]
    jr   nz, .notHome
    call Throttled
    jr   c, .next
    jr   .run
.notHome:
    ld   a, [hl]
    push bc
    call BlockIndex
    pop  bc
    jr   nc, .next          ; a block room's: its room's pass (or it waits)
.run:
    call PageAnimate
    jr   .next
.foreign:
    cp   [hl]
    jr   nz, .next
    call Throttled
    jr   c, .next
    ld   a, [CTX_ROOM]
    cp   [hl]
    jr   z, .inPlace
    push bc
    call SwitchTo
    pop  bc
    ret  nc                 ; no context for it: its entities wait
.inPlace:
    call EnsureObjects
    ld   a, [$C3C0]         ; wOAMNextAvailableSlot
    ld   [OAM_START], a
    call PageAnimate
    push bc
    call MoveForeignSprites
    pop  bc
.next:
    dec  c
    bit  7, c
    jr   z, .loop
    ret

; Entity c of room [hl] (the current room or one next to it). Carry: it waits this frame. Off screen (by 16
; pixels at least: bigger sprites), an active entity runs every other frame only. hl kept.
Throttled:
    ld   a, [$C124]         ; a room change: every entity runs (the game moves them all by its scroll step, and
    and  a                  ; ConvertEntities undoes that for all of them)
    ret  nz
    ldh  a, [$FFE7]         ; hFrameCounter
    add  a, c
    rra
    ret  nc                 ; its frame
    push hl
    ld   hl, $C280
    add  hl, bc
    ld   a, [hl]
    cp   $05                ; active (not starting, dying, falling...)
    jr   nz, .no
    ; X on screen + 24: on screen from 0 to 160 + 48 (sprites from X - 8 to X + 8)
    pop  hl
    push hl
    ld   a, [HOME_ROOM]
    and  $0F
    ld   e, a
    ld   a, [hl]
    and  $0F
    sub  e
    inc  a                  ; dx + 1
    add  a, a
    add  a, LOW(BIAS_X)
    ld   e, a
    ld   d, HIGH(BIAS_X)
    ld   hl, $C200
    add  hl, bc
    ld   a, [hl]
    ld   hl, 24 << 8 | (160 + 48)
    call Visible
    jr   nc, .yes
    ; Y - Z on screen + 16: on screen from 0 to 144 + 32 (sprites from Y - 16 to Y)
    pop  hl
    push hl
    ld   a, [HOME_ROOM]
    swap a
    and  $0F
    ld   e, a
    ld   a, [hl]
    swap a
    and  $0F
    sub  e
    inc  a                  ; dy + 1
    add  a, a
    add  a, LOW(BIAS_Y)
    ld   e, a
    ld   d, HIGH(BIAS_Y)
    ld   hl, $C310          ; wEntitiesPosZTable
    add  hl, bc
    ld   a, [hl]
    ld   hl, $C210
    add  hl, bc
    cpl
    inc  a
    add  a, [hl]            ; Y - Z
    ld   hl, 16 << 8 | (144 + 32)
    call Visible
    jr   nc, .yes
.no:
    pop  hl
    and  a
    ret
.yes:
    pop  hl
    scf
    ret

; a = a position, de -> the room's bias (16 bits), h = margin, l = margin + size + margin. Carry: the position
; + bias + margin is in 0 to l (a coordinate past 255 or under 0 both count: entities wander out of their room)
Visible:
    push bc
    ld   b, a
    ld   a, [de]
    add  a, b
    ld   c, a
    inc  de
    ld   a, [de]
    adc  $00                ; bc = bias + position (0 to 255)
    ld   b, a
    ld   a, c
    add  a, h
    ld   c, a
    ld   a, b
    adc  $00
    jr   nz, .negative
    ld   a, c
    cp   l
    jr   c, .yes
    jr   .no
.negative:                  ; the same 256 lower
    dec  a
    jr   nz, .no
    ld   a, c
    cp   l
    jr   c, .yes
.no:
    pop  bc
    and  a
    ret
.yes:
    pop  bc
    scf
    ret

; Copied to FARCOPY (WRAM). a = ROM bank, hl = source, de = destination, b = bytes a row (0: 256), c = rows,
; [$FFD7] / [$FFD8] = added to the source / destination after each row. Comes back to bank BANK_SELF.
FarCopyCode:
    ld   [$2100], a
.row:
    push bc
.byte:
    ld   a, [hl+]
    ld   [de], a
    inc  de
    dec  b
    jr   nz, .byte
    ldh  a, [$FFD7]
    add  a, l
    ld   l, a
    jr   nc, .source
    inc  h
.source:
    ldh  a, [$FFD8]
    add  a, e
    ld   e, a
    jr   nc, .destination
    inc  d
.destination:
    pop  bc
    dec  c
    jr   nz, .row
    ld   a, BANK_SELF
    ld   [$2100], a
    ret
FarCopyCodeEnd:

; Animate entity c, as the game's loop does
AnimateSlot:
    ld   a, c
    ld   [$C123], a         ; wActiveEntityIndex
    ld   hl, $C280
    add  hl, bc
    ld   a, [hl]
    ldh  [$FFEA], a         ; hActiveEntityStatus
    jr   AnimateBc

; Put LOOP_ROOM's context in place. No carry: it is not a room next to the current one.
SwitchTo:
    ld   a, [CTX_ROOM]
    and  a
    call nz, RestoreContext
    ld   a, [LOOP_ROOM]
    jp   EnterRoom

; The context's room objects in wRoomObjects (not for butterflies: they do not look at them). The current room's
; are saved the first time (its pass is done then).
EnsureObjects:
    ld   hl, $C3A0          ; wEntitiesTypeTable
    add  hl, bc
    ld   a, [hl]
    cp   $6E                ; ENTITY_BUTTERFLY
    ret  z
    ld   a, [OBJ_ROOM]
    ld   hl, CTX_ROOM
    cp   [hl]
    ret  z
    push bc
    ld   a, [HOME_SAVED]
    and  a
    jr   nz, .saved
    inc  a
    ld   [HOME_SAVED], a
    ld   hl, $D711
    ld   de, OBJ_SAVE
    call CopyObjects
.saved:
    ld   a, [CTX_ROOM]
    ld   [OBJ_ROOM], a
    ld   a, [CTX_ROOM]      ; a room Link left: its objects as they are
    call FindRecord
    jr   nc, .map
    call RecordAddr
    ld   h, d
    ld   l, e
    ld   b, $01
    call RecordToObjects
    pop  bc
    ret
.map:
    ld   a, [CTX_ROOM]      ; its objects: after the tiles and attributes of its map
    call RoomMap
    push af
    ld   hl, ROOM_W * ROOM_H * 2
    add  hl, de
    ld   de, $D711
    xor  a
    ldh  [$FFD7], a
    ld   a, $06
    ldh  [$FFD8], a         ; rows 16 apart
    ld   bc, $0A08
    pop  af
    call FARCOPY
    pop  bc
    ret

AnimateBc:
    ld   hl, $3A18          ; AnimateEntity
    call CallBank0
    ld   a, BANK_SELF
    ld   [$DBAF], a
    ld   a, [$C123]         ; wActiveEntityIndex
    ld   c, a
    ld   b, $00
    ret

; a = a room next to the current one: put its context in place, carry. No carry: not a room next to it.
EnterRoom:
    push bc
    ld   [SH_ROOM], a
    call BlockIndex
    jp   c, .no
    ld   [SH_INDEX], a
    ldh  a, [$FFF6]
    call BlockIndex
    jp   c, .no
    ld   [CUR_INDEX], a
    ld   a, [SH_INDEX]
    call IsNeighbour
    jp   nc, .no
    ; the current room's
    ldh  a, [$FFF6]
    ld   [SAVE_ROOM], a
    ldh  a, [$FFF8]
    ld   [SAVE_RST], a
    ; the room's
    ld   a, [SH_ROOM]
    ld   [CTX_ROOM], a
    ldh  [$FFF6], a
    ld   e, a
    call StatusHi           ; wOverworldRoomStatus (indoors wIndoorA/BRoomStatus) + room
    ld   d, a
    ld   a, [de]
    ldh  [$FFF8], a
    ldh  a, [$FF98]         ; Link: -160 per room to the right (ContextShift)
    ld   c, a
    ld   e, 160
    ld   a, [SH_DX]
    call ContextShift
    ld   a, b
    ld   [CTX_DX], a
    ldh  a, [$FF98]
    sub  b
    ldh  [$FF98], a
    ldh  a, [$FF9F]
    sub  b
    ldh  [$FF9F], a
    ldh  a, [$FF99]
    ld   c, a
    ld   e, 128
    ld   a, [SH_DY]
    call ContextShift
    ld   a, b
    ld   [CTX_DY], a
    ldh  a, [$FF99]
    sub  b
    ldh  [$FF99], a
    ldh  a, [$FFA0]
    sub  b
    ldh  [$FFA0], a
    ; where the room is, for ROOMCODE
    ld   a, [SH_DX]
    inc  a
    add  a, a
    add  a, a
    ld   b, a
    ld   a, [SH_DY]
    inc  a
    add  a, b
    inc  a
    ld   [CTX_CODE], a
    pop  bc
    scf
    ret
.no:
    pop  bc
    and  a
    ret

; a = the room's side (-1, 0, 1), c = Link's position on that axis, e = a room's size there: b = what to take from
; his position, the room's offset, or less when he would be more than 32 pixels outside that room: in 8 bits he
; would wrap around to its other side, where its entities would meet him (he stays 32 pixels out, that side)
ContextShift:
    ld   b, $00
    and  a
    ret  z
    bit  7, a
    jr   nz, .before
    ld   b, e               ; the room after (right, below): at c - size, at least -32
    ld   a, e
    sub  32
    ld   d, a
    ld   a, c
    cp   d
    ret  nc
    add  a, 32
    ld   b, a
    ret
.before:
    ld   a, c               ; the room before (left, above): at c + size, at most size + 32
    cp   33
    jr   nc, .far
    ld   a, e
    cpl
    inc  a
    ld   b, a
    ret
.far:
    ld   a, e
    add  a, 32
    ld   d, a
    ld   a, c
    sub  d
    ld   b, a
    ret

; Back to the current room's context (bc kept)
RestoreHome:
    ld   a, [CTX_ROOM]
    and  a
    call nz, RestoreContext
    ld   a, [OBJ_ROOM]
    and  a
    ret  z
    xor  a
    ld   [OBJ_ROOM], a
    ld   [HOME_SAVED], a    ; (page entities of the current room can change them after this)
    push bc
    ld   hl, OBJ_SAVE
    ld   de, $D711
    call CopyObjects
    pop  bc
    ret

; The current room's hMapRoom, hRoomStatus and Link's position back (not its objects)
RestoreContext:
    ld   a, [CTX_ROOM]
    push bc
    ld   e, a
    call StatusHi
    ld   d, a
    ldh  a, [$FFF8]
    ld   [de], a
    ld   a, [SAVE_ROOM]
    ldh  [$FFF6], a
    ld   a, [SAVE_RST]
    ldh  [$FFF8], a
    ld   a, [CTX_DX]        ; Link's position back (keeping what the entities did to it)
    ld   b, a
    ldh  a, [$FF98]
    add  a, b
    ldh  [$FF98], a
    ldh  a, [$FF9F]
    add  a, b
    ldh  [$FF9F], a
    ld   a, [CTX_DY]
    ld   b, a
    ldh  a, [$FF99]
    add  a, b
    ldh  [$FF99], a
    ldh  a, [$FFA0]
    add  a, b
    ldh  [$FFA0], a
    xor  a
    ld   [CTX_ROOM], a
    pop  bc
    ret

; a = -1/0/1 -> a = -160/0/160 (8 bits)
Times160:
    and  a
    ret  z
    bit  7, a
    ld   a, 160
    ret  z
    ld   a, 256 - 160
    ret

Times128:
    and  a
    ret  z
    ld   a, $80
    ret

; Copy the 10x8 room objects from hl to de (rows 16 apart at $D711, 10 apart elsewhere)
CopyObjects:
    ld   a, [HELPERS]
    and  a
    jr   z, .rom
    ld   a, l
    ld   [PARAMS], a
    ld   a, h
    ld   [PARAMS + 1], a
    ld   a, e
    ld   [PARAMS + 2], a
    ld   a, d
    ld   [PARAMS + 3], a
    ld   a, 10
    ld   [PARAMS + 4], a
    ld   a, 8
    ld   [PARAMS + 5], a
    ld   a, h
    cp   $D7
    ld   a, 10
    jr   nz, .srcPacked16
    ld   a, 16
.srcPacked16:
    ld   [PARAMS + 6], a
    ld   a, d
    cp   $D7
    ld   a, 10
    jr   nz, .dstPacked16
    ld   a, 16
.dstPacked16:
    ld   [PARAMS + 7], a
    xor  a
    ld   [PARAMS + 8], a
    ld   [PARAMS + 9], a
    ld   a, $02             ; copy rows
    ldh  [$FF7F], a
    ret
.rom:
    ld   b, 8
.row:
    ld   a, [hl+]
    ld   [de], a
    inc  de
    ld   a, [hl+]
    ld   [de], a
    inc  de
    ld   a, [hl+]
    ld   [de], a
    inc  de
    ld   a, [hl+]
    ld   [de], a
    inc  de
    ld   a, [hl+]
    ld   [de], a
    inc  de
    ld   a, [hl+]
    ld   [de], a
    inc  de
    ld   a, [hl+]
    ld   [de], a
    inc  de
    ld   a, [hl+]
    ld   [de], a
    inc  de
    ld   a, [hl+]
    ld   [de], a
    inc  de
    ld   a, [hl+]
    ld   [de], a
    inc  de
    ; one of them has rows 16 apart
    ld   a, h
    cp   $D7
    jr   nz, .srcPacked
    ld   a, l
    add  a, 6
    ld   l, a
    jr   .rowDone
.srcPacked:
    ld   a, d
    cp   $D7
    jr   nz, .rowDone
    ld   a, e
    add  a, 6
    ld   e, a
.rowDone:
    dec  b
    jr   nz, .row
    ret

; The sprites the entity just drew (from OAM_START to wOAMNextAvailableSlot) are in its room's coordinates: note
; which room for ApplyCamera
MoveForeignSprites:
    ld   a, [$C3C1]         ; more sprites than the game has slots: it moves them around
    cp   $60
    ret  nc
    ld   a, [CTX_CODE]
    ld   c, a
    ld   a, [$C3C0]
    ld   b, a
    ld   a, [OAM_START]
.loop:
    cp   b
    ret  z
    ld   e, a
    srl  a
    srl  a
    add  a, LOW(ROOMCODE)
    ld   l, a
    ld   h, HIGH(ROOMCODE)
    ld   [hl], c
    ld   a, e
    add  a, 4
    cp   $60
    jr   c, .loop
    xor  a
    jr   .loop

; hl -= a (signed 8 bits)
SubSigned:
    ld   e, a
    ld   d, $00
    bit  7, a
    jr   z, .positive
    ld   d, $FF
.positive:
    ld   a, l
    sub  e
    ld   l, a
    ld   a, h
    sbc  d
    ld   h, a
    ret

; Link changed room (quick room change, state 4). Entities keep their own room's coordinates: the old room's become
; a neighbour's. The game spawned the new room's entities, a room away, only if they were not loaded yet
; (LoadRoomEntitiesHook); its one scroll step moved every entity: undo that. Entities and shadows of rooms that
; are not next to the new room are dropped (their rooms load again when they are).
ConvertEntities:
    call RestoreHome
    call MoveWindow
    ld   a, [$C125]         ; direction: right, left, up, down
    ld   e, a
    ld   d, $00
    ld   hl, UndoStepX
    add  hl, de
    ld   b, [hl]
    ld   hl, UndoStepY
    add  hl, de
    ld   c, [hl]
    ld   a, [ADVANCED]      ; the entities ran before the room change got to its scroll: nothing to undo
    and  a
    jr   z, .undo
    xor  a
    ld   [ADVANCED], a
    ld   b, a
    ld   c, a
.undo:
    ld   hl, NewRoomOffsetX
    add  hl, de
    ld   a, [hl]
    ld   [OFF_X], a
    ld   hl, NewRoomOffsetY
    add  hl, de
    ld   a, [hl]
    ld   [OFF_Y], a
    ; the new room: were its entities loaded?
    push bc
    ldh  a, [$FFF6]
    call BlockIndex
    ld   [CUR_INDEX], a
    call LoadedBit
    ld   b, a
    and  [hl]
    ld   [OFF_X + 1], a     ; non-zero: loaded already
    ld   a, b
    or   [hl]
    ld   [hl], a
    pop  bc
    ; the live entities
    ld   e, $00
.live:
    ld   d, $00
    ld   hl, $C280
    add  hl, de
    ld   a, [hl]
    and  a
    jr   z, .liveNext
    ld   hl, $C200          ; X += undo
    add  hl, de
    ld   a, [hl]
    add  a, b
    ld   [hl], a
    ld   hl, $C210          ; Y += undo
    add  hl, de
    ld   a, [hl]
    add  a, c
    ld   [hl], a
    ld   hl, $C3E0          ; room
    add  hl, de
    ldh  a, [$FFF6]
    cp   [hl]
    jr   nz, .other
    ld   a, [OFF_X + 1]
    and  a
    jr   nz, .liveNext
    ; spawned by the game for the new room, a room away: in the new room's coordinates
    ld   hl, $C200
    add  hl, de
    ld   a, [OFF_X]
    add  a, [hl]
    ld   [hl], a
    ld   hl, $C210
    add  hl, de
    ld   a, [OFF_Y]
    add  a, [hl]
    ld   [hl], a
    jr   .liveNext
.other:
    ld   a, [hl]
    push bc
    push de
    push af
    call FarRoom
    jr   c, .far
    pop  af
    pop  de
    push de
    ld   hl, $C3A0
    add  hl, de
    ld   b, a
    ld   a, [hl]
    ld   [SPR_TYPE], a
    ld   a, b
    call SpritesMissing     ; the new room loaded other sprite sheets: it waits as a shadow
    pop  de
    pop  bc
    jr   nc, .liveNext
    push bc
    push de
    ld   a, e
    call SlotToShadow
    pop  de
    pop  bc
    jr   .liveNext
.far:
    pop  af
    pop  de
    pop  bc
    ld   hl, $C280          ; a room that is not next to the new one: gone
    add  hl, de
    ld   [hl], $00
.liveNext:
    inc  e
    ld   a, e
    cp   16
    jr   nz, .live

    ; the page entries of far rooms are dropped
    xor  a
.shadows:
    ld   [SH_ENTRY], a
    call ShadowEntry
    ld   de, $80
    add  hl, de
    ld   a, PAGE_BANK
    ldh  [$FF70], a
    ld   b, [hl]            ; status
    push hl
    ld   de, $1E0 - $80
    add  hl, de
    ld   c, [hl]            ; room
    pop  hl
    ld   a, $01
    ldh  [$FF70], a
    ld   a, b
    and  a
    jr   z, .shadowNext
    ld   a, c
    push hl
    call FarRoom
    pop  hl
    jr   nc, .shadowNext
    ld   a, PAGE_BANK
    ldh  [$FF70], a
    ld   [hl], $00
    ld   a, $01
    ldh  [$FF70], a
.shadowNext:
    ld   a, [SH_ENTRY]
    inc  a
    cp   32
    jr   nz, .shadows
    jp   RestoreRecords

ClearRecords:
    ld   a, $07
    ldh  [$FF70], a
    ld   hl, REC_USED
    ld   b, REC_COUNT
    xor  a
.loop:
    ld   [hl+], a
    dec  b
    jr   nz, .loop
    ld   a, $01
    ldh  [$FF70], a
    ret

; a = a record (0-7) -> de = its address. Keeps hl, bc.
RecordAddr:
    push hl
    ld   hl, REC0
    ld   de, REC_SIZE
    and  a
    jr   z, .done
.loop:
    add  hl, de
    dec  a
    jr   nz, .loop
.done:
    ld   d, h
    ld   e, l
    pop  hl
    ret

; a = a room -> carry, a = the record holding it (REC_ROOM/REC_USED in WRAM bank 7). Changes bc, de, hl.
FindRecord:
    ld   c, a
    ld   a, $07
    ldh  [$FF70], a
    ld   b, $00
    ld   hl, REC_USED
.loop:
    ld   a, [hl]
    and  a
    jr   z, .next
    ld   a, l
    sub  REC_USED - REC_ROOM
    ld   e, a
    ld   d, h
    ld   a, [de]
    cp   c
    jr   nz, .next
    ld   a, $01
    ldh  [$FF70], a
    ld   a, b
    scf
    ret
.next:
    inc  hl
    inc  b
    ld   a, b
    cp   REC_COUNT
    jr   nz, .loop
    ld   a, $01
    ldh  [$FF70], a
    and  a
    ret

; 80 objects from $D711 (rows 16 apart) in WRAM bank b to hl (packed) in REC_BANK. No stack use between banks.
ObjectsToRecord:
    ld   de, $D711
    ld   c, 80
.loop:
    ld   a, b
    ldh  [$FF70], a
    ld   a, [de]
    ldh  [$FFD9], a
    ld   a, REC_BANK
    ldh  [$FF70], a
    ldh  a, [$FFD9]
    ld   [hl+], a
    inc  de
    ld   a, e
    and  $0F
    cp   $0B
    jr   nz, .same
    ld   a, e
    add  a, $06
    ld   e, a
.same:
    dec  c
    jr   nz, .loop
    ld   a, $01
    ldh  [$FF70], a
    ret

; 80 objects from hl (packed, REC_BANK) to $D711 (rows 16 apart) in WRAM bank b
RecordToObjects:
    ld   de, $D711
    ld   c, 80
.loop:
    ld   a, REC_BANK
    ldh  [$FF70], a
    ld   a, [hl+]
    ldh  [$FFD9], a
    ld   a, b
    ldh  [$FF70], a
    ldh  a, [$FFD9]
    ld   [de], a
    inc  de
    ld   a, e
    and  $0F
    cp   $0B
    jr   nz, .same
    ld   a, e
    add  a, $06
    ld   e, a
.same:
    dec  c
    jr   nz, .loop
    ld   a, $01
    ldh  [$FF70], a
    ret

; Link leaves the current room (first frame of a room transition, the room still loaded): if something was done
; to it (its objects are not those of its map), keep it as it is now
RecordRoom:
    ldh  a, [$FFF6]
    call FindRecord
    jr   c, .slot
    ld   a, $07
    ldh  [$FF70], a
    ld   hl, REC_USED       ; a free record
    ld   c, $00
.free:
    ld   a, [hl+]
    and  a
    jr   z, .found
    inc  c
    ld   a, c
    cp   REC_COUNT
    jr   nz, .free
    ld   a, $01
    ldh  [$FF70], a
    ld   a, [REC_NEXT]      ; none: the next one in turn
    inc  a
    and  REC_COUNT - 1
    ld   [REC_NEXT], a
    jr   .slot
.found:
    ld   a, $01
    ldh  [$FF70], a
    ld   a, c
.slot:
    ld   [REC_INDEX], a
    ld   e, a
    ld   d, $00
    ld   hl, REC_USED
    add  hl, de
    ld   a, $07
    ldh  [$FF70], a
    ld   [hl], $00          ; in use once complete
    ld   a, $01
    ldh  [$FF70], a

    ; its objects (logic, WRAM bank 1)
    ld   a, [REC_INDEX]
    call RecordAddr
    ld   h, d
    ld   l, e
    ld   b, $01
    call ObjectsToRecord
    ; the objects of its map (REC_STATIC, bank 7): any difference?
    ldh  a, [$FFF6]
    call RoomMap
    ldh  [$FFD9], a
    ld   hl, ROOM_W * ROOM_H * 2
    add  hl, de
    ld   de, REC_STATIC
    xor  a
    ldh  [$FFD7], a
    ldh  [$FFD8], a
    ld   bc, $5001          ; 80 bytes, 1 row
    ld   a, $07
    ldh  [$FF70], a
    ldh  a, [$FFD9]
    call FARCOPY            ; (it is in WRAM banks 1 and 7)
    ld   a, $01
    ldh  [$FF70], a
    ld   a, [REC_INDEX]
    call RecordAddr
    ld   hl, REC_STATIC
    ld   c, 80
.compare:
    ld   a, $07
    ldh  [$FF70], a
    ld   a, [hl+]
    ldh  [$FFD9], a
    ld   a, REC_BANK
    ldh  [$FF70], a
    ld   a, [de]
    inc  de
    ld   b, a
    ldh  a, [$FFD9]
    cp   b
    jr   nz, .changed
    dec  c
    jr   nz, .compare
    ld   a, $01             ; as its map: nothing to keep
    ldh  [$FF70], a
    ret
.changed:
    ld   a, $01
    ldh  [$FF70], a
    ; the objects shown (the CGB overlay in bank 2; indoors the same as the logic)
    ld   a, [REC_INDEX]
    call RecordAddr
    ld   hl, REC_SHOWN
    add  hl, de
    ld   a, [WORLD]
    and  a
    ld   b, $02
    jr   z, .shownBank
    dec  b
.shownBank:
    call ObjectsToRecord
    ; the attributes of each object's 4 tiles: the room's table (ATTR_CACHE, bank 7) into the record
    ld   a, [REC_INDEX]
    call RecordAddr
    ld   hl, REC_ATTRS
    add  hl, de             ; hl: attributes
    ld   a, e
    add  a, REC_SHOWN
    ld   e, a
    ld   a, d
    adc  a, $00
    ld   d, a               ; de: shown objects
    ld   c, 80
.attrs:
    ld   a, REC_BANK
    ldh  [$FF70], a
    ld   a, [de]
    inc  de
    push de                 ; (pushed and popped in REC_BANK)
    ld   e, a
    ld   d, $00
    sla  e
    rl   d
    sla  e
    rl   d
    ld   a, d
    add  a, HIGH(ATTR_CACHE)
    ld   d, a
    ld   b, $04
.quarter:
    ld   a, $07
    ldh  [$FF70], a
    ld   a, [de]
    inc  de
    ldh  [$FFD9], a
    ld   a, REC_BANK
    ldh  [$FF70], a
    ldh  a, [$FFD9]
    ld   [hl+], a
    dec  b
    jr   nz, .quarter
    pop  de
    dec  c
    jr   nz, .attrs
    ld   a, $01
    ldh  [$FF70], a
    ; in use
    ld   a, [REC_INDEX]
    ld   e, a
    ld   d, $00
    ld   hl, REC_ROOM
    add  hl, de
    ldh  a, [$FFF6]
    ld   b, a
    ld   a, $07
    ldh  [$FF70], a
    ld   [hl], b
    ld   hl, REC_USED
    add  hl, de
    ld   [hl], $01
    ld   a, $01
    ldh  [$FF70], a
    ret

; The room Link came into was recorded: what was done to it back (the game loaded it as it was), and the record
; is no longer needed. Then records of rooms out of the window (or that do not fit in the view) go.
RestoreRecords:
    ldh  a, [$FFF6]
    call FindRecord
    jr   nc, .far
    ld   [REC_INDEX], a
    ld   e, a
    ld   d, $00
    ld   hl, REC_USED
    add  hl, de
    ld   a, $07
    ldh  [$FF70], a
    ld   [hl], $00
    ld   a, $01
    ldh  [$FF70], a
    ld   a, [REC_INDEX]
    call RecordAddr
    ld   h, d
    ld   l, e
    ld   b, $01
    call RecordToObjects
    ld   a, [WORLD]
    and  a
    jr   nz, .far           ; indoors the objects shown are those
    ld   a, [REC_INDEX]
    call RecordAddr
    ld   hl, REC_SHOWN
    add  hl, de
    ld   b, $02
    call RecordToObjects
.far:
    ld   c, $00
.drop:
    ld   b, $00
    ld   hl, REC_USED
    add  hl, bc
    ld   a, $07
    ldh  [$FF70], a
    ld   e, [hl]
    ld   hl, REC_ROOM
    add  hl, bc
    ld   d, [hl]
    ld   a, $01
    ldh  [$FF70], a
    ld   a, e
    and  a
    jr   z, .dropNext
    push bc
    ld   a, d
    call BlockIndex
    pop  bc
    jr   nc, .dropNext
    ld   hl, REC_USED
    add  hl, bc
    ld   a, $07
    ldh  [$FF70], a
    ld   [hl], $00
    ld   a, $01
    ldh  [$FF70], a
.dropNext:
    inc  c
    ld   a, c
    cp   REC_COUNT
    jr   nz, .drop
    ret

; a = the high byte of the room status table of the current map: wOverworldRoomStatus ($D8), indoors
; wIndoorARoomStatus ($D9) or, for the maps of the indoors B rooms, wIndoorBRoomStatus ($DA). Only a.
StatusHi:
    ld   a, [$DBA5]         ; wIsIndoor
    and  a
    ld   a, $D8
    ret  z
    ldh  a, [$FFF7]         ; hMapId
    cp   $1A
    jr   nc, .indoorA
    cp   $06
    jr   c, .indoorA
    ld   a, $DA
    ret
.indoorA:
    ld   a, $D9
    ret

; a = a room -> a = the ROM bank of its map (tiles, attributes, objects), de = its address. The map of its other
; layout once its status says so (wOverworldRoomStatus, WRAM bank 1: a bombed cave entrance, Eagle's Tower open...;
; VarIndex/VarList from the build). Changes bc, hl.
RoomMap:
    ld   c, a
    ld   b, $00
    ld   a, [WORLD]
    and  a
    jr   z, .overworld
    ld   hl, IndoorSlot     ; indoors: its slot (16 a bank)
    dec  a
    add  a, h
    ld   h, a
    add  hl, bc
    ld   a, [hl]
    ld   e, c               ; the room
    ld   c, a
    ld   b, $00
    ld   hl, SlotMask       ; the status bits its objects use: its map for its status is that many slots on
    add  hl, bc             ; (the used bits of its status taken together)
    ld   a, [hl]
    and  a
    jr   z, .slotReady
    ld   d, a
    call StatusHi           ; wIndoorA/BRoomStatus (WRAM bank 1)
    ld   h, a
    ld   l, e
    ld   e, [hl]
    ld   b, $01
.statusBit:
    srl  d
    jr   nc, .notUsed
    srl  e
    jr   nc, .bitClear
    ld   a, c
    add  a, b
    ld   c, a
.bitClear:
    sla  b
    jr   .moreBits
.notUsed:
    srl  e
.moreBits:
    ld   a, d
    and  a
    jr   nz, .statusBit
.slotReady:
    ld   a, c
    and  $0F
    add  a, a
    ld   e, a
    ld   d, $00
    ld   hl, SlotAddr
    add  hl, de
    ld   e, [hl]
    inc  hl
    ld   d, [hl]
    ld   a, c
    swap a
    and  $0F
    add  a, INDOOR_BANK
    ret
.overworld:
    ld   hl, VarIndex       ; the room's other layout: VarList entry (5 bytes), $FF: none
    add  hl, bc
    ld   a, [hl]
    cp   $FF
    jr   z, .normal
    ld   l, a
    ld   h, $00
    ld   d, h
    ld   e, l
    add  hl, hl
    add  hl, hl
    add  hl, de
    ld   de, VarList
    add  hl, de
    ld   a, [hl+]           ; whose wOverworldRoomStatus
    ld   e, a
    ld   d, HIGH($D800)
    ld   a, [de]
    and  [hl]               ; its bits
    jr   z, .normal
    inc  hl
    ld   a, [hl+]           ; bank, address
    ld   e, [hl]
    inc  hl
    ld   d, [hl]
    ret
.normal:
    ld   a, c               ; room n is map n: bank MAPS_BANK + n / ROOMS_PER_BANK, MapAddr[n %% ROOMS_PER_BANK]
    ld   d, $%(maps_bank)02X - 1
.bank:
    inc  d
    sub  %(rooms_per_bank)d
    jr   nc, .bank
    add  a, %(rooms_per_bank)d
    add  a, a
    ld   l, a
    ld   h, $00
    ld   a, d
    ld   de, MapAddr
    add  hl, de
    ld   e, [hl]
    inc  hl
    ld   d, [hl]
    ret

; a = a room (the window's centre), c = a window index -> a = the room there; carry: it does not fit in the view
; with the centre (out of the world, OpenMask, or NeedTs without the loaded tileset TsKey). Keeps bc.
WindowRoom:
    push bc
    ld   b, a
    ld   a, c
    cp   $04
    jr   nz, .neighbour
    ld   a, b
    pop  bc
    and  a
    ret
.neighbour:
    ld   e, c
    ld   d, $00
    ld   hl, BlockX
    add  hl, de
    ld   a, b
    and  $0F
    add  a, [hl]
    dec  a                  ; its column
    cp   16
    jr   nc, .out
    ld   hl, BlockY
    add  hl, de
    ld   a, b
    swap a
    and  $0F
    add  a, [hl]
    dec  a                  ; its row
    cp   16
    jr   nc, .out
    ld   a, [hl]            ; centre + (BlockY - 1) * 16 + BlockX - 1
    swap a
    ld   hl, BlockX
    add  hl, de
    add  a, [hl]
    sub  $11
    add  a, b
    ld   [SH_ROOM], a
    ; OpenMask[centre] bit for this direction (indexes 0-3 -> bits 0-3, 5-8 -> bits 4-7)
    ld   a, c
    cp   $04
    jr   c, .bitIndex
    dec  a
.bitIndex:
    inc  a
    ld   e, a
    ld   a, $80
.bitShift:
    rlca
    dec  e
    jr   nz, .bitShift
    ld   c, a
    ld   e, b
    ld   d, $00
    ld   a, [WORLD]
    and  a
    jr   z, .overworld
    call IndoorOpen         ; indoors (the tilesets are in it)
    and  c
    jr   z, .closed
    jr   .open
.overworld:
    ld   hl, OpenMask
    add  hl, de
    ld   a, [hl]
    and  c
    jr   z, .closed
    ld   hl, NeedTs
    add  hl, de
    ld   a, [hl]
    and  c
    jr   z, .open
    ; only with the tileset that is loaded (the centre keeps the tileset of an earlier room)
    ld   a, [SH_ROOM]
    ld   e, a
    ld   hl, TsKey
    add  hl, de
    ldh  a, [$FF94]         ; hWorldTileset
    cp   [hl]
    jr   nz, .closed
.open:
    ld   a, [SH_ROOM]
    pop  bc
    and  a
    ret
.closed:
    ld   a, [SH_ROOM]
.out:
    pop  bc
    scf
    ret

; State 4 of a room change to the room next door: the view keeps the camera's offset across the move (CAM_Y for
; right/left, CAM_X for up/down). Carry: the rooms it then shows on that side of the new room, next to it and in
; the corner, do not all fit in the view with it.
QuickViewClosed:
    ld   a, [$C125]
    cp   $02
    ld   a, [CAM_Y]
    jr   c, .across
    ld   a, [CAM_X]
.across:
    and  a
    ret  z                  ; straight on
    ld   b, $00             ; the side: row/column 0 or 2 of the new window
    bit  7, a
    jr   nz, .side
    ld   b, $02
.side:
    ld   a, [$C125]
    cp   $02
    jr   nc, .vertical
    ld   a, b
    add  a, a
    add  a, b
    ld   c, a
    inc  c                  ; the room above/below the new one
    call .check
    ret  c
    dec  c
    ld   a, [$C125]         ; and the corner: the old room's column (right: 0, left: 2)
    add  a, a
    add  a, c
    ld   c, a
    jr   .check
.vertical:
    ld   a, b
    add  a, $03
    ld   c, a               ; the room left/right of the new one
    call .check
    ret  c
    ld   a, [$C125]         ; and the corner: the old room's row (up: 2, down: 0)
    cpl
    add  a, $04
    ld   c, a
    add  a, a
    add  a, c
    add  a, a
    add  a, b
    ld   c, a
.check:
    ldh  a, [$FFF6]
    jp   WindowRoom

; a = an overworld room, [SPR_TYPE] = an entity type of it. Carry: a sprite sheet the entity uses is not loaded
; (wLoadedEntitySpritesheets): it would show with other graphics. SPRITE_NEED and TYPE_SLOTS from the build
; (addFreeCameraSprites). Keeps bc, de, hl.
SpritesMissing:
    push hl
    push de
    push bc
    ld   c, a               ; the room
    ld   a, [SPR_TYPE]
    cp   $09                ; Link's things (bombs, arrows...): sprites that are always there
    jr   nc, .type
    and  a
    jr   .done
.type:
    ld   e, a
    ld   d, $00
    ld   a, [WORLD]
    and  a
    jr   nz, .indoor
    ld   hl, TYPE_SLOTS
    add  hl, de
    ld   b, [hl]            ; its slots
.slots:
    ld   l, c
    ld   h, $00
    add  hl, hl
    add  hl, hl
    ld   de, SPRITE_NEED
    add  hl, de
    jr   .check
.indoor:
    ld   hl, IndoorTypeSlots
    add  hl, de
    ld   b, [hl]
    ld   a, [WORLD]
    ld   hl, IndoorSlot     ; its room's sheets: by slot (SlotSprites)
    dec  a
    add  a, h
    ld   h, a
    ld   e, c
    add  hl, de
    ld   a, [hl]
    cp   $FF
    jr   z, .missing        ; not a room of the camera's
    ld   l, a
    ld   h, $00
    add  hl, hl
    add  hl, hl
    ld   de, SlotSprites
    add  hl, de
.check:
    ld   de, $C193
.slot:
    srl  b
    jr   nc, .next          ; a slot it does not use
    ld   a, [hl]
    cp   $FF
    jr   z, .next           ; its room does not say
    ld   c, a
    ld   a, [de]
    cp   c
    jr   nz, .missing
.next:
    inc  hl
    inc  de
    ld   a, b
    and  a
    jr   nz, .slot
    and  a
    jr   .done
.missing:
    scf
.done:
    pop  bc
    pop  de
    pop  hl
    ret

; a = a room. Carry: not the current room nor one next to it that fits in the view (its entities go)
FarRoom:
    ld   e, a
    ldh  a, [$FFF6]
    cp   e
    jr   z, .no
    ld   a, e
    jp   BlockIndex         ; carry: not in the window, or does not fit in the view
.no:
    and  a
    ret

; The window (the 3x3 rooms the view can show) moves with Link to the new room (state 4 of a quick room change):
; what was drawn and loaded, in the new window's coordinates
MoveWindow:
    ld   a, [$C125]         ; right, left, up, down
    ld   e, a
    ld   d, $00
    ld   hl, MoveDX
    add  hl, de
    ld   b, [hl]
    ld   hl, MoveDY
    add  hl, de
    ld   c, [hl]
    ; drawn columns -20 per room to the right, rows -16 per room down (clamped to the window)
    ld   a, b
    and  a
    jr   z, .rows
    ld   a, ROOM_W
    bit  7, b
    jr   z, .right
    ld   a, $100 - ROOM_W
.right:
    ld   d, a
    ld   a, [DRAWN_L]
    sub  d
    call ClampW
    ld   [DRAWN_L], a
    ld   a, [DRAWN_R]
    sub  d
    call ClampW
    ld   [DRAWN_R], a
.rows:
    ld   a, c
    and  a
    jr   z, .loaded
    ld   a, ROOM_H
    bit  7, c
    jr   z, .down
    ld   a, $100 - ROOM_H
.down:
    ld   d, a
    ld   a, [DRAWN_T]
    sub  d
    call ClampH
    ld   [DRAWN_T], a
    ld   a, [DRAWN_B]
    sub  d
    call ClampH
    ld   [DRAWN_B], a
.loaded:
    ; LOADED: new bit i = old bit of the room at i's position + the move
    ld   a, [LOADED]
    ld   [OLD_LOADED], a
    ld   a, [LOADED + 1]
    ld   [OLD_LOADED + 1], a
    xor  a
    ld   [LOADED], a
    ld   [LOADED + 1], a
    ld   e, $00
.bit:
    push de
    ld   d, $00
    ld   hl, BlockX
    add  hl, de
    ld   a, [hl]
    add  a, b               ; old dx + 1
    cp   $03
    jr   nc, .nextBit
    ld   l, a
    push hl
    ld   hl, BlockY
    add  hl, de
    ld   a, [hl]
    pop  hl
    add  a, c               ; old dy + 1
    cp   $03
    jr   nc, .nextBit
    ld   h, a
    add  a, a
    add  a, h
    add  a, l               ; old index
    push bc
    ld   hl, OLD_LOADED
    call TestBit
    pop  bc
    jr   z, .nextBit
    ld   a, e
    push bc
    call LoadedBit
    or   [hl]
    ld   [hl], a
    pop  bc
.nextBit:
    pop  de
    inc  e
    ld   a, e
    cp   9
    jr   nz, .bit
    call SetCenter
    ; the window's rooms that do not fit in the view lose their entities (FarRoom): they load again when they do
    ld   e, $00
.closed:
    ld   d, $00
    ld   hl, OPENB
    add  hl, de
    ld   a, [hl]
    and  a
    jr   nz, .open
    ld   a, e
    push de
    call LoadedBit
    cpl
    and  [hl]
    ld   [hl], a
    pop  de
.open:
    inc  e
    ld   a, e
    cp   9
    jr   nz, .closed
    ret

; a = index, hl = 2 bytes of bits: nz when that bit is set (changes b)
TestBit:
    cp   $08
    jr   c, .low
    inc  hl
    sub  $08
.low:
    ld   b, a
    ld   a, $01
    inc  b
.shift:
    dec  b
    jr   z, .test
    add  a, a
    jr   .shift
.test:
    and  [hl]
    ret

ClampW:                     ; a window column (signed) into 0-59
    bit  7, a
    jr   nz, .zero
    cp   MAP_W
    ret  c
    ld   a, MAP_W - 1
    ret
.zero:
    xor  a
    ret
ClampH:
    bit  7, a
    jr   nz, ClampW.zero
    cp   MAP_H
    ret  c
    ld   a, MAP_H - 1
    ret

MoveDX:
    db   1, $FF, 0, 0
MoveDY:
    db   0, 0, $FF, 1

; The scroll step of the room change (19:7964) moved entities by -4 along the direction: undo
UndoStepX:
    db   $04, $FC, $00, $00
UndoStepY:
    db   $00, $00, $FC, $04
; Entities the game loads for the new room start a room away (01:5EAB): back into the new room's coordinates
NewRoomOffsetX:
    db   $60, $A0, $00, $00     ; -$A0, +$A0
NewRoomOffsetY:
    db   $00, $00, $80, $80     ; +$80, -$80

; Scroll the BG by the camera, and move every sprite the other way
ApplyCamera:
    ld   a, [CAM_X]
    ld   [$C1BF], a         ; wScrollXOffset
    ld   b, a
    ld   a, [$C13C]         ; Link's sprite is drawn in the VBlank interrupt (DrawLinkSprite) with these offsets,
    sub  b                  ; which the game sets to 0 every frame (00:0FAC)
    ld   [$C13C], a
    ld   a, [CAM_Y]
    ld   [$C156], a         ; wScreenShakeVertical
    ld   b, a
    ld   a, [$C13B]
    sub  b
    ld   [$C13B], a
    call CameraBias
    jr   CameraSprites

; The sprites of other rooms' entities: offsets of their rooms, 16 bits (EntityActive uses them too)
CameraBias:
    ld   hl, BIAS_X
    ld   bc, $FF60          ; -160
    ld   a, [CAM_X]
    call Bias
    ld   bc, $0000
    call Bias
    ld   bc, 160
    call Bias
    ld   hl, BIAS_Y
    ld   bc, $FF80          ; -128
    ld   a, [CAM_Y]
    call Bias
    ld   bc, $0000
    call Bias
    ld   bc, 128
    jp   Bias

CameraSprites:
    ld   a, [HELPERS]
    and  a
    jr   z, .romSprites
    ld   a, [CAM_X]
    ld   [PARAMS], a
    ld   a, [CAM_Y]
    ld   [PARAMS + 1], a
    ld   a, LOW(ROOMCODE)
    ld   [PARAMS + 2], a
    ld   a, HIGH(ROOMCODE)
    ld   [PARAMS + 3], a
    ld   a, $03             ; the camera sprite pass
    ldh  [$FF7F], a
    ret
.romSprites:
    ; the current room's sprites: Y - CAM_Y and X - CAM_X, both + 96/88 to stay in 8 bits (the camera is never
    ; further than that from the room's origin, but just in case: the slow way)
    ld   a, [CAM_Y]
    xor  $80                ; signed -> unsigned order
    cp   $80 - 96
    jp   c, .slow
    ld   a, [CAM_X]
    xor  $80
    cp   $80 - 88
    jp   c, .slow
    ld   a, [CAM_Y]
    add  a, 96
    ld   d, a
    ld   a, [CAM_X]
    add  a, 88
    ld   e, a
    ld   hl, $C000          ; wLinkOAMBuffer: 12 sprites
.fastLink:
    ld   a, [hl]            ; Y (0 or 160+: hidden)
    and  a
    jr   z, .skipA
    cp   160
    jr   nc, .skipA
    add  a, 96
    sub  d
    jr   c, .hideA
    jr   z, .hideA
    cp   144                ; not over the status bar
    jr   nc, .hideA
    ld   [hl+], a
    ld   a, [hl]            ; X (0 or 168+: hidden)
    and  a
    jr   z, .hideXA
    cp   168
    jr   nc, .hideXA
    add  a, 88
    sub  e
    jr   c, .hideXA
    jr   z, .hideXA
    cp   168
    jr   nc, .hideXA
    ld   [hl+], a
    inc  l
    inc  l
    jr   .doneA
.hideXA:
    dec  l
.hideA:
    ld   [hl], $00
.skipA:
    ld   a, l
    add  a, 4
    ld   l, a
.doneA:
    ld   a, l
    cp   $30
    jp   nz, .fastLink
    ld   bc, ROOMCODE       ; wDynamicOAMBuffer: 24 sprites
.fastDynamic:
    ld   a, [bc]
    and  a
    jp   nz, .fastForeign
    ld   a, [hl]            ; Y (0 or 160+: hidden)
    and  a
    jr   z, .skipB
    cp   160
    jr   nc, .skipB
    add  a, 96
    sub  d
    jr   c, .hideB
    jr   z, .hideB
    cp   144                ; not over the status bar
    jr   nc, .hideB
    ld   [hl+], a
    ld   a, [hl]            ; X (0 or 168+: hidden)
    and  a
    jr   z, .hideXB
    cp   168
    jr   nc, .hideXB
    add  a, 88
    sub  e
    jr   c, .hideXB
    jr   z, .hideXB
    cp   168
    jr   nc, .hideXB
    ld   [hl+], a
    inc  l
    inc  l
    jr   .doneB
.hideXB:
    dec  l
.hideB:
    ld   [hl], $00
.skipB:
    ld   a, l
    add  a, 4
    ld   l, a
.doneB:
.fastNext:
    inc  c
    ld   a, l
    cp   $90
    jp   nz, .fastDynamic
.fastRest:                  ; and 4 more
    ld   a, [hl]            ; Y (0 or 160+: hidden)
    and  a
    jr   z, .skipC
    cp   160
    jr   nc, .skipC
    add  a, 96
    sub  d
    jr   c, .hideC
    jr   z, .hideC
    cp   144                ; not over the status bar
    jr   nc, .hideC
    ld   [hl+], a
    ld   a, [hl]            ; X (0 or 168+: hidden)
    and  a
    jr   z, .hideXC
    cp   168
    jr   nc, .hideXC
    add  a, 88
    sub  e
    jr   c, .hideXC
    jr   z, .hideXC
    cp   168
    jr   nc, .hideXC
    ld   [hl+], a
    inc  l
    inc  l
    jr   .doneC
.hideXC:
    dec  l
.hideC:
    ld   [hl], $00
.skipC:
    ld   a, l
    add  a, 4
    ld   l, a
.doneC:
    ld   a, l
    cp   $A0
    jp   nz, .fastRest
    ret
.fastForeign:
    push de
    push bc
    call ApplyForeignSprite
    pop  bc
    pop  de
    xor  a
    ld   [bc], a
    jp   .fastNext

.slow:
    ld   hl, $C000          ; wLinkOAMBuffer: 12 sprites
    ld   c, 12
.link:
    call ApplySprite
    dec  c
    jr   nz, .link
    ld   de, ROOMCODE       ; wDynamicOAMBuffer: 24 sprites
    ld   c, 24
.dynamic:
    ld   a, [de]
    and  a
    jr   nz, .foreign
    push de
    call ApplySprite
    pop  de
    jr   .next
.foreign:
    push de
    push bc
    call ApplyForeignSprite
    pop  bc
    pop  de
    xor  a
    ld   [de], a
.next:
    inc  de
    dec  c
    jr   nz, .dynamic
    ld   c, 4               ; and 4 more
.rest:
    call ApplySprite
    dec  c
    jr   nz, .rest
    ret

; [hl] = bc - a (a signed), hl += 2; a kept
Bias:
    push af
    ld   e, a
    ld   d, $00
    bit  7, a
    jr   z, .positive
    dec  d
.positive:
    ld   a, c
    sub  e
    ld   [hl+], a
    ld   a, b
    sbc  d
    ld   [hl+], a
    pop  af
    ret

; Sprite hl of the current room: move it by the camera (hidden when off screen), hl += 4
ApplySprite:
    ld   a, [hl]            ; Y (0 or 160+: hidden)
    and  a
    jr   z, .next
    cp   160
    jr   nc, .next
    ld   b, a
    ld   a, [CAM_Y]
    ld   d, a
    ld   a, b
    sub  d
    jr   z, .hide           ; (bit does not change the carry)
    bit  7, d
    jr   nz, .yNegative
    jr   c, .hide
.yNegative:
    cp   144                ; not over the status bar (the window, below the room)
    jr   nc, .hide
    ld   [hl], a
    inc  hl
    ld   a, [hl]            ; X (0 or 168+: hidden)
    and  a
    jr   z, .hideX
    cp   168
    jr   nc, .hideX
    ld   b, a
    ld   a, [CAM_X]
    ld   d, a
    ld   a, b
    sub  d
    jr   z, .hideX
    bit  7, d
    jr   nz, .xNegative
    jr   c, .hideX
    jr   .xOk
.xNegative:
    cp   168
    jr   nc, .hideX
.xOk:
    ld   [hl], a
    dec  hl
    jr   .next
.hideX:
    dec  hl
.hide:
    ld   [hl], $00
.next:
    inc  hl
    inc  hl
    inc  hl
    inc  hl
    ret

; Sprite hl of an entity of room a (ROOMCODE): its position + the room's bias, 16 bits; hidden when off screen.
; hl += 4
ApplyForeignSprite:
    dec  a
    ld   b, a
    and  $03                ; dy + 1
    add  a, a
    add  a, LOW(BIAS_Y)
    ld   e, a
    ld   d, HIGH(BIAS_Y)
    ld   a, [hl]            ; Y
    and  a
    jr   z, .next           ; hidden
    ld   c, a
    ld   a, [de]
    add  a, c
    ld   c, a
    inc  de
    ld   a, [de]
    adc  $00
    jr   nz, .hide
    ld   a, c
    and  a
    jr   z, .hide
    cp   144
    jr   nc, .hide
    ld   [hl+], a
    ld   a, b
    and  $0C                ; (dx + 1) * 4
    srl  a
    add  a, LOW(BIAS_X)
    ld   e, a
    ld   d, HIGH(BIAS_X)
    ld   c, [hl]            ; X
    ld   a, [de]
    add  a, c
    ld   c, a
    inc  de
    ld   a, [de]
    adc  $00
    jr   nz, .hideX
    ld   a, c
    and  a
    jr   z, .hideX
    cp   168
    jr   nc, .hideX
    ld   [hl-], a
    jr   .next
.hideX:
    dec  hl
.hide:
    ld   [hl], $00
.next:
    inc  hl
    inc  hl
    inc  hl
    inc  hl
    ret
"""


# Bank 2 CheckPositionForMapTransition: where Link's position starts a room change. Towards a room of the block
# the right edge is 14 pixels further, the bottom one 12 (further down, the game's collision checks look past
# wRoomObjectsArea's border row), so a room change keeps Link where he is (see QuickRoomChange): he lands at least
# 4 pixels away from the edge that would change the room back (a dash starts the change 2 pixels early).
# Bank 2 is free from $7CA1: $7D00 quick lift stub (patches/controls.py, 40 bytes), $7E00 egg path, $7F00 lost woods
BOUNDS_ADDR = 0x7D30  # bank 2, free (after the quick lift stub)
HOOK_ADDR = 0x7D6E    # bank 2, free (after BOUNDS_CODE)
BOUNDS_CODE = """
FreeCameraBounds:
    ld   b, $84             ; bottom edge (the game's)
    ld   c, $9C             ; right edge
    ld   a, [$DD46]         ; free camera on (ACTIVE: also 2 in the frame a quick room change ends)?
    and  a
    jr   z, .check
    ld   a, [$DD24 + 7]     ; OPENB: the room below fits in the view?
    and  a
    jr   z, .noRoomBelow
    ld   a, [$DE15]         ; LEDGE: just jumped off a ledge?
    and  a
    jr   nz, .noRoomBelow
    ld   b, $90
.noRoomBelow:
    ld   a, [$DD24 + 5]     ; the room to the right?
    and  a
    jr   z, .check
    ld   c, $AA
.check:
    ld   e, $02             ; up
    ldh  a, [$FF99]
    cp   $0C
    jr   c, .change
    inc  e                  ; down
    cp   b
    jr   nc, .change
    ld   e, $01             ; left
    ldh  a, [$FF98]
    cp   $04
    jr   c, .change
    dec  e                  ; right
    cp   c
    jr   nc, .change
    xor  a                  ; z: no room change
    ret
.change:
    or   $01                ; nz, e = direction
    ret
"""
HOOK_CODE = """
LoadRoomEntitiesHook:
    ; RoomTransitionPrepareHandler (02:7ABD): no LoadRoomEntities when the new room's entities exist already
    ; (live or shadows of the free camera: LOADED, by index in the window around CENTER)
    ld   a, [$DD46]         ; free camera on?
    and  a
    jp   z, $37FE
    ldh  a, [$FFF6]
    swap a
    and  $0F
    ld   hl, $DD2F          ; CENTER_ROW
    sub  [hl]
    inc  a
    cp   $03
    jp   nc, $37FE
    ld   b, a
    add  a, a
    add  a, b
    ld   b, a
    ldh  a, [$FFF6]
    and  $0F
    ld   hl, $DD2E          ; CENTER_COL
    sub  [hl]
    inc  a
    cp   $03
    jp   nc, $37FE
    add  a, b
    ld   hl, $DD56          ; LOADED
    cp   $08
    jr   c, .low
    inc  hl
    sub  $08
.low:
    ld   b, a
    ld   a, $01
    inc  b
.shift:
    dec  b
    jr   z, .test
    add  a, a
    jr   .shift
.test:
    and  [hl]
    ret  nz
    jp   $37FE

LedgeRoomChange:
    ; 02:6DFA: a room change down that starts with Link at Y $88 or more is one off a ledge (he lands in the air in
    ; the new room). Towards a room of the block the bottom edge is 12 pixels further (BOUNDS_CODE): so is this.
    ld   b, $88
    ld   a, [$DD46]         ; free camera on?
    and  a
    jr   z, .compare
    ld   a, [$DD24 + 7]     ; OPENB: the room below fits in the view?
    and  a
    jr   z, .compare
    ld   a, [$DE15]         ; LEDGE: just jumped off a ledge (the game's edge and hop)?
    and  a
    jr   nz, .compare
    ld   b, $94             ; ($88 + 12)
.compare:
    ldh  a, [$FF99]
    cp   b
    ret

LedgeLanding:
    ; 02:498D: a jump off a ledge looks 8 pixels further down for a free spot until it finds one. The game's
    ; borders ($FF) are free; the free camera fills them with the neighbours' objects (FillBorders), so the look
    ; would go on past the room and wrap. While it looks the bottom one is $FF again (FillBorders fills it next
    ; frame). (Without the camera it is $FF already.)
    ld   a, $FF
    ld   [$DE18], a         ; BORDER_OPEN: fill them again
    ld   [$DE15], a         ; LEDGE (the camera code counts it down)
    ld   hl, $D791
    ld   c, 11
.row:
    ld   [hl+], a
    dec  c
    jr   nz, .row
    jp   $6E45

RoomTransitionHook:
    ; 00:0FBF calls ApplyRoomTransition (02:78E8) here. With the free camera on, a room change's first states
    ; (load the room, its tiles, the scroll targets) follow each other in the same frame instead of one a frame:
    ; Link does not stop for them. A state that waits (switch blocks) stops it.
    call $78E8
AdvanceTransition:          ; (also from the free camera code, when a room change starts after this in a frame)
    ld   a, [$DD46]         ; free camera on?
    and  a
    ret  z
.next:
    ld   a, [$C124]         ; wRoomTransitionState
    and  a
    ret  z
    cp   $04
    ret  nc
    ld   b, a
    push bc
    call $78E8
    pop  bc
    ld   a, [$C124]
    cp   b
    jr   nz, .next
    ret
"""


def hookLabel(name):
    labels = {}
    ASM(HOOK_CODE, HOOK_ADDR, labels_result=labels)
    return {k.upper(): v for k, v in labels.items()}[name]


SPRITE_NEED = 0x7B00
TYPE_SLOTS = 0x7F00


def unplacedTypes(type_slots, placed):
    """Entity types no room places (projectiles, drops...: their sprites are their spawner's) count as using every
    slot; placed types that use no sprite sheet (controllers) use none."""
    for t in range(256):
        if t not in placed and not type_slots[t]:
            type_slots[t] = 0x0F


def spriteNeeds(rom, room, type_slots, placed=None):
    """The sprite sheet each of the 4 slots needs for the entities of an overworld room ($FF: no entity uses it), as
    aesthetics.updateSpriteData works them out; type_slots[type] gets the slots each entity type uses."""
    import entityData
    from roomEditor import RoomEditor
    r = RoomEditor(rom, room)
    values = [None] * 4
    for x, y, entity in r.entities:
        if placed is not None:
            placed.add(entity)
        sprite_data = entityData.SPRITE_DATA.get(entity)
        if callable(sprite_data):
            sprite_data = sprite_data(r)
        if sprite_data is None:
            continue
        for m in range(0, len(sprite_data), 2):
            idx, value = sprite_data[m:m + 2]
            type_slots[entity] |= 1 << idx
            if values[idx] is None:
                values[idx] = value
            elif isinstance(values[idx], set) and isinstance(value, set):
                values[idx] = values[idx].intersection(value)
            elif isinstance(values[idx], set) and value in values[idx]:
                values[idx] = value
    loaded = rom.room_sprite_data_overworld[room] if room < 0x100 else rom.room_sprite_data_indoor[room - 0x100]
    need = bytearray()
    for slot, v in enumerate(values):
        if isinstance(v, set):
            v = loaded[slot] if loaded[slot] in v else min(v)
        need.append(0xFF if v is None else v)
    return need


def addFreeCameraSprites(rom):
    """After the entities are final (enemizer) and updateSpriteData: the SpriteNeed table."""
    bank = rom.banks[BANK]
    type_slots = bytearray(256)
    placed = set()
    data = b"".join(spriteNeeds(rom, room, type_slots, placed) for room in range(256))
    unplacedTypes(type_slots, placed)
    bank[SPRITE_NEED - 0x4000:SPRITE_NEED - 0x4000 + len(data)] = data
    bank[TYPE_SLOTS - 0x4000:TYPE_SLOTS - 0x4000 + 256] = type_slots


def expandRom(rom):
    """Grow the ROM from 1 MB to 2 MB (64 more banks; the cartridge is MBC5)."""
    if len(rom.banks) == 0x40:
        rom.banks += [bytearray(0x4000) for _ in range(0x40)]
        rom.banks[0][0x148] = 0x06


def addFreeCamera(rom):
    expandRom(rom)
    from roomEditor import RoomEditor
    # per room: its map (tiles, attributes) and objects, ROOMS_PER_BANK a bank from MAPS_BANK
    variants = [roomVariant(rom, room) for room in range(256)]
    ts_base, ts_keep = keepTilesets(rom, variants)
    slot = [0]
    def store(room, display, objects):
        bank, index = MAPS_BANK + slot[0] // ROOMS_PER_BANK, slot[0] % ROOMS_PER_BANK
        slot[0] += 1
        tiles, attrs = roomTiles(rom, room, display)
        assert len(objects) == 80
        data = bytes(tiles) + bytes(attrs) + bytes(objects)
        assert all(b == 0 for b in rom.banks[bank][index * ROOM_DATA:(index + 1) * ROOM_DATA])
        rom.banks[bank][index * ROOM_DATA:(index + 1) * ROOM_DATA] = data
        address = 0x4000 + index * ROOM_DATA
        return bank, address & 0xFF, address >> 8
    banks, lows, highs = [], [], []
    for room in range(256):
        variant = variants[room]
        if variant and variant[1] == 0:  # always the other layout
            where = store(room, variant[2], variant[3])
            variants[room] = None
        else:
            where = store(room, None, RoomEditor(rom, room).getTileArray())
        banks.append(where[0])
        lows.append(where[1])
        highs.append(where[2])
    # the rooms' other layouts, and when (VarRoom: whose wOverworldRoomStatus, $FF: none; VarMask: its bits)
    var_room, var_mask, var_bank, var_lo, var_hi = [0xFF] * 256, [0] * 256, [0] * 256, [0] * 256, [0] * 256
    for room, variant in enumerate(variants):
        if variant:
            var_room[room], var_mask[room] = variant[0], variant[1]
            var_bank[room], var_lo[room], var_hi[room] = store(room, variant[2], variant[3])
    attr_banks = [_read(rom, ATTR_BANKS[0], ATTR_BANKS[1] + room)[0] for room in range(256)]
    attr_addrs = [int.from_bytes(_read(rom, ATTR_POINTERS[0], ATTR_POINTERS[1] + room * 2, 2), "little") for room in range(256)]
    # indoors: the rooms of the caves, 16 a bank after the overworld's
    indoor_bank = MAPS_BANK + (slot[0] + ROOMS_PER_BANK - 1) // ROOMS_PER_BANK
    indoor_slot, slots = [0xFF] * 1024, 0
    indoor_anim = [0xFF] * 1024
    slot_open = []  # per slot: its room's IndoorOpen (by its first slot, IndoorSlot)
    slot_sprites, indoor_type_slots, slot_mask = bytearray(), bytearray(256), []
    indoor_placed = set()
    for w, (m, rooms, masks, groups) in enumerate(indoorWorlds(rom)):
        for r, (objs, tiles, attrs) in sorted(rooms.items()):
            indoor_slot[w * 256 + (r & 0xFF)] = slots
            if groups[r] is not None:
                indoor_anim[w * 256 + (r & 0xFF)] = groups[r]
            # one map per combination of the status bits its objects use (bombed walls, opened chests...), in
            # the order of those bits taken together (RoomMap)
            mask = indoorStatusMask(objs)
            bits = [1 << b for b in range(8) if mask >> b & 1]
            assert len(bits) <= 3, "room %03X: too many status objects" % r
            floor = RoomEditor(rom, r).floor_object & 0x0F
            sprites = spriteNeeds(rom, r, indoor_type_slots, indoor_placed)
            for v in range(1 << len(bits)):
                status = sum(bit for n, bit in enumerate(bits) if v >> n & 1)
                shown = indoorStatusObjects(objs, floor, status)
                tiles, attrs = indoorTiles(rom, m, shown)
                assert slots < 256
                bank, index = indoor_bank + slots // 16, slots % 16
                data = bytes(tiles) + bytes(attrs) + bytes(shown)
                assert all(b == 0 for b in rom.banks[bank][index * ROOM_DATA:(index + 1) * ROOM_DATA])
                rom.banks[bank][index * ROOM_DATA:(index + 1) * ROOM_DATA] = data
                slot_sprites += sprites
                slot_mask.append(mask if v == 0 else 0)
                slot_open.append(masks[r] if v == 0 else 0)
                slots += 1
    open_mask, need_ts, tileset, area_group, keep_edge, glide_edge, keep_anim = roomKeys(rom, variants, [k or b for b, k in zip(ts_base, ts_keep)])
    # such a room loads the tileset of the rooms of its area next to it, when they have one (after a warp too)
    for room, area in enumerate(areaRooms(open_mask)):
        x, y = room & 0x0F, room >> 4
        others = set(tileset[r] for r in area if abs((r & 0x0F) - x) <= 1 and abs((r >> 4) - y) <= 1
                     and tileset[r] != TILESET_KEEP)
        if ts_keep[room] and len(others) == 1:
            ts_base[room], ts_keep[room] = others.pop(), 0
            tileset[room] = ts_base[room]
    area_anim = [0xFF if g is None else g for g in area_group]
    def table(label, values):
        return "%s:\n" % label + "".join("    db   %s\n" % ", ".join("$%02X" % v for v in values[n:n + 16]) for n in range(0, len(values), 16))
    data = "\n" + table("ObjTiles", _read(rom, OVERWORLD_TILEMAP[0], OVERWORLD_TILEMAP[1], 0x400))
    assert all(where == (MAPS_BANK + room // ROOMS_PER_BANK, (0x4000 + room % ROOMS_PER_BANK * ROOM_DATA) & 0xFF,
                         (0x4000 + room % ROOMS_PER_BANK * ROOM_DATA) >> 8)
               for room, where in enumerate(zip(banks, lows, highs)))  # (MapAddress)
    data += "MapAddr:\n" + "".join("    dw   $%04X\n" % (0x4000 + n * ROOM_DATA) for n in range(ROOMS_PER_BANK))
    assert all(b < 0x40 and a & 0xFF in (0x00, 0x20, 0x40) for a, b in zip(attr_addrs, attr_banks))
    data += table("AttrBank", [b | (a & 0xFF) << 1 for a, b in zip(attr_addrs, attr_banks)])
    data += table("AttrHi", [a >> 8 for a in attr_addrs])
    # TsKey: bit 7: a room that keeps an overworld tileset (TilesetPick), with its own (NeedTs never compares those)
    data += table("OpenMask", open_mask) + table("NeedTs", need_ts) + table("GlideEdge", glide_edge)
    assert 0xFF not in keep_anim[::3]
    data += table("KeepAnim", keep_anim + [0xFF])
    data += table("TsKey", [b | 0x80 if k else t for t, b, k in zip(tileset, ts_base, ts_keep)])
    data += table("ExitMask", [exitMask(rom, room, variants) for room in range(256)])
    data += table("WallMask", wallMask(rom, 0x0AD4) + wallMask(rom, 0x0BD4))
    data += table("IndoorObjTiles", _read(rom, INDOOR_TILEMAP[0], INDOOR_TILEMAP[1], 0x400))
    data += table("SlotOpen", slot_open) + table("IndoorSlot", indoor_slot)
    anim_list = []  # (world, room, 4 groups: AreaAnimation) of the rooms that need other animated tiles groups, then $FF
    for world, values in enumerate([area_anim] + [indoor_anim[w * 256:w * 256 + 256] for w in range(4)]):
        anim_list += [b for room, groups in enumerate(values) if groups != 0xFF for b in (world, room) + groups]
    data += table("AreaAnim", anim_list + [0xFF])
    unplacedTypes(indoor_type_slots, indoor_placed)
    data += table("SlotSprites", slot_sprites) + table("IndoorTypeSlots", indoor_type_slots)
    data += table("SlotMask", slot_mask)
    data += table("IndoorMapIds", INDOOR_MAPS)
    data += table("IndoorAttrLo", [indoorAttrAddress(rom, m) & 0xFF for m in INDOOR_MAPS])
    data += table("IndoorAttrHi", [indoorAttrAddress(rom, m) >> 8 for m in INDOOR_MAPS])
    data += "SlotAddr:\n" + "".join("    dw   $%04X\n" % (0x4000 + n * ROOM_DATA) for n in range(16))
    var_rooms = [room for room in range(256) if var_room[room] != 0xFF]
    assert len(var_rooms) < 0xFF
    data += table("VarIndex", [var_rooms.index(room) if room in var_rooms else 0xFF for room in range(256)])
    data += table("VarList", [b for room in var_rooms
                              for b in (var_room[room], var_mask[room], var_bank[room], var_lo[room], var_hi[room])] or [0])
    import os
    src = CODE
    for label in os.environ.get("FC_ABLATE", "").split():
        assert ("\n%s:\n" % label) in src, label
        src = src.replace("\n%s:\n" % label, "\n%s:\n    ret\n" % label)
    code_labels = {}
    code = binascii.unhexlify(ASM(src % {"map_w": MAP_W, "map_h": MAP_H, "bank": BANK, "indoor_bank": indoor_bank,
                                         "maps_bank": MAPS_BANK, "rooms_per_bank": ROOMS_PER_BANK,
                                         "advance": hookLabel("ADVANCETRANSITION")} + data, CODE_ADDR,
                                  labels_result=code_labels))
    code_labels = {k.upper(): v for k, v in code_labels.items()}
    bank = rom.banks[BANK]
    end = CODE_ADDR - 0x4000 + len(code)
    assert end <= SPRITE_NEED - 0x4000, "free camera: %d bytes too many for bank $%02X" % (end - SPRITE_NEED + 0x4000, BANK)
    assert all(b == 0 for b in bank[:end]), "free camera: bank $%02X space in use" % BANK
    bank[CODE_ADDR - 0x4000:end] = code

    bounds = binascii.unhexlify(ASM(BOUNDS_CODE, BOUNDS_ADDR))
    assert all(b == 0 for b in rom.banks[2][BOUNDS_ADDR - 0x4000:BOUNDS_ADDR - 0x4000 + len(bounds)])
    rom.banks[2][BOUNDS_ADDR - 0x4000:BOUNDS_ADDR - 0x4000 + len(bounds)] = bounds
    hook = binascii.unhexlify(ASM(HOOK_CODE, HOOK_ADDR))
    assert BOUNDS_ADDR + len(bounds) <= HOOK_ADDR
    assert all(b == 0 for b in rom.banks[2][HOOK_ADDR - 0x4000:HOOK_ADDR - 0x4000 + len(hook)])
    rom.banks[2][HOOK_ADDR - 0x4000:HOOK_ADDR - 0x4000 + len(hook)] = hook
    # 02:6C99-6CB5: the edge checks, then .verticalTransition (6CB6), .horizontalTransition (6D13), .return (6E09)
    rom.patch(0x02, 0x2C99, "1E02F099FE0C38151CFE8430101E01F098FE0438651DFE9C3060C3096E", ASM("""
        call $%04X
        jp   z, $6E09
        bit  1, e
        jr   nz, vertical
        jp   $6D13
    vertical:
        jp   $6CB6
    """ % BOUNDS_ADDR, 0x6C99), fill_nop=True)
    rom.patch(0x02, 0x3ABD, "CDFE37", ASM("call $%04X" % HOOK_ADDR))  # LoadRoomEntitiesHook
    transition = hookLabel("ROOMTRANSITIONHOOK")
    ledge = hookLabel("LEDGEROOMCHANGE")  # call LedgeRoomChange / jr c, $6E09 / nop
    rom.patch(0x02, 0x2DFA, "F099FE883809", "CD%02X%02X380A00" % (ledge & 0xFF, ledge >> 8))
    rom.patch(0x00, 0x0FC4, "CDE878", ASM("call $%04X" % transition))  # RoomTransitionHook
    # 00:0D5B: the tileset of an overworld room from TilesetPick (the game's 8x8 table, or the 16x16 one of
    # patches.overworld.patchOverworldTilesets, is in TsBase, with the camera shop exception)
    assert perRoomTilesets(rom) or bytes(rom.banks[0][0x0D5B:0x0D79]) == binascii.unhexlify(
        "FE0720013C57CB3FCB3FE6F85F7ACB3FE607B35F160021736E19F0945F7E")
    pick = binascii.unhexlify(ASM("""
        ld   e, a               ; the room
        ld   a, [$DBAF]         ; wCurrentBank (interrupts switch back to it)
        push af
        ld   a, $%02X
        ld   [$DBAF], a
        ld   [$2100], a
        call $%04X              ; TilesetPick
        ld   d, a
        pop  af
        ld   [$DBAF], a
        ld   a, $20
        ld   [$2100], a
        ld   a, d
    """ % (BANK, code_labels["TILESETPICK"]), 0x0D5B))
    assert len(pick) <= 0x0D79 - 0x0D5B
    rom.banks[0][0x0D5B:0x0D79] = pick + b"\x00" * (0x0D79 - 0x0D5B - len(pick))
    assert bytes(rom.banks[0][0x0D80:0x0D8B]) in (binascii.unhexlify("FE1A2007F0F6FE3720077E"), bytes(11))
    rom.banks[0][0x0D80:0x0D8B] = bytes(11)  # (the camera shop exception: in TsBase)
    rom.patch(0x02, 0x098D, "CD456E", ASM("call $%04X" % hookLabel("LEDGELANDING")))
    # The entity loop runs entities of neighbour rooms in their room's context (bank $3E FreeCameraLoop)
    rom.patch(0x00, 0x39EE, ASM("ld b, $00\nld c, $0F"), ASM("ld a, $1E\nrst 8\nret"))
    addFreeCameraSprites(rom)
    return CODE_ADDR
