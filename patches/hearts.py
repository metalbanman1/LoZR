"""Layered hearts (setting layeredhearts): the blue mail gives a blue heart on top of each heart container (no half
damage any more), the Guardian Acorn gold ones on top of everything (until they are used up, no 3 hits limit).
Hits take the gold first, then the blue, then the red; healing fills the red, then the blue. With both mails they
are one, the purple mail, for good: the red's power and the blue's hearts (purple in the LoZR core, blue elsewhere).
A half heart with a layer behind shows it in its other half in the LoZR core (command 12), a plain half elsewhere.
See hearts.asm.

Hooks: UpdateHealth's tick (02:6342) and LoadHeartsCount (02:6414) go to hearts.asm (bank $36, $7300) through rst 8
$32/$33 (bank $3E extra.asm) and FarCall37 (from its bank switch, for bank $36). The STAT interrupt (00:03FC, the world's case) goes to heartsstat.asm in
WRAM bank 4 at $DC00 through 00:005B (no ROM bank switch: the game switches banks itself while it is on).
"""
import binascii
import os
import assembler
from assembler import ASM, Assembler
import patches.controls

BANK, ADDR, END = 0x36, 0x7300, 0x7F00  # bank $36: free from $7300 in the original game (patches/enemies.py has $7F00)
# The STAT interrupt's code in WRAM: the game uses banks 1-3 and 5, the free camera bank 4 to $D5FF (its entity
# pages), bank 6 to $DEFF (its records) and parts of bank 7; the stack is at the top of each bank
STAT_BANK, STAT_ADDR, STAT_END = 0x04, 0xDC00, 0xDF00
PAL_SAVE = 0x7EC0  # bank $21: PalSave (after CopyPalettesToVRAM)

# the colours of the blue and gold hearts (light, dark: as the red ones' $1419, $100A)
BLUE_LIGHT, BLUE_DARK = (6, 14, 31), (1, 3, 18)
GOLD_LIGHT, GOLD_DARK = (31, 25, 4), (21, 11, 0)
PURPLE = (19, 7, 30)  # Link's purple mail (the LoZR core's object colour set 8)


def _rgb(c):
    r, g, b = c
    return "$%04X" % (r | g << 5 | b << 10)


def setConstants(settings):
    """For bank $3E (extra.asm): the entries of hearts.asm"""
    assembler.const("HEARTS_TICK", ADDR)
    assembler.const("HEARTS_DRAW", ADDR + 3)
    assembler.const("HEARTS_BANK", BANK)
    assembler.const("FARCALL_BANK", patches.controls.FARCALL_ADDR + 6)
    assembler.const("LAYERED_HEARTS", 1 if settings.layeredhearts else 0)


