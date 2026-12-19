from assembler import ASM

# The warp log (shuffled entrances): every warp taken (00:18DF, where the game reads the warp it takes) adds a line in
# SRAM for the tracker (trackerData.py, www/js/tracker.js): the room left (indoors, map, room) and the warp (kind,
# map, room, x, y). WARP_COUNT counts the warps (it wraps), the last 16 are kept from WARP_ENTRIES, 16 bytes each.
# The work is in bank $3E (patches/bank3e.asm/main.asm WarpLog, rst 8 $31).
WARP_COUNT, WARP_SIGN, WARP_ENTRIES = 0xBA00, 0xBA01, 0xBA10


def addWarpLog(rom):
    rom.patch(0x00, 0x18DF, ASM("push hl\nld a, [hl+]\nld [$DBA5], a"), ASM("ld a, $31\nrst 8\npush hl\nld a, [hl+]"))
