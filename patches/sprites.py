"""Room for every entity's sprites. The game has 24 for all of them (wDynamicOAMBuffer): when they are full, the entities
draw over each other's (flicker, missing parts, no star over a marked enemy).

With the LoZR core, what an entity drew goes to the core's extra sprites (command 17) before the next one draws: each has
all 24. They come and go with the game's own (command 18). The free camera has its own way (patches/freecamera.py
FlushLast); this is for games without it, and for rooms where it is off. On other emulators all is as in the game."""
import binascii
from assembler import ASM
from patches import banks

SPRITES_BANK = banks.SPRITES

# In this bank, and in the free camera's (PlainAnimate)
SOURCE = """
SPR_START := $CE7B          ; (WRAM $C5E0-$CE7F: the game uses none of it) wOAMNextAvailableSlot before the last entity drew
SPR_USED  := $CE7C          ; and wC3C1 (the bytes used this frame)
SPR_ON    := $CE7D          ; not 0: the core takes them

SpritesStart:               ; the entity pass starts
    xor  a
    ld   [SPR_ON], a
    ldh  a, [$FF7E]
    cp   $5A
    ret  nz
    ldh  a, [$FF7B]         ; (an older core)
    inc  a
    ret  z
    ld   [SPR_ON], a
    ld   a, [$C3C0]
    ld   [SPR_START], a
    ld   a, [$C3C1]
    ld   [SPR_USED], a
    ret

SpritesAway:                ; what the last entity drew goes to the core, and its place is free again. Keeps bc
    ld   a, [SPR_ON]
    and  a
    ret  z
    ld   a, [SPR_START]
    ld   e, a
    ld   a, [$C3C0]
    cp   e
    ret  z
    ld   d, a
    ld   hl, $DDB0          ; the core's parameters: wDynamicOAMBuffer, its size, from, to
    ld   a, $30
    ld   [hl+], a
    ld   a, $C0
    ld   [hl+], a
    ld   a, $60
    ld   [hl+], a
    ld   a, e
    ld   [hl+], a
    ld   [$C3C0], a
    ld   a, d
    ld   [hl+], a
    ld   a, [SPR_USED]
    ld   [$C3C1], a
    ld   a, 17
    ldh  [$FF7F], a
    ld   a, [$DEFA]         ; the palettes of the extra sprites (patches/traps.py): the core says which these have
    or   [hl]
    ld   [$DEFA], a
    ret
"""


