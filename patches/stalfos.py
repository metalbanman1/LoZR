"""Evasive stalfos (entity $1E, 15:4E96) look where they land. In the game they jump 50 pixels straight away from Link's sword.
Walls stop them, but in the air pits do not (they count as thrown): they fell in, or landed on a block or in a wall's gap.

They still jump so. At the top of the jump (15:502D: each frame in the air, rst 8 $47, patches/bank3e.asm/extra.asm) they look
where they come down: if the ground there is bad they turn in mid-air, slanted, else sideways, else straight down, else back
to where they came from."""
import binascii
from assembler import ASM
from patches import banks

STALFOS_BANK = banks.STALFOS


def stalfosLanding(rom):
    import patches.freecamera
    patches.freecamera.expandRom(rom)
    code = binascii.unhexlify(ASM("""
    ; bc: the entity, in the air
    WAY_Y    := $FFD7           ; its speed (hMultiPurpose0 and on)
    WAY_X    := $FFD8
    TRY_Y    := $FFD9
    TRY_X    := $FFDA
    GROUND   := $FFDB           ; the kind of ground (physics) it stands on
    NUMBER   := $FFDC           ; of the way tried
    LANDS    := $FFDD           ; not 0: it lands there, 0: it flies over
    AT_X     := $FFDE
    AT_Y     := $FFDF

        ld   hl, $C320          ; wEntitiesSpeedZTable
        add  hl, bc
        dec  [hl]               ; (as the game)
        ld   a, [hl]
        cp   $15 - 1            ; just off the ground: where from (wEntitiesPrivateState2, 3: this entity has no use for them)
        jr   nz, flying
        ld   hl, $C200          ; wEntitiesPosXTable
        add  hl, bc
        ld   a, [hl]
        ld   hl, $C2C0
        add  hl, bc
        ld   [hl], a
        ld   hl, $C210          ; wEntitiesPosYTable
        add  hl, bc
        ld   a, [hl]
        ld   hl, $C2D0
        add  hl, bc
        ld   [hl], a
        ret
    flying:
        and  a
        ret  nz                 ; at the top: 23 frames to go
        ld   a, [$DBAF]         ; wCurrentBank: this bank meanwhile (the game's routines switch back to it)
        push af
        ld   a, $%(bank)02X
        ld   [$DBAF], a
        ld   hl, $C250          ; wEntitiesSpeedYTable
        add  hl, bc
        ld   a, [hl]
        ldh  [WAY_Y], a
        ld   hl, $C240          ; wEntitiesSpeedXTable
        add  hl, bc
        ld   a, [hl]
        ldh  [WAY_X], a
        xor  a
        ldh  [NUMBER], a
        ldh  [GROUND], a
        ld   hl, $C200          ; wEntitiesPosXTable
        add  hl, bc
        ld   e, [hl]
        ld   hl, $C210          ; wEntitiesPosYTable
        add  hl, bc
        ld   a, [hl]
        sub  8
        ld   d, a
        call Physics
        cp   $10                ; (not a pit's, a door's...)
        jr   nc, nextWay
        call Blocks
        jr   z, nextWay
        ldh  [GROUND], a
    nextWay:
        call Way
        call Fits
        jr   c, jump
        ldh  a, [NUMBER]
        inc  a
        ldh  [NUMBER], a
        cp   6
        jr   c, nextWay
        ld   hl, $C210          ; back: it stood there
        add  hl, bc
        ld   e, [hl]
        ld   hl, $C2D0
        add  hl, bc
        ld   a, [hl]
        call Back
        ldh  [TRY_Y], a
        ld   hl, $C200
        add  hl, bc
        ld   e, [hl]
        ld   hl, $C2C0
        add  hl, bc
        ld   a, [hl]
        call Back
        ldh  [TRY_X], a
    jump:
        ldh  a, [TRY_Y]
        ld   hl, $C250
        add  hl, bc
        ld   [hl], a
        ldh  a, [TRY_X]
        ld   hl, $C240
        add  hl, bc
        ld   [hl], a
        pop  af
        ld   [$DBAF], a
        ret

    Back:                       ; from e to a in 23 frames: the speed (the distance * 16 / 23)
        sub  e
        sra  a
        ld   l, a
        sra  a
        sra  a
        ld   h, a
        sra  a
        add  a, h
        add  a, l
        ret

    Way:
        ; the way number NUMBER -> TRY_Y, TRY_X: 0 straight on, 1 and 2 slanted, 3 and 4 sideways (which side first: by the frame),
        ; 5 straight down
        ldh  a, [WAY_Y]
        ld   d, a
        ldh  a, [WAY_X]
        ld   e, a
        ldh  a, [NUMBER]
        and  a
        jr   z, setWay
        cp   5
        jr   nz, turn
        ld   de, $0000
        jr   setWay
    turn:
        ld   h, a
        ldh  a, [$FFE7]         ; hFrameCounter
        and  $08
        ld   a, h
        jr   z, side
        dec  a                  ; 1 <-> 2, 3 <-> 4
        xor  $01
        inc  a
    side:
        cp   3
        jr   nc, sideways
        dec  a
        jr   z, slantLeft
        ld   a, d               ; Y - X, X + Y
        sub  e
        ld   h, a
        ld   a, d
        add  a, e
        ld   l, a
        jr   slanted
    slantLeft:
        ld   a, d               ; X + Y, X - Y
        add  a, e
        ld   h, a
        ld   a, e
        sub  d
        ld   l, a
    slanted:
        ld   a, h
        call ThreeQuarters
        ld   d, a
        ld   a, l
        call ThreeQuarters
        ld   e, a
        jr   setWay
    sideways:
        jr   nz, otherSide
        ld   a, d               ; X, -Y
        cpl
        inc  a
        ld   d, e
        ld   e, a
        jr   setWay
    otherSide:
        ld   a, e               ; -X, Y
        cpl
        inc  a
        ld   e, d
        ld   d, a
    setWay:
        ld   a, d
        ldh  [TRY_Y], a
        ld   a, e
        ldh  [TRY_X], a
        ret

    ThreeQuarters:              ; (as long as the straight one)
        push de
        ld   d, a
        sra  a
        sra  a
        ld   e, a
        ld   a, d
        sub  e
        pop  de
        ret

    Fits:
        ; carry: it can go that way: nothing in the way, and good ground where it lands
        ldh  a, [NUMBER]
        cp   5
        jr   z, Below
        xor  a
        ldh  [LANDS], a
        ldh  a, [TRY_X]
        call Half
        ld   e, a
        ldh  a, [TRY_Y]
        call Half
        ld   d, a
        call Box
        ret  nc
        ld   a, $01
        ldh  [LANDS], a
        ldh  a, [TRY_X]
        call Whole
        ld   e, a
        ldh  a, [TRY_Y]
        call Whole
        ld   d, a
        jr   Box

    Below:                      ; straight down: the ground under its middle (it can touch a wall it flew against)
        ld   a, $01
        ldh  [LANDS], a
        ld   de, $0000
        call Place
        ret  nc
        ld   h, 0
        ld   l, 248             ; -8
        jr   Corner

    Half:                       ; a speed (16ths of a pixel a frame) * 12 frames
        ld   h, a
        sra  a
        ld   l, a
        sra  a
        add  a, l
        ret

    Whole:                      ; * 23 frames
        ld   h, a
        sra  a
        ld   l, a
        sra  a
        sra  a
        sra  a
        cpl
        inc  a
        add  a, l
        add  a, h
        ret

    Box:
        ; carry: it fits e, d pixels from where it is: all its corners
        call Place
        ret  nc
        ld   h, 251             ; -5
        ld   l, 243             ; -13
        call Corner
        ret  nc
        ld   h, 5
        ld   l, 243             ; -13
        call Corner
        ret  nc
        ld   h, 251             ; -5
        ld   l, 253             ; -3
        call Corner
        ret  nc
        ld   h, 5
        ld   l, 253             ; -3
        jr   Corner

    Place:
        ; e, d pixels from where it is: AT_X, AT_Y. Carry: in the room
        ld   hl, $C200
        add  hl, bc
        ld   a, [hl]
        add  a, e
        ldh  [AT_X], a
        sub  14                 ; (in the room, not in the gap of its wall)
        cp   146 + 1 - 14
        ret  nc
        ld   hl, $C210
        add  hl, bc
        ld   a, [hl]
        add  a, d
        ldh  [AT_Y], a
        sub  30
        cp   134 + 1 - 30
        ret

    Corner:
        ; carry: the tile h, l pixels from AT_X, AT_Y is good
        ldh  a, [AT_X]
        add  a, h
        ld   e, a
        ldh  a, [AT_Y]
        add  a, l
        ld   d, a
        call Physics
        ld   h, a
        ldh  a, [GROUND]        ; as where it stands
        cp   h
        jr   z, good
        ld   a, h
        and  a                  ; ground, shallow water, grass
        jr   z, good
        cp   $05
        jr   z, good
        cp   $06
        jr   z, good
        cp   $09
        jr   z, good
        cp   $0A
        jr   z, good
        ldh  a, [LANDS]
        and  a
        jr   nz, bad
        ld   a, h               ; it flies over deep water and pits
        cp   $07
        jr   z, good
        and  $F0
        cp   $50
        jr   z, good
    bad:
        and  a
        ret
    good:
        scf
        ret

    Physics:
        ; e, d: a place in the room (pixels) -> a: the kind of its object. Keeps bc
        ld   a, e
        swap a
        and  $0F
        ld   e, a
        ld   a, d
        and  $F0
        or   e
        add  a, $11             ; wRoomObjects: $D711
        ld   l, a
        ld   a, $D7
        adc  a, $00
        ld   h, a
        ld   e, [hl]
        ld   a, [$DBA5]         ; wIsIndoor
        ld   d, a
        jp   $2A26              ; GetObjectPhysicsFlags_trampoline

    Blocks:
        ; a: a kind below $10. z: not one to stand on
        cp   $01
        ret  z
        cp   $04
        ret  z
        cp   $07
        ret
    """ % {"bank": STALFOS_BANK}, 0x4000))
    bank = rom.banks[STALFOS_BANK]
    assert not any(bank) and len(code) <= 0x4000
    bank[:len(code)] = code
    rom.patch(0x15, 0x102D, ASM("ld hl, $C320\nadd hl, bc\ndec [hl]"), ASM("ld a, $47\nrst 8"), fill_nop=True)
