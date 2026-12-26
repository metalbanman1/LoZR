# Traps (settings traps and trapdamage, trapfreeze, traprupoor, trapinvert, trapambush, traplock, trapminus): the trap items
# (itempool.py) TRAP_DAMAGE, a harmful trap of one of the enabled kinds (picked when it is found), and the rupoors
# (TRAP_RUPEES and RUPOOR_*: an amount each, rolled with the seed, locations/items.py RUPOORS). Their code is in
# TRAP_BANK: TrapHarm and TrapRupoor (from the chest handlers, patches/bank3e.asm/chest.asm
# and traps.asm), TrapJoypad (every frame after the joypad is read: a frozen Link only mashes buttons, a locked one
# uses no items, inverted controls swap the directions) and TrapFrame (MainLoop: Link's tint, ice while frozen and
# gray while locked, in a sprite palette no other sprite uses).
# A trap looks like an item Link does not own yet (of those the seed has), a dungeon's too where such an item could be (a key
# of another dungeon only with Keysanity), or like rupees, bombs or arrows once he owns them all: TrapLooks picks the items
# (TRAP_LOOKS: 16, by the room's number, and the spot's for a pot's, bush's or enemy's) as he comes into a room, from the lists of addTrapLooks. For the small keys the game
# counts those he found (KEY_COUNTS). A rupoor out of a chest shows black (chest.asm RenderChestItem).
# The minus drops (MINUS_*: locations/items.py) look like the bombs, arrows, powder or heart they take (TrapMinus); once Link
# has one, it shows over his head with its number (chest.asm DrawCounted, patches/pickups.py), instead of a text.
import binascii
import random
from assembler import ASM
from patches import banks
import assembler
import patches.freecamera
from locations.constants import CHEST_ITEMS, INVENTORY_MAP
from locations.items import *

TRAP_BANK = banks.TRAPS
CFG = 0x7F00             # damage level, freeze level, rupoor level, Link's palette ($FF: his tunic's), kinds (count, ids)
GRAY = 0x7F18
ICE = 0x7F20
LOOKS = 0x6000           # 16 lists of LOOKS_SIZE: chest items in a random order, $FF, a refill's
LOOKS_SIZE = 0x60
LOOK_OWN = 0x6600        # the items to own: inventory id, chest item; 0
LOOK_HAVE = 0x6640       # the others: chest item, its dungeon ($FF: it can be anywhere), then Link has it when the bits (mask)
                         # of the byte at an address are this much or more: address, mask, amount; 0
KEY_AT = 0x5FC0          # KEY_COUNTS: address, one key, mask
TRAP_LOOKS = 0xB920      # SRAM: the 16 chest items the traps look like now, by the room's number (its two digits, one xor the other)
RUPOORS_AT = 0x7F40      # the rupoors' amounts (2 bytes each), as RUPEE_STEPS: chest item $68 is the 50, $77-$7E the others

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
    for spot in spots:
        if spot.item == MINUS_DROP:
            kind = rnd.choice(list(MINUS_AMOUNTS))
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


# How many small keys Link found, by dungeon (1-8, the Color Dungeon 0): the room status it is in (of rooms that do not exist: they
# are saved), its lowest bit, how many bits (it stops there: a pool with extra keys has up to 5 of a dungeon with 3)
KEY_COUNTS = {1: (0xDA78, 0, 3), 5: (0xDA78, 3, 3), 3: (0xDA36, 0, 4), 8: (0xDA36, 4, 4), 6: (0xD9FC, 0, 3), 4: (0xD9FC, 3, 3),
              7: (0xD9FC, 6, 2), 0: (0xDA9E, 0, 3), 2: (0xDA9E, 3, 3)}


# What a trap can look like: the items to own, those of the dungeons, and what Link picks up all the time
LOOK_LIKE = {item: int(INVENTORY_MAP[item], 16) for item in (
    SWORD, POWER_BRACELET, SHIELD, BOW, HOOKSHOT, MAGIC_ROD, PEGASUS_BOOTS, OCARINA, FEATHER, SHOVEL, MAGIC_POWDER,
    BOOMERANG)}
LOOK_REFILLS = (RUPEES_20, BOMB, ARROWS_10, RUPEES_50, RUPEES_100, BOMB, ARROWS_10, RUPEES_20) * 2


