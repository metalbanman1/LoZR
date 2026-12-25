; Wallets (patches/wallets.py): the code in bank $38, reached from bank $3E (wallet.asm WalletFar) by the jump
; table at the start. wWallet ($DB59, saved, unused by the game): 0 no wallet (holds 0), 1 small (99), 2 large (999),
; 3 tycoon (9999). Rupee counts of 1000 and more show as 4 narrow digits in 3 tiles of VRAM bank 1 ($F4-$F6, which nothing else uses:
; the enemy star has $D8-$E3, patches/enemydrops.py).

    jp   RupeesDigits       ; +0
    jp   RupeeCap           ; +3
    jp   RupeeTick          ; +6
    jp   DroppedRupeeRender ; +9
    jp   DroppedRupeePick   ; +12
    jp   MaxRupees          ; +15
    jp   WalletItemMessage  ; +18

wWallet         := $DB59
wRupeeHigh      := $DB5D    ; BCD
wRupeeLow       := $DB5E
wRupeeUpload    := $DEF5    ; bit 0: tiles $F4-$F5 to upload, bit 1: tile $F6 and the attributes, bit 2: back to 3 digits,
                            ; bit 7: the HUD shows 4 digits
wRupeeDigits    := $DEF6    ; 4 bytes: digit * 8 (thousands first)
RUPEE_TILE      := $F4
RUPEE_HUD       := $9C2A

; from RupeesNow (patches/bank3e.asm/chest.asm): the count went up, keep it in the wallet
RupeeCap:
    call WalletCap          ; de = cap (BCD)
    ld   a, [wRupeeHigh]
    cp   d
    jr   c, .ok
    jr   nz, .over
    ld   a, [wRupeeLow]
    cp   e
    jr   c, .ok
    ret  z
.over:
    ld   a, d
    ld   [wRupeeHigh], a
    ld   a, e
    ld   [wRupeeLow], a
    xor  a
    ld   [$DB8F], a         ; wAddRupeeBuffer
    ld   [$DB90], a
.ok:
    ret

; de = what the wallet holds (BCD)
WalletCap:
    ld   a, [wWallet]
    cp   $03
    jr   c, .level
    ld   a, $03
.level:
    add  a, a
    ld   e, a
    ld   d, $00
    ld   hl, WalletCaps
    add  hl, de
    ld   d, [hl]
    inc  hl
    ld   e, [hl]
    ret

WalletCaps:
    db   $00, $00, $00, $99, $09, $99, $99, $99

; replaces LoadRupeesDigits (02:62CE)
RupeesDigits:
    ld   a, [wRupeeHigh]
    cp   $10
    jr   nc, .four
    ; 3 digits, as the game draws them
    ld   a, [$D600]         ; wDrawCommandsSize
    ld   e, a
    ld   d, $00
    add  a, $06
    ld   [$D600], a
    ld   hl, $D601
    add  hl, de
    ld   a, HIGH(RUPEE_HUD)
    ldi  [hl], a
    ld   a, LOW(RUPEE_HUD)
    ldi  [hl], a
    ld   a, $02
    ldi  [hl], a
    ld   a, [wRupeeHigh]
    and  $0F
    add  a, $B0
    ldi  [hl], a
    ld   a, [wRupeeLow]
    swap a
    and  $0F
    add  a, $B0
    ldi  [hl], a
    ld   a, [wRupeeLow]
    and  $0F
    add  a, $B0
    ldi  [hl], a
    ld   [hl], $00
    ; the attributes go back to VRAM bank 0 (RupeeTick)
    ld   a, [wRupeeUpload]
    and  $80
    ret  z
    ld   a, $04
    ld   [wRupeeUpload], a
    ret
.four:
    ld   hl, wRupeeDigits
    ld   a, [wRupeeHigh]
    call .pair
    ld   a, [wRupeeLow]
    call .pair
    ld   a, $83
    ld   [wRupeeUpload], a
    ret
.pair:
    ld   c, a
    swap a
    and  $0F
    add  a, a
    add  a, a
    add  a, a
    ldi  [hl], a
    ld   a, c
    and  $0F
    add  a, a
    add  a, a
    add  a, a
    ldi  [hl], a
    ret

