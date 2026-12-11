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
        animated = {r: sum(1 << (t - 0x6C) for t, a in zip(rooms[r][1], rooms[r][2]) if 0x6C <= t <= 0x6F and not a & 0x08) for r in rooms}
        def fits(shown, r):
            return palette(shown) == palette(r) and effective(r) is not None and effective(r) == effective(shown) \
                and not (animated[r] & ~same(animation[shown], animation[r]))
        masks = {}
        for r in rooms:
            x, y = r & 0x0F, (r >> 4) & 0x0F
            mask = 0
            for bit, index in enumerate((0, 1, 2, 3, 5, 6, 7, 8)):
                nx, ny = x + index % 3 - 1, y + index // 3 - 1
                n = (r & 0xF00) + ny * 16 + nx
                if 0 <= nx < 16 and 0 <= ny < 16 and n in rooms and fits(r, n) and fits(n, r):
                    mask |= 1 << bit
            masks[r] = mask
        worlds.append((m, rooms, masks))
    return worlds


TILESET_TABLE = (0x20, 0x6E73)  # OverworldTilesetsTable: per 2x2 rooms
PALETTE_MAP = (0x21, 0x42EF)  # OverworldPaletteMap: per room
ANIMATED_TILES = (0x2C, 0x6A00)  # AnimatedTiles (CGB bank): 4 frames of 4 tiles ($100) per group
ANIMATED_PAGES = {0x0B: 0, 0x02: 1, 0x03: 2, 0x04: 3, 0x05: 4, 0x06: 5, 0x08: 6, 0x09: 7, 0x0A: 8, 0x0C: 9,
                  0x0F: 10, 0x0D: 11, 0x0E: 12, 0x10: 13}  # animated tiles group -> its page
TILESET_KEEP, TILESET_CAMERA_SHOP = 0x0F, 0x1A


def roomTileset(rom, room):
    """The tileset the game loads for an overworld room (TILESET_KEEP: it keeps the one it has)."""
    r = 0x08 if room == 0x07 else room  # the game's hack for the room right of the Egg
    tileset = _read(rom, TILESET_TABLE[0], TILESET_TABLE[1] + (((r >> 2) & 0xF8) | ((r >> 1) & 0x07)))[0]
    if tileset == TILESET_CAMERA_SHOP and room != 0x37:
        tileset = TILESET_KEEP
    return tileset


def roomKeys(rom, variants):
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
    tileset = [roomTileset(rom, room) for room in range(256)]
    animation = [RoomEditor(rom, room).animation_id for room in range(256)]
    animated = []  # animated tiles ($6C-$6F of VRAM bank 0) a room uses
    for room in range(256):
        tiles, attrs = roomTiles(rom, room)
        if variants[room]:  # its other layout too
            more = roomTiles(rom, room, variants[room][2])
            tiles, attrs = tiles + more[0], attrs + more[1]
        animated.append(sum(1 << (t - 0x6C) for t in set(t for t, a in zip(tiles, attrs) if 0x6C <= t <= 0x6F and not a & 0x08)))
    def fits(shown, room):  # room shown with the tiles and palettes of room shown
        return palette[room] == palette[shown] and not (animated[room] & ~same(animation[shown], animation[room]))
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
    return open_mask, need_ts, tileset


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
WORLD     := $DDAF         ; 0: the overworld, 1-4: the caves of IndoorMapIds (their rooms: IndoorOpen, IndoorSlot)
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
TILE_PTR  := $DDAA          ; 2 bytes
ATTR_PTR  := $DDAC          ; 2 bytes
WINROOMS  := $DDC0          ; 9 bytes: the window's rooms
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
    ld   a, [$DB95]         ; world gameplay only (other screens keep the scroll they have)
    cp   $0B
    ret  nz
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
    call QuickRoomChange
    jp   ApplyLocked

.noTransition:
    ld   a, [ACTIVE]
    and  a
    jr   z, .start
    cp   $02
    jr   nz, .active
    ld   a, [SLOW]
    and  a
    jr   z, .quickDone
    call CameraReset        ; the game changed room its own way (a room that does not fit in the view): start over
    jr   .start
