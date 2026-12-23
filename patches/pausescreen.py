"""Pause screen additions (patches/bank3e.asm/pausescreen.asm, in bank banks.PAUSE_SCREEN).

The golden leaves: LADXR keeps them in wGoldenLeaves and shows the slime key in their slot, so their count had no icon.
The leaf is an 8x8 tile of the overworld item tiles (InventoryOverworldItemsTiles, 0C/2C:4C00) the game leaves unused.

The instruments: a slot without its instrument showed a 2x2 of tile $7C with the number in a corner (on light), which
the keysanity layout stacks into "F" shapes. Now it is a picture like an instrument's: a solid block in the cycling
colour with its number in the middle. The game loads the instrument pictures (tiles $D0-$EF) during the pause screen's
vblanks, 64 bytes a stage (CopySirenInstrumentTiles, 00:0C3A); InstrumentTiles takes each half from the instrument
sheet or the number sheet, both in our bank, so a stage still copies 64 bytes.
"""
from assembler import ASM, const
from patches import banks

LEAF_TILE = 0xC9
_TILE_OFFSET = 0x0C00 + (LEAF_TILE - 0xC0) * 16  # in banks $0C (DMG) and $2C (GBC)

# Original art, in the pause screen's gold colours (BG palette 6): . light, 1 gold, 2 brown, 3 black
LEAF = [
    "....3333",
    "...31113",
    "..311123",
    ".3111213",
    ".311213.",
    ".31213..",
    ".3233...",
    "22......",
]

INSTRUMENT_SHEET = 0x7800  # (bank PAUSE_SCREEN) a copy of the game's instrument pictures (SirenInstrumentsTiles, $4D00)
NUMBER_SHEET = 0x7A00      # the same layout: each slot's number block
SHEET_SIZE = 0x200         # tiles $D0-$DF (top halves of the 8), $E0-$EF (bottom halves)


def _leafFree(rom):
    """The tile is still the game's (a graphics pack may use it: patches/aesthetics.py gfxMod)."""
    return all(rom.banks[bank][_TILE_OFFSET:_TILE_OFFSET + 16] == b'\xFF' * 16 for bank in (0x0C, 0x2C))


def setConstants(rom):
    const("LEAF_TILE", LEAF_TILE)
    const("LEAF_ICON", 1 if _leafFree(rom) else 0)
    const("INSTRUMENT_SHEET", INSTRUMENT_SHEET)
    const("NUMBER_SHEET", NUMBER_SHEET)


def _tile(pixels):
    """8 rows of 8 colours (0-3) to 2bpp."""
    data = bytearray()
    for row in pixels:
        lo = hi = 0
        for color in row:
            lo = lo << 1 | (color & 1)
            hi = hi << 1 | (color >> 1)
        data += bytes([lo, hi])
    return bytes(data)


def _numberBlock(glyph):
    """16x16 in the instrument colours (BG palette 7: 0 light, 1 the cycling colour, 2 its dark shade): a block with a
    light edge (the keysanity layout stacks slots), the number in the middle in light with a dark shadow."""
    on = lambda y, x: 4 <= y < 12 and 4 <= x < 12 and glyph[y - 4][x - 4]
    px = [[0 if y in (0, 15) or x in (0, 15) else 1 for x in range(16)] for y in range(16)]
    for y in range(1, 15):
        for x in range(1, 15):
            if on(y, x):
                px[y][x] = 0
            elif on(y - 1, x - 1) or on(y - 1, x) or on(y, x - 1):
                px[y][x] = 2
    return px


def addPauseScreen(rom):
    # The golden leaf
    if _leafFree(rom):
        data = _tile([[".123".index(ch) for ch in row] for row in LEAF])
        for bank in (0x0C, 0x2C):
            rom.banks[bank][_TILE_OFFSET:_TILE_OFFSET + 16] = data
    # the count (after patches/goldenLeaf.py): LeafCount (rst 8 $3A) instead
    rom.patch(0x20, 0x1AD1, ASM("ld a, [wGoldenLeaves]\nand a\njr z, $07\ncp $06\njr nc, $03"),
              ASM("ld a, $3A\nrst 8\njp $5ADE"), fill_nop=True)

    # The instruments: the sheets (after the graphics packs, patches/aesthetics.py gfxMod: also the bank it reads)
    pause = rom.banks[banks.PAUSE_SCREEN]
    assert not any(pause[INSTRUMENT_SHEET - 0x4000:NUMBER_SHEET + SHEET_SIZE - 0x4000]), "pause screen sheets: space taken"
    gfx_bank = rom.banks[0x00][0x0C3B]  # ld a, BANK(SirenInstrumentsTiles): $0C, or $2C with a graphics pack
    assert gfx_bank in (0x0C, 0x2C)
    pause[INSTRUMENT_SHEET - 0x4000:INSTRUMENT_SHEET - 0x4000 + SHEET_SIZE] = rom.banks[gfx_bank][0x0D00:0x0D00 + SHEET_SIZE]
    digits = rom.banks[0x2C][0x0B00:0x0BA0]  # the digit tiles $B0-$B9 (what the slots showed)
    numbers = bytearray(SHEET_SIZE)
    for n in range(8):
        t = digits[(n + 1) * 16:(n + 2) * 16]
        glyph = [[(t[r * 2] | t[r * 2 + 1]) >> (7 - x) & 1 for x in range(8)] for r in range(8)]
        px = _numberBlock(glyph)
        for ty in range(2):
            for tx in range(2):
                tile = 0xD0 + ty * 0x10 + n * 2 + tx
                numbers[(tile - 0xD0) * 16:(tile - 0xD0) * 16 + 16] = _tile([row[tx * 8:tx * 8 + 8] for row in px[ty * 8:ty * 8 + 8]])
    pause[NUMBER_SHEET - 0x4000:NUMBER_SHEET - 0x4000 + SHEET_SIZE] = numbers
    # CopySirenInstrumentTiles (from the vblank): InstrumentTiles ($4003 in our bank) instead
    rom.patch(0x00, 0x0C3A, ASM("""
        ld   a, $%02X
        ld   [$2100], a
        ld   bc, $40
        call $2914
        ld   a, $01
        ld   [$2100], a
        ret
    """ % gfx_bank), ASM("""
        ld   a, $%02X
        ld   [$2100], a
        call $4003
        ld   a, $01
        ld   [$2100], a
        ret
    """ % banks.PAUSE_SCREEN), fill_nop=True)
    # LoadInstrumentsBG (01:6C09): every slot shows its picture (a missing instrument's is its number block)
    rom.patch(0x01, 0x2C09, "C22A6C", "C32A6C")
