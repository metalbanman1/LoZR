# Traps (settings traps and trapdamage, trapfreeze, traprupoor, trapinvert, trapambush, traplock, trapminus): the trap items
# (itempool.py) TRAP_DAMAGE, a harmful trap of one of the enabled kinds (picked when it is found), and the rupoors
# (TRAP_RUPEES and RUPOOR_*: an amount each, rolled with the seed, locations/items.py RUPOORS). Their code is in
# TRAP_BANK: TrapHarm and TrapRupoor (from the chest handlers, patches/bank3e.asm/chest.asm
# and traps.asm), TrapJoypad (every frame after the joypad is read: a frozen Link only mashes buttons, a locked one
# uses no items, inverted controls swap the directions) and TrapFrame (MainLoop: Link's tint, ice while frozen and
# gray while locked, in a sprite palette no other sprite uses).
# A trap looks like an item Link does not own yet (of those the seed has), or like rupees, bombs or arrows once he owns
# them all: TrapLooks picks the items (TRAP_LOOKS, one for each room & 7) as he comes into a room, from the lists of
# trapLooks. A rupoor out of a chest shows black (chest.asm RenderChestItem).
# The minus drops (MINUS_*: locations/items.py) look like the bombs, arrows, powder or heart they take (TrapMinus); once Link
# has one, it shows over his head with its number (chest.asm DrawMinus), instead of a text.
import binascii
import random
from assembler import ASM
from patches import banks
import assembler
import patches.freecamera
from locations.constants import CHEST_ITEMS, INVENTORY_MAP, MINUS_FIRST
from locations.items import *

TRAP_BANK = banks.TRAPS
CFG = 0x7F00             # damage level, freeze level, rupoor level, Link's palette ($FF: his tunic's), kinds (count, ids)
GRAY = 0x7F18
ICE = 0x7F20
LOOKS = 0x7E00           # 8 lists of 16: inventory ids (LOOK_FLIPPERS: the flippers) in a random order, 0; last: a refill's chest item
LOOK_ITEMS = 0x7E80      # the chest item of each inventory id
TRAP_LOOKS = 0xB918      # SRAM: the chest items the traps look like now, by room & 7
RUPOORS_AT = 0x7F40      # the rupoors' amounts (2 bytes each), as RUPEE_STEPS: chest item $68 is the 50, $77-$7E the others

NUMBERS = 0x7A00         # the minus drops' numbers, "-1" to "-60": 16x16 each, 4 sprite tiles
NUMBER_VALUES = (1, 3, 5, 10, 20, 30, 40, 50, 60, 2)
MINUS_TILE = 0x4E        # the sprite tiles they show in (4E-51 in VRAM bank 1: free in every build, patches/bank3f.py)

LEVELS = {"off": 0, "easy": 1, "medium": 2, "hard": 3, "insane": 4, "random": 5}
DAMAGE_KIND, FREEZE_KIND, INVERT_KIND, AMBUSH_KIND, LOCK_KIND = range(5)
RUPEE_STEPS = (1, 5, 20, 50, 100, 200, 500, 999, 9999)  # (9999: all of them)
RUPOOR_AMOUNTS = {"easy": (5, 20, 50), "medium": (20, 50, 100), "hard": (50, 100, 200), "insane": (100, 200, 500)}


def rupoorAmounts(settings):
    """The amounts a rupoor of the level can take (itempool.py rolls one for each). Random: any, up to all the rupees
    (Casual: 999)"""
    if settings.traprupoor == "random":
        return RUPEE_STEPS if settings.logic != "casual" else RUPEE_STEPS[:-1]
    return RUPOOR_AMOUNTS[settings.traprupoor]


def rollMinusDrops(spots, settings, rnd):
    """What each minus drop takes, and how many. (They are placed as one kind of item: the placers pick from the kinds that
    are left, and 30 more kinds of junk would push the items that matter to the end.)"""
    from patches.chestcolors import UNCOLORED_CHEST_ROOMS, category
    for spot in spots:
        if spot.item == MINUS_DROP:
            kinds = list(MINUS_AMOUNTS)
            if settings.chestcolors and type(spot).__name__ in ("Chest", "DungeonChest") and spot.room in UNCOLORED_CHEST_ROOMS:
                kinds = [kind for kind in kinds if category("MINUS_%s_1" % kind) is None]
            kind = rnd.choice(kinds)
            spot.item = "MINUS_%s_%d" % (kind, rnd.choice(MINUS_AMOUNTS[kind]))


