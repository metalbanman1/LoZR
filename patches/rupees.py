# The rupees' colors, by value (chest items, dropped rupees), and the rupoor's: black. The LoZR core draws each in a
# color set of its own (command 14: the sprite's tile and attributes pick it, RupeeColors in bank3e.asm/rupees.asm);
# elsewhere they take the game's own sprite palettes, as near as those come.
import assembler
from assembler import ASM
from patches import bank3e
from patches.pickups import NUMBER_TILE

# Sprite tiles in VRAM bank 1 (patches/bank3f.py loads $3F:6800 there at boot), free in every build. The game's rupee
# ($2C:0A60) has its left half in color 1, its right half in 2 and the outline in 3
RUPEE_TILE = 0x46   # 1 outline, 2 left, 3 right (palettes 0-3; 4: a gold outline)
BLACK_TILE = 0x48   # 3 left, 2 outline, 1 right (palette 4: black with a red outline)
GAME_TILE = 0x4C    # as the game's (palettes 4: gold, 7: purple)
PALE_TILE = 0x30    # 1 outline, 2 right, 3 left (patches/bank3f.py)

BLACK = (0, 0, 0)
# tile, attributes (as patches/bank3e.asm/chest.asm and patches/wallets.asm have them): left, right, outline
COLORS = {
    (RUPEE_TILE, 0x18): ((7, 27, 8), (1, 16, 4), BLACK),        # 1: green
    (RUPEE_TILE, 0x1B): ((10, 18, 31), (2, 7, 24), BLACK),      # 5: blue
    (RUPEE_TILE, 0x1A): ((31, 7, 8), (18, 0, 3), BLACK),        # 20: red
    (GAME_TILE, 0x1F): ((23, 10, 31), (12, 2, 20), BLACK),      # 50: purple
    (PALE_TILE, 0x1B): ((29, 30, 31), (16, 18, 22), BLACK),     # 100: silver
    (GAME_TILE, 0x1C): ((31, 31, 8), (27, 22, 1), BLACK),       # 200: yellow
    (RUPEE_TILE, 0x19): ((31, 15, 2), (22, 7, 0), BLACK),       # 500: orange
    (RUPEE_TILE, 0x1C): ((30, 23, 8), (18, 11, 1), (31, 30, 20)),  # max: gold
    (BLACK_TILE, 0x1C): ((3, 3, 4), (9, 9, 11), (24, 0, 3)),    # a rupoor
}
# the color numbers of a tile's left half, right half and outline
PARTS = {RUPEE_TILE: (2, 3, 1), BLACK_TILE: (3, 1, 2), GAME_TILE: (1, 2, 3), PALE_TILE: (3, 2, 1)}
# "+20" over Link's head (patches/pickups.py): brighter than his green
for _part in (NUMBER_TILE, NUMBER_TILE + 2):
    COLORS[(_part, 0x18)] = ((14, 31, 10), BLACK, BLACK)
    PARTS[_part] = (2, 3, 1)


def setConstants():
    assembler.const("RUPEE_COLORS", len(COLORS))


def _tile(rom, index, data):
    at = 0x2800 + index * 0x10
    assert not any(rom.banks[0x3F][at:at + len(data)]), "sprite tile %02X in use" % index
    rom.banks[0x3F][at:at + len(data)] = data


def remap(data, mapping):
    """2bpp tile data with its color numbers replaced"""
    out = bytearray(len(data))
    for row in range(len(data) // 2):
        lo, hi = data[row * 2], data[row * 2 + 1]
        for x in range(8):
            bit = 7 - x
            c = ((lo >> bit) & 1) | (((hi >> bit) & 1) << 1)
            c = mapping.get(c, c)
            out[row * 2] |= (c & 1) << bit
            out[row * 2 + 1] |= (c >> 1) << bit
    return bytes(out)


def instantCount(rom):
    """The rupee count changes at once (bank $3E RupeesNow, chest.asm), not one by one. In place of UpdateRupeesCount's
    counting, 02:6212 to LoadRupeesDigits (62CE)."""
    rom.patch(0x02, 0x2212, 0x22CE, ASM("""
        ld   a, [$DBAF]         ; bank 2 is there without its number in wCurrentBank at times, the one rst 8 comes back to
        push af
        ld   a, $02
        ld   [$DBAF], a
        ld   a, $42
        rst  8
        pop  af
        ld   [$DBAF], a
        dec  l
        ret  nz
        jp   $62CE
    """, 0x6212), fill_nop=True)


def addRupeeColors(rom):
    rupee = bytes(rom.banks[0x2C][0x0A60:0x0A80])
    for tile in (RUPEE_TILE, BLACK_TILE, GAME_TILE):
        left, right, outline = PARTS[tile]
        _tile(rom, tile, remap(rupee, {1: left, 2: right, 3: outline}))

    table = b""
    for (tile, attr), parts in COLORS.items():
        colors = {number: r | g << 5 | b << 10 for number, (r, g, b) in zip(PARTS[tile], parts)}
        table += bytes([tile, attr]) + b"".join(colors[n].to_bytes(2, "little") for n in (1, 2, 3))
    at = bank3e.RUPEE_COLOR_TABLE - 0x4000
    assert not any(rom.banks[0x3E][at:at + len(table)])
    rom.banks[0x3E][at:at + len(table)] = table

    # The dropped rupee without the wallets, worth 1 (03:609C; with them: patches/wallets.asm)
    rom.patch(0x03, 0x209C, "A615", "%02X18" % RUPEE_TILE)
