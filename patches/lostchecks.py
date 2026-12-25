# Checks are never lost (pot, bush, rock and enemy sanity). An enemy leaves its check however it ends: killed, fallen into a pit, sunk
# in water or lava, blown up by itself... and a check's item that falls in comes out again. It lies where the enemy was if that is
# a floor, else on the floor nearest to it that Link can walk to; when there is none (he swims, he is in the air over a pit), or
# when it falls in again (the vacuums' pits), he gets it at once.
#
# Bank LOST_BANK: the code at $4000, KINDS (what each object is to an item, outdoors and indoors). EntityGone (rst 8 $3F,
# patches/bank3e.asm/enemies.asm): an entity's slot is empty at the end of its turn (AnimateEntity, 00:3A18): with the free
# camera patches/freecamera.py AnimateBc looks at that, else the code this puts at 00:0728. EnemyDrop: an enemy dies (rst 8 $2C,
# EnemyKilled) or a hit turns it into a fairy ($41, EnemyTurned). EnemyHeir (rst 8 $40): an enemy that is a new entity than the one
# its room lists. Which enemy holds which check: patches/enemydrops.py; the items: patches/pots.py.
import binascii
from assembler import ASM
from patches import banks
import patches.enemydrops
import patches.freecamera
from locations.pot import POT_BANK

LOST_BANK = banks.LOST_CHECKS
KINDS = 0x4E00

FLOOR = patches.enemydrops.FLOOR_PHYSICS  # the objects' physics: Link walks there, and an item can lie there
WALK = {0x09, 0x71, 0x72, 0x73, 0x7C, 0x7D, 0x7E, 0x7F, 0xF0, 0xF1, 0xF2, 0xF3}  # he walks there: open doors, conveyors...

