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
from patches import banks, tilecolors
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
    rule(0x34D2, b"\xCB\x63", OW_CHANGED, (0xA0,), 0xA1)  # chest opened
    masks = set(rules[o][1] for o in logic if o in rules)
    if len(masks) > 1 and rules.get(0xA0):  # (a random overworld's cave to bomb next to a chest: the chest looks closed from next door)
        del rules[0xA0]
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
INDOOR_MAPS = (0x0A, 0x11, 0x14, 0x1F, 0x10)  # cave tilesets A, B, Kanalet Castle, the water caves, houses (WORLD 1-5)
# Houses: only the rooms of one house that Link walks between (the edges of other house rooms lead to unrelated ones:
# the Seashell Mansion's hall to an Animal Village room; Animal Village house 1's other room is half a cave): Papahl's
HOUSE_JOINS = {0x10: ((0x2A5, "R"),)}
INDOOR_TILEMAP = (0x08, 0x43B0)  # IndoorObjectsTilemapCGB: 4 tiles per object
INDOOR_ATTR_POINTERS = (0x1A, 0x5E76 + 0x400)  # BGAttributesPointers_IndoorsB, by map * 2 (bank $24)
INDOOR_ATTR_BANK = 0x24
DUNGEON_ATTR_POINTERS = (0x1A, 0x5E76 + 0x200)  # BGAttributesPointers_IndoorsA, by map * 2 (bank $23): maps 0-8
DUNGEON_ATTR_BANK = 0x23
INDOOR_ATTR_SPECIAL = {(0x0A, 0xFD), (0x11, 0xC0), (0x11, 0xC1), (0x1F, 0xEB), (0x1F, 0xEC)}  # other tables
INDOOR_TILESETS = (0x20, 0x6EB3)  # IndoorsTilesetsTable by room, +$100 for the indoors B rooms; $FF: keep
INDOOR_PALETTE_MAPS = (0x21, 0x4413)  # IndoorPaletteMaps by map - $0A: a palette per room
INDOOR_PHYSICS = (0x08, 0x4AD4 + 0x100)  # Indoors1ObjectPhysicFlags
OBJECT_VOID = 0xDF  # caves: the black outside the walls
LAYOUTS = (0x14, 0x0220)  # MapLayout0..: per map below $0B, its 8x8 room ids (00:1909)
INTERIOR_PALETTES = (0x21, 0x443F)  # InteriorPalettes: per palette index (IndoorPaletteMaps), its 8 BG palettes
INDOOR_TILES = (0x2D, 0x5000)  # IndoorTiles (CGB bank): per tileset $100 bytes, to VRAM $9000 (00:062F)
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


def indoorObjects(rom, room, dungeon=False):
    """The 10x8 objects of an indoor room as LoadRoom builds them: floor, template walls, objects (a dungeon's
    shutters open: they shut once Link is in, 00:3664)."""
    from roomEditor import RoomEditor
    re = RoomEditor(rom, room)
    if dungeon:
        for o in re.objects:
            if o.type_id is not None and 0xF0 <= o.type_id <= 0xF3:
                o.type_id += 4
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
DUNGEON_STATUS_OBJECTS = {  # and in dungeons the key doors (00:35FA): open with the room's door bits
    0x2D: (0x04, 0x43), 0x2E: (0x04, 0x44), 0x2F: (0x08, 0x8C), 0x30: (0x08, 0x08),  # top, bottom
    0x31: (0x02, 0x09), 0x32: (0x02, 0x0A), 0x33: (0x01, 0x0B), 0x34: (0x01, 0x0C),  # left, right
}
INDOOR_STATUS_APPEAR = {0xA1: 0x10, 0xBF: 0x10}  # a chest, hidden stairs: only once the bit is set (else floor)


def indoorStatusObjects(objects, floor, status, dungeon=False):
    """The objects LoadRoom shows for a room status."""
    changes = {**INDOOR_STATUS_OBJECTS, **(DUNGEON_STATUS_OBJECTS if dungeon else {})}
    result = []
    for o in objects:
        if o in changes and status & changes[o][0]:
            o = changes[o][1]
        elif o in INDOOR_STATUS_APPEAR and not status & INDOOR_STATUS_APPEAR[o]:
            o = floor
        result.append(o)
    return result


def indoorStatusMask(objects, dungeon=False):
    changes = {**INDOOR_STATUS_OBJECTS, **(DUNGEON_STATUS_OBJECTS if dungeon else {})}
    return sum(set(changes[o][0] for o in objects if o in changes) |
               set(INDOOR_STATUS_APPEAR[o] for o in objects if o in INDOOR_STATUS_APPEAR))


def indoorAttrAddress(rom, map_id):
    pointers = DUNGEON_ATTR_POINTERS if map_id <= 8 else INDOOR_ATTR_POINTERS
    return int.from_bytes(_read(rom, pointers[0], pointers[1] + map_id * 2, 2), "little")


def indoorAttrBank(map_id):
    return DUNGEON_ATTR_BANK if map_id <= 8 else INDOOR_ATTR_BANK


def indoorTiles(rom, map_id, objects):
    """(tiles, attributes) of an indoor room of map map_id, 20x16 each."""
    base = indoorAttrAddress(rom, map_id)
    tiles, attrs = bytearray(ROOM_W * ROOM_H), bytearray(ROOM_W * ROOM_H)
    for n, obj in enumerate(objects):
        x, y = (n % 10) * 2, (n // 10) * 2
        t = _read(rom, INDOOR_TILEMAP[0], INDOOR_TILEMAP[1] + obj * 4, 4)
        a = _read(rom, indoorAttrBank(map_id), base + obj * 4, 4)
        for i, (dx, dy) in enumerate(((0, 0), (1, 0), (0, 1), (1, 1))):
            tiles[(y + dy) * ROOM_W + x + dx] = t[i]
            attrs[(y + dy) * ROOM_W + x + dx] = a[i]
    return tiles, attrs


def _walkable(rom, obj):
    """Link walks on it (not $DF: the black outside a cave's walls, which the game lets him walk on, between caves)"""
    flags = rom.banks[INDOOR_PHYSICS[0]][INDOOR_PHYSICS[1] - 0x4000 + obj]
    return obj != OBJECT_VOID and flags not in (0x01, 0x04, 0x50, 0x51, 0x60, 0xFE) and flags & 0xF0 not in (0x80, 0xD0)


def _exitDoor(rom, obj):
    """A door out of a house or cave (its warp: the room's): on a room's edge it leads outside, not to the room next
    to it on the map"""
    return 0x7C <= rom.banks[INDOOR_PHYSICS[0]][INDOOR_PHYSICS[1] - 0x4000 + obj] <= 0x7F


def caveMembers(rom, objects):
    """{map: rooms} reachable on foot (inside rooms too) from the warps into each of INDOOR_MAPS, the room edges
    crossed {(room, direction)} (not through a door out: _exitDoor; only to the room next to it by number: the
    camera's), and {room: the maps of the warps into it}. objects: room -> its objects."""
    from roomEditor import RoomEditor, ObjectWarp
    def neighbour(m, r, step):  # the room the game goes to: maps below $0B by their 8x8 layout (02:7A4C), else by number
        if m >= 0x0B:
            return r + step if step in (16, -16) or (r + step) >> 4 == r >> 4 else None
        layout = rom.banks[LAYOUTS[0]][LAYOUTS[1] + m * 64:LAYOUTS[1] + m * 64 + 64]
        if (r & 0xFF) not in layout:
            return None
        i = layout.index(r & 0xFF) + {1: 1, -1: -1, 16: 8, -16: -8}[step]
        return (r & 0xF00) | layout[i] if 0 <= i < 64 and layout[i] else None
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
    members, crossed, entered = {}, set(), {}
    for room in range(0x300):
        try:
            warps = [o for o in RoomEditor(rom, room).objects if isinstance(o, ObjectWarp)]
        except Exception:
            continue
        for warp in warps:
            if warp.warp_type != 0:
                entered.setdefault(warp.room, set()).add(warp.map_nr)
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
                    n = neighbour(warp.map_nr, r, step)
                    if n is None or n >> 8 != r >> 8 or objects(n) is None:
                        continue
                    numbered = n == r + step and (direction not in "RL" or n >> 4 == r >> 4)
                    for i in range(count):
                        if mine(i) in comp and not _exitDoor(rom, objects(r)[mine(i)]) \
                                and not _exitDoor(rom, objects(n)[theirs(i)]):
                            other = area(n, theirs(i))
                            if other is not None:
                                if numbered:
                                    crossed.add((r, direction))
                                if (n, other) not in seen:
                                    seen.add((n, other))
                                    todo.append((n, other))
            members.setdefault(warp.map_nr, set()).update(r for r, _ in seen)
    return members, crossed, entered


def sideViewRooms(rom):
    """{(map, room)} of the side-view rooms a warp leads to (hIsSideScrolling: its type 2)."""
    from roomEditor import RoomEditor
    found = set()
    for room in range(0x400):
        try:
            found |= {(w.map_nr, w.room) for w in RoomEditor(rom, room).getWarps() if w.warp_type == 2}
        except Exception:
            continue
    return found


def indoorWorlds(rom):
    """Per world (INDOOR_MAPS): {room low byte: (objects, tiles, attributes)} of the rooms the free camera works in
    (theirs alone, not dark, not side-scrolling), their OpenMask (as the overworld's), their animated tiles groups
    (areaMasks) and their rows of the emulator's per-room BG table (helper 8: each room shows with its own palettes,
    tileset and animated tiles, so any rooms Link walks between fit together)."""
    cache = {}
    def objects(room):
        if room not in cache:
            try:
                cache[room] = indoorObjects(rom, room)
            except Exception:
                cache[room] = None
        return cache[room]
    members, crossed, entered = caveMembers(rom, objects)
    side_view = sideViewRooms(rom)
    owners = {}
    for m, rooms in members.items():
        for r in rooms:
            owners.setdefault(r, set()).add(m)
    for r, maps in entered.items():  # a room entered under another map is its house or cave, not this one's
        if r in owners:
            owners[r] |= maps
    opposite = {"R": ("L", 1), "L": ("R", -1), "D": ("U", 16), "U": ("D", -16)}
    for m, joins in HOUSE_JOINS.items():  # houses: only those
        joined = set((r, d) for r, d in joins) | set((r + opposite[d][1], opposite[d][0]) for r, d in joins)
        members[m] = set(r for r, d in joined) & members.get(m, set())
        crossed = set(c for c in crossed if c[0] not in members[m] or c in joined)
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
            if owners[r] != {m} or (m, r & 0xFF) in INDOOR_ATTR_SPECIAL or OBJECT_TORCH_UNLIT in objs or (m, r) in side_view:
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
        def fits(shown, r):  # (the emulator draws each room with its own: RoomBg)
            return True
        def bgRow(r):  # the room's row of the per-room BG table (as roomBgTable's; its tiles: $100 bytes)
            pointer = _read(rom, INTERIOR_PALETTES[0], INTERIOR_PALETTES[1] + palette(r) * 2, 2)
            t = effective(r)
            tiles = bytes([0, 0]) if t is None or t == 0xFF else bytes([INDOOR_TILES[0], (INDOOR_TILES[1] >> 8) + t])
            page = ANIMATED_PAGES.get(animation[r])
            anim = bytes([0, 0]) if page is None else bytes([ANIMATED_TILES[0], (ANIMATED_TILES[1] >> 8) + page])
            return bytes([INTERIOR_PALETTES[0], pointer[0], pointer[1]]) + tiles + anim + bytes([1])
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
            own = {r & 0xFF: animation[r] for r in rooms if r & 0xF00 == high}
            every = set(own.values())
            groups_of = lambda rs: every  # (each room shows its own group: the emulator's)
            groups_of.own = own
            # (merge: rooms in an L join too, E5-E6-F6 of the water caves: the camera keeps away from the corner)
            low, group = areaMasks({r & 0xFF: mask for r, mask in masks.items() if r & 0xF00 == high}, groups_of, merge=True)
            areas.update({high + r: mask for r, mask in low.items()})
            groups.update({high + r: g for r, g in group.items()})
        worlds.append((m, rooms, areas, groups, {r: bgRow(r) for r in rooms}))
    return worlds


# Dungeons: their rooms are placed by the map's 8x8 layout (the game's room changes, 02:7A4C), not by number. The
# camera joins only the rooms listed (open rooms and wide walkways that hide nothing, Tail Cave first), by the
# layout: each room has a virtual number, (row + 1) * 16 + column + 1, that the camera's room geometry uses (VTAB: per
# world, the virtual number of each room, then the room at each virtual number; 0: none).
DUNGEON_MAPS = (0x00, 0x01, 0x02, 0x03, 0x04, 0x05, 0x07)  # WORLD DUNGEON_WORLD on
DUNGEON_WORLD = len(INDOOR_MAPS) + 1
DUNGEON_JOINS = {  # (room, "R": the one right of it / "D": below it)
    0x00: ((0x104, "R"),  # Tail Cave: the rooms by the first key
           (0x107, "R"), (0x108, "R"), (0x10D, "R"), (0x10E, "R"), (0x107, "D"), (0x108, "D"), (0x109, "D"),  # the hall
           (0x116, "R"), (0x113, "D"), (0x113, "R"),  # the entrance's
           (0x11D, "D"), (0x11C, "D"),  # the west side
           (0x10D, "D"), (0x112, "R"), (0x115, "R")),  # (to try: a door and two shutters)
}
# Side-view rooms (hIsSideScrolling): the left ones of two side by side (in side view only those edges lead to a room; up and
# down lead out). Not the bosses' (1EF/1FF, 2E8/2F8), nor single ones
SIDE_JOINS = {
    0x00: (0x118, 0x11A), 0x01: (0x13A, 0x13C, 0x13E), 0x02: (0x1AA,), 0x03: (0x11E, 0x15E, 0x17C),
    0x04: (0x1A2, 0x1A4, 0x1A6, 0x1A8), 0x05: (0x1D8, 0x1DA, 0x1DC), 0x07: (0x260, 0x262, 0x264, 0x266, 0x268, 0x26A),
}
# A cave's side-view rooms, a WORLD of their own after the dungeons' (map, the left room, the map whose attributes they take:
# 1A:65D9): under Kanalet Castle. (The game exits them by Link's height, 02:6C92, not by the room's edge)
SIDE_CAVES = ((0x1F, 0x1EB, 0x14),)
DUNGEON_LAYOUTS = {0x00: 0x30A2C801, 0x01: 0xF8801C9B, 0x02: 0xFC6B86BD, 0x03: 0x8907821E, 0x04: 0xBD9743AA, 0x05: 0x8BEC34D4,
                   0x07: 0xC5203D38}  # crc32 of each one's 8x8 layout in the game: when a setting changes it (no
# dungeons, dungeon chain), the camera leaves that dungeon alone
DUNGEON_PALETTES = (0x21, 0x43EF)  # DungeonPalettesA, by map * 2: a dungeon's BG palettes
SIDE_PALETTES = (0x21, 0x4401)  # DungeonPalettesB: its side-view rooms'
SIDE_PALETTES_SPECIAL = {r: 0x6750 for r in (0x264, 0x265, 0x266, 0x267, 0x26A, 0x26B)}  # (21:4143: Turtle Rock's with lava)
WORLDS_BANK = banks.CAMERA_WORLDS
VTAB_ROM = 0x4000    # WORLDS_BANK: the dungeon worlds' VTAB, $200 each
SLOT_TABLE = 0x6000  # WORLDS_BANK: per WORLD ($100 each) each room's first slot (IndoorSlotOf; $FF: not the camera's)


def dungeonLayout(rom, m):
    """{room: its virtual number} of the rooms of a dungeon's 8x8 layout."""
    layout = rom.banks[LAYOUTS[0]][LAYOUTS[1] + m * 64:LAYOUTS[1] + m * 64 + 64]
    return {indoorRoom(m, low): (i // 8 + 1) * 16 + i % 8 + 1 for i, low in enumerate(layout) if low}


def dungeonWorlds(rom):
    """As indoorWorlds, for DUNGEON_MAPS, then SIDE_CAVES: per world (map, rooms, their OpenMask, animated tiles groups,
    rows of the per-room BG table by virtual number, VTAB)."""
    from roomEditor import RoomEditor
    worlds = []
    for m, cave, attrs_of in [(m, None, m) for m in DUNGEON_MAPS] + list(SIDE_CAVES):
        layout = rom.banks[LAYOUTS[0]][LAYOUTS[1] + m * 64:LAYOUTS[1] + m * 64 + 64]
        if cave is None and binascii.crc32(bytes(layout)) != DUNGEON_LAYOUTS[m]:
            worlds.append((m, {}, {}, {}, {}, bytes(0x200)))  # no rooms: the camera stays off in it
            continue
        place = dungeonLayout(rom, m) if cave is None else {cave: 0x22, cave + 1: 0x23}
        room_at = {v: r for r, v in place.items()}
        joined = set()  # (room, the step to the room it is joined to)
        side_left = SIDE_JOINS.get(m, ()) if cave is None else (cave,)
        side = [n for r in side_left for n in (r, room_at[place[r] + 1])]
        for r, d in (DUNGEON_JOINS.get(m, ()) if cave is None else ()) + tuple((r, "R") for r in side_left):
            step = {"R": 1, "D": 16}[d]
            n = room_at.get(place[r] + step)
            assert n is not None, "no room %s of %03X" % (d, r)
            joined |= {(r, step), (n, -step)}
        rooms = {}
        for r in sorted(set(r for r, _ in joined)):
            objs = indoorObjects(rom, r, dungeon=True)
            assert OBJECT_TORCH_UNLIT not in objs, "room %03X is dark" % r
            tiles, attrs = indoorTiles(rom, attrs_of, objs)
            rooms[r] = (objs, tiles, attrs)
        masks = {}
        for r in rooms:
            mask = 0
            for bit, index in enumerate((0, 1, 2, 3, 5, 6, 7, 8)):
                step = (index // 3 - 1) * 16 + index % 3 - 1
                if room_at.get(place[r] + step) in rooms and (index not in (1, 3, 5, 7) or (r, step) in joined):
                    mask |= 1 << bit  # (a corner: the rectangles of areaMasks need its sides open too)
            masks[r] = mask
        animation = {r: RoomEditor(rom, r).animation_id for r in rooms}
        every = set(animation.values())
        groups_of = lambda rs: every  # (each room shows its own group: the emulator's)
        groups_of.own = {place[r]: animation[r] for r in rooms}
        low, group = areaMasks({place[r]: mask for r, mask in masks.items()}, groups_of)
        assert not any((a in side) != (room_at[place[a] + step] in side) for a, step in joined)
        if cave is None:
            pointer = _read(rom, DUNGEON_PALETTES[0], DUNGEON_PALETTES[1] + m * 2, 2)
            side_pointer = _read(rom, SIDE_PALETTES[0], SIDE_PALETTES[1] + m * 2, 2)
        else:  # (as indoorWorlds')
            palette_map = int.from_bytes(_read(rom, INDOOR_PALETTE_MAPS[0], INDOOR_PALETTE_MAPS[1] + (m - 0x0A) * 2, 2), "little")
            of = [_read(rom, INDOOR_PALETTE_MAPS[0], palette_map + (r & 0xFF))[0] for r in rooms]
            assert len(set(of)) == 1
            pointer = side_pointer = _read(rom, INTERIOR_PALETTES[0], INTERIOR_PALETTES[1] + of[0] * 2, 2)
        def tileset(r):
            return _read(rom, INDOOR_TILESETS[0], INDOOR_TILESETS[1] + (0x100 if r >= 0x200 else 0) + (r & 0xFF))[0]
        def bgRow(r):  # (as indoorWorlds')
            t = tileset(r)
            if t == 0xFF:  # the tiles of the room Link comes from: the same from every side, or none
                seen = set(tileset(n) for n in rooms if (r, place[n] - place[r]) in joined and tileset(n) != 0xFF)
                t = seen.pop() if len(seen) == 1 else None
            tiles = bytes([0, 0]) if t is None or r in side else bytes([INDOOR_TILES[0], (INDOOR_TILES[1] >> 8) + t])
            page = ANIMATED_PAGES.get(animation[r])
            anim = bytes([0, 0]) if page is None else bytes([ANIMATED_TILES[0], (ANIMATED_TILES[1] >> 8) + page])
            pal = pointer  # (side view: the same tiles in all its rooms, 00:2F24)
            if r in side:
                pal = SIDE_PALETTES_SPECIAL[r].to_bytes(2, "little") if r in SIDE_PALETTES_SPECIAL else side_pointer
            return bytes([DUNGEON_PALETTES[0], pal[0], pal[1]]) + tiles + anim + bytes([1])
        vtab = bytearray(0x200)
        for r, v in place.items():
            vtab[r & 0xFF] = v
            vtab[0x100 + v] = r & 0xFF
        worlds.append((m, rooms, {r: low[place[r]] for r in rooms}, {r: group[place[r]] for r in rooms},
                       {place[r]: bgRow(r) for r in rooms}, bytes(vtab)))
    return worlds


AREA_UNIONS = (  # overworld areas made by hand (areaMasks): rectangles, so the view stays level along every edge
    (None, (0x82, 0x83, 0x92, 0x93)),  # Mabe Village's north end: the rooster, the shop and up the stairs
    (None, (0x81, 0x91)),  # the fishing pond and the room below it, on their own
)


def areaMasks(masks, groups, unions=(), tileset=None, merge=False):
    """ALttP-style areas: {room: OpenMask} (rooms of one 16x16 map) cut into rectangles whose rooms all fit in the
    view together (each pair next to each other, both ways), the biggest first. The returned masks keep only the
    rooms of the same rectangle: the camera follows Link within his area, and stops at its edges (the game scrolls to
    the next area itself). A rectangle never has a closed corner, so the view never jumps from one side to another.
    merge: then areas next to each other join where all their rooms fit together as a union's do, with one tileset:
    the room changes between them are quick, the camera keeps away from the closed corners (MoveCamera, CornerClamp).
    groups(rooms): the animated tiles groups that show all these rooms right: per room and side the camera looks
    to (bit 0: right, bit 1: down), one has to show the rooms of its area the view shows then (2x2 at most).
    Next to a closed corner the view does not stay level as Link walks along (it moves away from the corner): no
    scroll there instead.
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
    hand = set()  # (the unions' areas join others too: a scroll only where the rooms cannot be on screen together)
    def mergeable(rooms):  # the closed corners if these rooms can be one area (as a union), else None
        if not all(joined(a, b) for a in rooms for b in rooms
                   if abs((a & 0x0F) - (b & 0x0F)) + abs((a >> 4) - (b >> 4)) == 1):
            return None
        if tileset is not None and len(set(tileset[r] for r in rooms) - {TILESET_KEEP}) > 1:
            return None
        shut = set(frozenset((a, b)) for a in rooms for b in rooms
                   if abs((a & 0x0F) - (b & 0x0F)) == 1 and abs((a >> 4) - (b >> 4)) == 1
                   and not (joined(a, b) and joined(b, a)))
        for r in rooms:
            block = [r, r + 1, r + 16, r + 17]
            if (r & 0x0F) < 15 and all(b in rooms for b in block) and not groups(block):
                shut |= {frozenset((r, r + 17)), frozenset((r + 1, r + 16))}
        if not all(g is None or g for r in rooms for g in sideGroups(r, rooms, shut)):
            return None
        return shut
    merging = merge
    while merging:
        merging = False
        for r in sorted(masks):
            for n in ((r + 1,) if (r & 0x0F) < 15 else ()) + (r + 16,):
                if r in hand or n in hand or n not in masks or n in member[r] or not (joined(r, n) and joined(n, r)):
                    continue
                rooms = set(member[r]) | set(member[n])
                shut = mergeable(rooms)
                if shut is None:
                    continue
                closed |= shut
                rooms = frozenset(rooms)
                for o in rooms:
                    member[o] = rooms
                merging = True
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
            if 0 <= nx < 16 and 0 <= ny < 16 and n in member[r] and frozenset((r, n)) not in closed:
                keep |= 1 << bit
        result[r] = mask & keep
    return result, group


def wallMask(rom, physics, kept=(0x01, 0x30, 0x60)):
    """32 bytes, bit n of byte o/8 for object o: one the borders keep (bank 8 physics flags at physics, kept: walls:
    $01, $30 bushes and rocks, $60 are walls to 02:6F5F; not $E9, the cliffs' jump, 02:6E8A)"""
    flags = rom.banks[0x08][physics:physics + 0x100]
    walls = [o for o in range(256) if flags[o] in kept and o != 0xE9]
    return [sum(1 << b for b in range(8) if n * 8 + b in walls) for n in range(32)]


# Physics Link leaves a room by (EdgeShut): none, stairs, door, shallow water, grass, deep water, wide stairs, a jump
# down (the overworld's ledges), an open door
EDGE_PASS = (0x00, 0x02, 0x03, 0x05, 0x06, 0x07, 0x0A, 0x10, 0x70)


def edgePass(rom, physics):
    """32 bytes, bit n of byte o/8 for object o: its physics (bank 8 at physics) is one of EDGE_PASS"""
    flags = rom.banks[0x08][physics:physics + 0x100]
    return [sum(1 << b for b in range(8) if flags[n * 8 + b] in EDGE_PASS) for n in range(32)]


# Link's borders (BorderCells), overworld and indoors, keep these objects (physics, bank 8): the walls, and the
# ground that goes on across a line: shallow and deep water, lava, the currents
BORDER_KEPT = (0x01, 0x30, 0x60, 0x05, 0x07, 0x0B, 0xF4, 0xF5, 0xF6, 0xF7)


def contextEdges(rom, var_maps):
    """EDGES (ContextFill), per overworld room 36 bytes: its left column, right column, top row, bottom row (8, 8, 10,
    10 objects, from its camera map) as the rooms next to it see them in an entity pass: the objects the borders
    keep (BORDER_KEPT), the rest ground ($04, GROUND). A room with another layout (var_maps: room -> (bank, address)
    of that one): $FF first in each, its two layouts after the 256 rooms (VarList order: VarEntry)."""
    mask = wallMask(rom, 0x0AD4, BORDER_KEPT)
    maps = [(MAPS_BANK + room // ROOMS_PER_BANK, (room % ROOMS_PER_BANK) * ROOM_DATA) for room in range(256)]
    for room in sorted(var_maps):
        maps += [maps[room], (var_maps[room][0], var_maps[room][1] - 0x4000)]
    out = bytearray()
    for n, (bank, at) in enumerate(maps):
        at += ROOM_W * ROOM_H * 2
        objects = rom.banks[bank][at:at + 80]
        cells = [[objects[r * 10] for r in range(8)], [objects[r * 10 + 9] for r in range(8)], list(objects[0:10]), list(objects[70:80])]
        for part in cells:
            part = [o if mask[o >> 3] >> (o & 7) & 1 else 0x04 for o in part]
            assert part[0] != 0xFF
            if n in var_maps:
                part[0] = 0xFF
            out += bytes(part)
    assert len(out) == len(maps) * 36 <= 0x4000
    return bytes(out)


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


ROOM_BG_BANK = banks.CAMERA_ROOM_BG  # roomBgTable at $4000, then a table a world ($800 each)
ROOM_BG_BANK2 = banks.CAMERA_ROOM_BG2  # those of WORLD 7 on (roomBgPlace)
BLENDS_BANK = banks.CAMERA_BLENDS  # blendSlots, $200 a WORLD
INDOOR_SHEETS_BANK = banks.CAMERA_SHEETS  # IndoorSheets: per world (INDOOR_MAPS), its rooms' sprite sheets (4 a room, $FF: kept), 1 KB


def roomBgPlace(world):
    """(bank, address in it) of a WORLD's per-room BG table: 7 worlds a bank (RoomBg)."""
    return (ROOM_BG_BANK, ROOM_BG_BANK2)[world // 7], world % 7 * 0x800


def blendSlots(bg, cells):
    """For the colour blend of the view (RoomBg): per row of a WORLD's per-room BG table (bg) the palette slots its room and the
    one on its right use for the same things (bit p: slot p), then those with the one below. Only they blend: another area's
    slot for something else would change this one's colours (the swamp's ground by the colour of the mountain's rocks).
    cells: {row: [(tiles, attributes)]} (each map of the room)."""
    def uses(row):
        slots = [set() for _ in range(8)]
        entry = bytes(bg[row * 8:row * 8 + 8])
        for tiles, attrs in cells[row]:
            for t, a in zip(tiles, attrs):
                own = b""  # a tile the room has from its tileset or its animated tiles: the same number is another one there
                if not a & 8 and t < (0x10 if entry[7] == 1 else 0x20):
                    own = entry[3:5]
                elif not a & 8 and 0x6C <= t < 0x70:
                    own = entry[5:7]
                slots[a & 7].add((t, a & 8, own))
        return slots
    used = {row: uses(row) for row in cells}
    def shared(row, other):
        if row not in used or other not in used:
            return 0xFF
        return sum(1 << p for p in range(8) if used[row][p] & used[other][p])
    return bytes(shared(row, row + 1) if row % 16 < 15 else 0xFF for row in range(256)) + \
        bytes(shared(row, row + 16) if row < 240 else 0xFF for row in range(256))


def roomBgTable(rom, ts_base, ts_keep):
    """The emulator's per-room BG (helper 8): per overworld room 8 bytes: its BG palettes (ROM bank, address), its
    tileset tiles (bank, high byte of the address; 0: none, the room uses none), its animated tiles group's frames
    (bank, high byte; 0: none), 0"""
    from roomEditor import RoomEditor
    data = bytearray()
    for room in range(256):
        index = _read(rom, PALETTE_MAP[0], PALETTE_MAP[1] + room)[0]
        pointer = _read(rom, PALETTE_POINTERS[0], PALETTE_POINTERS[1] + index * 2, 2)
        data += bytes([PALETTE_POINTERS[0], pointer[0], pointer[1]])
        t = ts_base[room]
        data += bytes([0, 0]) if ts_keep[room] or t == TILESET_KEEP else bytes([0x2F, 0x40 + t])
        page = ANIMATED_PAGES.get(RoomEditor(rom, room).animation_id)
        data += bytes([0, 0]) if page is None else bytes([ANIMATED_TILES[0], (ANIMATED_TILES[1] >> 8) + page])
        data.append(0)
    return data


TABLES_BANK = banks.CAMERA_TABLES  # FarByte's tables: ExitMask $4000, GlideEdge $4100, IndoorTypeSlots $4200
CELL_SHIM = 0x71A0  # bank 1A, free (vanilla ends at $7199): CellSync's way to GetBGAttributesAddressForObject
EDGES_BANK = banks.CAMERA_EDGES  # contextEdges: per overworld room, its edges for an entity pass's borders
ZONE_BANK = banks.CAMERA_ZONES  # zoneData: ZoneRoom $4000, ZoneMapIndex $4100, ZoneBox $4200 (4 a zone), ZoneMaps $4600 (80 a room)
ZONES = False  # False: no zones (every room $FE): the view follows Link in the whole area, up to its edges only


def zoneData(rom, variants, open_mask):
    """The overworld's zones: in each area (OpenMask), the cells Link walks on (ground, bushes and rocks too) that
    connect, and the water ones apart (swimming). The camera stays in the box of Link's zone (ZoneLimits), grown
    through the walls around it up to another zone or the area's edge: it shows the walls, not what is past them.
    Per room: its zone, or $FF and a map of the zone of each cell ($FE: none; tiny pockets of under 4 cells too)."""
    from roomEditor import RoomEditor
    physics = _read(rom, OVERWORLD_PHYSICS[0], OVERWORLD_PHYSICS[1], 0x100)
    WALL, LAND, WATER = 0, 1, 2
    def kind(value):
        if value in (0x01, 0x60, 0x10, 0x50, 0x51, 0x0B, 0xE0, 0xFF):
            return WALL
        return WATER if value == 0x07 else LAND
    grid = [[WALL] * 160 for _ in range(128)]
    for room in range(256):
        layouts = [RoomEditor(rom, room).getTileArray()] + ([variants[room][3]] if variants[room] else [])
        for i in range(80):
            kinds = {kind(physics[objects[i]]) for objects in layouts}
            grid[(room >> 4) * 8 + i // 10][(room & 15) * 10 + i % 10] = LAND if LAND in kinds else WATER if WATER in kinds else WALL
    area = [min(rooms) for rooms in areaRooms(open_mask)]
    def area_at(x, y):
        return area[(y // 8) * 16 + x // 10]
    zone = [[-1] * 160 for _ in range(128)]
    zones = []
    for y in range(128):
        for x in range(160):
            if grid[y][x] == WALL or zone[y][x] >= 0:
                continue
            z, k, a = len(zones), grid[y][x], area_at(x, y)
            zone[y][x] = z
            stack, cells = [(x, y)], []
            while stack:
                cx, cy = stack.pop()
                cells.append((cx, cy))
                for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
                    if 0 <= nx < 160 and 0 <= ny < 128 and zone[ny][nx] < 0 and grid[ny][nx] == k and area_at(nx, ny) == a:
                        zone[ny][nx] = z
                        stack.append((nx, ny))
            zones.append((a, cells))
    ids = {}
    boxes = []
    for z, (a, cells) in enumerate(zones):
        if len(cells) < 4:
            continue
        x0, x1 = min(c[0] for c in cells), max(c[0] for c in cells)
        y0, y1 = min(c[1] for c in cells), max(c[1] for c in cells)
        def clear(strip):
            return all(0 <= cx < 160 and 0 <= cy < 128 and area_at(cx, cy) == a and zone[cy][cx] in (-1, z) for cx, cy in strip)
        grown = True
        while grown:
            grown = False
            if clear([(x0 - 1, cy) for cy in range(y0, y1 + 1)]):
                x0, grown = x0 - 1, True
            if clear([(x1 + 1, cy) for cy in range(y0, y1 + 1)]):
                x1, grown = x1 + 1, True
            if clear([(cx, y0 - 1) for cx in range(x0, x1 + 1)]):
                y0, grown = y0 - 1, True
            if clear([(cx, y1 + 1) for cx in range(x0, x1 + 1)]):
                y1, grown = y1 + 1, True
        ids[z] = len(boxes)
        boxes.append((x0, y0, x1, y1))
    assert len(boxes) <= 0xFE and len(boxes) * 4 <= 0x400
    data = bytearray(0x600)
    maps = bytearray()
    for room in range(256):
        cells = [ids.get(zone[(room >> 4) * 8 + i // 10][(room & 15) * 10 + i % 10], 0xFE) for i in range(80)]
        found = set(cells) - {0xFE}
        if len(found) <= 1:
            data[room] = found.pop() if found else 0xFE
        else:
            data[room] = 0xFF
            data[0x100 + room] = len(maps) // 80
            maps += bytes(cells)
    for z, box in enumerate(boxes):
        data[0x200 + z * 4:0x200 + z * 4 + 4] = bytes(box)
    data += maps
    assert len(data) <= 0x4000
    return bytes(data)


ENTITY_TARIN = 0x3F  # the raccoon in the Mysterious Forest


def lockedRooms(rom):
    """Overworld rooms the camera never leaves: the Lost Woods (patches/lostwoods.py, when on) send Link elsewhere
    as he walks out; the raccoon's room (he talks to Link and sends him back as he walks out: from the next room,
    with the camera, he would)."""
    from patches import lostwoods
    from roomEditor import RoomEditor
    start = lostwoods.STUB_ADDR - 0x4000
    rooms = [lostwoods.WOODS_ROOM] if any(rom.banks[0x02][start:start + 8]) else []
    return rooms + [room for room in range(256) if room not in rooms
                    and any(t == ENTITY_TARIN for x, y, t in RoomEditor(rom, room).entities)]


def roomKeys(rom, variants, tileset, core=True):
    """Per room: (OpenMask, NeedTs, TsKey). Bit n of OpenMask: the room next to it in direction n (window index
    0-8 without 4) fits in the view with it, both ways: same palettes, and the animated tiles each one uses look the
    same with the other's animation; and tilesets that do not clash. NeedTs: only if the loaded tileset is the
    other room's (this one keeps the tileset of an earlier room).
    core: the emulator draws each room with its own palettes, tileset and animated tiles (helper 8, RoomBgTable):
    any rooms fit together (but locked ones)."""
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
        return core or samePalettes(shown, room)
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
            if core or tileset[other] == TILESET_KEEP or tileset[other] == tileset[room]:
                mask |= 1 << bit
            elif tileset[room] == TILESET_KEEP:
                mask |= 1 << bit
                need |= 1 << bit
        open_mask.append(mask)
        need_ts.append(need)
    for room in lockedRooms(rom):  # a room of its own: the camera stays on it, the game's room changes in and out
        x, y = room & 0x0F, room >> 4
        open_mask[room] = need_ts[room] = 0
        for index in (0, 1, 2, 3, 5, 6, 7, 8):
            nx, ny = x + index % 3 - 1, y + index // 3 - 1
            if 0 <= nx < 16 and 0 <= ny < 16:
                back = 8 - index
                bit = 1 << (back if back < 4 else back - 1)
                open_mask[ny * 16 + nx] &= ~bit
                need_ts[ny * 16 + nx] &= ~bit
    groups = animationGroups(animated, animation, same)
    if core:  # (each room shows its own group)
        every = set(animation)
        groups = lambda rooms: every
        groups.own = animation
    areas, group = areaMasks(dict(enumerate(open_mask)), groups, AREA_UNIONS, None if core else tileset, merge=True)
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


BANK = banks.CAMERA  # the ROM grows to 4 MB (MBC5): the free camera has bank $40 to itself
MAPS_BANK = banks.CAMERA_MAPS  # then per room: tiles, attributes (20x16 each), objects (10x8): ROOM_DATA bytes
MAPS_END = banks.CAMERA_MAPS_END  # the next feature's bank (patches/banks.py)
ROOM_DATA = ROOM_W * ROOM_H * 2 + 80
ROOMS_PER_BANK = 0x4000 // ROOM_DATA
ATTR_BANK, ATTR_TABLE = banks.CAMERA_SHEETS, 0x7800  # AttrTable: per overworld room its attributes' address high byte, bank
CODE_ADDR = 0x4000

# WRAM $DD40-$DD5F (unused): camera state
CODE = """
SPRITES_BANK := $%(sprites_bank)02X
SPRITE_NEED := $%(sprite_need)04X       ; SPRITES_BANK: per overworld room, the sprite sheet of each slot its entities use ($FF: none)
SLOT_SPRITES := $%(slot_sprites)04X      ; SPRITES_BANK: the same per indoor slot
SPR_TYPE  := $DDAE         ; the entity type for SpritesMissing
WORLD     := $DDAF         ; 0: the overworld, 1 on: the caves, houses, dungeons of IndoorMapIds (their rooms: IndoorSlot, SlotOpen)
DUNGEON_WORLD := $%(dungeon_world)02X ; WORLD from here on: a dungeon's (its rooms placed by its layout: VTAB, ToV)
VTAB      := $D000          ; WRAM bank 7, $200 bytes: the dungeon world's VTAB (SetCenter): per room its virtual number,
                            ; (layout row + 1) * 16 + column + 1, then per virtual number its room (0: none)
VTAB_BANK := $%(vtab_bank)02X ; the dungeon worlds' VTABs in ROM, $200 each from VTAB_ROM
VTAB_ROM  := $%(vtab_rom)04X
SLOT_TABLE := $%(slot_table)04X ; (VTAB_BANK) per WORLD, each room's first slot
INDOOR_BANK := $%(indoor_bank)02X ; the indoor rooms' maps: 16 a bank, by slot (IndoorSlot)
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
; ($DC90, bank 7, 8 bytes: REC_DOOR in MARK_SRC: the state of their shutters)
SWORD_SAVE := $DCA0        ; WRAM bank 7, 2 bytes: the sword's hitbox while another room's context is in place
ZONE_RAM_BANK := $07
DLG_ORIGIN := $C1D9         ; 2 bytes (unused WRAM, wC1D9): DialogOrigin, the text boxes' wBGOriginHigh/Low
ZONE_KEY  := $DCA2          ; WRAM bank 7, 2 bytes: the room and cell ZoneLimits looked up last
ZONE_ID   := $DCA4          ; WRAM bank 7: the zone Link is in ($FE/$FF: none yet)
ZONE_BOX  := $DCA5          ; WRAM bank 7, 4 bytes: its box (cells: x0, y0, x1, y1)
ZONE_TMP  := $DCA9          ; WRAM bank 7: a byte read from ZONE_BANK
CORNER_T  := $DCAA          ; WRAM bank 7: frames Link walked towards the other side of a closed corner (CornerWait)
EDGE_W    := $DCAB          ; WRAM bank 7, 2 bytes (X, Y): frames Link walked towards a side (EdgeWait)
QUICK_POS := $DCAD          ; WRAM bank 7, 2 bytes (X, Y): where Link stood after a quick room change's frame
ZONE_BANK := $%(zone_bank)02X
EDGES_BANK := $%(edges_bank)02X
EDGES     := $4000          ; EDGES_BANK: per overworld room, 36 bytes (contextEdges)
TABLES_BANK := $%(tables_bank)02X  ; tables read with FarByte
EXIT_MASK := $4000
GLIDE_EDGE := $4100
INDOOR_TYPE_SLOTS := $4200  ; per entity type, the sprite slots it uses indoors (bits 0-3)
TYPE_SLOTS := $%(type_slots)04X         ; per entity type, the sprite slots it uses on the overworld (bits 0-3)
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
GROUND    := $04            ; an overworld object of plain ground (physics $00): ContextBorders
BORDER_ROOM := $DE17        ; FillBorders: the room whose borders are filled, and with which neighbours (OPENB 5/7/8)
BORDER_OPEN := $DE18        ; ($FF: fill them again). $DE0C-$DE0F, $DE14-$DE1F: WRAM bank 1 nothing uses (the stack's
B_DST     := $DE19          ; 2 bytes: BorderCopy's destination        bottom; $DE10-$DE13: bank $3E's; $C1D0-$C1FF: the entity slots')
B_W       := $DE1B
CONVERTING := $DE1B         ; (B_W: FillBorders does not run in the entity loop) the pass converts (ConvertSlots)
B_R       := $DE1C
B_ROOM    := $DE1D
CTX_ROOM  := $DD6A          ; the room whose context is in place for the entity loop (CTX_CODE not 0)
CTX_DX    := $DD6B          ; what was taken from Link's position for it
CTX_DY    := $DD6C
OAM_START := $DD6D          ; wOAMNextAvailableSlot before the entity drew
CTX_CODE  := $DD6E          ; the context's room for ROOMCODE: 1 + (dx + 1) * 4 + (dy + 1)
PAGES     := $D000          ; entity pages, laid out like the 48 tables at $C200 (16 slots each): they run every frame
PAGE_BANK := $04            ; (EntityLoop), the slots' tables swapped. Pages 1 to 3: WRAM bank 4 ($D000, $D300, $D600;
PAGES0    := $C600          ; from $DC00 patches/hearts.py's STAT interrupt code), 4 and 5: $C600, $C900 (PageHigh)
PAGE_N    := 5
PAGE_SIGN := $DAC0          ; WRAM bank 4, 2 bytes: the pages are this version's (PagesReady; $C5E0-$CE7F would not do: the
                            ; game clears it at every door, after the camera noted the room as loaded)
BLOCK_T   := $DB00          ; WRAM bank 4, for BlockIndex: per place around the centre (rows 16 apart, from the top left one) twice
                            ; its window index, + 1 when it does not fit in the view; $FF: none (BlockTable)
BLOCK_BASE := $DB23         ; the top left one's place in the world's grid (ToV)
PAGE_BOXES := $D900         ; and their hitboxes (wEntitiesHitboxPositionTable, $D580: 4 bytes a slot; PageBoxes)
SORT_TIME := $DD6F          ; Sort: which quarter of the slots and shadows (0-3)
OBJ_ROOM  := $DDD0          ; the room whose objects are in wRoomObjects (HOME_SAVED 0: the current room's)
HOME_SAVED := $DDA7         ; the current room's objects are in OBJ_SAVE (this entity loop)
HOME_ROOM := $DDA8          ; EntityLoop: the current room (hMapRoom changes with the contexts)
HELPERS   := $DDA9          ; non-zero: the emulator has the LoZR engine extensions (FF7E reads $5A)
PARAMS    := $DDB0          ; their parameters; FF7F: the command
LOOP_ROOM := $DDA6          ; EntityLoop: the room whose entities run (LOOP_KIND 1)
LINK_DX   := $CE5E          ; ApplyCamera: Link's draw offsets with the view's (a menu that opens keeps them)
LINK_DY   := $CE5F
ROOM_KEPT := $CE6D          ; 1 while the camera runs, 2: a menu or the map was closed (CameraOff), 3: and the rooms around are drawn
                            ; again (KeptDraw). (The game wipes it as it loads a room by a door: 0), 4: the view was put on Link in
                            ; that room, and the rooms around are drawn (KeptDraw)
LOOP_KIND := $CE6C          ; 0: the current room's pass, 1: LOOP_ROOM's, $FF: all of them as the game runs them, $FE: none runs (NewEntity)
EXT_PALS  := $DEFA          ; the palettes (a bit each) of what went to the extra sprites in this entity pass (FlushRange);
                            ; $DEFB: in the last one (patches/traps.py borrows a palette none of the sprites uses)
VFX_CODE  := $DF00          ; 16 bytes: the room of each transient effect, as CTX_CODE (AddTranscientVfx). Under the
                            ; stack's 256 bytes, never this deep (about 60 measured); $D070 was the game's moldorm and
                            ; dodongo snake trails
ROOMCODE  := $DD80          ; 24 bytes: the room of each wDynamicOAMBuffer sprite (CTX_CODE; 0 the current room)
BIAS_X    := $DD98          ; 3 x 2 bytes: dx * 160 - CAM_X (dx = -1, 0, 1)
BIAS_Y    := $DDA0          ; 3 x 2 bytes: dy * 128 - CAM_Y

BANK_SELF := $%(bank)02X
ROOM_BG_BANK := $%(room_bg_bank)02X  ; roomBgTable (at $4000)
ROOM_BG_BANK2 := $%(room_bg_bank2)02X
BLENDS_BANK := $%(blends_bank)02X  ; blendSlots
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
CELLS     := $D800          ; WRAM bank 7, 80 x 4: the current room's cells whose attributes are not its table's (CellSync)
CELL_DIFF := $DA00          ; WRAM bank 7, 80 bytes: non-zero: the cell's attributes are in CELLS
CELL_TMP  := $DA50          ; WRAM bank 7, 4 bytes: a cell's attributes as the game gives them
CELL_ROOM := $DF10          ; the room CELL_DIFF is about (under the stack, as VFX_CODE)
CELL_I    := $DF11          ; CellSync: the next cell
CELL_COPY := $DF12          ; 4 bytes: a cell's attributes as the game gives them, read in WRAM bank 1
CELL_HOOKS := %(cell_hooks)d ; 1: other features give objects other attributes (1A:6638 jumps to them)
CELL_SHIM := $%(cell_shim)04X ; bank 1A: GetBGAttributesAddressForObject for the place de, back to BANK_SELF
PART_WIN  := $DF16          ; EmitCommands: the window index of the part drawn (MarkPart)
MARK_BANK := $%(mark_bank)02X
ACTOR_BANK := $%(actor_bank)02X  ; RoomyPage, Victim (ACTOR_SRC): which entity gets a slot
MARK_CODE := $%(mark_code)04X ; MARK_BANK: MarkSetup, MarkPart (+3): check colours in the rooms around

    jp   FreeCamera         ; CODE_ADDR: every frame (bank $3E MainLoop)
    jp   EntityLoop         ; +3: the entity loop (00:39EE)
    ; through bank $3E's rst 8 (KillCountSkip...): a far call
    jp   KillCountSkip      ; +6: the kill-all trigger counts entity c (02:6008)
    jp   KillAllSkip        ; +9: the kill-all effect (02:5D80)
    jp   AirRoomChange      ; +12: Link in the air at a room's line (02:6D7C)
    jp   VfxEnd             ; +15: another room's transient effect drew (bank 0 VfxRender)
    jp   KeyDropOnce        ; +18: a room's key drop effect (02:5425)
    jp   KeptDraw           ; +21: a room's picture was loaded (00:30EC)

FreeCamera:
    ; called with the game's Farcall from bank $3E: the game routines run here change wCurrentBank and the
    ; Farcall return bank
    ld   a, [$DBAF]         ; wCurrentBank
    push af
    call DialogOrigin
    ; the emulator's engine extensions: more CPU time when a frame is late (the entities of several rooms)
    ldh  a, [$FF7E]
    sub  $5A
    jr   z, .helpers
    xor  a
    jr   .noHelpers
.helpers:
    ld   a, $08             ; overclock up to 8x (the most; older cores: 4x): the entities of up to 9 rooms, ConvertSlots...
    ld   [PARAMS], a
    ld   a, $FD             ; while hIsComputingFrame says the frame is not done
    ld   [PARAMS + 1], a
    ld   a, $01
    ldh  [$FF7F], a
    ldh  a, [$FF7D]         ; its level (older ones: $FF): 1 copies from a ROM bank (helper 2) -> HELPERS 2
    cp   $01
    ld   a, $01
    jr   nz, .noHelpers
    inc  a
.noHelpers:
    ld   [HELPERS], a
    call RestoreHome
    call FreeCameraMain
    call RoomBg
    pop  af
    ld   [$DBAF], a
    ld   a, $3E
    ld   [$DE04], a         ; wFarcallReturnBank
    ret

; The emulator's per-room BG (helper 8, from the next frame's scroll): on while the camera is (in the overworld and
; the caves: each their table), but in the game's own scrolls (the room at the scroll origin: the current one); no
; colour line between rooms
RoomBg:
    ld   a, [HELPERS]
    and  a
    ret  z
    ld   a, [ACTIVE]
    and  a
    jr   z, .send
    ld   a, [$DB95]
    cp   $0B
    jr   z, .world
    call MenuOpens
    jr   z, .on
    jr   .off
.world:
    ld   a, [$C124]
    and  a
    jr   z, .on
    ld   a, [SLOW]
    and  a
    jr   nz, .off
.on:
    ld   a, $01
    jr   .send
.off:
    xor  a
.send:
    ld   [PARAMS], a
    ldh  a, [$FFF6]
    call ToV                ; (a dungeon's table: by the layout)
    ld   [PARAMS + 1], a
    xor  a
    ld   [PARAMS + 2], a
    ld   a, [WORLD]         ; the table: the overworld's at $4000, a cave world's at $4000 + WORLD * $800; from the 8th
    ld   b, ROOM_BG_BANK    ; on in the second bank (roomBgPlace)
    cp   7
    jr   c, .bank
    sub  7
    ld   b, ROOM_BG_BANK2
.bank:
    ld   c, a
    add  a, a
    add  a, a
    add  a, a
    add  a, $40
    ld   [PARAMS + 3], a
    ld   a, b
    ld   [PARAMS + 4], a
    ld   a, $02             ; the colours of the whole view blend by how much of each room it shows
    ld   [PARAMS + 5], a
    xor  a                  ; (no room has palette slots of its own)
    ld   [PARAMS + 6], a
    ld   [PARAMS + 7], a
    ldh  a, [$FF7F]         ; a core that can blend only the slots two rooms use for the same things (blendSlots)
    cp   $0F
    jr   nz, .blend
    ld   a, $06
    ld   [PARAMS + 5], a
    ld   a, [WORLD]
    add  a, a
    add  a, $40
    ld   [PARAMS + 7], a
    ld   a, BLENDS_BANK
    ld   [PARAMS + 8], a
.blend:
    ld   a, $08
    ldh  [$FF7F], a
    ret

; WORLD = the world of the room Link is in: carry; none (no camera): no carry
FindWorld:
    ld   a, [$DBA5]         ; the overworld, or a room indoors it knows (IndoorSlot: not dark, a side-view one only when
    and  a                  ; DUNGEON_SIDE has it...)
    jr   z, .world
    ldh  a, [$FFF7]         ; hMapId
    ld   hl, IndoorMapIds
    ld   b, $01
.findMap:
    cp   [hl]
    jr   z, .mapFound
.nextMap:
    inc  hl
    inc  b
    ld   c, a
    ld   a, b
    cp   $%(worlds_end)02X
    ld   a, c
    jr   nz, .findMap
    and  a
    ret
.mapFound:
    push hl
    ldh  a, [$FFF6]
    ld   l, a
    ld   a, b
    call IndoorSlotOf
    pop  hl
    inc  a
    ldh  a, [$FFF7]
    jr   z, .nextMap        ; (a cave's side-view rooms are another world of the same map: SIDE_CAVES)
    ld   a, b
.world:
    ld   [WORLD], a
    scf
    ret

; z: the menu, the map or the save screen opens, and the room is still on the screen (their steps 0 and 1: it fades out)
MenuOpens:
    ld   a, [$DB95]         ; wGameplayType
    cp   $0C
    jr   z, .step
    cp   $07
    jr   z, .step
    cp   $06
    ret  nz
.step:
    ld   a, [$DB96]
    and  $FE
    ret

FreeCameraMain:
    ld   a, [$DB95]         ; world gameplay only (other screens keep the scroll they have, without the view's
    cp   $0B                ; offsets: the map, the inventory... are drawn with them; ApplyCamera sets them again)
    jr   z, .gameplay
    call MenuOpens          ; the room fades out: the view stays as it is
    jr   nz, .away
    ld   a, [ACTIVE]
    and  a
    ret  z
    ld   a, [CAM_X]         ; (that frame's game code may have changed the offsets: a shaking screen sets the vertical one to 0)
    ld   [$C1BF], a
    ld   a, [CAM_Y]
    ld   [$C156], a
    ld   a, [LINK_DX]       ; and Link (the VBlank handler draws him on; the frame the menu came the game had set these to 0)
    ld   [$C13C], a
    ld   a, [LINK_DY]
    ld   [$C13B], a
    ld   a, [$DB95]
    cp   $07
    ret  nz
    ld   a, [$DB96]         ; the map: the game drew Link and the entities once more, at 0 (00:10D3)
    and  a
    ret  nz
    jp   CameraSprites
.away:
    xor  a
    ld   [$C1BF], a         ; wScrollXOffset
    ld   [$C156], a         ; wScreenShakeVertical
    ret
.gameplay:
    ld   a, [$C11C]         ; Link passed out (wLinkMotionState LINK_MOTION_PASS_OUT) and the Game Over screen
    cp   $07                ; comes (hGameOverStage, else hLinkPhysicsModifier): the game draws it at scroll 0,
    jr   nz, .alive         ; with its own tiles: no view offset, no neighbours
    ldh  a, [$FF9C]
    and  a
    jp   nz, CameraOff
.alive:
    ld   a, [$DB96]
    cp   $07
    jp   nz, CameraOff
    call FindWorld
    jp   nc, CameraOff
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
    call LockFollow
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
    call QuickStepBack
    call HeldFollow
    call LinkDrawY
    call LockedCamera       ; the room change is done: the view stays where it was, from the new room's origin
    ld   a, $15             ; DashOn: running with the boots: he runs on
    call MarkCall
    ld   hl, %(chest_state)s ; the last room's chest colours stop (patches/chestcolors.py: when the game draws a room, it
    bit  7, [hl]            ; does not here; a chest in this one starts its own: CellSync)
    jr   z, .noChest
    ld   [hl], $00
    ld   hl, $DDD1          ; wPaletteDataFlags: copy the background palettes again
    set  0, [hl]
.noChest:
    jp   .active
.start:
    call ZoneReset
    xor  a
    ld   [SLOW], a
    call InstallFarCopy
    ld   a, [ROOM_KEPT]     ; back from a menu: all is as it was
    cp   $03
    jr   z, .sameView
    cp   $02
    jr   z, .sameRoom
    push af
    call ClearRecords       ; no rooms kept from before
    call ResetEntities      ; the room's entities are the game's; the neighbours' get loaded as they come
    pop  af
    cp   $04                ; by a door: the view is where it goes already (KeptDraw)
    jr   z, .sameView
.sameRoom:                  ; start: the room is drawn by the game, the view is the room
    xor  a
    ld   [CAM_X], a
    ld   [CAM_Y], a
    call ViewDrawn
.sameView:
    ld   a, $01
    ld   [ROOM_KEPT], a
    call SetCenter
    call CellReset
    ld   hl, $DD56          ; LOADED
    set  4, [hl]            ; the room itself (window index 4)
    xor  a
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
    call CellSync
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
; there when the view shows them (its first column, its first row, the corner): BOUNDS_CODE lets Link go 6-8 pixels
; past those edges, where he collides with what is drawn there.
FillBorders:
    ld   de, BorderSides    ; the sides whose rooms are in the view (SideTable's bits)
    ld   b, $00
.sides:
    ld   a, [de]
    inc  de
    inc  a
    jr   z, .sidesDone
    add  a, LOW(OPENB) - 1
    ld   l, a
    ld   h, HIGH(OPENB)
    ld   a, [de]
    inc  de
    ld   c, a
    ld   a, [hl]
    and  a
    jr   z, .sides
    ld   a, b
    or   c
    ld   b, a
    jr   .sides
.sidesDone:
    ld   a, [BORDER_OPEN]   ; an entity pass's ($FF, ContextBorders): only when Link or an entity of the room is
    inc  a                  ; near an edge (nothing else looks at them)
    jr   nz, .cached
    ldh  a, [$FF98]         ; (BOUNDS_CODE takes him past the edges)
    sub  32
    cp   128 - 32
    jr   nc, .fill
    ldh  a, [$FF99]
    sub  40
    cp   112 - 40
    ret  c
.cached:
    ldh  a, [$FFF6]
    ld   hl, BORDER_ROOM
    cp   [hl]
    jr   nz, .fill
    ld   a, [BORDER_OPEN]
    cp   b
    ret  z
.fill:
    ldh  a, [$FFF6]
    ld   [BORDER_ROOM], a
    ld   a, b
    ld   [BORDER_OPEN], a
    ld   e, $00
    jp   SideBorders

; An entity pass in room a's context: the borders on the sides of its area that one of its entities is near
; (NearEdges) get the objects of the rooms there (ContextFill), the rest $FF (a wall to entities), so that its
; entities go over its edges into those rooms (Migrate). Kept for its next passes (BORDER_ROOM, with BORDER_OPEN $FF:
; a side is filled when its first cell is not $FF, FreeSides); Link's again after the entity loop (FillBorders,
; LinkBorders).
ContextBorders:
    ld   d, a
    call ContextSides
    and  a
    ret  z
    call NearEdges          ; the sides an entity of the room is near
    and  b
    ret  z
    ld   b, a
    ld   a, [BORDER_OPEN]   ; its borders in place already: the sides not filled yet
    inc  a
    jr   nz, .new
    ld   a, [BORDER_ROOM]
    cp   d
    jr   z, MissingSides
.new:
    ld   a, d
    ld   [BORDER_ROOM], a
    ld   a, $FF             ; Link's get filled again (FillBorders)
    ld   [BORDER_OPEN], a
    push bc
    push de
    call ClearBorderCells
    pop  de
    pop  bc
    jr   ContextFill

; b = sides of room d's area, its borders in place (ContextBorders): those not filled yet ($FF first) get filled.
MissingSides:
    ld   hl, SideFirst
    ld   c, b
.missing:
    ld   a, [hl+]           ; a side's bit (0: the end), its first cell
    and  a
    jr   z, .fill
    ld   e, a
    ld   a, [hl+]
    push hl
    ld   h, [hl]
    ld   l, a
    ld   a, [hl]
    pop  hl
    inc  hl
    inc  a
    jr   z, .missing        ; $FF: not filled
    ld   a, e
    cpl
    and  c
    ld   c, a
    jr   .missing
.fill:
    ld   a, c
    and  a
    ret  z
    push bc
    call ContextSides       ; (those of its area: EntityBorders)
    pop  hl
    ld   a, l
    and  b
    ret  z
    ld   b, a
; b = sides of room d's area: their borders. Overworld: the objects of the rooms there that matter to entities
; (BorderMask: walls, water, lava, currents: a bomb sinks there, a walker stops), the rest ground (GROUND: its
; entities go over; where the room there has a wall they do not: CrossOK, Walled); EdgeSide. Indoors: ground. The
; other borders stay. Keeps b, d (and CONVERTING: BorderCopy's B_W).
ContextFill:
    ld   a, [CONVERTING]
    push af
    call .sides
    pop  af
    ld   [CONVERTING], a
    ret
.sides:
    call WorldZ
    jr   nz, .indoors
    ld   hl, SideEdges
.side:
    ld   a, [hl+]           ; a side's bit (0: the end)
    and  a
    ret  z
    and  b
    jr   z, .skip
    push hl
    push bc
    call EdgeSide
    pop  bc
    pop  hl
.skip:
    ld   a, l
    add  a, 7
    ld   l, a
    jr   nc, .side
    inc  h
    jr   .side
.indoors:
    ldh  a, [$FFF9]         ; hIsSideScrolling: the floor there, ladders... (its entities fall)
    and  a
    ld   e, $01
    jp   nz, SidesOnly
    ld   a, GROUND
    jp   FillSides

; Side a (its bit) of room d's area, hl = the rest of its SideEdges entry: its border from EDGES (per room, its
; edge cells as the rooms next to it see them: the build's ContextFill), else (a room Link changed, its record) from
; the objects (SidesOnly, FreeSides). Keeps d.
EdgeSide:
    push de
    ld   c, a
    ld   a, [hl+]           ; the room there: d + step
    add  a, d
    ld   e, a
    push hl
    push bc
    push de
    call FindRecord
    pop  de
    pop  bc
    pop  hl
    jp   c, .slow
    push bc
    push hl                 ; the rest of the entry
    ld   l, e
    ld   h, $00
.entry:                     ; hl = the room's place in EDGES (36 bytes each)
    add  hl, hl
    add  hl, hl
    ld   d, h
    ld   e, l
    add  hl, hl
    add  hl, hl
    add  hl, hl
    add  hl, de
    pop  de
    push de
    ld   a, [de]            ; destination
    inc  de
    ld   c, a
    ld   a, [de]
    inc  de
    ld   b, a
    ld   a, [de]            ; + offset in the entry
    inc  de
    add  a, l
    ld   l, a
    ld   a, h
    adc  a, HIGH(EDGES)
    ld   h, a
    push bc
    ld   a, [de]            ; bytes a row
    inc  de
    ld   b, a
    ld   a, [de]            ; rows
    inc  de
    ld   c, a
    ld   a, [de]            ; added to the destination after a row
    ldh  [$FFD8], a
    xor  a
    ldh  [$FFD7], a
    pop  de
    push de
    ld   a, [HELPERS]       ; the emulator copies it (helper 2 from that ROM bank: its level 1, HELPERS 2)
    cp   $02
    jr   c, .copy
    ld   a, l
    ld   [PARAMS], a
    ld   a, h
    ld   [PARAMS + 1], a
    ld   a, e
    ld   [PARAMS + 2], a
    ld   a, d
    ld   [PARAMS + 3], a
    ld   a, b
    ld   [PARAMS + 4], a
    ld   [PARAMS + 6], a    ; (rows of the table: one after the other)
    ld   a, c
    ld   [PARAMS + 5], a
    ldh  a, [$FFD8]
    add  a, b
    ld   [PARAMS + 7], a
    ld   a, EDGES_BANK
    ld   [PARAMS + 8], a
    ld   a, $01
    ld   [PARAMS + 9], a
    inc  a                  ; copy rows
    ldh  [$FF7F], a
    jr   .copied
.copy:
    ld   a, EDGES_BANK
    call FARCOPY
.copied:
    pop  hl
    ld   a, [hl]            ; the first cell: $FF, a room with another layout
    inc  a
    jr   z, .other
    pop  hl
    pop  bc
    pop  de
    ret
.other:
    pop  hl                 ; the rest of the entry
    pop  bc
    pop  de
    push de
    push bc
    push hl
    dec  hl
    ld   a, [hl]            ; the room there again
    add  a, d
    ld   e, a
    call VarEntry
    jr   .entry
.slow:
    pop  de
    push de
    ld   b, c
    ld   e, $01             ; (SidesOnly: the rooms d + their step)
    push bc
    call SidesOnly
    pop  bc
    ld   a, GROUND
    call FreeSides
    pop  de
    ret

; e = an overworld room with another layout ($FF first in EDGES) -> hl = its place in EDGES: 256 + its two
; layouts' (VarList order), the other one when its status says so (RoomMap)
VarEntry:
    ld   hl, VarList        ; (room, 5 bytes)...
    ld   c, $00
.next:
    ld   a, [hl+]
    cp   e
    jr   z, .found
    ld   a, l
    add  a, 5
    ld   l, a
    jr   nc, .more
    inc  h
.more:
    inc  c
    inc  c
    jr   .next
.found:
    ld   a, [hl+]           ; whose wOverworldRoomStatus
    ld   b, [hl]            ; its bits
    ld   l, a
    ld   h, HIGH($D800)
    ld   a, [hl]
    and  b
    jr   z, .first
    inc  c
.first:
    ld   l, c
    ld   h, $01
    ret

SideEdges:                  ; bit, step, destination, offset in EDGES (of the room there), bytes a row, rows, row step
    db   $01, 1
    dw   $D71B
    db   0, 1, 8, 15        ; right: its left column (EDGES: left column 0, right column 8, top row 16, bottom 26)
    db   $02, 16
    dw   $D791
    db   16, 10, 1, 0       ; below: its top row
    db   $08, 256 - 1
    dw   $D720
    db   8, 1, 8, 15        ; left: its right column
    db   $10, 256 - 16
    dw   $D701
    db   26, 10, 1, 0       ; above: its bottom row
    db   $00

SideFirst:                  ; a side's bit, its first border cell (FreeSides, FillSides)
    db   $01
    dw   $D71B
    db   $08
    dw   $D720
    db   $02
    dw   $D791
    db   $10
    dw   $D701
    db   $00

; d = a room -> a, b = the sides of its area (RoomMask: 1 right, 2 below, 8 left, 16 above)
ContextSides:
    call RoomMask
    ld   c, a               ; bits: up 1, left 3, right 4, down 6
    xor  a
    bit  4, c
    jr   z, .noRight
    or   $01
.noRight:
    bit  6, c
    jr   z, .noBelow
    or   $02
.noBelow:
    bit  3, c
    jr   z, .noLeft
    or   $08
.noLeft:
    bit  1, c
    jr   z, .noAbove
    or   $10
.noAbove:
    ld   b, a
    ret

; b = sides (1 right, 2 below, 8 left, 16 above): their border cells that are $FF = a. With a = $FF (Walled: an
; entity that may not go there), those that are not deep water or lava (HazardMask: a bomb still sinks there) = $FF.
; Keeps a, b.
FreeSides:
    bit  0, b
    jr   z, .right
    ld   hl, $D71B
    call .column
.right:
    bit  3, b
    jr   z, .left
    ld   hl, $D720
    call .column
.left:
    bit  1, b
    jr   z, .below
    ld   hl, $D791
    call .row
.below:
    bit  4, b
    ret  z
    ld   hl, $D701
.row:
    ld   de, 1
    ld   c, 10
    jr   .cell
.column:
    ld   de, 16
    ld   c, 8
.cell:
    cp   $FF
    jr   z, .wall
    inc  [hl]               ; $FF?
    jr   z, .set
    dec  [hl]
    jr   .next
.wall:
    ld   a, [hl]
    cp   GROUND
    jr   z, .walled
    push de
    ld   e, a
    and  $07
    inc  a
    ld   d, a               ; its bit + 1
    ld   a, e
    rrca
    rrca
    rrca
    and  $1F
    push hl
    add  a, LOW(HazardMask)
    ld   l, a
    adc  a, HIGH(HazardMask)
    sub  l
    ld   h, a
    ld   a, [hl]
    pop  hl
.bit:
    rrca
    dec  d
    jr   nz, .bit
    pop  de
.walled:
    ld   a, $FF
    jr   c, .next           ; a hazard: as it is
.set:
    ld   [hl], a
.next:
    add  hl, de
    dec  c
    jr   nz, .cell
    ret

; b = sides (1 right, 2 below, 8 left, 16 above): their border cells = a (wRoomObjects). Keeps a, b.
FillSides:
    bit  0, b
    jr   z, .right
    ld   hl, $D71B
    call .column
.right:
    bit  3, b
    jr   z, .left
    ld   hl, $D720
    call .column
.left:
    bit  1, b
    jr   z, .below
    ld   hl, $D791
    call .row
.below:
    bit  4, b
    ret  z
    ld   hl, $D701
.row:
    ld   de, 1
    ld   c, 10
    jr   FillCells
.column:
    ld   de, 16
    ld   c, 8

; c cells from hl, de apart = a. Keeps a, b.
FillCells:
    ld   [hl], a
    add  hl, de
    dec  c
    jr   nz, FillCells
    ret

; After the entity loop: Link's left and top borders are $FF again (an entity pass's are ground: Link would meet
; them there), the right and bottom ones by FillBorders when he gets near them
LinkBorders:
    ld   a, [BORDER_OPEN]
    inc  a
    ret  nz
    dec  a
    ld   hl, $D720
    ld   de, 16
    ld   c, 8
    call FillCells
    ld   hl, $D701
    ld   de, 1
    ld   c, 10
    jr   FillCells

; d = a room -> a = the sides (SideTable bits) its entities in the slots are within 20 pixels of. Keeps bc, de.
NearEdges:
    push bc
    ld   e, $00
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
    ld   a, [hl]
    cp   d
    jr   nz, .next
    ld   hl, $C3A0          ; (not for butterflies and items on the ground: they meet no walls)
    add  hl, bc
    ld   a, [hl]
    cp   $6E
    jr   z, .next
    cp   $30
    jr   z, .next
    ld   hl, $C200          ; X: 8 to 168 in the room
    add  hl, bc
    ld   a, [hl]
    cp   8 + 20
    jr   nc, .notLeft
    set  3, e
.notLeft:
    cp   168 - 20
    jr   c, .notRight
    set  0, e
.notRight:
    ld   hl, $C210          ; Y: 16 to 144
    add  hl, bc
    ld   a, [hl]
    cp   16 + 20
    jr   nc, .notAbove
    set  4, e
.notAbove:
    cp   144 - 20
    jr   c, .next
    set  1, e
.next:
    dec  c
    bit  7, c
    jr   z, .loop
    ld   a, e
    pop  bc
    ret

; b = sides (SideTable: 1 right, 2 below, 4 the corner below right, 8 left, 16 above), d = the room, e = 0: the
; rooms next to it are the window's (WINROOMS: the current room), else d + their step. wRoomObjects' borders get
; the objects of those rooms next to it there (BorderMask: the walls, water...).
SideBorders:
    push bc
    push de
    call ClearBorderCells
    pop  de
    pop  bc
SidesOnly:                  ; (the other borders as they are)
    ld   hl, SideTable
.side:
    ld   a, [hl+]
    and  a
    ret  z
    and  b
    jr   z, .skip
    push bc
    push de
    push hl
    ld   a, e
    and  a
    jr   nz, .step
    ld   a, [hl]
    add  a, LOW(WINROOMS)
    ld   c, a
    ld   b, HIGH(WINROOMS)
    ld   a, [bc]
    jr   .room
.step:
    inc  hl
    call StepRoom           ; (a dungeon's by the layout)
    dec  hl
    dec  hl
    ld   a, e
.room:
    inc  hl
    inc  hl
    ld   e, [hl]
    inc  hl
    ld   d, [hl]
    inc  hl
    ld   b, [hl]
    inc  hl
    ld   c, [hl]
    call BorderCopy
    pop  hl
    pop  de
    push de
    push hl
    ld   bc, BorderMask     ; the objects kept
    ld   a, c
    ld   [B_DST], a
    ld   a, b
    ld   [B_DST + 1], a
    inc  hl
    inc  hl
    ld   e, [hl]
    inc  hl
    ld   d, [hl]
    inc  hl
    ld   a, [hl+]           ; a column (width 1, rows 16 apart) or a row
    ld   c, [hl]
    ld   h, d
    ld   l, e
    and  $0F
    cp   $01
    jr   nz, .row
    ld   a, c
    and  $0F
    ld   c, a
    ld   de, 16
    jr   .filter
.row:
    ld   c, a
    ld   de, 1
.filter:
    ldh  a, [$FFF9]         ; side view: all of them (the floor goes on across the line; $FF is a wall to Link there)
    and  a
    call z, BorderCells
    pop  hl
    pop  de
    pop  bc
.skip:
    ld   a, l
    add  a, 6
    ld   l, a
    jr   nc, .side
    inc  h
    jr   .side

; c cells from hl (de apart) keep the objects of the mask in B_DST (BorderMask: the neighbours' walls, and the
; ground that goes on across the line: water, lava, currents): the rest is $FF, as the game has them. Link goes past
; it into the room change, and meets it in that room (ledges, the cliffs' jump $E9, doors, stairs, pits...). The
; game's last scroll step of a quick room change has Link stand there a frame: on water he swims on.
BorderCells:
    push de
    push hl
    ld   a, [hl]
    ld   e, a
    rrca
    rrca
    rrca
    and  $1F
    ld   hl, B_DST          ; the mask: 32 bytes overworld, 32 indoors
    ld   d, [hl]
    inc  hl
    ld   h, [hl]
    ld   l, d
    add  a, l
    ld   l, a
    jr   nc, .noCarry
    inc  h
.noCarry:
    call WorldZ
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
    rra                     ; carry: kept
    jr   c, .next
    ld   [hl], $FF
.next:
    add  hl, de
    dec  c
    jr   nz, BorderCells
    ret

; The borders as the game has them ($FF): before a room change (the game loads the new room into them, and looks
; at what is around it), and before they are filled again
ClearBorders:
    ld   a, $FF
    ld   [BORDER_OPEN], a   ; (FillBorders fills them again)
ClearBorderCells:
    ld   a, $FF
    ld   hl, $D71B          ; right
    ld   de, 16
    ld   c, 8
.right:
    ld   [hl], a
    add  hl, de
    dec  c
    jr   nz, .right
    ld   hl, $D720          ; left (column 15)
    ld   c, 8
.left:
    ld   [hl], a
    add  hl, de
    dec  c
    jr   nz, .left
    ld   hl, $D791          ; below, and its corner
    ld   c, 11
.below:
    ld   [hl+], a
    dec  c
    jr   nz, .below
    ld   hl, $D701          ; above, and its corners
    ld   c, 11
.above:
    ld   [hl+], a
    dec  c
    jr   nz, .above
    ld   [$D710], a
    ret

; Objects of room a (from column b >> 4 of row c >> 4, b & 15 wide, c & 15 rows) -> de (rows 16 apart): from its
; record when Link changed it, else from its map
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
    call .from
    ld   a, [B_DST]
    ld   e, a
    ld   a, [B_DST + 1]
    ld   d, a
    ld   a, [B_R]
    and  $0F
    ld   c, a
.row:
    ld   a, [B_W]
    and  $0F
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
    call .from
    ld   a, [B_DST]
    ld   e, a
    ld   a, [B_DST + 1]
    ld   d, a
    ld   a, [B_W]
    and  $0F
    ld   b, a
    ld   a, 10
    sub  b
    ldh  [$FFD7], a         ; source: rows 10 apart
    ld   a, 16
    sub  b
    ldh  [$FFD8], a         ; destination: 16 apart
    ld   a, [B_R]
    and  $0F
    ld   c, a
    pop  af
    jp   FARCOPY
.from:                      ; hl += (B_R >> 4) * 10 + (B_W >> 4)
    ld   a, [B_R]
    swap a
    and  $0F
    ld   b, a
    add  a, a
    add  a, a
    add  a, b
    add  a, a
    ld   b, a
    ld   a, [B_W]
    swap a
    and  $0F
    add  a, b
    add  a, l
    ld   l, a
    ret  nc
    inc  h
    ret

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
    call ToV                ; (a dungeon's rooms: by the layout)
    add  a, [hl]
    ld   b, a
    ldh  a, [$FFF6]
    call ToV
    cp   b
    jr   nz, .slow
    ld   hl, RoomStepIndex
    add  hl, de
    ld   e, [hl]
    ld   hl, OPENB
    add  hl, de
    ld   a, [hl]
    and  a
    jr   z, .slow
    ld   a, [$C18D]         ; the new room (loaded by now) has shutters that are shut or about to shut: the game's
    ld   hl, $C18A          ; own scroll, as in the game, not a quick change with the view dragged back to the
    or   [hl]               ; middle after it
    jr   z, .quick
    call LockedRoom         ; (a trap room whose enemies are all dead already: it never shuts, quick)
    jr   z, .quick
.slowOpen:
    ; a room of the area, but the view cannot go there quickly (Link's zone kept it out: QuickFit, EdgeAhead): the
    ; game's own scroll as in the game, the camera drawing no room around (it starts over after it)
    ld   hl, OPENB
    ld   b, 9
    xor  a
.close:
    ld   [hl+], a
    dec  b
    jr   nz, .close
    inc  a
    ld   [OPENB + 4], a
    ld   a, $18             ; BlockTable
    call ActorCall
    call SlowReload
    xor  a
    ld   [KEEP_MODE], a
    jr   .kept
.slow:
    call SlowReload
    call KeepStart
.kept:
    xor  a
    ld   [ADVANCED], a
    ld   a, $01
    ld   [SLOW], a
    ld   a, [CAM_X]
    ld   [CAM0_X], a
    ld   a, [CAM_Y]
    ld   [CAM0_Y], a
    ld   a, [KEEP_MODE]     ; not keeping the view's offset across: the game draws the new room alone, so the view
    and  a                  ; is level with it across (no rows/columns of its neighbours that nothing draws)
    ret  nz
    ld   a, [$C125]
    cp   $02
    jr   c, .levelY
    xor  a
    ld   [CAM0_X], a
    ld   hl, CAM0_Y
    jr   .along
.levelY:
    xor  a
    ld   [CAM0_Y], a
    ld   hl, CAM0_X
.along:
    ; along it, an offset away from the new room shows the far side of the BG map, where the game draws the new room
    ; (its map wraps around): level there too (the view jumps, it shows no other room's tiles)
    ld   a, [$C125]         ; right, left, up, down
    and  a
    jr   z, .awayBelow
    cp   $03
    jr   z, .awayBelow
    ld   a, [hl]            ; left, up: away is above 0
    and  a
    ret  z
    bit  7, a
    ret  nz
    ld   [hl], $00
    ret
.awayBelow:
    bit  7, [hl]            ; right, down: away is below 0
    ret  z
    ld   [hl], $00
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
    jp   c, .slowOpen       ; below the range
    inc  hl
    ld   b, a
    ld   a, [hl]
    cp   b
    jp   c, .slowOpen       ; above it
    call QuickViewClosed
    jp   c, .slowOpen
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
    add  a, [hl]            ; the same place in the new room
    ldh  [c], a
    call SideAir
    jr   z, .move
    ldh  a, [$FF9B]         ; (a jump in side view: his speed up or down now)
    ld   [DASH_SY], a
.move:
    call AddLinkSpeed       ; and his move of this frame (the game does not move him in it: no pause)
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
    call QuickInside
    call QuickTileset
    call LinkDrawY
    ldh  a, [$FF98]
    ld   [QUICK_POS], a
    ldh  a, [$FF99]
    ld   [QUICK_POS + 1], a
    ld   a, [DASH_RUN]      ; a run with the boots goes on
    ld   [$C14A], a
    ld   a, [DASH_CHARGE]
    ld   [$C14B], a
    call ConvertEntities
    ; the new room's borders get its neighbours' objects now (the window is around it): the game moves Link before
    ; the camera's next frame, a pixel or two from the line (else he stands on $FF there: out of the water...)
    ldh  a, [$FFF6]
    cpl
    ld   [BORDER_ROOM], a
    ld   a, $FE
    ld   [BORDER_OPEN], a
    jp   FillBorders

; The game's own room change (its scroll) to a room whose entities the camera had loaded (LoadRoomEntitiesHook:
; the game loaded none): the camera's go, the game loads them as it does (the camera starts over after the scroll)
SlowReload:
    ldh  a, [$FFF6]
    call WinIndex           ; (the scroll's room does not fit in the view: the slow way is for those)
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
    ld   c, $00
.page:
    ld   a, c
    call PageHigh
    inc  h
    ld   l, $E0
.entry:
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
    jr   nz, .entry
    inc  c
    ld   a, c
    cp   PAGE_N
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
    ld   c, a
    call WorldZ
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
    ld   l, a
    ld   h, HIGH(GLIDE_EDGE)
    ld   a, TABLES_BANK
    call FarByte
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
    call ToV                ; (a dungeon's rooms: by the layout)
    add  a, [hl]
    ld   b, a
    ldh  a, [$FFF6]
    call ToV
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
    ld   a, $18             ; BlockTable
    call ActorCall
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
BorderSides:                ; OPENB index, SideTable bit (right, below, the corner, left, above)
    db   5, $01, 7, $02, 8, $04, 3, $08, 1, $10, $FF

SideTable:                  ; bit, WINROOMS index, step, destination, from column << 4 | width, row << 4 | rows
    db   $01, 5, 1
    dw   $D71B
    db   $01, $08
    db   $02, 7, 16
    dw   $D791
    db   $0A, $01
    db   $04, 8, 17
    dw   $D79B
    db   $01, $01
    db   $08, 3, 256 - 1
    dw   $D720
    db   $91, $08
    db   $10, 1, 256 - 16
    dw   $D701
    db   $0A, $71
    db   $00

OldRoomX:
    db   160, 256 - 160, 0, 0
OldRoomY:
    db   0, 0, 128, 128
QuickRoomChangeTable:
    db   $96, $FC, 256 - 160, 0            ; right
    db   $96, $04, 160, 0                  ; left
    db   $97, $04, 128, 0                  ; up
    db   $97, $FC, 256 - 128, 0            ; down

; The game's last step of the scroll (QuickRoomChange left it) takes Link back towards the old room (4, or less
; going up): he goes back where he stood after the room change's frame (QUICK_POS), and the move of this frame (the
; game does not move him while it scrolls: no pause)
QuickStepBack:
    ld   a, [QUICK_POS]
    ldh  [$FF98], a
    ld   bc, $1090          ; the room's entry (wLinkMapEntryPositionX/Y, the game's from this position: a fall
    ldh  a, [$FFF9]         ; into a pit puts him back there) a tile inside the room, not on its line. In side view on
    and  a                  ; the line's own column: it has a floor, the next one can be over lava (he fell for ever)
    jr   z, .topView
    ld   bc, $0899
.topView:
    ldh  a, [$FF98]
    call Clamp
    ld   [$DBB1], a
    ld   a, [QUICK_POS + 1]
    ldh  [$FF99], a
    ld   bc, $1880
    call Clamp
    ld   [$DBB2], a
    ld   a, [DASH_SX]       ; and his speed (the game's room change stops him: in the air he would drift on)
    ldh  [$FF9A], a
    call SideAir
    ld   a, [DASH_SY]
    jr   z, .speed
    add  a, 2               ; (a jump in side view: this frame's fall, as the game's)
    ld   [DASH_SY], a
.speed:
    ldh  [$FF9B], a
AddLinkSpeed:               ; Link moves at his speed before the room change (1/16 pixels), along its axis only
    ld   a, [$C125]         ; (across it the game checks no wall: a door's frame there in the new room would hold him)
    cp   $02
    jr   nc, .y
    ld   a, [DASH_SX]
    call SpeedPixels
    ld   b, a
    ldh  a, [$FF98]
    add  a, b
    ldh  [$FF98], a
    call SideAir            ; in side view a jump or a fall goes on too (else it hangs for the two frames)
    ret  z
.y:
    ld   a, [DASH_SY]
    call SpeedPixels
    ld   b, a
    ldh  a, [$FF99]
    add  a, b
    ldh  [$FF99], a
    ret

; nz: side view, Link in the air over a line to the left or right: the game clears his speed across the line only, the
; one up or down goes on. Keeps bc, de, hl.
SideAir:
    ldh  a, [$FFF9]         ; hIsSideScrolling
    and  a
    ret  z
    ld   a, [$C146]         ; wIsLinkInTheAir
    and  a
    ret  z
    ld   a, [$C125]
    cp   $02
    sbc  a, a
    ret
; Link just past the line, on the new room's side: not in the band of FreeCameraBounds that changes room back
; (X under 0 / from 160, Y under 8 / from 136). The game left him at his last whole pixel there: a slow move
; (swimming) stays in it, where the game stops him until he heads back over the line. Per direction: HRAM
; register, (position + add) under limit -> value
QuickInside:
    ld   a, [$C125]
    add  a, a
    add  a, a
    ld   e, a
    ld   d, $00
    ld   hl, InsideTable
    add  hl, de
    ld   c, [hl]
    inc  hl
    ldh  a, [c]
    add  a, [hl]
    inc  hl
    cp   [hl]
    ret  nc
    inc  hl
    ld   a, [hl]
    ldh  [c], a
    ret
InsideTable:
    db   $98, $20, $20, 0                  ; right: X under 0 -> 0
    db   $98, 256 - 160, $40, 159          ; left: from 160 -> 159
    db   $99, 256 - 136, $40, 135          ; up: from 136 -> 135
    db   $99, $20, $28, 8                  ; down: under 8 -> 8

; The new room's tileset and entity sprite sheets: the game loads them a quarter a VBlank, and its room change waits
; for them (Link and the view stop for 4 frames): the emulator copies them at once (helpers 10 and 9)
QuickTileset:
    ld   a, [HELPERS]
    and  a
    ret  z
    ld   a, $0A
    ldh  [$FF7F], a
    ldh  a, [$FF90]
    dec  a                  ; TILESET_LOAD_WORLD
    ret  nz
    ld   bc, $2F02          ; hWorldTileset: the overworld's at ROM bank $2F, ($40 + it) * $100, $200 bytes to $9000
    ld   e, $40
    ld   a, [$DBA5]
    and  a
    jr   z, .tileset
    ldh  a, [$FFF7]         ; indoors (00:05EE) bank $2D, ($50 + it) * $100, $100 bytes: not the colour dungeon's,
    inc  a                  ; nor when switch blocks keep theirs (the game's own then)
    ret  z
    ldh  a, [$FFBB]
    and  a
    ret  nz
    ld   bc, $2D01
    ld   e, $50
.tileset:
    ldh  a, [$FF94]
    cp   $0F
    ret  z
    add  a, e
    ld   [PARAMS + 1], a
    ld   a, b
    ld   [PARAMS + 2], a
    ld   a, c
    ld   [PARAMS + 7], a
    xor  a
    ld   [PARAMS], a
    ld   [PARAMS + 3], a
    ld   [PARAMS + 5], a
    ld   [PARAMS + 6], a
    ldh  [$FF90], a
    ldh  [$FF92], a         ; (hBGTilesLoadingStage)
    ld   a, $90
    ld   [PARAMS + 4], a
    ld   a, $09
    ldh  [$FF7F], a
    ret

; The Y Link is drawn at (wC145 = hLinkPositionY - hLinkPositionZ): the game set it earlier in the frame, before
; the camera moved him (a room change up or down: else he shows where he was, or not at all)
LinkDrawY:
    ldh  a, [$FF99]
    ld   hl, $FFA2
    sub  [hl]
    ld   [$C145], a
    ret

SpeedPixels:
    sra  a
    sra  a
    sra  a
    sra  a
    ret

; The first frame of a room change: when the view followed Link (centred on him), it moves with him in it (and the
; next: AddLinkSpeed)
LockFollow:
    ldh  a, [$FF98]
    sub  80
    ld   hl, CAM_X
    cp   [hl]
    jr   nz, .y
    ld   a, [DASH_SX]
    call SpeedPixels
    ld   hl, LOCK_X
    add  a, [hl]
    ld   [hl], a
.y:
    ldh  a, [$FF99]
    sub  72
    ld   hl, CAM_Y
    cp   [hl]
    ret  nz
    ld   a, [DASH_SY]
    call SpeedPixels
    ld   hl, LOCK_Y
    add  a, [hl]
    ld   [hl], a
    ret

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
    ; and Link the step the scroll is short of its target (QuickRoomChangeTable) towards the new room: else he
    ; shows that much back for this frame
    ld   a, [$C125]
    ld   c, a
    add  a, a
    add  a, a
    ld   e, a
    ld   d, $00
    ld   hl, QuickRoomChangeTable + 1
    add  hl, de
    xor  a
    sub  [hl]
    ld   b, a
    ld   hl, $C13C
    ld   a, c
    cp   $02
    jr   c, .linkX
    dec  hl                 ; ($C13B)
.linkX:
    ld   a, [hl]
    add  a, b
    ld   [hl], a
    jp   CameraBias         ; the next frame's entity loop: by the view

; The current room is locked: a trap room with its shutter doors shut (or shutting), or indoors a room whose "kill
; all enemies" event is still to happen. The camera shows the room alone, as the game does (MoveCamera), and no
; entity goes over its sides (Migrate), until then (RoomLocked, MARK_BANK). nz: locked. Keeps bc, de.
LockedRoom:
    ld   a, $09
    call MarkCall
    sbc  a, a
    ret

; a = a position, b = min, c = max + 1: a within them. Keeps bc, de, hl.
Clamp:
    cp   b
    jr   nc, .min
    ld   a, b
.min:
    cp   c
    ret  c
    ld   a, c
    dec  a
    ret

; z: the overworld (a = WORLD). Keeps bc, de, hl.
WorldZ:
    ld   a, [WORLD]
    and  a
    ret

; d = a room: a = its OpenMask (indoors IndoorOpen's, a dungeon's by the layout). Keeps bc, de.
RoomMask:
    push de
    ld   e, d
    ld   d, $00
    call WorldZ
    jr   z, .overworld
    call IndoorOpen
    pop  de
    ret
.overworld:
    ld   hl, OpenMask
    add  hl, de
    ld   a, [hl]
    pop  de
    ret

; d = a room, [hl] = a step (1, -1, 16, -16): e = the room there (a dungeon's by the layout), hl + 1. Keeps bc, d.
StepRoom:
    ld   a, d
    call ToV
    add  a, [hl]
    inc  hl
    call ToR
    ld   e, a
    ret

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
    cp   $02                ; leaving the block in a transition: until it is done, the view stays where it was (a
    jr   nz, .off           ; quick change), or goes along with the game's own scroll (else the scroll does not
    ld   a, [$C124]         ; show: the new room gets drawn over the old one's side, then the view jumps)
    and  a
    jr   z, .off
    ld   a, [SLOW]
    and  a
    jp   z, ApplyLocked
    xor  a
    ld   [KEEP_MODE], a     ; (the camera draws nothing of a room it does not know)
    call SlowCamera
    jp   ApplyCamera
.off:
    ld   a, [$DB96]         ; wGameplaySubtype 2-6: a menu or the map was closed: the room is as it was, with all that is in it and
    sub  $02                ; around it (0 and 1 load one: the game wiped ROOM_KEPT then)
    cp   $07 - $02
    jr   nc, CameraReset
    ld   hl, ROOM_KEPT
    dec  [hl]
    ld   [hl], $02
    jr   z, CameraStop
CameraReset:
    call ClearRecords       ; the game changes rooms its own way: rooms grow back
    call ResetEntities
    call DropNeighbours
    xor  a
    ld   [ROOM_KEPT], a
    ld   [CAM_X], a
    ld   [CAM_Y], a
CameraStop:                 ; (a menu closed: CAM_X, CAM_Y stay for KeptDraw)
    xor  a
    ld   [ACTIVE], a
    ld   [$C1BF], a         ; wScrollXOffset
    ld   [$C156], a         ; wScreenShakeVertical
    ret

; A room's picture was loaded (00:30EC, the screen is off). Back from a menu or the map: what the view shows of the rooms
; around gets drawn too, so that all comes in as it went. By a door (or any warp): the view goes where Link is at once, and
; what it shows is drawn, instead of the room first and a glide as it fades in
KeptDraw:
    ld   hl, ROOM_KEPT
    ld   a, [hl]
    cp   $02
    jr   z, .back
    and  a
    ret  nz
    ld   a, [$DB95]         ; wGameplayType: the world
    cp   $0B
    ret  nz
    call InstallFarCopy
    call FindWorld
    ret  nc
    call ZoneReset
    call ClearRecords
    call SetCenter
    xor  a
    ld   [CAM_X], a
    ld   [CAM_Y], a
    ld   [EDGE], a
    ld   [LEDGE], a
    ldh  a, [$FF98]
    ld   [PREV_LX], a
    ldh  a, [$FF99]
    ld   [PREV_LY], a
    call LookTo
    ld   a, [TX]
    ld   [CAM_X], a
    ld   a, [TY]
    ld   [CAM_Y], a
    call CornerClamp
    ld   a, $04
    ld   [ROOM_KEPT], a
    jr   .draw
.back:
    inc  [hl]
    call SetCenter
.draw:
    call ViewDrawn
    call SendDraws          ; (what waits there)
    ld   a, [DRAWN_L]
.column:
    push af
    sub  ROOM_W
    cp   ROOM_W
    jr   c, .roomColumn     ; (the room itself is there)
    pop  af
    push af
    call DrawColumn
    call SendDraws
.roomColumn:
    pop  af
    ld   hl, DRAWN_R
    cp   [hl]
    inc  a
    jr   c, .column
    ld   a, [DRAWN_T]
.row:
    push af
    sub  ROOM_H
    cp   ROOM_H
    jr   c, .roomRow
    pop  af
    push af
    call DrawRow
    call SendDraws
.roomRow:
    pop  af
    ld   hl, DRAWN_B
    cp   [hl]
    inc  a
    jr   c, .row
    ret

; The draw commands go to the screen's memory now (the screen is off): as the VBlank handler does (00:0530)
SendDraws:
    ld   a, $01
    ldh  [$FF4F], a
    ld   de, $DC91          ; wDrawCommandVRAM1
    call $292D              ; ExecuteDrawCommands.noRoomTransition
    xor  a
    ldh  [$FF4F], a
    ld   de, $D601          ; wDrawCommand
    call $292D
    xor  a
    ld   [$D600], a
    ld   [$D601], a
    ld   [$DC90], a
    ld   [$DC91], a
    ret

; DRAWN_L...: what the view (CAM_X, CAM_Y) shows
ViewDrawn:
    ld   a, ROOM_W
    ld   [ROOM_X0], a
    ld   a, ROOM_H
    ld   [ROOM_Y0], a
    call ViewColumns
    call StoreColumns
    call ViewRows
StoreRows:
    ld   a, d
    ld   [DRAWN_T], a
    ld   a, e
    ld   [DRAWN_B], a
    ret
StoreColumns:
    ld   a, d
    ld   [DRAWN_L], a
    ld   a, e
    ld   [DRAWN_R], a
    ret
; d, e = the first and last block column in the view: ROOM_X0 + (CAM_X >> 3), ROOM_X0 + ((CAM_X + 159) >> 3)
ViewColumns:
    ld   hl, ROOM_X0
    ld   a, [CAM_X]
    ld   e, 159
    jr   ViewSpan
; d, e = the first and last block row (127: over the status bar)
ViewRows:
    ld   hl, ROOM_Y0
    ld   a, [CAM_Y]
    ld   e, 127
ViewSpan:
    ld   d, a
    add  a, e
    srl  a
    srl  a
    srl  a
    add  a, [hl]
    ld   e, a
    ld   a, d
    sra  a
    sra  a
    sra  a
    add  a, [hl]
    ld   d, a
    ret

; Move the camera towards Link (4 pixels a frame at most), and draw the column/row of the neighbouring rooms
; that comes into view (one a frame). With a text box open the camera goes back to the room (the game draws
; the box in the room's place), fast: the room itself is always drawn.
MoveCamera:
    ld   a, [CAM_X]
    ld   [OLD_X], a
    ld   a, [CAM_Y]
    ld   [OLD_Y], a
    call LookTo
    ; on each axis the camera keeps up with Link and closes a gap 1 pixel a frame faster (more on a wide one, 4 at
    ; most: StepTowards): when the target moves at once (turning towards a doorway, out of its rows, a kill room's
    ; lock), the view glides there
    ld   a, [MOVE_X]
    call .step
    ld   a, [TX]
    ld   b, a
    ld   hl, CAM_X
    call StepTowards
    ld   a, [MOVE_Y]
    call .step
    ld   a, [TY]
    ld   b, a
    ld   hl, CAM_Y
    call StepTowards
    jr   .moved
.step:
    bit  7, a
    jr   z, .stepAbs
    cpl
    inc  a
.stepAbs:
    inc  a
    ld   [STEP], a
    ret
.moved:
    call CornerClamp

    call ViewColumns        ; d the new left, e the new right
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
    call StoreColumns
    jr   .rows
.newColumn:
    call DrawColumn
    jr   nc, .columnFailed
    call StoreColumns
    jr   .columnDone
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
    call ViewRows           ; d the new top, e the new bottom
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
    jp   StoreRows
.rowFailed:
    ld   a, [OLD_Y]
    ld   [CAM_Y], a
    ret

; TX, TY = where the view goes: Link in its middle, as far as the rooms around fit in it. MOVE_X, MOVE_Y: how he moved
LookTo:
    call ZoneLimits
    ; target X = Link X - 80, Y = Link Y - 72: the view is centred on Link (0 on a side without a room that fits
    ; in the view: it stops at that edge, and the game scrolls to that room itself)
    ldh  a, [$FF98]
    ld   hl, PREV_LX
    sub  [hl]
    ld   [MOVE_X], a
    ldh  a, [$FF98]
    sub  80
    ld   hl, $FFD9          ; ZoneLimits: X (then no room that is not in the view: Target)
    call BoxClamp
    call QuickFit
    ld   de, (3 << 8) | 5   ; window index of the room on the left, on the right
    call Target
    ld   [TX], a
    ldh  a, [$FF99]
    ld   hl, PREV_LY
    sub  [hl]
    ld   [MOVE_Y], a
    ldh  a, [$FF99]
    sub  72
    ld   hl, $FFDB          ; ZoneLimits: Y (then no room that is not in the view: Target)
    call BoxClamp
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
    jp   z, .targets
    ld   b, a
    ld   a, [TX]
    and  a
    jp   z, .targets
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
    jp   nz, .targets
    ; the axis on which Link walks towards the side it looks at goes on: the other goes back (0 towards, 1 still,
    ; 2 away); else the side the camera looks at already (it follows him away from it: no rush back). By his speed
    ; (hLinkSpeedX/Y): walking, some frames he does not move a pixel (by MOVE_X/Y the axes would take turns)
    ldh  a, [$FF9B]
    ld   d, $01
    and  a
    jr   z, .yStill
    xor  b
    rlca
    and  $01
    add  a, a
    ld   d, a
.yStill:
    ldh  a, [$FF9A]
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
    jr   z, .stillOrBoth
    and  a
    jr   z, .wantY          ; towards on Y only
    ld   a, e
    and  a
    jr   nz, .stillOrBoth
    ld   a, [CAM_Y]         ; towards on X only: if the view looks along Y (that side), after 16 frames of it
    and  a
    jr   z, .xNow
    xor  b
    bit  7, a
    jr   nz, .xNow
    call CornerWait
    jr   c, .stillOrBothWait
.xNow:
    call CornerReset
    jr   .noVertical
.wantY:
    ld   a, [CAM_X]         ; (the same the other way: Link wiggling there does not swing the view)
    and  a
    jr   z, .yNow
    xor  c
    bit  7, a
    jr   nz, .yNow
    call CornerWait
    jr   c, .stillOrBothWait
.yNow:
    call CornerReset
    jr   .keepY
.stillOrBoth:
    call CornerReset
.stillOrBothWait:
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
    call LockedRoom
    ret  z
    xor  a
    ld   [TX], a
    ld   [TY], a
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
    ; heading for a side already and still in its last 40 pixels: kept whichever way he walks, the view goes by his
    ; distance to it (no swing as he turns around in a doorway)
    ld   hl, EDGE
    ld   a, e
    inc  a
    and  [hl]
    jr   z, .fresh
    ld   a, e
    and  a
    ld   a, d
    jr   nz, .zoneY
    cp   40
    ret  c
    cp   160 - 40
    ret  nc
    jr   .fresh
.zoneY:
    cp   8 + 40
    ret  c
    cp   136 - 40
    ret  nc
.fresh:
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
    ld   a, $06             ; EdgeShut (MARK_CODE + 6): no way out there by him (walls, closed doors): no room
    call MarkCall           ; change ahead
    jp   c, .noExit
    ld   d, $00
    ld   hl, OPENB
    add  hl, de
    ld   a, [hl]
    and  a
    jr   z, .closedSide
    call ZoneSide           ; it fits, but Link's zone keeps the view out of it (QuickFit): the game's scroll goes
    push bc                 ; there, from a view of the room only (no keeping across it: that is for other areas)
    jr   z, .exitBC
    pop  bc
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
    call WorldZ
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
    call EdgeWait           ; after 16 frames of walking towards it (wiggling there does not swing the view)
    jr   nc, .exit
    pop  de
    ret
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
    call WorldZ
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
    ld   l, a
    ld   h, HIGH(EXIT_MASK)
    ld   a, TABLES_BANK
    call FarByte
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
    call EdgeWaitReset
    ld   a, e
    inc  a
    cpl
    ld   hl, EDGE
    and  [hl]
    ld   [hl], a
    ret

; a = WORLD (1 on), l = a room (low byte) -> a = its first slot ($FF: not a room of the camera's; SLOT_TABLE).
; Keeps bc, de.
IndoorSlotOf:
    add  a, HIGH(SLOT_TABLE)
    ld   h, a
    ld   a, VTAB_BANK
    jp   FarByte

; a = WORLD (1-5), de = a room (low byte): its OpenMask indoors (SlotOpen of its first slot; 0: none). Keeps bc.
IndoorOpen:
    ld   l, e
    call IndoorSlotOf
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

; a = a target offset, d/e = window index of the room before/after: a, or 0 when that room is not in the view, or
; when a solid edge (trees, walls: CamStop) closes the current room's side to it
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
    jr   z, .none
    ld   a, b
    ret
.none:
    xor  a
    ret

; The zone Link is in (zoneData, bank ZONE_BANK; kept in WRAM bank 7 from his last cell) -> the camera's limits for
; this room in hMultiPurpose2-5 (FFD9-FFDC: X min, X max, Y min, Y max, signed): the view stays in the zone's box
; (centred on it where the box is smaller than the view). Indoors and before any zone: no limits.
ZoneLimits:
    ld   a, $80
    ldh  [$FFD9], a
    ldh  [$FFDB], a
    ld   a, $7F
    ldh  [$FFDA], a
    ldh  [$FFDC], a
#IF %(zones)d
    call WorldZ
    ret  nz
    ld   a, [LEDGE]
    ld   e, a
    ld   a, ZONE_RAM_BANK
    ldh  [$FF70], a
    ; Link's cell: column (X - 8) / 16, row (Y - 16) / 16 (a jump off a ledge, LEDGE: (Y - 8) / 16, his Y is where
    ; he lands already, the row above that the ledge's face). Past the room's left/top edge (X/Y from $C8: under 0,
    ; as on a room change's frame, by his speed) it is column/row 0, not the far side
    ldh  a, [$FF98]
    cp   $C8
    jr   nc, .colZero
    sub  8
    jr   nc, .colLow
.colZero:
    xor  a
.colLow:
    swap a
    and  $0F
    cp   10
    jr   c, .colHigh
    ld   a, 9
.colHigh:
    ld   c, a
    ld   d, 16
    ld   a, e
    and  a
    jr   z, .rowTop
    ld   d, 8
.rowTop:
    ldh  a, [$FF99]
    cp   $C8
    jr   nc, .rowZero
    sub  d
    jr   nc, .rowLow
.rowZero:
    xor  a
.rowLow:
    swap a
    and  $0F
    cp   8
    jr   c, .rowHigh
    ld   a, 7
.rowHigh:
    ld   b, a
    add  a, a
    add  a, a
    add  a, b
    add  a, a               ; row * 10
    add  a, c
    ld   c, a               ; the cell
    ld   hl, ZONE_KEY
    ldh  a, [$FFF6]
    cp   [hl]
    jr   nz, .look
    inc  hl
    ld   a, c
    cp   [hl]
    jr   z, .limits
.look:
    ld   hl, ZONE_KEY
    ldh  a, [$FFF6]
    ld   [hl+], a
    ld   [hl], c
    ld   e, a
    ld   d, $40             ; ZoneRoom
    call .byte
    cp   $FF
    jr   nz, .found
    ldh  a, [$FFF6]         ; the room's map of cells: ZoneMaps + ZoneMapIndex * 80 + cell
    ld   e, a
    ld   d, $41
    call .byte
    ld   l, a
    ld   h, $00
    add  hl, hl
    add  hl, hl
    add  hl, hl
    add  hl, hl             ; * 16
    ld   d, h
    ld   e, l
    add  hl, hl
    add  hl, hl             ; * 64
    add  hl, de             ; * 80
    ld   a, [ZONE_KEY + 1]
    ld   e, a
    ld   d, $00
    add  hl, de
    ld   de, $4600
    add  hl, de
    ld   d, h
    ld   e, l
    call .byte
.found:
    cp   $FE
    jr   nc, .limits        ; no zone there (a wall, a tiny pocket): the last one
    ld   hl, ZONE_ID
    cp   [hl]
    jr   z, .limits
    ld   [hl], a
    ld   l, a               ; its box: ZoneBox + zone * 4
    ld   h, $00
    add  hl, hl
    add  hl, hl
    ld   de, $4200
    add  hl, de
    ld   de, ZONE_BOX
    ld   bc, (4 << 8) | 1
    ld   a, ZONE_BANK
    call FARCOPY
.limits:
    ld   a, [ZONE_ID]
    cp   $FE
    jr   nc, .done
    ldh  a, [$FFF6]         ; the room's first column, row: (room & $0F) * 10, (room >> 4) * 8
    and  $0F
    ld   b, a
    add  a, a
    add  a, a
    add  a, b
    add  a, a
    ld   c, a
    ld   a, [ZONE_BOX]      ; X min: (x0 - column) * 16
    ld   b, c
    call EdgePixels
    ldh  [$FFD9], a
    ld   a, c               ; X max: (x1 + 1 - column - 10) * 16
    add  a, 10
    ld   b, a
    ld   a, [ZONE_BOX + 2]
    inc  a
    call EdgePixels
    ldh  [$FFDA], a
    ldh  a, [$FFF6]
    and  $F0
    rrca
    ld   c, a               ; row: (room >> 4) * 8
    ld   b, a
    ld   a, [ZONE_BOX + 1]
    call EdgePixels
    ldh  [$FFDB], a
    ld   a, c
    add  a, 8
    ld   b, a
    ld   a, [ZONE_BOX + 3]
    inc  a
    call EdgePixels
    ldh  [$FFDC], a
    ld   hl, $FFD9
    call .centre
    ld   hl, $FFDB
    call .centre
.done:
    ld   a, $01
    ldh  [$FF70], a
    ret
.centre:                    ; max < min (the box is smaller than the view): both their middle
    ld   a, [hl+]
    xor  $80
    ld   b, a
    ld   a, [hl]
    xor  $80
    cp   b
    ret  nc
    add  a, b
    rra
    xor  $80
    ld   [hl-], a
    ld   [hl], a
    ret
.byte:                      ; de = an address in ZONE_BANK -> a = its byte
    ld   h, d
    ld   l, e
    ld   de, ZONE_TMP
    ld   bc, (1 << 8) | 1
    ld   a, ZONE_BANK
    call FARCOPY
    ld   a, [ZONE_TMP]
    ret
#ELSE
    ret                     ; (ZONES off: no limits)
#ENDIF

; Where text boxes go in the BG maps (the game's dialog code reads DLG_ORIGIN for wBGOrigin: patched): with the
; camera on, rows 8 down in the window's map ($9D00), not over the world (helper 7 shows them in the box's place);
; else the room's place, as the game does. Set between boxes only.
DialogOrigin:
    ld   a, [$C19F]         ; wDialogState
    and  a
    ret  nz
    ld   a, [ACTIVE]
    and  a
    jr   z, .room
    ld   a, [HELPERS]
    and  a
    jr   z, .room
    ld   a, $05
    ld   [DLG_ORIGIN], a
    xor  a
    ld   [DLG_ORIGIN + 1], a
    ret
.room:
    ld   a, [$C12E]         ; wBGOriginHigh
    ld   [DLG_ORIGIN], a
    ld   a, [$C12F]
    ld   [DLG_ORIGIN + 1], a
    ret

; Helper 7's text box rows: bit n = row n of the box shown from the window's map, by the open/close animation
; frame (wDialogOpenCloseAnimationFrame): the game draws rows 3, 2, 4, 1, 5 opening, restores 5, 1, 4, 2, 3 closing
DialogRowMasks:
    db   $00, $04, $06, $0E, $0F, $1F

; No zone yet: ZoneLimits looks it up again
ZoneReset:
    ld   a, ZONE_RAM_BANK
    ldh  [$FF70], a
    ld   a, $FF
    ld   [ZONE_KEY], a
    ld   [ZONE_ID], a
    ld   a, $01
    ldh  [$FF70], a
    ret

; EdgeAhead: e = a side (1 up, 3 left, 5 right, 7 down) that fits, where the other axis has to go back: carry while
; Link has walked towards it under 16 frames in a row (its axis' EDGE_W, back to 0 by EdgeWaitReset). Keeps bc, de.
EdgeWait:
    ld   hl, EDGE_W
    ld   a, e
    cp   3
    jr   z, .count
    cp   5
    jr   z, .count
    inc  hl
.count:
    ld   a, ZONE_RAM_BANK
    ldh  [$FF70], a
    ld   a, [hl]
    cp   16
    jr   nc, .full
    inc  a
    ld   [hl], a
.full:
    ld   l, a
    ld   a, $01
    ldh  [$FF70], a
    ld   a, l
    cp   16
    ret
; e = an axis (0 X, 1 Y). Keeps bc, de.
EdgeWaitReset:
    ld   hl, EDGE_W
    ld   a, l
    add  a, e
    ld   l, a
    ld   a, ZONE_RAM_BANK
    ldh  [$FF70], a
    ld   [hl], $00
    ld   a, $01
    ldh  [$FF70], a
    ret

; Closed corners (MoveCamera): Link walks towards the side the view does not look at; carry while under 16 frames
; of it in a row (CornerReset otherwise). Keeps bc, e.
CornerWait:
    ld   a, ZONE_RAM_BANK
    ldh  [$FF70], a
    ld   a, [CORNER_T]
    inc  a
    ld   [CORNER_T], a
    ld   d, a
    ld   a, $01
    ldh  [$FF70], a
    ld   a, d
    cp   16
    ret
CornerReset:
    ld   a, ZONE_RAM_BANK
    ldh  [$FF70], a
    xor  a
    ld   [CORNER_T], a
    inc  a
    ldh  [$FF70], a
    ret

; a = target X (BoxClamp): towards a side that Link's zone lets the view see only part of the way into, less than a
; quick room change needs (QuickCamRange: 32 right, 33 left), none at all: the game's own scroll goes there then
; (it starts from a view of the room, KeepDraw draws it; from part of the way it could not)
QuickFit:
#IF %(zones)d
    bit  7, a
    jr   nz, .left
    and  a
    ret  z
    ld   c, a
    ldh  a, [$FFDA]         ; the box's right limit (signed)
    bit  7, a
    jr   nz, .none
    cp   32
    ld   a, c
    ret  nc
.none:
    xor  a
    ret
.left:
    ld   c, a
    ldh  a, [$FFD9]         ; the box's left limit (signed): -33 or less?
    bit  7, a
    jr   z, .none
    cp   $100 - 33 + 1
    ld   a, c
    ret  c
    xor  a
    ret
#ELSE
    ret                     ; (ZONES off: no limits, a as it is)
#ENDIF

; e = a side (1 up, 3 left, 5 right, 7 down) whose room fits in the view: z when Link's zone keeps the view from
; going as far into it as a quick room change needs (QuickCamRange; ZoneLimits). Keeps bc, de.
ZoneSide:
#IF %(zones)d
    ld   a, e
    cp   5
    jr   z, .right
    cp   3
    jr   z, .left
    cp   1
    jr   nz, .yes           ; down: from any view
    ldh  a, [$FFDB]         ; up: the box's top limit under 0
    bit  7, a
    jr   z, .no
.yes:
    or   $01
    ret
.right:
    ldh  a, [$FFDA]         ; right limit 32 or more
    bit  7, a
    jr   nz, .no
    cp   32
    jr   nc, .yes
.no:
    xor  a
    ret
.left:
    ldh  a, [$FFD9]         ; left limit -33 or less
    bit  7, a
    jr   z, .no
    cp   $100 - 33 + 1
    jr   c, .yes
    jr   .no
#ELSE
    or   $01                ; (ZONES off: nz)
    ret
#ENDIF

#IF %(zones)d
; a = a cell edge, b = the room's first cell -> a = (a - b) * 16, signed, to -128..127
EdgePixels:
    sub  b
    jr   c, .negative
    cp   8
    jr   nc, .high
    swap a
    ret
.high:
    ld   a, $7F
    ret
.negative:
    cpl
    inc  a
    cp   9
    jr   nc, .low
    swap a
    cpl
    inc  a
    ret
.low:
    ld   a, $80
    ret
#ENDIF

; a = a target offset, hl = its limits (min, max: ZoneLimits) -> a, in them (signed)
BoxClamp:
#IF %(zones)d
    xor  $80
    ld   b, a
    ld   a, [hl+]
    xor  $80
    cp   b
    jr   c, .notBelow
    jr   z, .notBelow
    xor  $80                ; below the min
    ret
.notBelow:
    ld   a, [hl]
    xor  $80
    cp   b
    jr   nc, .in
    xor  $80                ; above the max
    ret
.in:
    ld   a, b
    xor  $80
    ret
#ELSE
    ret                     ; (ZONES off: no limits, a as it is)
#ENDIF

IndexBit:                   ; window index 1, 3, 5, 7 -> its OpenMask bit
    db   $00, $02, $00, $08, $00, $10, $00, $40, $00

; [hl] moves towards b (signed) by STEP and a pixel more for each 16 of the distance, 4 at most (a wide gap closes
; faster, then eases in)
StepTowards:
    ld   a, b
    sub  [hl]               ; the difference
    ret  z
    ld   c, a
    ld   a, b               ; the way: by comparing them signed (they can be 128 or more apart: -32 to 96)
    xor  $80
    ld   e, a
    ld   a, [hl]
    xor  $80
    cp   e
    sbc  a, a               ; $FF: up to b, 0: down
    ld   e, a
    ld   a, c
    jr   nz, .distance
    cpl
    inc  a
.distance:
    ld   d, a
    swap a
    and  $0F
    ld   c, a
    ld   a, [STEP]
    add  a, c
    cp   4
    jr   c, .step
    ld   a, 4
.step:
    cp   d
    jr   c, .partway
    ld   [hl], b            ; there
    ret
.partway:
    bit  0, e
    jr   nz, .add
    cpl
    inc  a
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
    ld   a, [$C19F]         ; wDialogState: with a text box open, no. While it opens the game does not send the draw
    and  $7F                ; commands to the screen, then its letters take their place: a row drawn then was lost (old
    ret  nz                 ; tiles in the trees). The view waits for the box to close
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
    ld   a, c
    ld   [PART_WIN], a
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
    call EmitLive
    ld   c, $02             ; (what CellSync paints a few cells a frame, once it has been there: running with the boots it did
    jr   MarkPart           ; not get to them, they came in without their colour)
.notLive:
    call FindRecord         ; a room Link left: as it is now
    jr   nc, .map
    ld   [LIVE_REC], a
    call EmitLive
    ld   c, $01             ; (TX or TY past the part)
    jr   MarkPart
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
    call CopyPart
    ld   a, [LOC_X]
    ld   [TX], a
    ld   a, [LOC_Y]
    ld   [TY], a
    ld   c, $00
MarkPart:                   ; c: 0 the map's part, 1 a record's, 2 the current room's (TX or TY past it)
    ld   a, $03
; MARK_CODE's routine a (MARK_BANK), with bc and de
MarkCall:
    ld   [$DE03], a
    ld   a, MARK_BANK
    ld   [$DE01], a
    ld   a, HIGH(MARK_CODE)
MarkGo:
    ld   [$DE02], a
    ld   a, BANK_SELF
    ld   [$DE04], a
    jp   $0BD7              ; (Farcall)

; ACTOR_SRC's routine a (ACTOR_BANK), with bc and de: 0 RoomyPage, 3 Victim, 6 NeedsSlot, 9 KeepSprites, C PageLook, F RestStart, 12 RestRoom, 15 RoomPage, 18 BlockTable, 1B CameraRomSprites
ActorCall:
    ld   [$DE03], a
    ld   a, ACTOR_BANK
    ld   [$DE01], a
    ld   a, $40
    jr   MarkGo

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
    ; cell (y / 2) * 10 + x / 2; object address: $D711 + (y / 2) * 16 + x / 2; quarter: (y & 1) * 2 + (x & 1)
    ld   a, [TY]
    srl  a
    ld   c, a
    add  a, a
    add  a, a
    add  a, c
    add  a, a
    ld   c, a
    ld   a, [TX]
    srl  a
    add  a, c
    ld   [REC_CELL], a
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
    call WorldZ         ; the objects shown: WRAM bank 2 (the CGB overlay), indoors bank 1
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
    ; a room Link left: its shown objects in record LIVE_REC (WRAM bank 7), by cell
    ld   a, [REC_CELL]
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
    ld   de, $%(ow_tiles)04X     ; the game's tables of the objects' tiles: OverworldObjectsTilemapCGB,
    call WorldZ         ; IndoorObjectsTilemapCGB
    ld   a, $%(ow_tiles_bank)02X
    jr   z, .tiles
    ld   de, $%(in_tiles)04X
    ld   a, $%(in_tiles_bank)02X
.tiles:
    add  hl, de
    ld   de, LOC_X          ; (EmitLive took it: free)
    ld   bc, $0101
    call FARCOPY
    ld   a, [LOC_X]
    ld   hl, TILE_PTR
    call PutByte
    pop  hl
    ld   a, [LIVE_REC]
    inc  a
    jr   nz, .recordAttr
    call CellAttr           ; the current room: its table's, or the cell's own
    jr   .attr
.recordAttr:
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
PAGE_NO   := $DDBC          ; EntityLoop: the page whose entities are in the slots' tables (0: the game's own)
PAGE_OAM  := $DDCA          ; RunPages: wOAMNextAvailableSlot before the last page entity drew
PAGE_USED := $DDCB          ; and wC3C1 (the dynamic sprite bytes used this frame)
FLUSH_ON  := $DDCC          ; EntityLoop: what each entity draws goes to the extra sprites (helper 4)
SHEET_TAG := $DE0C          ; the sprite sheet tag of what the entity that drew last drew (SheetTag)
SHEET_ROOM := $C370         ; per entity (wEntitiesUnusedTableA, which the game never uses): the room whose sprite
                            ; sheets it uses, less SHEET_BASE, when not its room's (it went over, or came from one
                            ; that did); 0: its room's
SHEET_BASE := $%(sheet_base)02X ; a room without entities (sheetBase): 0 is no other's code
SHEET_ROOMS := $CE60        ; 9 bytes (WRAM $C5E0-$CE7F: the game uses none of it): WINROOMS, with rooms out of the
                            ; window some entities take their sheets from in place of some the view does not show
ROOM_USED := $C5E0          ; 9 bytes: PageLook: per room of the window, non-zero: an entity of the slots' tables is in it
PAGE_WEAPON := $C5F8        ; PageLook: 1 when a weapon of Link's is there
REST_OPEN := $C5E9          ; RestItem: the sprites that wait in the buffer are resting items'
REST_PALS := $C5EA          ; the palettes (a bit each) of what RestItem drew (patches/enemydrops.py MarkFrame takes and clears it)
REST_KNOWN := $C5EB         ; REST_ROOM.. are of this frame
REST_ROOM := $C5EC          ; the room of the last item, and
REST_BX   := $C5ED          ; its place in the picture (2 bytes, as BIAS_X),
REST_BY   := $C5EF          ; (2 bytes)
REST_CODE := $C5F1          ; its ROOMCODE, $FF: out of the block
REST_LINK := $C5F2          ; where Link is in the picture (X + 24, Y + 16)
REST_TOOL := $C5F4          ; non-zero: the boomerang or the hookshot is out, then where (as Link)
REST_Y    := $C5F7
SHOTS_ONLY := $CE69         ; RoomPasses: the room is out of the view, only its shots run (IsShot)
SHOTS_ANY := $CE6A          ; frames left to look for them: a shot went over a line (Migrate)
OBJ_SAVE  := $DCB0          ; WRAM bank 7, 80 bytes: the current room's objects while another room's entity runs
                            ; (not $C0A0: LoZR's item messages are built there, wCustomMessage)
SLOT_SAVE := $C0F0          ; slot statuses before loading a room's entities (only in LoadOneNeighbour, never with a
                            ; text box open: the longest item messages built at $C0A0 reach $C0FD then)

LOADED    := $DD56          ; 2 bytes: block rooms whose entities exist (bit = block index)
LAST_ROOM := $DD58
SH_X      := $CE6E          ; Sort: where the page entry's entity is, for ToolNear
SH_Y      := $CE6F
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

; a = a room -> a, c = its window index (the 3x3 rooms around CENTER), b = 0. Carry: it is not one of them, or it does not fit in the
; view (a: the index then too). Keeps de, hl. (Every entity of every pass asks: a table, bank $84's BlockTable.)
BlockIndex:
    ld   c, a
    ld   a, [WORLD]
    cp   DUNGEON_WORLD
    ld   a, c
    call nc, ToV            ; (a dungeon's rooms: by the layout)
    push hl
    ld   hl, BLOCK_BASE
    ld   c, a
    ld   a, PAGE_BANK
    ldh  [$FF70], a
    ld   a, c
    sub  [hl]
    cp   BLOCK_BASE - BLOCK_T
    jr   c, .near
    ld   a, $03             ; (a place right of the window: $FF)
.near:
    ld   l, a
    ld   c, [hl]
    ld   a, $01
    ldh  [$FF70], a
    pop  hl
    ld   a, c
    ld   b, $00
    srl  a
    ld   c, a
    ret

; a = a room: its window index, carry when it is not one of the 3x3 rooms around CENTER (fit or not). Changes b, c.
WinIndex:
    push hl
    call ToV                ; (a dungeon's rooms: by the layout)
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
    pop  hl
    and  a
    ret
.no:
    pop  hl
    scf
    ret

; a = a room (low byte) -> a = its place in the world's grid of rooms: itself, in a dungeon its virtual number (VTAB,
; by the layout; 0: none). Keeps bc, de, hl. (WRAM bank 1 on.)
ToV:
    push hl
    ld   h, HIGH(VTAB)
    jr   Vtab
; a = a place in the grid (ToV) -> a = the room there (in a dungeon 0: none). Keeps bc, de, hl.
ToR:
    push hl
    ld   h, HIGH(VTAB) + 1
Vtab:
    ld   l, a
    ld   a, [WORLD]
    cp   DUNGEON_WORLD
    ld   a, l
    jr   c, .done
    ld   a, $07
    ldh  [$FF70], a
    ld   l, [hl]
    ld   a, $01
    ldh  [$FF70], a
    ld   a, l
.done:
    pop  hl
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
    ld   a, [WORLD]         ; a dungeon: its VTAB into WRAM bank 7 (ToV, ToR)
    sub  DUNGEON_WORLD
    jr   c, .placed
    add  a, a
    add  a, HIGH(VTAB_ROM)
    ld   h, a
    ld   l, $00
    ld   de, VTAB
    xor  a
    ldh  [$FFD7], a
    ldh  [$FFD8], a
    ld   bc, $0002          ; 2 rows of 256
    ld   a, $07
    ldh  [$FF70], a
    ld   a, VTAB_BANK
    call FARCOPY            ; (it is in WRAM banks 1 and 7)
    ld   a, $01
    ldh  [$FF70], a
.placed:
    ld   a, $FC
    ld   [CELL_I], a        ; CellSync: a new pass in 4 frames (the room change's are busy)
    ldh  a, [$FFF6]
    ld   [CENTER], a
    call ToV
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
    ld   a, $18             ; BlockTable
    call ActorCall
    ; the room's attribute table (1 KB) into ATTR_CACHE, WRAM bank 7 (indoors: its map's)
    call WorldZ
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
    ld   hl, IndoorAttrBank
    add  hl, bc
    ld   a, [hl]
    jr   .attrBank
.overworldAttr:
    ld   a, [CENTER]        ; AttrTable (bank ATTR_BANK): 2 bytes a room, the address' high byte, then the bank
    ld   l, a               ; (bits 6-7: the address' low byte >> 5), to ATTR_CACHE first
    ld   h, $00
    add  hl, hl
    ld   de, ATTR_TABLE
    add  hl, de
    ld   de, ATTR_CACHE
    ld   bc, $0201
    xor  a
    ldh  [$FFD7], a
    ldh  [$FFD8], a
    ld   a, $07
    ldh  [$FF70], a
    ld   a, ATTR_BANK
    call FARCOPY
    ld   a, [ATTR_CACHE]
    ld   d, a
    ld   a, [ATTR_CACHE + 1]
    ld   c, a
    ld   a, $01
    ldh  [$FF70], a
    ld   a, c
    and  $C0
    rrca
    ld   e, a
    ld   a, c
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
    xor  a                  ; MarkSetup: the check colours of the rooms around
    jp   MarkCall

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
    ld   [CTX_CODE], a      ; (0 with CTX_ROOM 0: AddTranscientVfx notes it)
    inc  a
    ld   [SORT_TIME], a
    ld   a, PAGE_BANK
    ldh  [$FF70], a
    ld   c, PAGE_N - 1
.page:
    ld   a, c
    call PageHigh
    ld   l, $80             ; the status rows (wEntitiesStatusTable = table 8)
    xor  a
    ld   b, 16
.clear:
    ld   [hl+], a
    dec  b
    jr   nz, .clear
    dec  c
    bit  7, c
    jr   z, .page
    ld   a, $01
    ldh  [$FF70], a
    ret

; A save state of an older version has other things where the pages are: they start empty, the rooms around load again
PagesReady:
    ld   a, PAGE_BANK
    ldh  [$FF70], a
    ld   hl, PAGE_SIGN
    ld   a, [hl+]
    cp   $A5
    jr   nz, .new
    ld   a, [hl]
    cp   $97
    ld   a, $01
    jr   nz, .new
    ldh  [$FF70], a
    ret
.new:
    ld   hl, PAGE_SIGN
    ld   a, $A5
    ld   [hl+], a
    ld   [hl], $97
    ld   a, $01
    ldh  [$FF70], a
    ld   a, $18             ; BlockTable
    call ActorCall
    call ResetEntities
    ld   a, [ACTIVE]
    and  a
    ret  z
    ld   hl, LOADED         ; the room Link is in is the game's (window index 4); the slots' entities of others go
    set  4, [hl]
    ld   de, $C280
.slot:
    ld   a, e
    add  a, $60
    ld   l, a
    ld   h, $C3             ; wEntitiesRoomTable
    ldh  a, [$FFF6]
    cp   [hl]
    jr   z, .stays
    ld   a, e
    add  a, $20
    ld   l, a               ; wEntitiesTypeTable: Link's things stay
    ld   a, [hl]
    cp   $09
    jr   c, .stays
    xor  a
    ld   [de], a
.stays:
    inc  e
    ld   a, e
    cp   $90
    jr   nz, .slot
    ret

; a = a page (0: page 1) -> h = the high byte of its tables. Keeps l, bc, de.
PageHigh:
    ld   h, a
    add  a, a
    add  a, h
    add  a, HIGH(PAGES)
    cp   HIGH(PAGES) + 9
    jr   c, .bank4
    sub  HIGH(PAGES) + 9 - HIGH(PAGES0)
.bank4:
    ld   h, a
    ret

; h = the high byte of a page's tables -> de = its hitboxes (96 apart). Keeps bc, hl.
PageBoxes:
    ld   a, h
    sub  HIGH(PAGES)
    jr   nc, .bank4
    add  a, HIGH(PAGES) + 9 - HIGH(PAGES0)
.bank4:
    swap a                  ; (0, 3, 6, 9, 12) * 32
    add  a, a
    ld   e, a
    ld   a, HIGH(PAGE_BOXES)
    adc  a, $00
    ld   d, a
    ret

; Every frame with the camera on: load one neighbour room's entities (as shadows), then make the entities of
; rooms in view live and the others shadows
Neighbours:
    call PagesReady
    ldh  a, [$FFF6]
    ld   [LAST_ROOM], a
    call BlockIndex
    ld   [CUR_INDEX], a
    ld   a, [$C19F]         ; not while a text box is open (the game stops entities then)
    and  a
    ret  nz
    call Reserve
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
    ld   [SPR_TYPE], a
    cp   $01                ; the boomerang: it comes back (its room's pass runs, in the view or not: RoomPasses)
    jr   nz, .noBoomerang
    ld   a, 60
    ld   [SHOTS_ANY], a
    jr   .liveNext
.noBoomerang:
    call IsShot
    jr   c, .active
    ld   a, [SPR_TYPE]
    cp   $09                ; Link's things (bombs, the hookshot...) stay
    jr   c, .liveNext
.active:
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
    push af                 ; (its room)
    ld   b, 40
    ld   a, [SPR_TYPE]
    cp   $45                ; (boulders: as the others)
    jr   z, .margin
    call IsShot
    jr   nc, .margin
    ld   b, 16
.margin:
    pop  af
    call EntityActive
    pop  bc
    jr   c, .liveNext
    ld   a, [SPR_TYPE]
    call IsShot
    jr   nc, .waits
    ld   a, [SPR_TYPE]      ; (ENTITY_BOULDERS, state 0: what makes them, no shot: it waits)
    cp   $45
    jr   nz, .shotGone
    ld   hl, $C290
    add  hl, bc
    ld   a, [hl]
    and  a
    jr   z, .waits
.shotGone:
    ld   hl, $C280          ; a shot out of the view: gone (it would hang there until the view comes back)
    add  hl, bc
    ld   [hl], b
    jr   .liveNext
.waits:
    push bc
    ld   a, c
    call SlotToShadow
    pop  bc
.liveNext:
    ld   a, c
    add  a, 4
    ld   c, a
    cp   16
    jp   c, .live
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
    ld   [SH_ROOM], a
    ld   a, d
    ld   [SH_X], a
    ld   a, e
    ld   [SH_Y], a
    ld   a, c
    ld   b, 24
    call EntityActive
    pop  hl
    jr   c, .shadowSeen
    ld   a, [SPR_TYPE]
    cp   $01
    jr   z, .shadowNext
    push hl
    call IsShot
    pop  hl
    jr   nc, .shadowNext
    ld   a, [SPR_TYPE]
    ld   b, a
    ld   a, PAGE_BANK       ; a shot out of the view: gone
    ldh  [$FF70], a
    set  7, l               ; its status
    ld   a, b
    cp   $45
    jr   nz, .pageShotGone
    set  4, l               ; (its state 0: what makes the boulders)
    ld   a, [hl]
    res  4, l
    and  a
    jr   z, .pageKept
.pageShotGone:
    ld   [hl], $00
.pageKept:
    ld   a, $01
    ldh  [$FF70], a
    jr   .shadowNext
.shadowSeen:
    push hl
    call SlotFor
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
    cp   PAGE_N * 16
    jp   c, .shadow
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
    ; X + the room's bias + margin, in 0 to 160 + 2 * margin (a dungeon's rooms: by the layout)
    ldh  a, [$FFF6]
    call ToV
    and  $0F
    ld   h, a
    ld   a, c
    call ToV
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
    call ToV
    swap a
    and  $0F
    ld   h, a
    ld   a, c
    call ToV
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
    ; into a page with room for them (its tables in the slots' place meanwhile): the first one is often full
    ld   a, [HELPERS]
    and  a
    jr   z, LoadRoom
    push bc
    ld   b, 9
    xor  a                  ; RoomyPage
    call ActorCall
    pop  bc
    jr   nc, LoadRoom
    ld   a, e
    inc  a
    ld   [PAGE_NO], a
    push bc
    call ExchangePage
    pop  bc
    call LoadRoom
    call ExchangePage
    xor  a
    ld   [PAGE_NO], a
    ret

; The entities of window room c, into the slots
LoadRoom:
    ; which slots are in use now (and 4 free at least: else later)
    ld   hl, $C280
    ld   de, SLOT_SAVE
    ld   b, $00             ; free ones
.save:
    ld   a, [hl+]
    ld   [de], a
    and  a
    jr   nz, .used
    inc  b
    push hl                 ; a free slot's SHEET_ROOM: a new actor is of this room
    ld   a, l
    sub  $11
    ld   l, a
    inc  h
    ld   [hl], $00
    pop  hl
.used:
    inc  e
    jr   nz, .save          ; (SLOT_SAVE: $C0F0-$C0FF)
    ld   a, b
    cp   4
    jr   nc, .room
    and  a                  ; (no carry: none loaded)
    ret
.room:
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
    ; every slot in use now: some of the room's entities may not have fit (the game skips those): take the new ones
    ; back, the room loads later (its entities are never half there)
    ld   hl, $C280
    ld   c, 16
.full:
    ld   a, [hl+]
    and  a
    jr   z, .fits
    dec  c
    jr   nz, .full
    ld   c, $00
.undo:
    ld   b, $00
    ld   hl, SLOT_SAVE
    add  hl, bc
    ld   a, [hl]
    and  a
    jr   nz, .undoNext
    ld   hl, $C280
    add  hl, bc
    ld   [hl], b
.undoNext:
    inc  c
    ld   a, c
    cp   16
    jr   nz, .undo
    ld   a, [SH_ROOM]
    call WinIndex
    call LoadedBit
    cpl
    and  [hl]
    ld   [hl], a
    scf
    ret
.fits:
    ld   a, [PAGE_NO]       ; (in a page already)
    and  a
    ret  nz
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

; Slot a -> a free page entry, the slot becomes free (carry). When there is none it stays in its slot (never lost: its
; room counts as loaded, the game would not load it again)
SlotToShadow:
    ld   c, a
    ld   b, $00
    call FreeShadow
    ret  nc
    call MoveHitbox         ; (carry)
    ld   e, c
    ld   d, $C2             ; slot c's 48 tables -> the entry's
    call CopyRows48
    ld   b, $00
    ld   hl, $C280
    add  hl, bc
    ld   [hl], b
    scf
    ret

; The hitbox of slot c -> page entry hl's (carry), or back (no carry). Without it an entity had the last one's of its slot:
; none in a slot not used yet, nothing touched it. Keeps bc, hl.
MoveHitbox:
    push bc
    push hl
    push af
    call PageBoxes
    ld   a, l
    add  a, a
    add  a, a
    add  a, e
    ld   e, a
    ld   a, c
    add  a, a
    add  a, a
    add  a, $80
    ld   l, a
    ld   h, $D5
    ld   b, 4
    pop  af                 ; (the carry stays through the loop)
.loop:
    ld   c, [hl]
    ld   a, PAGE_BANK
    ldh  [$FF70], a
    jr   nc, .from
    ld   a, c
    ld   [de], a
.from:
    ld   a, [de]
    ld   c, a
    ld   a, $01
    ldh  [$FF70], a
    ld   [hl], c
    inc  de
    inc  hl
    dec  b
    jr   nz, .loop
    pop  hl
    pop  bc
    ret

; hl = a free page entry for the entity of slot c, carry. No carry: none. bc kept. (Where others of its room are, in a page that
; keeps 4 free after it, for what its entities make as they run: RoomPage)
FreeShadow:
    push bc
    ld   a, $15             ; RoomPage
    call ActorCall
    pop  bc
    ld   a, d               ; (0: none, no carry)
    and  a
    ret  z
    ld   a, e
    call PageHigh
    ld   l, $80             ; its status row
    ld   a, PAGE_BANK
    ldh  [$FF70], a
.find:
    ld   a, [hl+]
    and  a
    jr   nz, .find
    ld   a, l
    sub  $81
    ld   l, a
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
    and  a
    call MoveHitbox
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

; hl = page entry SH_ENTRY (0-79): page 1 + SH_ENTRY / 16, slot SH_ENTRY mod 16
ShadowEntry:
    ld   a, [SH_ENTRY]
    and  $0F
    ld   l, a
    ld   a, [SH_ENTRY]
    swap a
    and  $0F
    jp   PageHigh

; a = the free slots of the first page. Keeps bc, de.
LiveFree:
    push bc
    ld   hl, $C280
    ld   bc, $1000
.slot:
    ld   a, [hl+]
    and  a
    jr   nz, .used
    inc  c
.used:
    dec  b
    jr   nz, .slot
    ld   a, c
    pop  bc
    ret

; An entity of the first page that matters least (Victim, b: up to which class) goes to another page: carry. There it runs
; as well (RunPages); only what flies or is thrown does not hit it.
Evict:
    ld   a, $03             ; Victim
    call ActorCall
    ret  nc
    ld   a, e
    jp   SlotToShadow

; Every frame: 4 slots of the first page stay free for what is new: the game makes everything there (a drop, a shot, dust...),
; and what found none was never there (a bush's item, with 16 items and butterflies around)
Reserve:
    ld   a, [HELPERS]       ; (the pages run)
    and  a
    ret  z
    ld   b, 3
.again:
    call LiveFree
    cp   4
    ret  nc
    push bc
    ld   b, 5
    call Evict
    pop  bc
    ret  nc
    dec  b
    jr   nz, .again
    ret

; c = a slot for page entry's entity SPR_TYPE of room SH_ROOM, carry: while there are more than those 4, or when it needs one
; (NeedsSlot: what matters less makes room for it)
SlotFor:
    ld   a, [HELPERS]
    and  a
    jr   z, FreeSlot
    call LiveFree
    cp   6
    jr   nc, FreeSlot
    ld   a, [SPR_TYPE]
    ld   b, a
    ld   a, $06             ; NeedsSlot
    call ActorCall
    ret  nc
    ld   b, 4
    call Evict
    jr   c, FreeSlot
    ldh  a, [$FFF6]
    ld   hl, SH_ROOM
    cp   [hl]
    jr   z, FreeSlot
    call LiveFree
    cp   5
    jr   nc, FreeSlot
    and  a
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

; The entity loop (00:39EE, through bank $3E FreeCameraLoop), instead of the game's: the current room's entities
; first, as the game runs them (all of them with the camera off). Then, room by room, the entities of the neighbour
; rooms, in their room's context: hMapRoom, hRoomStatus, Link's position in its coordinates, its objects (one
; context switch a room). Their sprites are then moved to where the room is (MoveForeignSprites, ApplyCamera).
EntityLoop:
    ld   a, BANK_SELF
    ld   [$DBAF], a
    call PagesReady
    xor  a
    ld   [HOME_SAVED], a
    ld   a, [ACTIVE]
    and  a
    jr   z, .all
    ldh  a, [$FFF6]
    call BlockIndex
    jr   c, .leaves         ; leaving the block: the game's
    ld   [CUR_INDEX], a
    ldh  a, [$FFF6]
    ld   [HOME_ROOM], a
    xor  a
    ld   [LOOP_KIND], a
    ld   a, [HELPERS]       ; with the helpers, every entity's sprites become extra sprites: no flicker
    ld   [FLUSH_ON], a
    call PassStart
    ld   a, $0F             ; RestStart
    call ActorCall
    ld   hl, SHOTS_ANY
    ld   a, [hl]
    and  a
    jr   z, .noShots
    dec  [hl]
.noShots:
    ld   hl, WINROOMS       ; the sprite sheets' rooms (SheetTag)
    ld   de, SHEET_ROOMS
    ld   c, 9
.sheetRooms:
    ld   a, [hl+]
    ld   [de], a
    inc  de
    dec  c
    jr   nz, .sheetRooms
    call FlushStart
    ld   a, $0C             ; PageLook
    call ActorCall
    call LoopPass
    call RoomPasses
    call RestoreHome
    call FlushLast
    call RunPages
    call LinkBorders
    xor  a
    ld   [FLUSH_ON], a
    ld   a, $FE
    ld   [LOOP_KIND], a
    ret
.leaves:
    call DropNeighbours     ; (it would run the rooms' around the one Link left as the new one's)
.all:
    xor  a
    ld   [FLUSH_ON], a
    call PassStart
    call SpritesStart       ; (the game's own 24 sprites: room for every entity's, patches/sprites.py)
    ld   a, $FF
    ld   [LOOP_KIND], a
    call LoopPass
    jp   SpritesAway

; The emulator learns the frame's entity pass starts (helper 13): the extra sprites start over (a frame the game did
; no OAM DMA for leaves its own), and with the camera off (FLUSH_ON 0) no dialog box hides sprites any more
PassStart:
    ld   a, [HELPERS]
    and  a
    ret  z
    ld   a, [EXT_PALS]
    ld   [EXT_PALS + 1], a
    xor  a
    ld   [EXT_PALS], a
    ld   a, [FLUSH_ON]
    ld   [PARAMS], a
    ld   a, $0D
    ldh  [$FF7F], a
    ret

; The passes of the neighbour rooms' entities
RoomPasses:
    ld   c, $00
.room:
    ld   b, $00
    ld   hl, ROOM_USED      ; (PageLook; an entity that goes into a room in this pass has had its turn)
    add  hl, bc
    ld   a, [hl]
    and  a
    jr   z, .nextRoom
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
    push bc
    call RoomInView         ; (only the rooms the view shows: the others' entities wait, as the game's own do; what is
    sbc  a, a               ; shot flies on there, until it has left the picture: Sort)
    inc  a
    ld   [SHOTS_ONLY], a
    pop  bc
    jr   z, .seen
    ld   a, [SHOTS_ANY]
    and  a
    jr   z, .notSeen
.seen:
    ld   b, $00
    ld   hl, WINROOMS
    add  hl, bc
    ld   a, [hl]
    ld   [LOOP_ROOM], a
    ld   a, $01
    ld   [LOOP_KIND], a
    push bc
    call LoopPass
    pop  bc
.notSeen:
    xor  a
    ld   [SHOTS_ONLY], a
.nextRoom:
    inc  c
    ld   a, c
    cp   9
    jr   nz, .room
    ret

; Pages 1 to 5 (with the emulator's helpers, not during a room transition): each page's tables are swapped with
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
    call FlushSlots
    xor  a
    ld   [LOOP_KIND], a
    ld   a, $0C             ; PageLook
    call ActorCall
    call LoopPass
    call RoomPasses
    call RestoreHome
    call FlushLast
    call ExchangePage
.nextPage:
    ld   a, [PAGE_NO]
    inc  a
    cp   PAGE_N + 1
    jr   c, .page
    xor  a
    ld   [PAGE_NO], a
    ret

; hl = the status row of page PAGE_NO
PageStatus:
    ld   a, [PAGE_NO]
    dec  a
    call PageHigh
    ld   l, $80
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
    ld   a, [PAGE_NO]
    dec  a
    call PageHigh
    call PageBoxes
    ld   hl, PARAMS         ; their hitboxes: 4 rows of 16 bytes at $D580
    ld   a, $80
    ld   [hl+], a
    ld   a, $D5
    ld   [hl+], a
    ld   a, e
    ld   [hl+], a
    ld   a, d
    ld   [hl+], a
    inc  l
    ld   [hl], 4
    ld   a, $05
    ldh  [$FF7F], a
    ret

; An entity runs (AnimateSlot, bc = the slot): what the one before drew goes to the extra sprites first. Its
; sprites get the tag of the room whose sprite sheets it uses (SHEET_TAG): the emulator draws them from those
; sheets when they are not the ones in VRAM (helper 6).
PageAnimate:
    ld   a, [FLUSH_ON]
    and  a
    jr   nz, .flush
    call SpritesAway        ; (the camera is off)
    jp   AnimateSlot
.flush:
    call FlushLast
    call SheetTag
.run:
    ld   a, [$C3C0]
    ld   [PAGE_OAM], a
    ld   [OAM_START], a     ; (MoveForeignSprites)
    ld   a, [$C3C1]
    ld   [PAGE_USED], a
    jp   AnimateSlot

;SPRITES_SOURCE

; SHEET_TAG = entity c's sprite sheet tag: 1 + the window index of the room whose sheets it uses (SHEET_ROOM: the
; one it came from, else its room), in the high nibble (ROOMCODE's); 0: not in the window
SheetTag:
    ld   e, $00
    ld   hl, SHEET_ROOM
    add  hl, bc
    ld   a, [hl]
    and  a
    jr   z, .own
    add  a, SHEET_BASE
    jr   .room
.own:
    ld   hl, $C3E0
    add  hl, bc
    ld   a, [hl]
    and  a
    jr   nz, .room
    ld   a, [HOME_ROOM]     ; (0: the current room's)
.room:
    push bc
    push af
    call BlockIndex
    pop  de                 ; d = the room
    jr   c, .far
    inc  a
.tag:
    pop  bc
    swap a
    ld   [SHEET_TAG], a
    ret
.far:                       ; out of the window by now (carried, or it followed Link): it takes the place of one the
    ld   hl, SHEET_ROOMS    ; view never shows, the side it does not look to
    ld   a, [CAM_X]
    bit  7, a
    jr   z, .rows
    inc  l
    inc  l
.rows:
    ld   e, 3
.row:
    ld   a, l
    add  a, (LOW(WINROOMS) - LOW(SHEET_ROOMS)) & $FF
    ld   c, a
    ld   b, HIGH(WINROOMS)
    ld   a, [bc]
    cp   [hl]
    jr   z, .take
    ld   a, [hl]
    cp   d
    jr   z, .take
    ld   a, l
    add  a, 3
    ld   l, a
    dec  e
    jr   nz, .row
    xor  a
    jr   .tag
.take:
    ld   [hl], d
    ld   a, l
    sub  LOW(SHEET_ROOMS) - 1
    jr   .tag

BoxRows:                    ; hl = PARAMS + 4: the rows shown, the box's first row, the window map's row offset, the
                            ; sprite in screen coordinates over the box
    ld   a, [DLG_ORIGIN]
    cp   $05
    ld   a, $00
    jr   nz, .rows
    ld   a, [$C19F]
    and  $7F
    cp   $05
    ld   a, $00
    jr   c, .rows           ; opening, not drawn yet
    ld   a, [$C19F]
    and  $7F
    cp   $05
    ld   a, [$C16F]         ; wDialogOpenCloseAnimationFrame
    jr   z, .frame          ; rows being drawn
    ld   a, [$C19F]
    and  $7F
    cp   $0E
    ld   a, $1F
    jr   c, .rows           ; all drawn
    ld   a, [$C19F]
    and  $7F
    cp   $0E
    ld   a, $00
    jr   nz, .rows          ; closed
    ld   a, [$C16F]         ; closing: rows not restored yet
    cpl
    add  a, 6               ; 5 - frame
.frame:
    cp   6
    jr   c, .mask
    ld   a, 5
.mask:
    push hl
    ld   e, a
    ld   d, $00
    ld   hl, DialogRowMasks
    add  hl, de
    ld   a, [hl]
    pop  hl
.rows:
    ld   [hl+], a
    ld   e, a
    ld   a, [$C19F]
    bit  7, a
    ld   a, 1
    jr   z, .boxTop
    ld   a, 10
.boxTop:
    ld   [hl+], a
    ld   [hl], 8
    inc  hl
    ld   a, e
    and  a
    jr   z, .noArrow
    ld   a, 6 + 1           ; sprite 6 (C018): the box's arrow or choice cursor, which the game draws at screen
.noArrow:                   ; coordinates (17:7D7C, 17:7DCC); free while a box is open
    ld   [hl], a
    ret

; Before the entities draw (FLUSH_ON): what the dynamic sprites hold goes to the extra sprites, and each entity
; draws from the first one (its sprites never go past the end of the buffer: the game would put the second of a pair
; at sprite 36, outside it). The emulator learns where the sprite sheets are (helper 6), and the free slots'
; SHEET_ROOM goes (the game never clears it: the entities it loads there are their room's).
FlushStart:
    ld   a, [FLUSH_ON]
    and  a
    ret  z
    ld   a, [$C19F]         ; wDialogState: its box hides every sprite behind it (helper 7: the box's rectangle,
    ld   hl, PARAMS         ; top or bottom of the screen)
    and  a
    jr   z, .noBox
    ld   [hl], 8
    inc  hl
    ld   c, 8
    bit  7, a               ; (DIALOG_BOX_BOTTOM_FLAG)
    jr   z, .top
    ld   c, 80
.top:
    ld   [hl], c
    inc  hl
    ld   [hl], 152
    inc  hl
    ld   a, c
    add  a, 40
    ld   [hl+], a
    call BoxRows
    jr   .box
.noBox:
    ld   c, 8
.clear:
    ld   [hl+], a
    dec  c
    jr   nz, .clear
.box:
    ld   a, $07
    ldh  [$FF7F], a
    ld   hl, SheetConfig
    ld   de, PARAMS
    ld   c, 10
.config:
    ld   a, [hl+]
    ld   [de], a
    inc  de
    dec  c
    jr   nz, .config
    call WorldZ         ; indoors: its world's table of the rooms' sheets (IndoorSheets, 1 KB a world)
    jr   z, .sheetsSet
    dec  a
    add  a, a
    add  a, a
    add  a, $40
    ld   [PARAMS + 4], a
    xor  a
    ld   [PARAMS + 3], a
    ld   a, $%(indoor_sheets_bank)02X
    ld   [PARAMS + 2], a
.sheetsSet:
    ld   a, $06
    ldh  [$FF7F], a
FlushSlots:                 ; (each page's)
    ld   c, 15
.slot:
    ld   b, $00
    ld   hl, $C280
    add  hl, bc
    ld   a, [hl]
    and  a
    jr   nz, .next
    ld   hl, SHEET_ROOM
    add  hl, bc
    ld   [hl], a
.next:
    dec  c
    bit  7, c
    jr   z, .slot
    jp   FlushAll

SheetConfig:                ; helper 6: SHEET_ROOMS, SPRITE_NEED (bank, address; indoors IndoorSheets), wLoadedEntitySpritesheets,
    dw   SHEET_ROOMS        ; NpcTilesBankTable (bank 0), AdjustBankNumberForGBC's bit
    db   SPRITES_BANK
    dw   SPRITE_NEED, $C193, $2E6F
    db   $20

; The dynamic sprites the last entity drew (from PAGE_OAM to wOAMNextAvailableSlot, around the end of the buffer)
; -> the extra sprites, and their slots free again. bc kept.
FlushLast:
    ld   a, [FLUSH_ON]
    and  a
    ret  z
    call OverSides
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
    ld   [SHEET_TAG], a
    ld   [REST_OPEN], a
    ld   a, [PAGE_OAM]
    ld   [$C3C0], a
    ld   a, [PAGE_USED]
    ld   [$C3C1], a
    ret

; What the last entity drew over its room's top or left side (in the air, in Link's hands...: its Y or X is 0 or less,
; which the emulator takes for a hidden sprite, or for one far right): in the coordinates of the room there. bc kept.
OverSides:
    ldh  a, [$FFEF]         ; hActiveEntityPosY: near the top? (else 160 and up is below the room, or hidden)
    add  a, 32
    cp   32 + 80
    jr   c, .near
    ldh  a, [$FFEE]         ; hActiveEntityPosX: near the left side?
    add  a, 32
    cp   64
    ret  nc
.near:
    push bc
    ld   a, [PAGE_OAM]
.sprite:
    ld   e, a
    ld   a, [$C3C0]
    cp   e
    jr   z, .done
    ld   d, $00
    ld   hl, $C030          ; wDynamicOAMBuffer
    add  hl, de
    ld   a, e
    srl  a
    srl  a
    add  a, LOW(ROOMCODE)
    ld   c, a
    ld   b, HIGH(ROOMCODE)
    ld   a, [bc]            ; 1 + (dx + 1) * 4 + dy + 1, 0: the current room's
    and  a
    jr   nz, .code
    ld   a, 1 + 4 + 1
.code:
    ld   d, a
    ldh  a, [$FFEF]
    add  a, 32
    cp   32 + 80
    jr   nc, .yDone
    ld   a, [hl]
    cp   160
    jr   nc, .above
    and  a
    jr   nz, .yDone
    ldh  a, [$FFEC]         ; (hActiveEntityVisualPosY) Y 0: the entity's own row, or what Link carries (else a sprite it did not draw)
    and  a
    jr   z, .above
    ldh  a, [$FFEA]         ; hActiveEntityStatus
    cp   $07
    jr   nz, .next
.above:
    dec  d
    ld   a, d
    and  $03
    jr   z, .hide           ; (dy + 1 was 0: two rooms above, never in view)
    ld   a, [hl]
    add  a, 128
    ld   [hl], a
.yDone:
    ldh  a, [$FFEE]
    add  a, 32
    cp   64
    jr   nc, .xDone
    inc  hl
    ld   a, [hl-]
    and  a
    jr   z, .left
    cp   200
    jr   c, .xDone
.left:
    ld   a, d
    sub  4
    jr   c, .hide
    jr   z, .hide
    ld   d, a
    inc  hl
    ld   a, [hl]
    add  a, 160
    ld   [hl-], a
.xDone:
    ld   a, d
    cp   1 + 4 + 1
    jr   z, .next           ; the current room's as it was
    ld   [bc], a
    jr   .next
.hide:
    ld   [hl], $00
.next:
    ld   a, e
    add  a, 4
    cp   $60
    jr   c, .sprite
    xor  a
    jr   .sprite
.done:
    pop  bc
    ret

; All 24 dynamic sprites -> the extra sprites. bc kept.
FlushAll:
    xor  a
    ld   [SHEET_TAG], a
    ld   e, $00
    ld   a, $60
    call FlushRange
    xor  a
    ld   [$C3C0], a
    ld   [$C3C1], a
    ld   [PAGE_OAM], a
    ld   [PAGE_USED], a
    ret

; Dynamic sprites from byte e, a bytes -> the extra sprites (helper 4, with their ROOMCODE and SHEET_TAG), their
; palettes noted in EXT_PALS. bc, de kept.
FlushRange:
    srl  a
    srl  a
    ld   [PARAMS + 3], a
    jr   z, .palsDone
    push bc
    push hl
    ld   b, a
    ld   a, e
    add  a, $33             ; wDynamicOAMBuffer + e: the first one's attributes
    ld   l, a
    ld   h, $C0
    ld   a, [EXT_PALS]
    ld   c, a
.pal:
    ld   a, [hl]
    and  $07
    inc  a
    push bc
    ld   b, a
    xor  a
    scf
.bit:
    rla
    dec  b
    jr   nz, .bit
    pop  bc
    or   c
    ld   c, a
    ld   a, l
    add  a, 4
    ld   l, a
    dec  b
    jr   nz, .pal
    ld   a, c
    ld   [EXT_PALS], a
    pop  hl
    pop  bc
    ld   a, [PARAMS + 3]
.palsDone:
    ld   a, [SHEET_TAG]
    and  a
    call nz, .tag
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
.tag:
    push bc
    ld   c, a
    ld   a, [PARAMS + 3]
    and  a
    jr   z, .tagged
    ld   b, a               ; sprites
    ld   a, e
    srl  a
    srl  a
    add  a, LOW(ROOMCODE)
    ld   l, a
    ld   h, HIGH(ROOMCODE)
.tagOne:
    ld   a, [hl]
    or   c
    ld   [hl+], a
    dec  b
    jr   nz, .tagOne
.tagged:
    pop  bc
    ret

; A pass of the entity loop (LOOP_KIND), slot 15 to 0 like the game: while it runs, the entities of the other rooms
; next to its room are in its room's coordinates (ConvertSlots), so that what looks at other entities (weapons,
; explosions, pushes) finds them where they are
LoopPass:
    call PassRoom
    jp   z, LoopPassRaw
    ld   a, [LOOP_KIND]
    and  a
    jr   z, .home           ; (the current room's pass runs those of rooms out of the block too)
    ld   a, [SHOTS_ONLY]    ; (RoomPasses: some of its entities are here)
    and  a
    jr   z, .convert
    call ShotUsed
    ret  nc                 ; no shot of its room's
    jr   .convert
.home:
    ldh  a, [$FFF6]         ; the current room's entities: their borders as an entity pass's (Link's again in
    call ContextBorders     ; FillBorders, before he moves)
    call PassRoom
.convert:
    ld   a, [PAGE_WEAPON]   ; only while a weapon of Link's is out (PageLook): what else meets entities of other rooms?
    ld   [CONVERTING], a
    and  a
    jp   z, LoopPassRaw
    ld   e, $00
    call ConvertSlots
    call LoopPassRaw
    call PassRoom
    ret  z
    ld   e, $01
    jp   ConvertSlots

; d = a room: carry when a shot of it is in the slots (SHOTS_ONLY). Keeps de.
ShotUsed:
    ld   bc, 15
.shot:
    ld   hl, $C280
    add  hl, bc
    ld   a, [hl]
    and  a
    jr   z, .nextShot
    ld   hl, $C3E0
    add  hl, bc
    ld   a, [hl]
    cp   d
    jr   nz, .nextShot
    ld   hl, $C3A0
    add  hl, bc
    ld   a, [hl]
    call IsShot
    ret  c
.nextShot:
    dec  c
    bit  7, c
    jr   z, .shot
    and  a
    ret

; d = the room of the pass (LOOP_KIND, LOOP_ROOM); z: none (all entities as the game runs them)
PassRoom:
    ld   a, [LOOP_KIND]
    inc  a
    ret  z
    dec  a
    ldh  a, [$FFF6]
    jr   z, .room
    ld   a, [LOOP_ROOM]
.room:
    ld   d, a
    or   $01                ; nz
    ret

; d = a room: the positions of the slots' entities of rooms of the block next to it in its coordinates (e = 0), or
; back (e = 1). 8 bits: what looks at another entity takes the difference of their positions.
ConvertSlots:
    ld   a, d
    call BlockIndex         ; the place of the pass's room in the window
    ld   hl, BlockX
    add  hl, bc
    ld   a, [hl]
    ldh  [$FFD9], a
    ld   hl, BlockY
    add  hl, bc
    ld   a, [hl]
    ldh  [$FFDA], a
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
    ld   a, [hl]
    cp   d
    jr   z, .next
    push bc
    call BlockIndex         ; its room's
    jr   c, .pop
    ld   hl, BlockX
    add  hl, bc
    ldh  a, [$FFD9]
    ld   c, a
    ld   a, [hl]
    ld   b, $00
    push hl
    sub  c
    ld   c, a               ; dx
    inc  a
    cp   $03
    pop  hl
    jr   nc, .pop
    ld   a, l               ; (BlockY: 9 bytes on)
    add  a, BlockY - BlockX
    ld   l, a
    jr   nc, .row
    inc  h
.row:
    ldh  a, [$FFDA]
    cpl
    inc  a
    add  a, [hl]            ; dy
    ld   l, c
    ld   h, a
    inc  a
    cp   $03
    jr   nc, .pop
    pop  bc
    push hl
    ld   a, h
    call Times128
    call .sign
    ld   hl, $C210
    add  hl, bc
    add  a, [hl]
    ld   [hl], a
    pop  hl
    ld   a, l
    call Times160
    call .sign
    ld   hl, $C200
    add  hl, bc
    add  a, [hl]
    ld   [hl], a
    jr   .next
.pop:
    pop  bc
.next:
    dec  c
    bit  7, c
    jr   z, .loop
    ret
.sign:
    bit  0, e
    ret  z
    cpl
    inc  a
    ret

; Entity c just ran in its room's pass: a pixel into a room of its area next to it (projectiles: before their 6 pixels
; a frame take them past the border column) (the window's), it becomes
; that room's. Only its room changes: the pass converts it into that room's coordinates as it ends (ConvertSlots).
; Its load order gets bit 7: its room's list of killed entities is not its new room's, and its check stays with it
; (patches/enemydrops.py Held: with SHEET_ROOM, its room). Back in its room it is as it was. Keeps c (b = 0).
Migrate:
    call PassRoom
    ret  z
    call LockedRoom         ; (no entity goes over a locked room's sides)
    ret  nz
    ld   b, $00
    ld   hl, $C280
    add  hl, bc
    ld   a, [hl]
    and  a
    ret  z
    cp   $07                ; (what Link carries changes room with him: ConvertEntities)
    ret  z
    push de
    ld   hl, $C200
    add  hl, bc
    ld   d, h
    ld   e, l
    call Shows
    pop  de
    ret  z
    ld   hl, $C3E0
    add  hl, bc
    ld   a, [hl]
    cp   d
    ret  nz
    ld   hl, $C220          ; X (sign, 8 to 168 in the room)
    add  hl, bc
    ld   a, [hl]
    ld   hl, $C200
    add  hl, bc
    ld   e, 1               ; MigrateTable index: right
    bit  7, a
    jr   nz, .left
    and  a
    jr   nz, .go
    ld   a, [hl]            ; (8-bit: past the left side is 232 and up)
    sub  8 - 1
    cp   168 + 1 - (8 - 1)
    jr   c, .y
    cp   232 - (8 - 1)
    jr   c, .go
.left:
    inc  e
    jr   .go
.y:
    ld   hl, $C230          ; Y (sign, 16 to 144)
    add  hl, bc
    ld   a, [hl]
    ld   hl, $C210
    add  hl, bc
    ld   e, 3               ; below
    bit  7, a
    jr   nz, .above
    and  a
    jr   nz, .go
    ld   a, [hl]
    sub  16 - 1
    cp   144 + 1 - (16 - 1)
    ret  c
    cp   240 - (16 - 1)
    jr   c, .go
.above:
    inc  e
.go:
    ld   hl, MigrateTable - 5
.entry:
    ld   a, l
    add  a, 5
    ld   l, a
    jr   nc, .noCarry
    inc  h
.noCarry:
    dec  e
    jr   nz, .entry
    push hl
    call RoomMask           ; that side in its area
    ld   e, a
    pop  hl
    ld   a, [hl+]
    and  e
    ret  z
    call StepRoom           ; the room there
    push hl
    call EnemyIntoVillage
    pop  hl
    jr   c, .hold
    call CrossOK
    ret  c                  ; it stays (its turn had a wall there: Walled)
.migrate:
    push hl
    ld   hl, $C3A0
    add  hl, bc
    ld   a, [hl]
    call IsShot
    pop  hl
    jr   nc, .notShot
    ld   a, 60              ; it may go on in a room out of the view (RoomPasses)
    ld   [SHOTS_ANY], a
.notShot:
    ld   a, [hl+]           ; its sign table: in range again
    push hl
    add  a, c
    ld   l, a
    ld   h, $C2
    ld   [hl], b
    ld   hl, $C3E0
    add  hl, bc
    ld   [hl], e
    ld   hl, $C460          ; wEntitiesLoadOrderTable
    add  hl, bc
    ld   a, [hl]            ; (0-7, $80-$87; the others: $FF)
    ld   [hl], $FF
    res  7, a
    cp   $08
    jr   nc, .noNumber
    set  7, a
    ld   [hl], a
.noNumber:
    push hl
    ld   hl, SHEET_ROOM     ; its sprite sheets stay its room's
    add  hl, bc
    ld   a, [hl]
    and  a
    jr   nz, .sheets
    ld   a, d
    sub  SHEET_BASE
    ld   [hl], a
.sheets:
    add  a, SHEET_BASE
    cp   e
    jr   nz, .away
    ld   [hl], b            ; back in its room
    pop  hl
    ld   a, [hl]
    push hl
    inc  a
    jr   z, .away
    res  7, [hl]
.away:
    pop  hl
    pop  hl
    ld   a, [CONVERTING]    ; the pass converts it as it ends (ConvertSlots), else now
    and  a
    ret  nz
    ld   a, [hl+]           ; its position table
    add  a, c
    ld   e, a
    ld   d, $C2
    ld   a, [de]
    add  a, [hl]
    ld   [de], a
    ret
.hold:                      ; an enemy at a village's line (it may fly over walls): it stays on its side
    ld   a, e
    sub  d                  ; 1 right, -1 left, 16 below, -16 above
    ld   hl, $C200          ; X (8 to 168)
    ld   e, 168 - 1
    cp   $01
    jr   z, .set
    ld   e, 8
    cp   $FF
    jr   z, .set
    ld   hl, $C210          ; Y (16 to 144)
    ld   e, 144 - 1
    cp   $10
    jr   z, .set
    ld   e, 16
.set:
    add  hl, bc
    ld   [hl], e
    ld   a, l
    add  a, $20             ; its sign ($C220, $C230)
    ld   l, a
    ld   [hl], b
    ret

; Can entity c of room d go into room e: one of the window's, with the same sprite sheets for it in both rooms
; (SpritesMissing, SpriteDraws: else it would show with others there, or be hidden)? Carry: no. Keeps bc, de, hl.
CrossOK:
    push hl
    push de
    push bc
    ld   a, e
    call BlockIndex
    pop  bc
    push bc
    jr   c, .done
    ld   hl, $C3A0          ; side view's platforms and weights stay in their room (as in the game: they turn at its edge)
    add  hl, bc
    ld   a, [hl]
    sub  $A3                ; ENTITY_SIDE_VIEW_PLATFORM_HORIZONTAL, _VERTICAL, _PLATFORM, _WEIGHTS
    cp   4
    jr   c, .done
    ld   a, [hl]            ; what is shot or thrown flies on: a wall there stops it when it gets to it, as in its room
    call IsShot
    jr   c, .sheets
    call CrossCell          ; the cell there: a wall?
    jr   c, .done
    ld   a, d               ; a room to kill the enemies of (its or the new one): its enemies stay in it, and no
    call KillRoom           ; other room's go in (as in the game: else it is done without the ones that left)
    jr   c, .done
    ld   a, e
    call KillRoom
    jr   c, .done
    call EnemyIntoVillage
    jr   c, .done
.sheets:
    ld   a, [HELPERS]       ; (the emulator draws any entity from its own sheets: helper 6)
    and  a
    jr   nz, .yes
    ld   hl, $C3A0
    add  hl, bc
    ld   a, [hl]
    cp   $09                ; (Link's things: always there)
    jr   c, .yes
    ld   l, a
    ld   h, HIGH(TYPE_SLOTS)
    ld   a, TABLES_BANK
    call FarByte
    ld   b, a               ; its slots
    ld   l, d               ; SPRITE_NEED, 4 per room: d its room, e the new one
    ld   h, $00
    add  hl, hl
    add  hl, hl
    ld   a, e
    ld   de, SPRITE_NEED
    add  hl, de
    ld   e, a
    ld   d, $00
    sla  e
    rl   d
    sla  e
    rl   d
    push hl
    ld   hl, SPRITE_NEED
    add  hl, de
    ld   d, h
    ld   e, l
    pop  hl
.slot:
    srl  b
    jr   nc, .nextSlot
    call SpriteByte
    push hl
    push af
    ld   h, d
    ld   l, e
    call SpriteByte
    ld   h, a
    pop  af
    cp   h
    pop  hl
    jr   nz, .no
.nextSlot:
    inc  hl
    inc  de
    ld   a, b
    and  a
    jr   nz, .slot
.yes:
    and  a
    jr   .done
.no:
    scf
.done:
    pop  bc
    pop  de
    pop  hl
    ret

; a = a room of this WORLD: carry when its event is to kill enemies and it is still to happen: its enemies stay in it,
; no others go in (RoomFight, MARK_BANK). Keeps bc, de.
KillRoom:
    push bc
    ld   c, a
    ld   a, $0C
    call MarkCall
    pop  bc
    ret

; Entity c going into room e: carry when it is an enemy (HostileTypes) and e a village's room (where the village
; music plays): enemies go from room to room, but not into the villages. Keeps bc, de.
EnemyIntoVillage:
    call WorldZ
    jr   nz, .no
    ld   a, e
    and  $EE
    cp   $CC                ; Animal Village: $CC $CD $DC $DD
    jr   z, .village
    ld   a, e
    cp   $80
    jr   z, .no
    and  $CC
    cp   $80                ; Mabe Village: $81-$83 $90-$93 $A0-$A3 $B0-$B3
    jr   nz, .no
.village:
    ld   hl, $C3A0
    add  hl, bc
    ld   a, [hl]
    ld   hl, HostileTypes
    jr   TypeBit
.no:
    and  a
    ret

; a = an entity's type: carry when it is a shot (ShotTypes). Keeps bc, de.
IsShot:
    ld   hl, ShotTypes
; a = an entity's type, hl = a table of a bit per type: its bit in carry. Keeps bc, de.
TypeBit:
    push bc
    ld   b, a
    rrca
    rrca
    rrca
    and  $1F
    add  a, l
    ld   l, a
    jr   nc, .byte
    inc  h
.byte:
    ld   a, b
    and  $07
    inc  a
    ld   b, a
    ld   a, [hl]
.bit:
    rrca                    ; its bit -> carry
    dec  b
    jr   nz, .bit
    pop  bc
    ret

ShotTypes:                  ; bit (type & 7) of byte (type >> 3): what is shot or thrown
    db   %(shots)s
HostileTypes:               ; bit (type & 7) of byte (type >> 3): an enemy
    db   %(hostile)s

; Entity c of room d going into room e (next to it): carry when the cell it goes into there is a wall to it
; (WallMask: walls, bushes, rocks; the column or row at that side, by its position). Keeps bc, de.
CrossCell:
    push bc
    push de
    ld   a, d
    call ToV
    ld   d, a
    ld   a, e
    call ToV
    sub  d
    ld   d, a               ; the side: 1 right, -1 left, 16 below, -16 above (a dungeon's: by the layout)
    ld   b, $00
    ld   hl, $C210          ; its row: (Y - 16) / 16, 0 to 7
    add  hl, bc
    ld   a, [hl]
    sub  16
    jr   nc, .rowLow
    xor  a
.rowLow:
    cp   8 * 16
    jr   c, .rowHigh
    ld   a, 7 * 16
.rowHigh:
    and  $F0
    inc  a
    push af                 ; row << 4 | 1
    ld   hl, $C200          ; its column: (X - 8) / 16, 0 to 9
    add  hl, bc
    ld   a, [hl]
    sub  8
    jr   nc, .colLow
    xor  a
.colLow:
    cp   10 * 16
    jr   c, .colHigh
    ld   a, 9 * 16
.colHigh:
    and  $F0
    inc  a
    ld   b, a               ; b = column << 4 | 1
    pop  af
    ld   c, a               ; c = row << 4 | 1
    ld   a, d
    cp   1
    jr   nz, .notRight
    ld   b, $01             ; going right: its column 0
.notRight:
    cp   256 - 1
    jr   nz, .notLeft
    ld   b, $91             ; left: column 9
.notLeft:
    cp   16
    jr   nz, .notBelow
    ld   c, $01             ; below: row 0
.notBelow:
    cp   256 - 16
    jr   nz, .notAbove
    ld   c, $71             ; above: row 7
.notAbove:
    ld   a, [CONVERTING]    ; (B_W: BorderCopy's)
    push af
    push af                 ; the object goes here, on the stack
    db   $F8, $01           ; ld hl, sp + 1
    ld   d, h
    ld   a, e
    ld   e, l
    call BorderCopy
    pop  af                 ; a = the object
    ld   e, a
    pop  af
    ld   [CONVERTING], a
    ld   a, e               ; in WallMask (32 bytes, a bit per object: the overworld's; indoors' with the doors): a wall
    rrca
    rrca
    rrca
    and  $1F
    ld   b, a
    call WorldZ
    ld   a, b
    jr   z, .overworld
    add  a, 32
.overworld:
    ld   hl, WallMask
    add  a, l
    ld   l, a
    jr   nc, .mask
    inc  h
.mask:
    ld   a, e
    and  $07
    inc  a
    ld   b, a
    ld   a, [hl]
.bit:
    rrca
    dec  b
    jr   nz, .bit
    pop  de                 ; (carry: that bit)
    pop  bc
    ret

; Entity c runs (PageAnimate; ForeignAnimate: another room's): the sides of its room it is near but cannot go over
; (WallSides) are walls to it meanwhile ($FF, as the game's at the edge of the screen: it bounces off, or hits).
WalledForeign:
    ld   hl, ForeignAnimate
    jr   Walled
WalledPage:
    ld   hl, PageAnimate
Walled:
    push hl
    call WallSides
    pop  hl
    and  a
    jr   z, .go
    push af
    push bc
    push hl
    ld   b, a
    ld   a, $FF
    call FreeSides          ; walls there (not over deep water or lava)
    pop  hl
    pop  bc
    call .go
    pop  af
    push bc                 ; those sides: the pass's borders again (ContextFill)
    ld   b, a
    ld   a, [BORDER_ROOM]
    ld   d, a
    call ContextFill
    pop  bc
    ret
.go:
    jp   hl

; a = the sides (1 right, 2 below, 8 left, 16 above) where entity c's borders are ground (ContextBorders: its room
; d's pass) and it is near one (24 pixels) but cannot go into the room there (CrossOK). Keeps bc.
WallSides:
    call PassRoom
    jr   z, .none
    ld   a, [BORDER_OPEN]
    inc  a
    jr   nz, .none
    ld   a, [BORDER_ROOM]
    cp   d
    jr   nz, .none
    ld   hl, $C3E0
    add  hl, bc
    ld   a, [hl]
    cp   d
    jr   nz, .none
    ld   e, $00
    ld   hl, WallTable
.side:
    ld   a, [hl+]           ; its OpenMask bit (0: the end)
    and  a
    jr   z, .end
    ldh  [$FFD7], a
    push hl
    inc  hl
    ld   a, [hl+]           ; its position, near: from, count (8 bits)
    push bc
    add  a, c
    ld   c, a
    ld   b, $C2
    ld   a, [bc]
    pop  bc
    sub  [hl]
    inc  hl
    cp   [hl]
    pop  hl
    jr   nc, .skip          ; (most are not near)
    push hl
    push bc
    ldh  a, [$FFD7]
    ld   b, a
    call RoomMask
    and  b
    pop  bc
    pop  hl
    jr   z, .skip
    push hl
    push de
    call StepRoom           ; the room there
    call CrossOK
    pop  de
    pop  hl
    jr   nc, .skip
    push hl
    inc  hl
    inc  hl
    inc  hl
    inc  hl
    ld   a, [hl]            ; that side
    or   e
    ld   e, a
    pop  hl
.skip:
    ld   a, l
    add  a, 5
    ld   l, a
    jr   nc, .side
    inc  h
    jr   .side
.end:
    ld   a, e
    ret
.none:
    xor  a
    ret

WallTable:                  ; OpenMask bit, step, position table, near (from, count), side (FillSides)
    db   1 << 4, 1, $00, 144, 88, $01 ; right
    db   1 << 3, 256 - 1, $00, 232, 56, $08 ; left
    db   1 << 6, 16, $10, 120, 120, $02 ; below
    db   1 << 1, 256 - 16, $10, 240, 56, $10 ; above
    db   0

MigrateTable:               ; OpenMask bit, step, sign table, position table (low bytes), what it gets
    db   1 << 4, 1, $20, $00, 256 - 160 ; right
    db   1 << 3, 256 - 1, $20, $00, 160 ; left
    db   1 << 6, 16, $30, $10, 128 ; below
    db   1 << 1, 256 - 16, $30, $10, 128 ; above

; Entity c of another room runs (PageAnimate). What it draws to the background goes (it would show in the current
; room's place: a bomb that cuts grass there); a story character that looks at Link wherever he is across the room
; (Marin at the shore: his height only) sees him far away.
ForeignAnimate:
    ld   a, [$D600]         ; wDrawCommand, and its attributes'
    push af
    ld   a, [$DC90]
    push af
    ld   hl, $C3A0
    add  hl, bc
    ld   a, [hl]
    cp   $C1                ; ENTITY_MARIN_AT_THE_SHORE
    jr   nz, .run
    ldh  a, [$FF99]
    push af
    ld   a, $F0
    ldh  [$FF99], a
    call PageAnimate
    pop  af
    ldh  [$FF99], a
    jr   .drop
.run:
    call PageAnimate
.drop:
    ld   hl, $DC90
    pop  af
    call .size
    ld   hl, $D600
    pop  af
.size:
    ld   [hl+], a
    ld   e, a
    ld   d, $00
    add  hl, de
    ld   [hl], d
    ret

LoopPassRaw:
    ld   c, 15
.loop:
    ld   b, $00
    ld   hl, $C280
    add  hl, bc
    ld   a, [hl]
    and  a
    jp   z, .next
    ld   hl, $C3E0
    add  hl, bc
    ld   a, [LOOP_KIND]
    inc  a
    jr   z, .run
    dec  a
    jr   nz, .foreign
    ; the current room's pass: its entities, and those of rooms out of the block
    ldh  a, [$FFF6]
    cp   [hl]
    jr   nz, .notHome
    call AtRest             ; an item on the ground: no walls, no lines for it, and nothing to do out of the picture
    jr   nc, .homeMoves
    call RestItem
    jp   c, .next
    call PageAnimate
    call KeepItem
    jp   .next
.homeMoves:
    call Throttled
    jp   c, .next
    jr   .run
.notHome:
    ld   a, [hl]
    push bc
    call BlockIndex
    pop  bc
    jp   nc, .next          ; a block room's: its room's pass (or it waits)
.run:
    call IsButterfly        ; (it flies over everything: no walls for it)
    jr   z, .fly
    call EntityBorders
    call WalledPage
    jr   .ran
.fly:
    call PageAnimate
.ran:
    call Migrate
    jp   .next
.foreign:
    ld   a, [LOOP_ROOM]
    cp   [hl]
    jp   nz, .next
    ld   a, [SHOTS_ONLY]
    and  a
    jr   z, .any
    push hl
    ld   hl, $C3A0
    add  hl, bc
    ld   a, [hl]
    call IsShot
    pop  hl
    jp   nc, .next
.any:
    call AtRest
    jr   nc, .moves
    call RestItem
    jp   c, .next
    jr   .context
.moves:
    call Throttled
    jp   c, .next
.context:
    ld   a, [CTX_CODE]      ; (0: none is in place)
    and  a
    jr   z, .switch
    ld   a, [CTX_ROOM]
    cp   [hl]
    jr   z, .inPlace
.switch:
    push bc
    call SwitchTo
    pop  bc
    ret  nc                 ; no context for it: its entities wait
.inPlace:
    call EnsureObjects
    ld   a, [$C3C0]         ; wOAMNextAvailableSlot
    ld   [OAM_START], a
    call AtRest
    jr   c, .item
    call IsButterfly
    push af
    call nz, WalledForeign
    pop  af
    call z, ForeignAnimate
    push bc
    call MoveForeignSprites
    pop  bc
    call Migrate
    jp   .next
.item:
    call ForeignAnimate
    call KeepItem
    push bc
    call MoveForeignSprites
    pop  bc
.next:
    dec  c
    bit  7, c
    jp   z, .loop
    ret

; z: entity c is a butterfly. Keeps bc, de.
IsButterfly:
    ld   hl, $C3A0          ; wEntitiesTypeTable
    add  hl, bc
    ld   a, [hl]
    cp   $6E
    ret

; Entity c: carry: a check's item ($30: a pot's, a bush's, an enemy's, a key) that lies on the ground: it does nothing but
; wait there for Link, the boomerang or the hookshot. Keeps bc, hl. (Its speed down never settles: gravity, the ground.)
AtRest:
    push hl
    ld   hl, $C3A0          ; wEntitiesTypeTable
    add  hl, bc
    ld   a, [hl]
    cp   $30                ; ENTITY_KEY_DROP_POINT
    jr   nz, .no
    ldh  a, [$FFF9]         ; (side view: it falls by its Y)
    and  a
    jr   nz, .no
    ld   hl, $C280
    add  hl, bc
    ld   a, [hl]
    cp   $05                ; active
    jr   nz, .no
    ld   hl, $C320          ; speed Z: not up
    add  hl, bc
    ld   a, [hl]
    dec  a
    bit  7, a
    jr   z, .no
    ld   hl, $C240          ; speed X, Y, its height
    add  hl, bc
    ld   a, [hl]
    ld   hl, $C250
    add  hl, bc
    or   [hl]
    ld   hl, $C310
    add  hl, bc
    or   [hl]
    ld   hl, $C390          ; wEntitiesPrivateState5Table: what took it (the boomerang, the hookshot)
    add  hl, bc
    or   [hl]
    ld   hl, $C2E0          ; its countdown: Link holds it up
    add  hl, bc
    or   [hl]
    jr   nz, .no
    pop  hl
    scf
    ret
.no:
    pop  hl
    and  a
    ret

; Entity c of room [hl], an item at rest (AtRest). Carry: it is done: out of the picture (it waits), or drawn as it was the last
; time it ran (KeepItem). It runs every 8th frame, and while Link, the boomerang or the hookshot is near (40 pixels). hl kept.
; (A room full of cut bushes has 30 of them: run each frame they took more time than all the rest.)
RestItem:
    ld   a, [FLUSH_ON]      ; (without the extra sprites: as the others)
    and  a
    jp   z, OffScreen
    ld   a, [$C124]         ; (a room change: the game moves everything)
    and  a
    ret  nz
    push hl
    ld   d, [hl]
    ld   a, [REST_KNOWN]
    and  a
    jr   z, .place
    ld   a, [REST_ROOM]
    cp   d
    jr   z, .placed
.place:
    ld   a, $12             ; RestRoom
    call ActorCall
.placed:
    ld   a, [REST_CODE]
    inc  a
    jp   z, .no
    ld   hl, $C200          ; X, in the picture (from -24 to 184)
    add  hl, bc
    ld   a, [hl]
    ld   hl, REST_BX
    call .inPicture
    cp   160 + 48
    jp   nc, .off
    ld   d, a
    ld   hl, $C210          ; Y (from -16 to 160)
    add  hl, bc
    ld   a, [hl]
    ld   [REST_Y], a
    ld   hl, REST_BY
    call .inPicture
    sub  24 - 16
    jp   c, .off
    cp   144 + 32
    jp   nc, .off
    ld   e, a
    ldh  a, [$FFE7]         ; its turn?
    add  a, c
    ld   hl, PAGE_NO
    add  a, [hl]
    and  $07
    jp   z, .no
    ld   hl, REST_LINK
    call .near
    jp   c, .no
    ld   hl, REST_TOOL
    ld   a, [hl+]
    and  a
    jr   z, .draw
    call .near
    jp   c, .no
.draw:
    ld   hl, $C290          ; wEntitiesStateTable (an item's: not used, 0 when it is made): $80 | its sprites
    add  hl, bc
    ld   a, [hl]
    bit  7, a
    jp   z, .no
    push bc
    push af
    ld   a, [REST_OPEN]
    and  a
    jr   z, .flush
    ld   a, [$C3C0]
    cp   $60 - 8            ; (22 in the buffer at most: its end is its start, OverSides would never get there)
    jr   c, .room
.flush:
    call FlushLast          ; what something else drew, or a full buffer
    ld   a, $01
    ld   [REST_OPEN], a
.room:
    ld   hl, $C200
    add  hl, bc
    ld   e, [hl]
    pop  af
    ld   hl, $C260          ; (its speeds' fractions: it does not move)
    add  hl, bc
    dec  a
    and  $01
    jr   nz, .pair
    ld   a, e
    add  a, 4
    ld   e, a
    call .sprite
    jr   .done
.pair:
    call .sprite
    ld   a, e
    add  a, 8
    ld   e, a
    ld   hl, $C3F0          ; (its recoil speeds)
    add  hl, bc
    call .sprite
.done:
    pop  bc
    pop  hl
    scf
    ret
.off:
    pop  hl
    scf
    ret
.no:
    pop  hl
    and  a
    ret
.inPicture:                 ; a + the 16 bits at hl + 24: $FF: not from 0 to 254
    add  a, [hl]
    inc  hl
    ld   e, a
    ld   a, [hl]
    adc  $00
    ld   h, a
    ld   a, e
    add  a, 24
    ld   e, a
    ld   a, h
    adc  $00
    ld   a, e
    ret  z
    ld   a, $FF
    ret
.near:                      ; carry: d, e within 40 pixels of the place at hl
    ld   a, d
    sub  [hl]
    inc  hl
    add  a, 40
    cp   81
    ret  nc
    ld   a, e
    sub  [hl]
    add  a, 40
    cp   81
    ret
.sprite:                    ; hl: the row its tile is in (its attributes: the row after), e: X. Keeps bc, e
    push bc
    ld   b, [hl]
    ld   a, l
    add  a, $10
    ld   l, a
    jr   nc, .row
    inc  h
.row:
    ld   c, [hl]
    ld   a, [$C3C0]
    ld   d, a
    add  a, $30
    ld   l, a
    ld   h, $C0             ; wDynamicOAMBuffer
    ld   a, [REST_Y]
    ld   [hl+], a
    ld   a, e
    ld   [hl+], a
    ld   a, b
    ld   [hl+], a
    ld   [hl], c
    ld   a, d
    srl  a
    srl  a
    add  a, LOW(ROOMCODE)
    ld   l, a
    ld   h, HIGH(ROOMCODE)
    ld   a, [REST_CODE]
    ld   [hl], a
    ld   a, d
    add  a, 4
    ld   [$C3C0], a
    ld   a, c               ; its palette is in use
    and  $07
    ld   b, a
    inc  b
    xor  a
    scf
.bit:
    rla
    dec  b
    jr   nz, .bit
    ld   hl, REST_PALS
    or   [hl]
    ld   [hl], a
    pop  bc
    ret

; Entity c, an item at rest, just ran: what it drew (from PAGE_OAM on) for RestItem, if it still lies there. Keeps bc.
KeepItem:
    ld   a, [FLUSH_ON]
    and  a
    ret  z
    call AtRest
    ret  nc
    ld   a, [PAGE_OAM]
    ld   d, a
    ld   a, [$C3C0]
    ld   e, a
    ld   a, $09             ; KeepSprites
    jp   ActorCall

; Entity c of room [hl] (the current room or one next to it). Carry: it waits this frame. Off screen (by 16
; pixels at least: bigger sprites), an active entity runs every other frame only. hl kept.
Throttled:
    push hl
    ld   hl, $C3A0
    add  hl, bc
    ld   a, [hl]
    pop  hl
    dec  a                  ; ENTITY_BOOMERANG: every frame (it steers back when hFrameCounter & 3 is 0: never in an odd slot's frames)
    ret  z
    ldh  a, [$FFE7]         ; hFrameCounter
    add  a, c
    rra
    ret  nc                 ; its frame
; Entity c of room [hl]. Carry: it is active and out of the picture. hl kept.
OffScreen:
    ld   a, [$C124]         ; a room change: every entity runs (the game moves them all by its scroll step, and
    and  a                  ; ConvertEntities undoes that for all of them)
    ret  nz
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
    call ToV                ; (a dungeon's rooms: by the layout)
    and  $0F
    ld   e, a
    ld   a, [hl]
    call ToV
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
    call ToV
    swap a
    and  $0F
    ld   e, a
    ld   a, [hl]
    call ToV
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

; ---------------------------------------------------------------------------------------------------------------
; Cells of the current room whose attributes the game gives otherwise than the room's table (spots that hold a
; check, chest colours, merged palettes: the hooks at 1A:6638). The camera draws rooms from their tables (the game
; did not draw the room Link walked into), so CellSync asks the game for each cell, a few a frame, keeps the ones
; that differ in CELLS (EmitLive draws them from there) and redraws them. When Link leaves a room its cells go back
; to its table's: the colours the rooms around the current one get.
; ---------------------------------------------------------------------------------------------------------------
CellSync:
    ld   a, CELL_HOOKS
    and  a
    ret  z
    ld   a, [$C19F]         ; not under a text box
    and  a
    ret  nz
    ld   b, 4               ; cells a frame
.next:
    push bc
    call CellStep
    pop  bc
    ret  nc                 ; no room left in the draw buffers
    dec  b
    jr   nz, .next
    ret

; Cell CELL_I. No carry: no room to draw it (it waits for the next frame).
CellStep:
    ld   a, [CELL_I]
    cp   80
    jr   c, .cell
    cp   $F0
    jr   c, .pass
    inc  a                  ; ($FC-$FF: frames to wait)
    ld   [CELL_I], a
    and  a
    ret
.pass:
    ld   a, [CENTER]        ; a pass done: the room Link left is back to its table's, the current room next
    ld   [CELL_ROOM], a
    xor  a
    ld   [CELL_I], a
    scf
    ret
.cell:
    ld   a, [CELL_ROOM]
    ld   b, a
    ld   a, [CENTER]
    cp   b
    ld   c, $00             ; the room Link left: its table's
    jr   nz, .want
    ldh  a, [$FFF6]
    cp   b
    jr   nz, .wait          ; (the game is changing rooms)
    call CellGet
    ld   c, $00
    and  a
    jr   z, .want
    inc  c                  ; CELL_TMP
.want:
    call CellAddr
    ld   a, $07
    ldh  [$FF70], a
    ld   a, [de]
    cp   c
    jr   nz, .changed
    and  a
    jr   z, .same
    ld   de, CELL_TMP       ; both its own: the same?
    ld   b, 4
.compare:
    ld   a, [de]
    inc  de
    cp   [hl]
    jr   nz, .changed
    inc  hl
    dec  b
    jr   nz, .compare
.same:
    ld   a, $01
    ldh  [$FF70], a
.done:
    ld   hl, CELL_I
    inc  [hl]
    scf
    ret
.changed:
    ld   a, $01
    ldh  [$FF70], a
    call CheckSpace
    ret  nc
    call CellAddr
    ld   a, $07
    ldh  [$FF70], a
    ld   a, c
    ld   [de], a
    and  a
    jr   z, .draw
    ld   de, CELL_TMP
    ld   b, 4
.store:
    ld   a, [de]
    inc  de
    ld   [hl+], a
    dec  b
    jr   nz, .store
.draw:
    ld   a, $01
    ldh  [$FF70], a
    call CellDraw
    jr   .done
.wait:
    and  a
    ret

; hl = CELLS + CELL_I * 4, de = CELL_DIFF + CELL_I (WRAM bank 7). Keeps bc.
CellAddr:
    ld   a, [CELL_I]
    ld   e, a
    ld   d, HIGH(CELL_DIFF)
    ld   l, a
    ld   h, $00
    add  hl, hl
    add  hl, hl
    ld   a, h
    add  a, HIGH(CELLS)
    ld   h, a
    ret

; Cell CELL_I of the current room -> CELL_TMP: its 4 attributes as the game gives them; a: non-zero when they are
; not the room table's
CellGet:
    ld   a, [CELL_I]        ; its place in wRoomObjects: $11 + (i / 10) * 16 + i %% 10
    ld   c, $FF
.div:
    inc  c
    sub  10
    jr   nc, .div
    add  a, 10 + $11
    ld   e, a
    ld   a, c
    swap a
    add  a, e
    ld   e, a
    ld   d, $D7
    call WorldZ             ; the object shown: WRAM bank 2 (the CGB overlay), indoors bank 1
    ld   a, $02
    jr   z, .bank
    dec  a
.bank:
    ldh  [$FF70], a
    ld   a, [de]
    ld   c, a
    ld   a, $01
    ldh  [$FF70], a
    ld   hl, CellTypes      ; only the objects the hooks change, or any in a room with a merged palette
    ld   b, [hl]
.type:
    inc  hl
    ld   a, [hl]
    cp   c
    jr   z, .ask
    dec  b
    jr   nz, .type
    ld   a, [%(cell_state)s]  ; the spot colours' state (patches/spotcolors.py): bit 2 a merged palette, then the room
    and  $04
    ret  z                  ; (a = 0: the table's)
    ld   a, [%(cell_state)s + 1]
    ld   b, a
    ldh  a, [$FFF6]
    cp   b
    jr   z, .ask
    xor  a
    ret
.ask:
    ld   b, $00
    sla  c
    rl   b
    sla  c
    rl   b                  ; bc: the object * 4
    push bc
    ld   a, $1A             ; the game's Farcall (CELL_SHIM comes back to this bank)
    ld   [$DE01], a
    ld   a, HIGH(CELL_SHIM)
    ld   [$DE02], a
    ld   a, LOW(CELL_SHIM)
    ld   [$DE03], a
    call $0BD7
    pop  bc
    ld   a, c
    ldh  [$FFD9], a
    ld   a, b
    ldh  [$FFDA], a
    ldh  a, [$FFE0]         ; GetBGAttributesAddressForObject: [$FFDF] the bank, [$FFE0] [$FFE1] the address
    ld   h, a
    ldh  a, [$FFE1]
    ld   l, a
    ld   de, CELL_COPY      ; (in WRAM bank 1: the chest colours' are at $DD70, bank 1)
    ld   bc, $0401
    ldh  a, [$FFDF]
    call FARCOPY
    ld   hl, CELL_COPY      ; -> CELL_TMP, WRAM bank 7
    ld   a, [hl+]
    ld   b, a
    ld   a, [hl+]
    ld   c, a
    ld   a, [hl+]
    ld   d, a
    ld   e, [hl]
    ld   a, $07
    ldh  [$FF70], a
    ld   hl, CELL_TMP
    ld   a, b
    ld   [hl+], a
    ld   a, c
    ld   [hl+], a
    ld   a, d
    ld   [hl+], a
    ld   [hl], e
    ldh  a, [$FFD9]         ; the table's: any difference?
    ld   l, a
    ldh  a, [$FFDA]
    add  a, HIGH(ATTR_CACHE)
    ld   h, a
    ld   de, CELL_TMP
    ld   bc, $0400
.compare:
    ld   a, [de]
    inc  de
    xor  [hl]
    inc  hl
    or   c
    ld   c, a
    dec  b
    jr   nz, .compare
    ld   a, $01
    ldh  [$FF70], a
    ld   a, c
    ret

CellTypes:                  ; their number, then the object types the hooks give other attributes
    db   %(cell_types)s
NoState:                    ; CELL_STATE without the spot colours
    db   $00, $00

; Redraw cell CELL_I of room CELL_ROOM where the window has it (its 2 x 2 tiles, as far as they are drawn)
CellDraw:
    ld   a, [CELL_ROOM]
    ld   hl, WINROOMS
    ld   c, $00
.find:
    cp   [hl]
    jr   z, .found
    inc  hl
    inc  c
    ld   b, a
    ld   a, c
    cp   9
    ld   a, b
    jr   nz, .find
    ret                     ; no longer in the window
.found:
    ld   b, $00
    ld   hl, BlockX
    add  hl, bc
    ld   a, [hl]
    ld   d, a
    add  a, a
    add  a, a
    add  a, d
    add  a, a
    add  a, a               ; * ROOM_W
    ld   d, a
    ld   hl, BlockY
    add  hl, bc
    ld   a, [hl]
    swap a                  ; * ROOM_H
    ld   e, a
    ld   a, [CELL_I]
    ld   c, $FF
.div:
    inc  c
    sub  10
    jr   nc, .div
    add  a, 10
    add  a, a
    add  a, d
    ld   d, a               ; d: its block column
    ld   a, c
    add  a, a
    add  a, e
    ld   e, a               ; e: its block row
    call .row
    inc  e
.row:
    ld   a, e
    ld   hl, DRAWN_T
    cp   [hl]
    ret  c
    inc  hl                 ; DRAWN_B
    ld   a, [hl]
    cp   e
    ret  c
    ld   a, e
    ld   [SEG_R], a
    xor  a
    ld   [SEG_MODE], a
    ld   a, [DRAWN_L]
    ld   b, a
    cp   d
    jr   nc, .first
    ld   b, d
.first:
    ld   a, [DRAWN_R]
    ld   c, a
    ld   a, d
    inc  a
    cp   c
    jr   c, .last
    ld   a, c
.last:
    push de
    call DrawSegmentRange
    pop  de
    ret

; EmitLive, the current room: hl = object * 4 + quarter -> de + hl = its attribute's address in WRAM bank 7: the
; room table's (ATTR_CACHE), or the cell's own (CELLS) when CellSync has been through this room
CellAttr:
    ld   de, ATTR_CACHE
    ld   a, [CELL_ROOM]
    ld   b, a
    ldh  a, [$FFF6]         ; (the live objects' room: the game's scroll changes it before CENTER)
    cp   b
    ret  nz
    ld   a, [REC_CELL]
    ld   e, a
    ld   d, HIGH(CELL_DIFF)
    ld   a, $07
    ldh  [$FF70], a
    ld   a, [de]
    ld   b, a
    ld   a, $01
    ldh  [$FF70], a
    ld   de, ATTR_CACHE
    ld   a, b
    and  a
    ret  z
    ld   a, [REC_CELL]
    ld   l, a
    ld   h, $00
    add  hl, hl
    add  hl, hl
    ld   a, [REC_Q]
    ld   e, a
    ld   d, $00
    add  hl, de
    ld   de, CELLS
    ret

; The camera starts: no cells of the room known
CellReset:
    ld   a, [CENTER]
    ld   [CELL_ROOM], a
    ld   a, $07
    ldh  [$FF70], a
    ld   hl, CELL_DIFF
    ld   b, 80
    xor  a
.clear:
    ld   [hl+], a
    dec  b
    jr   nz, .clear
    inc  a
    ldh  [$FF70], a
    ret

; a = a ROM bank, hl = an address there: a = its byte (FARCOPY to a byte on the stack). Keeps bc, de.
FarByte:
    push bc
    push de
    push af                 ; (a's place gets the byte)
    push hl
    ld   a, [FARCOPY]       ; a new game: before the camera's first start put it there (FarCopyCode's first byte)
    cp   $EA
    call nz, InstallFarCopy
    db   $F8, $03           ; ld hl, sp+3
    ld   d, h
    ld   e, l
    pop  hl
    ld   a, [de]
    ld   bc, $0101
    call FARCOPY
    pop  af
    pop  de
    pop  bc
    ret

; Animate entity c, as the game's loop does
AnimateSlot:
    ld   a, c
    ld   [$C123], a         ; wActiveEntityIndex
    ld   hl, $C280
    add  hl, bc
    ld   a, [hl]
    ldh  [$FFEA], a         ; hActiveEntityStatus
    jp   AnimateBc

; Put LOOP_ROOM's context in place. No carry: it is not a room next to the current one.
SwitchTo:
    ld   a, [CTX_CODE]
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
    ld   a, [HOME_SAVED]
    and  a
    jr   z, .load
    ld   a, [OBJ_ROOM]
    ld   hl, CTX_ROOM
    cp   [hl]
    jr   z, EntityBorders
.load:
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
    jr   .borders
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
.borders:
    ld   a, [CTX_ROOM]
    call ContextBorders
    pop  bc
    ret

; Entity c, as it runs: the sides of its room's area it is near (NearEdges) get filled if they are not, while the
; borders are its room's (ContextBorders filled those its entities were near when the pass began: not one that got
; there since, a bomb dropped there...). Not with the camera off: the room's own ($FF), a house has the number of the
; room outside too (a sword beam went out by its door, and round and round). Keeps bc.
EntityBorders:
    call PassRoom
    ret  z
    ld   a, [BORDER_OPEN]
    inc  a
    ret  nz
    ld   hl, $C3E0
    add  hl, bc
    ld   a, [BORDER_ROOM]
    cp   [hl]
    ret  nz
    push bc
    ld   d, a
    ld   e, $00
    ld   hl, $C200          ; X: 8 to 168
    add  hl, bc
    ld   a, [hl]
    cp   8 + 20
    jr   nc, .notLeft
    set  3, e
.notLeft:
    cp   168 - 20
    jr   c, .notRight
    set  0, e
.notRight:
    ld   hl, $C210          ; Y: 16 to 144
    add  hl, bc
    ld   a, [hl]
    cp   16 + 20
    jr   nc, .notAbove
    set  4, e
.notAbove:
    cp   144 - 20
    jr   c, .notBelow
    set  1, e
.notBelow:
    ld   b, e
    ld   a, e
    and  a
    call nz, MissingSides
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
    ld   hl, $C280
    add  hl, bc
    ld   a, [hl]
    and  a
    ret  nz
    ld   a, $3F             ; EntityGone (patches/lostchecks.py): did it hold a check?
    rst  8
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
    call SwordContext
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
    ld   a, [CTX_CODE]
    and  a
    call nz, RestoreContext
    ld   a, [HOME_SAVED]
    and  a
    ret  z
    xor  a
    ld   [HOME_SAVED], a    ; (page entities of the current room can change them after this)
    push bc
    ld   hl, OBJ_SAVE
    ld   de, $D711
    call CopyObjects
    ld   a, [BORDER_OPEN]   ; its borders, when an entity pass changed them (ContextBorders): FillBorders (the
    inc  a                  ; camera's frame), or $FF in a room change, as the game has them
    jr   nz, .done
    ld   a, [$C124]
    and  a
    call nz, ClearBorders
.done:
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
    ld   a, $07             ; the sword's hitbox as it was (SwordContext)
    ldh  [$FF70], a
    ld   a, [SWORD_SAVE]
    ld   [$C140], a
    ld   a, [SWORD_SAVE + 1]
    ld   [$C142], a
    ld   a, $01
    ldh  [$FF70], a
    xor  a
    ld   [CTX_ROOM], a
    ld   [CTX_CODE], a      ; (0 with CTX_ROOM 0: AddTranscientVfx notes it)
    pop  bc
    ret

; The sword's hitbox (wC140/wC142: 0 none) in the context's coordinates (CTX_DX/DY), kept in SWORD_SAVE for
; RestoreContext. Link held back on an axis (ContextShift: more than 32 pixels out of that room): out of its reach,
; none (where he is held, it would meet that room's entities from afar). bc, de kept.
SwordContext:
    ld   a, $07
    ldh  [$FF70], a
    ld   a, [$C140]
    ld   [SWORD_SAVE], a
    ld   a, [$C142]
    ld   [SWORD_SAVE + 1], a
    ld   a, $01
    ldh  [$FF70], a
    push bc
    ld   a, [SH_DX]
    call Times160
    ld   hl, CTX_DX
    cp   [hl]
    jr   nz, .none
    ld   a, [SH_DY]
    call Times128
    ld   hl, CTX_DY
    cp   [hl]
    jr   nz, .none
    ld   a, [CTX_DX]
    ld   b, a
    ld   hl, $C140
    call SwordShift
    ld   a, [CTX_DY]
    ld   b, a
    ld   hl, $C142
    call SwordShift
    pop  bc
    ret
.none:
    xor  a
    ld   [$C140], a
    ld   [$C142], a
    pop  bc
    ret

; [hl] (the sword's hitbox, wC140/wC142: 0 none) -= b, in the context's coordinates (never 0 when there is one)
SwordShift:
    ld   a, [hl]
    and  a
    ret  z
    sub  b
    jr   nz, .set
    inc  a
.set:
    ld   [hl], a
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
    ld   a, h               ; OBJ_SAVE is in WRAM bank 7
    call ObjBank
    ld   [PARAMS + 8], a
    ld   a, d
    call ObjBank
    ld   [PARAMS + 9], a
    ld   a, $02             ; copy rows
    ldh  [$FF7F], a
    ret
.rom:
    ld   a, h
    cp   HIGH(OBJ_SAVE)
    jr   z, .bank7
    ld   a, d
    cp   HIGH(OBJ_SAVE)
    jr   z, .bank7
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
.bank7:                     ; one side in WRAM bank 7 (OBJ_SAVE, packed), the other wRoomObjects (bank 1)
    ld   c, 80
.byte:
    ld   a, h
    call ObjBank1
    ldh  [$FF70], a
    ld   a, [hl+]
    ldh  [$FFD9], a
    ld   a, d
    call ObjBank1
    ldh  [$FF70], a
    ldh  a, [$FFD9]
    ld   [de], a
    inc  de
    ld   a, l               ; wRoomObjects: rows 16 apart
    and  $0F
    cp   $0B
    jr   nz, .srcRow
    ld   a, h
    cp   $D7
    jr   nz, .srcRow
    ld   a, l
    add  a, 6
    ld   l, a
.srcRow:
    ld   a, e
    and  $0F
    cp   $0B
    jr   nz, .dstRow
    ld   a, d
    cp   $D7
    jr   nz, .dstRow
    ld   a, e
    add  a, 6
    ld   e, a
.dstRow:
    dec  c
    jr   nz, .byte
    ld   a, $01
    ldh  [$FF70], a
    ret

; a = the high byte of an address -> a = its WRAM bank for helper 2 (0: the current one; 1: ObjBank1)
ObjBank:
    cp   HIGH(OBJ_SAVE)
    ld   a, $07
    ret  z
    xor  a
    ret
ObjBank1:
    cp   HIGH(OBJ_SAVE)
    ld   a, $07
    ret  z
    ld   a, $01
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

; The free camera runs the entities of the rooms next to the current one in the slots too. The "kill all enemies"
; trigger (02:6008) and effect (02:5D80) look at entity c of the current room only: e = 0, it counts; else (excluded
; from the trigger / harmless, or another room's) it does not.
KillCountSkip:
    ld   hl, $C430          ; wEntitiesOptions1Table: excluded from the trigger
    add  hl, bc
    ld   a, [hl]
    and  $02
    jr   KillSkipRoom
KillAllSkip:
    ld   hl, $C340          ; wEntitiesPhysicsFlagsTable: harmless
    add  hl, bc
    ld   a, [hl]
    and  $80
KillSkipRoom:
    ld   e, a
    ret  nz
    ld   hl, $C3E0          ; wEntitiesRoomTable
    add  hl, bc
    ldh  a, [$FFF6]
    sub  [hl]
    ld   e, a
    ret

; The key drop effect (02:5425) runs each time Link comes into a room whose enemies are dead and whose drop he has not
; taken. In the game the drop goes when he leaves; the free camera keeps it, so each return would add one. e = the
; entity to spawn ($30, or $3C in the caves as 02:5426 has it), 0: one of this room's is there already.
KeyDropOnce:
    push bc
    ld   bc, $C2FF          ; b: the slots' tables ($C200), then the pages' (c: which)
.pass:
    ld   d, $0F
.loop:
    ld   h, b
    ld   a, d
    add  a, $80
    ld   l, a
    ld   a, [hl]            ; wEntitiesStatusTable
    and  a
    jr   z, .next
    inc  h
    ld   a, d
    add  a, $A0
    ld   l, a
    ld   a, [hl]            ; wEntitiesTypeTable
    cp   $30                ; ENTITY_KEY_DROP_POINT
    jr   z, .drop
    cp   $3C                ; ENTITY_HIDING_SLIME_KEY
    jr   nz, .next
.drop:
    ld   a, d
    add  a, $E0
    ld   l, a
    ldh  a, [$FFF6]
    cp   [hl]               ; wEntitiesRoomTable: this room's
    jr   nz, .next
    dec  h
    ld   a, d
    add  a, $B0
    ld   l, a
    bit  7, [hl]            ; (a pot's, a bush's or an enemy's check: patches/pots.py)
    jr   nz, .next
    ld   e, $00
    jr   .done
.next:
    dec  d
    bit  7, d
    jr   z, .loop
    ld   a, PAGE_BANK
    ldh  [$FF70], a
    inc  c
    ld   a, c
    cp   PAGE_N
    jr   z, .none
    call PageHigh
    ld   b, h
    jr   .pass
.none:
    ld   e, $30
    ldh  a, [$FFF7]
    cp   $FF                ; the colour dungeon
    jr   z, .done
    cp   $0A                ; MAP_CAVE_B
    jr   c, .done
    ld   e, $3C
.done:
    ld   a, $01
    ldh  [$FF70], a
    pop  bc
    ret

; Link at a room's line (02:6D7C): l = 1: the room change goes on. Towards a room in the view (OPENB, by the side the game
; goes to: hMultiPurpose0, its e) it is quick, so what makes the game hold Link at the line does not: being in the air
; (the game's rule, but in side view), and a shaking screen (a dash that hit something: held there, he lost the dash's
; speed for good and ran on the spot). The shake ends at the line.
AirRoomChange:
    ld   a, [ACTIVE]
    and  a
    jr   z, .closed
    ldh  a, [$FFD7]
    and  $03
    ld   c, a
    ld   b, $00
    ld   hl, .sides
    add  hl, bc
    ld   c, [hl]
    ld   b, HIGH(OPENB)
    ld   a, [bc]
    and  a
    jr   z, .closed
    ld   a, [$C157]         ; wScreenShakeCountdown (14:5502)
    and  a
    jr   z, .go
    xor  a
    ld   [$C157], a
    ld   [$C155], a         ; wScreenShakeHorizontal
.go:
    ld   l, $01
    ret
.closed:
    ldh  a, [$FFF9]         ; hIsSideScrolling: the game's
    and  a
    jr   nz, .go
    ld   a, [$C146]         ; wIsLinkInTheAir
    and  a
    jr   z, .go
    ld   l, $00
    ret
.sides:
    db   LOW(OPENB + 5), LOW(OPENB + 3), LOW(OPENB + 1), LOW(OPENB + 7)   ; right, left, up, down

; Transient effect c drew its sprites from b to wOAMNextAvailableSlot, in the room of the entity that made it
; (VFX_CODE + c, non-zero): note that in ROOMCODE, like an entity of that room (MoveForeignSprites). b = 0 after.
VfxEnd:
    ld   a, [CTX_CODE]
    push af
    ld   d, b
    ld   b, $00
    ld   hl, VFX_CODE
    add  hl, bc
    ld   a, [hl]
    ld   [CTX_CODE], a
    ld   a, d
    ld   [OAM_START], a
    push bc
    call MoveForeignSprites
    pop  bc
    pop  af
    ld   [CTX_CODE], a
    ret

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
    call HeldFollow         ; what Link carries goes with him: the new room's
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
    jp   z, .liveNext
    cp   $07                ; (what he carries: HeldFollow)
    jp   z, .liveNext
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
    jp   nz, .liveNext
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
    jp   .liveNext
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
    jp   .liveNext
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
    jp   nz, .live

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
    cp   PAGE_N * 16
    jr   nz, .shadows
    jp   RestoreRecords


; a = the status of the entity de (its place in the first row, X): z: what Link just picked up shows over his head (bank $3E
; MysteryReveal). Keeps bc, de
Shows:
    and  a
    jr   z, .no
    ld   hl, $1A0           ; its type: ENTITY_KEY_DROP_POINT
    add  hl, de
    ld   a, [hl]
    cp   $30
    ret  nz
    ld   hl, $C0            ; wEntitiesPrivateState2
    add  hl, de
    ld   a, [hl]
    cp   $80
    ret
.no:
    inc  a
    ret

; What Link carries (status 7: lifted; Shows: what he just picked up), in the slots or the pages, at a quick room change:
; it is the new room's, and over his head where he is now (the game puts it there each frame after drawing it, from where he was then: it would
; trail by the room change's steps). Its sprite sheets stay its old room's (SHEET_ROOM, as Migrate), and it is on no
; room's list of killed entities.
HeldFollow:
    ld   de, $C200          ; (Shows goes by de: the entity's X)
    ld   c, 16
    call .table
    ld   a, PAGE_BANK
    ldh  [$FF70], a
    xor  a
.page:
    push af
    call PageHigh
    ld   d, h
    ld   e, $00
    ld   c, 16
    call .table
    pop  af
    inc  a
    cp   PAGE_N
    jr   nz, .page
    ld   a, $01
    ldh  [$FF70], a
    ret
.table:                     ; de = the entity tables' first row (X), c entities
    ld   hl, $80            ; status
    add  hl, de
    ld   a, [hl]
    cp   $07
    call nz, Shows
    call z, .held
    inc  de
    dec  c
    jr   nz, .table
    ret
.held:
    ld   hl, $1E0           ; its room
    add  hl, de
    ldh  a, [$FFF6]
    cp   [hl]
    jr   z, .place
    ld   b, [hl]
    ld   [hl], a
    ld   hl, SHEET_ROOM - $C200
    add  hl, de
    ld   a, [hl]
    and  a
    jr   nz, .sheets
    ld   a, b
    sub  SHEET_BASE
    ld   [hl], a
.sheets:
    add  a, SHEET_BASE      ; its number stays its own, bit 7 away from its room (as Migrate)
    ld   b, a
    ldh  a, [$FFF6]
    cp   b
    ld   b, $80
    jr   nz, .number
    ld   b, $00
    ld   [hl], b
.number:
    ld   hl, $260           ; wEntitiesLoadOrderTable
    add  hl, de
    ld   a, [hl]
    ld   [hl], $FF
    res  7, a
    cp   $08
    jr   nc, .place
    or   b
    ld   [hl], a
.place:
    ldh  a, [$FF98]
    ld   [de], a
    ld   hl, $20            ; X's and Y's signs
    add  hl, de
    ld   [hl], $00
    ld   hl, $30
    add  hl, de
    ld   [hl], $00
    ldh  a, [$FFF9]         ; side view: 14 over him by Y, else by Z
    and  a
    ld   a, 256 - 14
    jr   nz, .side
    ld   hl, $110           ; Z (off a ledge he is high up at once)
    add  hl, de
    ldh  a, [$FFA2]
    add  a, 14
    ld   [hl], a
    xor  a
.side:
    ld   hl, $FF99
    add  a, [hl]
    ld   hl, $C13B          ; (2 lower in shallow water...)
    add  a, [hl]
    ld   hl, $10
    add  hl, de
    ld   [hl], a
    ret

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
    ld   a, [HELPERS]
    and  a
    jr   z, .plain
    ld   a, l               ; (its command 2: 8 rows of 10, packed -> 16 apart)
    ld   [PARAMS], a
    ld   a, h
    ld   [PARAMS + 1], a
    ld   a, e
    ld   [PARAMS + 2], a
    ld   a, d
    ld   [PARAMS + 3], a
    ld   a, 10
    ld   [PARAMS + 4], a
    ld   [PARAMS + 6], a
    ld   a, 8
    ld   [PARAMS + 5], a
    ld   a, 16
    ld   [PARAMS + 7], a
    ld   a, REC_BANK
    ld   [PARAMS + 8], a
    ld   a, b
    ld   [PARAMS + 9], a
    ld   a, $02
    ldh  [$FF7F], a
    ret
.plain:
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
    ld   a, [REC_INDEX]     ; its shutters' event (carry: they shut or opened already: kept)
    ld   c, a
    ld   a, $0F             ; DoorSave
    call MarkCall
    jr   c, .changed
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
    call WorldZ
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
    ld   a, [REC_INDEX]
    ld   c, a
    ld   a, $12             ; DoorBack: its shutters as he left them (the game starts their event over)
    call MarkCall
    call WorldZ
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

; For CUT_SRC: the map of the room whose entities run: de, its bank in CUT_BANK ($CC52). And bc bytes from CUT_FROM there to de
CutMap:
    ldh  a, [$FFF6]
    call RoomMap
    ld   [$CC52], a
    ret
CutCopy:
    ld   hl, $CC50
    ld   a, [hl+]
    ld   h, [hl]
    ld   l, a
    ld   a, [$CC52]
    jp   FARCOPY

; a = a room -> a = the ROM bank of its map (tiles, attributes, objects), de = its address. The map of its other
; layout once its status says so (wOverworldRoomStatus, WRAM bank 1: a bombed cave entrance, Eagle's Tower open...;
; VarList from the build). Changes bc, hl.
RoomMap:
    ld   c, a
    ld   b, $00
    call WorldZ
    jr   z, .overworld
    ld   l, c           ; indoors: its slot (16 a bank)
    call IndoorSlotOf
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
    call RoomAddr
    ld   a, c
    swap a
    and  $0F
    add  a, INDOOR_BANK
    ret
.overworld:
    ld   hl, VarList        ; the room's other layout: (room, 5 bytes)..., $FF
.var:
    ld   a, [hl+]
    cp   $FF
    jr   z, .normal
    cp   c
    jr   z, .varFound
    ld   a, l
    add  a, 5
    ld   l, a
    jr   nc, .var
    inc  h
    jr   .var
.varFound:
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
    ld   a, c               ; room n is map n: bank MAPS_BANK + n / ROOMS_PER_BANK, RoomAddr(n %% ROOMS_PER_BANK)
    ld   d, $%(maps_bank)02X - 1
.bank:
    inc  d
    sub  %(rooms_per_bank)d
    jr   nc, .bank
    add  a, %(rooms_per_bank)d
    push de
    call RoomAddr
    pop  af                 ; a = the bank
    ret

; a = n -> de = $4000 + n * ROOM_DATA (where room n of a bank starts); keeps bc
RoomAddr:
    ld   hl, $4000
    ld   de, %(room_data)d
    inc  a
.next:
    dec  a
    jr   z, .done
    add  hl, de
    jr   .next
.done:
    ld   d, h
    ld   e, l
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
    ld   a, b
    call ToV                ; (a dungeon's rooms: by the layout)
    ld   [SH_ROOM], a
    ld   e, c
    ld   d, $00
    ld   hl, BlockX
    add  hl, de
    and  $0F
    add  a, [hl]
    dec  a                  ; its column
    cp   16
    jr   nc, .out
    ld   hl, BlockY
    add  hl, de
    ld   a, [SH_ROOM]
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
    ld   hl, SH_ROOM
    add  a, [hl]
    call ToR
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
    call WorldZ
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
; (addFreeCameraSprites). With the emulator's help, never (it draws them from their sheets: helper 6). Keeps bc, de,
; hl.
SpritesMissing:
    push hl
    push de
    push bc
    ld   c, a               ; the room
    ld   a, [HELPERS]
    and  a
    jr   nz, .have
    ld   a, [SPR_TYPE]
    cp   $09                ; Link's things (bombs, arrows...): sprites that are always there
    jr   nc, .type
.have:
    and  a
    jr   .done
.type:
    ld   e, a
    ld   d, $00
    call WorldZ
    jr   nz, .indoor
    ld   l, e
    ld   h, HIGH(TYPE_SLOTS)
    ld   a, TABLES_BANK
    call FarByte
    ld   b, a               ; its slots
.slots:
    ld   l, c
    ld   h, $00
    add  hl, hl
    add  hl, hl
    ld   de, SPRITE_NEED
    add  hl, de
    jr   .check
.indoor:
    ld   l, e
    ld   h, HIGH(INDOOR_TYPE_SLOTS)
    ld   a, TABLES_BANK
    call FarByte
    ld   b, a
    ld   e, c
    ld   l, c               ; its room's sheets: by slot
    ld   a, [WORLD]
    call IndoorSlotOf
    cp   $FF
    jr   z, .missing        ; not a room of the camera's
    ld   l, a
    ld   h, $00
    add  hl, hl
    add  hl, hl
    ld   de, SLOT_SPRITES
    add  hl, de
.check:
    ld   de, $C193
.slot:
    srl  b
    jr   nc, .next          ; a slot it does not use
    call SpriteByte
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

; a = the byte at hl in SPRITES_BANK. Keeps bc, de, hl.
SpriteByte:
    push hl
    ld   a, SPRITES_BANK
    call FarByte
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
    ld   [LINK_DX], a
    ld   a, [CAM_Y]
    ld   [$C156], a         ; wScreenShakeVertical
    ld   b, a
    ld   a, [$C13B]
    sub  b
    ld   [$C13B], a
    ld   [LINK_DY], a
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
    ld   a, $1B             ; CameraRomSprites
    jp   ActorCall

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

"""


# Bank 2 CheckPositionForMapTransition: where Link's position starts a room change. The game's edges are 4 pixels
# either side of the line between two rooms (Y 8 / 136, X 0 / 160: his sword and the tiles he stands on change room
# there). Towards a room of the block a room change keeps Link where he is (see QuickRoomChange), so it happens just
# past that line instead: down at Y 138, up under 6, right at X 166, left under 2 (X does not go under 0). The two
# edges of an axis must be 132 (Y) / 164 (X) apart: the room change's last step moves Link 4 pixels back before the
# next check (QuickStepBack moves him forward again after it), and a dash moves him 2 a frame.
# Bank 2 is free from $7CA1: $7D00 quick lift stub (patches/controls.py, 40 bytes), $7E00 egg path, $7F00 lost woods
BOUNDS_ADDR = 0x7D28  # bank 2, free (after the quick lift stub)
QUICK_FLAG_ADDR = 0x0D82  # bank 0: the last 9 of the 11 bytes TsBase frees ($0D80)
HELD_ADDR = 0x7F48    # bank $14, free to $7F7F (HeldThrow)
HOOK_ADDR = 0x7D90    # bank 2, free (after BOUNDS_CODE), to the egg path's $7E00
BOUNDS_CODE = """
BoundsEdges:                ; (BOUNDS_ADDR, also LedgeRoomChange's) b bottom, c right, h top, l left edges
    ld   bc, $849C          ; b bottom edge, c right edge (the game's)
    ld   hl, $0C04          ; h top edge, l left edge
    ld   a, [$DD46]         ; free camera on (ACTIVE: also 2 in the frame a quick room change ends)?
    and  a
    jr   z, .check
    ld   a, [$DD24 + 1]     ; OPENB: the room above fits in the view? (the room lines themselves)
    and  a
    jr   z, .noAbove
    ld   h, 8
.noAbove:
    ld   a, [$DD24 + 3]     ; the room to the left?
    and  a
    jr   z, .noLeft
    ld   l, 0
.noLeft:
    ld   a, [$DD24 + 5]     ; the room to the right?
    and  a
    jr   z, .noRight
    ld   c, 160
.noRight:
    ld   a, [$DD24 + 7]     ; the room below?
    and  a
    jr   z, .check
    ld   a, [$DE15]         ; LEDGE: just jumped off a ledge (the game's edge)?
    and  a
    jr   nz, .check
    ld   b, 136
.check:
    ret

FreeCameraBounds:           ; (hl: CheckPositionForMapTransition and BackgroundCollisionHandler set it first)
    ; z, or nz and e = the direction; bc and hl are kept, as the game's
    push bc
    push hl
    ld   a, [$DD46]         ; the frame a quick room change ends: the game's last step took Link back over the
    cp   $02                ; line (QuickStepBack puts him where he was after it): no room change back
    jr   z, .none
    call BoundsEdges
    ld   e, $02             ; up
    ldh  a, [$FF99]
    cp   $E0                ; (under 0: the step back of a room change down, QuickStepBack, can take him there)
    jr   nc, .change
    cp   h
    jr   c, .change
    inc  e                  ; down
    cp   b
    jr   nc, .change
    ld   e, $01             ; left
    ldh  a, [$FF98]
    cp   $E0                ; (under 0)
    jr   nc, .change
    cp   l
    jr   c, .change
    dec  e                  ; right
    cp   c
    jr   nc, .change
.none:
    xor  a                  ; z: no room change
    jr   .done
.change:
    or   $01                ; nz, e = direction
.done:
    pop  hl
    pop  bc
    ret
"""
HOOK_CODE = """
LoadRoomEntitiesHook:
    ; RoomTransitionPrepareHandler (02:7ABD): no LoadRoomEntities when the new room's entities exist already
    ; (live or shadows of the free camera: LOADED, by its index in the window around CENTER, WINROOMS)
    ld   a, [$DD46]         ; free camera on?
    and  a
    jr   z, .load
    ld   hl, $DDC0          ; WINROOMS
    ld   c, $00
.find:
    ldh  a, [$FFF6]
    cp   [hl]
    jr   nz, .next
    push hl
    ld   a, c
    ld   hl, $DD56          ; LOADED
    cp   $08
    jr   c, .low
    inc  hl
    sub  $08
.low:
    inc  a
    ld   b, a
    ld   a, $80
.shift:
    rlca
    dec  b
    jr   nz, .shift
    and  [hl]
    pop  hl
    ret  nz
.next:
    inc  hl
    inc  c
    ld   a, c
    cp   9
    jr   nz, .find
.load:
    jp   $37FE

LedgeRoomChange:
    ; 02:6DFA: a room change down that starts with Link at Y $88 or more is one off a ledge (he lands in the air in
    ; the new room): 4 past the bottom edge, the game's ($84) or the free camera's (BOUNDS_CODE)
    ; (carry: no; bc and hl are kept, as the game's)
    push bc
    push hl
    call $7D28              ; BoundsEdges (BOUNDS_ADDR): b = the bottom edge
    ld   a, b
    add  a, 4
    ld   b, a
    ldh  a, [$FF99]
    cp   b
    pop  hl
    pop  bc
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
    ld   a, [$C124]         ; wRoomTransitionState (none: ApplyRoomTransition does nothing, the loop ends)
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


SPRITES_BANK = banks.CAMERA_SPRITES
SPRITE_NEED = 0x4000   # SPRITES_BANK, 4 a room
SLOT_SPRITES = 0x4400  # SPRITES_BANK, 4 an indoor slot
TYPE_SLOTS = 0x4300  # TABLES_BANK, after INDOOR_TYPE_SLOTS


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
    bank = rom.banks[SPRITES_BANK]
    type_slots = bytearray(256)
    placed = set()
    data = b"".join(spriteNeeds(rom, room, type_slots, placed) for room in range(256))
    unplacedTypes(type_slots, placed)
    assert SPRITE_NEED + len(data) == SLOT_SPRITES and not any(bank[SPRITE_NEED - 0x4000:SLOT_SPRITES - 0x4000])
    bank[SPRITE_NEED - 0x4000:SPRITE_NEED - 0x4000 + len(data)] = data
    tables = rom.banks[TABLES_BANK]
    assert not any(tables[TYPE_SLOTS - 0x4000:TYPE_SLOTS - 0x4000 + 256]), "TABLES_BANK in use at $%04X" % TYPE_SLOTS
    tables[TYPE_SLOTS - 0x4000:TYPE_SLOTS - 0x4000 + 256] = type_slots


# Entity types that are enemies (EnemyIntoVillage): the enemizer's, and the overworld's others
HOSTILE_EXTRA = (0x10, 0x11, 0x7A, 0x93, 0xB0, 0xBF, 0xC5, 0xCB)  # Ghinis, Crow, Mad Bomber, Pincer, Zombie, Urchin, Zora


def hostileTypes():
    from patches.enemizer import ENEMIES
    return typeBits(set(ENEMIES) | set(HOSTILE_EXTRA))


# What is shot or thrown (IsShot): Link's arrow, boomerang, fire, thrown pot or rock, sword beam; octorok's rock, moblin's
# arrow, wizrobe's shot, boulders, laser, pairodd's shot, and the ball of zoras, goponga flowers and fireball shooters
SHOTS = (0x00, 0x01, 0x04, 0x05, 0xDF, 0x0A, 0x0C, 0x22, 0x45, 0x2B, 0x58, 0x7D)


# What lies on the ground until Link takes it (a pot's, bush's or enemy's check: $30), and what never leaves the first page
# while its room is near: Link's things and shots, Bow-Wow, Marin, the ghost and the rooster who follow him
ITEM_TYPES = (0x2D, 0x2E, 0x30, 0x37, 0x38, 0x3B, 0x3D)
STAY_TYPES = SHOTS + tuple(range(9)) + (0x6D, 0xC1, 0xD4, 0xD5)
# Who neither looks for another entity's slot nor is looked for: fairies, cuccos, dogs, kids (not the two who play ball), a bunny
ALONE_TYPES = (0x2F, 0x6C, 0x6F, 0x70, 0x73, 0xD3)


def typeBits(types):
    bits = bytearray(32)
    for t in types:
        bits[t >> 3] |= 1 << (t & 7)
    return ", ".join("$%02X" % b for b in bits)


def flyOverEdges(rom):
    """What flies and deletes itself past the edges of the game's screen (X $A8, Y - Z $80 to $90: zora balls went out
    8 pixels before their room's bottom line, and as soon as they came over one from below): only once it is out of the
    camera's view (bank $3E ShotInView, l = 0)"""
    for bank, addr, old, clear, on in (
            (0x06, 0x5E54, "F0ECFE88D2DB65F0EEFEA8D2DB65C9", 0x65DB, False),  # zora ball, crow, boo buddy (and the owl)
            (0x15, 0x4430, "F0EEFEA8D2317CF0ECFE84D2317CC9", 0x7C31, False),  # boulders
            (0x15, 0x4EDF, "F0EEFEA8D2317CF0ECFE84D2317CC9", 0x7C31, False),  # stalfos' bone
            (0x15, 0x77FE, "F0EEFEA8D2317CF0ECFE80D2317C", 0x7C31, True),     # monkey's coconut
            (0x05, 0x4754, "F0EEFEA9D24B7BF0ECFE91D24B7B", 0x7B4B, True)):    # angry cuccos
        code = "ld a, $3E\nrst 8\nld a, l\nand a\n" + ("jp z, $%04X" % clear if on else "ret nz\njp $%04X" % clear)
        rom.patch(bank, addr - 0x4000, old, ASM(code), fill_nop=True)


def expandRom(rom):
    """Grow the ROM from 1 MB to 4 MB (192 more banks: the most a bank number of one byte can name; the cartridge is
    MBC5)."""
    if len(rom.banks) == 0x40:
        rom.banks += [bytearray(0x4000) for _ in range(0xC0)]
        rom.banks[0][0x148] = 0x07


MARK_BANK = banks.CAMERA_MARKS
ACTOR_BANK = banks.CAMERA_ACTORS  # ACTOR_SRC at $4000
MARK_INDEX = 0x4000  # MARK_BANK: per WORLD ($200 each, 16) a pointer per room (by its number's low byte) to its marks, 0: none
MARK_CODE = 0x6000   # MARK_BANK: MarkSetup, MarkPart (+3)
MARK_LISTS = 0x6500  # MARK_BANK: a room's marks: their number, then each: its cell, a spot's index (patches/pots.py)
                     # or a chest's room status address, its nibble (MARK_GRID)

CUTS_BANK = banks.CAMERA_CUTS
IMAGES_BANK = banks.CAMERA_IMAGES
IMAGE_SIZE = 0x1E0  # REC_SIZE


def roomImage(objects, shown, attrs):
    """A room's map as RecordRoom would keep it: its objects, the ones shown, the attributes of each one's 4 tiles"""
    cells = bytearray()
    for n in range(80):
        at = n // 10 * 2 * ROOM_W + n % 10 * 2
        cells += bytes([attrs[at], attrs[at + 1], attrs[at + ROOM_W], attrs[at + ROOM_W + 1]])
    image = bytes(objects) + bytes(shown) + bytes(cells)
    assert len(image) == IMAGE_SIZE
    return image


# What a shot or a bomb takes away in a room next to Link's (a bush cut, burnt or blown up, a frozen block...): the game does
# it to that room's objects, which are only there while its entities run (EnsureObjects). A record of the room (as RecordRoom
# keeps of one Link left) holds it from then on: all that reads the rooms around looks there first, and it is the room Link
# finds when he walks in. The records start as the room's image (roomImage).
CUT_SRC = r"""
CUT_BUF   := $CC00          ; 80 bytes, and the next ones: only used within a call (the game uses none of $C5E0-$CE7F)
CUT_FROM  := $CC50          ; 2 bytes (CutCopy: from CUT_FROM in CUT_BANK)
CUT_BANK  := $CC52
CUT_SIZE  := $CC53          ; the draw commands' sizes before
CUT_ASIZE := $CC54
CUT_NEW   := $CC55          ; the object shown there now ($FF: the same as the logic one)
CUT_REC   := $CC56
CUT_CELL  := $CC57
CUT_HOME  := $CC58
CUT_COUNT := $CD80          ; pictures that wait for CutDraw (the game wipes it as it loads a room: it draws that anyway)
CUT_LIST  := $CD81          ; up to 6: the draw commands of the tiles (10 bytes), of the attributes (10)
CTX_CODE  := $DD6E
REC0      := $D000          ; (as CODE's)
REC_SIZE  := $01E0
REC_SHOWN := $50
REC_ATTRS := $A0
REC_BANK  := $06
REC_ROOM  := $DC80
REC_USED  := $DC88
REC_DOOR  := $DC90
REC_NEXT  := $DDC9
DRAWN_L   := $DD42
DRAWN_R   := $DD43
DRAWN_T   := $DD44
DRAWN_B   := $DD45
ROOM_X0   := $DD47
ROOM_Y0   := $DD48

    jp   CutAway                ; $4000 (PotLift, patches/bank3e.asm/pots.asm)
    jp   CutDraw                ; $4003 (each frame there is a picture: patches/bank3e.asm/multiworld.asm)

; RevealObjectUnderObject (14:5526) for the object at wC11A of the room whose entities run (CTX_CODE not 0)
CutAway:
    push bc
    ldh  a, [$FFD7]
    ld   b, a
    ldh  a, [$FFD8]
    ld   c, a
    push bc
    ldh  a, [$FFD9]
    ld   b, a
    push bc
    ldh  a, [$FFCD]             ; hIntersectedObjectTop, Left
    ld   b, a
    ldh  a, [$FFCE]
    ld   c, a
    push bc
    call Place
    ld   a, [$D600]             ; wDrawCommandsSize
    ld   [CUT_SIZE], a
    ld   a, [$DC90]             ; wDrawCommandsVRAM1Size
    ld   [CUT_ASIZE], a
    ; the game writes the object shown over the current room's (WRAM bank 2): that one is put back
    call ObjectAt
    ld   a, $02
    ldh  [$FF70], a
    ld   b, [hl]
    ld   [hl], $FF
    ld   a, $01
    ldh  [$FF70], a
    ld   a, b
    ld   [CUT_HOME], a
    ld   a, $14
    ld   [$DE01], a
    ld   a, $55
    ld   [$DE02], a
    ld   a, $26
    ld   [$DE03], a
    ld   a, %(bank)s
    ld   [$DE04], a
    ld   a, [$C11A]
    ld   e, a
    ld   d, $00
    call $0BD7                  ; Farcall
    call ObjectAt
    ld   a, [CUT_HOME]
    ld   b, a
    ld   a, $02
    ldh  [$FF70], a
    ld   c, [hl]
    ld   [hl], b
    ld   a, $01
    ldh  [$FF70], a
    ld   a, c
    ld   [CUT_NEW], a
    call Keep
    call Picture
    pop  bc
    ld   a, b
    ldh  [$FFCD], a
    ld   a, c
    ldh  [$FFCE], a
    pop  bc
    ld   a, b
    ldh  [$FFD9], a
    pop  bc
    ld   a, b
    ldh  [$FFD7], a
    ld   a, c
    ldh  [$FFD8], a
    pop  bc
    ret

; The object's place (hIntersectedObjectTop, Left) from the current room's origin: the game takes its BG address from there
Place:
    ld   a, [CTX_CODE]          ; 1 + (dx + 1) * 4 + dy + 1
    dec  a
    ld   c, a
    bit  0, c
    jr   nz, .column            ; the same row of rooms
    ldh  a, [$FFCD]
    add  a, $80                 ; 128 up or down
    ldh  [$FFCD], a
.column:
    ld   a, c
    and  $0C
    cp   $04
    ret  z
    ld   b, $60                 ; 160 to the left
    and  a
    jr   z, .add
    ld   b, $A0                 ; to the right
.add:
    ldh  a, [$FFCE]
    add  a, b
    ldh  [$FFCE], a
    ret

; hl = the object (wRoomObjects + wC11A)
ObjectAt:
    ld   a, [$C11A]
    ld   hl, $D711
    add  a, l
    ld   l, a
    ret  nc
    inc  h
    ret

; What the object is now -> the room's record
Keep:
    call FindRec
    call nc, NewRec
    ld   [CUT_REC], a
    ld   a, [$C11A]             ; its cell: Y * 10 + X
    ld   b, a
    swap a
    and  $0F
    ld   c, a
    add  a, a
    add  a, a
    add  a, c
    add  a, a
    ld   c, a
    ld   a, b
    and  $0F
    add  a, c
    ld   [CUT_CELL], a
    call ObjectAt
    ld   b, [hl]
    ld   a, [CUT_NEW]
    cp   $FF
    jr   nz, .shown
    ld   a, b
.shown:
    ld   c, a
    ld   a, [CUT_REC]
    call RecAddr
    ld   a, [CUT_CELL]
    ld   l, a
    ld   h, $00
    add  hl, de
    ld   a, REC_BANK
    ldh  [$FF70], a
    ld   [hl], b
    ld   de, REC_SHOWN
    add  hl, de
    ld   [hl], c
    ld   a, $01
    ldh  [$FF70], a
    ; its attributes, from the draw commands: address, $81, the upper and the lower tile, for each column
    ld   a, [CUT_ASIZE]
    ld   e, a
    ld   a, [$DC90]
    sub  e
    cp   $0A
    ret  nz
    ld   a, [CUT_REC]
    push de
    call RecAddr
    ld   hl, REC_ATTRS
    add  hl, de
    ld   a, [CUT_CELL]
    ld   e, a
    ld   d, $00
    add  hl, de
    add  hl, de
    add  hl, de
    add  hl, de
    pop  de
    push hl
    ld   d, $00
    ld   hl, $DC91 + 3
    add  hl, de
    ld   a, [hl+]
    ld   b, a
    ld   a, [hl+]
    ld   c, a
    inc  hl
    inc  hl
    inc  hl
    ld   a, [hl+]
    ld   d, a
    ld   e, [hl]
    pop  hl
    ld   a, REC_BANK
    ldh  [$FF70], a
    ld   [hl], b                ; upper left, upper right, lower left, lower right
    inc  hl
    ld   [hl], d
    inc  hl
    ld   [hl], c
    inc  hl
    ld   [hl], e
    ld   a, $01
    ldh  [$FF70], a
    ret

; -> carry, a = the record of the room whose entities run
FindRec:
    ldh  a, [$FFF6]
    ld   c, a
    ld   b, $00
    ld   a, $07
    ldh  [$FF70], a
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
    jr   z, .found
.next:
    inc  l
    inc  b
    ld   a, b
    cp   8
    jr   nz, .loop
    ld   a, $01
    ldh  [$FF70], a
    and  a
    ret
.found:
    ld   a, $01
    ldh  [$FF70], a
    ld   a, b
    scf
    ret

; a = a record -> de = its address
RecAddr:
    ld   de, REC0
.loop:
    and  a
    ret  z
    push af
    ld   a, e
    add  a, LOW(REC_SIZE)
    ld   e, a
    ld   a, d
    adc  a, HIGH(REC_SIZE)
    ld   d, a
    pop  af
    dec  a
    jr   .loop

; A new record of the room whose entities run, as its map -> a = the record
NewRec:
    ld   a, $07
    ldh  [$FF70], a
    ld   hl, REC_USED
    ld   c, $00
.free:
    ld   a, [hl+]
    and  a
    jr   z, .found
    inc  c
    ld   a, c
    cp   8
    jr   nz, .free
    ld   a, $01
    ldh  [$FF70], a
    ld   a, [REC_NEXT]          ; none: the next one in turn
    inc  a
    and  $07
    ld   [REC_NEXT], a
    ld   c, a
.found:
    ld   b, $00
    ld   hl, REC_USED
    add  hl, bc
    ld   a, $07
    ldh  [$FF70], a
    ld   [hl], b                ; in use once complete
    ld   a, $01
    ldh  [$FF70], a
    ld   a, c
    ld   [CUT_REC], a
    ld   a, %(map_lo)s          ; CutMap: de = the room's map (for its status), in CUT_BANK
    call Camera
    ld   hl, $4000              ; its image: the same number in the images' bank
.number:
    ld   a, d
    cp   $40
    jr   nz, .more
    ld   a, e
    and  a
    jr   z, .image
.more:
    ld   a, e
    sub  LOW(%(room_data)d)
    ld   e, a
    ld   a, d
    sbc  HIGH(%(room_data)d)
    ld   d, a
    ld   bc, REC_SIZE
    add  hl, bc
    jr   .number
.image:
    ld   a, l
    ld   [CUT_FROM], a
    ld   a, h
    ld   [CUT_FROM + 1], a
    ld   a, [CUT_BANK]
    add  a, %(images)d
    ld   [CUT_BANK], a
    ld   a, [CUT_REC]
    call RecAddr
    ld   b, 6
.part:
    push bc
    push de
    xor  a
    ldh  [$FFD7], a
    ldh  [$FFD8], a
    ld   de, CUT_BUF
    ld   bc, $5001              ; 80 bytes, a row
    ld   a, %(copy_lo)s         ; CutCopy
    call CameraCopy
    pop  de
    ld   hl, CUT_BUF
    ld   b, 80
    ld   a, REC_BANK
    ldh  [$FF70], a
.byte:
    ld   a, [hl+]
    ld   [de], a
    inc  de
    dec  b
    jr   nz, .byte
    ld   a, $01
    ldh  [$FF70], a
    ld   hl, CUT_FROM
    ld   a, [hl]
    add  a, 80
    ld   [hl+], a
    jr   nc, .next
    inc  [hl]
.next:
    pop  bc
    dec  b
    jr   nz, .part
    ldh  a, [$FFF6]
    ld   b, a
    ld   a, [CUT_REC]
    ld   e, a
    ld   d, $00
    ld   a, $07
    ldh  [$FF70], a
    ld   hl, REC_ROOM
    add  hl, de
    ld   [hl], b
    ld   hl, REC_DOOR           ; (its shutters: as the game loads them)
    add  hl, de
    ld   [hl], d
    ld   hl, REC_USED
    add  hl, de
    ld   [hl], $01
    ld   a, $01
    ldh  [$FF70], a
    ld   a, e
    ret

; A routine of the camera's bank: CutMap, CutCopy
Camera:
    ld   [$DE03], a
    ld   a, %(map_hi)s
    jr   CameraGo
CameraCopy:
    ld   [$DE03], a
    ld   a, %(copy_hi)s
CameraGo:
    ld   [$DE02], a
    ld   a, %(camera)s
    ld   [$DE01], a
    ld   a, %(bank)s
    ld   [$DE04], a
    jp   $0BD7                  ; Farcall

; The draw commands the game made for it (their addresses are right: Place): kept for CutDraw, the camera drops what the
; entities of the rooms around draw (ForeignAnimate). Not out of the part of the map that is drawn: it comes in from the record
Picture:
    ld   a, [CUT_COUNT]
    cp   6
    ret  nc
    ld   a, [CUT_SIZE]
    add  a, $0A
    ld   hl, $D600
    cp   [hl]
    ret  nz
    ld   a, [CUT_ASIZE]
    add  a, $0A
    ld   hl, $DC90
    cp   [hl]
    ret  nz
    call Drawn
    ret  nc
    ld   a, [CUT_COUNT]
    call ListAt
    ld   d, h
    ld   e, l
    ld   hl, CUT_COUNT
    inc  [hl]
    ld   a, [CUT_SIZE]
    ld   hl, $D601
    call .ten
    ld   a, [CUT_ASIZE]
    ld   hl, $DC91
.ten:
    add  a, l
    ld   l, a
    jr   nc, Ten
    inc  h
Ten:
    ld   b, 10
.byte:
    ld   a, [hl+]
    ld   [de], a
    inc  de
    dec  b
    jr   nz, .byte
    ret

; a = a number -> hl = its place in CUT_LIST
ListAt:
    add  a, a
    add  a, a
    ld   l, a
    add  a, a
    add  a, a
    add  a, l
    add  a, LOW(CUT_LIST)
    ld   l, a
    ld   h, HIGH(CUT_LIST)
    ret

; Carry: the object is in the part of the map that is drawn (a tile of it at least)
Drawn:
    ld   a, [CTX_CODE]
    dec  a
    ld   c, a
    and  $0C
    ld   b, 256 - 20
    jr   z, .column
    ld   b, $00
    cp   $04
    jr   z, .column
    ld   b, 20
.column:
    ld   a, [$C11A]
    and  $0F
    add  a, a
    add  a, b
    ld   hl, ROOM_X0
    add  a, [hl]
    ld   hl, DRAWN_L
    call .between
    ret  nc
    ld   a, c
    and  $03
    ld   b, 256 - 16
    jr   z, .row
    ld   b, $00
    dec  a
    jr   z, .row
    ld   b, 16
.row:
    ld   a, [$C11A]
    swap a
    and  $0F
    add  a, a
    add  a, b
    ld   hl, ROOM_Y0
    add  a, [hl]
    ld   hl, DRAWN_T
.between:                       ; a or a + 1 from [hl] to [hl + 1]: carry
    inc  a
    ld   b, a
    sub  [hl]
    add  a, a
    ccf
    ret  nc
    inc  hl
    dec  b
    ld   a, [hl]
    sub  b
    add  a, a
    ccf
    ret

; Each frame: the pictures that wait go to the draw commands, as far as they fit. Not while a text box is up
CutDraw:
    ld   a, [$C124]             ; wRoomTransitionState: the game scrolls to another room, and draws it
    and  a
    jr   nz, .none
    ld   a, [$C19F]
    and  $7F
    ret  nz
.next:
    ld   a, [CUT_COUNT]
    and  a
    ret  z
    ld   a, [$DC90]
    cp   $2C - 10
    ret  nc
    ld   a, [$D600]
    cp   $F4 - 10
    ret  nc
    ld   hl, CUT_COUNT
    dec  [hl]
    ld   a, [hl]
    call ListAt
    ld   de, $D600
    call .add
    ld   de, $DC90
    call .add
    jr   .next
.add:                           ; 10 bytes from hl to the commands of size [de]
    ld   a, [de]
    ld   c, a
    add  a, $0A
    ld   [de], a
    inc  de
    ld   a, e
    add  a, c
    ld   e, a
    jr   nc, .to
    inc  d
.to:
    call Ten
    xor  a
    ld   [de], a
    ret
.none:
    xor  a
    ld   [CUT_COUNT], a
    ret
"""

ACTOR_SRC = r"""
PAGES     := $D000          ; (as CODE's: PageHigh)
PAGES0    := $C600
PAGE_BANK := $04
PAGE_N    := 5
LIMIT     := $CE6B          ; Victim: the classes that may go, + 1
SH_X      := $CE6E          ; (CODE's: Sort)
SH_Y      := $CE6F
SH_ROOM   := $DD59
WORLD     := $DDAF
HOME_ROOM := $DDA8
WINROOMS  := $DDC0
BIAS_X    := $DD98
BIAS_Y    := $DDA0
CAM_X     := $DD40
CAM_Y     := $DD41
ROOMCODE  := $DD80
VTAB      := $D000          ; (WRAM bank 7)
DUNGEON_WORLD := %(dungeon_world)d
OPENB     := $DD24
CENTER_COL := $DD2E
CENTER_ROW := $DD2F
BLOCK_T   := $DB00
BLOCK_BASE := $DB23
ROOM_USED := $C5E0          ; (CODE's)
PAGE_WEAPON := $C5F8
REST_OPEN := $C5E9
REST_KNOWN := $C5EB
REST_ROOM := $C5EC
REST_BX   := $C5ED
REST_BY   := $C5EF
REST_CODE := $C5F1
REST_LINK := $C5F2
REST_TOOL := $C5F4

    jp   RoomyPage          ; ActorCall
    jp   Victim             ; +3
    jp   NeedsSlot          ; +6
    jp   KeepSprites        ; +9
    jp   PageLook           ; +C
    jp   RestStart          ; +F
    jp   RestRoom           ; +12
    jp   RoomPage           ; +15
    jp   BlockTable         ; +18
    jp   CameraRomSprites   ; +1B

; e = the first page (0: page 1) with b free entries or more, carry; else the emptiest, no carry. d = its free ones.
RoomyPage:
    ld   de, $0000
    ld   c, $00             ; the page
    ld   a, PAGE_BANK
    ldh  [$FF70], a
    ld   hl, PAGES + $80
.page:
    push de
    ld   de, $1000          ; e: its free entries
.slot:
    ld   a, [hl+]
    and  a
    jr   nz, .used
    inc  e
.used:
    dec  d
    jr   nz, .slot
    ld   a, e
    pop  de
    cp   d                  ; more than the best one?
    jr   z, .next
    jr   c, .next
    ld   d, a
    ld   e, c
    cp   b
    jr   nc, .found
.next:
    ld   l, $80
    ld   a, h
    add  a, 3
    ld   h, a
    inc  c
    ld   a, c
    cp   3
    jr   nz, .same
    ld   h, HIGH(PAGES0)
.same:
    cp   PAGE_N
    jr   nz, .page
    ld   a, $01
    ldh  [$FF70], a
    and  a
    ret
.found:
    ld   a, $01
    ldh  [$FF70], a
    scf
    ret

; e = the slot whose entity matters least, carry. Up to class b: 1 a butterfly, 2 one of another room that gets by on its own
; (AloneTypes), 3 an item on the ground of another room, 4 of Link's room, 5 anything else of another room (enemies; kids who
; play ball, weights...: they look for each other in the slots), but what is shot, Link's and who follows him. No carry: none.
Victim:
    inc  b
    ld   a, b
    ld   [LIMIT], a
    ld   d, b               ; the lowest class so far
    ld   c, 15
.slot:
    ld   b, $00
    ld   hl, $C280
    add  hl, bc
    ld   a, [hl]
    cp   $05                ; (nothing that is held, falls, dies...)
    jr   nz, .next
    call Class
    cp   d
    jr   nc, .next
    ld   d, a
    ld   e, c
.next:
    dec  c
    bit  7, c
    jr   z, .slot
    ld   hl, LIMIT
    ld   a, d
    cp   [hl]
    ret

; a = the class of the entity in slot c ($FF: it stays). Keeps bc, de.
Class:
    ld   hl, $C3E0          ; wEntitiesRoomTable
    add  hl, bc
    ldh  a, [$FFF6]
    sub  [hl]
    ldh  [$FFD7], a         ; 0: Link's room
    ld   hl, $C3A0          ; wEntitiesTypeTable
    add  hl, bc
    ld   a, [hl]
    cp   $6E                ; ENTITY_BUTTERFLY
    jr   nz, .notButterfly
    ld   a, 1
    ret
.notButterfly:
    push hl
    ld   hl, ItemTypes
    call TypeIn
    pop  hl
    jr   nc, .notItem
    push de
    ld   hl, $C200          ; where the boomerang or the hookshot is about to take it: it stays
    add  hl, bc
    ld   d, [hl]
    ld   hl, $C210
    add  hl, bc
    ld   e, [hl]
    ld   hl, $C3E0
    add  hl, bc
    ld   a, [hl]
    call ToolNear
    pop  de
    jr   c, .stays
    ldh  a, [$FFD7]
    and  a
    ld   a, 3
    ret  nz
    inc  a
    ret
.notItem:
    ldh  a, [$FFD7]
    and  a
    jr   z, .stays
    push hl
    ld   a, [hl]
    ld   hl, StayTypes
    call TypeIn
    pop  hl
    jr   c, .stays
    ld   a, [hl]
    ld   hl, AloneTypes
    call TypeIn
    ld   a, 2
    ret  c
    ld   a, 5
    ret
.stays:
    ld   a, $FF
    ret

; b = the type of the page entry Sort looks at (SH_X, SH_Y, SH_ROOM): carry: it needs a slot of the first page: enemies (what
; Link shoots hits only what is there), who looks for others there, an item the boomerang or the hookshot is about to take.
; Butterflies, AloneTypes and the other items run as well where they are.
NeedsSlot:
    ld   a, b
    cp   $6E                ; ENTITY_BUTTERFLY
    ret  z                  ; (no carry)
    ld   hl, AloneTypes
    call TypeIn
    ccf
    ret  nc
    ld   a, b
    ld   hl, ItemTypes
    call TypeIn
    ccf
    ret  c
    ld   a, [SH_X]
    ld   d, a
    ld   a, [SH_Y]
    ld   e, a
    ld   a, [SH_ROOM]
; d, e = X, Y in room a: carry: the boomerang or the hookshot's end is within 28 pixels. Keeps bc, de.
ToolNear:
    push bc
    ldh  [$FFD8], a
    ld   bc, $000F
.slot:
    ld   hl, $C280
    add  hl, bc
    ld   a, [hl]
    and  a
    jr   z, .next
    ld   hl, $C3A0
    add  hl, bc
    ld   a, [hl]
    cp   $01                ; ENTITY_BOOMERANG
    jr   z, .tool
    cp   $03                ; ENTITY_HOOKSHOT_CHAIN
    jr   nz, .next
.tool:
    ld   hl, $C3E0
    add  hl, bc
    ldh  a, [$FFD8]
    cp   [hl]
    jr   nz, .next
    ld   hl, $C200
    add  hl, bc
    ld   a, [hl]
    sub  d
    add  a, 28
    cp   57
    jr   nc, .next
    ld   hl, $C210
    add  hl, bc
    ld   a, [hl]
    sub  e
    add  a, 28
    cp   57
    jr   c, .done
.next:
    dec  c
    bit  7, c
    jr   z, .slot
    and  a
.done:
    pop  bc
    ret

; The slots' tables, before their entities run: ROOM_USED, PAGE_WEAPON
PageLook:
    xor  a
    ld   [PAGE_WEAPON], a
    ld   hl, ROOM_USED
    ld   c, 9
.clear:
    ld   [hl+], a
    dec  c
    jr   nz, .clear
    dec  a
    ldh  [$FFD8], a         ; no room looked up yet
    ldh  [$FFD7], a
    ld   de, $C280
.slot:
    ld   a, [de]
    and  a
    jr   z, .next
    ld   h, $C3
    ld   a, e
    add  a, $20
    ld   l, a
    ld   a, [hl]            ; wEntitiesTypeTable: arrow, boomerang, bomb, hookshot, fireball, thrown pot, powder, sword beam
    cp   $06
    jr   c, .weapon
    cp   $08
    jr   z, .weapon
    cp   $DF
    jr   nz, .room
.weapon:
    ld   a, $01
    ld   [PAGE_WEAPON], a
.room:
    ld   a, l
    add  a, $40
    ld   l, a
    ld   b, [hl]            ; wEntitiesRoomTable
    ldh  a, [$FFD7]         ; (as the one before: most are)
    cp   b
    jr   nz, .look
    ldh  a, [$FFD8]
    and  a
    jr   z, .next
.look:
    ld   a, b
    ldh  [$FFD7], a
    xor  a
    ldh  [$FFD8], a
    ld   hl, WINROOMS
    ld   c, LOW(ROOM_USED)
.window:
    ld   a, [hl+]
    cp   b
    jr   nz, .other
    push hl
    ld   h, HIGH(ROOM_USED)
    ld   l, c
    ld   [hl], $01
    pop  hl
.other:
    inc  c
    ld   a, c
    cp   LOW(ROOM_USED) + 9
    jr   nz, .window
.next:
    inc  e
    ld   a, e
    cp   $90
    jr   nz, .slot
    ret

; e = a page (0: page 1) for the entity of slot c: one that keeps 4 free where others of its room are (each page a room has entities
; in costs a room change of its own a frame), else as RoomyPage. d = its free entries (0: none).
RoomPage:
    ld   b, $00
    ld   hl, $C3E0
    add  hl, bc
    ld   a, [hl]
    ldh  [$FFD7], a
    ld   c, $00             ; the page
    ld   a, PAGE_BANK
    ldh  [$FF70], a
    ld   hl, PAGES + $80
.page:
    ld   de, $0000          ; d: free ones, e: of its room
.slot:
    ld   a, [hl]
    and  a
    jr   nz, .used
    inc  d
    jr   .next
.used:
    ld   b, l
    inc  h
    ld   a, l
    add  a, $60
    ld   l, a
    ldh  a, [$FFD7]
    cp   [hl]
    jr   nz, .others
    inc  e
.others:
    dec  h
    ld   l, b
.next:
    inc  l
    ld   a, l
    and  $0F
    jr   nz, .slot
    ld   a, e
    and  a
    jr   z, .nextPage
    ld   a, d
    cp   5
    jr   nc, .found
.nextPage:
    ld   l, $80
    ld   a, h
    add  a, 3
    ld   h, a
    inc  c
    ld   a, c
    cp   3
    jr   nz, .same
    ld   h, HIGH(PAGES0)
.same:
    cp   PAGE_N
    jr   nz, .page
    ld   a, $01
    ldh  [$FF70], a
    ld   b, 5
    jp   RoomyPage
.found:
    ld   e, c
    ld   a, $01
    ldh  [$FF70], a
    scf
    ret

; BLOCK_T and BLOCK_BASE, when the window moves (SetCenter) or a room of it does not count any more or again (OPENB). Keeps bc, de, hl
BlockTable:
    push bc
    push de
    push hl
    ld   a, PAGE_BANK
    ldh  [$FF70], a
    ld   hl, BLOCK_T
    ld   c, BLOCK_BASE - BLOCK_T
    ld   a, $FF
.clear:
    ld   [hl+], a
    dec  c
    jr   nz, .clear
    ld   a, $01
    ldh  [$FF70], a
    ld   c, $00
.room:
    ld   b, $00
    ld   hl, OPENB
    add  hl, bc
    ld   e, c
    sla  e
    ld   a, [hl]
    and  a
    jr   nz, .open
    inc  e
.open:
    ld   hl, PlaceY
    add  hl, bc
    ld   a, [hl]
    swap a
    ld   hl, PlaceX
    add  hl, bc
    add  a, [hl]
    ld   l, a
    ld   h, HIGH(BLOCK_T)
    ld   a, PAGE_BANK
    ldh  [$FF70], a
    ld   [hl], e
    ld   a, $01
    ldh  [$FF70], a
    inc  c
    ld   a, c
    cp   9
    jr   nz, .room
    ld   a, [CENTER_ROW]
    swap a
    ld   hl, CENTER_COL
    add  a, [hl]
    sub  $11
    ld   c, a
    ld   a, PAGE_BANK
    ldh  [$FF70], a
    ld   a, c
    ld   [BLOCK_BASE], a
    ld   a, $01
    ldh  [$FF70], a
    pop  hl
    pop  de
    pop  bc
    ret

PlaceX:                     ; (CODE's BlockX, BlockY)
    db   0, 1, 2, 0, 1, 2, 0, 1, 2
PlaceY:
    db   0, 0, 0, 1, 1, 1, 2, 2, 2

; a = a room -> its place in the world's grid (CODE's ToV). Keeps bc, de, hl.
Place:
    push hl
    ld   h, HIGH(VTAB)
    ld   l, a
    ld   a, [WORLD]
    cp   DUNGEON_WORLD
    ld   a, l
    jr   c, .done
    ld   a, $07
    ldh  [$FF70], a
    ld   l, [hl]
    ld   a, $01
    ldh  [$FF70], a
    ld   a, l
.done:
    pop  hl
    ret

; d = a room -> REST_ROOM, its place in the picture and its ROOMCODE. Keeps bc.
RestRoom:
    ld   a, $01
    ld   [REST_KNOWN], a
    ld   a, d
    ld   [REST_ROOM], a
    push bc
    call Place              ; (a dungeon's rooms: by the layout)
    ld   b, a
    ld   a, [HOME_ROOM]
    call Place
    ld   c, a
    ld   de, BIAS_X
    ld   hl, REST_BX
    call .axis
    jr   nc, .out
    add  a, a
    add  a, a
    push af
    swap b
    swap c
    ld   de, BIAS_Y
    ld   hl, REST_BY
    call .axis
    pop  de
    jr   nc, .out
    add  a, d
    inc  a                  ; 1 + (dx + 1) * 4 + dy + 1
    cp   1 + 4 + 1
    jr   nz, .code
    xor  a                  ; the current room's
    jr   .code
.out:
    ld   a, $FF
.code:
    ld   [REST_CODE], a
    ld   a, [REST_ROOM]     ; a floor that moves what lies there: its items take all their turns
    ld   c, a
    ld   a, [WORLD]
    ld   b, a
    ld   hl, MovingRooms
.moving:
    ld   a, [hl+]
    cp   $FF
    jr   z, .done
    cp   b
    ld   a, [hl+]
    jr   nz, .moving
    cp   c
    jr   nz, .moving
    ld   a, $FF
    ld   [REST_CODE], a
.done:
    pop  bc
    ret
.axis:                      ; b, c: places in their low 4 bits; de: BIAS_X or _Y -> 2 bytes to hl; a = the step + 1, carry: -1 to 1
    push hl
    ld   a, c
    and  $0F
    ld   h, a
    ld   a, b
    and  $0F
    sub  h
    pop  hl
    inc  a
    cp   $03
    ret  nc
    push af
    add  a, a
    add  a, e
    ld   e, a
    ld   a, [de]
    ld   [hl+], a
    inc  de
    ld   a, [de]
    ld   [hl], a
    pop  af
    ret

; The entity loop starts: where Link, and his boomerang or hookshot, are in the picture (RestItem)
RestStart:
    xor  a
    ld   [REST_OPEN], a
    ld   [REST_KNOWN], a
    ld   [REST_TOOL], a
    ld   hl, REST_LINK
    ld   a, [BIAS_X + 2]
    ld   b, a
    ldh  a, [$FF98]
    add  a, b
    add  a, 24
    ld   [hl+], a
    ld   a, [BIAS_Y + 2]
    ld   b, a
    ldh  a, [$FF99]
    add  a, b
    add  a, 16
    ld   [hl], a
    ld   bc, $000F
.slot:
    ld   hl, $C280
    add  hl, bc
    ld   a, [hl]
    and  a
    jr   z, .next
    ld   hl, $C3A0
    add  hl, bc
    ld   a, [hl]
    cp   $01                ; ENTITY_BOOMERANG
    jr   z, .tool
    cp   $03                ; ENTITY_HOOKSHOT_CHAIN
    jr   nz, .next
.tool:
    ld   hl, $C3E0
    add  hl, bc
    ld   d, [hl]
    call RestRoom
    ld   hl, REST_TOOL
    ld   [hl], $01
    inc  hl
    push hl
    ld   hl, $C200
    add  hl, bc
    ld   d, [hl]
    ld   hl, $C210
    add  hl, bc
    ld   e, [hl]
    pop  hl
    ld   a, [REST_BX]
    add  a, d
    add  a, 24
    ld   [hl+], a
    ld   a, [REST_BY]
    add  a, e
    add  a, 16
    ld   [hl], a
.next:
    dec  c
    bit  7, c
    jr   z, .slot
    ret

; bc: an item at rest that just drew its sprites in the buffer from d to e (KeepItem): one of its own at X + 4, or two at X and
; X + 8, at Y: their tiles and attributes stay in rows of its tables that it does not use, and $80 | how many in its state.
KeepSprites:
    ld   hl, $C290
    add  hl, bc
    ld   [hl], $00
    ld   hl, $C3B0          ; an instrument's colours change in its turns (patches/bank3e.asm/chest.asm): it takes them all
    add  hl, bc
    ld   a, [hl]
    cp   $67                ; a trap that looks like one too ($67, the rupoors $68 and $77-$7E: chest.asm RenderChestItem)
    jr   z, .trap
    cp   $68
    jr   z, .trap
    sub  $77
    cp   8
    ld   a, [hl]
    jr   nc, .item
.trap:
    call $27D0              ; EnableSRAM
    ldh  a, [$FFF6]
    ld   l, a
    swap a
    xor  l
    ld   hl, $C2B0          ; (as there: a spot's own)
    add  hl, bc
    bit  7, [hl]
    jr   z, .look
    ld   hl, $C440
    add  hl, bc
    xor  [hl]
.look:
    and  $0F
    or   $20
    ld   l, a
    ld   h, $B9             ; TRAP_LOOKS ($B920, patches/traps.py)
    ld   a, [hl]
.item:
    sub  $8E
    cp   8
    ret  c
    ld   a, e
    sub  d
    cp   4
    jr   z, .count
    cp   8
    ret  nz
.count:
    ld   [LIMIT], a
    ld   a, d
    add  a, $30
    ld   e, a
    ld   d, $C0             ; de: the first one, wDynamicOAMBuffer
    ld   a, [de]
    ld   hl, $C210
    add  hl, bc
    cp   [hl]               ; (moved by a shaking screen, or not its usual place: not kept)
    ret  nz
    inc  e
    ld   hl, $C200
    add  hl, bc
    ld   a, [LIMIT]
    cp   8
    ld   a, [hl]
    jr   z, .pair
    add  a, 4
.pair:
    ld   l, a
    ld   a, [de]
    cp   l
    ret  nz
    ld   hl, $C260
    call .keep
    ld   a, [LIMIT]
    cp   8
    ld   a, $81
    jr   nz, .kept
    ld   a, [de]            ; the second one: as high
    ld   hl, $C210
    add  hl, bc
    cp   [hl]
    ret  nz
    inc  e
    ld   hl, $C3F0
    call .keep
    ld   a, $82
.kept:
    ld   hl, $C290
    add  hl, bc
    ld   [hl], a
    ret
.keep:                      ; de: a sprite's X, hl: a table: its tile, the attributes in the next one. de: the next sprite
    inc  e
    add  hl, bc
    ld   a, [de]
    ld   [hl], a
    inc  e
    ld   a, l
    add  a, $10
    ld   l, a
    jr   nc, .row
    inc  h
.row:
    ld   a, [de]
    ld   [hl], a
    inc  e
    ret

; a = a type, hl = a table of a bit per type: its bit in carry. Keeps bc, de.
TypeIn:
    push bc
    ld   b, a
    rrca
    rrca
    rrca
    and  $1F
    add  a, l
    ld   l, a
    jr   nc, .byte
    inc  h
.byte:
    ld   c, [hl]
    ld   a, b
    and  $07
    ld   b, a
    inc  b
    ld   a, c
.bit:
    rrca
    dec  b
    jr   nz, .bit
    pop  bc
    ret

MovingRooms:                ; world, room of the rooms with conveyor belts (movingRooms), $FF
    db   %(moving)s
ItemTypes:
    db   %(items)s
StayTypes:
    db   %(stay)s
AloneTypes:
    db   %(alone)s

; CameraSprites without the emulator's helpers: the current room's sprites moved by the camera, the others' by their rooms' bias
CameraRomSprites:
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

MARK_SRC = r"""
MARK_GRID := $D200          ; WRAM bank 7: per window room 40 bytes, a nibble a cell (even cells low): 15 a spot, 8 | a chest's
                            ; colours (its palette bits), for the core (patches/tilecolors.py)
PART_WIN  := $DF16          ; (bank 1, under the stack) EmitCommands: the window index of the part drawn
MARK_ANY  := $DF17          ; 9 bytes: non-zero: the window room has marks
MARK_SRAM := $DF20          ; the spots' taken bits: their page ($B3, $B4), 0: none taken
MARK_TMP  := $DF21          ; 2 bytes
MARK_Q    := $DF23
MARK_REC  := $DF24
OPENB     := $DD24
WINROOMS  := $DDC0
WORLD     := $DDAF
TX        := $DD31
TY        := $DD32
PART_N    := $DD3A
SEG_MODE  := $DD52
ATTR_PTR  := $DDAC
LIVE_REC  := $DDCE
REC0      := $D000
REC_SIZE  := $01E0
REC_SHOWN := $50
REC_BANK  := $06

    jp   MarkSetup          ; MARK_CODE
    jp   MarkPart           ; +3
    jp   EdgeShut           ; +6 (EdgeAhead)
    jp   RoomLocked         ; +9 (LockedRoom)
    jp   RoomFight          ; +C (KillRoom)
    jp   DoorSave           ; +F (RecordRoom)
    jp   DoorBack           ; +12 (RestoreRecords)
    jp   DashOn             ; +15 (after a quick room change)

; After SetCenter: the window's rooms -> MARK_GRID, MARK_ANY: their cells
; whose check is still there (a spot: its bit in SRAM, as SpotCheck; a chest: closed, its room status bit 4 clear)
MarkSetup:
    call HasCore            ; (patches/tilecolors.py: other emulators only colour the checks of the room Link is in)
    jr   z, .on
    ld   hl, MARK_ANY
    ld   b, 9
    xor  a
.none:
    ld   [hl+], a
    dec  b
    jr   nz, .none
    ret
.on:
    call $27D0              ; EnableSRAM
    ld   a, [$B501]         ; POT_SIGN: no bits yet: none taken
    cp   $A5
    ld   a, $00
    jr   nz, .sram
    ld   a, [$B500]         ; POT_TAG: this session's bits (POT_PEND), else the saved ones (POT_SAVED)
    ld   hl, $D9DE          ; POT_SESSION
    cp   [hl]
    ld   a, $B3
    jr   z, .sram
    inc  a
.sram:
    ld   [MARK_SRAM], a
    ld   c, $00
.room:
    ld   a, c
    ld   [MARK_Q], a
    ld   b, $00
    ld   hl, MARK_ANY
    add  hl, bc
    ld   [hl], b
    call GridAddr
    ld   a, $07
    ldh  [$FF70], a
    xor  a
    ld   b, 40
.clear:
    ld   [hl+], a
    dec  b
    jr   nz, .clear
    ld   a, $01
    ldh  [$FF70], a
    ld   hl, OPENB
    add  hl, bc             ; (b = 0)
    ld   a, [hl]
    and  a
    jr   z, .next
    ld   hl, WINROOMS
    add  hl, bc
    ld   l, [hl]
    ld   h, $00
    add  hl, hl
    ld   a, [WORLD]
    add  a, a
    add  a, h
    add  a, %(index_hi)s
    ld   h, a
    ld   a, [hl+]
    ld   h, [hl]
    ld   l, a
    or   h
    jr   z, .next
    ld   b, [hl]            ; its marks
    inc  hl
.mark:
    push bc
    ld   a, [hl+]
    ld   [MARK_TMP], a      ; the cell
    ld   e, [hl]
    inc  hl
    ld   d, [hl]
    inc  hl
    ld   a, [hl+]
    ld   [MARK_TMP + 1], a  ; 8 | its nibble (MARK_GRID)
    push hl
    call Untaken
    call c, SetMark
    pop  hl
    pop  bc
    dec  b
    jr   nz, .mark
.next:
    ld   a, [MARK_Q]
    inc  a
    ld   c, a
    cp   9
    jr   nz, .room
    ret

HasCore:
%(has_core)s

; de: a spot's index (below $D800) or a chest's room status address -> carry: its check is still there
Untaken:
#IF TREE_REDRAW
    ld   hl, $%(fades)04X          ; a tree that loses its color slowly keeps its marks till then (patches/trees.py FADES)
    ld   b, %(fade_n)d
.fade:
    ld   a, [hl]
    dec  a
    cp   128 - 1
    jr   nc, .notFading
    push hl
    ld   a, l
    add  a, 4
    ld   l, a
    ld   a, [hl+]
    cp   e
    jr   nz, .other
    ld   a, [hl]
    cp   d
.other:
    pop  hl
    scf
    ret  z
.notFading:
    ld   a, l
    add  a, 7
    ld   l, a
    dec  b
    jr   nz, .fade
#ENDIF
    ld   a, d
    cp   $D8
    jr   c, .spot
    ld   a, [de]
    bit  4, a               ; (opened)
    ret  nz
    scf
    ret
.spot:
    ld   a, [MARK_SRAM]
    and  a
    jr   z, .yes            ; (none taken)
    ld   b, a
    ld   a, e
    and  $07
    ld   c, a
    srl  d
    rr   e
    srl  d
    rr   e
    srl  d
    rr   e
    ld   a, d
    add  a, b
    ld   d, a
    ld   a, [de]
    inc  c
.shift:
    dec  c
    jr   z, .bit
    rrca
    jr   .shift
.bit:
    rrca                    ; carry: taken
    ccf
    ret
.yes:
    scf
    ret

; MARK_TMP: a cell, its nibble -> into MARK_GRID for window room MARK_Q
SetMark:
    ld   a, [MARK_Q]
    ld   c, a
    ld   b, $00
    ld   hl, MARK_ANY
    add  hl, bc
    ld   [hl], $01
    call GridAddr
    ld   a, [MARK_TMP]
    ld   e, a
    srl  a
    add  a, l
    ld   l, a
    jr   nc, .byte
    inc  h
.byte:
    ld   a, [MARK_TMP + 1]
    bit  0, e
    jr   z, .even
    swap a
.even:
    ld   b, a
    ld   a, $07
    ldh  [$FF70], a
    ld   a, b
    or   [hl]
    ld   [hl], a
    ld   a, $01
    ldh  [$FF70], a
    ret

; c: a window index -> hl: its MARK_GRID (MARK_GRID + c * 40). Keeps bc, de.
GridAddr:
    ld   a, c
    add  a, a
    add  a, a
    add  a, c
    add  a, %(grid_lo)s
    ld   l, a
    ld   h, %(grid_hi)s
    add  hl, hl
    add  hl, hl
    add  hl, hl
    ret

; A part of window room PART_WIN was drawn: from its map (c = 0: its attributes at ATTR_PTR, its first tile at
; (TX, TY)), its record (c = 1, LIVE_REC: ATTR_PTR and TX or TY are past it, EmitLive) or the live objects of the room Link is
; in (c = 2, the same). Its cells whose check is still there (MARK_GRID) get the check's colours; in a record and in the
; current room, while the object there is still a check's.
MarkPart:
    ld   a, [PART_WIN]
    ld   [MARK_Q], a
    ld   e, a
    ld   d, $00
    ld   hl, MARK_ANY
    add  hl, de
    ld   a, [hl]
    and  a
    ret  z
    ld   a, c
    ld   [MARK_REC], a
    ld   a, [PART_N]
    ld   b, a
    ld   a, [ATTR_PTR]
    ld   l, a
    ld   a, [ATTR_PTR + 1]
    ld   h, a
    ld   a, c
    and  a
    jr   z, .tile
    ld   a, l               ; a record's: back to its first tile
    sub  b
    ld   l, a
    jr   nc, .ptr
    dec  h
.ptr:
    ld   de, TX
    ld   a, [SEG_MODE]
    and  a
    jr   z, .back
    inc  de
.back:
    ld   a, [de]
    sub  b
    ld   [de], a
.tile:
    push bc
    push hl
    ld   a, [TY]            ; its cell: (TY / 2) * 10 + TX / 2
    srl  a
    ld   c, a
    add  a, a
    add  a, a
    add  a, c
    add  a, a
    ld   c, a
    ld   a, [TX]
    srl  a
    add  a, c
    ld   e, a
    ld   a, [MARK_Q]
    ld   c, a
    call GridAddr
    ld   a, e
    srl  a
    add  a, l
    ld   l, a
    jr   nc, .grid
    inc  h
.grid:
    ld   a, $07
    ldh  [$FF70], a
    ld   d, [hl]
    ld   a, $01
    ldh  [$FF70], a
    ld   a, d
    bit  0, e
    jr   z, .nibble
    swap a
.nibble:
    and  $0F
    bit  3, a
    jr   z, .nextTile
    ld   d, a
    ld   a, [MARK_REC]
    and  a
    jr   z, .put
    dec  a
    jr   nz, .live
    call RecordObject
    jr   .object
.live:
    call LiveObject
.object:
    call CheckObject
    jr   nz, .nextTile
.put:
    pop  hl
    push hl
    set  4, [hl]            ; (the draw buffer, WRAM bank 1; tilecolors.MARK)
    ld   a, d
    and  $07
    cp   $07
    jr   z, .nextTile       ; a spot
    ld   e, a
    ld   a, [hl]
    and  $F8
    or   e
    ld   [hl], a
.nextTile:
    pop  hl
    inc  hl
    ld   de, TX
    ld   a, [SEG_MODE]
    and  a
    jr   z, .step
    inc  de
.step:
    ld   a, [de]
    inc  a
    ld   [de], a
    pop  bc
    dec  b
    jr   nz, .tile
    ret

; e: a cell -> a: the object the game shows there now (WRAM bank 2, the CGB overlay; indoors bank 1). Keeps d.
LiveObject:
    ld   a, e
    ld   c, $FF
.div:
    inc  c
    sub  10
    jr   nc, .div
    add  a, 10 + $11
    ld   l, a
    ld   a, c
    swap a
    add  a, l
    ld   l, a
    ld   h, $D7
    ld   a, [WORLD]
    and  a
    ld   a, $02
    jr   z, .bank
    dec  a
.bank:
    ldh  [$FF70], a
    ld   e, [hl]
    ld   a, $01
    ldh  [$FF70], a
    ld   a, e
    ret

; e: a cell -> a: the object shown there in record LIVE_REC. Keeps d.
RecordObject:
    ld   a, [LIVE_REC]
    ld   hl, %(rec_shown)s
    ld   bc, REC_SIZE
    and  a
    jr   z, .at
.mul:
    add  hl, bc
    dec  a
    jr   nz, .mul
.at:
    ld   c, e
    ld   b, $00
    add  hl, bc
    ld   a, REC_BANK
    ldh  [$FF70], a
    ld   e, [hl]
    ld   a, $01
    ldh  [$FF70], a
    ld   a, e
    ret

; a: an object -> z: a check's (a spot's or a closed chest)
CheckObject:
    ld   hl, MarkTypes
    ld   b, [hl]
.type:
    inc  hl
    cp   [hl]
    ret  z
    dec  b
    jr   nz, .type
    or   $FF
    ret

MarkTypes:
    db   %(types)s
; Link heads for side e of the room (window index: 1 up, 3 left, 5 right, 7 down): carry when the room's edge cells
; by him there (3 points across him, 6 pixels apart) all stop him (their physics, the game's tables: 00:2A12), so
; he cannot leave the room there. Keeps bc, de. (From bank $40's EdgeAhead, by MarkCall: Farcall keeps the carry.)
EdgeShut:
    push bc
    push de
    ld   b, 3
    ld   c, 16 + 13         ; rows ((Y - 7) / 16, the game's) at Y - 13, - 7, - 1
    ld   a, e
    cp   3
    jr   z, .loop
    cp   5
    jr   z, .loop
    ld   c, 16 + 7          ; columns ((X - 1) / 16) at X - 7, - 1, + 5
.loop:
    push bc
    ld   a, e
    cp   3
    jr   z, .row
    cp   5
    jr   z, .row
    ldh  a, [$FF98]
    call .at
    cp   10
    jr   c, .col
    ld   a, 9
.col:
    ld   l, a
    ld   a, e
    cp   1
    ld   a, $11             ; up: row 0 (wRoomObjects $D711)
    jr   z, .cell
    ld   a, $81             ; down: row 7
    jr   .cell
.row:
    ldh  a, [$FF99]
    call .at
    cp   8
    jr   c, .rowIn
    ld   a, 7
.rowIn:
    swap a
    ld   l, a
    ld   a, e
    cp   3
    ld   a, $11             ; left: column 0
    jr   z, .cell
    ld   a, $1A             ; right: column 9
.cell:
    add  a, l
    ld   l, a
    ld   h, $D7
    ld   a, [hl]            ; the object: its bit in EdgePass (wIsIndoor: the second half)
    push de
    ld   d, a
    srl  a
    srl  a
    srl  a
    ld   e, a
    ld   a, [$DBA5]
    and  a
    jr   z, .half
    ld   a, 32
.half:
    add  a, e
    ld   e, a
    ld   a, d
    ld   d, $00
    ld   hl, EdgePass
    add  hl, de
    and  $07
    ld   d, a
    ld   a, [hl]
    inc  d
.bit:
    dec  d
    jr   z, .test
    rrca
    jr   .bit
.test:
    pop  de
    pop  bc
    rrca                    ; carry: it lets him through
    jr   c, .open
    ld   a, c
    sub  6
    ld   c, a
    dec  b
    jr   nz, .loop
    pop  de
    pop  bc
    scf
    ret
.open:
    pop  de
    pop  bc
    and  a
    ret
; a = a coordinate -> (a + 16 - c) / 16, 0 below
.at:
    add  a, 16
    sub  c
    jr   nc, .atIn
    xor  a
.atIn:
    swap a
    and  $0F
    ret
; Carry: the current room is locked (LockedRoom): its shutters shut, about to or not all open yet, or its enemies
; still to kill. The game sees a cleared room's event done only a frame after Link is in, and never touches
; wShutterDoorsMask then. So a room whose enemies were all dead already as he came in has it done at once
; (wRoomEventEffectExecuted, as MarkTriggerAsResolved does): its doors never shut, whoever walked in since.
; A room that is not in KillRooms never locks: its shutters, if any, leave the way he came open (a puzzle's door ahead).
RoomLocked:
    push bc
    call CurRoom
    ld   c, a
    call FightEntry
    jr   nc, .done
    ld   a, [$C18D]         ; wEnqueueDoorsClosing
    and  a
    scf
    jr   nz, .done
    ld   a, [$C18F]         ; wRoomEventEffectExecuted
    and  a
    jr   z, .waiting
    ld   a, [$C18C]         ; wEnqueueDoorsOpening: until the last of its shutters opens
    and  a
    jr   z, .done
    jr   .shutters
.waiting:
    bit  2, b
    jr   nz, .shutters
    ld   a, [$DBB5]         ; wKillCount, wEnemyWasKilled (from the room's load): a fight this visit: the game tells
    push hl                 ; when it is over (an enemy that split is dead, its parts are not)
    ld   hl, $C113
    or   [hl]
    pop  hl
    jr   nz, .fight
    call AllDead
    jr   nc, .fight
    pop  bc
    ld   a, $01
    ld   [$C18F], a
    and  a
    ret
.fight:
    ld   a, [$C18A]         ; wShutterDoorsMask: shutters not opened yet: they shut once Link is in (locked from the
    and  a                  ; start, not free first then dragged back)
    scf
    jr   nz, .done
    call EventDone
    jr   nz, .done
    scf
    jr   .done
.shutters:
    ld   a, [$C18A]
    cp   $01
    ccf
.done:
    pop  bc
    ret

; c = a room of this WORLD: carry: its event is to kill enemies, still to happen: walled for enemies (KillRoom)
RoomFight:
    call FightEntry
    ret  nc
    ld   a, b
    and  $04
    ret  nz
    call CurRoom
    cp   c
    jr   nz, .other
    ld   a, [$C18F]
    and  a
    ret  nz
    jr   .on
.other:
    call AllDead
    ccf
    ret  nc
.on:
    bit  1, b               ; a trap room: bit 4 is its chest's
    scf
    ret  nz
    call EventDone
    ret  nz
    scf
    ret

; c = the record of the room Link leaves (hMapRoom): REC_DOOR: 0, or bit 0 its shutters shut once he was in, bit 1 its
; event is done (they are open again). Carry: not 0. A fight's doors go by its enemies (RoomLocked): 0
REC_DOOR := $DC90               ; WRAM bank 7, 8 bytes
DoorSave:
    push bc
    ldh  a, [$FFF6]
    ld   c, a
    call FightEntry
    ld   a, b
    pop  bc
    jr   nc, .state
    and  $04
    jr   z, .store
.state:
    ld   a, [$C190]         ; wShutterDoorEventExecuted
    and  a
    jr   z, .store
    ld   a, [$C18F]         ; wRoomEventEffectExecuted
    add  a, a
    or   $01
.store:
    ld   b, $00
    ld   hl, REC_DOOR
    add  hl, bc
    ld   b, a
    ld   a, $07
    ldh  [$FF70], a
    ld   [hl], b
    ld   a, $01
    ldh  [$FF70], a
    ld   a, b
    cp   $01
    ccf
    ret

; A quick room change is done: Link runs on with the boots, at the speed he had (its end cleared it: the boots set it only
; as the run starts). A run that starts as he goes over the line had none yet: patches/controls.asm RunControl
DashOn:
    ld   a, [$DE0D]         ; DASH_RUN
    and  a
    ret  z
    ld   a, [$DE0F]         ; DASH_SX
    ldh  [$FF9A], a
    ld   a, [$DE14]         ; DASH_SY
    ldh  [$FF9B], a
    ret

; c = the record of the room Link came back to: its shutters' event as he left it. The game started it over (14:58F3):
; its doors would shut again, on a puzzle whose block is still where he pushed it
DoorBack:
    ld   b, $00
    ld   hl, REC_DOOR
    add  hl, bc
    ld   a, $07
    ldh  [$FF70], a
    ld   b, [hl]
    ld   a, $01
    ldh  [$FF70], a
    bit  0, b
    ret  z
    ld   [$C190], a         ; wShutterDoorEventExecuted
    xor  a
    ld   [$C18B], a         ; wShutterDoorsMask2: none left to shut
    bit  1, b
    ret  z
    ld   [$C18A], a         ; wShutterDoorsMask: none left to open
    ld   [$C18E], a         ; wRoomEvent
    inc  a
    ld   [$C18F], a         ; wRoomEventEffectExecuted
    ret

; a = the current room (hMapRoom is another room's while its entities run)
CurRoom:
    ld   a, [$DD6E]         ; CTX_CODE
    and  a
    ldh  a, [$FFF6]
    ret  z
    ld   a, [$DDA8]         ; HOME_ROOM
    ret

; c = a room: nz: its event was done on an earlier visit (its status bit 4: wIndoorARoomStatus, indoors B the next page,
; as 00:36C4). No carry.
EventDone:
    ldh  a, [$FFF7]
    ld   h, $D9
    cp   $06
    jr   c, .page
    cp   $1A
    jr   nc, .page
    inc  h
.page:
    ld   l, c
    ld   a, [hl]
    and  $10
    ret

; c = a room: carry: in KillRooms: b = its kind, [hl] = its enemies
FightEntry:
    ld   a, [WORLD]
    ld   b, a
    ld   hl, KillRooms
.next:
    ld   a, [hl+]           ; (0: the end)
    and  a
    ret  z
    cp   b
    ld   a, [hl+]
    jr   nz, .skip
    cp   c
    jr   z, .found
.skip:
    inc  hl
    inc  hl
    jr   .next
.found:
    ld   a, [hl+]
    ld   b, a
    scf
    ret

; FightEntry's room: carry: all its enemies are dead (wEntitiesClearedRooms: a bit each, until the game brings them back)
AllDead:
    ld   a, b
    and  $01
    ret  z
    ld   a, [hl]
    cpl
    ld   h, $CF
    ld   l, c
    or   [hl]
    add  a, $01
    ret

; WORLD, room, kind (bit 0: kill them all, 1: a trap room, 2: no enemies to kill, only its shutters lock it), a bit per
; enemy to kill (by its place in the room's list)
KillRooms:
    db   %(kill_rooms)s

EdgePass:                   ; a bit per object (overworld, then indoors): its physics lets Link out of a room (EDGE_PASS)
    db   %(edge_pass)s
"""


def checkMarks(rom, check_colors, overworld_maps, worlds, indoor_maps):
    """Check colours (patches/tilecolors.py) in the rooms around the current one: per room its marks (MARK_INDEX: MarkSetup
    draws them while their check is still there). Returns the number of rooms with marks."""
    from patches import chestcolors
    spot_plan, pots, chest_entries = check_colors
    tables = rom.banks[MARK_BANK]
    where = {room: (0, 0xFE) for room in range(256)}  # WORLD, chest key
    maps = dict(enumerate(overworld_maps))
    for w, (m, rooms, masks, groups, bg_rows, vtab) in enumerate(worlds):
        for r in rooms:
            where[r] = (w + 1, m)
            maps[r] = indoor_maps[r]
    chests = {(e[0], e[1]): e for e in chest_entries}
    by_room = {}
    from patches.pots import spotTiles
    for room, x, y, index, dungeon, kind in spotTiles(pots, rom):
        by_room.setdefault(room, []).append((y * 10 + x, index))

    def shows(room, cell, obj, chest=False):  # every map of the room has obj there (a chest: while closed)
        return all(objs[cell] == obj for status, objs in maps[room] if not (chest and status & 0x10))

    assert not any(tables[MARK_INDEX - 0x4000:0x4000]), "MARK_BANK in use from MARK_INDEX"
    assert MARK_INDEX + (len(worlds) + 1) * 0x200 <= MARK_CODE
    lists = bytearray()
    marked_rooms = 0
    for room in sorted(where):
        world, key = where[room]
        plan = spot_plan.get(room)
        chest = chests.get((key, room & 0xFF))
        marks = []
        objs = maps[room][0][1]
        if plan is not None:
            for cell, index in by_room.get(room, ()):
                obj = objs[cell]
                if obj in plan[3] and shows(room, cell, obj):
                    marks.append((cell, index, 15))
        if chest is not None and room < 0x300:
            status = (0xD800, 0xD900, 0xDA00)[room >> 8] + (room & 0xFF)
            cells = [cell for cell in range(80) if objs[cell] == chestcolors.OBJECT_CHEST_CLOSED]
            if len(cells) == 1 and shows(room, cells[0], chestcolors.OBJECT_CHEST_CLOSED, chest=True):
                marks.append((cells[0], status, 8 | chest[7]))
        if marks:
            pointer = MARK_LISTS + len(lists)
            at_index = MARK_INDEX - 0x4000 + world * 0x200 + (room & 0xFF) * 2
            tables[at_index:at_index + 2] = bytes([pointer & 0xFF, pointer >> 8])
            lists += bytes([len(marks)]) + b"".join(bytes([cell, index & 0xFF, index >> 8, nibble]) for cell, index, nibble in marks)
            marked_rooms += 1
    assert MARK_LISTS + len(lists) <= 0x8000, "the marks do not fit"
    tables[MARK_LISTS - 0x4000:MARK_LISTS - 0x4000 + len(lists)] = lists
    return marked_rooms


def movingRooms(rom, rooms):
    """[world, room, ...] of the rooms ((world, room, its maps' objects)) with a floor that moves what lies on it
    (conveyor belts: physics $F0-$FE, 03:7976)."""
    out = []
    for world, room, maps in rooms:
        flags = rom.banks[0x08][0x0AD4 if world == 0 else 0x0BD4:][:0x100]
        if any(0xF0 <= flags[o] < 0xFF for status, objs in maps for o in objs):
            out += [world, room & 0xFF]
    return out


def sheetBase(rom, worlds):
    """A room number (low byte) without entities on the overworld and in the camera's rooms indoors (SHEET_BASE)."""
    from roomEditor import RoomEditor
    used = {r for r in range(256) if RoomEditor(rom, r).entities}
    used |= {r & 0xFF for world in worlds for r in world[1] if RoomEditor(rom, r).entities}
    return next((r for r in range(255, 0, -1) if r not in used), 0xFF)


def addFreeCamera(rom, check_colors=None):
    expandRom(rom)
    # ApplyLinkMotionState (00:17D3) draws no sword when Link is at Y $88 or more (the status bar's rows, in a
    # scroll); the camera shows those rows of the room (he stands there right after a room change upwards)
    assert rom.banks[0][0x17D3:0x17D8] == b"\xF0\x99\xFE\x88\xD0"
    rom.banks[0][0x17D6] = 0xF0
    # the dialog code's reads of wBGOrigin (ExecuteDialog's handlers, bank $1C's box open/close): DLG_ORIGIN
    for bank, addr, low in ((0, 0x2403, 0x2F), (0, 0x240E, 0x2E), (0, 0x24E6, 0x2E), (0, 0x2501, 0x2F),
                            (0, 0x26F1, 0x2E), (0, 0x26FC, 0x2F), (0, 0x2729, 0x2E), (0, 0x2732, 0x2F),
                            (0, 0x277D, 0x2E),
                            (0x1C, 0x0A44, 0x2E), (0x1C, 0x0A52, 0x2F), (0x1C, 0x0AC0, 0x2E), (0x1C, 0x0ACE, 0x2F)):
        assert rom.banks[bank][addr:addr + 3] == bytes([0xFA, low, 0xC1])
        rom.banks[bank][addr + 1] = 0xD9 if low == 0x2E else 0xDA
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
        rom.banks[bank - MAPS_BANK + IMAGES_BANK][index * IMAGE_SIZE:(index + 1) * IMAGE_SIZE] = \
            roomImage(objects, display if display is not None else roomObjects(rom, room), attrs)
        address = 0x4000 + index * ROOM_DATA
        return bank, address & 0xFF, address >> 8
    banks, lows, highs = [], [], []
    overworld_maps = []  # per room: (status bits, the objects of its map) (checkMarks)
    for room in range(256):
        variant = variants[room]
        if variant and variant[1] == 0:  # always the other layout
            where = store(room, variant[2], variant[3])
            overworld_maps.append([(0, variant[3])])
            variants[room] = None
        else:
            objects = RoomEditor(rom, room).getTileArray()
            where = store(room, None, objects)
            overworld_maps.append([(0, objects)])
        banks.append(where[0])
        lows.append(where[1])
        highs.append(where[2])
    # the rooms' other layouts, and when (VarRoom: whose wOverworldRoomStatus, $FF: none; VarMask: its bits)
    var_room, var_mask, var_bank, var_lo, var_hi = [0xFF] * 256, [0] * 256, [0] * 256, [0] * 256, [0] * 256
    for room, variant in enumerate(variants):
        if variant:
            var_room[room], var_mask[room] = variant[0], variant[1]
            var_bank[room], var_lo[room], var_hi[room] = store(room, variant[2], variant[3])
            overworld_maps[room].append((variant[1], variant[3]))
    attr_banks = [_read(rom, ATTR_BANKS[0], ATTR_BANKS[1] + room)[0] for room in range(256)]
    attr_addrs = [int.from_bytes(_read(rom, ATTR_POINTERS[0], ATTR_POINTERS[1] + room * 2, 2), "little") for room in range(256)]
    # indoors: the rooms of the caves, 16 a bank after the overworld's
    indoor_bank = MAPS_BANK + (slot[0] + ROOMS_PER_BANK - 1) // ROOMS_PER_BANK
    world_maps = INDOOR_MAPS + DUNGEON_MAPS + tuple(m for m, _, _ in SIDE_CAVES)  # WORLD 1 on
    attr_maps = INDOOR_MAPS + DUNGEON_MAPS + tuple(a for _, _, a in SIDE_CAVES)  # the maps whose attributes they take
    indoor_slot, slots = [0xFF] * (256 * len(world_maps)), 0
    indoor_anim = [0xFF] * (256 * len(world_maps))
    slot_open = []  # per slot: its room's IndoorOpen (by its first slot, IndoorSlot)
    slot_sprites, indoor_type_slots, slot_mask = bytearray(), bytearray(256), []
    indoor_placed = set()
    indoor_maps = {}  # per room: (status, the objects of its map) (checkMarks)
    sheets_bank = rom.banks[INDOOR_SHEETS_BANK]
    assert not any(sheets_bank), "bank $%02X in use" % INDOOR_SHEETS_BANK
    worlds = [world + (None,) for world in indoorWorlds(rom)] + dungeonWorlds(rom)
    for w, (m, rooms, masks, groups, bg_rows, vtab) in enumerate(worlds):
        if vtab is not None:  # a dungeon's: ToV, ToR (SetCenter copies it to WRAM)
            at = VTAB_ROM - 0x4000 + (w - len(INDOOR_MAPS)) * 0x200
            assert not any(rom.banks[WORLDS_BANK][at:at + 0x200]) and at + 0x200 <= SLOT_TABLE - 0x4000
            rom.banks[WORLDS_BANK][at:at + 0x200] = vtab
        # its rows of the per-room BG table (RoomBg: roomBgPlace; a dungeon's by virtual number)
        bg = bytearray(0x800)
        for r, row in bg_rows.items():
            bg[(r & 0xFF) * 8:(r & 0xFF) * 8 + 8] = row
        bg_nr, at = roomBgPlace(w + 1)
        assert not any(rom.banks[bg_nr][at:at + 0x800]), "bank $%02X in use at $%04X" % (bg_nr, 0x4000 + at)
        rom.banks[bg_nr][at:at + 0x800] = bg
        # the sprite sheets each room loads (as the game, 00:0DFD): the emulator draws a neighbour's entities with
        # them (helper 6, IndoorSheets)
        table = bytearray([0xFF] * 0x400)
        for r in rooms:
            table[(r & 0xFF) * 4:(r & 0xFF) * 4 + 4] = bytes(rom.room_sprite_data_indoor[r - 0x100])
        assert (w + 1) * 0x400 <= 0x3800 and not any(sheets_bank[w * 0x400:w * 0x400 + 0x400])  # (the attribute table is at $7800: ATTR_TABLE)
        sheets_bank[w * 0x400:w * 0x400 + 0x400] = table
        for r, (objs, tiles, attrs) in sorted(rooms.items()):
            indoor_slot[w * 256 + (r & 0xFF)] = slots
            if groups[r] is not None:
                indoor_anim[w * 256 + (r & 0xFF)] = groups[r]
            # one map per combination of the status bits its objects use (bombed walls, opened chests...), in
            # the order of those bits taken together (RoomMap)
            mask = indoorStatusMask(objs, dungeon=vtab is not None)
            bits = [1 << b for b in range(8) if mask >> b & 1]
            assert len(bits) <= 3, "room %03X: too many status objects" % r
            floor = RoomEditor(rom, r).floor_object & 0x0F
            sprites = spriteNeeds(rom, r, indoor_type_slots, indoor_placed)
            for v in range(1 << len(bits)):
                status = sum(bit for n, bit in enumerate(bits) if v >> n & 1)
                shown = indoorStatusObjects(objs, floor, status, dungeon=vtab is not None)
                indoor_maps.setdefault(r, []).append((status, list(shown)))
                tiles, attrs = indoorTiles(rom, attr_maps[w], shown)
                assert slots < 256
                bank, index = indoor_bank + slots // 16, slots % 16
                assert bank < MAPS_END, "the camera's maps run into the next feature's bank"
                data = bytes(tiles) + bytes(attrs) + bytes(shown)
                assert all(b == 0 for b in rom.banks[bank][index * ROOM_DATA:(index + 1) * ROOM_DATA])
                rom.banks[bank][index * ROOM_DATA:(index + 1) * ROOM_DATA] = data
                rom.banks[bank - MAPS_BANK + IMAGES_BANK][index * IMAGE_SIZE:(index + 1) * IMAGE_SIZE] = roomImage(shown, shown, attrs)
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
    assert not any(rom.banks[ROOM_BG_BANK][:0x800])
    bg = roomBgTable(rom, ts_base, ts_keep)
    rom.banks[ROOM_BG_BANK][:0x800] = bg
    blends = rom.banks[BLENDS_BANK]
    assert not any(blends), "bank $%02X in use" % BLENDS_BANK
    def stored(bank, low, high):  # a room's map: store
        data = rom.banks[bank][(low | high << 8) - 0x4000:][:2 * ROOM_W * ROOM_H]
        return data[:ROOM_W * ROOM_H], data[ROOM_W * ROOM_H:]
    blends[:0x200] = blendSlots(bg, {room: [stored(banks[room], lows[room], highs[room])] +
                                     ([stored(var_bank[room], var_lo[room], var_hi[room])] if variants[room] else []) for room in range(256)})
    for w, (m, rooms, masks, groups, bg_rows, vtab) in enumerate(worlds):
        bg_nr, at = roomBgPlace(w + 1)
        assert (w + 2) * 0x200 <= 0x4000
        blends[(w + 1) * 0x200:(w + 2) * 0x200] = blendSlots(rom.banks[bg_nr][at:at + 0x800], {
            vtab[r & 0xFF] if vtab is not None else r & 0xFF: [(tiles, attrs)] for r, (objs, tiles, attrs) in rooms.items()})
    # check colours in the rooms around (spots, chests): their marks (MarkSetup)
    if check_colors:
        checkMarks(rom, check_colors, overworld_maps, worlds, indoor_maps)
    def table(label, values):
        return "%s:\n" % label + "".join("    db   %s\n" % ", ".join("$%02X" % v for v in values[n:n + 16]) for n in range(0, len(values), 16))
    data = "\n"
    assert all(where == (MAPS_BANK + room // ROOMS_PER_BANK, (0x4000 + room % ROOMS_PER_BANK * ROOM_DATA) & 0xFF,
                         (0x4000 + room % ROOMS_PER_BANK * ROOM_DATA) >> 8)
               for room, where in enumerate(zip(banks, lows, highs)))  # (MapAddress)
    assert ROOMS_PER_BANK >= 16  # (RoomAddr: the slots of a bank too)
    addr_consts = "ATTR_TABLE := $%04X\nATTR_BANK := $%02X\n" % (ATTR_TABLE, ATTR_BANK)
    assert all(b < 0x40 and a & 0xFF in (0x00, 0x20, 0x40) for a, b in zip(attr_addrs, attr_banks))
    attr_table = bytes(v for a, b in zip(attr_addrs, attr_banks) for v in (a >> 8, b | (a & 0xFF) << 1))
    rom.patch(ATTR_BANK, ATTR_TABLE - 0x4000, "00" * len(attr_table), attr_table.hex())
    # TsKey: bit 7: a room that keeps an overworld tileset (TilesetPick), with its own (NeedTs never compares those)
    data += table("OpenMask", open_mask) + table("NeedTs", need_ts)
    tables = rom.banks[TABLES_BANK]
    assert not any(tables[:0x200])
    tables[0x000:0x100] = bytes(exitMask(rom, room, variants) for room in range(256))  # EXIT_MASK
    tables[0x100:0x200] = bytes(glide_edge)  # GLIDE_EDGE
    assert not any(rom.banks[ZONE_BANK])
    zones = zoneData(rom, variants, open_mask) if ZONES else bytes([0xFE] * 0x100)
    rom.banks[ZONE_BANK][0:len(zones)] = zones
    assert 0xFF not in keep_anim[::3]
    data += table("KeepAnim", keep_anim + [0xFF])
    data += table("TsKey", [b | 0x80 if k else t for t, b, k in zip(tileset, ts_base, ts_keep)])
    # the overworld's walls, indoors' with the doors (CrossCell: no entity goes through a door into the room next to
    # it, as in the game; the floor between joined rooms it does)
    data += table("WallMask", wallMask(rom, 0x0AD4) + wallMask(rom, 0x0BD4, (0x01, 0x30, 0x60, 0x7C, 0x7D, 0x7E, 0x7F)))
    # Link's borders (BorderCells), overworld and indoors: the walls, and the ground that goes on across a line:
    # shallow and deep water, lava, the currents
    data += table("BorderMask", wallMask(rom, 0x0AD4, BORDER_KEPT) + wallMask(rom, 0x0BD4, BORDER_KEPT))
    data += table("HazardMask", wallMask(rom, 0x0AD4, (0x07, 0x0B)))  # deep water, lava (FreeSides: Walled)
    data += table("SlotOpen", slot_open)
    # KillRooms (MARK_SRC): the camera's indoor rooms whose event is to kill enemies (all, in order, the specials), with
    # the ones that count for it (not ENTITY_OPT1_EXCLUDED_FROM_KILL_ALL, 03:42F1); then 0
    kill_rooms = []
    for w, world in enumerate(worlds):
        for r in sorted(world[1]):
            event = rom.banks[0x14][(r & 0xFF) + (0x100 if r >= 0x200 else 0)]
            if event & 0x1F not in (0x01, 0x06, 0x08):
                # a trap without a fight: every side the camera joins to another room has a shutter (a room with one
                # only ahead, a puzzle's, is none: Link can walk out)
                shut = set(o.type_id - 0xF0 for o in RoomEditor(rom, r).objects if o.type_id is not None and 0xF0 <= o.type_id <= 0xF3)
                sides = [n for n, bit in enumerate((1, 6, 3, 4)) if world[2][r] >> bit & 1]  # (top, bottom, left, right)
                if shut and sides and all(n in shut for n in sides):
                    kill_rooms += [w + 1, r & 0xFF, 0x04, 0x00]
                continue
            enemies = [n for n, e in enumerate(RoomEditor(rom, r).entities) if not rom.banks[0x03][0x02F1 + e[2]] & 0x02]
            # (the game remembers a room's first 8 entities; a miniboss's room goes by its own flag)
            known = event & 0x1F == 0x01 and event & 0xE0 != 0xC0 and all(n < 8 for n in enemies)
            kill_rooms += [w + 1, r & 0xFF, known | (event & 0xE0 in (0x20, 0xC0)) << 1, sum(1 << n for n in enemies) & 0xFF]
    assert not any(rom.banks[WORLDS_BANK][SLOT_TABLE - 0x4000:])
    slot_table = bytes([0xFF] * 0x100) + bytes(indoor_slot)  # (WORLD 0: the overworld, none)
    rom.banks[WORLDS_BANK][SLOT_TABLE - 0x4000:SLOT_TABLE - 0x4000 + len(slot_table)] = slot_table
    anim_list = []  # (world, room, 4 groups: AreaAnimation) of the rooms that need other animated tiles groups, then $FF
    for world, values in enumerate([area_anim] + [indoor_anim[w * 256:w * 256 + 256] for w in range(len(world_maps))]):
        anim_list += [b for room, groups in enumerate(values) if groups != 0xFF for b in (world, room) + groups]
    data += table("AreaAnim", anim_list + [0xFF])
    unplacedTypes(indoor_type_slots, indoor_placed)
    assert not any(rom.banks[SPRITES_BANK][SLOT_SPRITES - 0x4000:])
    rom.banks[SPRITES_BANK][SLOT_SPRITES - 0x4000:SLOT_SPRITES - 0x4000 + len(slot_sprites)] = slot_sprites
    assert not any(tables[0x200:0x300])
    tables[0x200:0x300] = bytes(indoor_type_slots)  # INDOOR_TYPE_SLOTS
    data += table("SlotMask", slot_mask)
    data += table("IndoorMapIds", world_maps)
    data += table("IndoorAttrLo", [indoorAttrAddress(rom, m) & 0xFF for m in attr_maps])
    data += table("IndoorAttrHi", [indoorAttrAddress(rom, m) >> 8 for m in attr_maps])
    data += table("IndoorAttrBank", [indoorAttrBank(m) for m in attr_maps])
    var_rooms = [room for room in range(256) if var_room[room] != 0xFF]
    assert 0xFF not in var_rooms
    # an entity pass's borders (ContextFill): the overworld rooms' edges as the rooms next to them see them
    edges = contextEdges(rom, {room: (var_bank[room], var_lo[room] | var_hi[room] << 8) for room in var_rooms})
    assert not any(rom.banks[EDGES_BANK][0:len(edges)]), "bank $%02X in use" % EDGES_BANK
    rom.banks[EDGES_BANK][0:len(edges)] = edges
    data += table("VarList", [b for room in var_rooms
                              for b in (room, var_room[room], var_mask[room], var_bank[room], var_lo[room], var_hi[room])] + [0xFF])
    # other features' hooks at the end of GetBGAttributesAddressForObject (spot and chest colours): CellSync asks
    # the game for the current room's attributes through CELL_SHIM
    cell_hooks = rom.banks[0x1A][0x2638] == 0xC3
    from patches import spotcolors, chestcolors
    spots = cell_hooks and any(rom.banks[0x1A][spotcolors.HOOK - 0x4000:spotcolors.HOOK - 0x4000 + 4])
    chests = cell_hooks and any(rom.banks[0x1A][chestcolors.HOOK_ADDR - 0x4000:chestcolors.HOOK_ADDR - 0x4000 + 4])
    spot_types = list(spotcolors.spotTypes(check_colors[0] if check_colors else {}))
    cell_types = (spot_types if spots else []) + ([chestcolors.OBJECT_CHEST_CLOSED] if chests else [])
    assert cell_types or not cell_hooks, "free camera: a hook at 1A:6638 the camera does not know"
    cell_types = ", ".join("$%02X" % v for v in [len(cell_types)] + cell_types) if cell_types else "$01, $00"
    if cell_hooks:
        shim = binascii.unhexlify(ASM("""
            ld   h, d
            ld   l, e
            call $6576
            ld   a, $%02X
            ld   [$DE04], a     ; (the hooks' own farcalls come back to bank $1A)
            ret
        """ % BANK, CELL_SHIM))
        assert not any(rom.banks[0x1A][CELL_SHIM - 0x4000:CELL_SHIM - 0x4000 + len(shim)]), "bank 1A space in use"
        rom.banks[0x1A][CELL_SHIM - 0x4000:CELL_SHIM - 0x4000 + len(shim)] = shim
    types = (spot_types if spots else []) + ([chestcolors.OBJECT_CHEST_CLOSED] if chests else [])
    from patches import trees
    mark = binascii.unhexlify(ASM(MARK_SRC % {
        "types": ", ".join("$%02X" % v for v in [len(types)] + types) if types else "$01, $00",
        "grid_lo": "$%02X" % (0xD200 // 8 & 0xFF), "grid_hi": "$%02X" % (0xD200 // 8 >> 8),
        "has_core": tilecolors.HAS_CORE, "fades": trees.FADES, "fade_n": trees.FADE_N,
        "index_hi": "$%02X" % (MARK_INDEX >> 8), "rec_shown": "$%04X" % (0xD000 + 0x50),
        "kill_rooms": ", ".join("$%02X" % v for v in kill_rooms + [0]),
        "edge_pass": ", ".join("$%02X" % v for v in edgePass(rom, OVERWORLD_PHYSICS[1] - 0x4000) + edgePass(rom, INDOOR_PHYSICS[1] - 0x4000))},
        MARK_CODE))
    assert len(mark) <= MARK_LISTS - MARK_CODE, hex(len(mark))
    moving = movingRooms(rom, [(0, room, maps) for room, maps in enumerate(overworld_maps)] + [(w + 1, r, indoor_maps[r]) for w, world in enumerate(worlds) for r in sorted(world[1])])
    sheet_base = sheetBase(rom, worlds)
    from patches import enemydrops
    enemy_bank = rom.banks[enemydrops.ENEMY_BANK]
    if any(enemy_bank):  # (Held: which room an enemy is from)
        assert enemy_bank[enemydrops.HOME_BASE - 0x4000] == 0
        enemy_bank[enemydrops.HOME_BASE - 0x4000] = sheet_base
    actors = binascii.unhexlify(ASM(ACTOR_SRC % {"dungeon_world": DUNGEON_WORLD, "moving": ", ".join("$%02X" % v for v in moving + [0xFF]), "items": typeBits(ITEM_TYPES), "stay": typeBits(STAY_TYPES), "alone": typeBits(ALONE_TYPES)}, 0x4000))
    assert not any(rom.banks[ACTOR_BANK])
    rom.banks[ACTOR_BANK][:len(actors)] = actors
    assert not any(rom.banks[MARK_BANK][MARK_CODE - 0x4000:MARK_LISTS - 0x4000])
    rom.banks[MARK_BANK][MARK_CODE - 0x4000:MARK_CODE - 0x4000 + len(mark)] = mark
    import os
    from patches import sprites
    assert CODE.count("\n;SPRITES_SOURCE\n") == 1
    src = CODE.replace("\n;SPRITES_SOURCE\n", sprites.SOURCE)
    for label in os.environ.get("FC_ABLATE", "").split():
        assert ("\n%s:\n" % label) in src, label
        src = src.replace("\n%s:\n" % label, "\n%s:\n    ret\n" % label)
    code_labels = {}
    code = binascii.unhexlify(ASM(addr_consts + src % {"sheet_base": sheet_base, "map_w": MAP_W, "map_h": MAP_H, "room_data": ROOM_DATA, "bank": BANK, "indoor_bank": indoor_bank, "zone_bank": ZONE_BANK, "zones": int(ZONES), "edges_bank": EDGES_BANK, "sprite_need": SPRITE_NEED, "sprites_bank": SPRITES_BANK, "slot_sprites": SLOT_SPRITES, "type_slots": TYPE_SLOTS, "room_bg_bank": ROOM_BG_BANK, "room_bg_bank2": ROOM_BG_BANK2, "blends_bank": BLENDS_BANK, "slot_table": SLOT_TABLE, "tables_bank": TABLES_BANK,
                                         "cell_hooks": int(cell_hooks), "cell_shim": CELL_SHIM, "mark_code": MARK_CODE, "mark_bank": MARK_BANK, "actor_bank": ACTOR_BANK,
                                         "cell_types": cell_types, "cell_state": "$%04X" % spotcolors.STATE if spots else "NoState", "chest_state": "$%04X" % chestcolors.STATE_ADDR if chests else "NoState", "hostile": hostileTypes(), "shots": typeBits(SHOTS),
                                         "maps_bank": MAPS_BANK, "rooms_per_bank": ROOMS_PER_BANK,
                                         "ow_tiles": OVERWORLD_TILEMAP[1], "ow_tiles_bank": OVERWORLD_TILEMAP[0],
                                         "in_tiles": INDOOR_TILEMAP[1], "in_tiles_bank": INDOOR_TILEMAP[0], "worlds_end": len(world_maps) + 1,
                                         "dungeon_world": DUNGEON_WORLD, "vtab_bank": WORLDS_BANK, "vtab_rom": VTAB_ROM,
                                         "indoor_sheets_bank": INDOOR_SHEETS_BANK,
                                         "advance": hookLabel("ADVANCETRANSITION")} + data, CODE_ADDR,
                                  labels_result=code_labels))
    code_labels = {k.upper(): v for k, v in code_labels.items()}
    trees.setCamera(rom, code_labels)
    bank = rom.banks[BANK]
    end = CODE_ADDR - 0x4000 + len(code)
    if os.environ.get("FC_FREE"):
        print("free camera: %d bytes free in bank $%02X, %d of 256 indoor maps" % (0x4000 - end, BANK, slots))
    assert end <= 0x4000, "free camera: %d bytes too many for bank $%02X" % (end - 0x4000, BANK)
    assert all(b == 0 for b in bank[:end]), "free camera: bank $%02X space in use" % BANK
    bank[CODE_ADDR - 0x4000:end] = code
    at = {name: code_labels[label] for name, label in (("map", "CUTMAP"), ("copy", "CUTCOPY"))}
    cuts = binascii.unhexlify(ASM(CUT_SRC % {
        "bank": "$%02X" % CUTS_BANK, "camera": "$%02X" % BANK, "images": IMAGES_BANK - MAPS_BANK, "room_data": ROOM_DATA,
        "map_lo": "$%02X" % (at["map"] & 0xFF), "map_hi": "$%02X" % (at["map"] >> 8),
        "copy_lo": "$%02X" % (at["copy"] & 0xFF), "copy_hi": "$%02X" % (at["copy"] >> 8)}, 0x4000))
    assert not any(rom.banks[CUTS_BANK])
    rom.banks[CUTS_BANK][:len(cuts)] = cuts

    bounds = binascii.unhexlify(ASM(BOUNDS_CODE, BOUNDS_ADDR))
    assert all(b == 0 for b in rom.banks[2][BOUNDS_ADDR - 0x4000:BOUNDS_ADDR - 0x4000 + len(bounds)])
    rom.banks[2][BOUNDS_ADDR - 0x4000:BOUNDS_ADDR - 0x4000 + len(bounds)] = bounds
    # SpawnNewEntityInRange's end (03:6521 scf; ccf; ret): the new entity (de) takes the SHEET_ROOM of the one that
    # spawned it (bc): a rock keeps its octorok's sprite sheets wherever that one went. What Link's own code makes (his shots,
    # LOOP_KIND $FE) starts in his room: bc is no entity there, and the signs the game takes from "it" (whatever is in memory)
    # sent some shots to the next room, where they were gone (Migrate)
    rom.patch(0x03, 0x2521, "373FC9", ASM("jp $50D6"))
    rom.patch(0x03, 0x10D6, "00" * 48, ASM("""
    NewEntity:
        ld   hl, $C370          ; SHEET_ROOM
        ld   a, [$CE6C]         ; LOOP_KIND
        cp   $FE
        jr   z, .link
        ld   a, b
        and  a
        jr   nz, .link
        ld   a, c
        cp   $10
        jr   nc, .link
        add  hl, bc
        ld   a, [hl]
        ld   l, $70
        add  hl, de
        ld   [hl], a
        and  a                  ; (no carry: a slot was free)
        ret
    .link:
        add  hl, de
        ld   [hl], d            ; 0: the room Link is in
        ld   hl, $C220          ; the signs of X and Y
        add  hl, de
        ld   [hl], d
        ld   l, $30
        add  hl, de
        ld   [hl], d
        and  a
        ret
    """, 0x50D6), fill_nop=True)
    hook = binascii.unhexlify(ASM(HOOK_CODE, HOOK_ADDR))
    assert BOUNDS_ADDR == 0x7D28 and BOUNDS_ADDR + len(bounds) <= HOOK_ADDR  # (LedgeRoomChange calls BoundsEdges)
    assert HOOK_ADDR + len(hook) <= 0x7E00  # (the egg path)
    bounds_labels = {}
    ASM(BOUNDS_CODE, BOUNDS_ADDR, labels_result=bounds_labels)
    bounds_call = {k.upper(): v for k, v in bounds_labels.items()}["FREECAMERABOUNDS"]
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
    """ % bounds_call, 0x6C99), fill_nop=True)
    rom.patch(0x02, 0x3ABD, "CDFE37", ASM("call $%04X" % HOOK_ADDR))  # LoadRoomEntitiesHook
    # The room change's prepare state (02:7AC3) runs ApplyLinkMotionState, the frame's Link update does too: its
    # first part (02:753A) adds Link's draw offsets (swimming: 4 down) twice. A quick room change shows that frame
    # (a dip at the line): the prepare state goes in after that part (00:1797, .skipInitialCall)
    rom.patch(0x02, 0x3AC3, "CD9417", "CD9717")
    transition = hookLabel("ROOMTRANSITIONHOOK")
    ledge = hookLabel("LEDGEROOMCHANGE")  # call LedgeRoomChange / jr c, $6E09 / nop
    rom.patch(0x02, 0x2DFA, "F099FE883809", "CD%02X%02X380A00" % (ledge & 0xFF, ledge >> 8))
    # the wait for the next frame: no halt before its poll for VBlank: a frame that ran on in the frozen display (the overclock) has
    # had its VBlank by then, and would sleep through a whole one more
    rom.patch(0x00, 0x0372, "76", "00")
    # BackupObjectInRAM2 (00:0B2F): WRAM bank 2 has the objects shown of Link's room: nothing that changes in another room goes
    # there (its look at hIsGBC makes way)
    rom.patch(0x00, 0x0B31, "F0FEA7C8" "FAA5DBA7C0" "C5" "F0D9E680200A", ASM("""
        ld   a, [$DBA5]         ; wIsIndoor
        and  a
        ret  nz
        ld   a, [$DD6E]         ; CTX_CODE: another room's pass
        and  a
        ret  nz
        push bc
        ldh  a, [$FFD9]         ; hMultiPurpose2: bit 7
        rla
        jr   c, $0A
    """))
    # RevealObjectUnderObject_trampoline: PotLift (CutAway), if patches/pots.py has not put it there
    if bytes(rom.banks[0][0x2178:0x2183]) == binascii.unhexlify(ASM("ld a, $14\nld [$2100], a\ncall $5526\njp $081D")):
        rom.patch(0x00, 0x2178, ASM("ld a, $14\nld [$2100], a\ncall $5526\njp $081D"),
                  ASM("ld a, e\nld [$C11A], a\nld a, $28\nrst 8\njp $081D"), fill_nop=True)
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
    # Each room shows its own palettes (helper 8): no palettes kept from the room Link came from (rooms entered from
    # some sides: OverworldSpritePaletteIndexData's BG ones never match), no fading to the Mysterious Forest's
    # palettes and back at its edges (21:5318 returns at once: the rooms' own palettes load)
    assert rom.banks[0x21][0x1318:0x131E] == b"\xFA\xA5\xDB\xA7\x20\x24"
    rom.banks[0x21][0x131C] = 0x18
    assert rom.banks[0x21][0x11D6:0x11DB] == b"\x06\x0E\x21\xEE\x52"
    for n in range(14):
        entry = 0x12EE + n * 3
        if rom.banks[0x21][entry + 2] & 0xC0 == 0x80:
            rom.banks[0x21][entry + 1] = 0xFF
    # The entity loop runs entities of neighbour rooms in their room's context (bank $3E FreeCameraLoop)
    rom.patch(0x00, 0x39EE, ASM("ld b, $00\nld c, $0F"), ASM("ld a, $1E\nrst 8\nret"))
    # The "kill all enemies" trigger (02:6008) and effect (02:5D80) count the current room's entities only (the slots
    # hold the neighbour rooms' too): bank $3E KillCountSkip, KillAllSkip (e = 0: it counts)
    rom.patch(0x02, 0x2008, "2130C4097EE602281B", "3E34CF7BA7281D0000")
    rom.patch(0x02, 0x1D80, "2140C3097EE680201F", "3E35CF7BA720210000")
    # The game skips whole frames while it copies a new room's sprite sheets to VRAM (00:02EF: 4 frames after a room
    # change). The emulator draws entities from the ROM's sheets meanwhile (helper 6), so in the camera's rooms only the
    # tileset waits: no stop at a quick room change between rooms with other enemies. The game's own scroll needs the
    # stop, as do the rooms without the camera: the vblank that copies a sheet does not do the draw commands, and the
    # scroll's first columns were lost (bank $3E TilesToWait: l = what to wait for)
    rom.patch(0x00, 0x02F1, "2191FFB6210EC1B6", ASM("""
        ld   a, $3C
        rst  8
        ld   a, l
        and  a
    """), fill_nop=True)
    # Link in the air does not change room (02:6D7C): when the room there is in the view, the quick room change goes
    # on (a jump over the line); else he waits as in the game (bank $3E AirRoomChange: l = 1 goes on). The side is
    # the game's own (e: 0 right, 1 left, 2 up, 3 down), in hMultiPurpose0 (rst 8 changes de; bc is not used after)
    rom.patch(0x02, 0x2D7C, "F0F9A72007FA46C1A7C20C6E", ASM("""
        push de
        ld   a, e
        ldh  [$FFD7], a
        ld   a, $36
        rst  8
        pop  de
        dec  l
        jp   nz, $6E0C
    """))
    flyOverEdges(rom)
    # SkipDisabledEntityDuringRoomTransition: while the room changes the game draws no entity whose sprites are off its
    # screen, those over its top too (in the air, or in Link's hands: Y wraps past 0). Not in the camera's quick change
    # (ACTIVE, not SLOW): the view shows them there (OverSides), they blinked. A room away (the signs) still is
    skip = binascii.unhexlify(ASM("""
    SkipInRoomChange:
        ld   a, [$C124]     ; wRoomTransitionState
        and  a
        ret  z
        push hl
        call $%04X          ; carry: a quick change
        jr   c, .signs
        ldh  a, [$FFEE]     ; hActiveEntityPosX
        dec  a
        cp   $C0
        jr   nc, .skip
        ldh  a, [$FFEC]     ; hActiveEntityVisualPosY
        dec  a
        cp   $88
        jr   nc, .skip
    .signs:
        ld   hl, $C220      ; wEntitiesPosXSignTable, then Y's
        add  hl, bc
        ld   a, [hl]
        set  4, l
        or   [hl]
        jr   z, .return
    .skip:
        pop  af             ; (hl; then the return address in hl: back to the caller's caller)
    .return:
        pop  hl
        ret
    """ % QUICK_FLAG_ADDR, 0x3D57))
    assert len(skip) <= 40
    rom.patch(0x00, 0x3D57, "E5FA24C1A7281FF0EE3DFEC03017F0EC3DFE8830102120C2097EA720082130C2097EA72801F1E1C9", skip.hex(), fill_nop=True)
    quick = binascii.unhexlify(ASM("""
        ld   hl, $DD46      ; ACTIVE (2 in a room change)
        ld   a, [$DD30]     ; SLOW (1: the game's own scroll)
        add  a, a
        cp   [hl]
        ret
    """, QUICK_FLAG_ADDR))
    assert len(quick) == 9 and not any(rom.banks[0][0x0D80:0x0D8B]), "bank 0 space in use"
    rom.banks[0][0x0D80:0x0D8B] = b"\x18\x09" + quick  # (the tileset's code runs through here: jr over it)
    # What Link carries is thrown as soon as a room change runs (14:5347). Not by the camera's quick one (HeldThrow): it goes
    # on with him (ConvertEntities). The game's own scroll drops it, as ever (SLOW; the camera off). nz: throw it
    held = binascii.unhexlify(ASM("""
    HeldThrow:
        ld   a, [$C124]     ; wRoomTransitionState
        and  a
        ret  z
        ld   a, [$DD46]     ; ACTIVE
        and  a
        jr   z, .throw
        ld   a, [$DD30]     ; SLOW
        and  a
        ret                 ; (z: a quick change, or not known yet)
    .throw:
        inc  a
        ret
    """, HELD_ADDR))
    assert not any(rom.banks[0x14][HELD_ADDR - 0x4000:HELD_ADDR - 0x4000 + len(held)]) and HELD_ADDR + len(held) <= 0x7F80, "bank $14 space in use"
    rom.banks[0x14][HELD_ADDR - 0x4000:HELD_ADDR - 0x4000 + len(held)] = held
    rom.patch(0x14, 0x1347, "FA24C1A7", ASM("call $%04X" % HELD_ADDR), fill_nop=True)
    # Transient effects (smoke, poofs) an entity of another room makes are in that room's coordinates: AddTranscientVfx
    # (rewritten smaller) notes the room in VFX_CODE ($DF00, 16 bytes), VfxRender has the camera show
    # their sprites there (bank $3E VfxEnd), like that entity's
    rom.patch(0x00, 0x0CC7, "F51E0F16002110C5197EA728181D7BFEFF20F221C0C5357EFEFF20053E0FEAC0C5FAC0C55FF12110C51977"
                            "F0D82140C51977F0D72130C519772120C519360FC9", ASM("""
    AddTranscientVfx:
        push af
        ld   de, $000F
        ld   hl, $C51F          ; the last free one
    .find:
        ld   a, [hl]
        and  a
        jr   z, .found
        dec  hl
        dec  e
        bit  7, e
        jr   z, .find
        ld   hl, $C5C0          ; none: the next one in turn (wC5C0)
        dec  [hl]
        ld   a, [hl]
        and  $0F
        ld   [hl], a
        ld   e, a
        add  a, $10
        ld   l, a
    .found:                     ; hl = wTranscientVfxTypeTable + e
        pop  af
        ld   [hl], a
        ld   a, [$DD6E]         ; CTX_CODE (0: the current room's)
        ld   h, $DF
        res  4, l
        ld   [hl], a            ; VFX_CODE ($DF00 + e)
        ld   h, $C5
        set  4, l
        set  5, l
        ldh  a, [$FFD7]
        ld   [hl], a            ; X ($C530 + e)
        set  6, l
        res  5, l
        res  4, l
        ldh  a, [$FFD8]
        ld   [hl], a            ; Y ($C540 + e)
        res  6, l
        set  5, l
        ld   [hl], $0F          ; its countdown ($C520 + e): hl and de as the game's
        ret
    """, 0x0CC7))
    # The core takes the rooms' colours at SCX writes (per-room BG): the VBlank handler writes it first thing
    # (core.py scrollInVBlank), before the game copies its colours (a fade's step): SCX again after that copy, so
    # the frame's top lines get them too. In bytes of 00:06FA-07AE nothing runs (aesthetics.py
    # allowColorDungeonSpritesEverywhere: its entries are $0738 and $073E)
    rom.patch(0x00, 0x0728, "00" * 10, ASM("""
        call $081D              ; ReloadSavedBank (what the handler did here)
        ldh  a, [$FF43]
        ldh  [$FF43], a
        jp   $0569
    """, 0x0728))
    rom.patch(0x00, 0x0563, "FAAFDBEA0021", "C32807000000")
    # LoadRoomTilemap's end (jpsb UpdateMinimapEntranceArrowAndReturn): that, and KeptDraw (bank $3E rst 8 $43)
    rom.patch(0x00, 0x30EC, "3E01EA0021C3EA6D", ASM("ld a, $43\nrst 8\nret"), fill_nop=True)
    # VfxRender, in the bytes after patches/core.py's frame counter: RenderTranscientVfx for the effect loop (02:54F4)
    rom.patch(0x00, 0x00B7, "00" * (0xCC - 0xB7), ASM("""
        ld   hl, $C3C0
        ld   d, [hl]            ; where its sprites start (wOAMNextAvailableSlot)
        push de
        call $5567              ; RenderTranscientVfx
        pop  de
        ld   hl, $DF00          ; VFX_CODE
        add  hl, bc
        ld   a, [hl]
        and  a
        ret  z                  ; the current room's
        ld   b, d
        ld   a, $37             ; VfxEnd (bank $3E rst 8 $37)
        rst  8
        ret
    """, 0x00B7))
    rom.patch(0x02, 0x14F4, "CD6755", "CDB700")
    # The key drop effect spawns its drop only when the room has none yet (bank $3E KeyDropOnce: the camera keeps a
    # room's entities when Link steps out and back, where the game drops them)
    # ld a, $38 / rst 8 / ld a, e / and a / ret z / push bc / jr $5438 (SpawnNewEntity, a = the entity)
    rom.patch(0x02, 0x1425, "C5F0F7FEFF3E30280AF0F7FE0A3E3038023E3C", "3E38CF7BA7C8C5180A" + "00" * 10)
    import patches.controls
    patches.controls.addFarCall37(rom)  # (bank $3E's stubs reach the camera's bank with it)
    addFreeCameraSprites(rom)
    return CODE_ADDR
