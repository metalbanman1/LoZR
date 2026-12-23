; Pause screen additions, in a bank of their own (patches/banks.py PAUSE_SCREEN; patches/pausescreen.py). The sheets
; INSTRUMENT_SHEET and NUMBER_SHEET are at the end of the bank.

        jp   LeafCount          ; $4000: PauseLeaf (main.asm, bank $3E's jump table)
        jp   InstrumentTiles    ; $4003: CopySirenInstrumentTiles (00:0C3A), from the vblank
    jp   PaletteSnapshot        ; $4006

LeafCount:
        ; From 20:5AD1 outside dungeons: the golden leaves. The game draws
        ; their count at $9CD3 (the draw command's tile at $D632); LADXR moved the leaves to wGoldenLeaves and their
        ; slot to its left now holds the slime key, so the count got a leaf of its own: at $9CB3, above it. With the
        ; "1 golden leaf" setting (4 leaves at the start) the count says nothing: the leaf alone, in its place, once
        ; the last leaf is found. $FF: given to Richard.
        ld   a, [wGoldenLeaves]
        and  a
        ret  z
        cp   $06
        ret  nc
#IF LEAF_ICON
#IF START_GOLDEN_LEAVES
        cp   $05
        ret  c
        ld   a, LEAF_TILE
        ld   [$D632], a
        jr   LeafColour
#ELSE
        add  $B0                ; the digit tiles
        ld   [$D632], a
        ; the leaf: one more draw command at the end of the list ($D633 on, which ends in a 0), then its colour
        ld   hl, $D633
.scan:
        ld   a, [hl+]           ; destination high byte, or the end
        and  a
        jr   z, .end
        inc  hl                 ; destination low byte
        ld   a, [hl+]           ; length - 1 (bits 0-5) and mode (bit 6: fill, one byte)
        bit  6, a
        jr   z, .copy
        inc  hl
        jr   .scan
.copy:
        and  $3F
        inc  a
        add  a, l
        ld   l, a
        jr   nc, .scan
        inc  h
        jr   .scan
.end:
        dec  hl
        ld   a, $9C
        ld   [hl+], a
        ld   a, $B3
        ld   [hl+], a
        xor  a
        ld   [hl+], a
        ld   a, LEAF_TILE
        ld   [hl+], a
        xor  a
        ld   [hl], a
#ENDIF
LeafColour:
        ; gold (BG palette 6) at $9CB3 and $9CD3 (the digits look the same in it): one more attribute command in the
        ; VRAM bank 1 commands ($1E bytes of the game's outside dungeons, room for 47)
        ld   hl, $DC90          ; wDrawCommandsVRAM1Size
        ld   a, [hl]
        ld   e, a
        add  a, $04
        ld   [hl+], a
        ld   d, $00
        add  hl, de
        ld   a, $9C
        ld   [hl+], a
        ld   a, $B3
        ld   [hl+], a
        ld   a, $C1             ; fill a column: 2 cells
        ld   [hl+], a
        ld   a, $06
        ld   [hl+], a
        xor  a
        ld   [hl], a
        ret
#ELSE
        ; no free tile for the leaf (a graphics pack took it): just the count
        add  $B0
        ld   [$D632], a
        ret
#ENDIF

InstrumentTiles:
        ; A stage of the instrument pictures (01:6C77): de = $8D00 + stage * $40 (tiles $D0-$EF; stages 0-3 hold the
        ; top halves of instruments 0-7, two a stage, 4-7 their bottom halves), 64 bytes. Each half (32 bytes) comes
        ; from the instrument sheet, or the number sheet if the instrument is missing. In the vblank: a, bc, de, hl.
        ld   a, d
        sub  $8D
        add  a, a
        add  a, a
        add  a, a
        ld   b, a
        ld   a, e
        rlca
        rlca
        rlca
        and  $07
        add  a, b
        ld   b, a               ; the half: 0-15 (instrument: its low 3 bits)
        ld   c, $02
.half:
        ld   a, b
        and  $07
        add  a, $65             ; wHasInstrument1 + instrument (bit 1: has it)
        ld   l, a
        ld   h, $DB
        bit  1, [hl]
        ld   hl, NUMBER_SHEET
        jr   z, .sheet
        ld   hl, INSTRUMENT_SHEET
.sheet:
        push bc
        ld   a, b
        swap a                  ; half * 16
        ld   c, a
        ld   b, $00
        add  hl, bc
        add  hl, bc             ; + half * 32
        ld   b, 32
.copy:
        ld   a, [hl+]
        ld   [de], a
        inc  de
        dec  b
        jr   nz, .copy
        pop  bc
        inc  b
        dec  c
        jr   nz, .half
        ret

; The menus, the map and the save screen keep the room's colours in WRAM bank 3 while they are open, to put them back
; after (patches/core.py paletteSnapshots). Interrupts are off. The sprites' come from bank 2, the copy the game's fades
; go to: the ones on the screen can be borrowed for a moment (the enemies' glow, Link's tint)
PaletteSnapshot:
    ld   hl, $DC10              ; wBGPal1, then wObjPal1 ($DC50)
    ld   c, $80
.loop:
    ld   a, l
    cp   $50
    sbc  a, a
    add  a, $02                 ; background: WRAM bank 1, sprites: 2
    ldh  [$FF70], a             ; (no stack use: it is in bank 1)
    ld   b, [hl]
    ld   a, $03
    ldh  [$FF70], a
    ld   [hl], b
    inc  hl
    dec  c
    jr   nz, .loop
    ld   a, $01
    ldh  [$FF70], a
    ret