CODE = """
    jp   EntityGone             ; $4000
    jp   EnemyDrop              ; $4003
    jp   EnemyHeir              ; $4006

LOST_MAP := $CC00               ; (scratch: the game clears this memory at every door) $A0 bytes, a cell each ($11 + YX, as
                                ; wRoomObjects): 0: Link can walk there and the fill has not been there yet
LOST_CELLS := $CD00             ; the fill's cells, one after the other
LOST_X := $CD60                 ; where the check was,
LOST_Y := $CD61
LOST_LIVE := $CD62              ; non-zero: with an enemy still there (it dies),
LOST_TX := $CD63                ; its column and row (1 on),
LOST_TY := $CD64
LOST_NOT := $CD65               ; and the cell its item fell in: not there again (0: an enemy's);
LOST_AGAIN := $CD66             ; non-zero: it had fallen in before

#IF ENEMY_CHECKS
; bc: an enemy that dies. Its check comes out and nothing else does; a miniboss whose check was taken drops a heart or rupees
EnemyDrop:
    call Note
    push bc
    call Far                    ; EnemyDead: bc its check (b $FF: none), e: $80 for a miniboss's
    db   ENEMY_BANK, $09
    ld   a, b
    inc  a
    jr   z, .none
    push de
    call Far                    ; PotSpawnAt: h 1 and de the item's entity, h 0: taken
    db   POT_BANK, $06
    ld   a, h
    pop  hl                     ; (l: e, above)
    pop  bc
    and  a
    jr   z, .taken
    call EnemyOut
    call Place
    ld   a, $FF
    jr   .drop
.taken:
    ld   a, l
    and  a
    jr   z, Back                ; an enemy: its own drop
    ldh  a, [$FFE7]
    and  $01
    add  a, $2D                 ; ENTITY_DROPPABLE_HEART, ENTITY_DROPPABLE_RUPEE
.drop:
    ld   hl, $C4E0              ; wEntitiesDroppedItemTable
    add  hl, bc
    ld   [hl], a
    jr   Back
.none:
    pop  bc
#ELSE
EnemyDrop:
EnemyHeir:
#ENDIF
Back:                           ; (the farcalls to here go back to bank $3E)
    ld   a, $3E
    ld   [$DE04], a
    ret

; bc: an entity whose slot is empty after its turn. A check's item that was not taken, or an enemy that still held its check (it was
; not killed): the check comes out
EntityGone:
    ld   a, [$C124]             ; wRoomTransitionState: a scroll, what stays behind goes
    and  a
    ret  nz
    ld   hl, $C3E0              ; wEntitiesRoomTable: not of the room whose turn it is: left behind too
    add  hl, bc
    ldh  a, [$FFF6]
    cp   [hl]
    ret  nz
    call Note
    ld   hl, $C3A0              ; wEntitiesTypeTable
    add  hl, bc
    ld   a, [hl]
    cp   $30                    ; ENTITY_KEY_DROP_POINT
    jr   nz, .enemy
    ld   hl, $C2B0              ; a check's: wEntitiesPrivateState1 bit 7, the index there and in 4 (patches/pots.py)
    add  hl, bc
    ld   a, [hl]
    bit  7, a
    ret  z
    push af
    call Cell
    ld   a, l
    ld   [LOST_NOT], a
    ld   hl, $C2D0              ; (wEntitiesPrivateState3: .out, below)
    add  hl, bc
    ld   a, [hl]
    ld   [LOST_AGAIN], a
    ld   hl, $C440
    add  hl, bc
    ld   c, [hl]
    pop  af
    and  $7F
    ld   b, a
    jr   .out
.enemy:
#IF ENEMY_CHECKS
    call Far                    ; EnemyGone: bc its check, b $FF: none
    db   ENEMY_BANK, $0F
    ld   a, b
    inc  a
    jr   z, Back
#ELSE
    ret
#ENDIF
.out:
    call Far                    ; PotSpawnAt
    db   POT_BANK, $06
    ld   a, h
    and  a
    jr   z, Back
    ld   a, [LOST_NOT]
    and  a
    jr   nz, .item
#IF ENEMY_CHECKS
    call EnemyOut
#ENDIF
    jr   .place
.item:
    ld   hl, $C2D0
    add  hl, de
    ld   [hl], a
.place:
    call Place
    jr   Back

; Entity bc: where it is (Place). Keeps bc, de
Note:
    ld   hl, $C200
    add  hl, bc
    ld   a, [hl]
    ld   [LOST_X], a
    ld   hl, $C210
    add  hl, bc
    ld   a, [hl]
    ld   [LOST_Y], a
    ld   hl, $C280
    add  hl, bc
    ld   a, [hl]
    ld   [LOST_LIVE], a
    xor  a
    ld   [LOST_NOT], a
    ld   [LOST_AGAIN], a
    ret

; The routine the two bytes after the call name (a bank, the low byte of its entry at $4000), with bc and de; its bc, de, hl and
; carry come back
Far:
    pop  hl
    ld   a, [hl+]
    ld   [$DE01], a             ; wFarcallBank
    ld   a, [hl+]
    ld   [$DE03], a
    push hl
    ld   a, $40
    ld   [$DE02], a
    ld   a, LOST_BANK
    ld   [$DE04], a             ; wFarcallReturnBank
    jp   $0BD7

#IF ENEMY_CHECKS
; The check the last EnemyDead or EnemyGone found is out: its enemy holds none any more. Keeps bc, de
EnemyOut:
    call Far
    db   ENEMY_BANK, $12
    ret

; bc: a bush crawler that loses its bush (07:4198: the bush stays this entity, the crawler is a new one), or what makes the
; graveyard's zombies (18:63D4). The new entity, as the game's code made it; it is the one to kill: the check goes with it
EnemyHeir:
    ld   a, LOST_BANK           ; (the trampolines come back to wCurrentBank)
    ld   [$DBAF], a
    ldh  a, [$FFEB]             ; hActiveEntityType
    cp   $BF                    ; ENTITY_ZOMBIE
    jr   z, .zombie
    ld   a, $BB                 ; ENTITY_BUSH_CRAWLER
    call $3B86                  ; SpawnNewEntity_trampoline
    jr   c, .done
    ld   hl, $C2B0
    add  hl, de
    ld   [hl], $02
    ld   hl, $C2E0
    add  hl, de
    ld   [hl], $40
    jr   .made
.zombie:
    ld   e, $05
    call $3B98                  ; SpawnNewEntityInRange_trampoline
    jr   c, .done
    ld   hl, $C2B0
    add  hl, de
    ld   [hl], $01
    ld   hl, $C340
    add  hl, de
    res  6, [hl]
.made:
    ldh  a, [$FFD7]
    ld   hl, $C200
    add  hl, de
    ld   [hl], a
    ldh  a, [$FFD8]
    ld   hl, $C210
    add  hl, de
    ld   [hl], a
    call Far                    ; EnemyHeld: carry: bc holds a check
    db   ENEMY_BANK, $15
    jr   nc, .done
    ld   hl, $C370              ; the room it comes from (patches/freecamera.py SHEET_ROOM), its number there
    add  hl, bc
    ld   a, [hl]
    ld   hl, $C370
    add  hl, de
    ld   [hl], a
    ld   hl, $C460              ; wEntitiesLoadOrderTable
    add  hl, bc
    ld   a, [hl]
    push hl
    ld   hl, $C460
    add  hl, de
    ld   [hl], a
    pop  hl
    ldh  a, [$FFEB]
    cp   $BF
    jr   z, .done               ; (the maker of zombies makes more)
    ld   [hl], $FF
.done:
    ld   a, $3E
    ld   [$DBAF], a
    jp   Back
#ENDIF

; The item de, just made, goes where its check was (Note)
Place:
    ldh  a, [$FFF9]             ; hIsSideScrolling
    and  a
    jr   z, .topView
    ld   a, [LOST_LIVE]         ; side view: out of an enemy that dies: it hops up there and falls to the ground
    and  a
    jr   z, .give               ; (gone: out of the picture, in lava)
    ld   hl, $C250              ; wEntitiesSpeedYTable (there is no height there)
    add  hl, de
    ld   [hl], $F0
.there:
    ld   a, [LOST_X]
    ld   hl, $C200
    add  hl, de
    ld   [hl], a
    ld   a, [LOST_Y]
    ld   hl, $C210
    add  hl, de
    ld   [hl], a
    ret
.topView:
    call Cell
    jr   c, .search             ; past its room's edge
    ld   a, [LOST_NOT]
    and  a
    jr   nz, .search
    ld   h, $D7                 ; wRoomObjects
    call Kind
    jr   nz, .search
    ld   a, [LOST_LIVE]         ; a floor: there
    and  a
    jr   nz, .there
    jr   .cell                  ; (gone: in the middle of the cell, not on the edge it went over)
.search:
    ld   a, [LOST_AGAIN]
    and  a
    jr   nz, .give
    call Search
    jr   c, .cell
.give:                          ; Link gets it at once, as if the boomerang had brought it (wEntitiesPrivateState5: 03:62AF
    ld   hl, $C390              ; PickableHandleGrabbedByItemIfNeeded: held by an entity that is not one)
    add  hl, de
    ld   a, e
    inc  a
    ld   [hl], a
    call Cell
.cell:                          ; the middle of cell l
    ld   a, l
    sub  $11
    ld   l, a
    push hl
    swap a
    and  $F0
    add  a, $08
    ld   hl, $C200
    add  hl, de
    ld   [hl], a
    pop  hl
    ld   a, l
    and  $F0
    add  a, $10
    ld   hl, $C210
    add  hl, de
    ld   [hl], a
    ret

; l: the cell the check was in; carry: it was past its room's edge (l: the cell there). Keeps bc, de
Cell:
    push de
    ld   a, [LOST_X]
    ld   d, a
    ld   a, [LOST_Y]
    ld   e, a
    call CellAt
    pop  de
    ret

; d, e: X, Y in a room -> l: the cell; carry: past the room's edge (l: the cell there). Keeps bc, de
CellAt:
    ld   h, $00
    ld   a, d                   ; X: 0 to 159
    cp   160
    jr   c, .column
    inc  h
    cp   160 + 48
    ld   a, 159
    jr   c, .column
    xor  a
.column:
    swap a
    and  $0F
    ld   l, a
    ld   a, e                   ; Y: 8 to 135
    sub  8
    cp   128
    jr   c, .row
    inc  h
    cp   128 + 64
    ld   a, 127
    jr   c, .row
    xor  a
.row:
    and  $F0
    or   l
    add  a, $11
    ld   l, a
    ld   a, h
    cp   $01
    ccf
    ret

; hl: a cell of wRoomObjects -> a and z: 0: an item can lie there, 1: Link can walk there, 2: neither. Keeps bc, de, hl
Kind:
    push hl
    ld   l, [hl]
    ld   h, HIGH(KINDS_)
    ld   a, [$DBA5]             ; wIsIndoor
    and  a
    jr   z, .table
    inc  h
    ldh  a, [$FFF7]             ; hMapId: the Color Dungeon has its own
    inc  a
    jr   nz, .table
    inc  h
.table:
    ld   a, [hl]
    pop  hl
    and  a
    ret

; Carry: l: the cell nearest to where the check was (Note) that an item can lie on and Link can walk to; no carry: none. A fill of the
; room from the cell he is on; is he in another room (the free camera's), from the cells of the edge he would come in over
Search:
    push bc
    push de
    call Cell
    ld   a, l
    and  $0F
    ld   [LOST_TX], a
    ld   a, l
    swap a
    and  $0F
    ld   [LOST_TY], a
    ld   hl, LOST_MAP
    ld   a, $01
    ld   c, $A0
.clear:
    ld   [hl+], a
    dec  c
    jr   nz, .clear
    ld   hl, $D711
    ld   d, HIGH(LOST_MAP)
.object:
    call Kind
    cp   $02
    jr   z, .blocked
    ld   e, l
    xor  a
    ld   [de], a
.blocked:
    inc  l
    ld   a, l
    and  $0F
    cp   $0B
    jr   nz, .object
    ld   a, l
    add  a, 6
    ld   l, a
    cp   $91
    jr   c, .object
    ld   de, LOST_CELLS         ; de: the end of the cells
#IF FREE_CAMERA
    ld   a, [$DD6E]             ; CTX_CODE (patches/freecamera.py): the room whose turn it is: 0: Link's, else 1 + (dx + 1) * 4 + dy + 1
    and  a
    jr   nz, .elsewhere
#ENDIF
    push de
    ldh  a, [$FF98]             ; hLinkPositionX
    ld   d, a
    ldh  a, [$FF99]
    ld   e, a
    call CellAt
    pop  de
    call Reach
#IF FREE_CAMERA
    jr   .fill
.elsewhere:
    dec  a
    ld   b, a
    and  $03                    ; above his room: he comes in from below
    ld   l, $81
    jr   z, .row
    ld   l, $11
    dec  a
    jr   z, .beside
.row:
    ld   c, 10
.rowCell:
    call Reach
    inc  l
    dec  c
    jr   nz, .rowCell
.beside:
    srl  b
    srl  b                      ; left of his room: he comes in from the right
    ld   l, $1A
    jr   z, .column
    ld   l, $11
    dec  b
    jr   z, .fill
.column:
    ld   c, 8
.columnCell:
    call Reach
    ld   a, l
    add  a, $10
    ld   l, a
    dec  c
    jr   nz, .columnCell
#ENDIF
.fill:
    ld   bc, $FF00              ; b: the nearest one's distance, c: that cell
    ld   hl, LOST_CELLS
.next:
    ld   a, l
    cp   e
    jr   z, .done
    ld   a, [hl+]
    push hl
    ld   l, a
    ld   a, [LOST_NOT]
    cp   l
    jr   z, .around
    ld   h, $D7
    call Kind
    jr   nz, .around
    call Distance
    cp   b
    jr   nc, .around
    ld   b, a
    ld   c, l
.around:
    inc  l
    call Reach
    dec  l
    dec  l
    call Reach
    ld   a, l
    add  a, 1 + 16
    ld   l, a
    call Reach
    ld   a, l
    sub  32
    ld   l, a
    call Reach
    pop  hl
    jr   .next
.done:
    ld   l, c
    ld   a, b
    pop  de
    pop  bc
    cp   $FF
    ret

; Cell l is one of the fill's, when Link can walk there and it is new. de: the end of the cells. Keeps bc, l
Reach:
    ld   h, HIGH(LOST_MAP)
    ld   a, [hl]
    and  a
    ret  nz
    inc  [hl]
    ld   a, l
    ld   [de], a
    inc  e
    ret

; a: how far cell l is from where the check was (squared). Keeps bc, de, hl
Distance:
    push bc
    push de
    push hl
    ld   c, l
    ld   a, [LOST_TX]
    ld   b, a
    ld   a, c
    and  $0F
    call .square
    ld   d, a
    ld   a, [LOST_TY]
    ld   b, a
    ld   a, c
    swap a
    and  $0F
    call .square
    add  a, d
    pop  hl
    pop  de
    pop  bc
    ret
.square:
    sub  b
    jr   nc, .plus
    cpl
    inc  a
.plus:
    ld   hl, Squares
    add  a, l
    ld   l, a
    jr   nc, .read
    inc  h
.read:
    ld   a, [hl]
    ret

Squares:
    db   0, 1, 4, 9, 16, 25, 36, 49, 64, 81
"""


