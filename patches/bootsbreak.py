# Boots break walls (setting bootsbreak): a dash with the Pegasus Boots into a bombable wall (also the hidden ones), a
# cracked block or a rubble cave door breaks it as a bomb does. Only with the real boots: pseudo boots run without them.
# Link's collision with a solid object, head-on (ApplyCollisionWithSolid, 02:729F) calls BOOTS_STUB in bank 2, which
# farcalls BootsBreak in BOOTS_BANK while Link runs.
import binascii
from assembler import ASM
from patches import banks
import patches.freecamera

BOOTS_BANK = banks.BOOTS
BOOTS_STUB = 0x7E89  # bank 2: free between the keyhole stub ($7E80-$7E88) and its room checks (down from $7EFB: $7EBF)
HOOK = 0x729F  # ApplyCollisionWithSolid, after the head-on check: ld a, [wIsIndoor] / and a / ldh a, [hObjectUnderEntity]


def addBootsBreak(rom):
    patches.freecamera.expandRom(rom)
    bank3 = rom.banks[0x03]
    def table(addr, size):  # the bomb's tables (entities/03_bomb.asm)
        return ", ".join("$%02X" % b for b in bank3[addr - 0x4000:addr - 0x4000 + size])
    code = ASM("""
    ; Farcall from BOOTS_STUB: Link runs into a solid object head-on (hObjectUnderEntity; hMultiPurpose4/5: its
    ; position). Carry: it broke.
    BootsBreak:
        ld   hl, $DB00          ; the real boots, anywhere in the inventory
        ld   c, $0C
    findBoots:
        ldi  a, [hl]
        cp   $08                ; INVENTORY_PEGASUS_BOOTS
        jr   z, haveBoots
        dec  c
        jr   nz, findBoots
        and  a
        ret
    haveBoots:
        ld   a, [$DBAF]         ; wCurrentBank: this bank meanwhile (the trampolines switch back to it)
        push af
        ld   a, $%(bank)02X
        ld   [$DBAF], a
        call Break
        pop  bc                 ; (keeps the carry)
        ld   a, b
        ld   [$DBAF], a
        ret

    Break:
        ldh  a, [$FFDB]         ; hMultiPurpose4: the object's x
        and  $F0
        ldh  [$FFCE], a         ; hIntersectedObjectLeft
        ldh  a, [$FFDC]         ; hMultiPurpose5: its y
        and  $F0
        ldh  [$FFCD], a         ; hIntersectedObjectTop
        ldh  a, [$FFAF]         ; hObjectUnderEntity
        ld   e, a
        ld   a, [$DBA5]         ; wIsIndoor
        and  a
        jr   nz, indoor
        ld   a, e
        cp   $BA                ; OBJECT_BOMBABLE_CAVE_DOOR
        jp   nz, notBroken
        ; a cave door: open (as a bomb, 03:6844)
        call ObjectAddress
        ld   a, $E1             ; OBJECT_ROCKY_CAVE_DOOR
        ld   [hl], a
        ld   [$DDD8], a
        ld   a, $%(bank_flag)02X
        call $0B2F              ; BackupObjectInRAM2
        ld   hl, $D800          ; wOverworldRoomStatus
        ldh  a, [$FFF6]
        ld   e, a
        ld   d, $00
        add  hl, de
        ld   a, [hl]
        or   $04                ; OW_ROOM_STATUS_OPENED
        ld   [hl], a
        ldh  [$FFF8], a         ; hRoomStatus
        ld   de, DoorTilesGBC
        ldh  a, [$FFFE]         ; hIsGBC
        and  a
        jr   nz, draw
        ld   de, DoorTilesDMG
        jr   draw

    indoor:
        ld   a, e
        cp   $A9                ; OBJECT_BOMBABLE_BLOCK
        jp   z, block
        ld   d, $01
        call $2A26              ; GetObjectPhysicsFlags_trampoline
        sub  $99                ; a bombable wall: $99-$9C (top, bottom, left, right)
        jp   c, notBroken
        cp   $04
        jp   nc, notBroken
        ; a bombable wall: the passage, in this room and the next (as a bomb, 03:6878)
        ld   c, a
        ld   b, $00
        call RoomStatusAddress
        push hl
        ld   hl, WallStatus
        add  hl, bc
        ld   a, [hl]
        pop  hl
        or   [hl]
        ld   [hl], a
        ldh  [$FFF8], a         ; hRoomStatus
        ld   hl, WallStep
        add  hl, bc
        ld   a, [$DBAE]         ; wIndoorRoom
        add  a, [hl]
        ld   e, a
        ld   d, $00
        call $2BC1              ; GetRoomStatusAddressForMapPosition_trampoline (keeps bc)
        push hl
        ld   hl, WallNextStatus
        add  hl, bc
        ld   a, [hl]
        pop  hl
        or   [hl]
        ld   [hl], a
        call ObjectAddress
        push hl
        ld   hl, WallObjects
        add  hl, bc
        ld   a, [hl]
        pop  hl
        ld   [hl], a
        ld   [$DDD8], a
        ld   a, c
        and  $02
        add  a, a
        add  a, a
        ld   e, a
        ld   d, $00
        ld   hl, WallTiles
        add  hl, de
        ld   d, h
        ld   e, l

    ; the object's 4 tiles (de), as 03:51F5
    draw:
        push de
        call $2887              ; its BG address: hIntersectedObjectBGAddressHigh/Low
        ld   a, [$D600]         ; wDrawCommandsSize
        ld   e, a
        ld   d, $00
        ld   hl, $D601          ; wDrawCommand
        add  hl, de
        add  a, $0A
        ld   [$D600], a
        pop  de
        ldh  a, [$FFCF]
        ldi  [hl], a
        ldh  a, [$FFD0]
        ldi  [hl], a
        ld   a, $81
        ldi  [hl], a
        ld   a, [de]
        inc  de
        ldi  [hl], a
        ld   a, [de]
        inc  de
        ldi  [hl], a
        ldh  a, [$FFCF]
        ldi  [hl], a
        ldh  a, [$FFD0]
        inc  a
        ldi  [hl], a
        ld   a, $81
        ldi  [hl], a
        ld   a, [de]
        inc  de
        ldi  [hl], a
        ld   a, [de]
        ldi  [hl], a
        xor  a
        ld   [hl], a
        ldh  a, [$FFFE]         ; hIsGBC: its attributes too
        and  a
        jr   z, drawn
        ld   a, $%(bank)02X
        call $091D
    drawn:
        ld   a, $02             ; JINGLE_PUZZLE_SOLVED
        ldh  [$FFF2], a
        call Smash
        scf
        ret

    ; a cracked block: gone (as a bomb, 03:693C)
    block:
        call RoomStatusAddress
        ld   a, [hl]
        or   $40                ; ROOM_STATUS_EVENT_3
        ld   [hl], a
        ldh  [$FFF8], a
        call ObjectIndex
        ld   e, a
        ld   d, $00
        call $2178              ; RevealObjectUnderObject_trampoline
        call Smash
        scf
        ret

    notBroken:
        and  a
        ret

    ; the object's pieces fly off, as a dashed rock's (02:736A)
    Smash:
        ld   hl, $DA33          ; it broke: bit 6 of the bingo goals' event flags (patches/bingo.py EVENT_FLAGS)
        set  6, [hl]
        ld   hl, $DAD4          ; and one more (WALL_COUNT), up to 255
        inc  [hl]
        jr   nz, wallCounted
        dec  [hl]
    wallCounted:
        ld   a, $05             ; ENTITY_LIFTABLE_ROCK
        call $3B86              ; SpawnNewEntity_trampoline: de
        ret  c
        ld   hl, $C200          ; wEntitiesPosXTable
        add  hl, de
        ldh  a, [$FFCE]
        add  a, $08
        ld   [hl], a
        ld   hl, $C210          ; wEntitiesPosYTable
        add  hl, de
        ldh  a, [$FFCD]
        add  a, $10
        ld   [hl], a
        ld   hl, $C3B0          ; wEntitiesSpriteVariantTable
        add  hl, de
        ld   [hl], d
        ld   a, $09             ; NOISE_SFX_POT_SMASHED
        ldh  [$FFF4], a
        ld   hl, $C2F0          ; wEntitiesPrivateCountdown1Table
        add  hl, de
        ld   [hl], $0F
        ld   hl, $C340          ; wEntitiesPhysicsFlagsTable
        add  hl, de
        ld   [hl], $C4
        ret

    ObjectIndex:                ; a = the object's index in wRoomObjects
        ldh  a, [$FFCE]
        swap a
        ld   e, a
        ldh  a, [$FFCD]
        or   e
        ret

    ObjectAddress:              ; hl = the object in wRoomObjects
        call ObjectIndex
        ld   e, a
        ld   d, $00
        ld   hl, $D711
        add  hl, de
        ret

    RoomStatusAddress:          ; hl = this room's status (indoors)
        ld   hl, $D900          ; wIndoorARoomStatus
        ldh  a, [$FFF6]
        ld   e, a
        ld   d, $00
        ldh  a, [$FFF7]         ; hMapId
        cp   $FF
        jr   nz, notColorDungeon
        ld   hl, $DDE0          ; wColorDungeonRoomStatus
        jr   addStatus
    notColorDungeon:
        cp   $1A
        jr   nc, addStatus
        cp   $06
        jr   c, addStatus
        inc  d
    addStatus:
        add  hl, de
        ret

    WallObjects:
        db   %(wall_objects)s
    WallTiles:
        db   %(wall_tiles)s
    DoorTilesDMG:
        db   %(door_dmg)s
    DoorTilesGBC:
        db   %(door_gbc)s
    WallStatus:
        db   %(wall_status)s
    WallNextStatus:
        db   %(wall_next)s
    WallStep:
        db   %(wall_step)s
    """ % {"bank": BOOTS_BANK, "bank_flag": 0x80 | BOOTS_BANK,
           "wall_objects": table(0x6739, 4), "wall_tiles": table(0x673D, 16), "door_dmg": table(0x674D, 4),
           "door_gbc": table(0x6751, 4), "wall_status": table(0x6755, 4), "wall_next": table(0x6759, 4),
           "wall_step": table(0x675D, 4)}, 0x4000)
    code = binascii.unhexlify(code)
    bank = rom.banks[BOOTS_BANK]
    assert not any(bank), "BOOTS_BANK in use"
    bank[0:len(code)] = code

    stub = ASM("""
        ld   a, [$C14A]         ; wIsRunningWithPegasusBoots
        and  a
        jr   z, original
        push bc
        push de
        ld   a, $%(bank)02X
        ld   [$DE01], a         ; wFarcallBank
        ld   a, $40
        ld   [$DE02], a
        xor  a
        ld   [$DE03], a
        ld   a, $02
        ld   [$DE04], a         ; wFarcallReturnBank
        call $0BD7              ; Farcall: BootsBreak
        pop  de
        pop  bc
        jr   nc, original
        pop  af                 ; it broke: the dash's own collision (.checkPegasusBoots), no message
        jp   $72FA
    original:
        ld   a, [$DBA5]         ; wIsIndoor
        and  a
        ldh  a, [$FFAF]         ; hObjectUnderEntity
        ret
    """ % {"bank": BOOTS_BANK}, BOOTS_STUB)
    assert BOOTS_STUB + len(stub) // 2 <= 0x7EBF, len(stub) // 2
    rom.patch(0x02, BOOTS_STUB - 0x4000, "00" * (len(stub) // 2), stub)
    rom.patch(0x02, HOOK - 0x4000, ASM("ld a, [$DBA5]\nand a\nldh a, [$FFAF]"), ASM("call $%04X" % BOOTS_STUB), fill_nop=True)