.quickDone:
    call LockedCamera       ; the room change is done: the view stays where it was, from the new room's origin
    jr   .active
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
    ld   a, ROOM_W
    ld   [ROOM_X0], a
    ld   [DRAWN_L], a
    add  a, ROOM_W - 1
    ld   [DRAWN_R], a
    ld   a, ROOM_H
    ld   [ROOM_Y0], a
    ld   [DRAWN_T], a
    add  a, ROOM_H - 1
    ld   [DRAWN_B], a
.active:
    ld   a, $01
    ld   [ACTIVE], a
    call MoveCamera
    call ApplyCamera
    jp   Neighbours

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
    ld   a, [$C146]         ; wIsLinkInTheAir: a jump off a ledge lands where the game's own scroll takes him
    and  a
    jr   nz, .slow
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
    ld   a, $01
    ld   [SLOW], a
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
    jp   ConvertEntities

RoomStep:                   ; the room next door: right, left, up, down
    db   $01, $FF, $F0, $10
RoomStepIndex:              ; its window index
    db   5, 3, 1, 7
QuickCamRange:              ; the camera byte and its range (+$80) that works: right >= 32, left <= -33, up <= -1, down >= 0
    db   LOW(CAM_X), $80 + 32, $FF, 0
    db   LOW(CAM_X), $00, $80 - 33, 0
    db   LOW(CAM_Y), $00, $80 - 1, 0
    db   LOW(CAM_Y), $80, $FF, 0
QuickRoomChangeTable:
    db   $96, $FC, 256 - (160 - 4), 0      ; right
    db   $96, $04, 160 - 4, 0              ; left
    db   $97, $04, 128 - 4, 0              ; up
    db   $97, $FC, 256 - (128 - 4), 0      ; down

ApplyLocked:
    call LockedCamera
    jp   ApplyCamera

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
    jr   nz, ApplyLocked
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
    ; target X = Link X - 80, Y = Link Y - 72 (0 on a side without a room that fits in the view)
    ldh  a, [$FF98]
    sub  80
    ld   de, (3 << 8) | 5   ; window index of the room on the left, on the right
    call Target
    ld   [TX], a
    ldh  a, [$FF99]
    sub  72
    ld   de, (1 << 8) | 7   ; up, down
    call Target
    ld   [TY], a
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
    ; a column was drawn (or not): the rows wait for the next frame
    ld   a, [OLD_Y]
    ld   [CAM_Y], a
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
    ld   a, d
    call DrawRow
    jr   nc, .rowFailed
    jr   .rowDone
.topSame:
    ld   a, [DRAWN_B]
    cp   e
    jr   nc, .rowDone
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
SHADOWS   := $D000          ; WRAM bank 7: 16 entries of 64 bytes
OAM_SNAP  := $D400          ; WRAM bank 7: wDynamicOAMBuffer before a shadow runs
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
    ld   hl, AttrLo
    add  hl, bc
    ld   e, [hl]
    ld   hl, AttrHi
    add  hl, bc
    ld   d, [hl]
    ld   hl, AttrBank
    add  hl, bc
    ld   a, [hl]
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
    ld   a, $07
    ldh  [$FF70], a
    ld   hl, SHADOWS + 8    ; status (wEntitiesStatusTable = table 8)
    ld   de, 64
    ld   c, 16
.clear:
    ld   [hl], $00
    add  hl, de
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
    ld   a, $07
    ldh  [$FF70], a
    ld   a, l
    add  a, 8
    ld   e, a
    ld   d, h
    ld   a, [de]            ; status
    and  a
    jr   z, .shadowFree
    ld   b, a
    ld   a, l
    add  a, 30
    ld   e, a
    ld   a, [de]
    ld   c, a               ; room
    ld   a, l
    add  a, 26
    ld   e, a
    ld   a, [de]
    ld   b, a               ; type
    ld   d, [hl]            ; X
    inc  hl
    ld   e, [hl]            ; Y
    dec  hl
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
    ld   a, $01
    ldh  [$FF70], a
.shadowNext:
    ld   a, [SH_ENTRY]
    add  a, 4
    cp   16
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
    ld   hl, $37FE          ; LoadRoomEntities
    call CallBank0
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

