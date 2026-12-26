RenderChestItem:
#IF MYSTERY_ITEMS
    ; Mystery items (patches/mystery.py): a "?" until Link has it. What comes out of a chest is his; the shop's are to see
    ldh  a, [$FFEB] ; hActiveEntityType
    cp   $07 ; ENTITY_CHEST_WITH_ITEM
    jr   z, .known
    cp   $4D ; ENTITY_SHOP_OWNER
    jr   z, .known
    call HeldUp
    jr   nc, .mystery
    ldh  a, [$FFF1]
    cp   $67 ; TRAP_DAMAGE: a trap in his hands (a rupoor as it is: black)
    jp   nz, DrawItem
.mystery:
    ldh  a, [$FFF1]
    push af
    xor  a
    ldh  [$FFF1], a
    ld   de, MysterySprite
    push bc
    call $3C77 ; RenderActiveEntitySprite
    pop  bc
    pop  af
    ldh  [$FFF1], a
    ret
.known:
#ENDIF
#IF TRAPS
    ; Traps look like an item Link does not own yet, or a refill once he has them all (patches/traps.py TrapLooks picks
    ; them: 16, by the room's number and the spot's). A rupoor out of a chest shows as what it is: black
    ldh  a, [$FFF1]
    cp   MINUS_FIRST
    jr   nc, .minus
    cp   $67 ; TRAP_DAMAGE
    jr   z, .trap
    cp   $68 ; the rupoors: $68, $77-$7E
    jr   z, .rupoor
    sub  $77
    cp   $08
    jp   nc, DrawItem
.rupoor:
    ldh  a, [$FFEB] ; hActiveEntityType
    cp   $07 ; ENTITY_CHEST_WITH_ITEM
    jp   z, DrawItem
.trap:
    ldh  a, [$FFF1]
    push af
    call $27D0 ; EnableSRAM
    ldh  a, [$FFF6] ; room
    ld   l, a
    swap a
    xor  l
    ld   e, a
    ldh  a, [$FFEB] ; hActiveEntityType
    cp   $30 ; ENTITY_KEY_DROP_POINT
    jr   nz, .look
    ld   hl, $C2B0 ; a pot's, bush's or enemy's (bit 7): each its own, by its index
    add  hl, bc
    bit  7, [hl]
    jr   z, .look
    ld   hl, $C440
    add  hl, bc
    ld   a, [hl]
    xor  e
    ld   e, a
.look:
    ld   a, e
    and  $0F
    or   LOW(TRAP_LOOKS)
    ld   l, a
    ld   h, HIGH(TRAP_LOOKS)
    ld   a, [hl]
    ldh  [$FFF1], a
    call DrawItem
    pop  af
    ldh  [$FFF1], a
    ret
.minus:
    ; A minus drop looks like what it takes, until it is out of its chest or over Link's head
    ldh  a, [$FFEB] ; hActiveEntityType
    cp   $07 ; ENTITY_CHEST_WITH_ITEM
    jp   z, DrawCounted
    call HeldUp
    jp   c, DrawCounted

MinusLook:
    ldh  a, [$FFF1]
    push af
    sub  MINUS_FIRST
    ld   e, $0A ; bombs
    cp   9
    jr   c, .item
    ld   e, $82 ; arrows
    cp   18
    jr   c, .item
    ld   e, $09 ; powder
    cp   27
    jr   c, .item
    ; a heart: as bushes and enemies drop them, or out of a chest; elsewhere a heart piece
    ld   e, $80
    ldh  a, [$FFEB]
    cp   $07 ; ENTITY_CHEST_WITH_ITEM
    jr   z, .heart
    cp   $30 ; ENTITY_KEY_DROP_POINT
    jr   nz, .item
.heart:
    xor  a
    ldh  [$FFF1], a
    ld   de, MinusHeartSprite
    push bc
    call $3C77 ; RenderActiveEntitySprite
    pop  bc
    jr   .done
.item:
    ld   a, e
    ldh  [$FFF1], a
    call DrawItem
.done:
    pop  af
    ldh  [$FFF1], a
    ret

MinusHeartSprite:
    db   $A8, $14 ; (03:5D36)
#ENDIF
DrawItem: ; as it is
#IF TRAPS
    ldh  a, [$FFF1]
    cp   MINUS_FIRST
    jp   nc, DrawCounted
#ENDIF
DrawPlain:
    ldh  a, [$FFF1] ; active sprite
    and  $80
    jr   nz, .renderLargeItem

    ld   de, ItemSpriteTable
    ldh  a, [$FFF1]
    push bc
    call ChestSpriteOverride ; wallet.asm
    pop  bc
    call $3C77 ; RenderActiveEntitySprite
    ret

.renderLargeItem:
    ld   de, LargeItemSpriteTable
    dec  d
    dec  d
    call $3BC0 ; RenderActiveEntitySpritePair

    ; If we are an instrument
    ldh  a, [$FFF1]
    cp   $8E
    ret  c
    cp   $96
    ret  nc

    ; But check if we are not state >3 before that, else the fade-out at the instrument room breaks.
    ldh  a, [$FFF0] ; hActiveEntityState
    cp   $03
    ret  nc

    ; Call the color cycling code
    xor  a
    ld   [$DC82], a
    ld   [$DC83], a
    ld   a, $3e
    call $0AD2
    ret

HeldUp:
    ; carry: Link holds what entity bc draws over his head: it is there (6 to 31 pixels over him, 8 to a side), and it counts
    ; down (picked up from the ground), is a heart piece that is taken, or he is in the pose. Keeps bc
    ldh  a, [$FF98] ; hLinkPositionX
    ld   e, a
    ldh  a, [$FFEE] ; hActiveEntityPosX
    sub  e
    add  a, $08
    cp   $11
    ret  nc
    ldh  a, [$FFEC] ; hActiveEntityVisualPosY
    ld   e, a
    ldh  a, [$FFA2] ; hLinkPositionZ
    ld   d, a
    ldh  a, [$FF99] ; hLinkPositionY
    sub  d
    sub  e
    sub  $06
    cp   $1A
    ret  nc
    ldh  a, [$FF9D] ; hLinkAnimationState
    cp   $6C ; LINK_ANIMATION_STATE_GOT_ITEM
    scf
    ret  z
    ld   hl, $C2E0 ; its countdown
    ldh  a, [$FFEB]
    cp   $35 ; ENTITY_HEART_PIECE
    jr   nz, .taken
    ld   hl, $C290 ; its state
.taken:
    add  hl, bc
    ld   a, [hl]
    and  a
    ret  z
    scf
    ret

#IF MYSTERY_ITEMS
MysterySprite:
    db   MYSTERY_TILE, MYSTERY_ATTR
#ENDIF

GiveItemFromChest:
    call IncreaseCheckCounter
GiveItemFromChestNoCount: ; also used for the starting items (main.asm)
    ldh  a, [$FFF1] ; Load active sprite variant
#IF TRAPS
    cp   MINUS_FIRST
    jp   nc, TrapMinusFar       ; traps.asm: a minus drop
