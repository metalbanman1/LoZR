; Mix and match goal (patches/goal.py setMixGoal): each frame Link can act (MainLoop, multiworld.asm), count the goals
; done; with all of them (or any one: GOAL_MIX_ANY), open the egg or win right away (GOAL_MIX_WIN). Bit 7 of $D9AF
; (the room status of room $1AF, an unused D5 room): the egg was opened; bit 0: the bingo board was done
GoalMixCheck:
    ld   a, [$D9AF]
    bit  7, a
    ret  nz
    push bc
    ld   de, $0000          ; d: goals done, e: goals
#IF GOAL_MIX_INSTRUMENTS
    inc  e
    ld   hl, $DB65          ; the instruments
    ld   bc, $0800          ; b: 8 to look at, c: found
.instrument:
    ld   a, [hl+]
    and  $02
    jr   z, .notFound
    inc  c
.notFound:
    dec  b
    jr   nz, .instrument
    ld   a, c
    cp   GOAL_MIX_INSTRUMENTS
    jr   c, .instrumentsDone
    inc  d
.instrumentsDone:
#ENDIF
#IF GOAL_MIX_SEASHELLS
    inc  e
    ld   a, [$DB0F]         ; wSeashellsCount (BCD)
    cp   GOAL_MIX_SEASHELLS
    jr   c, .seashellsDone
    inc  d
.seashellsDone:
#ENDIF
#IF GOAL_MIX_TRIFORCE
    inc  e
    ld   a, [$D9AE]         ; triforce pieces (BCD, AddTriforcePiece)
    cp   GOAL_MIX_TRIFORCE
    jr   c, .triforceDone
    inc  d
.triforceDone:
#ENDIF
#IF GOAL_MIX_BINGO
    inc  e
    ld   a, [$D9AF]
    and  $01
    jr   z, .bingoDone
    inc  d
.bingoDone:
#ENDIF
    pop  bc
    ld   a, d
#IF GOAL_MIX_ANY
    and  a
    ret  z
#ELSE
    cp   e
    ret  nz
#ENDIF
#IF GOAL_MIX_WIN
    ; Won: the credits
    xor  a
    ld   [$DB96], a
    inc  a
    ld   [$DB95], a
    ret
#ELSE
    ; The egg opens (as the Ballad would), with the sound of a dungeon opening and a message
    ld   hl, $D9AF
    set  7, [hl]
    ld   hl, $D806
    set  4, [hl]
    ld   a, $23             ; JINGLE_DUNGEON_OPENED
    ldh  [$FFF2], a
    ld   hl, M"The Wind Fish's egg has opened!"
    ld   de, wCustomMessage
    call MessageCopyString
    ld   a, $C9
    jp   OpenDialogInTable0
#ENDIF
