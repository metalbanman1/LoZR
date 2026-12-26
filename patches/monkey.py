"""The beach monkey who throws coconuts (entity $E0, 15:767B, room $E4) is gone for good once the boots knocked him out of his
tree. In the game he is loaded like any other monster each time Link comes by: nothing notes that he ran away.

His room's status tells (bit 1, which no overworld room uses)."""
import binascii
from assembler import ASM
from patches import banks

MONKEY_BANK = banks.MONKEY


def onlyOnce(rom):
    import patches.freecamera
    patches.freecamera.expandRom(rom)
    code = binascii.unhexlify(ASM("""
    ; bc: the monkey. Rst 8 $4A, extra.asm
        ld   hl, $FFF6              ; hMapRoom
        ld   l, [hl]
        ld   h, $D8                 ; wOverworldRoomStatus
        ld   e, l
        ld   d, h
        ld   hl, $C290              ; wEntitiesStateTable
        add  hl, bc
        ld   a, [hl]
        and  a
        jr   nz, knocked
        ; he is loaded
        ld   a, [de]
        and  $02
        jr   nz, gone
        inc  [hl]                   ; (as 15:76FA)
        ld   hl, $C200              ; wEntitiesPosXTable
        add  hl, bc
        ld   a, [hl]
        add  a, 8
        ld   [hl], a
        ld   hl, $C2E0              ; wEntitiesTransitionCountdownTable
        add  hl, bc
        ld   [hl], $80
        ret
    gone:
        ld   hl, $C280              ; wEntitiesStatusTable
        add  hl, bc
        ld   [hl], b
        ret
    knocked:                        ; out of his tree (as 15:76D7)
        ld   [hl], $02
        ld   a, [de]
        or   $02
        ld   [de], a
        ldh  a, [$FFF8]             ; hRoomStatus
        or   $02
        ldh  [$FFF8], a
        ret
    """, 0x4000))
    bank = rom.banks[MONKEY_BANK]
    assert not any(bank), "MONKEY_BANK in use"
    bank[0:len(code)] = code
    rom.patch(0x15, 0x36D7, "CD123B3602", ASM("ld a, $4A\nrst 8"), fill_nop=True)
    rom.patch(0x15, 0x36FA, "2100C2097EC60877CD050C3680C3123B", ASM("ld a, $4A\nrst 8\nret"), fill_nop=True)
