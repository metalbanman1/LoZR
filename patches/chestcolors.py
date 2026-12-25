import binascii
from assembler import ASM
from roomEditor import RoomEditor
from roomInfo import RoomInfo
from locations.items import *

# "Chests match contents": a closed chest's color shows what kind of item it holds.
#   important items (and traps) gold, keys blue, everything else the normal chest colors.
#
# On GBC each 8x8 background tile takes one of 8 background palettes. For each colored chest we pick a palette that
# nothing else uses (in the whole dungeon, or around the room outside), give the chest's tiles that palette, and set
# its colors when the chest is drawn. Opened chests are another object, so they get their normal colors back.
# With the LoZR core the chest's tiles have colors of their own instead (patches/tilecolors.py), in every room.

HOOK_ADDR = 0x7800  # bank 1A, free space
# The background palettes the status bar's tiles use, everywhere (the window's attributes): a palette recolored for
# a chest or a spot (patches/spotcolors.py) must never be one of them, or the hearts and the bar change color too
HUD_PALETTES = {1, 2}
HOOK_SIZE = 0x800
WRAM_ATTR_BUFFER = 0xDD70  # 4 bytes, unused WRAM
STATE_ADDR = 0xDD74  # $80|palette, map key, room, normal palette, color set (unused WRAM)
COPY_ADDR = 0x7F00  # bank 21, free space

OBJECT_CHEST_CLOSED = 0xA0
KEY_OVERWORLD = 0xFE  # table key for overworld rooms (indoor rooms use the map id)

CATEGORY_MAJOR = 0
CATEGORY_KEY = 1
# Colors 0-2 of the chest palette for each category (color 3, the outline, comes from the chest's normal palette)
CATEGORY_COLORS = {
    CATEGORY_MAJOR: ((31, 29, 15), (31, 19, 0), (17, 8, 0)),   # gold
    CATEGORY_KEY: ((21, 27, 31), (5, 13, 31), (1, 4, 15)),     # blue
}

JUNK = {
    RUPEES_1, RUPEES_5, RUPEES_20, RUPEES_50, RUPEES_100, RUPEES_200, RUPEES_500, MAX_RUPEES, SEASHELL, MESSAGE, GEL,
    HEART_PIECE, HEART_CONTAINER, BAD_HEART_CONTAINER, MEDICINE, RED_TUNIC, BLUE_TUNIC,
    ARROWS_10, SINGLE_ARROW, MAX_ARROWS_UPGRADE, MAX_BOMBS_UPGRADE, MAX_POWDER_UPGRADE,
}


def category(item):
    if item is None:
        return None
    if item.startswith("KEY") or item.startswith("NIGHTMARE_KEY"):
        return CATEGORY_KEY
    if item == MINUS_DROP:  # (patches/traps.py rollMinusDrops: one that looks like junk where it has to)
        return None
    if item in MINUS_ITEMS:  # (as what it looks like)
        item = {"BOMBS": BOMB, "ARROWS": ARROWS_10, "POWDER": MAGIC_POWDER, "HEARTS": HEART_PIECE}[MINUS_ITEMS[item][0]]
    if item in JUNK or item.startswith(("MAP", "COMPASS", "STONE_BEAK")):
        return None
    return CATEGORY_MAJOR  # important items, and traps (they pretend to be important)