; Slot a -> a free shadow (or gone when there is none); the slot becomes free
SlotToShadow:
    ld   c, a
    ld   b, $00
    call FreeShadow
    jr   nc, .clear
    ; hl = shadow entry: copy the 48 tables
    ld   a, [HELPERS]
    and  a
    jr   z, .rom
    ld   a, c
    ld   [PARAMS], a
    ld   a, $C2
    ld   [PARAMS + 1], a
    ld   a, l
    ld   [PARAMS + 2], a
    ld   a, h
    ld   [PARAMS + 3], a
    ld   a, $07
    ld   de, $3001          ; 48 rows of 1
    ld   b, $10             ; strides 16, 1
    call CopyTables
    jr   .clear
.rom:
    ld   de, $C200
    ld   a, e
    add  a, c
    ld   e, a
    ld   a, $07
    ldh  [$FF70], a
    ld   b, 48
.copy:
    ld   a, [de]
    ld   [hl+], a
    ld   a, e
    add  a, $10
    ld   e, a
    jr   nc, .noCarry
    inc  d
.noCarry:
    dec  b
    jr   nz, .copy
    ld   a, $01
    ldh  [$FF70], a
.clear:
    ld   b, $00
    ld   hl, $C280
    add  hl, bc
    ld   [hl], b
    ret

; hl = a free shadow entry, carry. No carry: none.
FreeShadow:
    ld   a, $07
    ldh  [$FF70], a
    ld   hl, SHADOWS
    ld   de, 64
    push bc
    ld   c, 16
.find:
    push hl
    ld   a, l
    add  a, 8
    ld   l, a
    ld   a, [hl]
    pop  hl
    and  a
    jr   z, .found
    add  hl, de
    dec  c
    jr   nz, .find
    pop  bc
    ld   a, $01
    ldh  [$FF70], a
    and  a
    ret
.found:
    pop  bc
    ld   a, $01
    ldh  [$FF70], a
    scf
    ret

; The emulator's copy command between a slot's 48 tables and a shadow: PARAMS 0-3 = source, destination; d rows
; of e bytes; b = $10: slot -> shadow, $01: shadow -> slot; a = the shadow's WRAM bank.
CopyTables:
    push af
    ld   a, e
    ld   [PARAMS + 4], a
    ld   a, d
    ld   [PARAMS + 5], a
    ld   a, b
    cp   $10
    jr   nz, .toSlot
    ld   [PARAMS + 6], a    ; slot -> shadow: source stride 16, destination 1, destination bank
    ld   a, $01
    ld   [PARAMS + 7], a
    xor  a
    ld   [PARAMS + 8], a
    pop  af
    ld   [PARAMS + 9], a
    jr   .go
.toSlot:
    ld   a, $01             ; shadow -> slot: source stride 1, destination 16, source bank
    ld   [PARAMS + 6], a
    ld   a, $10
    ld   [PARAMS + 7], a
    xor  a
    ld   [PARAMS + 9], a
    pop  af
    ld   [PARAMS + 8], a
.go:
    ld   a, $02
    ldh  [$FF7F], a
    ret

; Shadow entry hl -> slot c (the shadow becomes free)
ShadowToSlot:
    ld   a, [HELPERS]
    and  a
    jr   z, .rom
    ld   a, l
    ld   [PARAMS], a
    ld   a, h
    ld   [PARAMS + 1], a
    ld   a, c
    ld   [PARAMS + 2], a
    ld   a, $C2
    ld   [PARAMS + 3], a
    ld   a, $07
    ld   de, $3001
    ld   b, $01
    push hl
    call CopyTables
    pop  hl
    ld   a, $07
    ldh  [$FF70], a
    ld   a, l
    add  a, 8
    ld   l, a
    ld   [hl], $00          ; the shadow is free
    ld   a, $01
    ldh  [$FF70], a
    ret
.rom:
    ld   de, $C200
    ld   a, e
    add  a, c
    ld   e, a
    ld   a, $07
    ldh  [$FF70], a
    push hl
    ld   b, 48
