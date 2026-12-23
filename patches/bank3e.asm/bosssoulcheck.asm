; patches/bosssouls.py: BossSoulCheck (bosssouls.asm) calls this in bank BOSS_SOULS_BANK (patches/banks.py)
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