#ENDIF

    rst  0 ; JUMP TABLE
    dw ChestPowerBracelet; CHEST_POWER_BRACELET
    dw ChestShield       ; CHEST_SHIELD
    dw ChestBow          ; CHEST_BOW
    dw ChestWithItem     ; CHEST_HOOKSHOT
    dw ChestWithItem     ; CHEST_MAGIC_ROD
    dw ChestWithItem     ; CHEST_PEGASUS_BOOTS
    dw ChestWithItem     ; CHEST_OCARINA
    dw ChestWithItem     ; CHEST_FEATHER
    dw ChestWithItem     ; CHEST_SHOVEL
    dw ChestMagicPowder  ; CHEST_MAGIC_POWDER_BAG
    dw ChestBomb         ; CHEST_BOMB
    dw ChestSword        ; CHEST_SWORD
    dw Flippers          ; CHEST_FLIPPERS
    dw NoItem            ; CHEST_MAGNIFYING_LENS
    dw ChestWithItem    ; Boomerang (used to be unused)
    dw SlimeKey         ; ?? right side of your trade quest item
    dw Medicine         ; CHEST_MEDICINE
    dw TailKey          ; CHEST_TAIL_KEY
    dw AnglerKey        ; CHEST_ANGLER_KEY
    dw FaceKey          ; CHEST_FACE_KEY
    dw BirdKey          ; CHEST_BIRD_KEY
    dw GoldenLeaf       ; CHEST_GOLD_LEAF
    dw ChestWithCurrentDungeonItem ; CHEST_MAP
    dw ChestWithCurrentDungeonItem ; CHEST_COMPASS
    dw ChestWithCurrentDungeonItem ; CHEST_STONE_BEAK
    dw ChestWithCurrentDungeonItem ; CHEST_NIGHTMARE_KEY
    dw ChestWithCurrentDungeonItem ; CHEST_SMALL_KEY
    dw AddRupees50      ; CHEST_RUPEES_50
    dw AddRupees20      ; CHEST_RUPEES_20
    dw AddRupees100     ; CHEST_RUPEES_100
    dw AddRupees200     ; CHEST_RUPEES_200
    dw AddRupees500     ; CHEST_RUPEES_500
    dw AddSeashell      ; CHEST_SEASHELL
    dw NoItem           ; CHEST_MESSAGE
    dw NoItem           ; CHEST_GEL
    dw AddKey ; KEY1
    dw AddKey ; KEY2
    dw AddKey ; KEY3
    dw AddKey ; KEY4
    dw AddKey ; KEY5
    dw AddKey ; KEY6
    dw AddKey ; KEY7
    dw AddKey ; KEY8
    dw AddKey ; KEY0
    dw AddMap ; MAP1
    dw AddMap ; MAP2
    dw AddMap ; MAP3
    dw AddMap ; MAP4
    dw AddMap ; MAP5
    dw AddMap ; MAP6
    dw AddMap ; MAP7
    dw AddMap ; MAP8
    dw AddMap ; MAP0
    dw AddCompass ; COMPASS1
    dw AddCompass ; COMPASS2
    dw AddCompass ; COMPASS3
    dw AddCompass ; COMPASS4
    dw AddCompass ; COMPASS5
    dw AddCompass ; COMPASS6
    dw AddCompass ; COMPASS7
    dw AddCompass ; COMPASS8
    dw AddCompass ; COMPASS0
    dw AddStoneBeak ; STONE_BEAK1
    dw AddStoneBeak ; STONE_BEAK2
    dw AddStoneBeak ; STONE_BEAK3
    dw AddStoneBeak ; STONE_BEAK4
    dw AddStoneBeak ; STONE_BEAK5
    dw AddStoneBeak ; STONE_BEAK6
    dw AddStoneBeak ; STONE_BEAK7
    dw AddStoneBeak ; STONE_BEAK8
    dw AddStoneBeak ; STONE_BEAK0
    dw AddNightmareKey ; NIGHTMARE_KEY1
    dw AddNightmareKey ; NIGHTMARE_KEY2
    dw AddNightmareKey ; NIGHTMARE_KEY3
    dw AddNightmareKey ; NIGHTMARE_KEY4
    dw AddNightmareKey ; NIGHTMARE_KEY5
    dw AddNightmareKey ; NIGHTMARE_KEY6
    dw AddNightmareKey ; NIGHTMARE_KEY7
    dw AddNightmareKey ; NIGHTMARE_KEY8
    dw AddNightmareKey ; NIGHTMARE_KEY0
    dw AddToadstool ; Toadstool
    dw StartZolDrop ; $51 ; Rupees50 disguise
    dw StartZolDrop ; $52 ; Rupees20 disguise
    dw StartZolDrop ; $53 ; Rupees100 disguise
    dw StartZolDrop ; $54 ; Seashell disguise
    dw StartZolDrop ; $55 ; Medicine disguise
    dw StartZolDrop ; $56 ; Bomb disguise
    dw AddHammer ; $57
    dw OpenTailCave ; $58
    dw OpenKeyCavern ; $59
    dw OpenAnglerTunnel ; $5A
    dw OpenFaceShrine ; $5B
    dw OpenCastleGate ; $5C
    dw OpenEagleTower ; $5D
    dw AddKeyRing ; $5E KEYRING1
    dw AddKeyRing ; $5F KEYRING2
    dw AddKeyRing ; $60 KEYRING3
    dw AddKeyRing ; $61 KEYRING4
    dw AddKeyRing ; $62 KEYRING5
    dw AddKeyRing ; $63 KEYRING6
    dw AddKeyRing ; $64 KEYRING7
    dw AddKeyRing ; $65 KEYRING8
    dw AddKeyRing ; $66 KEYRING0
    dw TrapDamage ; $67
    dw TrapRupees ; $68
    dw AddBossSoul ; $69 BOSS_SOUL1
    dw AddBossSoul ; $6A
    dw AddBossSoul ; $6B
    dw AddBossSoul ; $6C
    dw AddBossSoul ; $6D
    dw AddBossSoul ; $6E
    dw AddBossSoul ; $6F
    dw AddBossSoul ; $70 BOSS_SOUL8
    dw AddTriforcePiece ; $71
    dw AddWallet ; $72 WALLET (wallet.asm)
    dw AddRupees1 ; $73 RUPEES_1
    dw AddRupees5 ; $74 RUPEES_5
    dw MaxRupees ; $75 MAX_RUPEES
    dw GiveSilverArrows ; $76 SILVER_ARROWS (patches/swords.py)
    dw TrapRupees ; $77 RUPOOR_1 ($77-$7E: rupoors of 1, 5, 20, 100, 200, 500, 999 and all the rupees)
    dw TrapRupees ; $78
    dw TrapRupees ; $79
    dw TrapRupees ; $7A
    dw TrapRupees ; $7B
    dw TrapRupees ; $7C
    dw TrapRupees ; $7D
    dw TrapRupees ; $7E
    dw NoItem ; $7F
    dw PieceOfHeart     ; Heart piece
    dw GiveBowwow
    dw Give10Arrows
    dw Give1Arrow
    dw UpgradeMaxPowder
    dw UpgradeMaxBombs
    dw UpgradeMaxArrows
    dw GiveRedTunic
    dw GiveBlueTunic
    dw GiveExtraHeart
    dw TakeHeart
    dw GiveSong1
    dw GiveSong2
    dw GiveSong3
    dw GiveInstrument
    dw GiveInstrument
    dw GiveInstrument
    dw GiveInstrument
    dw GiveInstrument
    dw GiveInstrument
    dw GiveInstrument
    dw GiveInstrument
    dw GiveRooster
    dw GiveTradeItem1
    dw GiveTradeItem2
    dw GiveTradeItem3
    dw GiveTradeItem4
    dw GiveTradeItem5
    dw GiveTradeItem6
    dw GiveTradeItem7
    dw GiveTradeItem8
    dw GiveTradeItem9
    dw GiveTradeItem10
    dw GiveTradeItem11
    dw GiveTradeItem12
    dw GiveTradeItem13
    dw GiveTradeItem14

NoItem:
    ret

ChestPowerBracelet:
    ld   hl, $DB43 ; power bracelet level
    jr   ChestIncreaseItemLevel

ChestShield:
    ld   hl, $DB44 ; shield level
    jr   ChestIncreaseItemLevel

