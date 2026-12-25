; Layered hearts (patches/hearts.py), bank $36 from $7300.
;
; The blue (or purple) mail gives a blue heart on top of each heart container, and the Guardian Acorn gold ones on
; top of those. Hits take the gold first, then the blue, then the red; healing fills the red, then the blue (with
; the mail on). In the bar a heart shows its top layer: gold, blue or red (a part of one, a half heart).
;
; The bar can only use the colour sets the room loads, so the STAT interrupt puts blue and gold in sets 6 and 7 as
; the screen reaches the bar, and the room's own back after it (heartsstat.asm, in WRAM bank 4: HeartsTick copies it).

BLUE        := $DA79    ; blue hearts in 1/8 heart (room $279's status: saved); bit 7: the bar's colours to draw again
GOLD        := $D9ED    ; gold hearts (bits 0-6, room $1ED's status); bit 7: the mail's blue hearts were filled once
wHealth     := $DB5A
wMaxHearts  := $DB5B
wTunicType  := $DC0F    ; 0 green, 1 red, 2 blue (or purple): bit 1, the blue hearts
wTunics     := $DB6D    ; bit 0 red mail, bit 1 blue; bit 3 purple (both), bit 4 the red's power (PurpleMail)
wPowerUp    := $D47C    ; 2: the Guardian Acorn
wPowerUpHits := $D47A   ; the acorn: $80 once its gold hearts are given
wAddHealth  := $DB93
wSubHealth  := $DB94
wDrawSize   := $D600
wDrawCmd    := $D601
wAttrSize   := $DC90
wAttrCmd    := $DC91
LINK_PAL    := $DBAB    ; the palette Link is drawn in (00:1D8C and 00:1DD2 read it; patches/traps.py too)
PAL_RED     := $02
PAL_BLUE    := $06
PAL_GOLD    := $07

    jp   HeartsTick     ; $7C00 (bank $3E HeartsTickFar)
    jp   HeartsDraw     ; $7C03 (bank $3E HeartsDrawFar)

MaxUnits:
    ; a = the heart containers (up to 14) in 1/8 hearts
    ld   a, [wMaxHearts]
    cp   15
    jr   c, .ok
    ld   a, 14
.ok:
    add  a
    add  a
    add  a
    ret

HeartsTick:
    ; UpdateHealth (02:6342): a health tick, every other frame. Out: e = 1 when the health ran out.
    call PurpleMail
    call StatCode
    call SplitColors
    ; Every frame: the STAT interrupt on (the bar's colours)
    ldh  a, [$FFFF]
    or   $02
    ldh  [$FFFF], a
    ; the blue mail: its hearts full the first time
    ld   hl, GOLD
    bit  7, [hl]
    jr   nz, .mailDone
    ld   a, [wTunics]
    and  $02
    jr   z, .mailDone
    set  7, [hl]
    call MaxUnits
    ld   hl, BLUE
    or   $80            ; (and the bar drawn again)
    ld   [hl], a
.mailDone:
    ; the acorn: gold hearts full when it is picked up, none when it is over
    ld   hl, GOLD
    ld   a, [wPowerUp]
    cp   $02
    jr   nz, .noAcorn
    ld   a, [wPowerUpHits]
    and  a
    jr   nz, .acornDone
    ld   a, $80
    ld   [wPowerUpHits], a
    call MaxUnits
    ld   b, a
    ld   a, [hl]
    and  $80
    or   b
    ld   [hl], a
    jr   .redraw
.noAcorn:
    ld   a, [hl]
    and  $7F
    jr   z, .acornDone
    ld   a, [hl]
    and  $80
    ld   [hl], a
.redraw:
    ld   hl, BLUE
    set  7, [hl]
.acornDone:
    ld   a, [BLUE]
    bit  7, a
    call nz, HeartsDraw

    ; the game's health tick: odd frames, the draw commands empty
    ld   e, $00
    ldh  a, [$FFE7]     ; hFrameCounter
    and  $01
    ret  z
    ld   a, [wDrawSize]
    and  a
    ret  nz
    ld   a, [wAddHealth]
    and  a
    jr   z, .reduce
    dec  a
    ld   [wAddHealth], a
    call MaxUnits
    ld   d, a
    ld   a, [wHealth]
    cp   d
    jr   nz, .addRed
    ; the red full: then the blue (with the blue or purple mail on)
    ld   a, [wTunicType]
    and  $02
    jr   z, .addDone
    ld   hl, BLUE
    ld   a, [hl]
    and  $7F
    cp   d
    jr   nc, .addDone
    inc  [hl]
    inc  a
    jr   .pickup
.addDone:
    xor  a
    ld   [wAddHealth], a
    jr   .reduce
.addRed:
    inc  a
    ld   [wHealth], a
.pickup:
    and  $07
    cp   $06
    jr   nz, .addDraw
    ld   a, $06         ; WAVE_SFX_HEART_PICKED_UP
    ldh  [$FFF3], a
.addDraw:
    call HeartsDraw
    ld   e, $00
    ret

.reduce:
    ld   a, [wSubHealth]
    and  a
    ret  z
    dec  a
    ld   [wSubHealth], a
    ; the gold first (the acorn), then the blue (the mail on), then the red
    ld   a, [wPowerUp]
    cp   $02
    jr   nz, .blue
    ld   hl, GOLD
    ld   a, [hl]
    and  $7F
    jr   z, .blue
    dec  [hl]
    dec  a
    call z, AcornOver
    jr   .subDraw
.blue:
    ld   a, [wTunicType]
    and  $02
    jr   z, .red
    ld   hl, BLUE
    ld   a, [hl]
    and  $7F
    jr   z, .red
    dec  [hl]
    jr   .subDraw
.red:
    ld   hl, wHealth
    ld   a, [hl]
    and  a
    jr   z, .subDraw
    dec  [hl]
.subDraw:
    call HeartsDraw
    ld   e, $00
    ld   a, [wHealth]
    and  a
    ret  nz
    inc  e              ; the health ran out (02:63A3)
    ret

AcornOver:
    ; the gold hearts are gone: the acorn is over, its music too (as 03:6DCA after 3 hits)
    xor  a
    ld   [wPowerUp], a
    ld   a, [$C1BE]     ; wInBossBattle
    and  a
    ret  nz
    ldh  a, [$FFB0]     ; hDefaultMusicTrack
    cp   $22            ; MUSIC_OWL
    jr   z, .owl
    ld   [$D368], a     ; wMusicTrackToPlay
.owl:
    ldh  [$FFBF], a     ; hNextDefaultMusicTrack
    ret

HeartsDraw:
    ; LoadHeartsCount (02:6414): the hearts (VRAM bank 0) and their colour sets (VRAM bank 1)
    ; Back in the world from the map or the save screen: the STAT interrupt on again now (off there: heartsstat.asm), not when
    ; the fade is over and the health ticks again
    ld   a, [$DB95]     ; wGameplayType
    cp   $0B
    jr   nz, .statDone
    ldh  a, [$FF95]     ; STAT_ON: its code is there
    and  a
    jr   z, .statDone
    ldh  a, [$FFFF]
    or   $02
    ldh  [$FFFF], a
.statDone:
    call Layers

    ; the tiles: two rows of 7 ($9C0D, $9C2D), as LoadHeartsCount
    ld   a, [wDrawSize]
    ld   e, a
    ld   d, $00
    add  $14
    ld   [wDrawSize], a
    ld   hl, wDrawCmd
    add  hl, de
    call RowHeader0
    ld   c, $00
    call TileRow
    call RowHeader1
    ld   c, $07
    call TileRow
    ld   [hl], $00

    ; the colour sets, unless the buffer is full (then the next frame)
    ld   hl, BLUE
    res  7, [hl]
    ld   a, [wAttrSize]
    cp   $2F - $15
    jr   c, .attrRoom
    set  7, [hl]
    ret
.attrRoom:
    ld   e, a
    ld   d, $00
    add  $14
    ld   [wAttrSize], a
    ld   hl, wAttrCmd
    add  hl, de
    call RowHeader0
    ld   c, $00
    call AttrRow
    call RowHeader1
    ld   c, $07
    call AttrRow
    ld   [hl], $00
    ret

Layers:
    ; the layers in half hearts: the red (hMultiPurpose0), the blue (1), the gold (2)
    ld   a, [wHealth]
    call HalfCount
    ldh  [$FFD7], a
    ld   b, $00
    ld   a, [wTunicType]
    and  $02
    jr   z, .noBlue
    ld   a, [BLUE]
    and  $7F
    call HalfCount
    ld   b, a
.noBlue:
    ld   a, b
    ldh  [$FFD8], a
    ld   b, $00
    ld   a, [wPowerUp]
    cp   $02
    jr   nz, .noGold
    ld   a, [GOLD]
    and  $7F
    call HalfCount
    ld   b, a
.noGold:
    ld   a, b
    ldh  [$FFD9], a
    ret

RowHeader0:
    ld   a, $9C
    ld   [hl+], a
    ld   a, $0D
    ld   [hl+], a
    ld   a, $06
    ld   [hl+], a
    ret

RowHeader1:
    ld   a, $9C
    ld   [hl+], a
    ld   a, $2D
    ld   [hl+], a
    ld   a, $06
    ld   [hl+], a
    ret

HalfCount:
    ; a (1/8 hearts) -> half hearts: 2 for each full heart, 1 for a part of one
    ld   b, a
    srl  a
    srl  a
    and  $FE
    ld   c, a
    ld   a, b
    and  $07
    ld   a, c
    ret  z
    inc  a
    ret

TopLayer:
    ; c = a half heart -> a = its top layer: 3 gold, 2 blue, 1 red, 0 none (a layer of n halves covers 0 to n-1)
    ldh  a, [$FFD9]
    ld   b, a
    ld   a, c
    cp   b
    ld   a, $03
    ret  c
    ldh  a, [$FFD8]
    ld   b, a
    ld   a, c
    cp   b
    ld   a, $02
    ret  c
    ldh  a, [$FFD7]
    ld   b, a
    ld   a, c
    cp   b
    ld   a, $01
    ret  c
    xor  a
    ret

HeartLook:
    ; c = a heart -> d = its tile, e = its colour set
    ld   a, [wMaxHearts]
    cp   c
    jr   z, .none
    jr   c, .none
    push bc
    sla  c              ; its left half
    call TopLayer
    ld   d, a
    inc  c              ; its right half
    call TopLayer
    pop  bc
    ld   e, $00
    cp   d
    jr   z, .whole
    ; a part of one: a half heart, or with the LoZR core and a layer behind the full heart, its right half in that
    ; layer's colours (attribute bit 4: SplitColors)
    and  a
    jr   z, .half
    ldh  a, [$FF7E]
    cp   $5A
    jr   nz, .half
    ld   e, $10
    ld   a, d
    ld   d, $A9
    jr   .palette
.half:
    ld   a, d
    ld   d, $CE
    jr   .palette
.whole:
    and  a
    jr   z, .empty
    ld   d, $A9         ; a full heart
.palette:
    ; a = the layer -> its colour set, with e
    cp   $02
    jr   c, .red
    jr   z, .blue
    ld   a, PAL_GOLD
    jr   .set
.blue:
    ld   a, PAL_BLUE
    jr   .set
.red:
    ld   a, PAL_RED
.set:
    or   e
    ld   e, a
    ret
.empty:
    ld   d, $CD
    ld   e, PAL_RED
    ret
.none:
    ld   d, $7F
    ld   e, PAL_RED
    ret

TileRow:
    ; 7 hearts from c, their tiles at hl
    ld   b, $07
.loop:
    push de
    call HeartLook
    ld   a, d
    pop  de
    ld   [hl+], a
    inc  c
    dec  b
    jr   nz, .loop
    ret

AttrRow:
    ld   b, $07
.loop:
    push de
    call HeartLook
    ld   a, e
    pop  de
    ld   [hl+], a
    inc  c
    dec  b
    jr   nz, .loop
    ret

PurpleMail:
    ; The purple mail: with both mails they are one, worn for good (CycleTunic keeps it): the blue tunic (2) with bit 3
    ; of wTunics. Bit 4 of wTunics is the red mail's power (red or purple: bank 3 reads it for the sword). Link is drawn
    ; in LINK_PAL's palette (00:1D8C, 00:1DD2): the blue one, with attribute bit 4 for purple, which the LoZR core draws
    ; in its colour set 8 (other emulators and the hardware ignore the bit: blue).
    ld   hl, wTunics
    res  3, [hl]
    ld   a, [hl]
    and  $03
    cp   $03
    jr   nz, .power
    set  3, [hl]
    ld   a, $02
    ld   [wTunicType], a
.power:
    res  4, [hl]
    ld   a, [wTunicType]
    cp   $01
    jr   z, .redPower
    bit  3, [hl]
    jr   z, .linkPal
.redPower:
    set  4, [hl]
.linkPal:
LINK_PAL_OWN
    ld   a, [LINK_PAL]
    and  $EF
    cp   $03                ; (the blue tunic's: not a trap's or a forced one)
    jr   nz, .pal
    bit  3, [hl]
    jr   z, .pal
    or   $10
.pal:
    ld   [LINK_PAL], a
    ; the core: colour set 8 purple, or off
    ldh  a, [$FF7E]
    cp   $5A
    ret  nz
    ld   de, PurpleColors
    bit  3, [hl]
    jr   nz, .colors
    ld   de, NoColors
.colors:
    ld   hl, $DDB0          ; the core's parameters
    ld   b, $08
.copy:
    ld   a, [de]
    inc  de
    ld   [hl+], a
    dec  b
    jr   nz, .copy
    ld   a, 11              ; object colour set 8
    ldh  [$FF7F], a
    ret

PurpleColors:
    dw   $7FFF, $0000, PURPLE, $46FF
NoColors:
    dw   $0000, $0000, $0000, $0000

SplitColors:
    ; the LoZR core (command 12): a heart with attribute bit 4 (HeartLook) draws its right half in the layer behind:
    ; red behind blue, and behind the gold the blue or the red
    ldh  a, [$FF7E]
    cp   $5A
    ret  nz
    call Layers
    ld   b, PAL_GOLD    ; (none: its own)
    ldh  a, [$FFD9]
    bit  0, a
    jr   z, .send       ; (the gold in whole hearts)
    ld   c, a           ; the half after the gold's last
    ld   b, PAL_BLUE
    ldh  a, [$FFD8]
    cp   c
    jr   z, .red
    jr   nc, .send
.red:
    ld   b, PAL_RED
.send:
    ld   hl, $DDB0      ; the core's parameters
    ld   a, $FF
    ld   c, 6
.others:
    ld   [hl+], a
    dec  c
    jr   nz, .others
    ld   a, PAL_RED     ; set 6 (blue): the red
    ld   [hl+], a
    ld   [hl], b        ; set 7 (gold)
    ld   a, 12
    ldh  [$FF7F], a
    ret

StatCode:
    ; the STAT interrupt's code (heartsstat.asm) at STAT_BANK:STAT_ADDR, unless it is there (its first two bytes:
    ; this version's, hearts.py)
    ldh  a, [$FF70]
    push af
    di
    ld   a, STAT_BANK
    ldh  [$FF70], a
    ld   hl, STAT_ADDR
    ld   a, [hl+]
    cp   STAT_SIGN_LO
    jr   nz, .copy
    ld   a, [hl]
    cp   STAT_SIGN_HI
    jr   z, .done
.copy:
    ld   hl, StatImage
    ld   de, STAT_ADDR
    ld   bc, StatImageEnd - StatImage
.loop:
    ld   a, [hl+]
    ld   [de], a
    inc  de
    dec  bc
    ld   a, b
    or   c
    jr   nz, .loop
    ld   a, $01
    ldh  [$FF70], a
    ld   hl, $DDD1      ; wPaletteDataFlags: the game copies its BG colours again (PalSave: the bar's SAVE)
    set  0, [hl]
.done:
    ld   a, $01         ; (the stack is in WRAM bank 1, where the game is here)
    ldh  [$FF70], a
    pop  af
    ldh  [$FF70], a
    ld   a, STAT_BANK
    ldh  [$FF95], a     ; STAT_ON: 00:005B goes there
    ei
    ret

StatImage:
STAT_IMAGE
StatImageEnd:
