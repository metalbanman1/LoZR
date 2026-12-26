"""Trees and the Pegasus Boots. The crash into something solid (02:74FB) also calls TreeRammed (rst 8 $46,
patches/bank3e.asm/pots.asm), which calls TreeRam here. What was in the tree in front of Link comes out and flies to him as it
falls (TreeFall), so it lands on him from every side, never in water or behind the tree:
- what the game hides there (a seashell, a fairy, bombs: in all games). The game lets it fall only from some sides, and away from
  Link.
- the check of a tree (setting treesanity, the trees of locations/overworldTrees.py): its item and its taken bit are a spot's
  (patches/pots.py: the same numbering). It replaces what the game hid in the same tree.
A tree with the color of a check (patches/spotcolors.py; one with a seashell too) loses it slowly from the ram on (Fades: the
LoZR core blends its tiles, command 16). Once Link has the item (PotPick) TreeRedraw draws it without the color, which no one sees.
Only with the real boots, as bombable walls: pseudo boots run without them."""
import binascii
import assembler
from assembler import ASM
from locations.pot import POT_BANK
from patches import banks

TREE_BANK = banks.TREES
FADES = 0xCE40      # the trees that lose their color, 7 bytes each: how far (0: not, 128: it is gone), its place in the BG map (tiles: x,
FADE_N = 3          # y), frames since the ram (0: free), its spot's index (2 bytes), tiles left to draw again
STUB = 0x7FD8       # bank 2, free
CELL_ROOM, CELL_I = 0xDF10, 0xDF11  # patches/freecamera.py's
PICKED = 0xCE72     # WRAM (the game uses none of $C5E0-$CE7F): not 0: a check was picked up; the index of its spot (2 bytes)
FALL = 0xCE75       # frames left for a check's item to get to Link (0: none; patches/pots.py too), its spot's index (2 bytes); then the same for what the
                    # game hid there: frames, its entity type; and TreeFall's: the type it looks for

def seashellTrees(item_list):
    """The two trees with a seashell, as spots: colored like the others while it is there. Their index: the address of the
    room's status, whose bit 4 tells"""
    from locations.overworldTrees import SEASHELL_TREES
    checks = {item.nameId for item in item_list}
    return [(room, x, y, 0xD800 + room, None, "tree") for room, x, y in SEASHELL_TREES if "0x%03X" % room in checks]