ChestSword:
    ld   hl, $DB4E ; sword level
    ld   a, [hl]
    cp   SWORD_MAX_LEVEL ; 2, or 4 with the L3 and L4 swords
    jr   nc, DoNotIncreaseItemLevel
    inc  [hl]
    jp   ChestWithItem

ChestIncreaseItemLevel:
    ld   a, [hl]
    cp   $02
    jr   z, DoNotIncreaseItemLevel
    inc  [hl]
DoNotIncreaseItemLevel:
    jp   ChestWithItem

ChestBomb:
    ld   a, [$DB4D] ; bomb count
    add  a, $10
    daa
    ld   hl, $DB77 ; max bombs
    cp   [hl]
    jr   c, .bombsNotFull
    ld   a, [hl]
.bombsNotFull:
    ld   [$DB4D], a
    jp   ChestWithItem

ChestBow:
    ld   a, [$DB45]
    cp   $20
    jp   nc, ChestWithItem
    ld   a, $20
    ld   [$DB45], a
    jp   ChestWithItem

ChestMagicPowder:
    ; Reset the toadstool state
    ld   a, $0B
    ldh  [$FFA5], a
    xor  a
    ld   [$DB4B], a ; has toadstool

    ld   a, [$DB4C] ; powder count
    add  a, $10
    daa
    ld   hl, $DB76 ; max powder
    cp   [hl]
    jr   c, .magicPowderNotFull
    ld   a, [hl]
.magicPowderNotFull:
    ld   [$DB4C], a
    jp   ChestWithItem


Flippers:
    ld   a, $01
    ld   [wHasFlippers], a
    ret

Medicine:
    ld   a, [wHasMedicine]
    and  a
    jr   nz, .spare
    inc  a
    ld   [wHasMedicine], a
    ret
.spare:
    ; one is held already: a full heal, and half of Crazy Tracy's price in rupees (patches/shop.py)
    ld   a, [$DB93]             ; wAddHealthBuffer (16 hearts: all of them)
    add  $80
    jr   nc, .heal
    ld   a, $FF
.heal:
    ld   [$DB93], a
    xor  a
    ld   h, MEDICINE_REFUND
    jp   AddRupees

TailKey:
    ld   a, $01
    ld   [$DB11], a
    ret

AnglerKey:
    ld   a, $01
    ld   [$DB12], a
    ret

FaceKey:
    ld   a, $01
    ld   [$DB13], a
    ret

BirdKey:
    ld   a, $01
    ld   [$DB14], a
    ret

SlimeKey:
    ld   a, $01
    ld   [$DB15], a
    ret

GoldenLeaf:
    ld   hl, wGoldenLeaves
    inc  [hl]
    ret

AddSeashell:
    ld   a, [wSeashellsCount]
    inc  a
    daa
    ld   [wSeashellsCount], a
    ret

StartZolDrop:
    ld   a, 5
    ld   [wZolSpawnCount], a
    ld   a, $1D ; JINGLE_WRONG_ANSWER
    ldh  [$FFF2], a ; hJingle
    ret

PieceOfHeart:
#IF HARD_MODE
    ld   a, $FF
    ld   [$DB93], a
#ENDIF

    ld   a, [$DB5C]
    inc  a
    cp   $04
    jr   z, .FullHeart
    ld   [$DB5C], a
    ret
.FullHeart:
    xor  a
    ld   [$DB5C], a
    jp   GiveExtraHeart

GiveBowwow:
    ld   a, $01
    ld   [$DB56], a
    ret

ChestInventoryTable:
    db   $03 ; CHEST_POWER_BRACELET
    db   $04 ; CHEST_SHIELD
    db   $05 ; CHEST_BOW
    db   $06 ; CHEST_HOOKSHOT
    db   $07 ; CHEST_MAGIC_ROD
    db   $08 ; CHEST_PEGASUS_BOOTS
    db   $09 ; CHEST_OCARINA
    db   $0A ; CHEST_FEATHER
    db   $0B ; CHEST_SHOVEL
    db   $0C ; CHEST_MAGIC_POWDER_BAG
    db   $02 ; CHEST_BOMB
    db   $01 ; CHEST_SWORD
    db   $00 ; - (flippers slot)
    db   $00 ; - (magnifier lens slot)
    db   $0D ; Boomerang

ChestWithItem:
    ldh  a, [$FFF1] ; Load active sprite variant
    ld   d, $00
    ld   e, a
    ld   hl, ChestInventoryTable
    add  hl, de
    ld   d, [hl]
    call $3E6B ; Give Inventory
    ret

ChestWithCurrentDungeonItem:
    sub  $16 ; a -= CHEST_MAP
    ld   e, a
    ld   d, $00
    ld   hl, $DBCC ; hasDungeonMap
    add  hl, de
    inc  [hl]
#IF TRAPS
    ld   a, e
    cp   $04 ; a small key
    ldh  a, [$FFF7]
    call z, KeyFound
#ENDIF
    call $2802  ; Sync current dungeon items with dungeon specific table
    ret

AddToadstool:
    ld   d, $0E
    call $3E6B ; Give Inventory
    ret

AddHammer:
    ld   d, $10
    call $3E6B ; Give Inventory
    ret

AddKey:
    sub $23 ; Make 'A' target dungeon index
    ld   de, $0004
    jr   AddDungeonItem

AddKeyRing:
    ; All the small keys of a dungeon at once.
    sub  $5E ; Make 'A' target dungeon index
    ld   e, a
    ld   d, $00
    ld   hl, KeyRingSizes
    add  hl, de
    ld   l, [hl] ; number of keys
.loop:
    push hl
    push af
    ld   de, $0004
    call AddDungeonItem
    pop  af
    pop  hl
    dec  l
    jr   nz, .loop
    ret

KeyRingSizes:
    db   3, 5, 9, 5, 3, 3, 3, 7, 3

TrapDamage:
#IF TRAPS
    jp   TrapHarmFar            ; traps.asm: a trap of the kinds the settings pick
#ENDIF
    ; Lose 1 to 4 hearts (this can kill).
    call $280D ; GetRandomByte
    and  $03
    inc  a
    add  a, a
    add  a, a
    add  a, a ; 8 per heart
    ld   [$DB94], a ; subtract health buffer
    ret

AddTriforcePiece:
    ; Count in BCD in $D9AE (the room status of room $1AE, an unused D5 room, so it is saved)
    ld   a, [$D9AE]
    add  a, $01
    daa
    ret  c ; stop at 99
    ld   [$D9AE], a
    ret

AddBossSoul:
    ; One bit per boss in $DAFF (the room status of room $2FF, which does not exist, so it is saved and unused)
    sub  $69
    ld   e, a
    ld   a, $01
    jr   z, .bitDone
.shift:
    add  a, a
    dec  e
    jr   nz, .shift
.bitDone:
    ld   hl, $DAFF
    or   [hl]
    ld   [hl], a
    ret

TrapRupees:
#IF TRAPS
    jp   TrapRupoorFar          ; traps.asm: a rupoor
#ENDIF
    ; Lose 50 rupees (the counter stops at 0).
    ld   de, $0032
    ld   hl, $DB92 ; wSubstractRupeeBufferLow
    jp   AddRupees.more

AddMap:
    sub $2C ; Make 'A' target dungeon index
    ld   de, $0000
    jr   AddDungeonItem

AddCompass:
    sub $35 ; Make 'A' target dungeon index
    ld   de, $0001
    jr   AddDungeonItem

AddStoneBeak:
    sub $3E ; Make 'A' target dungeon index
    ld   de, $0002
    jr   AddDungeonItem

AddNightmareKey:
    sub $47 ; Make 'A' target dungeon index
    ld   de, $0003
    jr   AddDungeonItem

AddDungeonItem:
#IF TRAPS
    push af
    bit  2, e ; a small key ($0004)
    call nz, KeyFound
    pop  af