def harmKinds(settings):
    kinds = []
    if settings.trapdamage != "off":
        kinds.append(DAMAGE_KIND)
    if settings.trapfreeze != "off":
        kinds.append(FREEZE_KIND)
    if settings.trapinvert:
        kinds.append(INVERT_KIND)
    if settings.trapambush:
        kinds.append(AMBUSH_KIND)
    if settings.traplock:
        kinds.append(LOCK_KIND)
    return kinds


def setConstants(settings):
    assembler.const("TRAPS", 1 if settings.traps else 0)
    assembler.const("TRAP_BANK", TRAP_BANK)
    assembler.const("TRAP_LOOKS", TRAP_LOOKS)
    assembler.const("MINUS_FIRST", MINUS_FIRST)
    assembler.const("MINUS_TILE", MINUS_TILE)


# What a trap can look like: the items to own, and what Link picks up all the time
LOOK_FLIPPERS = 0x0F     # (not an inventory item: $DB3E)
LOOK_LIKE = {item: int(INVENTORY_MAP[item], 16) for item in (
    SWORD, POWER_BRACELET, SHIELD, BOW, HOOKSHOT, MAGIC_ROD, PEGASUS_BOOTS, OCARINA, FEATHER, SHOVEL, MAGIC_POWDER,
    BOOMERANG)}
LOOK_LIKE[FLIPPERS] = LOOK_FLIPPERS
LOOK_REFILLS = (RUPEES_20, BOMB, ARROWS_10, RUPEES_50, RUPEES_100, BOMB, ARROWS_10, RUPEES_20)


def addTrapLooks(rom, item_list, seed):
    """The lists TrapLooks picks from: the items of the seed, a list for each room & 7, each in an order of its own"""
    rnd = random.Random(b"looks" + seed)
    found = {spot.item for spot in item_list}
    ids = [index for item, index in LOOK_LIKE.items() if item in found]
    refills = list(LOOK_REFILLS)
    rnd.shuffle(refills)
    data = bytearray()
    for refill in refills:
        rnd.shuffle(ids)
        data += bytes(ids).ljust(15, b"\0") + bytes([CHEST_ITEMS[refill]])
    bank = rom.banks[TRAP_BANK]
    bank[LOOKS - 0x4000:LOOKS - 0x4000 + len(data)] = data
    for item, index in LOOK_LIKE.items():
        bank[LOOK_ITEMS - 0x4000 + index] = CHEST_ITEMS[item]


DIGITS = {"-": ("   ", "   ", "   ", "111", "   ", "   ", "   "),
          "0": (" 11 ", "1  1", "1  1", "1  1", "1  1", "1  1", " 11 "), "1": ("  1 ", " 11 ", "  1 ", "  1 ", "  1 ", "  1 ", " 111"),
          "2": (" 11 ", "1  1", "   1", "  1 ", " 1  ", "1   ", "1111"), "3": ("111 ", "   1", "   1", " 11 ", "   1", "   1", "111 "),
          "4": ("1  1", "1  1", "1  1", "1111", "   1", "   1", "   1"), "5": ("1111", "1   ", "111 ", "   1", "   1", "1  1", " 11 "),
          "6": (" 11 ", "1   ", "1   ", "111 ", "1  1", "1  1", " 11 ")}


def numberTiles(value):
    """ "-30": red with a black outline (sprite palette 2), 16x16, as the tiles of its two sprites"""
    from patches.enemydrops import _tileData
    grid = [[" "] * 16 for _ in range(16)]
    x = 1
    for ch in "-%d" % value:
        for y, row in enumerate(DIGITS[ch]):
            for dx, c in enumerate(row):
                if c != " ":
                    grid[5 + y][x + dx] = "2"
        x += len(DIGITS[ch][0]) + 1
    for y in range(16):
        for x in range(16):
            if grid[y][x] == " " and any(0 <= y + dy < 16 and 0 <= x + dx < 16 and grid[y + dy][x + dx] == "2"
                                         for dy in (-1, 0, 1) for dx in (-1, 0, 1)):
                grid[y][x] = "1"
    return b"".join(bytes(_tileData(["".join(row[left:left + 8]) for row in grid], " 123")) for left in (0, 8))


def _color(r, g, b):
    v = r | g << 5 | b << 10
    return bytes([v & 0xFF, v >> 8])


