# Pot, bush, rock and tree sanity: a spot that still holds a check is drawn in a color of its own (settings potcolor,
# bushcolor, rockcolor, treecolor), until its item is taken. (Trees: with the LoZR core only.)
#
# With the LoZR core those tiles just have colors of their own (attribute bit 4: patches/tilecolors.py). Other emulators:
#
# On GBC each 8x8 background tile takes one of 8 background palettes. Per room we pick a palette nothing there uses
# (nor the chest colors, patches/chestcolors.py), and give the spot's tiles that palette: colors 0 and 3 (the ground
# and the outline) from the spot's normal palette, 1 and 2 from the color picked. Like the chest colors:
#   - GetBGAttributesAddressForObject (1A:6638, every object the game draws) gets SpotHook: on a new room it loads the
#     room's plan into WRAM (SpotPlanLoad); a spot object still holding its check gets its attributes from the plan
#     (SpotCheck), with the marked palette.
#   - Each frame (MainLoop, SpotFrame) the marked palettes in wBGPal1 get their colors, so the game's own palette
#     copies (full, partial, animated) carry them; what the game had there is kept in SRAM and put back when
#     leaving the room (SpotPlanLoad).
# The plan and the code are in POT_BANK (patches/pots.py), next to the spot table.
import binascii
from assembler import ASM
from locations.pot import POT_BANK, POT_ITEMS
import patches.chestcolors as cc
from patches import tilecolors
from patches.pots import TREE_OBJECTS

COLOR_NAMES = ["purple", "red", "gold", "blue", "white"]
# Colors 1 and 2 (5 bits per channel) of a marked spot, by color
COLOR_SETS = {
    "purple": ((22, 9, 30), (11, 2, 17)),
    "red": ((31, 10, 8), (18, 2, 3)),
    "gold": ((31, 22, 2), (19, 9, 0)),
    "blue": ((8, 16, 31), (2, 5, 17)),
    "white": ((27, 28, 30), (14, 15, 18)),
}

INDEX = 0x6800     # in POT_BANK: a byte per room (4 groups of 256): its plan's number + 1, 0 for none
CODE = 0x6C00      # SpotCheck ($6C00), SpotPlanLoad ($6C03), SpotFrame ($6C06, from MainLoop: multiworld.asm)
POINTERS = 0x7000  # the plans' addresses (2 bytes each)
PLANS = 0x7200     # up to $7FFF
HOOK = 0x747A      # bank 1A, free space (before the chest colors at $7800)
SPOT_TYPES = (0x20, 0x5C, 0xD3, 0xDD)  # the objects SpotHook looks at (pots and rocks, bushes, crystals): patches/freecamera.py CellSync
# WRAM (unused by the game): $DB9F: $80 | group << 4 | 4 (a merged palette, MERGES) | number of marked palettes (0-2; 3: the
# LoZR core colors them);
# $DBA0: room;
# $DBA1, $DBA2: a marked palette each (normal palette | marked palette << 3); $DBA4: their colors (3 bits each).
# SRAM: $B502-$B511 the game's colors of the marked palettes, $B520-$B52D SpotFrame's work (next to pots.asm's)
STATE = 0xDB9F

# SpotHook: the objects of trees (their number * 4 in bc)
TREES_LOW = """
        cp   $94                ; $25-$2A
        jr   c, normal
        cp   $AC
        jr   c, spot
"""
TREES_HIGH = """
        cp   $02
        jr   nz, notTree
        ld   a, c
        and  $FB                ; $82, $83
        cp   $08
        jr   z, spot
        jr   normal
    notTree:
"""


def hasTrees(plan):
    return any(obj in TREE_OBJECTS for room in plan.values() for obj in room[3])


def spotTypes(plan):
    # The objects SpotHook looks at
    return SPOT_TYPES + (TREE_OBJECTS if hasTrees(plan) else ())