; every frame from UpdateRupeesCount while wRupeeUpload has work: the uploads, through the draw commands
; for VRAM bank 1 (wDrawCommandVRAM1, $DC90, run in the next vblank; it holds 47 bytes, so the tiles take 2 frames)
RupeeTick:
    ld   a, [$DC90]         ; wDrawCommandsVRAM1Size: used this frame already
    and  a
    ret  nz
    ld   a, [$D600]         ; wDrawCommandsSize
    cp   $C0
    ret  nc
    ld   hl, $DC91
    ld   a, [wRupeeUpload]
    bit  0, a
    jr   nz, .tiles
    bit  1, a
    jr   nz, .lastTile
    bit  2, a
    ret  z
    ; back to 3 digits: attributes of VRAM bank 0, and the game's digit tiles
    xor  a
    ld   [wRupeeUpload], a
    ld   c, $01
    call .attributes
    ld   [hl], $00
    ld   a, $06
    ld   [$DC90], a
    jp   RupeesDigits
.tiles:
    res  0, a
    ld   [wRupeeUpload], a
    ld   a, $8F
    ldi  [hl], a
    ld   a, $40              ; $8F40: tile $F4 (RUPEE_TILE)
    ldi  [hl], a
    ld   a, 32 - 1
    ldi  [hl], a
    ld   b, $00
    call ComposeTile
    ld   b, $01
    call ComposeTile
    ld   [hl], $00
    ld   a, 35
    ld   [$DC90], a
    ret
.lastTile:
    and  $80
    ld   [wRupeeUpload], a
    ld   a, $8F
    ldi  [hl], a
    ld   a, $60              ; $8F60: tile $F6
    ldi  [hl], a
    ld   a, 16 - 1
    ldi  [hl], a
    ld   b, $02
    call ComposeTile
    ld   c, $09             ; VRAM bank 1, palette 1
    call .attributes
    ld   [hl], $00
    ld   a, 19 + 6
    ld   [$DC90], a
    ; and the tile numbers
    ld   a, [$D600]
    ld   e, a
    ld   d, $00
    add  a, $06
    ld   [$D600], a
    ld   hl, $D601
    add  hl, de
    ld   a, HIGH(RUPEE_HUD)
    ldi  [hl], a
    ld   a, LOW(RUPEE_HUD)
    ldi  [hl], a
    ld   a, $02
    ldi  [hl], a
    ld   a, RUPEE_TILE
    ldi  [hl], a
    inc  a
    ldi  [hl], a
    inc  a
    ldi  [hl], a
    ld   [hl], $00
    ret
.attributes:
    ld   a, HIGH(RUPEE_HUD)
    ldi  [hl], a
    ld   a, LOW(RUPEE_HUD)
    ldi  [hl], a
    ld   a, $02
    ldi  [hl], a
    ld   a, c
    ldi  [hl], a
    ldi  [hl], a
    ldi  [hl], a
    ret

; Writes tile b (0-2) of the 4 narrow digits at hl (16 bytes). Digits are 5 pixels wide with a pixel between them:
; tile 0 = digit 0 and the left 2 pixels of digit 1, tile 1 = the rest of digit 1 and the left 4 pixels of digit 2,
; tile 2 = the rest of digit 2 and digit 3.
ComposeTile:
    ld   c, $00             ; row
.row:
    ld   a, b
    and  a
    jr   z, .tile0
    dec  a
    jr   z, .tile1
    ld   e, $02
    call DigitRow
    swap a
    and  $F0
    ld   d, a
    ld   e, $03
    call DigitRow
    srl  a
    srl  a
    jr   .write
.tile0:
    ld   e, $00
    call DigitRow
    ld   d, a
    ld   e, $01
    call DigitRow
    rlca
    rlca
    and  $03
    jr   .write
.tile1:
    ld   e, $01
    call DigitRow
    add  a, a
    add  a, a
    ld   d, a
    ld   e, $02
    call DigitRow
    swap a
    and  $0F
.write:
    or   d
    ldi  [hl], a            ; color 3: both bit planes
    ldi  [hl], a
    inc  c
    ld   a, c
    cp   $08
    jr   nz, .row
    ret

; a = row c of digit e (glyph in bits 7-3)
DigitRow:
    push hl
    push de
    ld   d, $00
    ld   hl, wRupeeDigits
    add  hl, de
    ld   a, [hl]
    add  a, c
    ld   e, a
    ld   hl, NarrowDigits
    add  hl, de
    ld   a, [hl]
    pop  de
    pop  hl
    ret