def _roomMaps(rom):
    """Map id of every indoor room (as mapexport.py works it out), and the position of dungeon rooms on their map."""
    maps = {}
    positions = {}
    for n in range(0x100, 0x316):
        if n == 0x2FF:
            continue
        for warp in RoomEditor(rom, n).getWarps():
            if warp.warp_type > 0 and warp.room >= 0x100:
                maps[warp.room] = warp.map_nr
    for room in range(0x100):
        for warp in RoomEditor(rom, room).getWarps():
            if warp.warp_type > 0 and warp.room >= 0x100:
                maps[warp.room] = warp.map_nr
    for n in (0, 1, 2, 3, 4, 5, 6, 7, 8, 10, 11):
        addr = 0x0220 + n * 8 * 8
        for i in range(64):
            room = rom.banks[0x14][addr + i] + 0x100
            if n > 5:
                room += 0x100
            if n == 11:
                room += 0x100
            if room == 0x2FE:
                continue
            maps[room] = 0xFF if n == 11 else n
            positions[room] = (n, i % 8, i // 8)
    def alias(room, source):
        # the room is on its source room's map; with shuffled entrances only one of them may be known (by its warp)
        map_id = maps.get(source, maps.get(room))
        if map_id is not None:
            maps[room] = map_id
            maps.setdefault(source, map_id)

    # Rooms that no warp or map layout names (from mapexport.py)
    maps[0x15d] = 1  # Empty unused D2 room
    maps[0x17e] = 3  # Empty unused D4 room
    maps[0x17f] = 3  # Empty unused D4 room
    maps[0x1ad] = 4  # Empty unused D5 room
    maps[0x1ae] = 4  # Empty unused D5 room
    maps[0x1af] = 4  # Empty unused D5 room
    maps[0x1de] = 5  # Empty unused D6 room
    maps[0x1df] = 5  # Empty unused D6 room
    alias(0x1e4, 0x1F4)  # Rooster cave
    alias(0x1e6, 0x1E5)  # Swimming connector cave to mad batter
    alias(0x1e8, 0x1F9)  # Desert heartpiece cave
    alias(0x1e9, 0x1EA)  # D4 connector cave
    alias(0x1f8, 0x1F9)  # Desert heartpiece cave
    alias(0x1ed, 0x1EE)  # Unused fireball cave
    maps[0x1fc] = 0x0A  # Unused beta cave
    maps[0x22f] = 6  # Empty unused D7 room
    maps[0x233] = 7  # Empty unused D8 room
    maps[0x236] = 7  # Empty unused D8 room
    alias(0x26c, 0x28F)  # Unused armos temple room
    alias(0x26d, 0x28F)  # Unused armos temple room
    alias(0x26e, 0x28F)  # Unused armos temple room
    alias(0x26f, 0x28F)  # Final armos temple room
    alias(0x277, 0x27A)  # Unused bird key cave
    alias(0x278, 0x27A)  # Unused bird key cave
    alias(0x279, 0x27A)  # Unused bird key cave
    alias(0x27f, 0x28F)  # Armos miniboss
    alias(0x29e, 0x29F)  # Unused inside house
    maps[0x2be] = 0x13  # Dream shrine
    maps[0x2bf] = 0x13  # Dream shrine
    maps[0x2ce] = 0x13  # Dream shrine
    maps[0x2cf] = 0x13  # Dream shrine
    maps[0x2c0] = 0x11  # Catfish maw dive cave
    maps[0x2c1] = 0x11  # Catfish maw dive cave
    maps[0x2c4] = 0x14  # Unused castle connector
    maps[0x2c6] = 0x14  # Castle interior
    maps[0x2d2] = 0x14  # Castle interior
    maps[0x2d4] = 0x14  # Unused castle connector
    alias(0x2d8, 0x2C8)  # Richard cave
    alias(0x2dc, 0x2DB)  # Right side of animal house
    alias(0x2e0, 0x2F0)  # Moblin cave
    alias(0x2e1, 0x2F0)  # Moblin cave
    alias(0x2e2, 0x2F0)  # Moblin cave
    alias(0x2e4, 0x2F4)  # Boots&bomb cave
    alias(0x2e5, 0x2F4)  # Boots&bomb cave
    maps[0x2f5] = 0x0F  # Fisherman under the bridge
    return maps, positions


def attributeTable(rom, room, map_id):
    """The bank and address of the room's object attributes, as the game picks them (GetBGAttributesAddressForObject,
    1A:6576; roomInfo.py gets some caves wrong)."""
    def pointer(offset):
        return rom.banks[0x1A][offset] | (rom.banks[0x1A][offset + 1] << 8)
    if room < 0x100:
        return rom.banks[0x1A][0x2476 + room], pointer(0x1E76 + room * 2)
    map_id = map_id or 0
    if map_id == 0xFF:
        return 0x23, 0x6000
    low = room & 0xFF
    if map_id <= 8:
        return 0x23, pointer(0x2076 + map_id * 2)
    offset = map_id * 2
    if (map_id == 0x0A and low == 0xFD) or (map_id == 0x11 and low in (0xC0, 0xC1)):
        offset = 0x1E
    elif map_id == 0x0F and low == 0xA0:
        offset = 0
    elif map_id == 0x1F and low in (0xEB, 0xEC):
        offset = 0x28
    elif map_id == 0x10 and low == 0xE9:
        offset = 0x26
    elif map_id == 0x10 and low == 0xB5:
        offset = 0x1FE
    elif map_id == 0x16 and low in (0x6F, 0x7F, 0x8F):
        return 0x23, pointer(0x2276 + offset)
    return 0x24, pointer(0x2276 + offset)


def displayObjects(rom, room):
    """The objects a room shows, by tile. Outside the game keeps them apart from the ones Link walks on (the overlay:
    grass where the others have plain ground)."""
    re = RoomEditor(rom, room)
    return list(re.overlay) if room < 0x100 else re.getTileArray()


def _usedPalettes(rom, room, map_id):
    bank, addr = attributeTable(rom, room, map_id)
    attrs = rom.banks[bank][addr - 0x4000:addr - 0x4000 + 0x400]
    tiles = set(displayObjects(rom, room))
    if room < 0x100:
        from patches.freecamera import roomVariant
        variant = roomVariant(rom, room)  # its other layout (a gate open...)
        if variant:
            tiles |= set(variant[2])
        if tiles & {0x20, 0x5C}:  # a rock or bush that was lifted leaves dirt or short grass (14:5630)
            tiles.add(0x03 if room < 0x20 or room in (0xE0, 0xE1, 0xE3, 0xE4, 0x75, 0xFF) else 0x04)
    used = set()
    for tile in tiles:
        for a in attrs[tile * 4:tile * 4 + 4]:
            used.add(a & 7)
    return used, attrs


def chestColors(rom, item_list):
    chests = [spot for spot in item_list if type(spot).__name__ in ("Chest", "DungeonChest")]
    per_room = {}
    for spot in chests:
        per_room.setdefault(spot.room, []).append(spot)
    maps, positions = _roomMaps(rom)
    at_position = {pos: room for room, pos in positions.items()}
    map_rooms = {}
    for room, map_id in maps.items():
        map_rooms.setdefault(map_id, []).append(room)
    used_cache = {}

    def used(room):
        if room not in used_cache:
            try:
                used_cache[room] = _usedPalettes(rom, room, maps.get(room))
            except Exception:
                used_cache[room] = (set(range(8)), None)
        return used_cache[room]

    entries = []
    for room, spots in sorted(per_room.items()):
        if len(spots) != 1:
            continue  # rooms with more than one chest keep the normal colors
        cat = category(spots[0].item)
        if cat is None:
            continue
        if room < 0x100:
            neighbours = [room] + [r for r in (room - 16, room + 16) if 0 <= r < 0x100]
            neighbours += [r for r in (room - 1, room + 1) if r >> 4 == room >> 4]
            key = KEY_OVERWORLD
        else:
            if maps.get(room) is None:
                continue  # no map known for it: normal colors
            map_id = maps[room]
            key = map_id
            if room in positions:
                n, x, y = positions[room]
                neighbours = [room] + [at_position[(n, x + dx, y + dy)] for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1))
                                       if (n, x + dx, y + dy) in at_position]
            else:
                neighbours = map_rooms[map_id]
        # A palette free in the room and the rooms around it keeps the chest's colors while scrolling away;
        # one free in the room only stops them as soon as the next room comes in.
        taken = set()
        for r in neighbours:
            taken |= used(r)[0]
        own, attrs = used(room)
        free_around = [p for p in range(7, -1, -1) if p not in taken and p not in HUD_PALETTES]
        free_room = [p for p in range(7, -1, -1) if p not in own and p not in HUD_PALETTES]
        if attrs is None:
            continue
        p = (free_around + free_room + [0])[0]
        keep = 0x80 if free_around else 0x00 if free_room else 0x40  # ($40: no palette for it: with the LoZR core only)
        chest_attrs = attrs[OBJECT_CHEST_CLOSED * 4:OBJECT_CHEST_CLOSED * 4 + 4]
        entries.append(bytes([key, room & 0xFF] + [(a & 0xF8) | p for a in chest_attrs] + [keep | (chest_attrs[0] & 7), cat]))

    colors = b""
    for cat in sorted(CATEGORY_COLORS):
        for r, g, b in CATEGORY_COLORS[cat]:
            v = r | (g << 5) | (b << 10)
            colors += bytes([v & 0xFF, v >> 8])

    code = binascii.unhexlify(ASM("""
    ; Replaces the end of GetBGAttributesAddressForObject (1A:6638): hl = the object's attributes, bc = object * 4.
    ; Called for every object the game draws, so the first check must stay quick.
        ld   a, [STATE]
        and  a
        call nz, CheckRoom
        ld   a, b
        cp   $%02X
        jp   nz, normal
        ld   a, c
        cp   $%02X
        jp   nz, normal
        push bc
        push hl
        push de
        call RoomKey
        ld   hl, ChestTable
        ldi  a, [hl]
        ld   b, a
        and  a
        jr   z, notFound
    search:
        ldi  a, [hl]
        cp   d
        jr   nz, skip1
        ldi  a, [hl]
        cp   e
        jr   z, found
        jr   skip2
    skip1:
        inc  hl
    skip2:
        ld   a, l
        add  a, 6
        ld   l, a
        jr   nc, noCarry
        inc  h
    noCarry:
        dec  b
        jr   nz, search
    notFound:
        pop  de
        pop  hl
        pop  bc
        jp   normal

    found:
        ldh  a, [$FF7E] ; the LoZR core, with command 15: colors of its own (patches/tilecolors.py)
        cp   $5A
        jr   nz, palette
        ldh  a, [$FF7F]
        cp   $0F
        jr   nz, palette
        push hl
        ld   de, 5
        add  hl, de
        ld   a, [hl] ; color set: the palette bits
        or   $10
        ld   b, a
        pop  hl
        ld   de, BUFFER
        ld   c, 4
    copyMarked:
        ldi  a, [hl]
        and  $F8
        or   b
        ld   [de], a
        inc  de
        dec  c
        jr   nz, copyMarked
        jp   palettesKept
    palette:
        push hl
        ld   bc, 4
        add  hl, bc
        bit  6, [hl] ; no palette is free here
        pop  hl
        jr   nz, notFound
        ld   a, d
        ld   [STATE+1], a
        ld   a, e
        ld   [STATE+2], a
        ; the chest's attributes, with its own palette
        ld   de, BUFFER
        ld   c, 4
    copyAttr:
        ldi  a, [hl]
        ld   [de], a
        inc  de
        dec  c
        jr   nz, copyAttr
        ldi  a, [hl] ; the chest's normal palette (bit 7: the palette is free around the room too)
        ld   [STATE+3], a
        ld   a, [hl]  ; color set
        ld   hl, STATE+4
        sub  [hl]
        ld   d, a ; non-zero: another color set
        add  a, [hl]
        ld   [hl], a
        ld   a, [STATE+3]
        and  $80
        rrca
        rrca ; bit 5: keep the colors while scrolling away
        ld   e, a
        ld   a, [BUFFER]
        and  7
        or   $80
        or   e
        ld   hl, STATE
        cp   [hl]
        ld   [hl], a
        jr   nz, copyPalettes
        ld   a, d
        and  a
        jr   z, palettesKept ; (the free camera asks again and again: CellSync)
    copyPalettes:
        ld   hl, $DDD1 ; wPaletteDataFlags: copy the background palettes (21:4000 adds the chest colors)
        set  0, [hl]
    palettesKept:
        ld   hl, BUFFER
        pop  de
        pop  af ; (the attributes address we replace)
        pop  bc

    normal:
        ld   a, h
        ldh  [$FFE0], a
        ld   a, l
        ldh  [$FFE1], a
        pop  hl
        ret

    RoomKey:
        ; d = map id indoors (or $FE outdoors), e = room
        ld   a, [$DBA5] ; wIsIndoor
        and  a
        ld   a, $%02X
        jr   z, haveKey
        ldh  a, [$FFF7] ; hMapId
    haveKey:
        ld   d, a
        ldh  a, [$FFF6] ; hMapRoom
        ld   e, a
        ret

    CheckRoom:
        ; A chest palette is in use and a room is drawn. Another room of the same map, scrolling in: keep the
        ; colors while the chest room is still on screen (the palette is free in the rooms around it), and stop
        ; at the next room. Anything else (another map, a warp, stairs): stop now.
        push de
        call RoomKey
        ld   a, [STATE+1]
        cp   d
        jr   nz, stopColors
        ld   a, [STATE+2]
        cp   e
        jr   z, sameRoom
        ld   a, [STATE]
        bit  6, a
        jr   nz, stopColors
        bit  5, a
        jr   z, stopColors
        ld   a, [$C124] ; wRoomTransitionState: scrolling to the next room
        and  a
        jr   z, stopColors
        ld   a, e
        ld   [STATE+2], a
        ld   a, [STATE]
        set  6, a
        ld   [STATE], a
        jr   sameRoom
    stopColors:
        xor  a
        ld   [STATE], a
        push hl
        ld   hl, $DDD1 ; wPaletteDataFlags: copy the background palettes again
        set  0, [hl]
        pop  hl
    sameRoom:
        pop  de
        ret

    ChestTable:
        db   $%02X
    """.replace("STATE", "$%04X" % STATE_ADDR).replace("BUFFER", "$%04X" % WRAM_ATTR_BUFFER)
       % (OBJECT_CHEST_CLOSED * 4 >> 8, OBJECT_CHEST_CLOSED * 4 & 0xFF, KEY_OVERWORLD, len(entries)), HOOK_ADDR))
    code += b"".join(entries)
    assert len(code) <= HOOK_SIZE
    assert all(b == 0 for b in rom.banks[0x1A][HOOK_ADDR - 0x4000:HOOK_ADDR - 0x4000 + len(code)]), "bank 1A space in use"
    rom.banks[0x1A][HOOK_ADDR - 0x4000:HOOK_ADDR - 0x4000 + len(code)] = code
    copy = binascii.unhexlify(ASM("""
    ; CopyPalettesToVRAM (21:4000, in VBlank): the chest's colors go into its palette in wBGPal1 for the game's own
    ; copy (full or partial), and the game's colors come back right after: the hardware gets them in that one copy
    ; (colors written after it could land after VBlank and be lost), and wBGPal1 stays the game's.
        ld   a, [$DDD1] ; wPaletteDataFlags
        and  a
        ret  z
        call ChestOn
        jr   z, Orig
        ; keep the 8 bytes there on the stack
        ld   h, d
        ld   l, e
        ld   a, [hl+]
        ld   c, a
        ld   a, [hl+]
        ld   b, a
        push bc
        ld   a, [hl+]
        ld   c, a
        ld   a, [hl+]
        ld   b, a
        push bc
        ld   a, [hl+]
        ld   c, a
        ld   a, [hl+]
        ld   b, a
        push bc
        ld   a, [hl+]
        ld   c, a
        ld   a, [hl+]
        ld   b, a
        push bc
        ; colors 0-2 from the color set, 3 from the chest's normal palette
        ld   a, [STATE+3]
        and  7
        add  a, a
        add  a, a
        add  a, a
        add  a, $16 ; wBGPal1 + palette * 8 + color 3
        ld   l, a
        ld   h, $DC
        ld   a, [hl+]
        ld   c, a
        ld   b, [hl]
        push bc
        ld   a, [STATE+4]
        ld   l, a
        add  a, a
        add  a, l
        add  a, a ; * 6
        ld   l, a
        ld   h, $00
        push de
        ld   de, ColorSets
        add  hl, de
        pop  de
        ld   c, 6
    copyColor:
        ld   a, [hl+]
        ld   [de], a
        inc  de
        dec  c
        jr   nz, copyColor
        pop  bc
        ld   a, c
        ld   [de], a
        inc  de
        ld   a, b
        ld   [de], a
        call Orig
        call ChestOn ; (the same palette)
        ld   hl, 8
        add  hl, de
        pop  bc
        dec  hl
        ld   [hl], b
        dec  hl
        ld   [hl], c
        pop  bc
        dec  hl
        ld   [hl], b
        dec  hl
        ld   [hl], c
        pop  bc
        dec  hl
        ld   [hl], b
        dec  hl
        ld   [hl], c
        pop  bc
        dec  hl
        ld   [hl], b
        dec  hl
        ld   [hl], c
        ret
    Orig:
        ld   a, [$DDD1]
        jp   $4005
    ChestOn:
        ; nz and de = wBGPal1 + palette * 8: a chest's palette to show (only in the world: not menus, the map or
        ; the save screen)
        ld   a, [$DB95] ; wGameplayType
        cp   $0B
        jr   nz, off
        ld   a, [STATE]
        bit  7, a
        ret  z
        and  7
        add  a, a
        add  a, a
        add  a, a
        add  a, $10
        ld   e, a
        ld   d, $DC
        or   d ; (nz)
        ret
    off:
        xor  a
        ret
    ColorSets:
        db   %s
    """.replace("STATE", "$%04X" % STATE_ADDR) % ", ".join("$%02X" % b for b in colors), COPY_ADDR))
    assert all(b == 0 for b in rom.banks[0x21][COPY_ADDR - 0x4000:COPY_ADDR - 0x4000 + len(copy)]), "bank 21 space in use"
    rom.banks[0x21][COPY_ADDR - 0x4000:COPY_ADDR - 0x4000 + len(copy)] = copy
    rom.patch(0x21, 0x0000, "FAD1DDA7C8", ASM("jp $%04X" % COPY_ADDR), fill_nop=True)
    rom.patch(0x1A, 0x2638, ASM("""
        ld   a, h
        ldh  [$FFE0], a
        ld   a, l
        ldh  [$FFE1], a
        pop  hl
        ret
    """), ASM("jp $%04X" % HOOK_ADDR), fill_nop=True)
    return entries