def addLayeredHearts(rom):
    patches.controls.addFarCall37(rom)
    # Link's palette: LINK_PAL (patches/traps.py has the game read it already, and sets it each frame), else ours
    link_pal = bytes(rom.banks[0][0x1D8C:0x1D95])
    own_link_pal = link_pal == bytes.fromhex("FA0FDCA728033CB677")
    if own_link_pal:
        for addr in (0x1D8C, 0x1DD2):
            rom.patch(0x00, addr, "FA0FDCA728033CB677", "FAABDB00000000B677")  # ld a, [LINK_PAL] / or [hl] / ld [hl], a
    own = """    ld   a, [wTunicType]    ; (LINK_PAL ours: the tunic's palette, green 0, red 2, blue 3)
    and  a
    jr   z, .own
    inc  a
.own:
    ld   [LINK_PAL], a
""" if own_link_pal else ""
    # The STAT interrupt's code, for WRAM bank STAT_BANK at STAT_ADDR (HeartsTick copies it there)
    copy = lambda n: "\n".join("    ld   a, [hl+]\n    ldh  [c], a" for _ in range(n))
    stat = open(os.path.join(os.path.dirname(__file__), "heartsstat.asm")).read()
    stat = stat.replace("COPY10", copy(10)).replace("COPY6", copy(6))
    for name, color in (("BLUE_LIGHT", BLUE_LIGHT), ("BLUE_DARK", BLUE_DARK), ("GOLD_LIGHT", GOLD_LIGHT), ("GOLD_DARK", GOLD_DARK)):
        stat = stat.replace(name, _rgb(color))
    bar = (0x47FF, int(_rgb(BLUE_LIGHT)[1:], 16), int(_rgb(BLUE_DARK)[1:], 16), 0, 0x47FF, int(_rgb(GOLD_LIGHT)[1:], 16), int(_rgb(GOLD_DARK)[1:], 16), 0)
    stat = stat.replace("HEART_CHANNELS", ", ".join("%d" % (color >> shift & 31) for color in bar for shift in (0, 5, 10)))
    asm = Assembler()
    asm.process(stat, base_address=STAT_ADDR)
    asm.link()
    image = bytearray(list(asm.getSections())[0].data)
    # Its first two bytes tell HeartsTick that the code is there: this very code (a save state made with another version
    # has that one's, whose SAVE is elsewhere: the rooms' colours came out wrong)
    assert image[:2] == b"\x4C\x5A"
    sign = binascii.crc32(bytes(image[2:])) & 0xFFFF
    image[0], image[1] = sign & 0xFF | 0x01, sign >> 8 | 0x01  # (never 0)
    assert len(image) <= STAT_END - STAT_ADDR, "heartsstat.asm: %d bytes" % len(image)
    save = {name: addr for name, addr, _ in asm.getLabels()}["SAVE"]
    # CopyPalettesToVRAM (21:4000, in VBlank, WRAM bank 1 on): its two ends ("xor a / ld [wPaletteDataFlags], a / ret")
    # go to PalSave, which also puts the game's colour sets 6 and 7 (wBGPal7, wBGPal8) in the bar's SAVE, for it to
    # put them back after the bar: the room's colours as the game last copied them, whenever it did (patches/
    # chestcolors.py comes back to its $4005: the same ends)
    pal_save = ASM("""
    PalSave:
        xor  a
        ld   [$DDD1], a     ; wPaletteDataFlags (as the game's)
        ldh  a, [$FF95]     ; STAT_ON: the bar's code is in STAT_BANK
        and  a
        ret  z
        ldh  a, [$FF70]
        and  $07
        cp   $02
        ret  nc             ; (wBGPal1 is in WRAM bank 1)
        push af
        ld   hl, $DC40      ; wBGPal7, wBGPal8
        ld   de, $%04X      ; SAVE
        ld   b, 16
    .loop:
        ld   a, $01
        ldh  [$FF70], a
        ld   c, [hl]
        inc  hl
        ld   a, $%02X       ; STAT_BANK (no stack use while it is on: the stack is in bank 1)
        ldh  [$FF70], a
        ld   a, c
        ld   [de], a
        inc  de
        dec  b
        jr   nz, .loop
        ld   a, $01
        ldh  [$FF70], a
        pop  af
        ldh  [$FF70], a
        ret
    """ % (save, STAT_BANK), PAL_SAVE)
    code = bytes.fromhex(pal_save.decode() if isinstance(pal_save, bytes) else pal_save)
    assert PAL_SAVE + len(code) <= 0x7F00, "PalSave runs into patches/chestcolors.py's bank $21 space"
    assert not any(rom.banks[0x21][PAL_SAVE - 0x4000:PAL_SAVE - 0x4000 + len(code)]), "bank $21 space for PalSave is not free"
    rom.banks[0x21][PAL_SAVE - 0x4000:PAL_SAVE - 0x4000 + len(code)] = code
    for at in (0x0026, 0x005D):
        rom.patch(0x21, at, "AFEAD1DDC9", ASM("jp $%04X" % PAL_SAVE), fill_nop=True)
    source = open(os.path.join(os.path.dirname(__file__), "hearts.asm")).read()
    source = source.replace("STAT_BANK", "$%02X" % STAT_BANK).replace("STAT_ADDR", "$%04X" % STAT_ADDR)
    source = source.replace("STAT_SIGN_LO", "$%02X" % image[0]).replace("STAT_SIGN_HI", "$%02X" % image[1])
    source = source.replace("LINK_PAL_OWN\n", own).replace("PURPLE", _rgb(PURPLE))
    source = source.replace("STAT_IMAGE", "\n".join("    db   " + ", ".join("$%02X" % b for b in image[i:i + 16]) for i in range(0, len(image), 16)))
    asm = Assembler()
    asm.process(source, base_address=ADDR, bank=BANK)
    asm.link()
    code = list(asm.getSections())[0].data
    assert len(code) <= END - ADDR, "hearts.asm: %d bytes too many" % (len(code) - (END - ADDR))
    bank = rom.banks[BANK]
    assert not any(bank[ADDR - 0x4000:ADDR - 0x4000 + len(code)]), "bank $36 space for the layered hearts is not free"
    bank[ADDR - 0x4000:ADDR - 0x4000 + len(code)] = code

    # The STAT interrupt: in the world, the game's handler would only clear SCX (it is off there): ours, in WRAM bank
    # STAT_BANK (heartsstat.asm), once HeartsTick put it there and STAT_ON ($FF95, unused, cleared at start) to it. In
    # the free bytes between the interrupt vectors (the joypad one is never on; patches/instanttext.py has $0051-$0056):
    rom.patch(0x00, 0x03FC, "AFE043", "CD5B00")                      # xor a / ldh [rSCX], a -> call $005B
    rom.patch(0x00, 0x005B, "0000000000D900", "47F095A7C818E9")     # ld b, a (wGameplayType) / ldh a, [STAT_ON] / and a / ret z / jr $004B
    rom.patch(0x00, 0x004B, "0000000000", "E070C3%02X%02X" % ((STAT_ADDR + 2) & 0xFF, (STAT_ADDR + 2) >> 8))  # ldh [rSVBK], a / jp STAT_ADDR + 2
    rom.patch(0x00, 0x0043, "00000000", "AFE070C9")                 # $0043, the way back: xor a / ldh [rSVBK], a / ret
                                                                     # (WRAM bank 1: the stack is in banked WRAM)
    # LCDOff waits for line 145: the STAT interrupt off as well as the VBlank one meanwhile (00:28D3)
    rom.patch(0x00, 0x28D3, "CB87", "E6FC")                          # res 0, a -> and $FC
    # LoadRoom (00:30F4) turns the interrupts off but VBlank: the STAT one stays on (the bar keeps its colours
    # through room changes, when UpdateHealth does not run; it switches no ROM bank)
    rom.patch(0x00, 0x30F4, "3E01", "3E03")                          # ld a, IEF_VBLANK -> ld a, IEF_VBLANK | IEF_STAT
    # UpdateHealth (02:6342-63A2): the health tick, e = 1 when the health ran out (02:63A3)
    rom.patch(0x02, 0x2342, "F0E7E601285AFA00D6", "3E32CF7BA7C8C3A363")  # -> ld a, $32 / rst 8 / ld a, e / and a / ret z / jp $63A3
    # LoadHeartsCount (02:6414): the hearts and their colour sets. rst 8 comes back to wCurrentBank, which is not 2 when
    # the caller switched banks itself (00:3E3F LoadHeartsAndRupeesCount, from bank 1 on map loads): 2 meanwhile
    rom.patch(0x02, 0x2414, "FA00D65F1600C614EA00D62101D619D501", ASM("""
        ld   a, [$DBAF]
        push af
        ld   a, $02
        ld   [$DBAF], a
        ld   a, $33
        rst  8
        pop  af
        ld   [$DBAF], a
        ret
    """, 0x6414))
    # The hit (03:6D94): no half damage for the blue mail, no less for the acorn (the layers take it)
    rom.patch(0x03, 0x2D94, "FA0FDC", "181500")                      # -> jr $6DAB
    # The red mail's power (sword damage, recoil, ...): bit 4 of wTunics, red or purple (hearts.asm PurpleMail)
    rom.patch(0x03, 0x1771, "FA0FDCE601", "FA6DDBE610")              # ld a, [wTunicType] / and 1 -> ld a, [wTunics] / and $10
    if rom.banks[0x03][0x31A2:0x31A7] == bytes.fromhex("FA0FDCE601"):  # (with L3/L4 swords: bank $3E SwordDamageType)
        rom.patch(0x03, 0x31A2, "FA0FDCE601", "FA6DDBE610")
    rom.patch(0x03, 0x316C, "FA0FDCFE012807", "FA6DDBE6102007")      # cp 1 / jr z -> and $10 / jr nz
    rom.patch(0x03, 0x30CD, "FA0FDCFE012809", "FA6DDBE6102009")
    # The phone booth: the tunics in turn as the inventory has them (CycleTunic: not with both mails, purple for good)
    bank = rom.banks[0x06]
    at = bank.find(bytes.fromhex("FA0FDC216DDB3C"), 0x2A7C, 0x2BBC)  # (patches/phone.py) ld a, [wTunicType] / ld hl, wCollectedTunics / inc a
    assert at > 0, "the phone's tunic code"
    rom.patch(0x06, at, "FA0FDC216DDB3C", "3E19CFC9000000")         # -> ld a, $19 / rst 8 (CycleTunic) / ret
    # ... and the hits count down the Piece of Power only (the acorn ends with its gold hearts)
    rom.patch(0x03, 0x2DBE, "A7281E", "3D201E")                      # and a / jr z -> dec a / jr nz