def moreSprites(rom, camera):
    """After patches/lostchecks.py, which has the call of AnimateEntity"""
    import patches.freecamera
    patches.freecamera.expandRom(rom)
    code = binascii.unhexlify(ASM("""
        jp   AllGo
        jp   Behind
        jp   Loop
    """ + SOURCE + """
    AllGo:                          ; the game hides all sprites (01:5F2E): the core's too (command 18)
        ld   de, $00FF
        jr   hideThem
    Behind:                         ; the game's code is done: the small effects it drew after the entities go behind them
        call SpritesAway
        xor  a
        ld   [SPR_ON], a
        ; (as 01:5F4B) those behind the menu's window as it opens, or behind a text box, are hidden
        ld   a, [$C14F]             ; wInventoryAppearing
        and  a
        jr   z, textBox
        ld   a, [$DB9A]             ; wWindowY
        add  a, 8
        ld   d, a
        ld   e, $FF
        jr   hideThem
    textBox:
        ld   a, [$DB9A]
        and  a
        ret  z
        ld   a, [$C19F]             ; wDialogState
        and  a
        ret  z
        ld   de, $003D
        rlca
        jr   nc, hideThem           ; (the box is at the top)
        ld   de, $58FF
    hideThem:                       ; d, e: the first and last Y
        ld   hl, $DDB0              ; the core's parameters
        ld   a, d
        ld   [hl+], a
        ld   a, e
        ld   [hl+], a
        ld   de, $0100              ; (no tile stays)
        ld   a, [$C173]             ; wDialogIndex: a piece of heart is shown on its text's box
        cp   $4F
        jr   nz, stay
        ld   a, [$C112]             ; wDialogIndexHi
        and  a
        jr   nz, stay
        ld   a, [$C19F]
        and  a
        jr   z, stay
        ld   de, $9A9F
    stay:
        ld   a, d
        ld   [hl+], a
        ld   [hl], e
        ld   a, 18
        ldh  [$FF7F], a
        ret

    Loop:                           ; the entity loop (00:39EE) without the free camera
        ld   a, $%(bank)02X
        ld   [$DBAF], a             ; wCurrentBank
        call SpritesStart
        ldh  a, [$FF7E]
        cp   $5A
        jr   nz, noCore
        ld   a, [$DEFA]             ; the last pass's palettes
        ld   [$DEFB], a
        xor  a
        ld   [$DEFA], a
        ld   [$DDB0], a             ; a pass starts, without the camera (command 13)
        ld   a, 13
        ldh  [$FF7F], a
    noCore:
        ld   bc, $000F
    entity:                         ; (as 00:39F2)
        ld   a, c
        ld   [$C123], a             ; wActiveEntityIndex
        ld   hl, $C280              ; wEntitiesStatusTable
        add  hl, bc
        ld   a, [hl]
        and  a
        jr   z, nextEntity
        push af
        call SpritesAway
        pop  af
        ldh  [$FFEA], a             ; hActiveEntityStatus
        call Animate
        ld   a, $%(bank)02X
        ld   [$DBAF], a
        ld   a, [$C123]
        ld   c, a
        ld   b, $00
    nextEntity:
        dec  c
        bit  7, c
        jr   z, entity
        jp   SpritesAway

    Animate:
        ld   a, $%(bank)02X
        push af
        ld   de, $0973              ; pop af / ld [rSelectROMBank], a / ret
        push de
        jp   $%(animate)04X
    """ % {"bank": SPRITES_BANK, "animate": 0x3A18 if camera else rom.banks[0][0x3A01] | rom.banks[0][0x3A02] << 8}, 0x4000))
    bank = rom.banks[SPRITES_BANK]
    assert not any(bank), "SPRITES_BANK in use"
    bank[0:len(code)] = code
    if not camera:
        assert rom.banks[0][0x3A00] == 0xCD
        rom.patch(0x00, 0x39EE, ASM("ld b, $00\nld c, $0F\nld a, c"), ASM("ld a, $1E\nrst 8\nret"), fill_nop=True)
    # HideAllSprites (01:5F2E, each frame before the game's code; it also closes the SRAM), and before HideSprites (01:5F4B, each
    # frame after it: behind the menu or a text box)
    code = ASM("""
        ld   hl, $0000
        ld   [hl], l
        ld   a, $48
        rst  8
        ld   hl, $C000              ; wOAMBuffer
        ld   b, 40
        ld   a, $F4
    hide:
        ld   [hl+], a
        inc  hl
        inc  hl
        inc  hl
        dec  b
        jr   nz, hide
        ret
    """, 0x5F2E)
    before = 0x5F2E + len(code) // 2
    rom.patch(0x01, 0x1F2E, "210000F0FEA72804360018023" "6FF06283EF42100C022232323" "0520F9C9", code + ASM("ld a, $49\nrst 8\njp $5F4B"), fill_nop=True)
    rom.patch(0x00, 0x035C, "CD4B5F", ASM("call $%04X" % before))
    # An entity can have the sprites' order turned around for a frame ($DE00: Eagle's Tower's pillars stand before Link): the
    # core's too (command 19). In the bytes of a check for the Game Boy Color
    rom.patch(0x36, 0x32BF, "F0FEA7C8" "FA00DEA7C8FA95DBFE0BC0FA96DBFE07C0" "AFEA00DE",
              "FA00DEA7C8FA95DBFE0BC0FA96DBFE07C0" "3E13E07F" "AFEA00DE")
