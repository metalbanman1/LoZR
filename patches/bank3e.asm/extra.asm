; Bank $3E, $7620-$77FF (free: after the multiworld flags at $7300-$7616, before the dropped key types at $7800):
; code moved out of the main section (which has room again: it ends at about $5700 of $6F00)
#INCLUDE "bosssouls.asm"
#INCLUDE "goalmix.asm"

WarpLog:
        ; patches/warplog.py: the warp log's code is in its own bank (patches/banks.py WARP_LOG)
        ld   hl, $4000
        ld   a, WARP_LOG_BANK
FarBank:
        ; call hl in bank a, then back to bank $3E (FarCall37's FARCALL_BANK part, bank 0 $3FF5): a feature's code in
        ; its own bank (patches/banks.py). bc goes there; bc, de and hl come back as that code leaves them (VfxEnd
        ; gives the effect loop its slot back in bc). A caller whose bc must stay saves it (ItemNameFar)
        ld   e, a
        ld   a, $3E
        push af
        ld   a, e
        jp   $3FF5

NumberOfFar:                    ; chest.asm: does the item in $FFF1 count (l: 0 no, 1 it takes, 2 it gives)? patches/pickups.py
        ld   hl, $4000
        ld   a, PICKUP_BANK
        jr   FarBank

StalfosJump:                    ; rst 8 $47 (patches/stalfos.py). Keeps bc
        ld   hl, $4000
        ld   a, STALFOS_BANK
        jp   FarBank

BeachMonkey:                    ; rst 8 $4A (patches/monkey.py). Keeps bc
        ld   hl, $4000
        ld   a, MONKEY_BANK
        jp   FarBank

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

; patches/freecamera.py: the camera's routines are in its bank (its jump table after FREE_CAMERA_FA)
KillCountSkip:                  ; 34: the kill-all trigger (02:6008)
        ld   hl, FREE_CAMERA_FA + 3
        jr   CameraFar
KillAllSkip:                    ; 35: the kill-all effect (02:5D80)
        ld   hl, FREE_CAMERA_FA + 6
        jr   CameraFar
AirRoomChange:                  ; 36: a room change in the air (02:6D7C)
        ld   hl, FREE_CAMERA_FA + 9
        jr   CameraFar
VfxEnd:                         ; 37: another room's transient effect (bank 0 VfxRender)
        ld   hl, FREE_CAMERA_FA + 12
        jr   CameraFar
RoomDrawn:                      ; 43: a room's picture was loaded in one go (00:30EC): what the game does then, and KeptDraw
        ld   hl, $6DEA          ; UpdateMinimapEntranceArrowAndReturn
        ld   a, $01
        call FarBank
        ld   hl, FREE_CAMERA_FA + 18
        jr   CameraFar
KeyDropOnce:                    ; 38: a room's key drop (02:5425)
        ld   hl, FREE_CAMERA_FA + 15
CameraFar:
        ld   a, FREE_CAMERA_BANK
        jr   FarBank
