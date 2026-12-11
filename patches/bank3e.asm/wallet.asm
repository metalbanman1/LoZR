; Wallets and new rupees (patches/wallets.py). Most of the code is in bank $38 (patches/wallets.asm), reached through
; its jump table at WALLET_CODE.

; MainJumpTable $1F-$23 (rst 8)
RupeesDigitsFar:            ; replaces LoadRupeesDigits (02:62CE)
    ld   hl, WALLET_CODE + 0
    jr   WalletFar
RupeeCapFar:                ; the count went up (02:625C)
    ld   hl, WALLET_CODE + 3
    jr   WalletFar
RupeeTickFar:               ; every frame (02:6209)
    ld   hl, WALLET_CODE + 6
    jr   WalletFar
DroppedRupeeRenderFar:      ; 03:60A4
    ld   hl, WALLET_CODE + 9
    jr   WalletFar
DroppedRupeePickFar:        ; 03:64BF
    ld   hl, WALLET_CODE + 12
    jr   WalletFar
MaxRupees:                  ; chest item $75
    ld   hl, WALLET_CODE + 15
    jr   WalletFar
WalletItemMessageFar:       ; BuildItemMessage (message.asm), items $72-$75
    ld   hl, WALLET_CODE + 18
WalletFar:
    ; call hl in bank $38 and come back to bank $3E (RestoreStackedBankAndReturn, 00:0973). bc is kept (callers
    ; like the chest code keep the entity index in it).
    push bc
    call .call
    pop  bc
    ld   a, $3E
    ld   [$DBAF], a         ; wCurrentBank
    ret
.call:
    ld   a, $3E
    push af
    ld   de, $0973
    push de
    ld   a, $38
    ld   [$DBAF], a
    jp   $3AA6              ; ld [rSelectROMBank], a / jp hl

; Chest items
AddWallet:
    ld   hl, $DB59          ; wWallet
    ld   a, [hl]
    cp   $03
    ret  nc
    inc  [hl]
    ret

AddRupees1:
    xor  a
    ld   h, $01
    jp   AddRupees

AddRupees5:
    xor  a
    ld   h, $05
    jp   AddRupees

; Chest sprites that change: the wallet in its color (small, large, tycoon), max rupees in all rupee colors.
; in: a = item. out: carry set and de = the sprite (tile, attributes) minus item * 2, as RenderChestItem wants it
ChestSpriteOverride:
    cp   $72
    jr   z, .wallet
    cp   $75
    jr   z, .max
    and  a
    ret
.wallet:
    ld   a, [$DB59]         ; wWallet: the wallet is drawn once it counts (AddWallet), so the one it is
    and  a
    jr   z, .walletLevel
    dec  a
    cp   $03
    jr   c, .walletLevel
    ld   a, $02
.walletLevel:
    ld   hl, WalletSprites
    jr   .entry
.max:
    ldh  a, [$FFE7]         ; hFrameCounter
    swap a
    and  $07
    cp   $07
    jr   c, .maxColor
    xor  a
.maxColor:
    ld   hl, RainbowRupeeSprites
.entry:
    add  a, a
    add  a, l
    ld   l, a
    jr   nc, .noCarry
    inc  h
.noCarry:
    ldh  a, [$FFF1]
    add  a, a
    ld   e, a
    ld   a, l
    sub  e
    ld   e, a
    ld   a, h
    sbc  $00
    ld   d, a
    scf
    ret

WalletSprites:
    db   $44, $19           ; orange
    db   $44, $1B           ; blue
    db   $4A, $1C           ; gold (its own tile for palette 4)

RainbowRupeeSprites:        ; the 7 rupee colors (as in patches/wallets.asm DropRupeeSprites and chest.asm)
    db   $A6, $15           ; 1: blue
    db   $46, $1A           ; 5: red
    db   $46, $19           ; 20: orange
    db   $A6, $17           ; 50: purple
    db   $30, $1B           ; 100: pale
    db   $A6, $14           ; 200: gold
    db   $48, $1C           ; 500: black