def addTrees(rom, pots, camera):
    import patches.freecamera
    from patches import chestcolors
    from patches.pots import spotTiles
    patches.freecamera.expandRom(rom)
    table = bytearray()
    count = 0
    for room, x, y, index, dungeon, kind in spotTiles([p for p in pots if p[5] == "tree"]):
        obj = chestcolors.displayObjects(rom, room)[x + y * 10]
        bank, addr = chestcolors.attributeTable(rom, room, None)
        # a tile: room, place, its spot, the 4 attributes it has without a check
        table += bytes([room, y << 4 | x, index & 0xFF, index >> 8]) + rom.banks[bank][addr - 0x4000 + obj * 4:addr - 0x4000 + obj * 4 + 4]
        count += 1
    assembler.const("TREE_CAMERA", 1 if camera else 0)
    code = binascii.unhexlify(ASM("""
        jp   TreeRam                ; $4000
        jp   TreeFrame              ; $4003
    CellDraw:                       ; $4006: with the free camera, its routine (setCamera; bank $40)
        db   $00, $00

    TreeRam:
        ld   a, [$DBA5]             ; wIsIndoor
        and  a
        ret  nz
        ld   hl, $DB00              ; the real boots, anywhere in the inventory (as patches/bootsbreak.py)
        ld   c, $0C
    findBoots:
        ld   a, [hl+]
        cp   $08                    ; INVENTORY_PEGASUS_BOOTS
        jr   z, haveBoots
        dec  c
        jr   nz, findBoots
        xor  a                      ; pseudo boots: nothing falls, the game's own things neither
        ld   [$C178], a             ; wPegasusBootsCollisionCountdown
        ret
    haveBoots:
        ldh  a, [$FF9E]             ; hLinkDirection: 0 right, 1 left, 2 up, 3 down
        ld   e, a
        ld   d, $00
        ld   c, $03                 ; the point in front of him, then 5 pixels to either side of it
    nextPoint:
        push bc
        push de
        call Point                  ; b, c: its place in the room (it can be in the next one)
#IF TREE_CHECKS
        push bc
        call TileOf                 ; d: its room, e: its tile there
        call FindTree               ; bc: the spot's index
        jr   nc, noTree
        bit  7, b                   ; (a seashell: Hidden)
        jr   nz, noTree
        call Check
        pop  bc
        pop  de
        pop  bc
        xor  a                      ; it replaces what the game hid there: that never comes out
        ld   [$C178], a
        ret
    noTree:
        pop  bc
#ENDIF
        call Hidden
        pop  de
        pop  bc
        dec  c
        jr   nz, nextPoint
        ret

#IF TREE_CHECKS
    Check:
        ; bc: a spot's index: its item comes out, if it was not taken yet and does not lie there already
        call Lying
        ret  c
        push bc
        ld   a, $%(pot_bank)02X     ; PotSpawnAt (patches/pots.py): its item, if it was not taken yet
        ld   [$DE01], a             ; wFarcallBank
        ld   a, $40
        ld   [$DE02], a
        ld   a, $06
        ld   [$DE03], a
        ld   a, $%(bank)02X
        ld   [$DE04], a
        call $0BD7                  ; Farcall
        ld   a, $3E                 ; (back to rst 8's bank)
        ld   [$DE04], a
        pop  bc
        dec  h
        ret  nz
        ld   a, [$C179]             ; wPegasusBootsCollisionPosX: from the tree
        ld   hl, $C200
        add  hl, de
        ld   [hl], a
        ld   a, [$C17A]
        ld   hl, $C210
        add  hl, de
        ld   [hl], a
        ld   hl, $C310              ; wEntitiesPosZTable
        add  hl, de
        ld   [hl], $20
        ld   hl, $C320
        add  hl, de
        ld   [hl], $00
        ld   hl, $C220              ; their signs
        add  hl, de
        ld   [hl], $00
        ld   hl, $C230
        add  hl, de
        ld   [hl], $00
        ld   hl, $%(fall)04X
        ld   [hl], 120
        inc  hl
        ld   a, c
        ld   [hl+], a
        ld   [hl], b
#IF TREE_REDRAW
        jp   StartFade
#ELSE
        ret
#ENDIF
#ENDIF

    Hidden:
        ; b, c: a place in the room: what the game hid in the tree there comes out (as 03:626B, from any side). Keeps bc
        ld   e, $0F
        ld   d, $00
    hiddenSlot:
        ld   hl, $C280              ; wEntitiesStatusTable
        add  hl, de
        ld   a, [hl]
        and  a
        jr   z, nextHidden
        ld   hl, $C3A0              ; wEntitiesTypeTable: something to pick up
        add  hl, de
        ld   a, [hl]
        sub  $2D                    ; ENTITY_DROPPABLE_HEART to ENTITY_DROPPABLE_SECRET_SEASHELL
        cp   $11
        jr   nc, nextHidden
        ld   hl, $C2D0              ; wEntitiesPrivateState3Table: 1: until the boots shake it out (2: buried)
        add  hl, de
        ld   a, [hl]
        dec  a
        jr   nz, nextHidden
        ld   hl, $C3E0              ; wEntitiesRoomTable
        add  hl, de
        ldh  a, [$FFF6]
        cp   [hl]
        jr   nz, nextHidden
        ld   hl, $C200              ; it is in the middle of the tree's 2 x 2 tiles
        add  hl, de
        ld   a, b
        add  a, 16
        sub  [hl]
        cp   32
        jr   nc, nextHidden
        ld   hl, $C210
        add  hl, de
        ld   a, c
        add  a, 24
        sub  [hl]
        cp   32
        jr   c, hidden
    nextHidden:
        dec  e
        bit  7, e
        jr   z, hiddenSlot
        ret
    hidden:
        ld   hl, $C2D0              ; seen
        add  hl, de
        ld   [hl], d
        ld   hl, $C440
        add  hl, de
        ld   [hl], d
        ld   hl, $C2F0              ; wEntitiesPrivateCountdown1Table: not picked up yet
        add  hl, de
        ld   [hl], $18
        ld   hl, $C310              ; wEntitiesPosZTable
        add  hl, de
        ld   [hl], $20
        ld   hl, $C320
        add  hl, de
        ld   [hl], d
        ld   hl, $C450              ; how long it stays
        add  hl, de
        ld   [hl], $80
        ld   hl, $C3A0
        add  hl, de
        ld   a, [hl]
        ld   hl, $%(fall)04X + 3
        ld   [hl], 120
        inc  hl
        ld   [hl], a
#IF TREE_REDRAW
        cp   $3D                    ; ENTITY_DROPPABLE_SECRET_SEASHELL: its tree is colored too
        ret  nz
        push bc
        ldh  a, [$FFF6]
        ld   c, a
        ld   b, $D8                 ; (seashellTrees)
        call StartFade
        pop  bc
#ENDIF
        ret

    TreeFrame:
        ; each frame in the world
        call TreeFall
#IF TREE_REDRAW
        call Fades
        jp   TreeRedraw
#ELSE
        ret
#ENDIF

    TreeFall:
        ; what comes out of a tree goes to Link, 3 pixels a frame each way, until he has it
        ld   a, [$C124]             ; (not while the room scrolls or a text is open)
        ld   b, a
        ld   a, [$C19F]
        or   b
        ret  nz
#IF POT_CHECKS
        ld   hl, $%(fall)04X
        ld   a, [hl]
        and  a
        jr   z, noCheck
        dec  [hl]
        ld   a, $30                 ; ENTITY_KEY_DROP_POINT
        ld   [$%(fall)04X + 5], a
        call FallAll
    noCheck:
#ENDIF
        ld   hl, $%(fall)04X + 3
        ld   a, [hl]
        and  a
        ret  z
        dec  [hl]
        inc  hl
        ld   a, [hl]
        ld   [$%(fall)04X + 5], a
        call FallAll
        ret  c
        xor  a                      ; he has it (another one there stays where it is)
        ld   [$%(fall)04X + 3], a
        ret

    FallAll:
        ; carry: it is there
        ld   b, $C2                 ; the slots' tables, then with the free camera its pages' (patches/freecamera.py PageHigh)
        call FallIn
#IF TREE_CAMERA
        ret  c
        ld   a, [$DD46]             ; (its ACTIVE)
        and  a
        ret  z
        ld   a, $04
        ldh  [$FF70], a
        ld   b, $D0
        call FallIn
        ld   b, $D3
        call nc, FallIn
        ld   b, $D6
        call nc, FallIn
        ld   b, $C6
        call nc, FallIn
        ld   b, $C9
        call nc, FallIn
        ld   a, $01                 ; (keeps the carry)
        ldh  [$FF70], a
#ENDIF
        ret

    FallIn:
        ; b: the high byte of 16 entities' tables -> carry: the item is one of them
        ld   e, $0F
    fallSlot:
        ld   h, b
        ld   a, $80                 ; wEntitiesStatusTable
        add  a, e
        ld   l, a
        ld   a, [hl]
        and  a
        jr   z, nextFall
        inc  h
        ld   a, $A0                 ; wEntitiesTypeTable
        add  a, e
        ld   l, a
        ld   a, [$%(fall)04X + 5]
        cp   [hl]
        jr   nz, nextFall
        dec  h
        cp   $30
        jr   nz, notCheck
        ld   a, $B0
        add  a, e
        ld   l, a
        ld   a, [$%(fall)04X + 2]
        or   $80
        cp   [hl]
        jr   nz, nextFall
        inc  h
        inc  h
        ld   a, $40
        add  a, e
        ld   l, a
        ld   a, [$%(fall)04X + 1]
        cp   [hl]
        jr   z, toLink
    nextFall:
        dec  e
        bit  7, e
        jr   z, fallSlot
        and  a
        ret
    notCheck:
        ld   a, $D0                 ; (another one, still hidden: wEntitiesPrivateState3Table)
        add  a, e
        ld   l, a
        ld   a, [hl]
        and  a
        jr   nz, nextFall
    toLink:
        ld   a, [$%(fall)04X + 5]
        cp   $2F                    ; ENTITY_DROPPABLE_FAIRY
        jr   z, fairy
        ld   h, b
        ld   a, $E0                 ; its countdown: Link holds it up
        add  a, e
        ld   l, a
        ld   a, [hl]
        and  a
        jr   nz, there2
        jr   notHeld
    fairy:                          ; it hovers, and Link takes it where it is drawn: down to him
        ld   h, b
        inc  h
        ld   a, $10                 ; wEntitiesPosZTable
        add  a, e
        ld   l, a
        ld   a, [hl]
        and  a
        jr   z, notHeld
        dec  [hl]
        jr   z, notHeld
        dec  [hl]
    notHeld:
        ld   h, b
        ld   a, $40                 ; wEntitiesSpeedXTable, Y
        add  a, e
        ld   l, a
        ld   [hl], $00
        ld   a, $50
        add  a, e
        ld   l, a
        ld   [hl], $00
        inc  h
        ld   a, $20                 ; its speed up: it came down and would bounce. It stays down, so Link has it as he lands
        add  a, e
        ld   l, a
        ld   a, [hl]
        dec  a
        bit  7, a
        jr   nz, down
        ld   [hl], $00
        ld   a, $10
        add  a, e
        ld   l, a
        ld   [hl], $00
    down:
                                    ; wEntitiesRoomTable: its place is in that room, so where Link is seen from there
        ld   a, $E0
        add  a, e
        ld   l, a
        ld   d, [hl]
        ldh  a, [$FFF6]             ; hMapRoom
        sub  d
        ld   d, a                   ; (rooms apart: Y in the high half, X in the low one, which borrows from it)
        and  $0F
        swap a
        ld   c, a
        add  a, a
        add  a, a
        add  a, a
        add  a, c
        add  a, c                   ; * 160
        ld   c, a
        ldh  a, [$FF98]             ; hLinkPositionX
        add  a, c
        ld   d, 8
        ld   h, 145
        call InRoom
        ld   h, b
        ld   l, e
        call Step
        ld   a, l
        add  a, $10
        ld   l, a
        push hl
        ld   a, [$FFF6]
        swap a
        ld   c, a
        ld   h, b
        inc  h
        ld   a, $E0
        add  a, e
        ld   l, a
        ld   a, [hl]
        swap a
        xor  c
        rrca                        ; an odd number of rooms apart: * 128
        and  $80
        ld   c, a
        ldh  a, [$FF99]
        add  a, c
        ld   d, 16
        ld   h, 125
        call InRoom
        pop  hl
        call Step
    there2:
        scf
        ret
    InRoom:
        ; a: where Link is, for the item: a seashell stays in its room (its flag is the room's): at least d, less than d + h
        ld   c, a
        ld   a, [$%(fall)04X + 5]
        cp   $3D
        ld   a, c
        ret  nz
        sub  d
        cp   h
        jr   c, inside
        cp   $C0                    ; past the far side, or before the near one
        ld   a, h
        dec  a
        jr   c, inside
        xor  a
    inside:
        add  a, d
        ret

    Step:                           ; [hl] 3 closer to a
        ld   c, a
        sub  [hl]
        ret  z
        jr   c, less
        cp   $04
        jr   c, there
        ld   a, [hl]
        add  a, $03
        ld   [hl], a
        ret
    less:
        cp   $FD
        jr   nc, there
        ld   a, [hl]
        sub  $03
        ld   [hl], a
        ret
    there:
        ld   [hl], c
        ret

    Point:
        ; e: Link's direction, c: which point (3-1)
        ld   hl, Side
        ld   b, $00
        add  hl, bc
        ld   b, [hl]                ; how far to the side
        ld   hl, AheadX
        add  hl, de
        ldh  a, [$FF98]             ; hLinkPositionX
        add  a, [hl]
        ld   c, a
        ld   hl, AheadY
        add  hl, de
        ldh  a, [$FF99]             ; hLinkPositionY
        add  a, [hl]
        bit  1, e
        jr   nz, vertical
        add  a, b
        ld   b, c
        ld   c, a
        ret
    vertical:
        push af
        ld   a, c
        add  a, b
        ld   b, a
        pop  af
        ld   c, a
        ret
    Side:
        db   $00, $FB, $05, $00     ; (from 1)
    AheadX:
        db   $07, $F9, $00, $00
    AheadY:
        db   $F8, $F8, $F0, $04

    TileOf:
        ldh  a, [$FFF6]             ; hMapRoom
        ld   d, a
        ld   a, b
        cp   $F0
        jr   nc, left
        cp   160
        jr   c, columnDone
        inc  d
        sub  160
        jr   columnDone
    left:
        dec  d
        add  a, 160
    columnDone:
        swap a
        and  $0F
        ld   e, a
        ld   a, c
        cp   $F0
        jr   nc, above
        cp   128
        jr   c, rowDone
        sub  128
        ld   c, a
        ld   a, d
        add  a, $10
        jr   otherRow
    above:
        add  a, 128
        ld   c, a
        ld   a, d
        sub  $10
    otherRow:
        ld   d, a
        ld   a, c
    rowDone:
        and  $F0
        or   e
        ld   e, a
        ret

#IF TREE_CHECKS
    FindTree:
        ; d: a room, e: a tile there -> carry, bc: the index of the check in the tree there
        ld   hl, Trees
        ld   c, %(count)d
    findTile:
        ld   a, [hl+]
        cp   d
        jr   nz, otherRoom
        ld   a, [hl+]
        cp   e
        jr   nz, otherTile
        ld   c, [hl]
        inc  hl
        ld   b, [hl]
        scf
        ret
    otherRoom:
        inc  hl
    otherTile:
        ld   a, l
        add  a, $06
        ld   l, a
        jr   nc, noCarry
        inc  h
    noCarry:
        dec  c
        jr   nz, findTile
        and  a
        ret

    Lying:
        ; bc: a spot's index -> carry: its item lies on the ground already. Keeps bc
        ld   e, $0F
        ld   d, $00
    slot:
        ld   hl, $C280              ; wEntitiesStatusTable
        add  hl, de
        ld   a, [hl]
        and  a
        jr   z, nextSlot
        ld   hl, $C3A0              ; wEntitiesTypeTable
        add  hl, de
        ld   a, [hl]
        cp   $30                    ; ENTITY_KEY_DROP_POINT
        jr   nz, nextSlot
        ld   hl, $C2B0
        add  hl, de
        ld   a, b
        or   $80
        cp   [hl]
        jr   nz, nextSlot
        ld   hl, $C440
        add  hl, de
        ld   a, c
        cp   [hl]
        jr   nz, nextSlot
        scf
        ret
    nextSlot:
        dec  e
        bit  7, e
        jr   z, slot
        and  a
        ret
#ENDIF

#IF TREE_REDRAW
    StartFade:
        ; bc: a spot's index: its tree loses its color from now on -> carry: it does (or did already), z: it is no tree's
        call FadeOf
        ret  c
        ld   hl, Trees              ; its first tile: the top left one
        ld   e, %(count)d
    findFirst:
        push hl
        inc  hl
        inc  hl
        ld   a, [hl+]
        cp   c
        jr   nz, notFirst
        ld   a, [hl]
        cp   b
        jr   z, first
    notFirst:
        pop  hl
        ld   a, l
        add  a, $08
        ld   l, a
        jr   nc, noCarry3
        inc  h
    noCarry3:
        dec  e
        jr   nz, findFirst
        xor  a
        ret                         ; (another seashell)
    first:
        pop  hl
        ld   a, [hl+]
        ld   d, a                   ; its room
        ld   e, [hl]                ; its place there (YX)
        push de
        ld   hl, $%(fades)04X + 3
        ld   de, 7
        ld   a, [hl]
        and  a
        jr   z, free
        add  hl, de
        ld   a, [hl]
        and  a
        jr   z, free
        add  hl, de
        ld   a, [hl]
        and  a
        jr   z, free
        pop  de                     ; (all in use)
        and  a
        ret
    free:
        pop  de
        ld   [hl], $01
        inc  hl
        ld   a, c
        ld   [hl+], a
        ld   a, b
        ld   [hl+], a
        xor  a
        ld   [hl], a
        ld   a, l
        sub  $04                    ; its place in the BG map: wBGOrigin ($C12E, $C12F: where the current room's is), the rooms
        ld   l, a                   ; between them (20 x 16 tiles), its place in its own
        ldh  a, [$FFF6]
        swap a
        ld   b, a
        ld   a, d
        swap a
        sub  b                      ; (rooms down, in the low bits)
        swap a                      ; * 16
        and  $F0
        ld   b, a
        ld   a, e
        swap a
        and  $0F
        add  a, a
        add  a, b
        ld   b, a
        ld   a, [$C12F]
        swap a
        srl  a
        and  $07
        ld   c, a
        ld   a, [$C12E]
        and  $03
        add  a, a
        add  a, a
        add  a, a
        or   c
        add  a, b
        and  $1F
        ld   [hl-], a               ; y
        ldh  a, [$FFF6]
        and  $0F
        ld   b, a
        ld   a, d
        and  $0F
        sub  b
        add  a, a
        add  a, a
        ld   b, a
        add  a, a
        add  a, a
        add  a, b                   ; * 20
        ld   b, a
        ld   a, e
        and  $0F
        add  a, a
        add  a, b
        ld   b, a
        ld   a, [$C12F]
        add  a, b
        and  $1F
        ld   [hl], a                ; x
        scf
        ret

    FadeOf:
        ; bc: a spot's index -> carry: its tree is one of FADES, hl: its byte 6. Keeps bc
        ld   hl, $%(fades)04X + 3
        ld   d, %(fade_n)d
    fadeSlot:
        ld   a, [hl+]
        and  a
        jr   z, notThis
        ld   a, [hl+]
        cp   c
        jr   nz, notThis2
        ld   a, [hl+]
        cp   b
        scf
        ret  z
        jr   notThis3
    notThis:
        inc  hl
    notThis2:
        inc  hl
    notThis3:
        inc  hl
        inc  hl
        inc  hl
        inc  hl
        dec  d
        jr   nz, fadeSlot
        and  a
        ret

    Fades:
        ; each frame in the world. A check that was picked up: its tree can be drawn again
        ld   hl, $%(picked)04X
        ld   a, [hl+]
        and  a
        jr   z, noPick
        ld   a, [hl+]
        ld   c, a
        ld   b, [hl]
        push bc
        call StartFade              ; (it does already)
        pop  bc
        jr   c, tiles
        jr   nz, noPick             ; (once one of FADES is free)
        jr   picked
    tiles:
        call FadeOf
        ld   [hl], $04
    picked:
        xor  a
        ld   [$%(picked)04X], a
    noPick:
        ld   hl, $%(fades)04X
        ld   c, %(fade_n)d
    advance:
        push hl
        inc  hl
        inc  hl
        inc  hl
        ld   a, [hl]
        and  a
        jr   z, nextFade
        cp   249                    ; a while after it is gone: free again, unless its tiles still wait
        jr   c, further
        inc  hl
        inc  hl
        inc  hl
        ld   a, [hl]
        and  a
        jr   nz, nextFade
        dec  hl
        dec  hl
        dec  hl
        ld   a, [hl]
        cp   253
        jr   c, further
        ld   [hl], $00
        pop  hl
        push hl
        ld   [hl], $00
        jr   nextFade
    further:
        inc  a
        ld   [hl], a
        ld   b, a
        srl  a                      ; * 1.25: gone after 103 frames
        srl  a
        add  a, b
        jr   c, gone
        cp   $80
        jr   c, howFar
    gone:
        ld   a, $80
    howFar:
        pop  hl
        push hl
        ld   [hl], a
    nextFade:
        pop  hl
        ld   de, 7
        add  hl, de
        dec  c
        jr   nz, advance
        ldh  a, [$FF7E]             ; the LoZR core, with command 16
        cp   $5A
        ret  nz
        ldh  a, [$FF7C]
        cp   $01
        ret  nz
        ld   hl, $DDB0              ; its parameters
        ld   a, $%(fades)04X & $FF
        ld   [hl+], a
        ld   a, $%(fades)04X >> 8
        ld   [hl+], a
        ld   a, %(fade_n)d
        ld   [hl+], a
        ld   [hl], 7
        ld   a, 16
        ldh  [$FF7F], a
        ret

    TreeRedraw:
        ; each frame in the world: a tree without its color, whose check Link has, is drawn again a tile a frame
        ld   hl, $%(fades)04X
        ld   c, %(fade_n)d
    findGone:
        ld   a, [hl]
        cp   $80
        jr   nz, notGone
        push hl
        ld   de, 6
        add  hl, de
        ld   a, [hl]
        pop  hl
        and  a
        jr   nz, redraw
    notGone:
        ld   de, 7
        add  hl, de
        dec  c
        jr   nz, findGone
        ret
    redraw:
        ld   a, [$DB96]             ; wGameplaySubtype: the room is up,
        cp   $07
        ret  nz
        ld   a, [$C16B]             ; (faded in)
        cp   $04
        ret  nz
        push hl
        ld   a, [$C124]             ; not scrolling,
        ld   hl, $C19F              ; no text box over it, and nothing else to draw
        or   [hl]
        ld   hl, $DC90
        or   [hl]
        pop  hl
        ret  nz
#IF TREE_CAMERA
        ld   a, [$DC90]             ; room in the draw commands? (as its CheckSpace)
        cp   $0B
        ret  nc
        ld   a, [$D600]
        cp   $D3
        ret  nc
#ENDIF
        inc  hl
        inc  hl
        inc  hl
        inc  hl
        ld   c, [hl]                ; its spot
        inc  hl
        ld   b, [hl]
        inc  hl
#IF TREE_CAMERA
        ld   a, [hl]
        cp   $04                    ; first its marks (patches/freecamera.py MarkSetup): the tree has none any more
        jr   nz, marked
        push hl
        push bc
        ld   hl, $6000
        ld   a, $%(mark_bank)02X
        call BankCall
        pop  bc
        pop  hl
    marked:
#ENDIF
        ld   e, [hl]
        dec  [hl]
        jr   nz, more
        dec  hl
        dec  hl
        dec  hl
        ld   [hl], 249              ; the last one: free in a few frames
    more:
        ld   hl, Trees
        ld   d, %(count)d
    findOwn:
        push hl
#IF TREE_CAMERA
#ELSE
        ldh  a, [$FFF6]
        cp   [hl]
        jr   nz, notOwn
#ENDIF
        inc  hl
        inc  hl
        ld   a, [hl+]
        cp   c
        jr   nz, notOwn
        ld   a, [hl]
        cp   b
        jr   nz, notOwn
        dec  e
        jr   z, drawTile
    notOwn:
        pop  hl
        ld   a, l
        add  a, $08
        ld   l, a
        jr   nc, noCarry2
        inc  h
    noCarry2:
        dec  d
        jr   nz, findOwn
        ret
    drawTile:
        pop  hl
#IF TREE_CAMERA
        ld   a, [$%(cell_room)04X]  ; the camera draws it, wherever its room is on the screen: CellDraw, with that tile for a moment
        ld   b, a
        ld   a, [$%(cell)04X]
        ld   c, a
        push bc
        ld   a, [hl+]
        ld   [$%(cell_room)04X], a
        ld   a, [hl]                ; YX -> Y * 10 + X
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
        ld   [$%(cell)04X], a
        ld   a, [CellDraw]
        ld   l, a
        ld   a, [CellDraw + 1]
        ld   h, a
        call CameraCall
        pop  bc
        ld   a, c
        ld   [$%(cell)04X], a
        ld   a, b
        ld   [$%(cell_room)04X], a
        ret
    CameraCall:
        ld   a, $40
    BankCall:                       ; hl in bank a, then back here (as extra.asm's FarBank: the routines make farcalls of their own)
        ld   e, a
        ld   a, $%(bank)02X
        push af
        ld   a, e
        jp   $3FF5
#ELSE
        inc  hl
        ld   a, [hl+]               ; its place (YX)
        inc  hl
        inc  hl
        push hl
        ld   b, a
        and  $F0
        ldh  [$FFCD], a             ; hIntersectedObjectTop
        ld   a, b
        swap a
        and  $F0
        ldh  [$FFCE], a             ; hIntersectedObjectLeft
        call $2887                  ; its place in the BG map: hIntersectedObjectBGAddressHigh/Low
        pop  de
        ld   hl, $DC91              ; wDrawCommandVRAM1: two rows of 2 attributes
        ldh  a, [$FFD0]
        ld   b, a
        call Row
        ld   a, b
        add  a, $20
        ld   b, a
        call Row
        ld   [hl], $00
        ld   a, $0A
        ld   [$DC90], a
        ret
    Row:
        ldh  a, [$FFCF]
        ld   [hl+], a
        ld   a, b
        ld   [hl+], a
        ld   a, $01
        ld   [hl+], a
        ld   a, [de]
        inc  de
        ld   [hl+], a
        ld   a, [de]
        inc  de
        ld   [hl+], a
        ret
#ENDIF
#ENDIF

    Trees:
        db   %(trees)s
    """ % {"pot_bank": POT_BANK, "bank": TREE_BANK, "picked": PICKED, "fades": FADES, "fade_n": FADE_N, "fall": FALL, "count": count, "mark_bank": banks.CAMERA_MARKS, "cell_room": CELL_ROOM, "cell": CELL_I, "trees": ", ".join("$%02X" % b for b in table or [0])}, 0x4000))
    assert count < 256 and len(code) <= 0x4000
    bank = rom.banks[TREE_BANK]
    assert not any(bank)
    bank[:len(code)] = code
    stub = ASM("push bc\ncall $1828\nld a, $46\nrst 8\npop bc\nret")
    rom.patch(0x02, STUB - 0x4000, "00" * (len(stub) // 2), stub)
    rom.patch(0x02, 0x34FB, ASM("jp $1828"), ASM("jp $%04X" % STUB))


def setCamera(rom, labels):
    """patches/freecamera.py: where its CellDraw is"""
    bank = rom.banks[TREE_BANK]
    if any(bank):
        bank[6:8] = labels["CELLDRAW"].to_bytes(2, "little")
