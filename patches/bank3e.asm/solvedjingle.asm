SolvedJingleMain:
    ; MarkTriggerAsResolved (00:0C71, patches/core.py quietSolvedRooms): a room's trigger met again when Link comes
    ; back plays no jingle: its event was done before (a chest, key or stairs shown), or it is a kill-all trigger and
    ; nothing died this visit (its enemies were dead already; the game resets wKillCount and wEnemyWasKilled on
    ; entering a room). Else the game's own rule: the jingle unless wC19D.
    ldh  a, [$FFF8]         ; hRoomStatus: the event done before
    and  $10
    ret  nz
    ld   a, [$C18E]         ; wRoomEvent: a kill-all trigger
    and  $1F
    dec  a
    jr   nz, .own
    ld   a, [$DBB5]         ; wKillCount: the room's enemies killed this visit
    and  a
    jr   nz, .own
    ld   a, [$C113]         ; wEnemyWasKilled: any enemy (and the ones it split into)
    and  a
    ret  z
.own:
    ld   a, [$C19D]         ; the game's own reason (wC19D)
    and  a
    ret  nz
    ld   a, $02             ; JINGLE_PUZZLE_SOLVED
    ldh  [$FFF2], a         ; hJingle
    ret
