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
#IF WALLET_FILL
    ; Casual logic: the small and large wallets come full (99, 999 rupees); the tycoon wallet only holds more
    ld   a, [hl]
    cp   $03
    ret  nc
    ld   hl, $DB5E          ; wRupeeCountLow (BCD)
    ld   [hl], $99
    dec  hl
    dec  a                  ; (the small wallet: $00, the large: $09)
    jr   z, .high
    ld   a, $09
.high:
    ld   [hl], a
#ENDIF
    ret

AddRupees1:
    xor  a
    ld   h, $01
    jp   AddRupees

AddRupees5:
    xor  a
    ld   h, $05
    jp   AddRupees

; Chest sprites that change: the wallet in its color (small, large, tycoon).
; in: a = item. out: carry set and de = the sprite (tile, attributes) minus item * 2, as RenderChestItem wants it
ChestSpriteOverride:
    cp   $72
    jr   z, .wallet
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

; patches/swords.py: the silver arrows, and the damage of swords and arrows
GiveSilverArrows:
    ; Progressive: found before the bow, it gives the bow too
    ld   d, $05 ; bow
    call $3E6B ; Give Inventory
    ld   hl, $DB6D ; wCollectedTunics, bit 2: silver arrows
    set  2, [hl]
    ld   a, [$DB45] ; arrows
    cp   $20
    ret  nc
    ld   a, $20
    ld   [$DB45], a
    ret

; The damage type of an attack, in $C19E (wAttackDamageType). patches/swords.py
SwordBeamDamageType:
    ; the sword beam: as the sword, never boosted
    ld   e, $00
    jr   SwordDamageTypeMain
SwordDamageType:
    ; a sword hit: boosted by a spin attack, a dash, the red tunic or a piece of power
    ld   e, $00
#IF LAYERED_HEARTS
    ld   a, [$DB6D] ; the red mail's power: bit 4 (red or purple, patches/hearts.asm PurpleMail)
    swap a
#ELSE
    ld   a, [$DC0F] ; red tunic
#ENDIF
    ld   hl, $D47C  ; piece of power
    or   [hl]
    and  $01
    ld   hl, $C121  ; spin attack
    or   [hl]
    ld   hl, $C14A  ; dash
    or   [hl]
    jr   z, SwordDamageTypeMain
    inc  e
SwordDamageTypeMain:
    ld   a, [$DB4E] ; sword level
    and  a
    jr   nz, .hasSword
    inc  a
.hasSword:
    cp   $05
    jr   c, .levelOk
    ld   a, $04
.levelOk:
    dec  a
    add  a, a
    add  a, e
    ld   e, a
    ld   d, $00
    push de
    ld   hl, SwordDamageTypes
    add  hl, de
    ld   a, [hl]
    ld   [$C19E], a
    pop  de
    srl  e
    ret  nc ; not boosted
    ld   d, e ; d = sword level - 1

    ; Boosts add up: each boost after the first adds the damage of a normal hit (the first is in the table)
    ld   e, $00
#IF LAYERED_HEARTS
    ld   a, [$DB6D] ; the red mail's power
    and  $10
#ELSE
    ld   a, [$DC0F] ; red tunic
    and  $01
#ENDIF
    jr   z, .noRedTunic
    inc  e
.noRedTunic:
    ld   a, [$D47C] ; piece of power
    and  $01
    jr   z, .noPower
    inc  e
.noPower:
    ld   a, [$C121] ; spin attack
    and  a
    jr   z, .noSpin
    inc  e
.noSpin:
    ld   a, [$C14A] ; dash
    and  a
    jr   z, .noDash
    inc  e
