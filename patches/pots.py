# Pot sanity: the pots world_setup.pots picked (worldSetup.py pickPots, logic/pots.py) give their item when lifted.
# Bank POT_BANK: PotLookup at $4000, the spot table at $4100 (group, room, tile YX, index lo, index hi; group 0 ends
# it), the items at $6000 by index (locations/pot.py). The lift code calls PotLift (patches/bank3e.asm/pots.asm).
import binascii
from assembler import ASM
from roomEditor import RoomEditor
from locations.pot import POT_BANK, POT_ITEMS
import patches.freecamera

FALL = 0xCE75       # patches/trees.py's

POT_GONE = 0x5F00  # in POT_BANK, after the spot table
TREE_OBJECTS = (0x25, 0x26, 0x27, 0x28, 0x29, 0x2A, 0x82, 0x83)
KIND_TILES = {"pot": (0x20,), "rock": (0x20,), "bush": (0x5C, 0xD3, 0xDD), "tree": TREE_OBJECTS}  # ($DD: a bush indoors)


def spotIsThere(rom, room, x, y, kind):
    return RoomEditor(rom, room).getTileArray()[x + y * 10] in KIND_TILES[kind]



def spotTiles(pots, rom=None):
    """The tiles of the spots: one each, a tree's 4 (some can be in the next room), all with the spot's index. With rom: only
    the ones that show the spot (another tree in front hides a tree's lower corner)"""
    from locations.overworldTrees import treeTiles
    for room, x, y, index, dungeon, kind in pots:
        if kind != "tree":
            yield room, x, y, index, dungeon, kind
            continue
        for n, (r, tx, ty) in enumerate(treeTiles(room, x, y)):
            if rom is None or n < 2 or RoomEditor(rom, r).getTileArray()[tx + ty * 10] not in (0x29, 0x2A):
                yield r, tx, ty, index, dungeon, kind


def spotsGone(rom, pots):
    """The spots that do not come back: once they are cut the room's status says so and it is loaded without them (the bushes
    over stairs in rooms $07, $4A and $AA). (index, status room, status bits)"""
    for room, x, y, index, dungeon, kind in pots:
        if room < 0x100 and kind != "tree":
            variant = patches.freecamera.roomVariant(rom, room)
            if variant and variant[1] and variant[3][x + y * 10] != RoomEditor(rom, room).getTileArray()[x + y * 10]:
                yield index, variant[0], variant[1]