#ENDIF
    cp   $08
    jr   z, .colorDungeon
    ; hl = dungeonitems + type_type + dungeon * 8
    ld   hl, $DB16
    add  hl, de
    push de
    ld   e, a
    add  hl, de
    add  hl, de
    add  hl, de
    add  hl, de
    add  hl, de
    pop  de
    inc  [hl]
    ; Check if we are in this specific dungeon, and then increase the copied counters as well.
    ld   hl, $FFF7   ; is current map == target map
    cp   [hl]
    ret  nz
    ld   a, [$DBA5] ; is indoor
    and  a
    ret  z

    ld   hl, $DBCC
    add  hl, de
    inc  [hl]
    ret
.colorDungeon:
    ; Special case for the color dungeon, which is in a different location in memory.
    ld   hl, $DDDA
    add  hl, de
    inc  [hl]
    ldh  a, [$FFF7]   ; is current map == color dungeon
    cp   $ff
    ret  nz
    ld   hl, $DBCC
    add  hl, de
    inc  [hl]
    ret

AddRupees20:
    xor  a
    ld   h, $14
    jr   AddRupees

AddRupees50:
    xor  a
    ld   h, $32
    jr   AddRupees

AddRupees100:
    xor  a
    ld   h, $64
    jr   AddRupees

AddRupees200:
    xor  a
    ld   h, $C8
    jr   AddRupees

AddRupees500:
    ld   a, $01
    ld   h, $F4
    jr   AddRupees

AddRupees:
    ; a, h: the amount, to what waits already (RupeesNow takes all of it)
    ld   d, a
    ld   e, h
    ld   hl, $DB90 ; wAddRupeeBufferLow
.more:
    ld   a, [hl]
    add  a, e
    ld   [hl-], a
    ld   a, [hl]
    adc  a, d
    ld   [hl], a
    ret

RupeesNow:
    ; UpdateRupeesCount (02:6212, every other frame, with no text box open): the rupees that come in and those that go, all at
    ; once. (The game counted them, 9 at most each time: what was found or paid meanwhile took the place of the rest.) l = 1: the
    ; count changed: it gets drawn
    ld   hl, $DB8F ; wAddRupeeBufferHigh, Low, wSubstractRupeeBufferHigh, Low
    ld   a, [hl+]
    or   [hl]
    inc  hl
    or   [hl]
    inc  hl
    or   [hl]
    ld   l, a
    ret  z
    push bc
    ld   a, $05 ; WAVE_SFX_RUPEE (both ways)
    ldh  [$FFF3], a
    ld   hl, $DB8F
    ld   d, [hl]
    ld   [hl], $00
    inc  hl
    ld   e, [hl]
    ld   [hl], $00
    inc  hl
    ld   b, [hl]
    ld   [hl], $00
    inc  hl
    ld   c, [hl]
    ld   [hl], $00
    ld   a, e ; the one less the other
    sub  c
    ld   l, a
    ld   a, d
    sbc  a, b
    ld   h, a
    jr   c, .goes
    call .bcd
    ld   hl, $DB5E ; wRupeeCountLow (BCD)
    ld   a, [hl]
    add  a, e
    daa
    ld   [hl-], a
    ld   a, [hl]
    adc  a, d
    daa
    ld   [hl], a
    jr   nc, .fits
    ld   a, $99 ; (over 9999)
    ld   [hl+], a
    ld   [hl], a
.fits:
#IF WALLETS
    call RupeeCapFar ; at most what the wallet holds
#ELSE
    ld   hl, $DB5D ; 999
    ld   a, [hl]
    cp   $10
    jr   c, .done
    ld   a, $09
    ld   [hl+], a
    ld   [hl], $99
#ENDIF
    jr   .done
.goes:
    xor  a
    sub  l
    ld   l, a
    sbc  a, a
    sub  h
    ld   h, a
    call .bcd
    ld   hl, $DB5E
    ld   a, [hl]
    sub  e
    daa
    ld   [hl-], a
    ld   a, [hl]
    sbc  a, d
    daa
    ld   [hl], a
    jr   nc, .done
    xor  a ; (none left)
    ld   [hl+], a
    ld   [hl], a
.done:
    pop  bc
    ld   l, $01
    ret
.bcd:
    ; hl: an amount. de: in BCD (9999 at most)
    ld   de, $0000
    ld   b, 16
.bit:
    add  hl, hl
    ld   a, e
    adc  a, e
    daa
    ld   e, a
    ld   a, d
    adc  a, d
    daa
    ld   d, a
    jr   c, .over
    dec  b
    jr   nz, .bit
    ret
.over:
    ld   de, $9999
    ret

Give1Arrow:
    ld   a, [$DB45]
    inc  a
    jp   FinishGivingArrows

Give10Arrows:
    ld   a, [$DB45]
    add  a, $0A
FinishGivingArrows:
    daa
    ld   [$DB45], a
    ld   hl, $DB78
    cp   [hl]
    ret  c
    ld   a, [hl]
    ld   [$DB45], a
    ret

UpgradeMaxPowder:
    ld   a, $40
    ld   [$DB76], a
    ; If we have no powder, we should not increase the current amount, as that would prevent
    ; The toadstool from showing up.
    ld   a, [$DB4C]
    and  a
    ret  z
    ld   a, $40
    ld   [$DB4C], a
    ret

UpgradeMaxBombs:
    ; Progressive: found before the bombs, it gives them too (Give Inventory skips an item Link has)
    ld   d, $02 ; bombs
    call $3E6B ; Give Inventory
    ld   a, $60
    ld   [$DB77], a
    ld   [$DB4D], a
    ret

UpgradeMaxArrows:
    ; Progressive: found before the bow, it gives the bow too
    ld   d, $05 ; bow
    call $3E6B ; Give Inventory
    ld   a, $60
    ld   [$DB78], a
    ld   [$DB45], a
    ret

GiveRedTunic:
    ld  a, $01
    ld  [$DC0F], a
    ; We use DB6D to store which tunics we have available.
    ld  a, [wCollectedTunics]
    or  $01
    ld  [wCollectedTunics], a
    ret

GiveBlueTunic:
    ld  a, $02
    ld  [$DC0F], a
    ; We use DB6D to store which tunics we have available.
    ld  a, [wCollectedTunics]
    or  $02
    ld  [wCollectedTunics], a
    ret

GiveExtraHeart:
    ; Regen all health
    ld   hl, $DB93
    ld   [hl], $FF
    ; Increase max health if health is lower then 14 hearts
    ld   hl, $DB5B
    ld   a, $0E
    cp   [hl]
    ret  z
    inc  [hl]
    ret

TakeHeart:
    ; First, reduce the max HP
    ld   hl, $DB5B
    ld   a, [hl]
    cp   $01
    ret  z
    dec  a
    ld   [$DB5B], a

    ; Next, check if we need to reduce our actual HP to keep it below the maximum.
    rlca
    rlca
    rlca
    sub  $01
    ld   hl, $DB5A
    cp   [hl]
    jr   nc, .noNeedToReduceHp
    ld   [hl], a
.noNeedToReduceHp:
    ; Finally, give all health back.
    ld   hl, $DB93
    ld   [hl], $FF
    ret

GiveSong1:
    ld   hl, $DB49
    set  2, [hl]
    ld   a, $00
    ld   [$DB4A], a
    ret

GiveSong2:
    ld   hl, $DB49
    set  1, [hl]
    ld   a, $01
    ld   [$DB4A], a
    ret

GiveSong3:
    ld   hl, $DB49
    set  0, [hl]
    ld   a, $02
    ld   [$DB4A], a
    ret

