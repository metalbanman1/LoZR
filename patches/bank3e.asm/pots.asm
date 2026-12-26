; Pot sanity (patches/pots.py): a pot with a check gives its item when lifted. Which pots were taken: a bit each in
; SRAM, POT_PEND for this session (valid while POT_TAG is the session number, saved in POT_SESSION), copied to
; POT_SAVED when the game is saved (PotSave): a pot taken and not saved is back after a reset, like the rest.
POT_PEND    := $B300            ; 256 bytes (2048 spots)
POT_SAVED   := $B400            ; 256 bytes
POT_TAG     := $B500
POT_SIGN    := $B501            ; $A5 once the bits are set up (a save from before has none: none taken)
POT_SESSION := $D9DE            ; the room status of room $1DE (an unused D6 room; not one bingo's flags use), saved with the game

; rst 8 $28, from RevealObjectUnderObject_trampoline (00:2178): the object at tile [wC11A] (hObjectUnderEntity) is
; being taken away (cut, lifted, blown up...): first what the trampoline did (RevealObjectUnderObject, 14:5526), then
; a check there gives its item
PotLift:
    push bc
#IF FREE_CAMERA
    ld   a, [$DD6E]             ; (CTX_CODE) in the room next to Link's: it stays taken away (patches/freecamera.py CutAway)
    and  a
    jr   z, .here
    ld   hl, $4000
    ld   a, CUTS_BANK
    call FarBank                ; extra.asm
    ld   a, $3E
    ld   [$DE04], a             ; wFarcallReturnBank (its own farcalls came back to its bank)
    jr   .away
.here:
#ENDIF
    ld   a, $14
    ld   [$DE01], a             ; wFarcallBank
    ld   a, $55
    ld   [$DE02], a
    ld   a, $26
    ld   [$DE03], a
    ld   a, $3E
    ld   [$DE04], a             ; wFarcallReturnBank
    ld   a, [$C11A]
    ld   e, a
    ld   d, $00
    call $0BD7                  ; Farcall
.away:
#IF POT_CHECKS
    ldh  a, [$FFAF]
    cp   $0A                    ; (not grass)
    jr   z, .done
    call PotSession             ; (SRAM on, the session's bits)
    ; the room's group: 1 indoors A, 2 indoors B (maps $06-$19), 3 the Color Dungeon (map $FF), 4 the overworld
    ld   d, $04
    ld   a, [$DBA5]             ; wIsIndoor
    and  a
    jr   z, .group
    ldh  a, [$FFF7]
    ld   d, $03
    cp   $FF
    jr   z, .group
    ld   d, $01
    cp   $06
    jr   c, .group
    cp   $1A
    jr   nc, .group
    inc  d
.group:
    ldh  a, [$FFF6]
    ld   e, a
    ld   a, [$C11A]
    ld   c, a
    ; PotLookup in POT_BANK: a check not taken yet there pops out of the spot to pick up (PotPick)
    ld   a, POT_BANK
    ld   [$DE01], a
    ld   a, $40
    ld   [$DE02], a
    xor  a
    ld   [$DE03], a
    call $0BD7
.done:
#ENDIF
    pop  bc
    ret

; rst 8 $2A, picking up a dropped key (patches/droppedKey.py): a pot's item (bit 7 of wEntitiesPrivateState1, the
; index there and in wEntitiesPrivateState4) is taken now; else the item for the room, as before
PotPick:
    call .pick
    jp   ItemPicked
.pick:
    ld   hl, $C2B0
    add  hl, bc
    ld   a, [hl]
    bit  7, a
    jr   z, .room
#IF POT_CHECKS
    push bc
    call PotSession
    pop  bc
    push bc
    ld   a, POT_BANK
    ld   [$DE01], a
    ld   a, $40
    ld   [$DE02], a
    ld   a, $03
    ld   [$DE03], a
    ld   a, $3E
    ld   [$DE04], a
    call $0BD7                  ; PotTake
    pop  bc
    ld   a, h
    and  a
#IF TREE_REDRAW
    jr   nz, .taken
#ELSE
    jr   nz, .room
#ENDIF
    pop  hl                     ; (it was taken already: two of it lay there)
    ret
#IF TREE_REDRAW
.taken:
    ld   hl, $CE72              ; (patches/trees.py PICKED: if it was a tree's)
    ld   [hl], $04
    inc  hl
    push hl
    ld   hl, $C440
    add  hl, bc
    ld   a, [hl]
    pop  hl
    ld   [hl+], a
    push hl
    ld   hl, $C2B0
    add  hl, bc
    ld   a, [hl]
    pop  hl
    and  $07
    ld   [hl], a
#ENDIF
#ENDIF
.room:
    ldh  a, [$FFF1]
    call SmallItem
    push af
    call GiveItemFromChest
    pop  af
    ret  c                      ; (rupees, arrows...: no text)
    ld   hl, $C2B0
    add  hl, bc
    bit  7, [hl]
    jp   nz, ItemMessage        ; a pot's
#IF ITEM_DIALOGS
    ldh  a, [$FFF1]
    cp   $1A                    ; (a small key: no message)
    ret  z
    jp   ItemMessage
#ELSE
    ; underwater in overworld room $78: the full message, else for dungeon items only
    ld   a, [$DBA5]
    and  a
    jp   nz, ItemMessageDungeonItem
    ldh  a, [$FFF6]
    cp   $78
    jp   nz, ItemMessageDungeonItem
    jp   ItemMessage
#ENDIF

; rst 8 $46, Link rammed something solid with the boots: what is in a tree falls (patches/trees.py)
TreeRammed:
#IF TREE_CHECKS
    call PotSession
#ENDIF
    ld   hl, $4000
    ld   a, TREE_BANK
    jp   FarBank                ; extra.asm

; rst 8 $29, at the end of SaveGameToFile (01:5E5C): the pots taken are saved too, and a new session starts
PotSave:
#IF POT_CHECKS
    call PotSession
    ld   hl, POT_PEND
    ld   de, POT_SAVED
    call PotCopy
    ld   hl, POT_SESSION
    inc  [hl]
    ld   a, [hl]
    ld   [POT_TAG], a
#ENDIF
    ret

#IF POT_CHECKS
; The pending bits are the session's, else the saved ones (a reset since)
PotSession:
    call $27D0                  ; EnableSRAM
    ld   a, [POT_SIGN]
    cp   $A5
    call nz, PotNewGame
    ld   a, [POT_SESSION]
    ld   hl, POT_TAG
    cp   [hl]
    ret  z
    ld   [hl], a
    ld   hl, POT_SAVED
    ld   de, POT_PEND
PotCopy:
    ld   b, $00                 ; (256 bytes)
.loop:
    ld   a, [hl+]
    ld   [de], a
    inc  de
    dec  b
    jr   nz, .loop
    ret

; A new game: no pots taken
PotNewGame:
    push bc
    call $27D0
    ld   hl, POT_PEND
    xor  a
    ld   bc, $0200              ; both copies
.loop:
    ld   [hl+], a
    dec  c
    jr   nz, .loop
    dec  b
    jr   nz, .loop
    ld   a, [POT_SESSION]
    ld   [hl+], a               ; POT_TAG: this session
    ld   [hl], $A5              ; POT_SIGN
    pop  bc
    ret
#ENDIF