def addPots(rom, pots):
    patches.freecamera.expandRom(rom)
    bank = rom.banks[POT_BANK]
    assert not any(bank[0:POT_ITEMS])
    code = binascii.unhexlify(ASM("""
    jp   PotLookup              ; $4000
    jp   PotTake                ; $4003
    jp   PotSpawnAt             ; $4006
    jp   $%04X                  ; $4009 PotItem

PotLookup:
    ; d: the room's group, e: the room, c: the tile (YX). A check there not taken yet pops out of it
    ld   hl, $4100
.loop:
    ld   a, [hl+]
    and  a
    ret  z
    cp   d
    jr   nz, .skip4
    ld   a, [hl+]
    cp   e
    jr   nz, .skip3
    ld   a, [hl+]
    cp   c
    jr   nz, .skip2
    ld   a, [hl+]
    ld   c, a
    ld   b, [hl]
    call PotBit
    ld   a, [hl]
    and  d
    ret  nz
    call $%04X                  ; NotGone
    ld   hl, $6000              ; the items (POT_ITEMS)
    add  hl, bc
    ld   a, [hl]
    jr   PotSpawn
.skip4:
    inc  hl
.skip3:
    inc  hl
.skip2:
    inc  hl
    inc  hl
    jr   .loop

PotSpawnAt:
    ; bc: a check's index (an enemy's: patches/enemydrops.py). Its item, if not taken yet: h 1, de the new entity
    call PotBit
    ld   a, [hl]
    and  d
    jr   nz, .no
    ld   hl, $6000
    add  hl, bc
    ld   a, [hl]
    call PotSpawn
    jr   c, .no
    ld   h, $01
    ret
.no:
    ld   h, $00
    ret

PotSpawn:
    ; a: the item, bc: the spot's index. A dropped key (entity $30) showing the item, on the spot's tile
    push bc
    push af
    ld   a, [$DBAF]             ; wCurrentBank: this bank, while the trampoline is called
    push af
    ld   a, POT_BANK
    ld   [$DBAF], a
    ld   bc, $0000              ; (SpawnNewEntity copies some of entity bc's)
    ld   a, $30
    call $3B86                  ; SpawnNewEntity_trampoline: de the new entity
    pop  hl
    ld   a, h
    ld   [$DBAF], a
    pop  hl                     ; h: the item
    pop  bc
    ret  c                      ; (no free entity)
    ld   a, h
    ld   hl, $C3B0              ; wEntitiesSpriteVariantTable: the item
    add  hl, de
    ld   [hl], a
    ld   hl, $C340              ; wEntitiesPhysicsFlagsTable: 2 sprites for a large item or a trap (as RenderDroppedKey)
    add  hl, de
    cp   $67
    ld   a, [hl]
    jr   c, .single
    and  $F8
    or   $02
    jr   .flags
.single:
    and  $F8
    or   $01
.flags:
    ld   [hl], a
    ld   hl, $C2C0              ; (its item set: RenderDroppedKey leaves it)
    add  hl, de
    ld   [hl], $01
    ld   hl, $C2B0              ; a pot's: bit 7, and the index (wEntitiesPrivateState1 and 4)
    add  hl, de
    ld   a, b
    or   $80
    ld   [hl], a
    ld   hl, $C440
    add  hl, de
    ld   [hl], c
    ld   a, [$C11A]             ; the tile (YX)
    swap a
    and  $F0
    add  $08
    ld   hl, $C200              ; X
    add  hl, de
    ld   [hl], a
    ld   a, [$C11A]
    and  $F0
    add  $10
    ld   hl, $C210              ; Y
    add  hl, de
    ld   [hl], a
    xor  a
    ld   hl, $C220
    add  hl, de
    ld   [hl], a
    ld   hl, $C230
    add  hl, de
    ld   [hl], a
    ld   hl, $C310              ; Z: a hop out
    add  hl, de
    ld   [hl], $04
    ld   hl, $C320
    add  hl, de
    ld   [hl], $12
    ret

PotTake:
    ; bc: a pot's dropped item (entity), picked up: its spot taken. h: 0: it was already
    ld   hl, $C2B0
    add  hl, bc
    ld   a, [hl]
    and  $07
    ld   d, a
    ld   hl, $C440
    add  hl, bc
    ld   c, [hl]
    ld   b, d
    call PotBit
    ld   a, [hl]
    ld   e, a
    or   d
    ld   [hl], a
    xor  e
    jp   $%04X                  ; Taken

PotBit:
    ; bc: the spot's index. hl: its byte in POT_PEND ($B300), d: its bit
    ld   a, c
    and  $07
    ld   d, $01
    jr   z, .maskDone
.mask:
    sla  d
    dec  a
    jr   nz, .mask
.maskDone:
    ld   h, b
    ld   l, c
    srl  h
    rr   l
    srl  h
    rr   l
    srl  h
    rr   l
    ld   h, $B3                 ; (2048 spots: 256 bytes)
    ret
    """ % (POT_GONE + 6, POT_GONE, POT_GONE + 3), 0x4000))
    assert len(code) <= 0x100, hex(len(code))
    bank[0:0x100] = code.ljust(0x100, b"\x00")

    table = bytearray()
    for room, x, y, index, dungeon, kind in sorted(spotTiles(pots, rom), key=lambda p: (p[0] >> 8 or 4, p[0] & 0xFF, p[2], p[1])):
        # (sorted by room: patches/spotcolors.py finds a room's spots in one run)
        assert spotIsThere(rom, room, x, y, kind), "%s %d,%d gone from room %03X" % (kind, x, y, room)
        table += bytes([room >> 8 or 4, room & 0xFF, y << 4 | x, index & 0xFF, index >> 8])  # (group 4: the overworld)
    table += b"\x00"
    assert len(table) <= POT_GONE - 0x4100 and len(pots) <= 2048, (len(table), len(pots))
    bank[0x100:0x100 + len(table)] = table

    # A spot that does not come back (spotsGone): not before its item was picked up (else leaving without it lost the check). And
    # the item goes to Link as a tree's does (patches/trees.py FALL): on the way to it he would go down the stairs first
    gone = binascii.unhexlify(ASM("""
        jp   notGone
        jp   taken
        ; PotItem. bc: a check's index. e: its item (the enemies' item marker: patches/enemydrops.py)
        ld   hl, $6000
        add  hl, bc
        ld   e, [hl]
        ret
    taken:                          ; (PotTake) its item was picked up: it is gone. h: a
        push af
        ld   e, $01
        call find
        pop  af
        ld   h, a
        ret
    notGone:                        ; its item comes out: the room stays as if it were still there
        ld   e, $00
    find:                           ; bc: a spot's index, kept
        ld   hl, list
    next:
        ld   a, [hl+]
        ld   d, a
        ld   a, [hl+]
        cp   $FF
        ret  z
        cp   b
        jr   nz, skip
        ld   a, d
        cp   c
        jr   nz, skip
        ld   a, [hl+]
        ld   d, [hl]                ; the status bits
        ld   l, a
        ld   h, $D8                 ; wOverworldRoomStatus
        ld   a, d
        dec  e
        jr   z, setBits
        cpl
        and  [hl]
        ld   [hl], a
        ld   hl, $%04X              ; (patches/trees.py FALL)
        ld   [hl], 120
        inc  hl
        ld   [hl], c
        inc  hl
        ld   [hl], b
        ret
    setBits:
        or   [hl]
        ld   [hl], a
        ret
    skip:
        inc  hl
        inc  hl
        jr   next
    list:
    """ % FALL, POT_GONE)) + b"".join(bytes([index & 0xFF, index >> 8, room, mask]) for index, room, mask in spotsGone(rom, pots)) + b"\xFF\xFF"
    assert len(gone) <= 0x100 and not any(bank[POT_GONE - 0x4000:POT_ITEMS])
    bank[POT_GONE - 0x4000:POT_GONE - 0x4000 + len(gone)] = gone

    # RevealObjectUnderObject_trampoline (00:2178), what every way of taking away a bush, pot or rock calls (the
    # sword, lifting, bombs, the boomerang, powder, the rod): PotLift (rst 8 $28) instead, with the tile (e) in
    # wC11A (written by the game, never read); it looks for a check there and does what the trampoline did
    rom.patch(0x00, 0x2178, ASM("ld a, $14\nld [$2100], a\ncall $5526\njp $081D"),
              ASM("ld a, e\nld [$C11A], a\nld a, $28\nrst 8\njp $081D"), fill_nop=True)
    # The end of SaveGameToFile: PotSave (rst 8 $29). Not with the 5 hit challenge (patches/health.py
    # limitHitChallange): the game saves nothing but the death count, so the spots taken are not saved either
    save_end = binascii.unhexlify(ASM("call $27D0\nld a, [$DC0D]\ncall $27D0\nldi [hl], a\nret"))
    if rom.banks[0x01][0x1E5C:0x1E5C + len(save_end)] == save_end:
        rom.patch(0x01, 0x1E5C, ASM("call $27D0\nld a, [$DC0D]\ncall $27D0\nldi [hl], a\nret"),
                  ASM("ld a, [$DC0D]\ncall $27D0\nldi [hl], a\nld a, $29\nrst 8\nret"), fill_nop=True)
    else:
        assert not any(rom.banks[0x01][0x1E5C:0x1E66]), "SaveGameToFile changed: %s" % rom.banks[0x01][0x1E5C:0x1E66].hex()