def addTraps(rom, settings):
    patches.freecamera.expandRom(rom)
    bank = rom.banks[TRAP_BANK]
    assert not any(bank), "TRAP_BANK in use"
    code = binascii.unhexlify(ASM("""
    jp   TrapHarm               ; $4000
    jp   TrapRupoor             ; $4003
    jp   TrapJoypad             ; $4006
    jp   TrapFrame              ; $4009
    jp   RupoorMessage          ; $400C
    jp   TrapMinus              ; $400F
    jp   TrapNumber             ; $4012

T_FREEZE := $B900               ; SRAM: the freeze's time left (8 frames a tick)
T_INVERT := $B901               ; the inverted controls'
T_LOCK := $B902                 ; the item lock's
T_SUB := $B903                  ; frames to the next tick
T_RATE := $B904                 ; the freeze's drain (health units a tick)
T_PAL := $B905                  ; the palette borrowed for Link's tint (0: none)
T_TAKEN := $B906                ; (2 bytes) what the last rupoor took
T_NUMBER := $B908               ; the minus drop's number in the sprite tiles (NUMBERS + 1; 0: none)
T_PREV := $B910                 ; the buttons held last frame
T_SIGN := $B911                 ; $A8 once these are set up
T_LOOKROOM := $B912             ; the room T_LOOKS was picked in
T_LOOKS := $B918                ; (8 bytes, TRAP_LOOKS) the items the traps look like; the first $FF: to pick
T_OWNED := $B920                ; (16 bytes) TrapLooks: the items Link owns, by inventory id
LINK_PAL := $DBAB               ; WRAM (unused by the game): the palette Link is drawn in (00:1D8C and 00:1DD2 read it)
TRAP_HOLD := $C504              ; WRAM (unused): bit 0 frozen or locked, bit 1 inverted (patches/controls.asm reads it)
GLOWS := $B550                  ; (the enemy glow's and star's palettes: patches/enemydrops.py)
EXT_PALS := $DEFA               ; (2 bytes: the free camera's extra sprites' palettes, patches/freecamera.py; 0 without it)
STARS := $B560

CFG_DAMAGE := $7F00
CFG_FREEZE := $7F01
CFG_RUPOOR := $7F02
CFG_LINKPAL := $7F03
CFG_KINDS := $7F04              ; how many, then the kinds (0 damage, 1 freeze, 2 inverted controls, 3 ambush, 4 lock)

TrapInit:
    ; SRAM on; a new save RAM: no trap running
    call $27D0                  ; EnableSRAM
    ld   a, [T_SIGN]
    cp   $A8
    ret  z
    ld   a, $FF
    ld   [T_LOOKS], a
    ld   hl, T_FREEZE
    ld   b, $11
    xor  a
.clear:
    ld   [hl+], a
    dec  b
    jr   nz, .clear
    ld   a, $A8
    ld   [hl], a
    ret

Jingle:
    ld   a, $1D                 ; JINGLE_WRONG_ANSWER
    ldh  [$FFF2], a
    ret

Random:
    ; a: a random number below b
    call $280D                  ; GetRandomByte
.mod:
    cp   b
    ret  c
    sub  b
    jr   .mod

TrapHarm:
    ; a harmful trap: one of the enabled kinds, at random
    push bc
    call TrapInit
    call Jingle
    ld   a, [CFG_KINDS]
    ld   b, a
    call Random
    ld   e, a
    ld   d, $00
    ld   hl, CFG_KINDS + 1
    add  hl, de
    ld   a, [hl]
    pop  bc
    push af
    call MarkTrap
    pop  af
    rst  0
    dw   Damage
    dw   Freeze
    dw   Invert
    dw   Ambush
    dw   Lock

MarkTrap:
    ; a: the kind (0-4): its bit in the bingo goals' event flags ($DA33, patches/bingo.py EVENT_FLAGS)
    ld   e, a
    inc  e
    ld   a, $80
.shift:
    rlca
    dec  e
    jr   nz, .shift
    ld   hl, $DA33
    or   [hl]
    ld   [hl], a
CountTrap:
    ld   hl, $DAC4              ; one more trap set off (patches/bingo.py TRAP_COUNT), up to 255
    inc  [hl]
    ret  nz
    dec  [hl]
    ret

Damage:
    ; 1, 3 or 8 hearts, or death; random: 1 to 15 hearts, or death
    ld   a, [CFG_DAMAGE]
    cp   $05
    jr   z, .random
    ld   e, a
    ld   d, $00
    ld   hl, .hearts - 1
    add  hl, de
    ld   a, [hl]
    jr   Hurt
.random:
    ld   b, $10
    call Random
    cp   $0F
    jr   z, .death
    inc  a
    add  a, a
    add  a, a
    add  a, a
    jr   Hurt
.death:
    ld   a, $FF
    jr   Hurt
.hearts:
    db   $08, $18, $40, $FF

Hurt:
    ; a: health units (8 a heart) to lose, on top of what is still to go
    ld   hl, $DB94              ; wSubtractHealthBuffer
    add  a, [hl]
    jr   nc, .set
    ld   a, $FF
.set:
    ld   [hl], a
    ret

Freeze:
    ; frozen for up to 3 seconds (22 ticks), losing 1, 2, 4 or 8 hearts a second
    ld   a, [CFG_FREEZE]
    ld   e, a
    ld   d, $00
    ld   hl, .rate - 1
    add  hl, de
    ld   a, [hl]
    ld   [T_RATE], a
    ld   a, 22
    ld   [T_FREEZE], a
    ret
.rate:
    db   $01, $02, $04, $08     ; (7.5 ticks a second: about 1, 2, 4 and 8 hearts)

Invert:
    ld   a, 150                 ; 20 seconds
    ld   [T_INVERT], a
    ret

Lock:
    ld   a, 112                 ; 15 seconds
    ld   [T_LOCK], a
    ret

Ambush:
    ; zols drop around Link (as the zol trap's, bank $3E MainLoop), or angry cuccos
    call $280D
    and  $01
    jr   nz, .cuccos
    ld   a, $05
    ld   [$DE10], a             ; wZolSpawnCount
    ret
.cuccos:
    ld   a, $03
    ld   [$DE11], a             ; wCuccoSpawnCount
    ret

TrapRupoor:
    ; the rupoor's amount (by the item: $68 is 50, $77-$7E the others, as RUPEE_STEPS), at most what Link holds
    push bc
    call TrapInit
    call Jingle
    ld   hl, $DA33              ; a rupoor: bit 5 of the bingo goals' event flags (patches/bingo.py EVENT_FLAGS)
    set  5, [hl]
    call CountTrap
    ldh  a, [$FFF1]             ; (the item, GiveItemFromChest)
    sub  $77
    jr   nc, .other
    ld   a, $03                 ; ($68: the 50)
    jr   .amount
.other:
    cp   $03
    jr   c, .amount
    inc  a                      ; (1, 5, 20, then from 100)
.amount:
    add  a, a
    ld   e, a
    ld   d, $00
    ld   hl, RUPOORS_
    add  hl, de
    ld   a, [hl+]
    ld   e, a
    ld   d, [hl]
    call Held
    ld   a, l
    sub  e
    ld   a, h
    sbc  d
    jr   nc, .take
    ld   d, h
    ld   e, l
.take:
    ld   a, e
    ld   [T_TAKEN], a
    ld   a, d
    ld   [T_TAKEN + 1], a
    ld   hl, $DB92              ; wSubstractRupeeBufferLow, High: to what waits already (RupeesNow takes it all)
    ld   a, [hl]
    add  a, e
    ld   [hl-], a
    ld   a, [hl]
    adc  a, d
    ld   [hl], a
    pop  bc
    ret

TrapMinus:
    ; a minus drop (by the item: 9 of bombs, 9 of arrows, 9 of powder, then 1 to 3 hearts): that many less, down to 0
    push bc
    call TrapInit
    call Jingle
    call CountTrap
    ldh  a, [$FFF1]             ; (the item, GiveItemFromChest)
    sub  MINUS_FIRST
    ld   hl, $DB4D              ; wBombCount
    cp   9
    jr   c, .take
    sub  9
    ld   l, $45                 ; wArrowCount
    cp   9
    jr   c, .take
    sub  9
    ld   l, $4C                 ; wMagicPowderCount
    cp   9
    jr   c, .take
    sub  9 - 1                  ; 1 to 3 hearts
    add  a, a
    add  a, a
    add  a, a
    call Hurt
    pop  bc
    ret
.take:
    push hl
    ld   e, a
    ld   d, $00
    ld   hl, .amounts
    add  hl, de
    ld   e, [hl]
    pop  hl
    ld   a, [hl]                ; (BCD)
    sub  e
    daa
    jr   nc, .set
    xor  a
.set:
    ld   [hl], a
    pop  bc
    ret
.amounts:
    db   $01, $03, $05, $10, $20, $30, $40, $50, $60

TrapNumber:
    ; the number of the minus drop that shows (hActiveEntitySpriteVariant), into its sprite tiles unless it is there already
    push bc
    call TrapInit
    ldh  a, [$FFF1]
    sub  MINUS_FIRST
    ld   b, 3
.kind:
    cp   9
    jr   c, .image
    sub  9
    dec  b
    jr   nz, .kind
    and  a                      ; hearts: 1, 2, 3
    jr   z, .image
    dec  a
    ld   a, 9
    jr   z, .image
    ld   a, 1
.image:
    inc  a
    ld   hl, T_NUMBER
    cp   [hl]
    jr   z, .done
    ld   [hl], a
    dec  a
    ld   l, $00                 ; (64 bytes each)
    srl  a
    rr   l
    srl  a
    rr   l
    add  a, HIGH(NUMBERS_)
    ld   h, a
    ld   de, $8000 + MINUS_TILE * 16
    ld   b, 32
.copy:
    di
    ld   a, $01
    ldh  [$FF4F], a             ; rVBK
.wait:
    ldh  a, [$FF41]             ; rSTAT: not while the LCD reads the VRAM
    and  $02
    jr   nz, .wait
    ld   a, [hl+]
    ld   [de], a
    inc  de
    ld   a, [hl+]
    ld   [de], a
    inc  de
    xor  a
    ldh  [$FF4F], a
    ei
    dec  b
    jr   nz, .copy
.done:
    pop  bc
    ret

RupoorMessage:
    ; the message of the rupoor just found (ItemMessage: an item's message comes after it is given), into wCustomMessage,
    ; in lines of 16: "You're now 1234", "rupees poorer!", "...yay?"
    call TrapInit
    ld   a, [T_TAKEN]
    ld   l, a
    ld   a, [T_TAKEN + 1]
    ld   h, a
    push hl
    ld   de, $C0A0              ; wCustomMessage
    ld   hl, .now
    call .copy
    pop  hl
    push hl
    ld   c, $00                 ; (no digit yet)
    push de
    ld   de, $FC18              ; -1000
    call .count
    pop  de
    call .digit
    push de
    ld   de, $FF9C              ; -100
    call .count
    pop  de
    call .digit
    push de
    ld   de, $FFF6              ; -10
    call .count
    pop  de
    call .digit
    ld   a, l
    add  a, $30
    ld   [de], a
    inc  de
.pad:
    ld   a, e
    cp   $B0                    ; the second line
    jr   z, .second
    ld   a, $20
    ld   [de], a
    inc  de
    jr   .pad
.second:
    pop  hl
    dec  l                      ; 1 rupee
    ld   a, l
    or   h
    ld   hl, .rupee
    jr   z, .copy
    ld   hl, .rupees
.copy:
    ld   a, [hl+]
    ld   [de], a
    cp   $FF
    ret  z
    inc  de
    jr   .copy
.count:
    ; b: how many times hl holds -de, hl: the rest
    ld   b, $FF
.more:
    inc  b
    push hl
    add  hl, de
    jr   nc, .rest
    pop  af
    jr   .more
.rest:
    pop  hl
    ret
.digit:
    ; b: the next digit, unless it is a zero in front (c: 0 so far)
    ld   a, b
    or   c
    ret  z
    ld   c, a
    ld   a, b
    add  a, $30
    ld   [de], a
    inc  de
    ret
.now:
    db   "You^re now ", $FF
.rupee:
    db   "rupee poorer!   ...yay?", $FF
.rupees:
    db   "rupees poorer!  ...yay?", $FF

Held:
    ; hl: the rupees Link holds (wRupeeCountHigh/Low, $DB5D/$DB5E: 4 BCD digits), de kept
    push de
    ld   a, [$DB5D]
    call Bcd
    ld   e, a
    ld   d, $00
    ld   h, d
    ld   l, e
    add  hl, hl
    add  hl, hl
    add  hl, de                 ; (5 times)
    add  hl, hl
    add  hl, hl                 ; (20 times)
    ld   d, h
    ld   e, l
    add  hl, hl
    add  hl, hl
    add  hl, de                 ; (100 times)
    ld   a, [$DB5E]
    call Bcd
    ld   e, a
    ld   d, $00
    add  hl, de
    pop  de
    ret

Bcd:
    ; a: 2 BCD digits. a: their value (b kept)
    push bc
    ld   b, a
    swap a
    and  $0F
    ld   c, a
    add  a, a
    add  a, a
    add  a, c                   ; (5 times)
    add  a, a                   ; (10 times)
    ld   c, a
    ld   a, b
    and  $0F
    add  a, c
    pop  bc
    ret

TrapJoypad:
    ; after the joypad is read (every frame): in the world, with no dialog open, the traps' time goes by and they
    ; change the buttons the game sees (held: hPressedButtonsMask, new: hJoypadState)
    ld   a, [$DB95]             ; wGameplayType: the world
    cp   $0B
    jr   z, .world
    cp   $07                    ; (the title and the file menus: another game may start)
    ret  nc
    call TrapInit
    ld   a, $FF
    ld   [T_LOOKS], a
    xor  a                      ; (the VRAM is new: patches/bank3f.py)
    ld   [T_NUMBER], a
    ret
.world:
    call TrapInit
    call TrapLooks
    ld   a, [$DB5A]             ; wHealth: none left, the traps end (none goes on after the game over)
    and  a
    jr   nz, .alive
    ld   [TRAP_HOLD], a
    ld   [T_FREEZE], a
    ld   [T_INVERT], a
    ld   [T_LOCK], a
    ret
.alive:
    ld   a, [$C19F]             ; wDialogState
    and  a
    ret  nz
    ld   hl, T_SUB
    inc  [hl]
    ld   a, [hl]
    and  $07
    jr   nz, .buttons
    ld   [hl], a
    ld   hl, T_FREEZE           ; a tick: the freeze drains
    ld   a, [hl]
    and  a
    jr   z, .noFreeze
    dec  [hl]
    ld   a, [T_RATE]
    call Hurt
.noFreeze:
    ld   hl, T_INVERT
    ld   a, [hl]
    and  a
    jr   z, .noInvert
    dec  [hl]
.noInvert:
    ld   hl, T_LOCK
    ld   a, [hl]
    and  a
    jr   z, .buttons
    dec  [hl]
.buttons:
    ld   a, [$C124]             ; wRoomTransitionState: the screen scrolls, the joypad is not read: the buttons are as they
    and  a                      ; were changed before it (swapped again, they went back and forth)
    ret  nz
    ldh  a, [$FFCB]             ; b: the buttons held, c: those pressed this frame
    ld   b, a
    ld   a, [T_PREV]
    xor  b
    and  b
    ld   c, a
    ld   a, b
    ld   [T_PREV], a
    ld   a, [T_FREEZE]
    and  a
    jr   z, .lock
    ld   a, c                   ; frozen: mashing (the d-pad, A, B) breaks free sooner
    and  $3F
    jr   z, .frozen
    ld   hl, T_FREEZE
    ld   a, [hl]
    sub  $02
    jr   nc, .left
    xor  a
.left:
    ld   [hl], a
.frozen:
    ld   a, b                   ; (start and select still work)
    and  $C0
    ld   b, a
    ld   a, c
    and  $C0
    ld   c, a
.lock:
    ld   a, [T_LOCK]
    and  a
    jr   z, .invert
    ld   a, b                   ; locked: no A, no B
    and  $CF
    ld   b, a
    ld   a, c
    and  $CF
    ld   c, a
.invert:
#IF CONTROLS_READ
    ; (inverted controls: patches/controls.asm InvertDirs swaps the directions as it reads the joypad)
#ELSE
    ld   a, [T_INVERT]
    and  a
    jr   z, .store
    ld   a, b
    call SwapDirs
    ld   b, a
    ld   a, c
    call SwapDirs
    ld   c, a
#ENDIF
.store:
    ld   a, [T_INVERT]
    and  a
    jr   z, .straight
    ld   a, $02
.straight:
    ld   e, a
    ld   a, [T_FREEZE]
    ld   hl, T_LOCK
    or   [hl]
    jr   z, .free
    inc  e
.free:
    ld   a, e
    ld   [TRAP_HOLD], a
#IF CONTROLS_READ
    and  $01                    ; (only what a freeze or a lock takes away)
#ELSE
    and  a
#ENDIF
    ret  z
    ld   a, b
    ldh  [$FFCB], a
    ld   a, c
    ldh  [$FFCC], a
    ret

TrapLooks:
    ; the items the traps look like: picked as Link comes into another room (hMapRoom), so one he can see does not
    ; change when he finds the item it looks like
    ldh  a, [$FFF6]
    ld   hl, T_LOOKROOM
    cp   [hl]
    jr   nz, .pick
    ld   a, [T_LOOKS]
    inc  a
    ret  nz
.pick:
    ldh  a, [$FFF6]
    ld   [hl], a
    push bc
    ld   hl, T_OWNED
    ld   b, $10
    xor  a
.clear:
    ld   [hl+], a
    dec  b
    jr   nz, .clear
    ld   de, $DB00              ; the inventory: 16 slots
    ld   b, $10
    ld   h, HIGH(T_OWNED)
.slot:
    ld   a, [de]
    inc  de
    and  $0F
    or   LOW(T_OWNED)
    ld   l, a
    ld   [hl], a
    dec  b
    jr   nz, .slot
    xor  a                      ; (an empty slot)
    ld   [T_OWNED], a
    ld   a, [$DB3E]             ; the flippers
    ld   [T_OWNED + $0F], a
    ld   de, LOOKS_
    ld   bc, T_LOOKS
.list:
    push de
.item:
    ld   a, [de]                ; the first of the list he does not own (0, at its end: never owned)
    inc  de
    or   LOW(T_OWNED)
    ld   l, a
    ld   a, [hl]
    and  a
    jr   nz, .item
    pop  de
    ld   a, l
    and  $0F
    push hl
    jr   z, .refill
    add  a, LOW(LOOK_ITEMS_)
    ld   l, a
    ld   h, HIGH(LOOK_ITEMS_)
    jr   .look
.refill:
    ld   hl, $000F
    add  hl, de
.look:
    ld   a, [hl]
    ld   [bc], a
    ld   hl, $0010              ; the next list
    add  hl, de
    ld   d, h
    ld   e, l
    pop  hl
    inc  c
    ld   a, c
    cp   LOW(T_LOOKS) + 8
    jr   nz, .list
    pop  bc
    ret

SwapDirs:
    ; a: buttons. Right and left swapped, up and down
    ld   d, a
    and  $F0
    ld   e, a
    ld   a, d
    and  $05                    ; right, up
    add  a, a
    or   e
    ld   e, a
    ld   a, d
    and  $0A                    ; left, down
    srl  a
    or   e
    ret

TrapFrame:
    ; every frame in the world (MainLoop): Link's tint, ice while frozen, gray while locked. The game draws him in the
    ; vblank that follows (DrawLinkSprite), in the palette LINK_PAL holds
    call TrapInit
    ld   a, [$C11C]             ; wLinkMotionState
    cp   $03                    ; the screen fades to white: the game lightens the tint too
    ret  z
    call LinkPal
    ld   a, [$C11C]
    cp   $04                    ; it loads the new room and fades in, to its palettes: no tint until it is over
    jr   z, .fadeIn
    ld   a, [$DB96]             ; wGameplaySubtype
    cp   $07
    jr   z, .world
.fadeIn:
    xor  a
    ld   [T_PAL], a
    ret
.world:
    ld   hl, ICE_
    ld   a, [T_FREEZE]
    and  a
    jr   nz, .tint
    ld   hl, GRAY_
    ld   a, [T_LOCK]
    and  a
    jp   z, Release
.tint:
    push hl
    call Used                   ; c: the palettes the other sprites use
    ld   a, [T_PAL]
    and  a
    jr   z, .pick
    call PalBit
    and  c
    jr   z, .colors             ; still free
    push bc
    call Release
    pop  bc
.pick:
    ld   e, $06                 ; 6, else 7, else 5 (the enemy glow tries 5 first)
    ld   a, $40
    and  c
    jr   z, .borrow
    ld   e, $07
    ld   a, $80
    and  c
    jr   z, .borrow
    ld   e, $05
    ld   a, $20
    and  c
    jr   z, .borrow
    pop  hl                     ; (none free: no tint)
    ret
.borrow:
    ld   a, e
    ld   [T_PAL], a
.colors:
    ld   a, [T_PAL]
    call PalAddr
    ld   d, h
    ld   e, l
    pop  hl
    ld   b, $08
.copy:
    ld   a, [hl+]
    ld   [de], a
    inc  de
    dec  b
    jr   nz, .copy
    ld   hl, $DDD1              ; wPaletteDataFlags: the sprite palettes
    set  1, [hl]
    ld   a, [T_PAL]
    ld   [LINK_PAL], a
    ret

LinkPal:
    ; LINK_PAL: his own palette, as the game draws him (green 0, red 2, blue 3), or the one linkspalette sets
    ld   a, [CFG_LINKPAL]
    cp   $FF
    jr   nz, .set
    ld   a, [$DC0F]             ; wTunicType
    and  a
    jr   z, .set
    inc  a
.set:
    cp   $03                    ; blue: the purple mail (patches/hearts.py, bit 3 of $DB6D) adds attribute bit 4
    jr   nz, .store
    push bc
    ld   b, a
    ld   a, [$DB6D]
    and  $08
    rlca
    or   b
    pop  bc
.store:
    ld   [LINK_PAL], a
    ret

Used:
    ; c: the palettes (a bit each) of the entities' sprites (wDynamicOAMBuffer; with the free camera, most of them
    ; went to the emulator's extra sprites: EXT_PALS, patches/freecamera.py) and the enemy glow's and star's
    ld   a, [EXT_PALS]
    ld   c, a
    ld   a, [EXT_PALS + 1]
    or   c
    ld   c, a
    ld   hl, $C030
    ld   b, 24
.sprite:
    ld   a, [hl+]               ; (Y 0: none)
    inc  hl
    inc  hl
    and  a
    jr   z, .skip
    ld   a, [hl]
    and  $07
    call PalBit
    or   c
    ld   c, a
.skip:
    inc  hl
    dec  b
    jr   nz, .sprite
    ld   a, [GLOWS]
    call Borrowed
    ld   a, [STARS]
Borrowed:
    ; a: a palette borrowed by the enemy code (5-7, else none): c gets its bit
    cp   $05
    ret  c
    cp   $08
    ret  nc
    call PalBit
    or   c
    ld   c, a
    ret

Release:
    ; the borrowed palette gets the room's colors back, from the game's own copy in WRAM bank 2 (patches/enemydrops.py
    ; Release)
    ld   a, [T_PAL]
    and  a
    ret  z
    ld   c, a
    xor  a
    ld   [T_PAL], a
    ld   a, c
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

PalAddr:
    ; a: a sprite palette. hl: its colors in wObjPal ($DC50)
    add  a, a
    add  a, a
    add  a, a
    add  a, $50
    ld   l, a
    ld   h, $DC
    ret

PalBit:
    ; a: a palette (0-7). a: its bit (b kept)
    push bc
    ld   b, a
    ld   a, $01
    inc  b
.loop:
    dec  b
    jr   z, .done
    add  a, a
    jr   .loop
.done:
    pop  bc
    ret
    """.replace("NUMBERS_", "$%04X" % NUMBERS).replace("RUPOORS_", "$%04X" % RUPOORS_AT).replace("LOOK_ITEMS_", "$%04X" % LOOK_ITEMS).replace("LOOKS_", "$%04X" % LOOKS).replace("ICE_", "$%04X" % ICE).replace("GRAY_", "$%04X" % GRAY), 0x4000))
    assert len(code) < NUMBERS - 0x4000, hex(len(code))
    bank[0:len(code)] = code
    numbers = b"".join(numberTiles(value) for value in NUMBER_VALUES)
    bank[NUMBERS - 0x4000:NUMBERS - 0x4000 + len(numbers)] = numbers

    linkpal = int(settings.linkspalette) if int(settings.linkspalette) >= 0 else 0xFF  # (aesthetics.forceLinksPalette)
    kinds = harmKinds(settings)
    config = bytes([LEVELS[settings.trapdamage], LEVELS[settings.trapfreeze], LEVELS[settings.traprupoor], linkpal,
                    len(kinds) or 1] + (kinds or [DAMAGE_KIND]))
    bank[CFG - 0x4000:CFG - 0x4000 + len(config)] = config
    # (Link's colors: 1 the outline, 2 the tunic, 3 the skin)
    bank[GRAY - 0x4000:GRAY - 0x4000 + 8] = _color(31, 31, 31) + _color(4, 4, 5) + _color(13, 13, 14) + _color(23, 23, 24)
    bank[ICE - 0x4000:ICE - 0x4000 + 8] = _color(31, 31, 31) + _color(2, 6, 17) + _color(14, 23, 31) + _color(26, 31, 31)
    data = b"".join(bytes([v & 0xFF, v >> 8]) for v in RUPEE_STEPS)
    bank[RUPOORS_AT - 0x4000:RUPOORS_AT - 0x4000 + len(data)] = data

    # The joypad (00:02EC call ReadJoypadState): rst 8 $2F, TrapJoypadHook (traps.asm) reads it and the traps change it
    rom.patch(0x00, 0x02EC, "CD1E28", ASM("ld a, $2F\nrst 8"))
    # Link's palette (DrawLinkSprite, 00:1D8C and 00:1DD2, his tunic's or the one forceLinksPalette set): LINK_PAL,
    # which TrapFrame sets
    for addr in (0x1D8C, 0x1DD2):
        old = bytes(rom.banks[0][addr:addr + 9])
        assert old in (bytes.fromhex("FA0FDCA728033CB677"),) or (old[0] == 0x3E and old[2:] == bytes(5) + b"\xB6\x77"), old.hex()
        rom.banks[0][addr:addr + 7] = bytes.fromhex("FAABDB00000000")  # ld a, [LINK_PAL] (then or [hl], ld [hl], a)