GiveInstrument:
    ldh  a, [$FFF1] ; Load active sprite variant
    sub  $8E
    ld   d, $00
    ld   e, a
    ld   hl, $db65 ; has instrument table
    add  hl, de
    set  1, [hl]
    ret

GiveRooster:
    ld   d, $0F
    call $3E6B ; Give Inventory (rooster item)

    ;ld   a, $01
    ;ld   [$DB7B], a ; has rooster
    ldh  a, [$FFF9] ; do not spawn rooster in sidescroller
    and  a
    ret  z

    ld   a, $D5 ; ENTITY_ROOSTER
    call $3B86 ; SpawnNewEntity_trampoline
    ldh  a, [$FF98] ; LinkX
    ld   hl, $C200 ; wEntitiesPosXTable
    add  hl, de
    ld   [hl], a
    ldh  a, [$FF99] ; LinkY
    ld   hl, $C210 ; wEntitiesPosYTable
    add  hl, de
    ld   [hl], a

    ret

GiveTradeItem1:
    ld   hl, wTradeSequenceItem
    set  0, [hl]
    ret
GiveTradeItem2:
    ld   hl, wTradeSequenceItem
    set  1, [hl]
    ret
GiveTradeItem3:
    ld   hl, wTradeSequenceItem
    set  2, [hl]
    ret
GiveTradeItem4:
    ld   hl, wTradeSequenceItem
    set  3, [hl]
    ret
GiveTradeItem5:
    ld   hl, wTradeSequenceItem
    set  4, [hl]
    ret
GiveTradeItem6:
    ld   hl, wTradeSequenceItem
    set  5, [hl]
    ret
GiveTradeItem7:
    ld   hl, wTradeSequenceItem
    set  6, [hl]
    ret
GiveTradeItem8:
    ld   hl, wTradeSequenceItem
    set  7, [hl]
    ret
GiveTradeItem9:
    ld   hl, wTradeSequenceItem2
    set  0, [hl]
    ret
GiveTradeItem10:
    ld   hl, wTradeSequenceItem2
    set  1, [hl]
    ret
GiveTradeItem11:
    ld   hl, wTradeSequenceItem2
    set  2, [hl]
    ret
GiveTradeItem12:
    ld   hl, wTradeSequenceItem2
    set  3, [hl]
    ret
GiveTradeItem13:
    ld   hl, wTradeSequenceItem2
    set  4, [hl]
    ret
GiveTradeItem14:
    ld   hl, wTradeSequenceItem2
    set  5, [hl]
    ret

OpenTailCave:
    ld   hl, $D800 + $D3
    set  4, [hl]
    ret
OpenKeyCavern:
    ld   hl, $D800 + $B5
    set  4, [hl]
    ret
OpenAnglerTunnel:
    ld   hl, $D800 + $2B
    set  4, [hl]
    ret
OpenFaceShrine:
    ld   hl, $D800 + $8C
    set  4, [hl]
    ret
OpenCastleGate:
    ld   hl, $D800 + $79
    set  4, [hl]
    ret
OpenEagleTower:
    ld   hl, $D800 + $0E
    set  4, [hl]
    ret

ItemMessage:
    ldh  a, [$FFF1]
    cp   MINUS_FIRST
    jr   nc, MinusMessage
    ; Fill the custom message slot with this item message.
    call BuildItemMessage
    ldh  a, [$FFF1]
    cp   $58
    jr   nc, .pastLolZol
    cp   $51
    ret  nc   ; no message on LOL-ZOL item
.pastLolZol:
    ld   d, $00
    ld   e, a
    ld   hl, ItemMessageTable
    add  hl, de
    ld   a, [hl]
    cp   $90
    jr   z, .powerBracelet
    cp   $3D
    jr   z, .shield
    jp   $2385 ; Opendialog in $000-$0FF range

.powerBracelet:
    ; Check the power bracelet level, and give a different message when we get the lv2 bracelet
    ld   hl, $DB43 ; power bracelet level
    bit  1, [hl]
    jp   z, $2385 ; Opendialog in $000-$0FF range
    ld   a, $EE
    jp   $2385 ; Opendialog in $000-$0FF range

.shield:
    ; Check the shield level, and give a different message when we get the lv2 shield
    ld   hl, $DB44 ; shield level
    bit  1, [hl]
    jp   z, $2385 ; Opendialog in $000-$0FF range
    ld   a, $ED
    jp   $2385 ; Opendialog in $000-$0FF range

MinusMessage:
    ; No message on a minus drop. Out of a chest: its number shows 40 frames more (the chest's item, 07:7C93, comes here as
    ; its counter gets to $26: back by one)
    ldh  a, [$FFEB] ; hActiveEntityType
    cp   $07 ; ENTITY_CHEST_WITH_ITEM
    ret  nz
    ld   hl, $C2C0 ; wEntitiesPrivateState2
    add  hl, bc
    ld   a, [hl]
    cp   40
    ret  nc
    inc  [hl]
    ld   hl, $C3D0 ; wEntitiesInertiaTable
    add  hl, bc
    dec  [hl]
    ret