# Rooms where every palette is taken (or only the status bar's are left): one palette's few tiles (a lamp, a chest's
# lower half, the corner of a tree) move to the palette closest in color, which frees it for the marked spots.
# room: (palette freed, palette its tiles take, objects that take another palette instead).
# $172, $176, $1B6: only the pots have palette 0: the ones without a check move. (Not needed with the LoZR core.)
MERGES = {0x007: (5, 0), 0x00E: (5, 3), 0x024: (5, 0), 0x034: (5, 0), 0x058: (5, 0), 0x0C5: (5, 0), 0x0D4: (5, 0), 0x0D5: (5, 0),
          0x136: (3, 2), 0x152: (3, 6, {0xAC: 2}), 0x172: (0, 3), 0x176: (0, 3), 0x1B6: (0, 3), 0x2A2: (7, 0),
          0x2A3: (3, 7), 0x2A8: (3, 7), 0x2B0: (3, 6), 0x2D6: (3, 2), 0x2D7: (3, 7), 0x2FE: (3, 7)}


def _group(room):
    return room >> 8 or 4  # as the spot table (patches/pots.py): 1 indoors A, 2 indoors B, 3 Color Dungeon, 4 overworld


def _neighbours(room, positions, at_position):
    if room < 0x100:
        out = [r for r in (room - 16, room + 16) if 0 <= r < 0x100]
        return out + [r for r in (room - 1, room + 1) if r >> 4 == room >> 4]
    if room in positions:
        n, x, y = positions[room]
        return [at_position[(n, x + dx, y + dy)] for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)) if (n, x + dx, y + dy) in at_position]
    return []


def plans(rom, pots, colors, chest_entries):
    """Per room with spots: (marked palettes [(normal, marked, color)], {object: marked attributes}, {object: its attributes
    with a merged palette}, {object: its attributes for the LoZR core})."""
    from patches.freecamera import roomVariant
    from patches.pots import spotTiles
    maps, positions = cc._roomMaps(rom)
    at_position = {pos: room for room, pos in positions.items()}
    chest_palette = {}
    chest_kept = {}  # chests whose colors stay on while scrolling to the rooms around (chestcolors.py: keep)
    for e in chest_entries:
        if e[6] & 0x40:  # (colored by the LoZR core only)
            continue
        chest_palette[(e[0], e[1])] = e[2] & 7
        if e[6] & 0x80:
            chest_kept[(e[0], e[1])] = e[2] & 7
    used_cache = {}

    def used(room):
        if room not in used_cache:
            try:
                used_cache[room] = cc._usedPalettes(rom, room, maps.get(room) if room >= 0x100 else None)
            except Exception:
                used_cache[room] = (set(range(8)), None)
        return used_cache[room]

    by_room = {}
    for room, x, y, index, dungeon, kind in spotTiles(pots, rom):
        if colors.get(kind):
            by_room.setdefault(room, []).append((x, y, kind))
    result = {}
    for room, spots in sorted(by_room.items()):
        if room >= 0x100 and maps.get(room) is None:
            continue
        own, attrs = used(room)
        if attrs is None:
            continue
        taken = set(own)
        tiles = cc.displayObjects(rom, room)
        remaps = {}  # object -> its attributes, with the merged palette (always)
        if room in MERGES:
            freed, to, *own_to = MERGES[room]
            variant = roomVariant(rom, room) if room < 0x100 else None  # (its other layout: a gate open...)
            for obj in set(tiles) | set(variant[2] if variant else ()):
                quad = attrs[obj * 4:obj * 4 + 4]
                if any(a & 7 == freed for a in quad):
                    t = own_to[0].get(obj, to) if own_to else to
                    remaps[obj] = bytes((a & 0xF8) | t if a & 7 == freed else a for a in quad)
            attrs = bytearray(attrs)
            for obj, quad in remaps.items():
                attrs[obj * 4:obj * 4 + 4] = quad
            taken.discard(freed)
        key = cc.KEY_OVERWORLD if room < 0x100 else maps[room]
        if (key, room & 0xFF) in chest_palette:
            taken.add(chest_palette[(key, room & 0xFF)])
        for r in _neighbours(room, positions, at_position):  # a chest's colors kept while scrolling in here
            r_key = cc.KEY_OVERWORLD if r < 0x100 else maps.get(r)
            if (r_key, r & 0xFF) in chest_kept:
                taken.add(chest_kept[(r_key, r & 0xFF)])
        around = set(taken)
        for r in _neighbours(room, positions, at_position):
            around |= used(r)[0]
        free = [p for p in range(7, -1, -1) if p not in around] + [p for p in range(7, -1, -1) if p not in taken and p in around]
        free = [p for p in free if p not in cc.HUD_PALETTES]  # (the status bar's)
        groups = {}  # (normal palette, color) -> [objects]
        core = {}
        for x, y, kind in spots:
            obj = tiles[x + y * 10]
            core[obj] = bytes(a | tilecolors.MARK for a in used(room)[1][obj * 4:obj * 4 + 4])
            if kind == "tree":
                continue
            quad = attrs[obj * 4:obj * 4 + 4]
            normal = {a & 7 for a in quad}
            if len(normal) != 1:
                continue
            groups.setdefault((normal.pop(), colors[kind]), set()).add(obj)
        marked, quads = [], {}
        for (normal, color), objects in sorted(groups.items()):
            if len(marked) == 2 or not free:
                break
            p = free.pop(0)
            marked.append((normal, p, COLOR_NAMES.index(color)))
            for obj in objects:
                quads[obj] = bytes((a & 0xF8) | p for a in attrs[obj * 4:obj * 4 + 4])
        result[room] = (marked, quads, remaps, core)
    return result


