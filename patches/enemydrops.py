# Enemy sanity (settings enemysanity): the enemies world_setup.enemies picked (worldSetup.py pickEnemies,
# logic/enemies.py) drop their item when killed. While they hold it they glow (setting enemycolor) and have a marker
# (enemymarker: a star, the item or a question mark).
#
# An enemy is its room and its load order (wEntitiesLoadOrderTable: its place in the room's entity list); a miniboss
# is its room and its type (some are spawned). Bank ENEMY_BANK: the code at $4000 (EnemyFind, EnemyMask, EnemyFrame,
# EnemyDead, EnemyDraw...), the table at TABLE (group, room, load order ($FF: the room's miniboss), index lo, index hi;
# group 0 ends it), the list for the spoiler log at READBACK, then the markers' tables, the colors.
# The item and its taken bit are a pot's (patches/pots.py: the same numbering, POT_BANK's items and PotSpawnAt).
#
# The game: DidKillEnemy (00:3F50) calls EnemyKilled (rst 8 $2C, patches/bank3e.asm/enemies.asm) in place of the
# drop handler: the item pops out (patches/lostchecks.py: also when it is not killed but gone some other way; the free
# camera's enemies keep their check when they walk into another room: Held). LoadRoomEntities
# (00:37FE, for the free camera's neighbour rooms too) calls EnemyRoom ($2E): EnemyMask notes the room's enemies with
# a check (E_RMASK: load orders 0-7, E_RMINI: its miniboss, by room). The sprite renderers' end (00:3C69, 00:3D47)
# calls EnemyDraw ($2D, then EnemyDraw here): a marked enemy's sprites (by its room, wEntitiesRoomTable) take the
# glow's palette and its marker goes in front of them. EnemyFrame (every frame, from MainLoop) drops a miniboss's
# check once its room's fight is over (some leave without dying); the glow and the star borrow sprite palettes (5, 7
# or 6, whichever no other sprite uses) and give them back.
import binascii
import math
from assembler import ASM
from patches import banks
from roomEditor import RoomEditor
import patches.freecamera
from locations.pot import POT_BANK

ENEMY_BANK = banks.ENEMY_DROPS
TABLE = 0x4800
READBACK = 0x5A00
ITEM_SPRITES = 0x7700  # (the item marker: copies of patches/bank3e.asm's sprite tables)
LARGE_SPRITES = 0x7800
TRAP_SPRITES = 0x7900
WALLET_SPRITES = 0x7910
RAINBOW_SPRITES = 0x7918
STAR_TILES = 0x7A80
STAR_COLORS = 0x7BE0
HOME_BASE = 0x7BFC  # (patches/freecamera.py addFreeCamera sets it)
MARKER = 0x7BFE
GLOW_ON = 0x7BFF
GLOW = 0x7C00
STAR_TILE = 0xD8  # (sprite tiles in VRAM bank 1: D8-E3 the star, E4-E5 the question mark)
QUESTION_TILE = 0xE4
MARKERS = {"none": 0, "star": 1, "item": 2, "question": 3}
OBJECT_PALETTES = (0x21, 0x1518)  # ObjectPalettes (21:5518): the sprite palettes 0-5 of every room

FLOOR_PHYSICS = {0x00, 0x03, 0x05, 0x06, 0x0A, 0x70}  # (ground, stairs, tall grass, shallow water...: walked on)

COLOR_SETS = {  # (light, dark), as patches/spotcolors.py's
    "purple": ((22, 9, 30), (11, 2, 17)),
    "red": ((31, 10, 8), (18, 2, 3)),
    "gold": ((31, 22, 2), (19, 9, 0)),
    "blue": ((8, 16, 31), (2, 5, 17)),
    "white": ((27, 28, 30), (14, 15, 18)),
}


def _group(room):
    return room >> 8 or 4  # as the pots' table: 1 indoors A, 2 indoors B, 3 the Color Dungeon, 4 the overworld


def _finalOrder(rom, room, x, y, entity):
    # The enemy's place in the room's entity list as patched (patches add and take away entities before it): by its tile
    entities = RoomEditor(rom, room).entities
    same = [n for n, (ex, ey, e) in enumerate(entities) if (ex, ey) == (x, y)]
    assert same, "the enemy at %d,%d of room %03X is gone" % (x, y, room)
    exact = [n for n in same if entities[n][2] == entity]
    order = (exact or same)[0]
    assert order < 16, "room %03X: the enemy at %d,%d is entity %d" % (room, x, y, order)
    return order


def _c15(lo, hi):
    v = lo | hi << 8
    return v & 31, (v >> 5) & 31, (v >> 10) & 31


def _lum(c):
    return c[0] * 0.3 + c[1] * 0.59 + c[2] * 0.11


def _mix(a, b, t):
    return tuple(int(round(x + (y - x) * t)) for x, y in zip(a, b))


def glowTable(rom, color):
    # 7 rows (the sprite palettes 0-5; 6: any other) of 8 steps from the palette's own colors to the glow's
    light, dark = COLOR_SETS[color]
    lighter = _mix(light, (31, 31, 31), 0.45)
    bank, addr = OBJECT_PALETTES
    data = rom.banks[bank][addr:addr + 48]
    out = bytearray()
    for row in range(7):
        if row < 6:
            base = [_c15(data[row * 8 + i * 2], data[row * 8 + i * 2 + 1]) for i in range(4)]
            colored = sorted((i for i in (1, 2, 3) if _lum(base[i]) >= 4), key=lambda i: -_lum(base[i]))
            tones = {1: [light], 2: [lighter, _mix(light, dark, 0.25)], 3: [lighter, light, dark]}.get(len(colored), [])
            target = list(base)
            for i, tone in zip(colored, tones):
                target[i] = tone
        else:
            base = target = [(31, 31, 31), dark, light, lighter]
        for step in range(8):
            for i in range(4):
                r, g, b = _mix(base[i], target[i], step / 7)
                v = r | g << 5 | b << 10
                out += bytes([v & 0xFF, v >> 8])
    return out


