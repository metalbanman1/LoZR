; Mix and match goal (goalmix.asm GoalMixCheck), in bank GOAL_MIX_BANK (patches/banks.py): count the goals done
GoalMixCount:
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
    ret