def spotColors(rom, pots, colors, chest_entries):
    plan = plans(rom, pots, colors, chest_entries)
    bank = rom.banks[POT_BANK]

    # The spot table (patches/pots.py), sorted by room: each plan points at its room's spots
    table = []
    offset = 0x100
    while bank[offset]:
        table.append(bytes(bank[offset:offset + 5]))
        offset += 5
    first = {}
    for n, entry in enumerate(table):
        group, room = entry[0], entry[1]
        if (group, room) not in first:
            first[(group, room)] = (n, 0)
        first[(group, room)] = (first[(group, room)][0], first[(group, room)][1] + 1)

    # the plans' bytes: from PLANS on, and what does not fit there behind the spot table
    table_end = 0x4000 + offset + 1
    areas = [[PLANS, bytearray(), 0x8000 - PLANS], [table_end, bytearray(), 0x4000 + POT_ITEMS - table_end]]

    def place(blob):
        start, data, size = next(area for area in areas if len(area[1]) + len(blob) <= area[2])
        data += blob
        return start + len(data) - len(blob)

    tree_quads = {}  # a tree's attributes for the LoZR core: their address (the same ones in many rooms)
    index = bytearray(0x400)
    pointers = bytearray()
    for room, (marked, quads, remaps, core) in sorted(plan.items()):
        g, low = _group(room), room & 0xFF
        if (g, low) not in first:
            continue
        n, count = first[(g, low)]
        start = 0x4100 + n * 5
        data = bytes([start & 0xFF, start >> 8, count, len(marked) | (4 if remaps else 0)])
        data += bytes(normal | (p << 3) for normal, p, color in marked) + bytes(2 - len(marked))
        data += bytes([sum(color << 3 * n for n, (normal, p, color) in enumerate(marked))])
        objects = {obj: (1, quad) for obj, quad in remaps.items()}  # 1: a merged palette's object, always
        for obj, with_core in core.items():
            # a spot's, while it holds a check: its attributes, those for the LoZR core. 2: a merged palette's too: then the
            # ones it has without a check. 3: only colored with the LoZR core
            if obj in TREE_OBJECTS:
                if obj in remaps:
                    objects[obj] = (2, remaps[obj] + with_core + remaps[obj])
                else:
                    if with_core not in tree_quads:
                        tree_quads[with_core] = place(with_core)
                    objects[obj] = (4, tree_quads[with_core].to_bytes(2, "little"))  # 4: a tree's, as 3: the address of its attributes
                continue
            kind = 3 if obj not in quads else 2 if obj in remaps else 0
            objects[obj] = (kind, quads.get(obj, bytes(4)) + with_core + (remaps[obj] if kind == 2 else b""))
        data += bytes([len(objects)])
        for obj, (kind, quad) in sorted(objects.items()):
            data += bytes([obj, kind]) + quad
        pointers += place(data).to_bytes(2, "little")
        index[(g - 1) * 0x100 + low] = len(pointers) // 2
    assert len(pointers) // 2 <= 255, len(pointers)
    for addr, blob in ((INDEX, index), (POINTERS, pointers), (areas[0][0], areas[0][1]), (areas[1][0], areas[1][1])):
        assert not any(bank[addr - 0x4000:addr - 0x4000 + len(blob)]), "POT_BANK space in use at %04X" % addr
        bank[addr - 0x4000:addr - 0x4000 + len(blob)] = blob

    sets = b""
    for name in COLOR_NAMES:
        for r, g, b in COLOR_SETS[name]:
            v = r | (g << 5) | (b << 10)
            sets += bytes([v & 0xFF, v >> 8])
    code = binascii.unhexlify(ASM("""
    jp   SpotCheck              ; $6C00
    jp   SpotPlanLoad           ; $6C03
    jp   SpotFrame              ; $6C06

RoomPlan:
    ; the plan of the room Link is in: carry and hl, or no carry
    ld   d, $04
    ld   a, [$DBA5]             ; wIsIndoor
    and  a
    jr   z, .group
    ldh  a, [$FFF7]             ; hMapId
    ld   d, $03
    cp   $FF
    jr   z, .group
    ld   d, $01
    cp   $06
    jr   c, .group
    cp   $1A
    jr   nc, .group
    inc  d
.group:
    ldh  a, [$FFF6]             ; hMapRoom
    ld   e, a
    push de
    ld   a, d
    add  a, HIGH(INDEX) - 1
    ld   h, a
    ld   l, e
    ld   a, [hl]
    pop  de
    and  a
    ret  z
    dec  a
    ld   l, a
    ld   h, $00
    add  hl, hl
    ld   a, h
    add  a, HIGH(POINTERS)
    ld   h, a
    ld   a, [hl+]
    ld   h, [hl]
    ld   l, a
    scf
    ret

SpotPlanLoad:
    ; a new room: the marked palettes of the last one get their colors back (SpotFrame keeps them in SRAM), and
    ; this room's marked palettes go into WRAM (SpotFrame colors them, each frame)
    push bc
    call $27D0                  ; EnableSRAM
    ld   a, [STATE]
    bit  7, a
    jr   z, .load
    and  $03
    jr   z, .load
    cp   $03                    ; (the LoZR core's: nothing to put back)
    jr   z, .load
    ld   b, a
    ld   hl, STATE + 2
    ld   de, BACKUP
    ld   a, [STATE + 5]
    ld   c, a
.restore:
    push bc
    push hl
    push de
    ld   a, [hl]
    and  $38
    add  a, $10
    ld   l, a
    ld   h, $DC                 ; the marked palette in wBGPal1
    call IsOurs
    pop  de
    jr   nz, .skip
    push de
    ld   b, $08
.copyBack:
    ld   a, [de]
    ld   [hl+], a
    inc  de
    dec  b
    jr   nz, .copyBack
    pop  de
    ld   hl, $DDD1              ; wPaletteDataFlags: copy the background palettes
    set  0, [hl]
.skip:
    ld   a, e
    add  a, $08
    ld   e, a
    pop  hl
    pop  bc
    inc  hl
    srl  c
    srl  c
    srl  c
    dec  b
    jr   nz, .restore
.load:
    call RoomPlan
    push af                     ; (carry: a plan)
    ld   a, d
    swap a
    or   $80
    ld   b, a                   ; $80 | group << 4
    ld   a, e
    ld   [STATE + 1], a
    pop  af
    jr   nc, .none
    inc  hl
    inc  hl
    inc  hl
    call HasCore
    ld   a, [hl+]               ; number of marked palettes
    jr   nz, .number
    ld   a, $03                 ; (the LoZR core needs none)
.number:
    or   b
    ld   [STATE], a
    ld   a, [hl+]
    ld   [STATE + 2], a
    ld   a, [hl+]
    ld   [STATE + 3], a
    ld   a, [hl]
    ld   [STATE + 5], a
    pop  bc
    ret
.none:
    ld   a, b
    ld   [STATE], a
    pop  bc
    ret

IsOurs:
    ; hl: a palette in wBGPal1, c (low 3 bits): a color. Z: its colors 1 and 2 are that color's (we colored it)
    push hl
    push de
    inc  hl
    inc  hl
    call SetOf
    ld   b, $04
.cmp:
    ld   a, [de]
    cp   [hl]
    jr   nz, .done
    inc  de
    inc  hl
    dec  b
    jr   nz, .cmp
.done:
    pop  de
    pop  hl
    ret

SetOf:
    ; c (low 3 bits): a color. de: its colors 1 and 2
    ld   a, c
    and  $07
    add  a, a
    add  a, a
    add  a, LOW(SETS)
    ld   e, a
    ld   a, HIGH(SETS)
    adc  a, $00
    ld   d, a
    ret

SpotFrame:
    ; each frame in the world (MainLoop, patches/bank3e.asm/multiworld.asm): a marked palette in wBGPal1 gets
    ; colors 0 and 3 of its spots' normal palette and 1 and 2 of the color picked; what the game had there first
    ; is kept in SRAM (BACKUP) for SpotPlanLoad to put back
    ld   a, [STATE]
    bit  7, a
    ret  z
    call RoomPlan               ; another room than the plan's: its own now (the free camera goes into rooms the game
    ld   a, [STATE + 1]         ; does not draw, where SpotHook never asked: the last room's colors stayed on)
    cp   e
    jr   nz, .load
    ld   a, [STATE]
    swap a
    and  $07
    cp   d
.load:
    call nz, SpotPlanLoad
    ld   a, [$DB96]             ; wGameplaySubtype: the room is not up yet, or it fades in (wTransitionSequenceCounter):
    cp   $07                    ; the colors there are the fade's, not the game's: neither mark nor keep them
    ret  nz
    ld   a, [$C16B]
    cp   $04
    ret  nz
    ld   a, [STATE]
    and  $03
    ret  z
    cp   $03
    ret  z
    call $27D0                  ; EnableSRAM
    ld   [WANT + 8], a          ; entries left
    ld   a, [STATE + 5]
    ld   [WANT + 9], a          ; their colors
    ld   hl, STATE + 2
    ld   a, l
    ld   [WANT + 10], a
    ld   a, h
    ld   [WANT + 11], a
    ld   hl, BACKUP
    ld   a, l
    ld   [WANT + 12], a
    ld   a, h
    ld   [WANT + 13], a
.entry:
    ld   a, [WANT + 10]
    ld   l, a
    ld   a, [WANT + 11]
    ld   h, a
    ld   a, [hl]                ; normal | marked << 3
    ld   b, a
    and  $07
    add  a, a
    add  a, a
    add  a, a
    add  a, $10
    ld   l, a
    ld   h, $DC                 ; the normal palette
    ld   de, WANT               ; WANT: colors 0 and 3 from it, 1 and 2 from the color
    ld   a, [hl+]
    ld   [de], a
    inc  de
    ld   a, [hl+]
    ld   [de], a
    inc  de
    inc  hl
    inc  hl
    inc  hl
    inc  hl
    ld   a, [hl+]
    ld   [WANT + 6], a
    ld   a, [hl]
    ld   [WANT + 7], a
    ld   a, [WANT + 9]
    ld   c, a
    push de
    call SetOf
    ld   h, d
    ld   l, e
    pop  de
    ld   c, $04
.set:
    ld   a, [hl+]
    ld   [de], a
    inc  de
    dec  c
    jr   nz, .set
    ld   a, b
    and  $38
    add  a, $10
    ld   l, a
    ld   h, $DC                 ; hl: the marked palette
    ld   de, WANT
    ld   c, $08
.cmp:
    ld   a, [de]
    cp   [hl]
    jr   nz, .differs
    inc  de
    inc  hl
    dec  c
    jr   nz, .cmp
    jr   .next
.differs:
    ld   a, b
    and  $38
    add  a, $10
    ld   l, a                   ; (h: $DC)
    ld   a, [WANT + 9]
    ld   c, a
    call IsOurs
    jr   z, .write              ; (ours already: a new normal color 0 or 3 only)
    ld   a, [WANT + 12]         ; the game's colors there: keep them
    ld   e, a
    ld   a, [WANT + 13]
    ld   d, a
    push hl
    ld   c, $08
.backup:
    ld   a, [hl+]
    ld   [de], a
    inc  de
    dec  c
    jr   nz, .backup
    pop  hl
.write:
    ld   de, WANT
    ld   c, $08
.copy:
    ld   a, [de]
    ld   [hl+], a
    inc  de
    dec  c
    jr   nz, .copy
    ld   hl, $DDD1              ; wPaletteDataFlags: copy the background palettes
    set  0, [hl]
.next:
    ld   a, [WANT + 10]         ; the next entry
    inc  a
    ld   [WANT + 10], a
    ld   a, [WANT + 12]
    add  a, $08
    ld   [WANT + 12], a
    ld   a, [WANT + 9]
    srl  a
    srl  a
    srl  a
    ld   [WANT + 9], a
    ld   a, [WANT + 8]
    dec  a
    ld   [WANT + 8], a
    jp   nz, .entry
    ret

SpotCheck:
    ; de: the object's place in wRoomObjects, bc: the object * 4. Carry and hl (its attributes, marked): a spot
    ; that still holds its check
    srl  b
    rr   c
    srl  b
    rr   c                      ; c: the object
    ld   a, e
    sub  $11
    ld   b, a                   ; b: its tile (YX)
    push bc
    call RoomPlan
    pop  bc
    ret  nc
    ld   a, [hl+]
    ld   e, a
    ld   a, [hl+]
    ld   d, a                   ; de: the room's first spot
    ld   a, [hl+]
    push af                     ; the room's number of spots
    ld   a, l
    add  a, 4
    ld   l, a
    jr   nc, .noCarry
    inc  h
.noCarry:
    ld   a, [hl+]               ; number of objects
.findObject:
    and  a
    jr   z, .notSpot
    dec  a
    push af
    ld   a, [hl+]
    cp   c
    jr   z, .object
    ld   a, [hl+]
    push de                     ; the next one: past its 4, 8 or 12 bytes
    ld   de, 4
    cp   $01
    jr   z, .skip
    ld   e, 2
    cp   $04
    jr   z, .skip
    ld   e, 8
    cp   $02
    jr   nz, .skip
    ld   e, 12
.skip:
    add  hl, de
    pop  de
    pop  af
    jr   .findObject
.object:
    pop  af
    call HasCore
    ld   a, [hl+]
    jr   nz, .other
    cp   $01                    ; the LoZR core: a spot's object only
    jr   z, .notSpot
    cp   $04
    jr   z, .tree
    pop  af
    ld   c, a
    call FindSpot
    ret  nc
    ld   de, 4
    jr   .further
.tree:
    pop  af
    ld   c, a
    call FindSpot
    ret  nc
    ld   a, [hl+]
    ld   h, [hl]
    ld   l, a
    scf
    ret
.other:
    cp   $03
    jr   nc, .notSpot           ; (3, 4: with the LoZR core only)
    cp   $01                    ; an object of a merged palette: always
    jr   nz, .spotObject
    pop  af
    scf
    ret
.spotObject:
    pop  af
    ld   c, a
    call FindSpot
    ret  c
    ; hl: its marked attributes, but no check: its own after them (2), or the game's
    dec  hl
    ld   a, [hl+]
    and  a                      ; (no carry)
    ret  z
    ld   de, 8
.further:
    add  hl, de
    scf
    ret
.notSpot:
    pop  af
    and  a
    ret

HasCore:
HAS_CORE

FindSpot:
    ; is there a spot on tile b, its check not taken: carry. de: the room's first spot, c: their number. Keeps hl
    inc  de
    inc  de
    ld   a, [de]
    cp   b
    jr   z, .spot
    inc  de
    inc  de
    inc  de
    dec  c
    jr   nz, FindSpot
    and  a                      ; (no carry)
    ret
.spot:
    push hl
    inc  de
    ld   a, [de]
    ld   c, a
    inc  de
    ld   a, [de]
    ld   b, a                   ; bc: the spot's index
    bit  7, b                   ; (a tree's seashell: the address of its room's status, patches/trees.py)
    jr   z, .index
    ld   a, [bc]
    and  $10
    jr   nz, .taken
    jr   .notTaken
.index:
    call $27D0                  ; EnableSRAM
    ld   a, [$B500]             ; POT_TAG: the bits of this session, else the saved ones (a reset since)
    ld   hl, $D9DE              ; POT_SESSION
    cp   [hl]
    ld   d, $B3                 ; POT_PEND
    jr   z, .bits
    inc  d                      ; POT_SAVED
.bits:
    ld   a, [$B501]             ; POT_SIGN: none yet, none taken
    cp   $A5
    jr   nz, .notTaken
    ld   a, c
    and  $07
    ld   e, $01
    jr   z, .maskDone
.mask:
    sla  e
    dec  a
    jr   nz, .mask
.maskDone:
    srl  b
    rr   c
    srl  b
    rr   c
    srl  b
    rr   c
    ld   a, d
    add  a, b
    ld   h, a
    ld   l, c
    ld   a, [hl]
    and  e
    jr   nz, .taken
.notTaken:
    pop  hl
    scf
    ret
.taken:
    pop  hl
    and  a
    ret
    SETS_DATA
    """.replace("HAS_CORE", tilecolors.HAS_CORE).replace("SETS_DATA", "SpotSets:\n    db   " + ", ".join("$%02X" % v for v in sets)).replace("LOW(SETS)", "LOW(SpotSets)").replace("HIGH(SETS)", "HIGH(SpotSets)")
       .replace("WANT + ", "$B520 + ").replace("WANT", "$B520").replace("BACKUP", "$B502")
       .replace("HIGH(INDEX)", "$%02X" % (INDEX >> 8)).replace("HIGH(POINTERS)", "$%02X" % (POINTERS >> 8))
       .replace("STATE + 5", "$%04X" % (STATE + 5)).replace("STATE + 3", "$%04X" % (STATE + 3))
       .replace("STATE + 2", "$%04X" % (STATE + 2)).replace("STATE + 1", "$%04X" % (STATE + 1))
       .replace("STATE", "$%04X" % STATE), CODE))
    assert len(code) <= POINTERS - CODE, hex(len(code))
    bank[CODE - 0x4000:CODE - 0x4000 + len(code)] = code

    # bank 1A: SpotHook, before the chest colors' hook (if any) or the end of GetBGAttributesAddressForObject
    chests = rom.banks[0x1A][0x2638:0x263B] == b"\xC3\x00\x78"  # jp $7800 (patches/chestcolors.py)
    trees = hasTrees(plan)
    epilogue = "ld a, h\nldh [$FFE0], a\nld a, l\nldh [$FFE1], a\npop hl\nret"
    hook = binascii.unhexlify(ASM("""
    ; hl: the object's attributes, bc: the object * 4, on the stack: its place in wRoomObjects
        push hl
        push de
        push bc
        ld   d, $04             ; the room (group, room) as SpotPlanLoad saw it last?
        ld   a, [$DBA5]
        and  a
        jr   z, group
        ldh  a, [$FFF7]
        ld   d, $03
        cp   $FF
        jr   z, group
        ld   d, $01
        cp   $06
        jr   c, group
        cp   $1A
        jr   nc, group
        inc  d
    group:
        ld   a, [STATE]
        swap a
        and  $0F
        xor  $08
        cp   d
        jr   nz, reload
        ldh  a, [$FFF6]
        ld   hl, STATE + 1
        cp   [hl]
        jr   z, same
    reload:
        ld   a, $03
        call farcall
    same:
        pop  bc
        ld   a, [STATE]
        bit  2, a
        jr   nz, spot           ; (a room with a merged palette: every object asks)
        and  $03
        jr   z, normal          ; no marked palettes here
        ; a spot's object? $20 (pots, rocks), $5C, $D3 (bushes), $DD (crystals)
        ld   a, b
        and  a
        jr   nz, high
        ld   a, c
        cp   $80
        jr   z, spot
        TREES_LOW
        jr   normal
    high:
        TREES_HIGH
        cp   $01
        jr   nz, high3
        ld   a, c
        cp   $70
        jr   z, spot
        jr   normal
    high3:
        cp   $03
        jr   nz, normal
        ld   a, c
        cp   $4C
        jr   z, spot
        cp   $74
        jr   nz, normal
    spot:
        ; de: its place in wRoomObjects: on the stack (GetBGAttributesAddressForObject's hl), except for a room
        ; scrolling in (DoUpdateBGRegion, back at 00:2299), which passes its tilemap there: the place is
        ; hMultiPurpose2 then. Another caller's pointer outside wRoomObjects ($D711-$D79F): no spot
        db   $F8, $06           ; ld hl, sp+6: the return address
        ld   a, [hl+]
        cp   $99
        jr   nz, onStack
        ld   a, [hl]
        cp   $22
        jr   nz, onStack
        ldh  a, [$FFD9]
        add  a, $11
        ld   e, a
        ld   d, $D7
        jr   place
    onStack:
        db   $F8, $04           ; ld hl, sp+4
        ld   a, [hl+]
        ld   d, [hl]
        ld   e, a
        ld   a, d
        cp   $D7
        jr   nz, normal
    place:
        push bc
        xor  a
        call farcall
        pop  bc
        jr   nc, normal
        ld   a, POT_BANK        ; its marked attributes
        ldh  [$FFDF], a
        ld   a, h
        ldh  [$FFE0], a
        ld   a, l
        ldh  [$FFE1], a
        pop  de
        pop  hl
        pop  hl
        ret
    normal:
        pop  de
        pop  hl
        NEXT
    farcall:
        ; a: the routine (0 SpotCheck, 3 SpotPlanLoad). The hook can run inside another Farcall (pots.asm PotLift:
        ; RevealObjectUnderObject redraws the object): its return bank ($DE04) is put back after, the carry kept
        ld   [$DE03], a
        ld   a, [$DE04]
        push af
        ld   a, POT_BANK
        ld   [$DE01], a
        ld   a, $6C
        ld   [$DE02], a
        ld   a, $1A
        ld   [$DE04], a
        call $0BD7
        ld   b, $00             ; (bc: the callers keep it)
        rl   b
        pop  af
        ld   [$DE04], a
        rr   b                  ; (the carry: SpotCheck's answer)
        ret
    """.replace("TREES_LOW", TREES_LOW if trees else "").replace("TREES_HIGH", TREES_HIGH if trees else "").replace("NEXT", "jp $7800" if chests else epilogue).replace("STATE + 1", "$%04X" % (STATE + 1))
       .replace("STATE", "$%04X" % STATE).replace("POT_BANK", "$%02X" % POT_BANK), HOOK))
    assert HOOK + len(hook) <= 0x7800
    assert not any(rom.banks[0x1A][HOOK - 0x4000:HOOK - 0x4000 + len(hook)]), "bank 1A space in use"
    rom.banks[0x1A][HOOK - 0x4000:HOOK - 0x4000 + len(hook)] = hook
    if chests:
        rom.patch(0x1A, 0x2638, "C30078", ASM("jp $%04X" % HOOK))
    else:
        rom.patch(0x1A, 0x2638, ASM(epilogue), ASM("jp $%04X" % HOOK), fill_nop=True)

    return plan