def dungeonLooks(item_list, settings):
    """The dungeons' items a trap can look like: [(item, its dungeon or None: anywhere, address, mask, amount: LOOK_HAVE)] by kind"""
    count = {}
    for spot in item_list:
        count[spot.item] = count.get(spot.item, 0) + 1
    kinds = []
    def kind(name, where, has):
        items = [("%s%d" % (name, d), None if where else d) + has(d) for d in range(9) if count.get("%s%d" % (name, d))]
        if items:
            kinds.append(items)
    def keys(name):
        def has(d):
            address, low, bits = KEY_COUNTS[d]
            total = KEYRING_SIZE[d] if name == "KEYRING" else count["KEY%d" % d]
            return address, (1 << bits) - 1 << low, min(total, (1 << bits) - 1) << low
        return has
    # (the map, compass, beak and nightmare key of dungeon n: wDungeonItemFlags, 5 bytes each; the Color Dungeon's at $DDDA)
    flag = lambda nr: lambda d: ((0xDB16 + (d - 1) * 5 if d else 0xDDDA) + nr, 0xFF, 1)
    kind("KEY", settings.dungeon_keys == "keysanity", keys("KEY"))
    kind("KEYRING", settings.dungeon_keys == "keysanity", keys("KEYRING"))
    kind("NIGHTMARE_KEY", settings.nightmare_keys == "keysanity", flag(3))
    kind("MAP", settings.dungeon_maps == "keysanity", flag(0))
    kind("COMPASS", settings.dungeon_maps == "keysanity", flag(1))
    kind("STONE_BEAK", settings.dungeon_beaks == "keysanity", flag(2))
    kind("BOSS_SOUL", True, lambda d: (0xDAFF, 1 << d - 1, 1 << d - 1))  # patches/bosssouls.py
    if settings.instruments:
        kind("INSTRUMENT", True, lambda d: (0xDB65 + d - 1, 0x02, 0x02))
    return kinds


def addTrapLooks(rom, item_list, seed, settings):
    """The lists TrapLooks picks from: the items of the seed, each list in an order of its own. Half the traps look like one of
    the dungeons' items (each kind as often), while there are some Link does not have that can be there"""
    rnd = random.Random(b"looks" + seed)
    found = {spot.item for spot in item_list}
    own = [item for item in LOOK_LIKE if item in found]
    kinds = dungeonLooks(item_list, settings)
    weights = [(item, 1 / len(own)) for item in own]
    have = [(FLIPPERS, None, 0xDB3E, 0xFF, 1)] if FLIPPERS in found else []
    weights += [(FLIPPERS, 1 / max(len(own), 1))] if have else []
    for items in kinds:  # (of a kind that stays in its dungeon only that dungeon's can be: it counts alone)
        weights += [(entry[0], 1 / len(kinds) / (len(items) if entry[1] is None else 1)) for entry in items]
        have += items
    refills = list(LOOK_REFILLS)
    rnd.shuffle(refills)
    data = bytearray()
    for refill in refills:
        order = sorted(weights, key=lambda w: rnd.random() ** (1 / w[1]), reverse=True)
        ids = bytes(CHEST_ITEMS[item] for item, _ in order)
        assert len(ids) + 2 <= LOOKS_SIZE and max(ids, default=0) < 0xA0
        data += (ids + bytes([0xFF, CHEST_ITEMS[refill]])).ljust(LOOKS_SIZE, b"\0")
    assert len(data) == 16 * LOOKS_SIZE
    bank = rom.banks[TRAP_BANK]
    def put(address, data, end):
        assert address + len(data) <= end and not any(bank[address - 0x4000:end - 0x4000])
        bank[address - 0x4000:address - 0x4000 + len(data)] = data
    put(LOOKS, data, LOOK_OWN)
    put(LOOK_OWN, b"".join(bytes([LOOK_LIKE[item], CHEST_ITEMS[item]]) for item in own) + b"\0", LOOK_HAVE)
    put(LOOK_HAVE, b"".join(bytes([CHEST_ITEMS[item], 0xFF if d is None else (d - 1) % 9, address & 0xFF, address >> 8, mask, amount])
                            for item, d, address, mask, amount in have) + b"\0", 0x7000)
    put(KEY_AT, b"".join(bytes([address & 0xFF, address >> 8, 1 << low, (1 << bits) - 1 << low])
                         for address, low, bits in (KEY_COUNTS[(n + 1) % 9] for n in range(9))), LOOKS)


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
    jp   CountKey               ; $4012

