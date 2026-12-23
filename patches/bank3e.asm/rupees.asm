; The rupees' colors (patches/rupees.py)

RupeeColors:
    ; every frame: the LoZR core draws the rupees in their own colors (command 14: this table)
    ldh  a, [$FF7E]
    cp   $5A
    ret  nz
    ld   hl, $DDB0              ; the core's parameters
    ld   a, LOW(RupeeColorTable)
    ld   [hl+], a
    ld   a, HIGH(RupeeColorTable)
    ld   [hl+], a
    ld   a, $3E
    ld   [hl+], a
    ld   [hl], RUPEE_COLORS
    ld   a, 14
    ldh  [$FF7F], a
    ret

RupeeColorTable:                ; tile, attributes, colors 1-3 (patches/rupees.py)
    ds   RUPEE_COLORS * 8
