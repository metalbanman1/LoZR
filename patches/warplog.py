import binascii
from assembler import ASM
from patches import banks

# The warp log (shuffled entrances): every warp taken (00:18DF, where the game reads the warp it takes) adds a line in
# SRAM for the tracker (trackerData.py, www/js/tracker.js): the room left (indoors, map, room) and the warp (kind,
# map, room, x, y). WARP_COUNT counts the warps (it wraps), the last 16 are kept from WARP_ENTRIES, 16 bytes each.
# The work is in its own bank (patches/banks.py WARP_LOG), from bank $3E (WarpLog, rst 8 $31: a far call).
WARP_COUNT, WARP_SIGN, WARP_ENTRIES = 0xBA00, 0xBA01, 0xBA10


WARP_LOG_CODE = """
WarpLog:
        ; 00:18DF (patches/warplog.py), a warp being taken: the warp as 00:18AA-18DE found it, a line about it in the
        ; warp log in SRAM (for the tracker), then wIsIndoor from it, as 00:18E1 did. Out: hl = the warp (wWarpStructs)
        push bc
        push de
        ld   hl, $D401          ; wWarpStructs: indoors, the first
        ld   a, [$DBA5]         ; wIsIndoor (still the room left)
        and  a
        jr   nz, .found
        ldh  a, [$FF98]         ; hLinkPositionX
        swap a
        and  $0F
        ld   e, a
        ldh  a, [$FF99]         ; hLinkPositionY
        sub  $08
        and  $F0
        or   e
        ld   e, a               ; e: the tile under Link
        ld   hl, $D416          ; wWarpPositions
        ld   c, $00
.loop:
        ld   a, e
        cp   [hl]
        jr   z, .break
        inc  hl
        inc  c
        ld   a, c
        cp   $03                ; (3 at most, patches/core.py)
        jr   nz, .loop
.break:
        ld   a, c
        add  a, a
        add  a, a
        add  a, c
        ld   e, a
        ld   d, $00
        ld   hl, $D401
        add  hl, de
.found:
        push hl
        call $27D0              ; EnableSRAM
        ld   a, [$BA01]         ; WARP_SIGN: the log set up
        cp   $A9
        jr   z, .ready
        xor  a
        ld   [$BA00], a         ; WARP_COUNT: warps logged (the last 16 kept, 16 bytes each from $BA10)
        ld   a, $A9
        ld   [$BA01], a
.ready:
        ld   a, [$BA00]
        and  $0F
        swap a
        ld   e, a
        ld   d, $00
        ld   hl, $BA10
        add  hl, de
        ld   a, [$DBA5]         ; from: indoors, map, room
        ld   [hl+], a
        ldh  a, [$FFF7]         ; hMapId
        ld   [hl+], a
        ldh  a, [$FFF6]         ; hMapRoom
        ld   [hl+], a
        pop  de                 ; to: the warp's kind, map, room, x and y
        push de
        ld   b, $05
.copy:
        ld   a, [de]
        ld   [hl+], a
        inc  de
        dec  b
        jr   nz, .copy
        ld   hl, $BA00
        inc  [hl]
        pop  hl
        ld   a, [hl]
        ld   [$DBA5], a         ; wIsIndoor
        pop  de
        pop  bc
        ret
"""


def addWarpLog(rom):
    import patches.freecamera, patches.controls
    patches.freecamera.expandRom(rom)
    patches.controls.addFarCall37(rom)
    bank = rom.banks[banks.WARP_LOG]
    assert not any(bank), "WARP_LOG bank in use"
    code = binascii.unhexlify(ASM(WARP_LOG_CODE, 0x4000))
    bank[0:len(code)] = code
    rom.patch(0x00, 0x18DF, ASM("push hl\nld a, [hl+]\nld [$DBA5], a"), ASM("ld a, $31\nrst 8\npush hl\nld a, [hl+]"))