T_FREEZE := $B900               ; SRAM: the freeze's time left (8 frames a tick)
T_INVERT := $B901               ; the inverted controls'
T_LOCK := $B902                 ; the item lock's
T_SUB := $B903                  ; frames to the next tick
T_RATE := $B904                 ; the freeze's drain (health units a tick)
T_PAL := $B905                  ; the palette borrowed for Link's tint (0: none)
T_TAKEN := $B906                ; (2 bytes) what the last rupoor took
T_PREV := $B910                 ; the buttons held last frame
T_SIGN := $B911                 ; $A8 once these are set up
T_LOOKROOM := $B912             ; the room T_LOOKS was picked in
T_LOOKS := $B920                ; (16 bytes, TRAP_LOOKS) the items the traps look like; the first $FF: to pick
LOOK_OK := $CC00                ; WRAM, only used within TrapLooks (the game uses none of $C5E0-$CE7F): by chest item, not 0: a look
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
    ld   hl, LOOK_OK
    ld   b, $A0
    xor  a
.clear:
    ld   [hl+], a
    dec  b
    jr   nz, .clear
    ld   de, LOOK_OWN_          ; the items to own: those not in the inventory
.own:
    ld   a, [de]
    inc  de
    and  a
    jr   z, .others
    ld   c, a
    ld   hl, $DB00
    ld   b, $10
.slot:
    ld   a, [hl+]
    cp   c
    jr   z, .owned
    dec  b
    jr   nz, .slot
    ld   a, [de]
    ld   l, a
    ld   h, HIGH(LOOK_OK)
    ld   [hl], $01
.owned:
    inc  de
    jr   .own
.others:
    ld   c, $FE                 ; the dungeon Link is in (0-7, the Color Dungeon 8), $FE: none
    ld   a, [$DBA5]             ; wIsIndoor
    and  a
    jr   z, .dungeon
    ldh  a, [$FFF7]             ; hMapId
    cp   $08
    jr   c, .this
    inc  a
    jr   nz, .dungeon
    ld   a, $08
.this:
    ld   c, a
.dungeon:
    ld   hl, LOOK_HAVE_
.other:
    ld   a, [hl+]
    and  a
    jr   z, .lists
    ld   e, a
    ld   a, [hl+]               ; where it can be
    cp   c
    jr   z, .here
    inc  a
    jr   z, .here
    inc  hl
    inc  hl
    inc  hl
    inc  hl
    jr   .other
.here:
    ld   a, [hl+]
    ld   d, a
    ld   a, [hl+]
    push hl
    ld   h, a
    ld   l, d
    ld   a, [hl]
    pop  hl
    and  [hl]
    inc  hl
    cp   [hl]
    inc  hl
    jr   nc, .other             ; he has it
    ld   d, HIGH(LOOK_OK)
    ld   a, $01
    ld   [de], a
    jr   .other
.lists:
    ld   de, LOOKS_
    ld   bc, T_LOOKS
.list:
    push de
    ld   h, HIGH(LOOK_OK)
.item:
    ld   a, [de]                ; the first of the list that can be, at its end the refill
    inc  de
    ld   l, a
    inc  a
    jr   z, .refill
    ld   a, [hl]
    and  a
    jr   z, .item
    ld   a, l
    jr   .look
.refill:
    ld   a, [de]
.look:
    ld   [bc], a
    pop  de
    ld   a, e
    add  a, LOOKS_SIZE_
    ld   e, a
    jr   nc, .nextList
    inc  d
.nextList:
    inc  c
    ld   a, c
    cp   LOW(T_LOOKS) + 16
    jr   nz, .list
    pop  bc
    ret

CountKey:
    ; b: a dungeon (0-7, else the Color Dungeon): one more of its small keys found
    ld   a, b
    cp   $08
    jr   c, .dungeon
    ld   a, $08
.dungeon:
    add  a, a
    add  a, a
    add  a, LOW(KEY_AT_)
    ld   l, a
    ld   h, HIGH(KEY_AT_)
    ld   a, [hl+]
    ld   e, a
    ld   a, [hl+]
    ld   d, a
    ld   a, [hl+]
    ld   b, a                   ; one key
    ld   c, [hl]                ; its bits
    ld   a, [de]
    and  c
    cp   c
    ret  z                      ; (full)
    ld   a, [de]
    add  a, b
    ld   [de], a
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
    """.replace("RUPOORS_", "$%04X" % RUPOORS_AT).replace("LOOK_OWN_", "$%04X" % LOOK_OWN).replace("LOOK_HAVE_", "$%04X" % LOOK_HAVE).replace("KEY_AT_", "$%04X" % KEY_AT).replace("LOOKS_SIZE_", "%d" % LOOKS_SIZE).replace("LOOKS_", "$%04X" % LOOKS).replace("ICE_", "$%04X" % ICE).replace("GRAY_", "$%04X" % GRAY), 0x4000))
    assert len(code) < KEY_AT - 0x4000, hex(len(code))
    bank[0:len(code)] = code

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