NarrowDigits:
    db $00, $70, $D8, $D8, $D8, $D8, $70, $00 ; 0
    db $00, $30, $70, $30, $30, $30, $30, $00 ; 1
    db $00, $70, $D8, $18, $30, $60, $F8, $00 ; 2
    db $00, $F0, $18, $70, $18, $18, $F0, $00 ; 3
    db $00, $38, $58, $98, $F8, $18, $18, $00 ; 4
    db $00, $F8, $C0, $F0, $18, $18, $F0, $00 ; 5
    db $00, $70, $C0, $F0, $D8, $D8, $70, $00 ; 6
    db $00, $F8, $18, $30, $30, $60, $60, $00 ; 7
    db $00, $70, $D8, $70, $D8, $D8, $70, $00 ; 8
    db $00, $70, $D8, $D8, $78, $18, $70, $00 ; 9

MaxRupees:
    call WalletCap
    ld   a, d
    ld   [wRupeeHigh], a
    ld   a, e
    ld   [wRupeeLow], a
    ld   a, $05             ; WAVE_SFX_RUPEE
    ldh  [$FFF3], a
    jp   RupeesDigits

; The message of items $72-$75 in wCustomMessage (BuildItemMessage, message.asm). The wallet says what it holds
; (after AddWallet).
WalletItemMessage:
    ldh  a, [$FFF1]
    cp   $72
    jr   nc, .new
    sub  $1B - 6            ; rupees $1B-$1F: messages 6-10
    jr   .message
.new:
    sub  $72
    jr   z, .wallet
    add  a, $02             ; $73-$75: messages 3-5
    jr   .message
.wallet:
    ld   a, [wWallet]
    and  a
    jr   z, .message
    dec  a
    cp   $03
    jr   c, .message
    ld   a, $02
.message:
    add  a, a
    ld   e, a
    ld   d, $00
    ld   hl, ItemMessages
    add  hl, de
    ldi  a, [hl]
    ld   h, [hl]
    ld   l, a
    ld   de, $C0A0          ; wCustomMessage
.copy:
    ldi  a, [hl]
    ld   [de], a
    inc  de
    cp   $FF
    jr   nz, .copy
    ret

ItemMessages:
    dw   M"You found the small wallet, now you can carry 99 rupees! How nice!"
    dw   M"You found the large wallet! Now you can carry 999 rupees! Amazing!"
    dw   M"You found the tycoon wallet! Now you can carry 9999 rupees! That's a lot of money!"
    dw   M"You got 1 rupee!"
    dw   M"You got 5 rupees!"
    dw   M"You found a chest full of rupees! You take as many as you can!"
    dw   M"You got 50 rupees!"     ; $1B
    dw   M"You got 20 rupees!"     ; $1C
    dw   M"You got 100 rupees!"    ; $1D
    dw   M"You got 200 rupees!"    ; $1E
    dw   M"You got 500 rupees!"    ; $1F

; draws a dropped rupee (03:60A4). Each one is worth 1, 5 or 20 (a roll the first time it shows, kept
; in wEntitiesPrivateState2Table as $A0 + n).
DroppedRupeeRender:
    ld   hl, $C2C0
    add  hl, bc
    ld   a, [hl]
    and  $FC
    cp   $A0
    jr   z, .rolled
    call $280D              ; GetRandomByte
    ld   e, $A0
    cp   $B8                ; 1 rupee: 72%
    jr   c, .roll
    inc  e
    cp   $F4                ; 5 rupees: 24%, 20 rupees: 4%
    jr   c, .roll
    inc  e
.roll:
    ld   [hl], e
.rolled:
    ld   a, [hl]
    and  $03
    add  a, a
    ld   e, a
    ld   d, $00
    ld   hl, DropRupeeSprites
    add  hl, de
    ld   d, h
    ld   e, l
    jp   $3C77              ; RenderActiveEntitySprite

DropRupeeSprites:           ; (their colors: patches/rupees.py)
    db   $46, $18           ; 1: green
    db   $46, $1B           ; 5: blue
    db   $46, $1A           ; 20: red
    db   $46, $18

; picking up a dropped rupee (03:64BF)
DroppedRupeePick:
    ld   hl, $C2C0
    add  hl, bc
    ld   a, [hl]
    ld   [hl], $00
    and  $03
    ld   e, a
    ld   d, $00
    ld   hl, DropRupeeValues
    add  hl, de
    ld   a, [hl]
    ld   hl, $DB90          ; wAddRupeeBufferLow
    add  a, [hl]
    ld   [hl], a
    ret  nc
    dec  hl
    inc  [hl]
    ret

DropRupeeValues:
    db   1, 5, 20, 1
