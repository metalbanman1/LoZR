# Traps (settings traps and trapdamage, trapfreeze, traprupoor, trapinvert, trapambush, traplock): the trap items
# (itempool.py) TRAP_DAMAGE, a harmful trap of one of the enabled kinds (picked when it is found), and the rupoors
# (TRAP_RUPEES and RUPOOR_*: an amount each, rolled with the seed, locations/items.py RUPOORS). Their code is in
# TRAP_BANK: TrapHarm and TrapRupoor (from the chest handlers, patches/bank3e.asm/chest.asm
# and traps.asm), TrapJoypad (every frame after the joypad is read: a frozen Link only mashes buttons, a locked one
# uses no items, inverted controls swap the directions) and TrapFrame (MainLoop: Link's tint, ice while frozen and
# gray while locked, in a sprite palette no other sprite uses).
import binascii
from assembler import ASM
import assembler
import patches.freecamera

TRAP_BANK = 0x7C
CFG = 0x7F00             # damage level, freeze level, rupoor level, Link's palette ($FF: his tunic's), kinds (count, ids)
PAL5 = 0x7F10            # sprite palette 5's own colors
GRAY = 0x7F18
ICE = 0x7F20
RUPOORS = 0x7F40         # the rupoors' amounts (2 bytes each), as RUPEE_STEPS: chest item $68 is the 50, $77-$7E the others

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

T_FREEZE := $B900               ; SRAM: the freeze's time left (8 frames a tick)
T_INVERT := $B901               ; the inverted controls'
T_LOCK := $B902                 ; the item lock's
T_SUB := $B903                  ; frames to the next tick
T_RATE := $B904                 ; the freeze's drain (health units a tick)
T_PAL := $B905                  ; the palette borrowed for Link's tint (0: none)
T_ROOM := $B906                 ; the room it was borrowed in (2 bytes)
T_BACK := $B908                 ; its own colors (8 bytes)
T_PREV := $B910                 ; the buttons held last frame
T_SIGN := $B911                 ; $A7 once these are set up
LINK_PAL := $DBAB               ; WRAM (unused by the game): the palette Link is drawn in (00:1D8C and 00:1DD2 read it)
TRAP_HOLD := $C504              ; WRAM (unused): bit 0 frozen or locked, bit 1 inverted (patches/controls.asm reads it)
GLOWS := $B550                  ; (the enemy glow's and star's palettes: patches/enemydrops.py)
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
    cp   $A7
    ret  z
    ld   hl, T_FREEZE
    ld   b, $11
    xor  a
.clear:
    ld   [hl+], a
    dec  b
    jr   nz, .clear
    ld   a, $A7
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
    ; (with rupees left to take once the counter is at 0, the game would take them from the next ones found)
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
    ld   [$DB92], a             ; wSubstractRupeeBufferLow
    ld   a, d
    ld   [$DB91], a             ; wSubstractRupeeBufferHigh
    pop  bc
    ret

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
    ret  nz
    call TrapInit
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
    ld   a, [T_INVERT]
    and  a
    jr   z, .store
    ld   a, b
    call SwapDirs
    ld   b, a
    ld   a, c
    call SwapDirs
    ld   c, a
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
    and  a
    ret  z
    ld   a, b
    ldh  [$FFCB], a
    ld   a, c
    ldh  [$FFCC], a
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
    call LinkPal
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
    ld   e, a
    ldh  a, [$FFF6]             ; (another room: its palettes 6 and 7 came with it)
    ld   hl, T_ROOM
    cp   [hl]
    jr   nz, .again
    ldh  a, [$FFF7]
    inc  hl
    cp   [hl]
    jr   nz, .again
    ld   a, e
    call PalBit
    and  c
    jr   z, .colors             ; still free
.again:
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
    ldh  a, [$FFF6]
    ld   [T_ROOM], a
    ldh  a, [$FFF7]
    ld   [T_ROOM + 1], a
    ld   a, e
    call PalAddr
    ld   de, T_BACK
    ld   b, $08