def addEnemyDrops(rom, enemies, color, marker, traps=False):
    patches.freecamera.expandRom(rom)
    bank = rom.banks[ENEMY_BANK]
    assert not any(bank), "ENEMY_BANK in use"
    code = binascii.unhexlify(ASM("""
    jp   EnemyFind              ; $4000
    jp   EnemyMask              ; $4003
    jp   EnemyFrame             ; $4006
    jp   EnemyDead              ; $4009
    jp   EnemyDraw              ; $400C
    jp   EnemyGone              ; $400F
    jp   EnemyOut               ; $4012
    jp   EnemyHeld              ; $4015

E_SEEN := $B530                 ; SRAM: a marked enemy was drawn (this frame)
REST_PALS := $C5EA              ; (0 without the free camera)
E_USED := $B531                 ; the palettes the other sprites used (a bit each)
E_BASE := $B532                 ; the marked enemy's own palette
E_LROOM := $B533                ; EnemyMask: the room it marks; E_LRING: its entry in E_RING
E_LRING := $B534
E_SPIN := $B536                 ; the star's frame (0-119)
E_DRAWN := $B537                ; the entities whose marker was drawn this frame (2 bytes, a bit each)
E_WHICH := $B542                ; the marked enemy being drawn: its load order ($FF: the miniboss)
E_DROOM := $B535                ; and its room
E_DPAGE := $B539                ; the page of those entities (the free camera's)
E_TEMP := $B543                 ; its marker's sprites (2 x 4 bytes)
E_TOP := $B54B                  ; the box of its sprites: the top, the left, the right (Box)
E_LEFT := $B54C
E_RIGHT := $B54D
E_SIGN := $B54E                 ; $5A once these are set up (MarkFrame)
E_KROOM := $B570                ; the enemy whose check comes out (Held): its room,
E_KNUM := $B571                 ; its number there ($FF: the room's miniboss)
E_RMASK := $B600                ; per room (of the map group Link is in): its enemies (load orders 0-7) that hold a check: not
                                ; taken yet (EnemyMask, as the room's entities load; the free camera loads the rooms
                                ; around Link's too), not come out (EnemyOut)
E_RMINI := $B700                ; per room: bit 7 its miniboss holds a check, bit 6 it dropped it this visit
E_RING := $B800                 ; the items (the item marker) of 16 rooms, the ones around Link at least: group, room,
                                ; the miniboss's, load orders 0-7 (11 bytes each)
GLOWS := $B550                  ; the glow's palette (0: none)
STARS := $B560                  ; the star's

TABLE_ := TABLE__
GLOW_ON := $7BFF
TRAPS_ON := $7BFD
HOME_BASE := $7BFC              ; (patches/freecamera.py SHEET_BASE)
MARKER := $7BFE                 ; 0: none, 1: the star, 2: the item, 3: a question mark
STAR_COLORS := $7BE0
STAR_TILES := $7A80             ; the star's tile for each of its 120 frames
ITEM_SPRITES := $7700           ; patches/bank3e.asm/chest.asm ItemSpriteTable (2 bytes an item)
LARGE_SPRITES := $7800          ; LargeItemSpriteTable (4 bytes an item, from $80)
TRAP_LOOKS := $B920             ; SRAM: the items the traps look like: 16, by the room's number (patches/traps.py)
WALLET_SPRITES := $7910         ; patches/bank3e.asm/wallet.asm WalletSprites

EnemyFind:
    ; c: the load order ($FF: the room's miniboss) of an enemy of room b (of the group Link is in). bc: the index of
    ; its check (b $FF: none), e: $80 for a miniboss
    call RoomDE
    ld   e, b
    ld   hl, TABLE_
.loop:
    ld   a, [hl+]
    and  a
    jr   z, .none
    cp   d
    jr   nz, .skip4
    ld   a, [hl+]
    cp   e
    jr   nz, .skip3
    ld   a, [hl+]
    cp   c
    jr   nz, .skip2
    inc  a
    ld   e, $00
    jr   nz, .found
    ld   e, $80                 ; (load order $FF: the room's miniboss)
.found:
    ld   a, [hl+]
    ld   c, a
    ld   b, [hl]
    ret
.skip4:
    inc  hl
.skip3:
    inc  hl
.skip2:
    inc  hl
    inc  hl
    jr   .loop
.none:
    ld   b, $FF
    ret

EnemyMask:
    ; the room whose entities load (hMapRoom; the free camera's neighbours too): E_RMASK its enemies (load orders
    ; 0-7) whose check is not taken yet, E_RMINI its miniboss's; for the item marker their items (E_RING). The first
    ; time this session (wDBA8 bit 0): all cleared (SRAM on)
    ld   a, [$DBA8]
    and  $01
    jr   nz, .ready
    ld   hl, E_RMASK
    ld   bc, $03B0              ; ($2B0 bytes: E_RMASK, E_RMINI, E_RING)
.clear:
    xor  a
    ld   [hl+], a
    dec  c
    jr   nz, .clear
    dec  b
    jr   nz, .clear
    ld   a, $01
    ld   [$DBA8], a
.ready:
    call RoomDE
    ld   a, e
    ld   [E_LROOM], a
    ld   l, a
    ld   h, HIGH(E_RMASK)
    ld   [hl], $00
    inc  h
    ld   [hl], $00
    ld   a, [MARKER]
    cp   $02
    jr   nz, .noRing
    call RingNew                ; its room's E_RING entry
    call RingEntry
    ld   a, l
    ld   [E_LRING], a
    ld   [hl], d
    inc  hl
    ld   [hl], e
.noRing:
    ld   hl, TABLE_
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
    cp   $FF
    jr   z, .mark
    cp   $08
    jr   nc, .skip2
.mark:
    push de
    push hl
    ld   e, a
    ld   a, [hl+]
    ld   c, a
    ld   b, [hl]
    call TakenBit
    ld   a, [hl]
    and  d
    jr   nz, .taken
    call MaskItem
    ld   a, [E_LROOM]
    ld   l, a
    ld   a, e
    inc  a
    jr   nz, .order
    ld   h, HIGH(E_RMINI)       ; the miniboss
    set  7, [hl]
    jr   .taken
.order:
    ld   d, $01
    ld   a, e
    and  a
    jr   z, .set
.shift:
    sla  d
    dec  a
    jr   nz, .shift
.set:
    ld   h, HIGH(E_RMASK)
    ld   a, [hl]
    or   d
    ld   [hl], a
.taken:
    pop  hl
    pop  de
.skip2:
    inc  hl
    inc  hl
    jr   .loop
.skip4:
    inc  hl
.skip3:
    inc  hl
    jr   .skip2

RingNew:
    ; d, e: a room (RoomDE). c: the entry in E_RING for it: the one it has, else one of a room that is not around Link
    call RingFind
    ret  c
    ld   c, $00
.look:
    call RingEntry
    ld   a, [hl+]
    cp   d
    ret  nz                     ; (another group's, or none yet)
    ld   a, [hl]
    ld   hl, $DDC0              ; WINROOMS (patches/freecamera.py): 9 rooms, of 16 entries
    ld   b, 9
.near:
    cp   [hl]
    jr   z, .next
    inc  hl
    dec  b
    jr   nz, .near
    ret
.next:
    inc  c
    bit  4, c
    jr   z, .look
    ld   c, $00
    ret

RingFind:
    ; d, e: a room. Carry: c its entry in E_RING, hl the entry's second byte
    ld   c, $00
.look:
    call RingEntry
    ld   a, [hl+]
    cp   d
    jr   nz, .next
    ld   a, [hl]
    cp   e
    scf
    ret  z
.next:
    inc  c
    bit  4, c
    jr   z, .look
    and  a
    ret

RingEntry:
    ; c: an entry of E_RING (0-15). hl: its address
    ld   a, c
    add  a, a
    ld   l, a
    add  a, a
    add  a, a
    add  a, l
    add  a, c                   ; (11 bytes each)
    ld   l, a
    ld   h, HIGH(E_RING)
    ret

MaskItem:
    ; bc: the check of the enemy with load order e ($FF: the miniboss). Its item in E_RING (for the item marker)
    ld   a, [MARKER]
    cp   $02
    ret  nz
    push de
    ld   a, POT_BANK_
    ld   [$DE01], a             ; wFarcallBank
    ld   a, $40
    ld   [$DE02], a
    ld   a, $09
    ld   [$DE03], a
    ld   a, ENEMY_BANK_
    ld   [$DE04], a             ; wFarcallReturnBank
    call $0BD7                  ; PotItem: e its item
    ld   a, $3E
    ld   [$DE04], a             ; (EnemyRoom's farcall returns to bank $3E)
    ld   a, e
    pop  de
    push de
    ld   d, a
    ld   a, e
    call RingSlot
    ld   hl, E_LRING
    add  a, [hl]
    ld   l, a
    ld   h, HIGH(E_RING)
    ld   [hl], d
    pop  de
    ret

RingSlot:
    ; a: a load order ($FF: the miniboss). a: its byte in an E_RING entry
    inc  a
    jr   z, .mini
    inc  a
    inc  a
    ret
.mini:
    ld   a, $02
    ret

TakenBit:
    ; bc: a check's index. hl: its byte in POT_PEND ($B300), d: its bit (patches/pots.py PotBit)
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
    ld   a, h
    add  $B3
    ld   h, a
    ret

EnemyFrame:
    ; every frame (MainLoop). A miniboss room whose fight is over (wRoomEventEffectExecuted: its trigger) and whose
    ; miniboss's check has not dropped this visit (E_RMINI bit 6: EnemyKilled drops it where it dies): it pops
    ; out at Link (some minibosses leave without dying: the Grim Creeper; a check not picked up comes back so)
    ld   a, [$DBA8]             ; (E_RMASK and E_RMINI set up)
    and  $01
    jr   z, MarkFrame
    call $27D0                  ; EnableSRAM
    ldh  a, [$FFF6]             ; hMapRoom
    ld   l, a
    ld   h, HIGH(E_RMINI)
    ld   a, [hl]
    and  $C0
    cp   $80
    jr   nz, MarkFrame
    ld   a, [$C18F]             ; wRoomEventEffectExecuted
    and  a
    jr   z, MarkFrame
    set  6, [hl]
    ld   c, $FF
    ldh  a, [$FFF6]
    ld   b, a
    call EnemyFind
    ld   a, b
    inc  a
    jr   z, MarkFrame
    call $27D0                  ; EnableSRAM
    ld   a, POT_BANK_
    ld   [$DE01], a             ; wFarcallBank
    ld   a, $40
    ld   [$DE02], a
    ld   a, $06
    ld   [$DE03], a
    ld   a, ENEMY_BANK_
    ld   [$DE04], a             ; wFarcallReturnBank
    call $0BD7                  ; PotSpawnAt: h 1 and de the item's entity, or h 0
    ld   a, $3E
    ld   [$DE04], a             ; (MainLoop's farcall returns to bank $3E)
    ld   a, h
    and  a
    jr   z, MarkFrame
    ldh  a, [$FF98]             ; hLinkPositionX
    ld   hl, $C200
    add  hl, de
    ld   [hl], a
    ldh  a, [$FF99]             ; hLinkPositionY
    ld   hl, $C210
    add  hl, de
    ld   [hl], a

MarkFrame:
    ; the borrowed sprite palettes (the glow's, the star's) stay while a marked enemy is drawn; else they are given
    ; back. The glow's colors step, the star turns
    ld   a, [GLOW_ON]
    ld   b, a
    ld   a, [MARKER]
    or   b
    ret  z
    call $27D0                  ; EnableSRAM
    ld   a, [E_SIGN]
    cp   $5A
    jr   z, .signed
    ld   a, $5A                 ; (a new save RAM: nothing borrowed)
    ld   [E_SIGN], a
    xor  a
    ld   [GLOWS], a
    ld   [STARS], a
    ld   [E_SPIN], a
.signed:
    ld   a, [$C11C]             ; wLinkMotionState
    cp   $03                    ; the screen fades to white: the game lightens the borrowed palettes with the others
    ret  z                      ; (and draws enemies every other frame: not a palette nobody uses)
    cp   $04                    ; it loads the new room and fades in, to its palettes: nothing borrowed until it is
    jr   z, .fadeIn             ; over
    ld   a, [$DB96]             ; wGameplaySubtype
    cp   $07
    jr   z, .world
.fadeIn:
    xor  a
    ld   [GLOWS], a
    ld   [STARS], a
    ret
.world:
    xor  a
    ld   [E_DRAWN], a
    ld   [E_DRAWN + 1], a
    ld   a, [E_SPIN]
    inc  a
    cp   120
    jr   c, .spin
    xor  a
.spin:
    ld   [E_SPIN], a
    ld   a, [E_SEEN]
    ld   b, a
    ld   a, [E_USED]
    ld   c, a
    ld   hl, REST_PALS          ; (the free camera's resting items draw without the renderers: patches/freecamera.py RestItem)
    or   [hl]
    ld   c, a
    xor  a
    ld   [hl], a
    ld   [E_SEEN], a
    ld   [E_USED], a
    ld   a, b
    and  a
    jr   nz, .keep
    ld   hl, GLOWS
    call Release
    ld   hl, STARS
    jp   Release
.keep:
    ld   a, [TRAPS_ON]          ; (traps: the palette of Link's tint is taken, patches/traps.py T_PAL)
    and  a
    jr   z, .glow
    ld   a, [$B905]
    cp   $05
    jr   c, .glow
    cp   $08
    jr   nc, .glow
    call PalBit
    or   c
    ld   c, a
.glow:
    ld   a, [GLOW_ON]
    and  a
    jr   z, .star
    ld   a, [STARS]
    ld   d, a
    ld   hl, GLOWS
    push bc
    call Keep
    pop  bc
    ld   a, [GLOWS]
    and  a
    call nz, GlowColors
.star:
    ld   a, [MARKER]
    cp   $01
    ret  nz
    ld   a, [GLOWS]
    ld   d, a
    ld   hl, STARS
    call Keep
    ld   a, [STARS]
    and  a
    ret  z
    call PalAddr
    ld   de, STAR_COLORS

PalWrite:
    ; de: 8 bytes of colors, hl: their palette in WRAM: written, and copied to the screen only when they differ
    ld   bc, $0800
.copy:
    ld   a, [de]
    cp   [hl]
    jr   z, .same
    ld   [hl], a
    inc  c
.same:
    inc  hl
    inc  de
    dec  b
    jr   nz, .copy
    ld   a, c
    and  a
    ret  z
    ld   hl, $DDD1              ; wPaletteDataFlags: the sprite palettes
    set  1, [hl]
    ret

Keep:
    ; hl: a borrow (GLOWS, STARS), c: the palettes the other sprites used, d: the other borrow's palette. It keeps
    ; its palette while no other sprite uses it, else it takes one none uses: 5 (rarely used), else 7, else 6
    ld   a, [hl]
    and  a
    jr   z, .pick
    push bc
    call PalBit
    pop  bc
    and  c
    ret  z
    push hl
    push bc
    push de
    call Release
    pop  de
    pop  bc
    pop  hl
.pick:
    ld   e, $05
    call Free
    jr   z, Borrow
    ld   e, $07
    call Free
    jr   z, Borrow
    ld   e, $06
    call Free
    ret  nz

Borrow:
    ; hl: a borrow, e: the palette it takes
    ld   [hl], e
    ret

Free:
    ; z: palette e is free (no other sprite used it, nor the other borrow)
    ld   a, e
    cp   d
    jr   z, .taken
    push bc
    call PalBit
    pop  bc
    and  c
    ret
.taken:
    or   a
    ret

Release:
    ; hl: a borrow. Its palette gets the room's colors back, from the game's own copy: its palette loads write the
    ; colors in WRAM banks 1 and 2, and only fades (and we) change bank 1's. Not colors kept from before: they could be
    ; a fade's (the menu's), and a room change does not always load palettes (the free camera's, a dungeon's)
    ld   a, [hl]
    and  a
    ret  z
    ld   [hl], $00
    call PalAddr
    ld   b, $08
.loop:
    ld   a, $02
    ldh  [$FF70], a             ; (no stack use: it is in bank 1)
    ld   c, [hl]
    ld   a, $01
    ldh  [$FF70], a
    ld   [hl], c
    inc  hl
    dec  b
    jr   nz, .loop
    ld   hl, $DDD1
    set  1, [hl]
    ret

GlowColors:
    ; the glow's palette: 8 steps up and 8 down, 4 frames each (GLOW: from the marked enemy's own colors, E_BASE)
    ldh  a, [$FFE7]             ; hFrameCounter
    rrca
    rrca
    and  $0F
    cp   $08
    jr   c, .up
    cpl
    and  $0F
.up:
    ld   c, a
    ld   a, [E_BASE]
    cp   $06
    jr   c, .base
    ld   a, $06
.base:
    add  a, a
    add  a, a
    add  a, a
    add  a, c
    ld   l, a
    ld   h, $00
    add  hl, hl
    add  hl, hl
    add  hl, hl
    ld   de, $7C00
    add  hl, de
    ld   d, h
    ld   e, l
    ld   a, [GLOWS]
    call PalAddr
    jp   PalWrite

EnemyDraw:
    ; bc: an entity just drawn (patches/bank3e.asm/enemies.asm EnemyDraw), its sprites from wOAMNextAvailableSlot on.
    ; A marked enemy (by its room: E_RMASK, E_RMINI) gets the glow's palette (not while it flashes from a hit) and
    ; its marker; the other entities' palettes are noted (E_USED: MarkFrame borrows palettes none uses)
    ld   a, [$DBA8]             ; (E_RMASK and E_RMINI set up)
    and  $01
    ret  z
    ld   a, [$C3C0]             ; the sprites the renderer drew: from wDynamicOAMBuffer + wOAMNextAvailableSlot to e,
    add  a, $2F                 ; the low byte of its end, + 1 (not the entity's count: some draw it in parts,
    ld   d, a                   ; the mermaid's pairs; the rest of it holds older sprites, the free camera's another
    ld   a, e                   ; entity's)
    sub  d
    ret  c
    srl  a
    srl  a
    ret  z
    ld   e, a
    call $27D0                  ; EnableSRAM
    ld   hl, $C3E0              ; wEntitiesRoomTable: its room (the free camera's neighbours' too)
    add  hl, bc
    ld   a, [hl]
    ld   [E_DROOM], a
    ld   l, a
    ld   h, HIGH(E_RMINI)
    ld   a, [hl]
    and  $80
    jr   z, .order
    call IsMiniboss             ; the room's miniboss holds a check: any entity of a miniboss's type
    ld   a, $FF
    jr   c, .marked
.order:
    ld   h, HIGH(E_RMASK)
    ld   d, [hl]
    ld   hl, $C460              ; wEntitiesLoadOrderTable
    add  hl, bc
    ld   a, [hl]
    cp   $08
    jr   nc, .roams
.number:
    push af
    inc  a
.bit:
    rr   d
    dec  a
    jr   nz, .bit
    jr   nc, .otherPop
    pop  af
.marked:
    ld   [E_WHICH], a
    ld   a, $01
    ld   [E_SEEN], a
    ldh  a, [$FFED]             ; hActiveEntityFlipAttribute: flashing from a hit (palette 4)
    and  $10
    jr   nz, .marker
    call FirstSprite
    push hl
    push de
.base:
    dec  hl                     ; (a part not shown: tile $FF, as the emulator's camera helper takes it; the sunk
    ld   a, [hl+]               ; Zora's two)
    inc  a
    jr   nz, .baseSet
    call NextSprite
    dec  e
    jr   nz, .base
    jr   .baseKept
.baseSet:
    ld   a, [hl]
    and  $07
    ld   [E_BASE], a
.baseKept:
    pop  de
    pop  hl
    ld   a, [GLOWS]
    and  a
    jr   z, .marker
    ld   d, a
    push de
.glow:
    ld   a, [hl]
    and  $F8
    or   d
    ld   [hl], a
    call NextSprite
    dec  e
    jr   nz, .glow
    pop  de
.marker:
    ld   a, [MARKER]
    and  a
    ret  z
    jp   Marker
.roams:
    sub  $80                    ; it walked out of its room (Held)
    cp   $08
    jr   nc, .other
    ld   d, a
    ld   hl, $C370
    add  hl, bc
    ld   a, [hl]
    and  a
    jr   z, .other
    dec  a
    ld   [E_DROOM], a
    ld   l, a
    ld   h, HIGH(E_RMASK)
    ld   a, d
    ld   d, [hl]
    jr   .number
.otherPop:
    pop  af
.other:
    call FirstSprite
    ld   a, [E_USED]
    ld   d, a
.used:
    dec  hl
    ld   a, [hl+]
    inc  a
    jr   z, .unused             ; (not shown)
    ld   a, [hl]
    call UsedBit
.unused:
    call NextSprite
    dec  e
    jr   nz, .used
    ld   a, d
    ld   [E_USED], a
    ret

Marker:
    ; a: the marker (1 the star, 2 the item, 3 a question mark) of the marked enemy bc (e sprites): once a frame
    ; (E_DRAWN), over its sprites (Box), if the room's sprites leave room for it. A miniboss's on its body only (its
    ; spawned parts are of its type too)
    ld   d, a
    ld   a, [E_WHICH]
    inc  a
    jr   nz, .one
    ld   hl, $C460              ; wEntitiesLoadOrderTable ($FF: spawned)
    add  hl, bc
    ld   a, [hl]
    inc  a
    ret  z
.one:
    ld   a, [$DDBC]             ; PAGE_NO (patches/freecamera.py): each of its pages has 16 entities of its own
    ld   hl, E_DPAGE
    cp   [hl]
    jr   z, .page
    ld   [hl], a
    xor  a
    ld   [E_DRAWN], a
    ld   [E_DRAWN + 1], a
.page:
    ld   a, d
    push af
    ld   hl, E_DRAWN
    ld   a, c
    cp   $08
    jr   c, .low
    inc  hl
    sub  $08
.low:
    ld   d, a
    ld   a, $01
    inc  d
.shift:
    dec  d
    jr   z, .bit
    add  a, a
    jr   .shift
.bit:
    ld   d, a
    ld   a, [hl]
    and  d
    jr   nz, .drawn
    ld   a, [hl]
    or   d
    ld   [hl], a
    call Box
    jr   c, .drawn
    pop  af
    cp   $02
    jr   z, .item
    jr   nc, .question
    ; the star: its left half, and the same flipped (the middle column shared), its middle on the top of the head
    ld   a, [STARS]
    and  a
    ret  z
    or   $08                    ; (VRAM bank 1)
    ld   [E_TEMP + 3], a
    or   $20                    ; (flipped)
    ld   [E_TEMP + 7], a
    ld   a, [E_SPIN]
    add  a, LOW(STAR_TILES)
    ld   l, a
    ld   h, HIGH(STAR_TILES)
    ld   a, [hl]
    ld   [E_TEMP + 2], a
    ld   [E_TEMP + 6], a
    ld   a, [E_TOP]
    sub  $06
    ld   [E_TEMP], a
    ld   [E_TEMP + 4], a
    call Mid16
    ld   [E_TEMP + 1], a
    add  a, $07
    ld   [E_TEMP + 5], a
    ld   d, $08
    jr   Place
.drawn:
    pop  af
    ret
.question:
    ld   a, $E4                 ; (patches/enemydrops.py QUESTION_TILE)
    ld   [E_TEMP + 2], a
    ld   a, $0C                 ; (VRAM bank 1, palette 4)
    ld   [E_TEMP + 3], a
.single:
    ; one sprite above the head
    ld   a, [E_TOP]
    sub  $11
    ld   [E_TEMP], a
    call Mid16
    add  a, $04
    ld   [E_TEMP + 1], a
    ld   d, $04
    jr   Place
.item:
    call RingItem
    jr   nc, .question
    call ItemSprite
    push af
    ld   a, [E_USED]            ; (its palettes are used)
    ld   d, a
    ld   a, [E_TEMP + 3]
    call UsedBit
    pop  af
    push af
    jr   nc, .usedOne
    ld   a, [E_TEMP + 7]
    call UsedBit
.usedOne:
    ld   a, d
    ld   [E_USED], a
    pop  af
    jr   nc, .single
    ; a large item: two sprites above the head
    ld   a, [E_TOP]
    sub  $11
    ld   [E_TEMP], a
    ld   [E_TEMP + 4], a
    call Mid16
    ld   [E_TEMP + 1], a
    add  a, $08
    ld   [E_TEMP + 5], a
    ld   d, $08

Place:
    ; E_TEMP: d bytes of sprites (4 each) for the e sprites of entity bc: they go first (in front: the first sprite
    ; shows over the others), its sprites after them. Only if this frame's sprites (wC3C1) with the entity's and
    ; these stay under $50 (24 fit; some left for the others): no flicker from them
    push bc
    ld   a, e
    add  a, a
    add  a, a
    ld   e, a
    ld   a, [$C3C1]
    add  a, e
    add  a, d
    cp   $51
    jr   nc, .none
    ld   a, [$C3C1]
    add  a, d
    ld   [$C3C1], a
    ld   a, [$C3C0]             ; wOAMNextAvailableSlot: func_015_795D adds the entity's next
    ld   b, a
    add  a, d
    call Wrap
    ld   [$C3C0], a
    ld   c, e
.move:
    ; the entity's sprites d bytes on (from the last byte back; the buffer's $60 bytes wrap)
    ld   a, c
    and  a
    jr   z, .moved
    dec  c
    ld   a, b
    add  a, c
    call Wrap
    add  a, $30
    ld   l, a
    ld   h, $C0                 ; wDynamicOAMBuffer
    ld   a, [hl]
    push af
    ld   a, b
    add  a, c
    add  a, d
    call Wrap
    add  a, $30
    ld   l, a
    pop  af
    ld   [hl], a
    jr   .move
.moved:
    ld   c, b                   ; c: the entity's first slot, now the marker's
    ld   b, d
    srl  b
    srl  b
    ld   hl, E_TEMP
.sprite:
    ld   a, c
    add  a, $30
    ld   e, a
    ld   d, $C0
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
    ld   a, c
    add  a, $04
    call Wrap
    ld   c, a
    dec  b
    jr   nz, .sprite
    pop  bc
    ret
.none:
    pop  bc
    ret

Wrap:
    ; a: a slot of wDynamicOAMBuffer ($60 bytes)
    cp   $60
    ret  c
    sub  $60
    ret

Box:
    ; the box of the entity's e sprites (from wOAMNextAvailableSlot on; hidden ones not counted): E_TOP the highest
    ; one's Y, E_LEFT and E_RIGHT the X of the leftmost and rightmost. Carry: none shows
    push bc
    push de
    ld   a, $FF
    ld   [E_TOP], a
    ld   [E_LEFT], a
    xor  a
    ld   [E_RIGHT], a
    ld   a, [$C3C0]
    ld   d, a
.loop:
    ld   a, d
    add  a, $30
    ld   l, a
    ld   h, $C0                 ; wDynamicOAMBuffer
    ld   a, [hl+]
    ld   b, a                   ; b: Y
    ld   c, [hl]                ; c: X
    and  a
    jr   z, .next
    cp   $A0
    jr   nc, .next
    ld   a, c
    and  a
    jr   z, .next
    cp   $A8
    jr   nc, .next
    ld   hl, E_TOP
    ld   a, b
    cp   [hl]
    jr   nc, .top
    ld   [hl], a
.top:
    inc  hl
    ld   a, c
    cp   [hl]
    jr   nc, .left
    ld   [hl], a
.left:
    inc  hl
    ld   a, [hl]
    cp   c
    jr   nc, .next
    ld   [hl], c
.next:
    ld   a, d
    add  a, $04
    call Wrap
    ld   d, a
    dec  e
    jr   nz, .loop
    pop  de
    pop  bc
    ld   a, [E_TOP]
    cp   $FF
    ccf
    ret

Mid16:
    ; a: the X of a 16 pixels wide marker centered over the box
    ld   hl, E_LEFT
    ld   a, [E_RIGHT]
    sub  [hl]
    srl  a
    add  a, [hl]
    sub  $04
    ret

ItemSprite:
    ; E_TEMP + 2, 3: the sprite of item a, as RenderChestItem draws it; a large item's two: E_TEMP + 2, 3, 6, 7 and
    ; carry
.item:
    cp   MINUS_FIRST            ; (a minus drop: as what it takes)
    jr   nc, .minus
    bit  7, a
    jr   nz, .large
    cp   $72                    ; the wallet: the one it gives
    jr   z, .wallet
    cp   $67                    ; a trap: as another item ($67-$68, the rupoors $77-$7E)
    jr   c, .table
    cp   $69
    jr   c, .trap
    cp   $77
    jr   c, .table
    cp   $7F
    jr   nc, .table
.trap:
    call $27D0                  ; EnableSRAM
    ldh  a, [$FFF6]
    ld   l, a
    swap a
    xor  l
    and  $0F
    or   LOW(TRAP_LOOKS)
    ld   l, a
    ld   h, HIGH(TRAP_LOOKS)
    ld   a, [hl]
    jr   .item
.table:
    ld   hl, ITEM_SPRITES
.entry:
    add  a, a
    add  a, l
    ld   l, a
    ld   a, [hl+]
    ld   [E_TEMP + 2], a
    ld   a, [hl]
    ld   [E_TEMP + 3], a
    and  a                      ; (no carry)
    ret
.minus:
    sub  MINUS_FIRST
    ld   l, $0A                 ; bombs
    cp   9
    jr   c, .looks
    ld   l, $82                 ; arrows
    cp   18
    jr   c, .looks
    ld   l, $09                 ; powder
    cp   27
    jr   c, .looks
    ld   a, $A8                 ; a heart (03:5D36)
    ld   [E_TEMP + 2], a
    ld   a, $14
    ld   [E_TEMP + 3], a
    and  a
    ret
.looks:
    ld   a, l
    jr   .item
.wallet:
    ld   a, [$DB59]             ; wWallet
    and  a
    jr   z, .walletLevel
    dec  a
    cp   $03
    jr   c, .walletLevel
    ld   a, $02
.walletLevel:
    ld   hl, WALLET_SPRITES
    jr   .entry
.large:
    and  $3F
    add  a, a
    add  a, a
    ld   l, a
    ld   h, HIGH(LARGE_SPRITES)
    ld   a, [hl+]
    ld   [E_TEMP + 2], a
    ld   a, [hl+]
    ld   [E_TEMP + 3], a
    ld   a, [hl+]
    ld   [E_TEMP + 6], a
    ld   a, [hl]
    ld   [E_TEMP + 7], a
    scf
    ret

RingItem:
    ; a: the item of the marked enemy being drawn (E_DROOM, E_WHICH), carry. No carry: its room's E_RING entry is
    ; another's by now (an enemy that came along from afar)
    push bc
    push de
    call RoomDE
    ld   a, [E_DROOM]
    ld   e, a
    call RingFind
    jr   nc, .done
    dec  hl
    ld   a, [E_WHICH]
    call RingSlot
    add  a, l
    ld   l, a
    ld   a, [hl]
    scf
.done:
    pop  de
    pop  bc
    ret

UsedBit:
    ; a: a sprite's attributes. d: with its palette's bit
    and  $07
    push bc
    ld   b, a
    ld   a, $01
    inc  b
.shift:
    dec  b
    jr   z, .done
    add  a, a
    jr   .shift
.done:
    pop  bc
    or   d
    ld   d, a
    ret

FirstSprite:
    ; hl: the attributes of the entity's first sprite (wDynamicOAMBuffer + wOAMNextAvailableSlot)
    ld   a, [$C3C0]
    add  a, $33
    ld   l, a
    ld   h, $C0
    ret

NextSprite:
    ; hl: the next sprite's attributes (the buffer's $60 bytes wrap)
    ld   a, l
    add  a, $04
    cp   $93
    jr   c, .in
    sub  $60
.in:
    ld   l, a
    ret

IsMiniboss:
    ; carry: the active entity (hActiveEntityType) is of a miniboss's type (patches/bank3e.asm/enemies.asm's list)
    push hl
    push de
    ldh  a, [$FFEB]
    ld   d, a
    ld   hl, .types
.loop:
    ld   a, [hl+]
    and  a                      ; (no carry)
    jr   z, .no
    cp   d
    jr   nz, .loop
    pop  de
    pop  hl
    scf
    ret
.no:
    pop  de
    pop  hl
    ret
.types:
    db   $81, $89, $60, $8E, $5E, $92, $BC, $BE, $F4, $F8, $E4, $88, $00

Held:
    ; bc: an entity. Carry: an enemy that holds a check: E_KROOM, E_KNUM its room and its number there, hl E_RMASK of that room, d its
    ; bit. (The free camera's enemies walk into the rooms around: their number has bit 7 set then, and SHEET_ROOM + HOME_BASE
    ; is the room they are from: patches/freecamera.py Migrate.) Keeps bc
    call $27D0                  ; EnableSRAM
    ld   a, [$DBA8]             ; (E_RMASK set up)
    and  $01
    ret  z
    ld   hl, $C3E0              ; wEntitiesRoomTable
    add  hl, bc
    ld   e, [hl]
    ld   hl, $C460              ; wEntitiesLoadOrderTable
    add  hl, bc
    ld   a, [hl]
    cp   $08
    jr   c, .number
    sub  $80
    cp   $08
    ret  nc
    ld   hl, $C370              ; SHEET_ROOM (0: not known)
    add  hl, bc
    ld   a, [hl]
    and  a
    ret  z
    ld   hl, HOME_BASE
    add  a, [hl]
    ld   e, a
    ld   hl, $C460
    add  hl, bc
    ld   a, [hl]
    and  $07
.number:
    ld   [E_KNUM], a
    ld   d, $01
    and  a
    jr   z, .bit
.shift:
    sla  d
    dec  a
    jr   nz, .shift
.bit:
    ld   a, e
    ld   [E_KROOM], a
    ld   l, a
    ld   h, HIGH(E_RMASK)
    ld   a, [hl]
    and  d
    ret  z
    scf
    ret

EnemyHeld:
    ; Held, de kept
    push de
    call Held
    pop  de
    ret

EnemyDead:
    ; bc: an enemy that dies (patches/lostchecks.py EnemyDrop). bc: the check it holds (b $FF: none), e: $80 for a miniboss's
    call $27D0                  ; EnableSRAM
    call IsMiniboss
    jr   nc, .enemy
    ld   hl, $C3E0
    add  hl, bc
    ld   a, [hl]
    ld   [E_KROOM], a
    ld   a, $FF
    ld   [E_KNUM], a
    jr   HeldCheck
.enemy:
    call Held
    push af
    ld   hl, $C460              ; the game notes the kill in the list of the room it dies in: not one from another room, nor a
    add  hl, bc                 ; zombie (its number is its maker's)
    bit  7, [hl]
    jr   nz, .notNoted
    ldh  a, [$FFEB]
    cp   $BF
    jr   nz, .noted
.notNoted:
    ld   [hl], $FF
.noted:
    pop  af
    ld   b, $FF
    ret  nc
HeldCheck:
    ; bc, e: the check of E_KROOM's enemy E_KNUM (as EnemyFind)
    ld   a, [E_KROOM]
    ld   b, a
    ld   a, [E_KNUM]
    ld   c, a
    jp   EnemyFind

EnemyGone:
    ; bc: an entity whose slot is empty after its turn (patches/lostchecks.py EntityGone). bc: the check it still held, b $FF: none
    ld   hl, $C3A0              ; wEntitiesTypeTable
    add  hl, bc
    ld   a, [hl]
    cp   $7A                    ; a crow flew away, a zombie went back into the ground: not dead
    jr   z, .none
    cp   $BF
    jr   z, .none
    call Held
    jr   nc, .none
    ld   hl, $C460              ; another one with its number holds it now: a Zol's Gels, a Vire's bats
    add  hl, bc
    ld   d, [hl]
    ld   hl, $C3E0
    add  hl, bc
    ld   e, [hl]
    ld   hl, $C370              ; (and of the same room: SHEET_ROOM: two that came from different ones can have one number)
    add  hl, bc
    ld   a, [hl]
    ld   [E_TEMP], a
    ld   hl, $C28F              ; wEntitiesStatusTable
.other:
    ld   a, [hl]
    and  a
    jr   z, .next
    push hl
    ld   a, l
    add  a, $60
    ld   l, a
    ld   h, $C3                 ; (its room)
    ld   a, [hl]
    cp   e
    jr   nz, .not
    ld   a, l
    sub  $80
    ld   l, a
    inc  h                      ; (its number)
    ld   a, [hl]
    cp   d
    jr   nz, .not
    ld   a, l
    add  a, $10
    ld   l, a
    dec  h
    ld   a, [E_TEMP]
    cp   [hl]
.not:
    pop  hl
    jr   z, .none
.next:
    dec  l
    bit  7, l
    jr   nz, .other
    jr   HeldCheck
.none:
    ld   b, $FF
    ret

EnemyOut:
    ; the check of E_KROOM's enemy E_KNUM is out: it holds none any more (its glow and its marker go; of two Gels of a Zol, the other
    ; one's too); a miniboss's: it came out this visit (EnemyFrame). Keeps bc, de
    ld   a, [E_KROOM]
    ld   l, a
    ld   h, HIGH(E_RMASK)
    ld   a, [E_KNUM]
    inc  a
    jr   nz, .number
    inc  h                      ; (E_RMINI)
    set  6, [hl]
    ret
.number:
    push bc
    ld   b, $FE
.shift:
    dec  a
    jr   z, .bit
    rlc  b
    jr   .shift
.bit:
    ld   a, [hl]
    and  b
    ld   [hl], a
    pop  bc
    ret

RoomDE:
    ; the room Link is in: d its group, e the room (patches/bank3e.asm/enemies.asm EnemyRoomDE)
    ld   d, $04
    ld   a, [$DBA5]             ; wIsIndoor
    and  a
    jr   z, .room
    ldh  a, [$FFF7]             ; hMapId
    ld   d, $03
    cp   $FF
    jr   z, .room
    ld   d, $01
    cp   $06
    jr   c, .room
    cp   $1A
    jr   nc, .room
    inc  d
.room:
    ldh  a, [$FFF6]             ; hMapRoom
    ld   e, a
    ret

PalAddr:
    ; a: a sprite palette. hl: its colors in wObjPal1 ($DC50)
    add  a, a
    add  a, a
    add  a, a
    add  a, $50
    ld   l, a
    ld   h, $DC
    ret

PalBit:
    ; a: a palette (1-7). a: its bit
    ld   b, a
    ld   a, $01
.loop:
    add  a, a
    dec  b
    jr   nz, .loop
    ret
    """.replace("POT_BANK_", "$%02X" % POT_BANK).replace("ENEMY_BANK_", "$%02X" % ENEMY_BANK)
       .replace("TABLE__", "$%04X" % TABLE), 0x4000))
    assert len(code) <= TABLE - 0x4000, hex(len(code))
    bank[0:len(code)] = code

    table, readback = [], bytearray()
    for room, order, x, y, index, dungeon, entity in enemies:
        import logic.enemies
        if logic.enemies.minibossName(room, entity) is not None:
            final = 0xFF  # a miniboss: by its type (some are spawned, the Armos Knight)
        else:
            final = _finalOrder(rom, room, x, y, entity)
        table.append(bytes([_group(room), room & 0xFF, final, index & 0xFF, index >> 8]))
        readback += bytes([room & 0xFF, room >> 8, order, x << 4 | y, entity, index & 0xFF, index >> 8,
                           0xFF if dungeon is None else dungeon])
    data = b"".join(sorted(table)) + b"\x00"
    readback += b"\xFF" * 8
    assert len(data) <= READBACK - TABLE and len(readback) <= ITEM_SPRITES - READBACK, (len(data), len(readback))
    bank[TABLE - 0x4000:TABLE - 0x4000 + len(data)] = data
    bank[READBACK - 0x4000:READBACK - 0x4000 + len(readback)] = readback

    if color != "off":
        glow = glowTable(rom, color)
        bank[GLOW - 0x4000:GLOW - 0x4000 + len(glow)] = glow
        bank[GLOW_ON - 0x4000] = 1
    bank[MARKER - 0x4000] = MARKERS[marker]
    bank[MARKER - 0x4000 - 1] = 1 if traps else 0  # TRAPS_ON
    if marker == "star":
        addStar(rom, bank)
    elif marker == "question":
        if not any(rom.banks[0x3F][0x2800 + QUESTION_TILE * 0x10:0x2820 + QUESTION_TILE * 0x10]):  # (patches/mystery.py: its own)
            _putTiles(rom, QUESTION_TILE, questionTile())
    elif marker == "item":
        from patches import bank3e
        labels = bank3e.ITEM_SPRITE_TABLES
        source = rom.banks[0x3E]
        for at, name, end, size in ((ITEM_SPRITES, "ItemSpriteTable", "LargeItemSpriteTable", 0x100),
                                    (LARGE_SPRITES, "LargeItemSpriteTable", "ItemMessageTable", 0x100),
                                    (WALLET_SPRITES, "WalletSprites", None, 6)):
            start = labels[name] - 0x4000
            length = min(size, labels[end] - labels[name]) if end else size
            assert length > 0, name
            bank[at - 0x4000:at - 0x4000 + length] = source[start:start + length]

    # DidKillEnemy (00:3F50): EnemyKilled (rst 8 $2C) in place of the call of the drop handler (03:55CF, or bingo's
    # 0D:7000: patches/bingo.py, which EnemyKilled calls then)
    at = rom.banks[0][0x3F50:0x3F5B]
    assert at in (binascii.unhexlify(ASM("ld a, $03\nld [$C113], a\nld [$2100], a\ncall $55CF")),
                  binascii.unhexlify(ASM("ld a, $0D\nld [$C113], a\nld [$2100], a\ncall $7000"))), at.hex()
    rom.banks[0][0x3F50:0x3F5B] = bytes.fromhex("3E2CCF1806" + "00" * 6)  # ld a, $2C / rst 8 / jr $3F5B
    # LoadRoomEntities (00:37FE): EnemyRoom (rst 8 $2E) does what callsb UpdateRecentRoomsList did, then marks
    rom.patch(0x00, 0x37FE, "3E01EA0021CD025F", ASM("ld a, $2E\nrst 8"), fill_nop=True)
    if color != "off" or marker != "none":
        # the ends of RenderActiveEntitySpritesPair (and Sprite) and Rect: EnemyDraw (rst 8 $2D), then bank $15 as
        # callsb func_015_795D left it. b (0 there, rst 8 keeps bc): e, the low byte of the renderer's end (de), for
        # the sprites it drew (a pair or one: its last byte; a rect: past it)
        draw = "ld b, e\nld a, [$C123]\nld c, a\nld a, $2D\nrst 8\n"
        rom.patch(0x00, 0x3C63, "FA23C14F06003E15EA0021CD5D79", ASM(draw + "ld a, $15\nld [$2100], a"), fill_nop=True)
        rom.patch(0x00, 0x3D43, "FA23C14F3E15EA0021CD5D79", ASM(draw), fill_nop=True)  # (then jp ReloadSavedBank)
        # Blaino draws his 6 sprites on his own (18:693C), with the same end
        rom.patch(0x18, 0x29A9, "FA23C14F3E06CDA03DC3D93C", ASM(draw + "jp $3CD9"), fill_nop=True)


