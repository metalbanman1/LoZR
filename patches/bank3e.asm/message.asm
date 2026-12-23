BuildItemMessage:
    ; (bc is kept: the item message handlers' callers keep their entity's index in it)
    push bc
    call BuildItemMessageGo
    pop  bc
    ret
BuildItemMessageGo:
    ldh  a, [$FFF1]
    cp   $72 ; wallets.asm: the wallet says what it holds
    jr   c, .notWallet
    cp   $76
    jp   c, WalletItemMessageFar
.notWallet:
#IF TRAPS
    cp   $68 ; the rupoors say what they took
    jp   z, RupoorMessageFar
    cp   $77
    jr   c, .notRupoor
    cp   $7F
    jp   c, RupoorMessageFar
.notRupoor:
#ENDIF
#IF WALLETS
    cp   $1B ; the rupees say how many, in the same words
    jr   c, .notRupees
    cp   $20
    jp   c, WalletItemMessageFar
.notRupees:
#ENDIF

    call ItemNameFar ; its name
    ldh  a, [$FFF1]
    cp   $71 ; triforce piece: add the count, as "7 of 20"
    ret  nz
    ld   a, $20
    ld   [de], a
    inc  de
    ld   a, [$D9AE] ; triforce pieces (BCD), in the room status of room $1AE (an unused D5 room)
    ld   c, a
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
    inc  de
    ld   hl, TriforcePiecesNeeded
    jp   MessageCopyString

TriforcePiecesNeeded:
    db   " of 20", $FF

ShopItemPresentationDialogs:
    db $30 ; Item 1
    db $31 ; 3 hearts
    db $32 ; Shield
    db $33 ; 10 bombs
    db $2C ; Item 2
    db $2D ; 10 arrows

OverrideShopMessage:
    ld   a, [wItemPickedUpInShop]
    dec  a
    jr   z, DoShopMessage1
    cp   4
    jr   z, DoShopMessage2
    ld   e, a
    ld   d, b
    ld   hl, ShopItemPresentationDialogs
    add  hl, de
    ld   a, [hl]
    call OpenDialogInTable0
    ret

DoShopMessage1:
    call GetRoomItem
    ldh  a, [$FFF1]
    call ShopItemNameFar
    call MessagePad
    ld   hl, ShopMessageOnly
    call MessageCopyString
    ld   a, $01
    ldh  [$FFD7], a
    call ShopMessagePrice
    ld   hl, ShopMessageBuy
    call MessageCopyString
    ld   a, $FE
    ld   [de], a
    ld   a, $C9
    call OpenDialogInTable0
    ret

DoShopMessage2:
    ld   d, $02
    ldh  a, [hMapRoom]
    ld   e, a
    call $29ED ; Get chest item (in A)
    call ShopItemNameFar
    call MessagePad
    ld   hl, ShopMessageOnly
    call MessageCopyString
    ld   a, $05
    ldh  [$FFD7], a
    call ShopMessagePrice
    ld   hl, ShopMessageBuy
    call MessageCopyString
    ld   a, $FE
    ld   [de], a
    ld   a, $C9
    call OpenDialogInTable0
    ret

MessagePad:
    jr .start
.loop:
    ld   a, $20
    ld   [de], a
    inc  de
    ld   a, $ff
    ld   [de], a
.start:
    ld   a, e
    and  $0F
    jr   nz, .loop
    ret

MessageCopyString:
.loop:
    ldi  a, [hl]
    ld   [de], a
    cp   $ff
    ret  z
    inc  de
    jr   .loop

MessageAddSpace:
    ld   a, $20
    ld   [de], a
    inc  de
    ld   a, $ff
    ld   [de], a
    ret

ItemNameFar:
    ; a = an item: its name into wCustomMessage, de = its end (the $FF). The names are in their own bank
    ; (itemnames.asm: c = the item, b = 0 its name, 1 its shop name). bc is kept: callers like Tarin's gift keep
    ; their entity's index in it
    ld   e, $00
    jr   ItemNameGo
ShopItemNameFar:
    ; a = an item: its shop name, as ItemNameFar
    ld   e, $01
ItemNameGo:
    push bc
    ld   c, a
    ld   b, e
    ld   hl, $4000
    ld   a, ITEM_NAMES_BANK
    call FarBank
    pop  bc
    ret