def readPots(rom):
    # The pots of world_setup.pots, from the table (for the spoiler log of a ROM)
    from locations.potList import DUNGEON_POTS
    from locations.overworldSpots import overworldSpots
    from locations.indoorSpots import INDOOR_SPOTS
    from locations.overworldTrees import overworldTrees, treeTiles
    trees = {tile: (room, x, y) for lostwoods in (False, True) for room, x, y, near in overworldTrees(lostwoods) for tile in treeTiles(room, x, y)}
    kinds = {(room, x, y): kind for lostwoods in (False, True) for room, x, y, kind, near in overworldSpots(lostwoods) + INDOOR_SPOTS}
    if len(rom.banks) <= POT_BANK:
        return []
    bank = rom.banks[POT_BANK]
    pots = []
    offset = 0x100
    while bank[offset]:
        room = (bank[offset] & 3) << 8 | bank[offset + 1]
        tile = bank[offset + 2]
        x, y, index = tile & 0x0F, tile >> 4, bank[offset + 3] | bank[offset + 4] << 8
        if index >= 0x8000:  # (a tree with a seashell: patches/trees.py)
            offset += 5
            continue
        if room in DUNGEON_POTS:
            pots.append((room, x, y, index, DUNGEON_POTS[room][0], "pot"))
        elif (room, x, y) in trees:
            pots.append(trees[(room, x, y)] + (index, None, "tree"))  # (4 times)
        else:
            pots.append((room, x, y, index, None, kinds[(room, x, y)]))
        offset += 5
    return sorted(set(pots), key=lambda p: p[3])
