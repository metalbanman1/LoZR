; Handle the multiworld link (mostly removed, but lolzols still use this)

MainLoop:
    call RupeeColors            ; rupees.asm
#IF FREE_CAMERA
    ; Free camera (patches/freecamera.py), with the game's Farcall
    ld   a, FREE_CAMERA_BANK
    ld   [$DE01], a         ; wFarcallBank
    ld   a, FREE_CAMERA_HI
    ld   [$DE02], a
    ld   a, FREE_CAMERA_LO
    ld   [$DE03], a
    ld   a, $3E
    ld   [$DE04], a         ; wFarcallReturnBank
    call $0BD7              ; Farcall
#ENDIF
#IF ITEM_BUTTONS
    ; Extra item buttons (patches/controls.asm): draw the pause screen binding markers
    ld   hl, CONTROLS_AFTER_FRAME  ; ControlsAfterFrame in bank $37
    call $3FEF                  ; FarCall37
#ENDIF
    ; Check if the gameplay is world
    ld   a, [$DB95]
    cp   $0B
    ret  nz
#IF FREE_CAMERA
    ; What was cut in a room next to Link's: its picture (patches/freecamera.py CutDraw)
    ld   a, [$CD80]             ; CUT_COUNT
    and  a
    jr   z, .noCuts
    ld   hl, $4003
    ld   a, CUTS_BANK
    call FarBank                ; extra.asm
.noCuts:
#ENDIF
#IF TILE_COLORS
    ; The colors of checks with the LoZR core (patches/tilecolors.py)
    ld   hl, $4000
    ld   a, TILE_COLORS_BANK
    call FarBank                ; extra.asm
#ENDIF
#IF SPOT_COLORS
    ; Spots that still hold a check: their colors (patches/spotcolors.py SpotFrame, in POT_BANK)
    ld   hl, $6C06
    ld   a, POT_BANK
    call FarBank                ; extra.asm
#ENDIF
    ; Trees (patches/trees.py TreeFrame): what fell out of one goes to Link, its color once he has it
    ld   hl, $4003
    ld   a, TREE_BANK
    call FarBank
#IF TRAPS
    ; Traps (patches/traps.py): Link's tint while he is frozen or locked
    call TrapFrameFar           ; traps.asm
#ENDIF
#IF ENEMY_CHECKS
    ; Enemies that still hold a check: a miniboss room's check, their glow (patches/enemydrops.py EnemyFrame)
    ld   hl, $4006
    ld   a, ENEMY_BANK
    call FarBank
#ENDIF
    ; Check if the world subtype is the normal one
    ld   a, [$DB96]
    cp   $07
    ret  nz
    ; Check if we are moving between rooms
    ld   a, [$C124]
    and  a
    ret  nz
#IF SEASHELL_SENSOR
    ; Seashell sensor (patches/seashellsensor.py): a sound in rooms with a seashell left
    ld   hl, $7F00              ; SeashellSensor in bank $37
    call $3FEF                  ; FarCall37
#ENDIF
#IF ENEMY_STATS_RAMP
    ; Enemy health/damage Ramp (patches/enemystats.py)
    ld   hl, $7C00              ; in bank $37
    call $3FEF                  ; FarCall37
#ENDIF
    ; Check if link is in a normal walking/swimming state
    ld   a, [$C11C]
    cp   $02
    ret  nc
    ; Check if a dialog is open
    ld   a, [$C19F]
    and  a
    ret  nz
    ; Check if interaction is blocked
    ldh  a, [$FFA1]
    and  a
    ret  nz
#IF TRIFORCE_HUNT
    ; Triforce hunt: once enough pieces are found (BCD count in $D9AE, AddTriforcePiece) and the message is
    ; closed, the game is won: go to the credits
    ld   a, [$D9AE]
    cp   TRIFORCE_HUNT
    jr   c, .notWon
    xor  a
    ld   [$DB96], a
    inc  a
    ld   [$DB95], a
    ret
.notWon:
#ENDIF
#IF GOAL_MIX
    call GoalMixCheck           ; goalmix.asm
#ENDIF

    ld   a, [wLinkSpawnDelay]
    and  a
    jr   z, .allowSpawn
    dec  a
    ld   [wLinkSpawnDelay], a
    jr   .noSpawn

.allowSpawn:
    ld   a, [wZolSpawnCount]
    and  a
    call nz, LinkSpawnSlime
    ld   a, [wCuccoSpawnCount]
    and  a
    call nz, LinkSpawnCucco
    ld   a, [wDropBombSpawnCount]
    and  a
    call nz, LinkSpawnBomb
.noSpawn:

    ret

LinkSpawnSlime:
    ld   a, $1B
    ld   e, $08
    call $3B98 ; SpawnNewEntity in range
    ret  c

    ; Place somewhere random
    call placeRandom

    ld   hl, $C310
    add  hl, de
    ld   [hl], $7F

    ld   hl, wZolSpawnCount
    dec  [hl]

    call $280D ; GetRandomByte
    and  $03
    ld   [wLinkSpawnDelay], a
    ret

LinkSpawnCucco:
    ld   a, $6C
    ld   e, $04
    call $3B98 ; SpawnNewEntity in range
    ret  c

    ; Place where link is at.
    ld   hl, $C200
    add  hl, de
    ldh  a, [$FF98]
    ld   [hl], a
    ld   hl, $C210
    add  hl, de
    ldh  a, [$FF99]
    ld   [hl], a

    ; Set the "hits till cucco killer attack" much lower
    ld   hl, $C2B0
    add  hl, de
    ld   a, $21
    ld   [hl], a

    ld   hl, wCuccoSpawnCount
    dec  [hl]

    call $280D ; GetRandomByte
    and  $07
    ld   [wLinkSpawnDelay], a
    ret

LinkSpawnBomb:
    ld   a, $02
    ld   e, $08
    call $3B98 ; SpawnNewEntity in range
    ret  c

    call placeRandom

    ld   hl, $C310 ; z pos
    add  hl, de
    ld   [hl], $4F

    ld   hl, $C430 ; wEntitiesOptions1Table
    add  hl, de
    res  0, [hl]
    ld   hl, $C2E0 ; wEntitiesTransitionCountdownTable
    add  hl, de
    ld   [hl], $80
    ld   hl, $C440 ; wEntitiesPrivateState4Table
    add  hl, de
    ld   [hl], $01

    ld   hl, wDropBombSpawnCount
    dec  [hl]

    call $280D ; GetRandomByte
    and  $1F
    ld   [wLinkSpawnDelay], a
    ret

placeRandom:
    ; Place somewhere random
    ld   hl, $C200
    add  hl, de
    call $280D ; GetRandomByte
    and  $7F
    add  a, $08
    ld   [hl], a
    ld   hl, $C210
    add  hl, de
    call $280D ; GetRandomByte
    and  $3F
    add  a, $20
    ld   [hl], a
    ret
