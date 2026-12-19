; Bank $3E, $7620-$77FF (free: after the multiworld flags at $7300-$7616, before the dropped key types at $7800):
; code moved out of the main section, which is full
#INCLUDE "bosssouls.asm"
#INCLUDE "goalmix.asm"
#INCLUDE "pots.asm"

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

MazeSolved:
        ; 18:62D3, in place of its jingle: the jingle, and bit 7 of the bingo goals' event flags (patches/bingo.py)
        ld   a, $02             ; JINGLE_PUZZLE_SOLVED
        ldh  [$FFF2], a         ; hJingle
        ld   hl, $DA33
        set  7, [hl]
        ret

HeartsTickFar:
        ; patches/hearts.py: the layered hearts' code is in bank HEARTS_BANK (FarCall37 from its bank switch)
        ld   hl, HEARTS_TICK
HeartsFar:
        ld   a, [$DBAF]
        push af
        ld   a, HEARTS_BANK
        jp   FARCALL_BANK
HeartsDrawFar:
        ld   hl, HEARTS_DRAW
        jr   HeartsFar