.keep:
    ld   a, [hl+]
    ld   [de], a
    inc  de
    dec  b
    jr   nz, .keep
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
    ; c: the palettes (a bit each) of the entities' sprites (wDynamicOAMBuffer) and the enemy glow's and star's
    ld   c, $00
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
    ; the borrowed palette gets its colors back (in another room since: palette 5 its own; 6 and 7 came with it)
    ld   a, [T_PAL]
    and  a
    ret  z
    ld   c, a
    xor  a
    ld   [T_PAL], a
    ld   a, c
    call PalAddr
    ld   d, h
    ld   e, l
    ld   hl, T_BACK
    ldh  a, [$FFF6]
    ld   b, a
    ld   a, [T_ROOM]
    cp   b
    jr   nz, .moved
    ldh  a, [$FFF7]
    ld   b, a
    ld   a, [T_ROOM + 1]
    cp   b
    jr   z, .give
.moved:
    ld   a, c
    cp   $05
    ret  nz
    ld   hl, PAL5_
.give:
    ld   b, $08
.loop:
    ld   a, [hl+]
    ld   [de], a
    inc  de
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
    """.replace("RUPOORS_", "$%04X" % RUPOORS).replace("ICE_", "$%04X" % ICE).replace("GRAY_", "$%04X" % GRAY)
       .replace("PAL5_", "$%04X" % PAL5), 0x4000))
    assert len(code) < CFG - 0x4000, hex(len(code))
    bank[0:len(code)] = code

    linkpal = int(settings.linkspalette) if int(settings.linkspalette) >= 0 else 0xFF  # (aesthetics.forceLinksPalette)
    kinds = harmKinds(settings)
    config = bytes([LEVELS[settings.trapdamage], LEVELS[settings.trapfreeze], LEVELS[settings.traprupoor], linkpal,
                    len(kinds) or 1] + (kinds or [DAMAGE_KIND]))
    bank[CFG - 0x4000:CFG - 0x4000 + len(config)] = config
    pal = 0x1518 + 5 * 8  # ObjectPalettes (21:5518)
    bank[PAL5 - 0x4000:PAL5 - 0x4000 + 8] = rom.banks[0x21][pal:pal + 8]
    # (Link's colors: 1 the outline, 2 the tunic, 3 the skin)
    bank[GRAY - 0x4000:GRAY - 0x4000 + 8] = _color(31, 31, 31) + _color(4, 4, 5) + _color(13, 13, 14) + _color(23, 23, 24)
    bank[ICE - 0x4000:ICE - 0x4000 + 8] = _color(31, 31, 31) + _color(2, 6, 17) + _color(14, 23, 31) + _color(26, 31, 31)
    data = b"".join(bytes([v & 0xFF, v >> 8]) for v in RUPEE_STEPS)
    bank[RUPOORS - 0x4000:RUPOORS - 0x4000 + len(data)] = data

    # The joypad (00:02EC call ReadJoypadState): rst 8 $2F, TrapJoypadHook (traps.asm) reads it and the traps change it
    rom.patch(0x00, 0x02EC, "CD1E28", ASM("ld a, $2F\nrst 8"))
    # Link's palette (DrawLinkSprite, 00:1D8C and 00:1DD2, his tunic's or the one forceLinksPalette set): LINK_PAL,
    # which TrapFrame sets
    for addr in (0x1D8C, 0x1DD2):
        old = bytes(rom.banks[0][addr:addr + 9])
        assert old in (bytes.fromhex("FA0FDCA728033CB677"),) or (old[0] == 0x3E and old[2:] == bytes(5) + b"\xB6\x77"), old.hex()
        rom.banks[0][addr:addr + 7] = bytes.fromhex("FAABDB00000000")  # ld a, [LINK_PAL] (then or [hl], ld [hl], a)