.noDash:
    dec  e
    ret  z
    ret  c ; (no boost after all)

    ld   hl, $C3A0 ; entity type
    add  hl, bc
    ld   a, [hl]
    cp   $E6 ; not on the final nightmare (it has its own rules for hits)
    ret  z

    ; class = SwordClassTable[health group * 4 + sword level - 1]
    ld   hl, $C4D0 ; health group
    add  hl, bc
    ld   l, [hl]
    ld   h, $00
    add  hl, hl
    add  hl, hl
    ld   a, l
    add  a, d
    jr   nc, .noCarry
    inc  h
.noCarry:
    add  a, LOW(SwordClassTable)
    ld   l, a
    ld   a, h
    adc  a, HIGH(SwordClassTable)
    ld   h, a
    ld   a, [hl]
    ; amount = SwordAmountTable[(sword level - 1) * 8 + class]
    ld   l, a
    ld   a, d
    add  a, a
    add  a, a
    add  a, a
    add  a, l
    add  a, LOW(SwordAmountTable)
    ld   l, a
    ld   h, HIGH(SwordAmountTable)
    ld   a, [hl]
    and  a
    ret  z ; no damage to this enemy
    cp   $40
    ret  nc ; special (instant kill, stun...)
    ld   d, a
    xor  a
.times:
    add  a, d
    dec  e
    jr   nz, .times
    ld   d, a
    ld   hl, $C360 ; health
    add  hl, bc
    ld   a, [hl]
    sub  d
    jr   nc, .alive
    xor  a ; 0: the normal hit after this kills it
.alive:
    ld   [hl], a
    ret

; Filled by patches/swords.py: the damage class of a normal hit of each sword (health group * 4 + sword level - 1),
; and its damage (sword level - 1) * 8 + class. The damage table must not cross a $100 page.
SwordClassTable:
    ds   53 * 4
SwordAmountTable:
    ds   4 * 8

SwordDamageTypes:
    db   $00, $01 ; L1, boosted
    db   $01, $02 ; L2
    db   $03, $04 ; L3
    db   $0D, $0E ; L4

DethlHit:
    ; 15:6F30 (patches/swords.py): the last form of the Nightmare ignores hits until Link has the silver arrows
    ld   a, [$DB6D]
    and  $04 ; silver arrows
    jr   nz, .hurt
    ld   hl, $C410 ; wEntitiesIgnoreHitsCountdownTable
    add  hl, bc
    ld   [hl], $02
.hurt:
    ld   a, $3E ; the trampoline comes back to the bank it saved (wCurrentBank): this one
    ld   [$DBAF], a
    jp   $3B39 ; DefaultEnemyDamageCollisionHandler_trampoline

ArrowDamageType:
    ld   a, [$DB6D]
    and  $04 ; silver arrows
    ld   a, $05 ; arrow
    jr   z, .done
    ld   a, $0F ; silver arrow
.done:
    ld   [$C19E], a
    ret

; (more code, in the room left here: 3E:3000-32FF)
#INCLUDE "dungeonname.asm"

; (moved here from main.asm, which is full)
CycleTunic:
        ; Next tunic you have: green -> red -> blue -> green (like the phone, patches/phone.py)
#IF LAYERED_HEARTS
        ld   a, [$DB6D]
        and  $03
        cp   $03
        ret  z          ; both mails: the purple mail, for good (patches/hearts.py)
#ENDIF
        ld   a, [$DC0F] ; wTunicType
        ld   hl, $DB6D  ; wCollectedTunics: bit 0 red, bit 1 blue
        inc  a
        cp   $01
        jr   nz, .notRed
        bit  0, [hl]
        jr   nz, .notRed
        inc  a
.notRed:
        cp   $02
        jr   nz, .notBlue
        bit  1, [hl]
        jr   nz, .notBlue
        inc  a
.notBlue:
        cp   $03
        jr   c, .noWrap
        xor  a
.noWrap:
        ld   hl, $DC0F
        cp   [hl]
        ret  z          ; no other tunic
        ld   [hl], a
        ld   a, $13     ; JINGLE_VALIDATE
        ldh  [$FFF2], a ; hJingle
        ret
