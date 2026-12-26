        call MainJumpTable
        pop af
        jp $080C ; switch bank and return to normal code.

MainJumpTable:
        rst  0 ; JUMP TABLE
        dw   MainLoop                             ; 0
        dw   RenderChestItem                      ; 1
        dw   GiveItemFromChest                    ; 2
        dw   ItemMessage                          ; 3
        dw   RenderDroppedKey                     ; 4
        dw   RenderHeartPiece                     ; 5
        dw   GiveItemFromChest                    ; 6 (duplicate of 2 due to old multiworld code)
        dw   CheckIfLoadBowWow                    ; 7
        dw   BowwowEat                            ; 8
        dw   HandleOwlStatue                      ; 9
        dw   ItemMessage                          ; A (duplicate of 3 due to old multiworld code)
        dw   GiveItemAndMessageForRoom            ; B
        dw   RenderItemForRoom                    ; C
        dw   StartGameMarinMessage                ; D
        dw   GiveItemAndMessageForRoom            ; E (duplicate of B due to old multiworld code)
        dw   RenderOwlStatueItem                  ; F
        dw   UpdateInventoryMenu                  ; 10
        dw   HandleSeashellMansionItem            ; 11
        dw   GetRoomItem                          ; 12
        dw   EvilShopQuestion                     ; 13
        dw   EvilShopBuy                          ; 14
        dw   OverrideShopMessage                  ; 15
        dw   HandleTradeItem                      ; 16
        dw   GiveItemForRoom                      ; 17
        dw   ItemMessageDungeonItem               ; 18
        dw   CycleTunic                           ; 19 (patches/tunicswap.py)
        dw   ShopPriceBCD                         ; 1A (patches/shop.py setShopPrices)
        dw   ShopPriceSubtract                    ; 1B
        dw   ShopDrawItem                         ; 1C
        dw   BossSoulCheck                        ; 1D (patches/bosssouls.py)
        dw   FreeCameraLoop                       ; 1E (patches/freecamera.py)
        dw   RupeesDigitsFar                      ; 1F (patches/wallets.py, wallet.asm)
        dw   RupeeCapFar                          ; 20
        dw   RupeeTickFar                         ; 21
        dw   DroppedRupeeRenderFar                ; 22
        dw   DroppedRupeePickFar                  ; 23
        dw   SwordDamageType                      ; 24 (patches/swords.py)
        dw   SwordBeamDamageType                  ; 25
        dw   ArrowDamageType                      ; 26
        dw   DethlHit                             ; 27
        dw   PotLift                              ; 28 (patches/pots.py, pots.asm)
        dw   PotSave                              ; 29
        dw   PotPick                              ; 2A (droppedKey.py: a dropped key, or a pot's item)
        dw   DungeonNameOnce                      ; 2B (core.py dungeonNameOnce)
        dw   EnemyKilled                          ; 2C (patches/enemydrops.py, enemies.asm)
        dw   EnemyDraw                            ; 2D
        dw   EnemyRoom                            ; 2E
        dw   TrapJoypadHook                       ; 2F (patches/traps.py, traps.asm)
        dw   MazeSolved                           ; 30 (patches/bingo.py: the signpost maze's last sign)
        dw   WarpLog                              ; 31 (patches/warplog.py)
        dw   HeartsTickFar                        ; 32 (patches/hearts.py: UpdateHealth's tick)
        dw   HeartsDrawFar                        ; 33 (LoadHeartsCount)
        dw   KillCountSkip                        ; 34 (patches/freecamera.py: kill-all trigger, 02:6008)
        dw   KillAllSkip                          ; 35 (kill-all effect, 02:5D80)
        dw   AirRoomChange                        ; 36 (patches/freecamera.py: a room change in the air, 02:6D7C)
        dw   VfxEnd                               ; 37 (patches/freecamera.py: another room's transient effect)
        dw   KeyDropOnce                          ; 38 (patches/freecamera.py: a room's key drop, 02:5425)
        dw   SolvedJingle                         ; 39 (patches/core.py quietSolvedRooms: 00:0C71)
        dw   PauseLeaf                            ; 3A (patches/pausescreen.py: the golden leaves on the pause screen, 20:5AD1)
        dw   PaletteSnapshotFar                   ; 3B (patches/core.py paletteSnapshots: the menus' copy of the colours)
        dw   TilesToWait                          ; 3C (patches/freecamera.py: the main loop, 00:02F1)
        dw   SideRun                              ; 3D (patches/core.py sideViewRunning: 02:4371)
        dw   ShotInView                           ; 3E (patches/freecamera.py: things that fly off the screen)
        dw   EntityGone                           ; 3F (patches/lostchecks.py: an entity's slot is empty after its turn)
        dw   EnemyHeir                            ; 40 (an enemy that is a new entity)
        dw   EnemyTurned                          ; 41 (an enemy that turns into a fairy)
        dw   RupeesNow                            ; 42 (patches/rupees.py instantCount: 02:6212)
        dw   RoomDrawn                            ; 43 (patches/freecamera.py: a room's picture was loaded, 00:30EC)
        dw   MysteryReveal                        ; 44 (chest.asm: what Link picked up)
        dw   GiveItemTakenUp                      ; 45 (chest.asm: the item and its text, if it is worth one)
        dw   TreeRammed                           ; 46 (pots.asm: Link rammed something with the boots, patches/trees.py)
        dw   StalfosJump                          ; 47 (extra.asm: an evasive stalfos in the air, patches/stalfos.py)
        dw   SpritesAllGo                         ; 48 (extra.asm: the game hides all sprites, 01:5F2E, patches/sprites.py)
        dw   SpritesBehind                        ; 49 (... those behind the menu's window or a text box, 01:5F4B)
        dw   BeachMonkey                          ; 4A (extra.asm: he is loaded, or knocked out of his tree, patches/monkey.py)

SolvedJingle:
        ; MarkTriggerAsResolved (00:0C71): the puzzle solved jingle, or not (solvedjingle.asm, in its own bank)
        ld   hl, $4000
        ld   a, SOLVED_JINGLE_BANK
        jp   FarBank

SideRun:
        ; patches/core.py sideViewRunning: Link in side view, before his physics. While he runs with the boots the game
        ; leaves out all of its ground and air checks (02:6A24): in the air he could jump (running off an edge does not
        ; count as being in the air), and a jump never landed (no other jump, and the run went on). As in top view: no
        ; jump from the air (hell logic keeps that one: MIDAIR_JUMP, logic/dungeon5.py), and a jump's landing ends the
        ; run. Off an edge without a jump he runs on, as in the game.
        ld   a, [$C14A]     ; wIsRunningWithPegasusBoots
        and  a
        ret  z
        ldh  a, [$FF9C]     ; hLinkPhysicsModifier: a ladder, water
        ld   hl, $C13E      ; wIgnoreLinkCollisionsCountdown: thrown back
        or   [hl]
        ret  nz
        ld   hl, $C147      ; on a platform
        ld   a, [$C133]     ; wCollisionType: on the ground
        and  $08
        or   [hl]
        dec  hl
        ld   a, [hl]        ; wIsLinkInTheAir: 1 a jump, 3 (here only) off an edge
        jr   z, .air
        cp   $01
        jr   nz, .ground
        xor  a              ; a jump: the run is over, then the game lands him (02:6A94)
        ld   [$C14A], a
        ret
.ground:
        ld   [hl], $00
        ret
.air:
#IF MIDAIR_JUMP
#ELSE
        and  a
        ret  nz
        ld   [hl], $03
#ENDIF
        ret

ShotInView:
        ; patches/freecamera.py: a thing that flies (entity c) is past the edge of the game's screen, where its code
        ; deletes it? l = 0: yes. With the free camera's view (ACTIVE) that is where the view ends (16 pixels more),
        ; not at its room's edge: it vanished in the middle of the picture. Keeps bc.
        ld   a, [$DD46]     ; ACTIVE: 1 the view, 2 a room change
        and  a
        jr   z, .game
        dec  a
        jr   z, .view
        ld   a, [$DD30]     ; SLOW: the game's own scroll
        and  a
        ld   l, $01
        ret  z              ; (a quick change: a frame or two)
.game:
        ldh  a, [$FFEB]     ; hActiveEntityType: its code's own edges (X, Y - Z)
        ld   hl, $A888      ; most: a zora's ball, a crow...
        cp   $6C            ; cucco
        jr   nz, .notCucco
        ld   hl, $A991
.notCucco:
        cp   $E0            ; monkey
        jr   nz, .notMonkey
        ld   l, $80
.notMonkey:
        cp   $45            ; boulders
        jr   z, .rocks
        cp   $1E            ; stalfos' bone
        jr   nz, .edges
.rocks:
        ld   l, $84
.edges:
        ldh  a, [$FFEE]     ; hActiveEntityPosX
        cp   h
        jr   nc, .gone
        ldh  a, [$FFEC]     ; hActiveEntityVisualPosY
        cp   l
        ld   l, $01
        ret  c
.gone:
        ld   l, $00
        ret
.view:
        ldh  a, [$FFEB]
        cp   $41            ; the owl: its event goes on once it is off the screen
        jr   z, .game
        push bc
        ld   a, [$DD6E]     ; CTX_CODE: its room, 1 + (dx + 1) * 4 + dy + 1 (0: the current one)
        and  a
        jr   nz, .room
        ld   a, 1 + 4 + 1
.room:
        dec  a
        ld   b, a
        srl  a
        and  $06            ; (dx + 1) * 2
        add  a, $98         ; BIAS_X: from the room's coordinates to the view's, 16 bits
        ld   l, a
        ldh  a, [$FFEE]
        ld   c, 160 + 32
        call .in
        jr   nc, .done
        ld   a, b
        and  $03
        add  a, a
        add  a, $A0         ; BIAS_Y
        ld   l, a
        ldh  a, [$FFEC]
        ld   c, 144 + 32
        call .in
.done:
        pop  bc
        ld   l, $00
        ret  nc
        inc  l
        ret
.in:                        ; carry: a + the bias at $DD00 + l is in the view, c - 32 long, or 16 pixels from it (a
        ld   h, $DD         ; position under 0 is one past 255 too)
        add  a, [hl]
        inc  l
        ld   e, a
        ld   a, [hl]
        adc  $00
        ld   d, a
        ld   a, e
        add  a, 16
        ld   e, a
        ld   a, d
        adc  $00
        cp   $02
        ret  nc
        ld   a, e
        cp   c
        ret

TilesToWait:
        ; 00:02F1 (patches/freecamera.py): l = the tiles the main loop waits for: the tileset, and the sprite sheets
        ; but in a room of the free camera (ACTIVE), unless the game itself scrolls to the next one (SLOW)
        ldh  a, [$FF90]     ; hNeedsUpdatingBGTiles
        ld   l, a
        ld   a, [$DD46]     ; ACTIVE
        and  a
        jr   z, .sheets
        ld   a, [$C124]     ; wRoomTransitionState
        and  a
        ret  z
        ld   a, [$DD30]     ; SLOW
        and  a
        ret  z
.sheets:
        ldh  a, [$FF91]     ; hNeedsUpdatingEntityTilesA
        or   l
        ld   l, a
        ld   a, [$C10E]     ; wNeedsUpdatingEntityTilesB
        or   l
        ld   l, a
        ret

PaletteSnapshotFar:
        ; the room's colours while a menu, the map or the save screen is open (pausescreen.asm PaletteSnapshot)
        ld   hl, $4006
        ld   a, PAUSE_SCREEN_BANK
        jp   FarBank

PauseLeaf:
        ; 20:5AD1: the golden leaf count and its leaf on the pause screen (pausescreen.asm, in its own bank)
        ld   hl, $4000
        ld   a, PAUSE_SCREEN_BANK
        jp   FarBank

FreeCameraLoop:
        ; 00:39EE: the entity loop, in the free camera bank (patches/freecamera.py EntityLoop)
#IF FREE_CAMERA
        ld   hl, FREE_CAMERA_FA
        ld   a, $3E
        push af
        ld   de, $0973      ; pop af / ld [rSelectROMBank], a / ret
        push de
        ld   a, FREE_CAMERA_BANK
        jp   $3AA6          ; ld [rSelectROMBank], a / jp hl
#ELSE
        ld   hl, $4006      ; (patches/sprites.py)
        jr   EntitySprites
#ENDIF

SpritesAllGo:
        ld   hl, $4000
        jr   EntitySprites
SpritesBehind:
        ld   hl, $4003
EntitySprites:
        ld   a, ENTITY_SPRITES_BANK
        jp   FarBank

StartGameMarinMessage:
        ; Injection to reset our frame counter
        call $27D0 ; Enable SRAM
        ld   hl, $B000
        xor  a
        ldi  [hl], a ;subsecond counter
        ld   a, $08  ;(We set the counter to 8 seconds, as it takes 8 seconds before link wakes up and marin talks to him)
        ldi  [hl], a ;second counter
        xor  a
        ldi  [hl], a ;minute counter
        ldi  [hl], a ;hour counter

        ld   hl, $B010
        ldi  [hl], a ;check counter low
        ldi  [hl], a ;check counter high
#IF POT_CHECKS
        call PotNewGame
#ENDIF

        ; Starting items (settings startitem1/startitem2, patches/controls.py setConstants)
        ld   a, START_ITEM_1
        cp   $FF
        jr   z, .noStartItem1
        ldh  [$FFF1], a
        call GiveItemFromChestNoCount
.noStartItem1:
        ld   a, START_ITEM_2
        cp   $FF
        jr   z, .noStartItem2
        ldh  [$FFF1], a
        call GiveItemFromChestNoCount
.noStartItem2:
        ; The wallet to start with (setting wallets: on, patches/wallets.py)
        ld   a, START_WALLET
        ld   [$DB59], a
        ; Golden leaves to start with (setting goldenleaves: 4)
        ld   a, START_GOLDEN_LEAVES
        ld   [wGoldenLeaves], a

        ; Show the normal message
        ld   a, $01
        jp $2385

TradeSequenceItemData:
    ; tile attributes
    db $0D, $0A, $0D, $0D, $0E, $0E, $0D, $0D, $0D, $0E, $09, $0A, $0A, $0D
    ; tile index
    db $A0, $A4, $A8, $AC, $B0, $B4, $B8, $BC, $C0, $C4, $C8, $CC, $D0, $D4

UpdateInventoryMenu:
        ld   a, [wTradeSequenceItem]
        ld   hl, wTradeSequenceItem2
        or   [hl]
        ret  z

        ld   hl, TradeSequenceItemData
        ld   a, [$C109]
        ld   e, a
        ld   d, $00
        add  hl, de

        ; Check if we need to increase the counter
        ldh  a, [$FFE7] ; frame counter
        and  $0F
        jr   nz, .noInc
        ld   a, e
        inc  a
        cp   14
        jr   nz, .noWrap
        xor  a
.noWrap:
        ld   [$C109], a
.noInc:

        ; Check if we have the item
        ld   b, e
        inc  b
        ld   a, $01

        ld   de, wTradeSequenceItem
.shiftLoop:
        dec  b
        jr   z, .shiftLoopDone
        sla  a
        jr   nz, .shiftLoop
        ; switching to second byte
        ld   de, wTradeSequenceItem2
        ld   a, $01
        jr   .shiftLoop
.shiftLoopDone:
        ld   b, a
        ld   a, [de]
        and  b
        ret  z ; skip this item

        ld   b, [hl]
        push hl

        ; Write the tile attribute data
        ld   a, $01
        ldh  [$FF4F], a

        ld   hl, $9C6E
        call WriteToVRAM
        inc  hl
        call WriteToVRAM
        ld   de, $001F
        add  hl, de
        call WriteToVRAM
        inc  hl
        call WriteToVRAM

        ; Write the tile data
        xor  a
        ldh  [$FF4F], a

        pop  hl
        ld   de, 14
        add  hl, de
        ld   b, [hl]

        ld   hl, $9C6E
        call WriteToVRAM
        inc  b
        inc  b
        inc  hl
        call WriteToVRAM
        ld   de, $001F
        add  hl, de
        dec  b
        call WriteToVRAM
        inc  hl
        inc  b
        inc  b
        call WriteToVRAM
        ret

WriteToVRAM:
        ldh  a, [$FF41]
        and  $02
        jr   nz, WriteToVRAM
        ld   [hl], b
        ret

#INCLUDE "multiworld.asm"
#INCLUDE "link.asm"
#INCLUDE "chest.asm"
#INCLUDE "rupees.asm"
#INCLUDE "bowwow.asm"
#INCLUDE "message.asm"
#INCLUDE "owl.asm"
#INCLUDE "evilshop.asm"
#INCLUDE "nightmareminiboss.asm"
#INCLUDE "shopprices.asm"
#INCLUDE "pots.asm"