ItemSpriteTable:
    db $82, $15        ; CHEST_POWER_BRACELET
    db $86, $15        ; CHEST_SHIELD
    db $88, $14        ; CHEST_BOW
    db $8A, $14        ; CHEST_HOOKSHOT
    db $8C, $14        ; CHEST_MAGIC_ROD
    db $98, $16        ; CHEST_PEGASUS_BOOTS
    db $80, $1F        ; CHEST_OCARINA
    db $82, $1D        ; CHEST_FEATHER
    db $96, $17        ; CHEST_SHOVEL
    db $84, $1C        ; CHEST_MAGIC_POWDER_BAG
    db $80, $15        ; CHEST_BOMB
    db $84, $15        ; CHEST_SWORD
    db $94, $15        ; CHEST_FLIPPERS
    db $9A, $10        ; CHEST_MAGNIFYING_LENS
    db $A4, $14        ; Boomerang
    db $8A, $1C        ; Slime key
    db $A0, $14        ; CHEST_MEDICINE
    db $8C, $1C        ; CHEST_TAIL_KEY
    db $8E, $1C        ; CHEST_ANGLER_KEY
    db $90, $1C        ; CHEST_FACE_KEY
    db $92, $1C        ; CHEST_BIRD_KEY
    db $94, $1C        ; CHEST_GOLD_LEAF
    db $96, $1C        ; CHEST_MAP
    db $98, $1D        ; CHEST_COMPASS
    db $9A, $1C        ; CHEST_STONE_BEAK
    db $9C, $1C        ; CHEST_NIGHTMARE_KEY
    db $9E, $1F        ; CHEST_SMALL_KEY
    db $4C, $1F        ; CHEST_RUPEES_50 (purple; the rupees' colors: patches/rupees.py)
    db $46, $1A        ; CHEST_RUPEES_20 (red)
    db $30, $1B        ; CHEST_RUPEES_100 (silver)
    db $4C, $1C        ; CHEST_RUPEES_200 (yellow)
    db $46, $19        ; CHEST_RUPEES_500 (orange)
    db $9E, $14        ; CHEST_SEASHELL
    db $FF, $18        ; CHEST_MESSAGE
    db $FF, $18        ; CHEST_GEL
    db $9E, $1D        ; KEY1
    db $9E, $1D        ; KEY2
    db $9E, $1D        ; KEY3
    db $9E, $1D        ; KEY4
    db $9E, $1D        ; KEY5
    db $9E, $1D        ; KEY6
    db $9E, $1D        ; KEY7
    db $9E, $1D        ; KEY8
    db $9E, $1D        ; KEY0
    db $96, $1C        ; MAP1
    db $96, $1C        ; MAP2
    db $96, $1C        ; MAP3
    db $96, $1C        ; MAP4
    db $96, $1C        ; MAP5
    db $96, $1C        ; MAP6
    db $96, $1C        ; MAP7
    db $96, $1C        ; MAP8
    db $96, $1C        ; MAP0
    db $98, $1D        ; COMPASS1
    db $98, $1D        ; COMPASS2
    db $98, $1D        ; COMPASS3
    db $98, $1D        ; COMPASS4
    db $98, $1D        ; COMPASS5
    db $98, $1D        ; COMPASS6
    db $98, $1D        ; COMPASS7
    db $98, $1D        ; COMPASS8
    db $98, $1D        ; COMPASS0
    db $9A, $1C        ; STONE_BEAK1
    db $9A, $1C        ; STONE_BEAK2
    db $9A, $1C        ; STONE_BEAK3
    db $9A, $1C        ; STONE_BEAK4
    db $9A, $1C        ; STONE_BEAK5
    db $9A, $1C        ; STONE_BEAK6
    db $9A, $1C        ; STONE_BEAK7
    db $9A, $1C        ; STONE_BEAK8
    db $9A, $1C        ; STONE_BEAK0
    db $9C, $1C        ; NIGHTMARE_KEY1
    db $9C, $1C        ; NIGHTMARE_KEY2
    db $9C, $1C        ; NIGHTMARE_KEY3
    db $9C, $1C        ; NIGHTMARE_KEY4
    db $9C, $1C        ; NIGHTMARE_KEY5
    db $9C, $1C        ; NIGHTMARE_KEY6
    db $9C, $1C        ; NIGHTMARE_KEY7
    db $9C, $1C        ; NIGHTMARE_KEY8
    db $9C, $1C        ; NIGHTMARE_KEY0
    db $86, $1C        ; Toadstool
    db $4C, $1F ; $51 ; Rupees50 disguise
    db $46, $1A ; $52 ; Rupees20 disguise
    db $30, $1B ; $53 ; Rupees100 disguise
    db $9E, $14 ; $54 ; Seashell disguise
    db $A0, $14 ; $55 ; Medicine disguise
    db $80, $15 ; $56 ; Bomb disguise
    db $52, $4C       ; Hammer
    db $8C, $1D        ; TAIL_CAVE_OPENED
    db $8A, $1D        ; KEY_CAVERN_OPENED
    db $8E, $1D        ; ANGLER_TUNNEL_OPENED
    db $90, $1D        ; FACE_SHRINE_OPENED
    db $94, $1D        ; CASTLE_GATE_OPENED
    db $92, $1D        ; EAGLE_TOWER_OPENED
    db $9E, $1D        ; KEYRING1
    db $9E, $1D        ; KEYRING2
    db $9E, $1D        ; KEYRING3
    db $9E, $1D        ; KEYRING4
    db $9E, $1D        ; KEYRING5
    db $9E, $1D        ; KEYRING6
    db $9E, $1D        ; KEYRING7
    db $9E, $1D        ; KEYRING8
    db $9E, $1D        ; KEYRING0
    db $84, $15        ; TRAP_DAMAGE (drawn as another item: RenderChestItem)
    db $48, $1C        ; TRAP_RUPEES (the rupoors: black)
    db $9C, $1D        ; BOSS_SOUL1 (the nightmare key, in another color)
    db $9C, $1D        ; BOSS_SOUL2
    db $9C, $1D        ; BOSS_SOUL3
    db $9C, $1D        ; BOSS_SOUL4
    db $9C, $1D        ; BOSS_SOUL5
    db $9C, $1D        ; BOSS_SOUL6
    db $9C, $1D        ; BOSS_SOUL7
    db $9C, $1D        ; BOSS_SOUL8
    db $42, $1C        ; TRIFORCE_PIECE (tiles 42-43 in VRAM bank 1, patches/bank3f.py)
    db $44, $19        ; WALLET (drawn from WalletSprites, wallet.asm)
    db $46, $18        ; RUPEES_1 (green)
    db $46, $1B        ; RUPEES_5 (blue)
    db $46, $1C        ; MAX_RUPEES (gold)
    db $88, $17        ; SILVER_ARROWS (the bow, in white)
    db $48, $1C        ; RUPOOR_1
    db $48, $1C        ; RUPOOR_5
    db $48, $1C        ; RUPOOR_20
    db $48, $1C        ; RUPOOR_100
    db $48, $1C        ; RUPOOR_200
    db $48, $1C        ; RUPOOR_500
    db $48, $1C        ; RUPOOR_999
    db $48, $1C        ; RUPOOR_ALL

LargeItemSpriteTable:
    db $AC, $02, $AC, $22 ; heart piece
    db $74, $0A, $76, $0A ; bowwow
    db $2A, $41, $2A, $61 ; 10 arrows
    db $2A, $41, $2A, $61 ; single arrow
    db $84, $1C, $32, $0C ; powder upgrade
    db $80, $05, $32, $0C ; bomb upgrade
    db $88, $14, $32, $0C ; arrow upgrade
    db $34, $0A, $34, $2A ; red tunic
    db $34, $0B, $34, $2B ; blue tunic
    db $AA, $04, $AA, $24 ; heart container
    db $AA, $07, $AA, $27 ; bad heart container
    db $36, $09, $36, $29 ; song 1
    db $38, $0B, $38, $2B ; song 2
    db $3A, $08, $3A, $28 ; song 3
    db $00, $0E, $02, $0E ; Instrument1
    db $04, $0E, $06, $0E ; Instrument2
    db $08, $0E, $0A, $0E ; Instrument3
    db $0C, $0E, $0E, $0E ; Instrument4
    db $10, $0E, $12, $0E ; Instrument5
    db $14, $0E, $16, $0E ; Instrument6
    db $18, $0E, $1A, $0E ; Instrument7
    db $1C, $0E, $1E, $0E ; Instrument8
    db $20, $0B, $22, $0B ; Rooster
    db $A0, $0E, $A2, $0E ; TradeItem1
    db $A4, $0C, $A6, $0C ; TradeItem2
    db $A8, $0C, $AA, $0C ; TradeItem3
    db $AC, $0C, $AE, $0C ; TradeItem4
    db $B0, $0C, $B2, $0C ; TradeItem5
    db $B4, $0C, $B6, $0C ; TradeItem6
    db $B8, $0C, $BA, $0C ; TradeItem7
    db $BC, $0C, $BE, $0C ; TradeItem8
    db $C0, $0C, $C2, $0C ; TradeItem9
    db $C4, $0C, $C6, $0C ; TradeItem10
    db $C8, $0D, $CA, $0D ; TradeItem11
    db $CC, $0D, $CE, $0D ; TradeItem12
    db $D0, $0D, $D2, $0D ; TradeItem13
    db $D4, $0D, $D6, $0D ; TradeItem14

ItemMessageTable:
    db $90, $3D, $89, $93, $94, $95, $96, $97, $98, $99, $9A, $9B, $9C, $9D, $D9, $A2
#IF WALLETS
    db $A0, $A1, $A3, $A4, $A5, $E8, $A6, $A7, $A8, $A9, $AA, $C9, $C9, $C9, $C9, $C9 ; rupees: wallets.asm
#ELSE
    db $A0, $A1, $A3, $A4, $A5, $E8, $A6, $A7, $A8, $A9, $AA, $AC, $AB, $AD, $AE, $C9
#ENDIF
    db $EF, $BE, $C9, $C9, $C9, $C9, $C9, $C9, $C9, $C9, $C9, $C9, $C9, $C9, $C9, $C9
    db $C9, $C9, $C9, $C9, $C9, $C9, $C9, $C9, $C9, $C9, $C9, $C9, $C9, $C9, $C9, $C9
    ; $40
    db $C9, $C9, $C9, $C9, $C9, $C9, $C9, $C9, $C9, $C9, $C9, $C9, $C9, $C9, $C9, $C9
    db $0F, $C9, $C9, $C9, $C9, $C9, $C9, $C9, $C9, $C9, $C9, $C9, $C9, $C9, $C9, $C9
    db $C9, $C9, $C9, $C9, $C9, $C9, $C9, $C9, $C9, $C9, $C9, $C9, $C9, $C9, $C9, $C9
    db $C9, $C9, $C9, $C9, $C9, $C9, $C9, $C9, $C9, $C9, $C9, $C9, $C9, $C9, $C9, $C9 ; ($76 silver arrows, $77-$7E rupoors)
    ; $80
    db $4F, $C8, $CA, $CB, $E2, $E3, $E4, $CC, $CD, $2A, $2B, $C9, $C9, $C9, $C9, $C9
    db $C9, $C9, $C9, $C9, $C9, $C9, $B8, $44, $C9, $C9, $C9, $C9, $C9, $C9, $C9, $C9
    db $C9, $C9, $C9, $C9, $9D

SmallItem:
    ; Item a, not given yet: carry: too small a thing for a text: rupees up to 100, rupoors up to 50, arrows, minus drops,
    ; and bombs and powder when he has some already. Keeps bc
    cp   MINUS_FIRST
    ccf
    ret  c
    ld   e, $0C
    cp   $09 ; powder
    jr   z, .owned
    ld   e, $02
    cp   $0A ; bombs
    jr   z, .owned
    ld   d, a
    ld   hl, .small
.item:
    ld   a, [hl+]
    and  a
    ret  z
    cp   d
    jr   nz, .item
    scf
    ret
.owned:
    ld   hl, $DB00 ; the inventory
    ld   d, $10
.slot:
    ld   a, [hl+]
    cp   e
    scf
    ret  z
    dec  d
    jr   nz, .slot
    and  a
    ret
.small:
    db   $1B, $1C, $1D, $73, $74 ; 50, 20, 100, 1 and 5 rupees
    db   $68, $77, $78, $79 ; rupoors: 50, 1, 5, 20
    db   $82, $83, $00 ; arrows

GiveItemTakenUp:
#IF TREE_REDRAW
    ld   a, [$DBA5] ; outside: the seashell of a tree (patches/trees.py PICKED: its number is the address of the room's status)
    and  a
    jr   nz, .noTree
    ld   hl, $CE72
    ld   [hl], $04
    inc  hl
    ldh  a, [$FFF6]
    ld   [hl+], a
    ld   [hl], $D8
.noTree:
#ENDIF
    ; rst 8 $45, a spot on the ground (patches/heartPiece.py, seashell.py, goldenLeaf.py, health.py): the item, and its text
    ; unless it is small. No text: entity bc is done (l = 1). Keeps bc
    ldh  a, [$FFF1]
    call SmallItem
    push af
    call GiveItemFromChest
    pop  af
    jr   c, .done
#IF ITEM_DIALOGS
    call ItemMessage
#ELSE
    ; the full message underwater (rooms $078 and $1F2), else for dungeon items only
    ldh  a, [$FFF6]
    cp   $78
    jr   z, .full
    cp   $F2
    jr   z, .full
    call ItemMessageDungeonItem
    jr   .said
.full:
    call ItemMessage
.said:
#ENDIF
    ld   a, [$C19F] ; wDialogState
    and  a
    jr   z, .done
    ld   l, $00
    ret
.done:
    ld   hl, $C280
    add  hl, bc
    ld   [hl], b
    call ItemPicked
    ld   l, $01
    ret

ItemPicked:
    ; Entity bc, an item of the ground, was picked up and is gone: with mystery items it shows what it was; what counts
    ; ("+20", "-30") and a rupoor always do. Keeps bc
#IF MYSTERY_ITEMS
    jr   MysteryReveal
#ELSE
    call NumberOfFar
    ld   a, l
    and  a
    jr   nz, MysteryReveal
    ldh  a, [$FFF1] ; (a rupoor with a text)
    sub  $77
    cp   $08
    ret  nc
#ENDIF
MysteryReveal:
    ; rst 8 $44: what entity bc was shows over Link's head for a moment (MysteryShown, he goes on). Only the last one does: each
    ; has its number (an earlier one can be out of the entities' slots just now: the free camera's pages). Keeps bc
    ld   hl, $CE71 ; (patches/pickups.py NUMBER_IN + 1)
    inc  [hl]
    ld   a, [hl]
    ld   hl, $C2D0 ; wEntitiesPrivateState3
    add  hl, bc
    ld   [hl], a
#IF FREE_CAMERA
    ld   a, [$DD46] ; (patches/freecamera.py ACTIVE, HOME_ROOM)
    and  a
    jr   z, .itsRoom
    ld   a, [$DDA8] ; one from over the room line: Link's room's now, as he is where it shows
    ld   hl, $C3E0 ; wEntitiesRoomTable
    add  hl, bc
    ld   [hl], a
.itsRoom:
#ENDIF
    ld   hl, $C280
    add  hl, bc
    ld   [hl], $05 ; active again
    ld   hl, $C3A0
    add  hl, bc
    ld   [hl], $30 ; ENTITY_KEY_DROP_POINT
    ld   hl, $C2C0
    add  hl, bc
    ld   [hl], $80
    ld   hl, $C2E0 ; its countdown
    add  hl, bc
    ld   [hl], 60
    ld   hl, $C2B0 ; (no check any more: patches/pots.py)
    add  hl, bc
    ld   [hl], b
    ld   hl, $C290 ; (patches/freecamera.py KeepItem)
    add  hl, bc
    ld   [hl], b
    ld   hl, $C420 ; wEntitiesFlashCountdownTable
    add  hl, bc
    ld   [hl], b
    ret

MysteryShown:
    ld   hl, $C2D0 ; another one came after it
    add  hl, bc
    ld   a, [$CE71]
    cp   [hl]
    jr   nz, .done
    ld   hl, $C2E0
    add  hl, bc
    ld   a, [hl]
    and  a
    jr   nz, .shows
.done:
    ld   hl, $C280
    add  hl, bc
    ld   [hl], b
    ld   l, $FF
    ret
.shows:
    ; 12 pixels over Link, then up to 20: it is where he is, that high (its Z), and changes room with him (patches/freecamera.py
    ; Shows)
    ld   d, a
    ld   a, 60
    sub  d
    cp   $08
    jr   c, .rises
    ld   a, $08
.rises:
    add  a, $0C
    ld   d, a
    ldh  a, [$FF98] ; hLinkPositionX
    ldh  [$FFEE], a ; hActiveEntityPosX
    ld   hl, $C200
    add  hl, bc
    ld   [hl], a
    ldh  a, [$FF99] ; hLinkPositionY
    ldh  [$FFEF], a ; hActiveEntityPosY
    ld   hl, $C210
    add  hl, bc
    ld   [hl], a
    ld   e, a
    ldh  a, [$FFA2] ; hLinkPositionZ
    add  a, d
    ld   hl, $C310
    add  hl, bc
    ld   [hl], a
    ld   d, a
    ld   a, e
    sub  d
    ldh  [$FFEC], a ; hActiveEntityVisualPosY
#IF MYSTERY_ITEMS
    ldh  a, [$FFF1]
    cp   $67 ; TRAP_DAMAGE: a "?" still
    jr   z, .trap
#ENDIF
    call DrawCounted
    ld   l, $FF
    ret
#IF MYSTERY_ITEMS
.trap:
    call RenderChestItem
    ld   l, $FF
    ret
#ENDIF

DrawCounted:
    ; the item, and if it counts how many next to it: "+20" in green, "-30" in red (patches/pickups.py)
    call NumberOfFar
    ld   a, l
    and  a
    jr   z, .item
    ld   e, a
    push de
    ld   hl, $C340 ; wEntitiesPhysicsFlagsTable: 2 sprites each time
    add  hl, bc
    ld   a, [hl]
    push af
    and  $F0
    or   $02
    ld   [hl], a
    ldh  a, [$FFEE] ; hActiveEntityPosX
    push af
    sub  $08
    ldh  [$FFEE], a
    call .item
    pop  af
    push af
    add  a, $08
    ldh  [$FFEE], a
    ldh  a, [$FFF1]
    push af
    db   $F8, $06 ; ld hl, sp+6: 1 takes, 2 gives
    ld   a, [hl]
    dec  a
    ldh  [$FFF1], a
    ld   de, NumberSprites
    push bc
    call $3BC0 ; RenderActiveEntitySpritePair
    pop  bc
    pop  af
    ldh  [$FFF1], a
    pop  af
    ldh  [$FFEE], a
    pop  af
    ld   hl, $C340
    add  hl, bc
    ld   [hl], a
    pop  de
    ret
.item:
#IF TRAPS
    ldh  a, [$FFF1]
    cp   MINUS_FIRST
    jp   nc, MinusLook
#ENDIF
    jp   DrawPlain

NumberSprites:
    db   NUMBER_TILE, $0A, NUMBER_TILE + 2, $0A ; (VRAM bank 1) palette 2: red
    db   NUMBER_TILE, $18, NUMBER_TILE + 2, $18 ; palette 0: green (bit 4: the LoZR core has a brighter one, patches/rupees.py)

RenderDroppedKey:
    ; out: l = $FF: that was all of it (patches/droppedKey.py)
    ld   hl, $C2C0
    add  hl, bc
    bit  7, [hl]
    jp   nz, MysteryShown
    call .key
    ld   l, $00
    ret
.key:
    ;TODO: See EntityInitKeyDropPoint for a few special cases to unload.

    ; In a side view room things fall by their Y: a height (wEntitiesPosZTable: a hop out of an enemy) never comes down,
    ; and Link only takes the item at height 0 (03:5CDC)
    ldh  a, [$FFF9] ; hIsSideScrolling
    and  a
    jr   z, .noSideView
    ld   hl, $C310
    add  hl, bc
    ld   [hl], b ; (0)
.noSideView:

RenderHeartPiece:
    ; Check if our chest type is already loaded
    ld   hl, $C2C0
    add  hl, bc
    ld   a, [hl]
    and  a
    jr   nz, .droppedKeyTypeLoaded
    inc  [hl]

    ;Load the chest type from the chest table.
    ld   hl, $7800
    call OffsetPointerByRoomNumber

    ld   a, [hl]
    ldh  [$FFF1], a ; set currentEntitySpriteVariant
    call $3B0C ; SetEntitySpriteVariant

    ld   hl, $C340
    add  hl, bc
    cp   $67 ; the large items ($80 on) take 2 sprites, and the traps may ($67-$68, $77-$7E: as 10 arrows)
    ld   a, [hl]
    jr   c, .singleSprite
    ; We potentially need to fix the physics flags table to allocate 2 sprites for us
    and  $F8
    or   $02
    ld   [hl], a
    jr .droppedKeyTypeLoaded
.singleSprite:
    and  $F8
    or   $01
    ld   [hl], a
.droppedKeyTypeLoaded:
    jp RenderChestItem


OffsetPointerByRoomNumber:
    ldh  a, [$FFF6] ; map room
    ld   e, a
    ld   a, [$DBA5] ; is indoor
    ld   d, a
    ldh  a, [$FFF7]   ; mapId
    cp   $FF
    jr   nz, .notColorDungeon

    ld   d, $03
    jr   .notCavesA

.notColorDungeon:
    cp   $1A
    jr   nc, .notCavesA
    cp   $06
    jr   c, .notCavesA
    inc  d
.notCavesA:
    add  hl, de
    ret

GiveItemAndMessageForRoom:
    ;Load the chest type from the chest table.
    ld   hl, $7800
    call OffsetPointerByRoomNumber
    ld   a, [hl]
    ldh  [$FFF1], a
    call GiveItemFromChest
    jp ItemMessage

GiveItemForRoom:
    ;Load the chest type from the chest table.
    ld   hl, $7800
    call OffsetPointerByRoomNumber
    ld   a, [hl]
    ldh  [$FFF1], a
    call GiveItemFromChest
    jp   ItemMessageDungeonItem
	
ItemMessageDungeonItem:
    ; Show the item message only for dungeon items:
    ; dungeon specific ones (KEY1..NIGHTMARE_KEY0, ids $23-$4F) and, for each item type
    ; that is shuffled (keysanity), the generic id for the own dungeon
    ldh  a, [$FFF1]
#IF KEYSANITY_MAPS
    cp   $16 ; MAP
    jr   z, .show
    cp   $17 ; COMPASS
    jr   z, .show
#ENDIF
#IF KEYSANITY_BEAKS
    cp   $18 ; STONE_BEAK
    jr   z, .show
#ENDIF
#IF KEYSANITY_NIGHTMARE_KEYS
    cp   $19 ; NIGHTMARE_KEY
    jr   z, .show
#ENDIF
#IF KEYSANITY_KEYS
    cp   $1A ; SMALL_KEY
    jr   z, .show
#ENDIF
    cp   $23
    ret  c
    cp   $50
    jr   c, .show
    cp   $5E ; key rings, traps, boss souls and triforce pieces
    ret  c
    cp   $72
    jr   c, .show
    cp   $77 ; the other rupoors
    ret  c
    cp   $7F
    jr   c, .show
    cp   MINUS_FIRST
    ret  c
.show:
    jp   ItemMessage

RenderItemForRoom:
    ;Load the chest type from the chest table.
    ld   hl, $7800
    call OffsetPointerByRoomNumber
    ld   a, [hl]
    ldh  [$FFF1], a
    jp   RenderChestItem

HandleSeashellMansionItem:
    ld   a, b
    cp   $05 ; check if modified seashell count is 5
    jr   nz, .checkSecond
    ld   a, [$7E30]
    jr   .giveItem
.checkSecond:
    cp   $10
    ret  nz
    ld   a, [$7E31]
.giveItem:
    ldh  [$FFF1], a
    push bc
    call GiveItemFromChest ; (first: messages tell what it did, as the wallet's or a rupoor's)
    call ItemMessage
    ; For player convenience, check if another reward is available
    pop  af
    cp   $05
    jr   z, .check10
.check20:
    ld   a, [wSeashellsCount]
    cp   $20
    jr   nc, .resetMansionState
    ret
.check10:
    ld   a, [wSeashellsCount]
    cp   $10
    ret  c
.resetMansionState:
    ; For safety, make sure we have the expected entity and state
    ld   a, [$C3A0]
    cp   $CF
    ret  nz
    ld   a, [$C290]
    sub  $07
    ret  nz
    ld   [$C290], a
    ret

; Increase the amount of checks we completed, unless we are on the multichest room.
IncreaseCheckCounter:
    ldh  a, [$FFF6] ; map room
    cp   $F2
    jr   nz, .noMultiChest
    ld   a, [$DBA5] ; is indoor
    and  a
    jr   z, .noMultiChest
    ldh  a, [$FFF7]   ; mapId
    cp   $0A
    ret  z

.noMultiChest:
    call $27D0 ; Enable SRAM
    ld   hl, $B010
.loop:
    ld   a, [hl]
    and  a ; clear carry flag
    inc  a
    daa
    ldi  [hl], a
    ret  nc
    jr   .loop

    ; Get our current room item and store it in $FFF1
GetRoomItem:
    ld   hl, $7800
    call OffsetPointerByRoomNumber
    ld   a, [hl]
    ldh  [hActiveEntitySpriteVariant], a
    ret
