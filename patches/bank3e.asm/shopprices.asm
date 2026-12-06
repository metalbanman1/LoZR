; Random shop prices (patches/shop.py setShopPrices).
; The two key items of a shop (shop items 1 and 5) get a price per shop room from ShopPriceTable;
; everything else keeps the shop's own prices (copied from bank 4 into VanillaShopPrices).
; The shop code in bank 4 passes the item in $FFD7, and a draw command buffer in $FFD8/$FFD9.

; in: a = shop item. out: carry set and hl -> [BCD high, BCD low, binary high, binary low]
; when the item has a price in ShopPriceTable for this room.
ShopFindPrice:
    cp   $01
    jr   z, .slot0
    cp   $05
    jr   z, .slot1
    and  a
    ret
.slot0:
    ld   e, $01
    jr   .find
.slot1:
    ld   e, $05
.find:
    ld   hl, ShopPriceTable
.loop:
    ld   a, [hl]
    and  a
    ret  z
    ldh  a, [$FFF6] ; hMapRoom
    cp   [hl]
    jr   z, .found
    ld   a, l
    add  a, $09
    ld   l, a
    jr   nc, .loop
    inc  h
    jr   .loop
.found:
    ld   d, $00
    add  hl, de
    scf
    ret

; in: a = shop item. out: hl -> its price in VanillaShopPrices (BCD high; +9 BCD low, +18 binary high, +27 binary low)
ShopVanillaPrice:
    ld   e, a
    ld   d, $00
    ld   hl, VanillaShopPrices
    add  hl, de
    ret

; rst 8 $1A: the price of the item in $FFD7 as BCD in de (to compare with the rupee count)
ShopPriceBCD:
    ldh  a, [$FFD7]
    call ShopFindPrice
    jr   nc, .vanilla
    ld   d, [hl]
    inc  hl
    ld   e, [hl]
    ret
.vanilla:
    ldh  a, [$FFD7]
    call ShopVanillaPrice
    ld   d, [hl]
    ld   a, $09
    call AddAToHL
    ld   e, [hl]
    ret

; rst 8 $1B: take the price of the item in $FFD7 from the rupees
ShopPriceSubtract:
    ldh  a, [$FFD7]
    call ShopFindPrice
    jr   nc, .vanilla
    inc  hl
    inc  hl
    ld   d, [hl]
    inc  hl
    ld   e, [hl]
    jr   .subtract
.vanilla:
    ldh  a, [$FFD7]
    call ShopVanillaPrice
    ld   a, $12
    call AddAToHL
    ld   d, [hl]
    ld   a, $09
    call AddAToHL
    ld   e, [hl]
.subtract:
    ld   a, [$DB92] ; wSubstractRupeeBufferLow
    add  a, e
    ld   [$DB92], a
    ld   a, [$DB91] ; wSubstractRupeeBufferHigh
    adc  a, d
    ld   [$DB91], a
    ret

; rst 8 $1C: add the draw command of the item in $FFD7 (its price under it) at the buffer in $FFD8/$FFD9.
; Returns de at the end of the buffer, like the shop's own code.
ShopDrawItem:
    ldh  a, [$FFD7]
    dec  a
    ld   l, a
    add  a, a
    add  a, a
    add  a, a
    add  a, l
    add  a, l
    add  a, l
    ld   e, a
    ld   d, $00
    ld   hl, ShopDrawTable
    add  hl, de
    ldh  a, [$FFD8]
    ld   e, a
    ldh  a, [$FFD9]
    ld   d, a
    push bc
    ld   c, $0B
.copy:
    ldi  a, [hl]
    ld   [de], a
    inc  de
    dec  c
    jr   nz, .copy
    pop  bc
    xor  a
    ld   [de], a
    push de
    ldh  a, [$FFD7]
    call ShopFindPrice
    jr   nc, .done
    ld   a, [hl+]
    ld   d, a
    ld   e, [hl]
    ldh  a, [$FFD8]
    add  a, $03
    ld   l, a
    ldh  a, [$FFD9]
    adc  a, $00
    ld   h, a
    ; 3 blank tiles ($7F), then the digits ($B0-$B9) without leading zeros
    ld   a, $7F
    ld   [hl+], a
    ld   [hl+], a
    ld   [hl], a
    dec  hl
    dec  hl
    ld   a, d
    and  a
    jr   z, .noHundreds
    add  a, $B0
    ld   [hl+], a
    ld   a, e
    swap a
    and  $0F
    add  a, $B0
    ld   [hl+], a
    jr   .ones
.noHundreds:
    ld   a, e
    swap a
    and  $0F
    jr   z, .ones
    add  a, $B0
    ld   [hl+], a
.ones:
    ld   a, e
    and  $0F
    add  a, $B0
    ld   [hl], a
.done:
    pop  de
    ret

; The price of the item in $FFD7 as text at de (for the shopsanity messages)
ShopMessagePrice:
    push bc
    push de
    ldh  a, [$FFD7]
    call ShopFindPrice
    jr   nc, .vanilla
    ld   a, [hl+]
    ld   d, a
    ld   e, [hl]
    jr   .write
.vanilla:
    ldh  a, [$FFD7]
    call ShopVanillaPrice
    ld   d, [hl]
    ld   a, $09
    call AddAToHL
    ld   e, [hl]
.write:
    ld   b, d
    ld   c, e
    pop  de
    push de
    ; Always 3 characters (the Buy / No Way choices must stay in place): digits, then spaces
    ld   a, $20
    ld   [de], a
    inc  de
    ld   [de], a
    inc  de
    ld   [de], a
    pop  de
    push de
    ld   a, b
    and  a
    jr   z, .noHundreds
    add  a, $30
    ld   [de], a
    inc  de
    ld   a, c
    swap a
    and  $0F
    add  a, $30
    ld   [de], a
    inc  de
    jr   .ones
.noHundreds:
    ld   a, c
    swap a
    and  $0F
    jr   z, .ones
    add  a, $30
    ld   [de], a
    inc  de
.ones:
    ld   a, c
    and  $0F
    add  a, $30
    ld   [de], a
    pop  de
    inc  de
    inc  de
    inc  de
    ld   a, $FF
    ld   [de], a
    pop  bc
    ret

ShopMessageOnly:
    db   "Only ", $FF
ShopMessageBuy:
    db   " Rupees?    Buy  No Way", $FF

AddAToHL:
    add  a, l
    ld   l, a
    ret  nc
    inc  h
    ret

ShopPriceMarker:
    db   "SHOPPRICES"
; room (low byte, $00 ends the table), then for the 2 key items: BCD high, BCD low, binary high, binary low
ShopPriceTable:
    ds   9 * 9 + 1
VanillaShopPrices:
    ds   37
ShopDrawTable:
    ds   66