def addLostChecks(rom, enemies, camera):
    patches.freecamera.expandRom(rom)
    bank = rom.banks[LOST_BANK]
    assert not any(bank), "LOST_BANK in use"
    source = CODE.replace("KINDS_", "$%04X" % KINDS)
    for name, value in (("LOST_BANK", "$%02X" % LOST_BANK), ("ENEMY_BANK", "$%02X" % patches.enemydrops.ENEMY_BANK),
                        ("POT_BANK", "$%02X" % POT_BANK), ("FREE_CAMERA", "1" if camera else "0")):
        source = source.replace(name, value)
    code = binascii.unhexlify(ASM(source, 0x4000))
    assert len(code) <= KINDS - 0x4000, hex(len(code))
    bank[0:len(code)] = code
    for at, offset in ((KINDS, 0x0AD4), (KINDS + 0x100, 0x0BD4), (KINDS + 0x200, 0x0CD4)):  # (the objects' physics: outdoors, indoors)
        physics = rom.banks[0x08][offset:offset + 0x100]
        bank[at - 0x4000:at - 0x4000 + 0x100] = bytes(0 if p in FLOOR else 1 if p in WALK else 2 for p in physics)
    if not camera:
        # the entity loop's call of AnimateEntity: an empty slot after it: EntityGone. (In bytes of 00:06FA-07AE nothing runs, the
        # free camera's when it is on: patches/freecamera.py)
        rom.patch(0x00, 0x0728, "00" * 16, ASM("""
            call $3A18              ; AnimateEntity
            ld   hl, $C280          ; wEntitiesStatusTable
            add  hl, bc
            ld   a, [hl]
            and  a
            ret  nz
            ld   a, $3F
            rst  8
            ret
        """, 0x0728), fill_nop=True)
        rom.patch(0x00, 0x3A00, "CD183A", "CD2807")
    if enemies:
        rom.patch(0x03, 0x3295, "CD5B48", ASM("ld a, $41\nrst 8"))
        rom.patch(0x07, 0x0198, "3EBBCD863BD8F0D72100C21977F0D82110C2197721B0C219360221E0C2193640C9", ASM("ld a, $40\nrst 8\nret"), fill_nop=True)
        rom.patch(0x18, 0x23D4, "3EBF1E05CD983B381AF0D72100C21977F0D82110C2197721B0C21936012140C319CBB6C9", ASM("ld a, $40\nrst 8\nret"), fill_nop=True)
