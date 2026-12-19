; rst 8 $2B, from OpenDungeonNameDialog (01:61EE, patches/core.py dungeonNameOnce): a dungeon's name shows the
; first time it is entered in a save only. A bit per map, in the room status of room $1DF (maps 0-7) and $22F (maps
; 8-9), unused rooms, so they are saved
DungeonNameOnce:
    ld   a, [$C11C]             ; wLinkMotionState (as the game: only with Link free)
    and  a
    ret  nz
    ld   a, [$C17B]             ; wFreeMovementMode
    and  a
    ret  nz
    ldh  a, [$FFF7]             ; the map
    ld   hl, $D9DF
    cp   $08
    jr   c, .bit
    ld   hl, $DA2F
    sub  $08
.bit:
    ld   d, $01
    and  a
    jr   z, .mask
.shift:
    sla  d
    dec  a
    jr   nz, .shift
.mask:
    ld   a, [hl]
    and  d
    ret  nz
    ld   a, [hl]
    or   d
    ld   [hl], a
    ldh  a, [$FFF7]
    add  $56
    jp   $2385                  ; OpenDialogInTable0
