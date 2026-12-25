# What Link picks up from the ground shows over his head for a moment (bank3e.asm/chest.asm MysteryReveal), and what counts
# with its number: "+20" in green, "-30" in red (DrawCounted). For the checks that come without a text (chest.asm SmallItem).
# PICKUP_BANK: NumberOf, which has the number's sprite tiles ready, and the numbers' pictures.
import binascii
import assembler
from assembler import ASM
from patches import banks
from locations.constants import CHEST_ITEMS, MINUS_FIRST
from locations.items import *

PICKUP_BANK = banks.PICKUPS
NUMBERS = 0x4200    # 16x16 each, 4 sprite tiles
NUMBER_TILE = 0x4E  # the sprite tiles they show in (4E-51 in VRAM bank 1: free in every build, patches/bank3f.py)
NUMBER_IN = 0xCE70  # which one is in them, + 1 (0: none. The game uses none of $C5E0-$CE7F, and wipes it as it loads a room)
                    # ($CE71: the number of the last pop-up, chest.asm MysteryReveal)
LOST = (1, 3, 5, 10, 20, 30, 40, 50, 60, 2)
GAINED = (1, 5, 10, 20, 50, 100)
COUNTS = {
    RUPEES_1: 1, RUPEES_5: 5, RUPEES_20: 20, RUPEES_50: 50, RUPEES_100: 100, ARROWS_10: 10, SINGLE_ARROW: 1, BOMB: 10,
    MAGIC_POWDER: 10, RUPOOR_1: -1, RUPOOR_5: -5, RUPOOR_20: -20, TRAP_RUPEES: -50}

DIGITS = {
    "-": ("   ", "   ", "   ", "111", "   ", "   ", "   "), "+": ("   ", "   ", " 1 ", "111", " 1 ", "   ", "   "),
    "0": (" 11 ", "1  1", "1  1", "1  1", "1  1", "1  1", " 11 "), "1": ("  1 ", " 11 ", "  1 ", "  1 ", "  1 ", "  1 ", " 111"),
    "2": (" 11 ", "1  1", "   1", "  1 ", " 1  ", "1   ", "1111"), "3": ("111 ", "   1", "   1", " 11 ", "   1", "   1", "111 "),
    "4": ("1  1", "1  1", "1  1", "1111", "   1", "   1", "   1"), "5": ("1111", "1   ", "111 ", "   1", "   1", "1  1", " 11 "),
    "6": (" 11 ", "1   ", "1   ", "111 ", "1  1", "1  1", " 11 ")}
NARROW = {"0": (" 1 ", "1 1", "1 1", "1 1", "1 1", "1 1", " 1 "), "1": (" 1", "11", " 1", " 1", " 1", " 1", " 1")}  # (three digits)


def setConstants():
    assembler.const("MINUS_FIRST", MINUS_FIRST)
    assembler.const("NUMBER_TILE", NUMBER_TILE)
    assembler.const("PICKUP_BANK", PICKUP_BANK)


def numberTiles(value):
    """ "-30", "+100": in color 2 with a black outline (sprite palettes 0-3), 16x16, as the tiles of its two sprites"""
    from patches.enemydrops import _tileData
    font = dict(DIGITS, **NARROW) if abs(value) >= 100 else DIGITS
    grid = [[" "] * 16 for _ in range(16)]
    x = 1
    for ch in "%+d" % value:
        for y, row in enumerate(font[ch]):
            for dx, c in enumerate(row):
                if c != " ":
                    grid[5 + y][x + dx] = "2"
        x += len(font[ch][0]) + 1
    for y in range(16):
        for x in range(16):
            if grid[y][x] == " " and any(0 <= y + dy < 16 and 0 <= x + dx < 16 and grid[y + dy][x + dx] == "2"
                                         for dy in (-1, 0, 1) for dx in (-1, 0, 1)):
                grid[y][x] = "1"
    return b"".join(bytes(_tileData(["".join(row[left:left + 8]) for row in grid], " 123")) for left in (0, 8))


CODE = """
NumberOf:
    ; l: how the item in hActiveEntitySpriteVariant counts: 0 not, 1 it takes ("-30"), 2 it gives ("+20"): then its number is in
    ; the sprite tiles NUMBER_TILE to + 3. Keeps bc
    push bc
    ldh  a, [$FFF1]
    cp   MINUS_FIRST
    jr   nc, .minus
    ld   b, a
    ld   hl, .items
.find:
    ld   a, [hl+]
    and  a
    jr   z, .none
    cp   b
    ld   a, [hl+]
    jr   nz, .find
    jr   .image
.none:
    ld   l, $00
    pop  bc
    ret
.minus:
    ; 9 of bombs, 9 of arrows, 9 of powder: 1, 3, 5, 10 to 60; then 1, 2, 3 hearts
    sub  MINUS_FIRST
    ld   b, 3
.kind:
    cp   9
    jr   c, .image
    sub  9
    dec  b
    jr   nz, .kind
    and  a
    jr   z, .image
    dec  a
    ld   a, 9
    jr   z, .image
    ld   a, 1
.image:
    ld   c, a
    inc  a
    ld   hl, NUMBER_IN_
    cp   [hl]
    jr   z, .ready
    ld   [hl], a
    dec  a
    ld   l, $00                 ; (64 bytes each)
    srl  a
    rr   l
    srl  a
    rr   l
    add  a, HIGH(NUMBERS_)
    ld   h, a
    ld   de, $8000 + NUMBER_TILE * 16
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
.ready:
    ld   l, $01
    ld   a, c
    cp   PLUS_
    jr   c, .done
    inc  l
.done:
    pop  bc
    ret
.items:
ITEMS_    db   $00
"""


def addPickups(rom):
    bank = rom.banks[PICKUP_BANK]
    assert not any(bank), "PICKUP_BANK in use"
    items = "".join("    db   $%02X, %d\n" % (CHEST_ITEMS[item], LOST.index(-count) if count < 0 else len(LOST) + GAINED.index(count))
                    for item, count in COUNTS.items())
    source = CODE
    for name, value in (("NUMBER_IN_", "$%04X" % NUMBER_IN), ("NUMBERS_", "$%04X" % NUMBERS), ("PLUS_", "%d" % len(LOST)), ("ITEMS_", items)):
        source = source.replace(name, value)
    code = binascii.unhexlify(ASM(source, 0x4000))
    assert len(code) <= NUMBERS - 0x4000, hex(len(code))
    bank[0:len(code)] = code
    numbers = b"".join(numberTiles(value) for value in [-count for count in LOST] + list(GAINED))
    bank[NUMBERS - 0x4000:NUMBERS - 0x4000 + len(numbers)] = numbers
