; Enemy sanity (patches/enemydrops.py): an enemy with a check drops its item when killed; it glows and has a marker
; while it holds it.
; Their table and code are in ENEMY_BANK; the item and its taken bit are a pot's (patches/pots.py).

; rst 8 $2C, from DidKillEnemy (00:3F50) in place of the call of the drop handler; bc: the enemy. A check it holds
; pops out where it was (and nothing else drops); a miniboss whose check was taken drops a heart or rupees. Then the
; drop handler (03:55CF, or bingo's 0D:7000 first: patches/bingo.py)
EnemyKilled:
    ld   a, $03
    ld   [$C113], a             ; wEnemyWasKilled (as the code did)
#IF ENEMY_CHECKS
    call EnemyIsMiniboss
    ld   a, $FF                 ; a miniboss: by its type (load order $FF in the table)
    jr   c, .order
    ld   hl, $C460              ; wEntitiesLoadOrderTable
    add  hl, bc
    ld   a, [hl]
    cp   $10
    jr   nc, .next
.order:
    push bc
    ld   d, a                   ; d: its load order
    ld   hl, $C3E0              ; wEntitiesRoomTable: the room it was loaded in (the free camera's neighbours)
    add  hl, bc
    ld   e, [hl]
    push de
    call PotSession             ; (SRAM on)
    pop  de
    ld   b, e                   ; b: its room
    ld   c, d                   ; c: its load order
    ld   a, ENEMY_BANK
    ld   [$DE01], a             ; wFarcallBank
    ld   a, $40
    ld   [$DE02], a
    xor  a
    ld   [$DE03], a
    ld   a, $3E
    ld   [$DE04], a             ; wFarcallReturnBank
    call $0BD7                  ; EnemyFind: bc the check's index (b $FF: none), e $80 for a miniboss
    ld   a, b
    inc  a
    jr   z, .none
    push de
    ld   a, POT_BANK
    ld   [$DE01], a
    ld   a, $40
    ld   [$DE02], a
    ld   a, $06
    ld   [$DE03], a
    call $0BD7                  ; PotSpawnAt: h 1 and de the item's entity, or h 0 (taken)
    ld   a, h
    pop  hl                     ; l: $80 for a miniboss
    pop  bc                     ; the enemy
    and  a
    jr   z, .taken
    ld   a, l
    and  a
    jr   z, .place
    ld   hl, $C3E0              ; (the miniboss's check dropped this visit: bit 6 of its room's E_RMINI,
    add  hl, bc                 ; patches/enemydrops.py: EnemyFrame)
    ld   l, [hl]
    ld   h, $B7
    set  6, [hl]
.place:
    ld   a, ENEMY_BANK
    ld   [$DE01], a
    ld   a, $40
    ld   [$DE02], a
    ld   a, $09
    ld   [$DE03], a
    call $0BD7                  ; EnemyPlace: where the enemy was (on a floor), else at Link
    ld   a, $FF                 ; nothing else drops
    jr   .drop
.taken:
    ld   a, l
    and  a
    jr   z, .next               ; an enemy: its own drop
    ldh  a, [$FFE7]             ; a miniboss: a heart or rupees
    and  $01
    add  $2D                    ; ENTITY_DROPPABLE_HEART, ENTITY_DROPPABLE_RUPEE
.drop:
    ld   hl, $C4E0              ; wEntitiesDroppedItemTable
    add  hl, bc
    ld   [hl], a
    jr   .next
.none:
    pop  bc
.next:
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

#IF ENEMY_CHECKS
; Carry: the active entity (hActiveEntityType) is of a miniboss's type (patches/enemies.py MINIBOSS_ENTITIES)
EnemyIsMiniboss:
    push hl
    push de
    ldh  a, [$FFEB]
    ld   d, a
    ld   hl, EnemyMinibossTypes
.loop:
    ld   a, [hl+]
    and  a                      ; (no carry)
    jr   z, .no
    cp   d
    jr   nz, .loop
    pop  de
    pop  hl
    scf
    ret
.no:
    pop  de
    pop  hl
    ret

EnemyMinibossTypes:
    db   $81, $89, $60, $8E, $5E, $92, $BC, $BE, $F4, $F8, $E4, $88, $00
#ENDIF

#INCLUDE "traps.asm"