.copy:
    ld   a, [hl+]
    ld   [de], a
    ld   a, e
    add  a, $10
    ld   e, a
    jr   nc, .noCarry
    inc  d
.noCarry:
    dec  b
    jr   nz, .copy
    pop  hl
    ld   a, l
    add  a, 8
    ld   l, a
    ld   [hl], $00          ; the shadow is free
    ld   a, $01
    ldh  [$FF70], a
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

; hl = shadow entry SH_ENTRY
ShadowEntry:
    ld   a, [SH_ENTRY]
    ld   l, a
    ld   h, $00
    add  hl, hl
    add  hl, hl
    add  hl, hl
    add  hl, hl
    add  hl, hl
    add  hl, hl
    ld   de, SHADOWS
    add  hl, de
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
    call LoopPass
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
.done:
    jp   RestoreHome
.all:
    ld   a, $FF
    ld   [LOOP_ROOM], a
    jp   LoopPass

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
    call AnimateSlot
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
    call AnimateSlot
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
    ld   a, [SH_DX]         ; Link: -160 per room to the right
    call Times160
    ld   [CTX_DX], a
    ld   b, a
    ldh  a, [$FF98]
    sub  b
    ldh  [$FF98], a
    ldh  a, [$FF9F]
    sub  b
    ldh  [$FF9F], a
    ld   a, [SH_DY]
    call Times128
    ld   [CTX_DY], a
    ld   b, a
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

    ; the shadows of far rooms are dropped
    xor  a
.shadows:
    ld   [SH_ENTRY], a
    call ShadowEntry
    ld   a, $07
    ldh  [$FF70], a
    push hl
    ld   de, 8
    add  hl, de
    ld   b, [hl]
    ld   de, 30 - 8
    add  hl, de
    ld   c, [hl]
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
    ld   a, $07
    ldh  [$FF70], a
    ld   de, 8
    add  hl, de
    ld   [hl], $00
    ld   a, $01
    ldh  [$FF70], a
.shadowNext:
    ld   a, [SH_ENTRY]
    inc  a
    cp   16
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
; VarRoom/VarMask from the build). Changes bc, hl.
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
    ld   hl, VarRoom
    add  hl, bc
    ld   a, [hl]
    cp   $FF
    jr   z, .normal
    ld   e, a
    ld   d, HIGH($D800)
    ld   a, [de]
    ld   hl, VarMask
    add  hl, bc
    and  [hl]
    jr   z, .normal
    ld   hl, VarLo
    add  hl, bc
    ld   e, [hl]
    ld   hl, VarHi
    add  hl, bc
    ld   d, [hl]
    ld   hl, VarBank
    add  hl, bc
    ld   a, [hl]
    ret
.normal:
    ld   hl, MapLo
    add  hl, bc
    ld   e, [hl]
    ld   hl, MapHi
    add  hl, bc
    ld   d, [hl]
    ld   hl, MapBank
    add  hl, bc
    ld   a, [hl]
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
    ld   hl, IndoorOpen     ; indoors: IndoorOpen of its world (the tilesets are in it)
    dec  a
    add  a, h
    ld   h, a
    add  hl, de
    ld   a, [hl]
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
    ld   e, a
    ld   d, $00
    ld   a, [WORLD]
    and  a
    jr   nz, .indoor
    ld   hl, TYPE_SLOTS
    add  hl, de
    ld   b, [hl]            ; its slots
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
    jp   SetCenter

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
    ; the sprites of other rooms' entities: offsets of their rooms, 16 bits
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
    call Bias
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
# the bottom and right edges are 9 pixels further, so a room change keeps Link where he is (see QuickRoomChange).
# Bank 2 is free from $7CA1: $7D00 quick lift stub (patches/controls.py, 40 bytes), $7E00 egg path, $7F00 lost woods
BOUNDS_ADDR = 0x7D30  # bank 2, free (after the quick lift stub)
HOOK_ADDR = 0x7D80    # bank 2, free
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
    ld   b, $8D
