"""Wallets (LoZR): the rupee count is kept in the wallet (none 0, small 99, large 999, tycoon 9999; wWallet = $DB59,
a saved byte the game leaves unused), counts from 1000 show as 4 narrow digits, there are 1, 5 and max rupees, every
rupee value has its own color, and dropped rupees are worth 1, 5 or 20.
The code is in bank $3E (patches/bank3e.asm/wallet.asm); this file hooks it into banks 2 and 3 and adds the sprites."""
import os
from assembler import ASM
import assembler
from utils import createTileData

STUB_ADDR = 0x7CA1          # bank 2: free from $7CA1 to $7CFF (quick lift at $7D00, patches/controls.py)
CODE_BANK, CODE_ADDR, CODE_END = 0x38, 0x7900, 0x8000   # patches/wallets.asm (bank $38 is free from $7898)

# Sprite tiles in VRAM bank 1 (patches/bank3f.py loads $3F:6800 there at boot), free in every build
WALLET_TILE = 0x44          # colors 1 outline, 2 leather, 3 light: palettes 1-3
RUPEE_RED_TILE = 0x46       # the rupee of $A6: 1 outline, 2 body, 3 shine (palettes 1-3: red, orange)
RUPEE_BLACK_TILE = 0x48     # 3 body, 2 outline, 1 shine (palette 4: black with red and gold)
WALLET_GOLD_TILE = 0x4A     # the wallet for palette 4: 3 outline, 1 leather, 2 light

WALLET = """
........
........
..1..1..
..1111..
...11...
..1221..
.122221.
12233221
12333321
12233221
12222221
12222221
.122221.
..1111..
........
........
"""


def setConstants(settings):
    assembler.const("WALLETS", 1 if settings.wallets else 0)
    assembler.const("START_WALLET", 1 if settings.wallets == 'on' else 0)
    # Casual logic counts no farming: the small and large wallets come full (logic/requirements.py BUY)
    assembler.const("WALLET_FILL", 1 if settings.wallets and settings.logic == 'casual' else 0)
    assembler.const("WALLET_CODE", CODE_ADDR)


def _tile(rom, index, data):
    rom.banks[0x3F][0x2800 + index * 0x10:0x2800 + index * 0x10 + len(data)] = data


def _remap(data, mapping):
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


def addWallets(rom):
    asm = assembler.Assembler()
    asm.processFile(os.path.dirname(__file__), "wallets.asm", base_address=CODE_ADDR, bank=CODE_BANK)
    asm.link()
    for section in asm.getSections():
        assert section.bank == CODE_BANK and section.base_address == CODE_ADDR
        assert CODE_ADDR + len(section.data) <= CODE_END, hex(len(section.data))
        start = CODE_ADDR - 0x4000
        assert rom.banks[CODE_BANK][start:start + len(section.data)] == bytes(len(section.data)), "bank $38 is not free"
        rom.banks[CODE_BANK][start:start + len(section.data)] = section.data

    # Sprites: the rupee of the game ($2C:0A60, tile $A6: 1 body, 2 shade, 3 outline) in other colors, and the wallet
    rupee = bytes(rom.banks[0x2C][0x0A60:0x0A80])
    _tile(rom, RUPEE_RED_TILE, _remap(rupee, {3: 1, 1: 2, 2: 3}))
    _tile(rom, RUPEE_BLACK_TILE, _remap(rupee, {1: 3, 3: 2, 2: 1}))
    wallet = createTileData(WALLET.strip("\n").replace(".", " "), " 123")
    _tile(rom, WALLET_TILE, wallet)
    _tile(rom, WALLET_GOLD_TILE, _remap(wallet, {1: 3, 2: 1, 3: 2}))

    # Bank 2: a call into bank $3E that comes back to bank 2 (the rst 8 trampoline returns to wCurrentBank, which is
    # not always 2 here: LoadHeartsAndRupeesCount maps bank 2 without it)
    labels = {}
    stubs = ASM("""
    FarStub:            ; a = the bank $3E jump table entry; keeps de (bc is kept by wallet.asm WalletFar)
        push de
        ld   l, a
        ld   a, [$DBAF]
        push af
        ld   a, $02
        ld   [$DBAF], a
        ld   a, l
        rst  8
        pop  af
        ld   [$DBAF], a
        pop  de
        ret
    TickStub:           ; at the start of UpdateRupeesCount, every frame: the HUD digit uploads
        ld   a, [$DEF5]
        and  $07
        jr   z, tickDone
        ld   a, $21
        call FarStub
    tickDone:
        ld   hl, $D600
        ret
    """, STUB_ADDR, labels)
    rom.patch(0x02, STUB_ADDR - 0x4000, "00" * (len(stubs) // 2), stubs)
    assert STUB_ADDR + len(stubs) // 2 <= 0x7CEC  # the witch's hut song from there (patches/music.py)
    far_stub = labels["FarStub"]
    tick_stub = labels["TickStub"]

    # UpdateRupeesCount (02:6209)
    rom.patch(0x02, 0x2209, ASM("ld hl, $D600"), ASM("call $%04X" % tick_stub))
    # The count went up (02:625C, the carry of the BCD add is still set when it passed 9999): keep it in the wallet
    rom.patch(0x02, 0x225C, "FE10" "3811" "3E09" "EA5DDB" "3E99" "EA5EDB" "AF" "EA8FDB" "EA90DB", ASM("""
        jr   nc, fits
        ld   a, $99
        ld   [$DB5D], a
        ld   [$DB5E], a
    fits:
        ld   a, $20
        call $%04X
    """ % far_stub, 0x625C), fill_nop=True)
    # LoadRupeesDigits (02:62CE)
    rom.patch(0x02, 0x22CE, "FA00D65F16", ASM("ld a, $1F\njp $%04X" % far_stub, 0x62CE))

    # Dropped rupees (bank 3): drawn by value (03:60A4), worth 1, 5 or 20 (PickDroppableRupee, 03:64BF)
    rom.patch(0x03, 0x20A4, "119C60" "CD773C", ASM("ld a, $22\nrst 8"), fill_nop=True)
    rom.patch(0x03, 0x24BF, "3E01" "2190DB" "18F6", ASM("ld a, $23\nrst 8\nret"), fill_nop=True)