def _tileData(rows, colors):
    # rows of 8 characters (a color each, by colors' order) -> 2bpp tile data
    out = bytearray()
    for row in rows:
        lo = hi = 0
        for n, ch in enumerate(row):
            c = colors.index(ch)
            lo |= (c & 1) << (7 - n)
            hi |= (c >> 1) << (7 - n)
        out += bytes([lo, hi])
    return out


# Tiles there that are written to as the game runs (empty in the sheet): the number of what Link picks up (patches/pickups.py), the button
# labels of the pause screen (patches/controls.asm MarkerTileIds), and F0-FF (map transitions, the wallet's digits...)
WRITTEN_TILES = {0x4E, 0x4F, 0x50, 0x51, 0x88, 0x89, 0xE6, 0xE7} | set(range(0xF0, 0x100))


def _putTiles(rom, tile, data):
    # tiles of the sprite sheet always in VRAM bank 1 (patches/bank3f.py: D8-E5 are free)
    at = 0x2800 + tile * 0x10
    assert not WRITTEN_TILES & set(range(tile, tile + len(data) // 0x10)), "the game writes to sprite tiles %02X+" % tile
    assert not any(rom.banks[0x3F][at:at + len(data)]), "sprite tiles %02X+ in use" % tile
    rom.banks[0x3F][at:at + len(data)] = data


def starFrame(r, diagonal):
    # The star (17x17, as approved): arms of r pixels ("+"), or diagonals of 3/4 of that ("x"): white near the middle,
    # light yellow on, a gold tip; the other four directions a light yellow pixel next to the middle
    grid = [[" "] * 17 for _ in range(17)]
    c = 8
    dirs = [(1, 1), (-1, 1), (1, -1), (-1, -1)] if diagonal else [(1, 0), (-1, 0), (0, 1), (0, -1)]
    rr = max(2, round(r * 0.75)) if diagonal else r
    for dx, dy in dirs:
        for t in range(rr + 1):
            grid[c + dy * t][c + dx * t] = "1" if t <= 1 else ("2" if t < rr else "3")
    other = [(1, 0), (-1, 0), (0, 1), (0, -1)] if diagonal else [(1, 1), (-1, 1), (1, -1), (-1, -1)]
    for dx, dy in other:
        grid[c + dy][c + dx] = "2"
    return grid


def starSize(frame):
    return 4 + round(math.sin(2 * math.pi * frame / 60))  # one breath a second: arms of 3 to 5


def addStar(rom, bank):
    # 6 frames ("+" and "x", arms of 3, 4, 5): their left halves (the middle column on), 8x16 each: the right half is
    # the same flipped. Tiles STAR_TILE on; STAR_TILES: the tile of each of the 120 frames (the size breathes every 60,
    # the shape turns every 12); STAR_COLORS: white, light yellow, gold
    data = bytearray()
    for diagonal in (False, True):
        for r in (3, 4, 5):
            grid = starFrame(r, diagonal)
            rows = ["".join(grid[y][1:9]) for y in range(1, 17)]  # (the middle: column 7, row 7)
            data += _tileData(rows, " 123")
    _putTiles(rom, STAR_TILE, data)
    for frame in range(120):
        shape = (frame // 12) % 2
        bank[STAR_TILES - 0x4000 + frame] = STAR_TILE + 2 * (shape * 3 + starSize(frame) - 3)
    colors = [(31, 31, 31), (31, 31, 31), (31, 30, 17), (31, 27, 11)]
    for n, (r, g, b) in enumerate(colors):
        v = r | g << 5 | b << 10
        bank[STAR_COLORS - 0x4000 + n * 2:STAR_COLORS - 0x4000 + n * 2 + 2] = bytes([v & 0xFF, v >> 8])


def questionTile():
    # "?" in gold with a black outline (sprite palette 4), its foot a pixel above the head
    glyph = ["  1111  ",
             " 11  11 ",
             " 11  11 ",
             "    11  ",
             "   11   ",
             "   11   ",
             "        ",
             "   11   ",
             "   11   "]
    grid = [[" "] * 8 for _ in range(16)]
    top = 5
    for y, row in enumerate(glyph):
        for x, ch in enumerate(row):
            if ch == "1":
                grid[top + y][x] = "1"
    for y in range(16):
        for x in range(8):
            if grid[y][x] == " " and any(0 <= y + dy < 16 and 0 <= x + dx < 8 and grid[y + dy][x + dx] == "1"
                                         for dy in (-1, 0, 1) for dx in (-1, 0, 1)):
                grid[y][x] = "3"
    return _tileData(["".join(row) for row in grid], " 123")


def readEnemies(rom):
    # The enemies of world_setup.enemies, from the list (for the spoiler log of a ROM)
    if len(rom.banks) <= ENEMY_BANK:
        return []
    bank = rom.banks[ENEMY_BANK]
    out = []
    offset = READBACK - 0x4000
    while bank[offset] != 0xFF or bank[offset + 1] != 0xFF:
        lo, hi, order, xy, entity, ilo, ihi, dungeon = bank[offset:offset + 8]
        if not any(bank[offset:offset + 8]):
            break
        out.append((lo | hi << 8, order, xy >> 4, xy & 0x0F, ilo | ihi << 8, None if dungeon == 0xFF else dungeon, entity))
        offset += 8
    return out