.noRoomBelow:
    ld   a, [$DD24 + 5]     ; the room to the right?
    and  a
    jr   z, .check
    ld   c, $A5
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
"""


SPRITE_NEED = 0x7B00
TYPE_SLOTS = 0x7F00


def spriteNeeds(rom, room, type_slots):
    """The sprite sheet each of the 4 slots needs for the entities of an overworld room ($FF: no entity uses it), as
    aesthetics.updateSpriteData works them out; type_slots[type] gets the slots each entity type uses."""
    import entityData
    from roomEditor import RoomEditor
    r = RoomEditor(rom, room)
    values = [None] * 4
    for x, y, entity in r.entities:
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
    data = b"".join(spriteNeeds(rom, room, type_slots) for room in range(256))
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
    indoor_open, indoor_slot, slots = [0] * 1024, [0xFF] * 1024, 0
    slot_sprites, indoor_type_slots, slot_mask = bytearray(), bytearray(256), []
    for w, (m, rooms, masks) in enumerate(indoorWorlds(rom)):
        for r, (objs, tiles, attrs) in sorted(rooms.items()):
            indoor_slot[w * 256 + (r & 0xFF)] = slots
            indoor_open[w * 256 + (r & 0xFF)] = masks[r]
            # one map per combination of the status bits its objects use (bombed walls, opened chests...), in
            # the order of those bits taken together (RoomMap)
            mask = indoorStatusMask(objs)
            bits = [1 << b for b in range(8) if mask >> b & 1]
            assert len(bits) <= 3, "room %03X: too many status objects" % r
            floor = RoomEditor(rom, r).floor_object & 0x0F
            sprites = spriteNeeds(rom, r, indoor_type_slots)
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
                slots += 1
    open_mask, need_ts, tileset = roomKeys(rom, variants)
    def table(label, values):
        return "%s:\n" % label + "".join("    db   %s\n" % ", ".join("$%02X" % v for v in values[n:n + 16]) for n in range(0, len(values), 16))
    data = "\n" + table("ObjTiles", _read(rom, OVERWORLD_TILEMAP[0], OVERWORLD_TILEMAP[1], 0x400))
    data += table("MapBank", banks) + table("MapLo", lows) + table("MapHi", highs)
    data += table("AttrBank", attr_banks) + table("AttrLo", [a & 0xFF for a in attr_addrs]) + table("AttrHi", [a >> 8 for a in attr_addrs])
    data += table("OpenMask", open_mask) + table("NeedTs", need_ts) + table("TsKey", tileset)
    data += table("IndoorObjTiles", _read(rom, INDOOR_TILEMAP[0], INDOOR_TILEMAP[1], 0x400))
    data += table("IndoorOpen", indoor_open) + table("IndoorSlot", indoor_slot)
    data += table("SlotSprites", slot_sprites) + table("IndoorTypeSlots", indoor_type_slots)
    data += table("SlotMask", slot_mask)
    data += table("IndoorMapIds", INDOOR_MAPS)
    data += table("IndoorAttrLo", [indoorAttrAddress(rom, m) & 0xFF for m in INDOOR_MAPS])
    data += table("IndoorAttrHi", [indoorAttrAddress(rom, m) >> 8 for m in INDOOR_MAPS])
    data += "SlotAddr:\n" + "".join("    dw   $%04X\n" % (0x4000 + n * ROOM_DATA) for n in range(16))
    data += table("VarRoom", var_room) + table("VarMask", var_mask)
    data += table("VarBank", var_bank) + table("VarLo", var_lo) + table("VarHi", var_hi)
    import os
    src = CODE
    for label in os.environ.get("FC_ABLATE", "").split():
        assert ("\n%s:\n" % label) in src, label
        src = src.replace("\n%s:\n" % label, "\n%s:\n    ret\n" % label)
    code = binascii.unhexlify(ASM(src % {"map_w": MAP_W, "map_h": MAP_H, "bank": BANK, "indoor_bank": indoor_bank} + data, CODE_ADDR))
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
    # The entity loop runs entities of neighbour rooms in their room's context (bank $3E FreeCameraLoop)
    rom.patch(0x00, 0x39EE, ASM("ld b, $00\nld c, $0F"), ASM("ld a, $1E\nrst 8\nret"))
    addFreeCameraSprites(rom)
    return CODE_ADDR
