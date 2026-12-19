; patches/bosssouls.py (moved out of chest.asm: bank $3E's main section is full)
BossSoulCheck:
    ; EntityInitHandler (03:48B5, patches/bosssouls.py): returns l = 0 to load a boss, 1 to not load the entity,
    ; 2 to load another entity. Bosses do not load when beaten (as the game) or without their soul; then the
    ; dungeon is remembered ($DD7A-$DD7B) and its instrument does not load either.
    push de
    call BossSoulCheckMain
    pop  de
    ret

BossSoulCheckMain:
    ld   hl, $C430 ; wEntitiesOptions1Table
    add  hl, bc
    ld   a, [hl]
    and  $80       ; ENTITY_OPT1_IS_BOSS
    jr   z, .notBoss
    ldh  a, [$FFF8] ; hRoomStatus
    and  $30
    jr   nz, .unload
    ldh  a, [$FFEB] ; hActiveEntityType
    ld   hl, BossSoulTypes
    ld   e, $01
.find:
    cp   [hl]
    jr   z, .found
    inc  hl
    sla  e
    jr   nz, .find
.load:
    ld   l, $00
    ret
.found:
    ld   a, [$DAFF]
    and  e
    jr   z, .noSoul
    xor  a
    ld   [$DD7A], a ; the boss is here: the instrument too
    jr   .load
.noSoul:
    ld   a, $01
    ld   [$DD7A], a
    ldh  a, [$FFF7] ; hMapId
    ld   [$DD7B], a
.unload:
    ld   l, $01
    ret
.notBoss:
    ldh  a, [$FFEB] ; hActiveEntityType
    cp   $39        ; ENTITY_INSTRUMENT_OF_THE_SIRENS
    jr   nz, .other
    ld   a, [$DD7A]
    and  a
    jr   z, .other
    ldh  a, [$FFF7] ; hMapId
    ld   hl, $DD7B
    cp   [hl]
    jr   z, .unload
.other:
    ld   l, $02
    ret

BossSoulTypes: ; by soul: Moldorm, Genie, Slime Eye, Angler Fish, Slime Eel, Facade, Evil Eagle, Hot Head
    db   $59, $5C, $5B, $65, $5D, $5A, $63, $62
