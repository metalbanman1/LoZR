; Layered hearts (patches/hearts.py): the bar's colours, the STAT interrupt. WRAM bank 4 from $DC00: HeartsTick
; (hearts.asm) copies this there.
;
; The game's handler (00:0388) comes to 00:03FC in the world and the inventory, with its registers saved and WRAM bank
; 1 on (c: the bank to put back). There 00:005B jumps to Entry with WRAM bank 4 on, b = wGameplayType, once HeartsTick
; put this here (STAT_ON = 4); the way back is 00:0043 (WRAM bank 1 on, then ret: the stack is in banked WRAM).
; No ROM bank is switched: the interrupt can come while the game reads a bank it switched to itself (LoadRoom).
;
; The bar is the window's first 16 lines, from T = WY (128 in the world, 0 in the inventory). It shows the hearts in
; colour sets 6 and 7 (blue and gold), so they go in for the bar and the room's own back after it:
;   line 145 (in the VBlank, after the game's handler copied its colours: it turns the interrupts on after that; line
;     144's interrupt can come first): the room's colours back if the bar's are still there, and SCX written again (the
;     LoZR core's per-room BG takes the room's colours then); for a bar at the top (T < 2) the bar's colours now.
; SAVE: the room's sets 6 and 7 as the game last copied them (hearts.py PalSave, after CopyPalettesToVRAM), not read
; from the hardware: the game can copy new ones in any line before the bar (a room change), and colours read in mode 3
; are $FF.
;   line T-2: the bar's colours, in the HBlanks of lines T-1 and T (the bar's first line only has colour 0). (From line
;     T-1's own interrupt the first came too late, a line on: the bar's first line had the room's colour 0.)
;   line T+14 (a bar higher than the world's), or 28 for a bar at the top: the room's back (in the inventory its sets
;     6 and 7 start lower, and it times a raster effect on line 16).
;   line 143 for the world's bar: the room's back after its last line, before the VBlank: the game's VBlank handler
;     writes SCX first thing, and the LoZR core takes the colours there (a long VBlank handler would otherwise leave
;     the bar's in the next frame's top lines until line 145's interrupt comes).

EXIT    := $0043

    db   $4C, $5A       ; (HeartsTick: the code is here. hearts.py puts a sum of the code in its place)

Entry:
    ld   a, b
    cp   $0B
    jr   z, .bar
    cp   $0C
    jr   z, .bar
    sub  $06            ; the save screen, the map: the room fades out first, with its bar, until all is white
    cp   $02
    jr   nc, .off
    ld   a, [BAR_ON]
    and  a
    jr   z, .off
    ld   a, [SAVE + 6]
    and  $1F
    cp   $1F
    jr   nz, .on
.off:
    xor  a
    ld   [BAR_ON], a
    ldh  a, [$FFFF]     ; elsewhere: off (HeartsTick turns it on again)
    and  $FD
    ldh  [$FFFF], a
    xor  a
    ldh  [$FF43], a     ; (what the game's handler does here)
    jp   EXIT
.bar:
    ld   a, 1
    ld   [BAR_ON], a
.on:
    ldh  a, [$FF40]     ; (the screen turned off since the interrupt came)
    bit  7, a
    jp   z, EXIT
    push bc
    call Stat
    pop  bc
    jp   EXIT

Stat:
    ldh  a, [$FF4A]
    ld   d, a           ; d = T
    ldh  a, [$FF45]
    ld   e, a           ; e = this interrupt's line
    cp   145
    jr   z, .vblank
    ld   a, [SWAPPED]
    and  a
    jr   nz, .back
    ; the bar's colours (line T-2, for T-1's HBlank)
    ld   a, d
    cp   130            ; (the bar out of sight)
    jr   nc, .atVBlank
    sub  2
    cp   e
    jr   nz, .atVBlank
.before:
    ldh  a, [$FF44]
    inc  a
    cp   d
    jr   c, .before
    call SwapIn
.end:
    ; the line to put the room's back: T+14, or 28 for a bar at the top; 145 for the world's (its last lines only
    ; have the hearts' tips)
    ld   a, d
    cp   2
    ld   a, 28
    jr   c, .setLine
    ld   a, d
    add  14
    cp   142
    jr   c, .setLine
    inc  a              ; the world's: after its last line (T+15), before the VBlank
    cp   144
    jr   nc, .atVBlank
.setLine:
    ldh  [$FF45], a
    ret
.atVBlank:
    ld   a, 145
    jr   .setLine

.back:
    ; the room's colours back, after this line
    call SwapOut
    ldh  a, [$FF44]     ; (this interrupt came late, past line 145: that line's work now)
    cp   145
    jr   c, .atVBlank

.vblank:
    call SwapOut
    call Fade
    ldh  a, [$FF43]     ; SCX again, as it is: the LoZR core takes the room's colours at SCX writes (per-room BG,
    ldh  [$FF43], a     ; command 8), and the game's VBlank handler wrote it while the bar's were in
    ld   a, d
    cp   2
    jr   nc, .lower
    call SwapIn         ; a bar at the top: now
    jr   .end
.lower:
    cp   130
    jr   nc, .atVBlank
    sub  2
    jr   .setLine

SwapIn:
    ; the bar's colours (from the next HBlank, or now in the VBlank)
    ld   a, 1
    ld   [SWAPPED], a
    ld   hl, HeartColors
    jp   Copy16

Fade:
    ; HeartColors, faded as the game's colours are. wTransitionSequenceCounter is 0 to 3 while the screen fades: how far,
    ; the room's black tells (SAVE: set 6, colour 3; white too: the screen between two fades). The game fades out by adding
    ; to each channel, and in from white with no channel under a level that goes down. Only when that changed. Keeps d.
    ld   hl, SAVE + 6
    ld   a, [hl+]
    ld   c, a
    and  $1F
    ld   b, a
    ld   a, [hl]
    or   $80
    and  c
    inc  a
    jr   z, .level
    ld   a, [$C16B]
    cp   4
    jr   c, .level
    ld   b, 0
.level:
    ld   hl, LEVEL
    ld   a, [hl]
    cp   b
    ret  z
    ld   [hl], b
    jr   nc, .colors
    set  7, b           ; lighter than before: out
.colors:
    push de
    ld   hl, HeartChannels
    ld   de, HeartColors
.color:
    ld   a, [hl+]       ; red
    call Channel
    ld   c, a
    ld   a, [hl+]       ; green
    call Channel
    rrca
    rrca
    rrca
    ld   [GREEN], a
    and  $E0
    or   c
    ld   [de], a
    inc  de
    ld   a, [hl+]       ; blue
    call Channel
    add  a, a
    add  a, a
    ld   c, a
    ld   a, [GREEN]
    and  $03
    or   c
    ld   [de], a
    inc  de
    ld   a, LOW(HeartColors + 16)
    cp   e
    jr   nz, .color
    pop  de
    ret

Channel:
    ; a, at the level b (bit 7: that much lighter, else that at least). Keeps b
    bit  7, b
    jr   z, .least
    add  a, b
    and  $7F
    cp   32
    ret  c
    ld   a, 31
    ret
.least:
    cp   b
    ret  nc
    ld   a, b
    ret

SwapOut:
    ; the room's colours back (SAVE), unless the game put its own since (then nothing). Carry: SAVE went back
    ld   a, [SWAPPED]
    and  a
    ret  z
    xor  a
    ld   [SWAPPED], a
    call WaitAccess
    ld   hl, HeartColors + 2
    ld   a, $32         ; set 6, colour 1
    ldh  [$FF68], a
    ldh  a, [$FF69]
    cp   [hl]
    jr   nz, .theirs
    inc  hl
    ld   a, $33
    ldh  [$FF68], a
    ldh  a, [$FF69]
    cp   [hl]
    jr   nz, .theirs
    ld   hl, SAVE
    call Copy16
    scf
    ret
.theirs:
    and  a
    ret

Copy16:
    ; hl -> colour sets 6 and 7: 10 bytes in an HBlank, 6 in the next (or all now, in the VBlank)
    call WaitAccess
    ld   a, $80 | $30
    ldh  [$FF68], a     ; BCPS: set 6, colour 0, then on
    ld   c, $69
    COPY10
    call WaitAccess
    COPY6
    ret

WaitAccess:
    ; the start of the next HBlank, or now in the VBlank (the colours can be read and written then)
    ldh  a, [$FF44]
    cp   144
    ret  nc
    ldh  a, [$FF41]
    and  $03
    cp   $03
    jr   nz, WaitAccess
.hblank:
    ldh  a, [$FF41]
    and  $03
    jr   nz, .hblank
    ret

HeartColors:
    ; set 6: blue, set 7: gold (colour 0 the bar's, 3 black, like the red hearts' set 2)
    dw   $47FF, BLUE_LIGHT, BLUE_DARK, $0000
    dw   $47FF, GOLD_LIGHT, GOLD_DARK, $0000
HeartChannels:          ; the same, red, green, blue
    db   HEART_CHANNELS
SAVE:
    ds   16
SWAPPED:
    db   $00
LEVEL:                  ; Fade: HeartColors are faded this far
    db   $00
GREEN:
    db   $00
BAR_ON:                 ; the bar is on the screen
    db   $00
