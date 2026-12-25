; Enemy sanity (patches/enemydrops.py): an enemy with a check drops its item when killed; it glows and has a marker
; while it holds it.
; Their table and code are in ENEMY_BANK; the item and its taken bit are a pot's (patches/pots.py).

; rst 8 $2C, from DidKillEnemy (00:3F50) in place of the call of the drop handler; bc: the enemy. A check it holds
; comes out (EnemyDrop, patches/lostchecks.py: and nothing else drops); a miniboss whose check was taken drops a heart or
; rupees. Then the drop handler (03:55CF, or bingo's 0D:7000 first: patches/bingo.py)
EnemyKilled:
    ld   a, $03
    ld   [$C113], a             ; wEnemyWasKilled (as the code did)
#IF ENEMY_CHECKS
    ld   a, $03
    call LostChecks
#ENDIF
    ld   a, ENEMY_NEXT_BANK
    ld   [$DE01], a
    ld   a, ENEMY_NEXT_HI
    ld   [$DE02], a
    ld   a, ENEMY_NEXT_LO
    ld   [$DE03], a
    ld   a, $3E
    ld   [$DE04], a
    jp   $0BD7

; rst 8 $3F: the slot of entity bc is empty after its turn (patches/lostchecks.py): a check it still held comes out. Keeps bc
; (the entity loop's)
EntityGone:
#IF POT_CHECKS
    push bc
    xor  a
    call LostChecks
    pop  bc
#ENDIF
    ret

; rst 8 $40: a bush crawler without its bush, a zombie: the enemy is a new entity, and its check goes with it
EnemyHeir:
    ld   a, $06
#IF POT_CHECKS
; a: the low byte of a routine's entry in LOST_BANK, bc: an entity
LostChecks:
    push bc
    push af
    call PotSession             ; (SRAM on, the session's bits)
    pop  af
    ld   [$DE03], a
    ld   a, LOST_BANK
    ld   [$DE01], a             ; wFarcallBank
    ld   a, $40
    ld   [$DE02], a
    ld   a, $3E
    ld   [$DE04], a             ; wFarcallReturnBank
    pop  bc
    jp   $0BD7
#ELSE
    ret
#ENDIF

; rst 8 $41: a hit turns enemy bc into a fairy (magic powder, the boomerang; 03:7295 in place of the call of ConfigureNewEntity,
; 03:485B): its check comes out first
EnemyTurned:
#IF ENEMY_CHECKS
    push bc
    ld   a, $03
    call LostChecks
    pop  bc
#ENDIF
    ld   a, $03
    ld   [$DE01], a
    ld   a, $48
    ld   [$DE02], a
    ld   a, $5B
    ld   [$DE03], a
    ld   a, $3E
    ld   [$DE04], a
    call $0BD7                  ; ConfigureNewEntity
    pop  hl                     ; back to 03:7298 in bank 3: the hit's code was reached by a callsb (00:3B7B), wCurrentBank is
    pop  af                     ; still the boomerang's or the powder's bank, which the trampoline would come back to
    ld   [$DBAF], a
    ld   a, $03
    jp   $080F

; rst 8 $2E, from LoadRoomEntities (00:37FE): first what it did (callsb UpdateRecentRoomsList, 01:5F02), then the
; room's enemies with a check (EnemyMask)
EnemyRoom:
    ld   a, $01
    ld   [$DE01], a
    ld   a, $5F
    ld   [$DE02], a
    ld   a, $02
    ld   [$DE03], a
    ld   a, $3E
    ld   [$DE04], a
    call $0BD7
#IF ENEMY_CHECKS
    call PotSession
    ld   a, ENEMY_BANK
    ld   [$DE01], a
    ld   a, $40
    ld   [$DE02], a
    ld   a, $03
    ld   [$DE03], a
    call $0BD7                  ; EnemyMask
#ENDIF
    ret

; rst 8 $2D, from the end of the sprite renderers (00:3C63, 00:3D43: callsb func_015_795D); c: the entity, its
; sprites from wOAMNextAvailableSlot on, b: the low byte of the renderer's end (patches/enemydrops.py). EnemyDraw in
; ENEMY_BANK (a marked enemy's glow and marker; e: that end), then func_015_795D
EnemyDraw:
    ld   e, b
    ld   b, $00
#IF ENEMY_DRAW
    ld   a, ENEMY_BANK
    ld   [$DE01], a
    ld   a, $40
    ld   [$DE02], a
    ld   a, $0C
    ld   [$DE03], a
    ld   a, $3E
    ld   [$DE04], a
    call $0BD7
#ENDIF
    ld   a, $15
    ld   [$DE01], a
    ld   a, $79
    ld   [$DE02], a
    ld   a, $5D
    ld   [$DE03], a
    ld   a, $3E
    ld   [$DE04], a
    jp   $0BD7                  ; func_015_795D

#INCLUDE "traps.asm"
