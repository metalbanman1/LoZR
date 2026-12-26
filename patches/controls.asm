; Extra item buttons
; ==================
; Lets up to 6 extra buttons (X, Y, L1, R1, L2, R2) each use an item, on top of A and B.
;
; How the game sees the extra buttons:
;  * With the "SameBoy (Extra Buttons)" RetroArch core (or a Super Game Boy), the game asks for
;    2 controllers with the SGB MLT_REQ command. Controller 1's X/Y/L/R/L2/R2 then arrive as
;    controller 2's A/B/Left/Right/Up/Down.
;  * Everywhere else: hold Select and press A/B/Left/Right/Up/Down instead. Tapping Select on
;    its own still opens the map (and the status screen on the pause screen).
;
; How an extra button uses an item:
;  The game only knows how to use the items in the B ($DB00) and A ($DB01) slots. When an extra
;  button is pressed, its item is "borrowed" into one of those slots (swapped with the inventory
;  slot it sits in) and that game button is pressed for as long as the extra button is held.
;  The borrowed item is swapped back as soon as A/B need their own item again, or when the
;  game leaves normal gameplay (pause screen, map, saving...), so the inventory layout never changes.
;
; Binding: on the pause screen, highlight an item and press the extra button (or Select+button).
; Bindings are stored per save file in cartridge RAM bank 1 (which the original game never uses),
; together with the file's name so a new file in the same slot starts without bindings.
; During gameplay the HUD's "B" and "A" labels are redrawn as "Y" and "X".
;
; Lives in bank $37 at $5D00 (unused in the original game; patches/controls.py CONTROLS_ADDR). Entered once per frame from
; ReadJoypadState through the FarCall37 trampoline in bank 0.

wCtlInit        := $DE20  ; CTL_MAGIC1 when initialized
wP2Raw          := $DE21  ; extra buttons held (controller 2 layout: R1=$01 L1=$02 L2=$04 R2=$08 X=$10 Y=$20)
wP2Pressed      := $DE22  ; extra buttons pressed this frame
w2P             := $DE23  ; 1 when a second controller answers
wMltTimer       := $DE24  ; frames until MLT_REQ is sent again
wBorrowA        := $DE25  ; inventory index ($DB00+n) the item in the A slot was borrowed from, 0 = none
wBorrowB        := $DE26  ; same for the B slot
wOwnerA         := $DE27  ; extra button (index+1) currently holding the A slot, 0 = none
wOwnerB         := $DE28  ; same for the B slot
wTmpIdx         := $DE29
wHudDisplay     := $DE2A  ; 2 items shown in the HUD instead of B/A: [Y binding, X binding]
wSelState       := $DE2C  ; bit0: select held, bit1: select was used for a combo
wP2Prev         := $DE2D
wStatusToggle   := $DE2E  ; pause screen: keep the status panel open after a select tap
wCtlInit2       := $DE2F  ; CTL_MAGIC2 when initialized
wBind           := $DE30  ; 6 bytes: item bound to X, Y, L1, R1, L2, R2
wTouchHeavy     := $DE36  ; set by the bank 2 collision code while Link pushes against a heavy rock
wLiftTimer      := $DE37
wTapTimer       := $DE38  ; double tap detection
wTapDir         := $DE39
wRunByTap       := $DE3F  ; d-pad direction of a run started with a double tap, bit 6: with the dash button (bit 7: just triggered), 0 = boots button

wLoadedSlot     := $DE3A  ; save slot + 1 whose bindings are in wBind, 0 = none
wLabelState     := $DE3B  ; 1 while the HUD labels show Y/X
wMarkerUpload   := $DE3C
wLiftPull       := $DE3D  ; quick lift: frames left of holding the bracelet and pulling
wLiftButton     := $DE3E  ; quick lift: game button ($10/$20) the bracelet is on  ; pause screen marker tiles uploaded so far (0-6)
wDrawCommandsVRAM1Size := $DC90
; (the labels' sprite tiles in VRAM bank 1: MarkerTileIds)
MARKER_OAM      := $C000 + 34 * 4   ; OAM buffer entries 34-39 (unused on the pause screen)

; Cartridge RAM bank 1, $A000: one 16 byte record per save slot: magic, name (5), bindings (6)
sRecords        := $A000
wSaveSlot       := $DBA6
wName           := $DB4F
hFrameCounter   := $FFE7
wDrawCommandsSize := $D600

CTL_MAGIC1      := $C3
CTL_MAGIC2      := $5A
EXTRA_COUNT     := 6

rP1             := $FF00
hPressedMask    := $FFCB
hJoypad         := $FFCC
hJingleReg      := $FFF2
wGameplayType   := $DB95
wGameplaySub    := $DB96
wInvSelection   := $DBA3
wSlotB          := $DB00
wSlotA          := $DB01

ControlsEntry:
    jp   ControlsReadJoypad     ; +0: from ReadJoypadState
    jp   ControlsAfterFrame     ; +3: from the LADXR main loop hook (bank $3E), after the frame is drawn

; Called instead of the joypad reading part of ReadJoypadState (00:2852).
ControlsReadJoypad:
    ld   a, [wCtlInit]
    cp   CTL_MAGIC1
    jr   nz, .init
    ld   a, [wCtlInit2]
    cp   CTL_MAGIC2
    jr   z, .initDone
.init:
    call InitControls
.initDone:
    call ReadPads           ; c = controller 1
#IF TRAPS
    ld   a, c
    call InvertDirs         ; (from here on the directions are the ones Link goes, also for the quick dash and lift)
    ld   c, a
#ENDIF
    ; Same as the original: hJoypadState = newly pressed, hPressedButtonsMask = held
    ldh  a, [hPressedMask]
    xor  c
    and  c
    ldh  [hJoypad], a
    ld   a, c
    ldh  [hPressedMask], a
    ; Extra buttons pressed this frame
    ld   a, [wP2Raw]
    ld   c, a
    ld   a, [wP2Prev]
    xor  c
    and  c
    and  DASH_KEEP_MASK     ; the dash button uses no item (DashButton)
    ld   [wP2Pressed], a
    ld   a, c
    ld   [wP2Prev], a

#IF ITEM_BUTTONS
    call MltKeepAlive
    call UpdateLabels
    ld   a, [wGameplayType]
    cp   $0B                ; GAMEPLAY_WORLD
    call z, CheckSlotLoaded
    call UpdateHud
#ENDIF

    ld   a, [wGameplayType]
    cp   $0B                ; GAMEPLAY_WORLD
    jp   z, WorldLogic

    ; Outside of normal gameplay: put borrowed items back
    call RestoreA
    call RestoreB
    xor  a
    ld   [wOwnerA], a
    ld   [wOwnerB], a
#IF ITEM_BUTTONS
    ld   a, [wGameplayType]
    cp   $0C                ; GAMEPLAY_INVENTORY
    jp   z, PauseLogic
#ENDIF
    xor  a
    ld   [wSelState], a
    ld   [wStatusToggle], a
    ret

#IF TRAPS
; a: buttons. While a trap has the controls inverted (patches/traps.py, $C504 bit 1), in the world and with no text open:
; right and left swapped, up and down. Keeps c, e, hl.
InvertDirs:
    ld   b, a
    ld   a, [$C504]
    and  $02
    jr   z, .asTheyAre
    ld   a, [wGameplayType]
    cp   $0B                ; GAMEPLAY_WORLD
    jr   nz, .asTheyAre
    ld   a, [$C19F]         ; wDialogState
    and  a
    jr   nz, .asTheyAre
    ld   a, b
    and  $05                ; right, up
    add  a, a
    ld   d, a
    ld   a, b
    and  $0A                ; left, down
    srl  a
    or   d
    ld   d, a
    ld   a, b
    and  $F0
    or   d
    ret
.asTheyAre:
    ld   a, b
    ret
#ENDIF

; Reads controller 1 into c, and the extra buttons (controller 2) into wP2Raw.
ReadPads:
    ; Make sure controller 1 is selected (in 2 controller mode the selection alternates)
    ld   a, $30
    ldh  [rP1], a
    ldh  a, [rP1]
    ldh  a, [rP1]
    and  $0F
    cp   $0F
    jr   z, .synced
    ld   a, $10
    ldh  [rP1], a
    ld   a, $30
    ldh  [rP1], a
.synced:
    call ReadOnePad
    ld   c, a
    ; Reading ends with a P15 rising edge, which selects the next controller in 2 controller mode.
    ldh  a, [rP1]
    ldh  a, [rP1]
    and  $0F
    cp   $0E
    jr   nz, .single
    push bc
    call ReadOnePad         ; and back to controller 1
    pop  bc
    ld   [wP2Raw], a
    ld   a, $01
    ld   [w2P], a
    ret
.single:
    ; Lost the second controller (e.g. a save state was loaded)? Ask for it again right away.
    ld   a, [w2P]
    and  a
    jr   z, .wasSingle
    ld   a, $01
    ld   [wMltTimer], a
.wasSingle:
    xor  a
    ld   [wP2Raw], a
    ld   [w2P], a
    ret

; Returns the state of the currently selected controller in a: d-pad in the low nibble,
; buttons in the high nibble, 1 = pressed. Ends with P1=$30.
ReadOnePad:
    ld   a, $20
    ldh  [rP1], a
    ldh  a, [rP1]
    ldh  a, [rP1]
    cpl
    and  $0F
    ld   b, a
    ld   a, $10
    ldh  [rP1], a
    ldh  a, [rP1]
    ldh  a, [rP1]
    ldh  a, [rP1]
    ldh  a, [rP1]
    ldh  a, [rP1]
    ldh  a, [rP1]
    swap a
    cpl
    and  $F0
    or   b
    ld   b, a
    ld   a, $30
    ldh  [rP1], a
    ld   a, b
    ret

; While no second controller answers, ask for one about once a second.
MltKeepAlive:
    ld   a, [w2P]
    and  a
    ret  nz
    ld   hl, wMltTimer
    dec  [hl]
    ret  nz
    ld   [hl], 60
    ld   hl, MltReqPacket
    ; fall through

; Sends the 16 byte SGB packet at hl through the joypad register.
SendSgbPacket:
    xor  a
    ldh  [rP1], a
    ld   a, $30
    ldh  [rP1], a
    ld   b, 16
.byte:
    ld   e, [hl]
    inc  hl
    ld   d, 8
.bit:
    ld   a, $10
    srl  e
    jr   c, .write
    ld   a, $20
.write:
    ldh  [rP1], a
    ld   a, $30
    ldh  [rP1], a
    dec  d
    jr   nz, .bit
    dec  b
    jr   nz, .byte
    ld   a, $20             ; stop bit
    ldh  [rP1], a
    ld   a, $30
    ldh  [rP1], a
    ret

MltReqPacket:
    db   $89, $01, $00, $00, $00, $00, $00, $00, $00, $00, $00, $00, $00, $00, $00, $00

UpdateHud:
    ld   a, [wBind + 1]     ; Y on the left (where B is)
    ld   [wHudDisplay], a
    ld   a, [wBind + 0]     ; X on the right (where A is)
    ld   [wHudDisplay + 1], a
    ret

; Controller 2 bit for each extra button, in wBind order: X, Y, L1, R1, L2, R2
ExtraMasks:
    db   $10, $20, $02, $01, $04, $08

; Select + A/B/d-pad stand in for the extra buttons when there is no second controller.
; Select on its own acts on release instead of press.
SelectCombos:
    ld   a, [w2P]
    and  a
    jr   z, .noSecondController
    xor  a                  ; z: no select tap
    ret
.noSecondController:
    ldh  a, [hPressedMask]
    and  $40
    jr   z, .released
    ; Select held: A/B/d-pad become extra buttons
    ldh  a, [hPressedMask]
    and  $3F
#IF TRAPS
    call InvertDirs         ; (buttons here, no directions: back as they are)
#ENDIF
    ld   [wP2Raw], a
    ldh  a, [hJoypad]
    and  $3F
#IF TRAPS
    call InvertDirs
#ENDIF
    and  DASH_KEEP_MASK
    ld   [wP2Pressed], a
    ld   c, $01
    jr   z, .noCombo
    ld   c, $03
.noCombo:
    ld   a, [wSelState]
    or   c
    ld   [wSelState], a
    ; Hide everything but Start from the game while select is held
    ldh  a, [hPressedMask]
    and  $80
    ldh  [hPressedMask], a
    ldh  a, [hJoypad]
    and  $80
    ldh  [hJoypad], a
    xor  a                  ; z: no select tap
    ret
.released:
    ld   a, [wSelState]
    ld   b, a
    xor  a
    ld   [wSelState], a
    ld   a, b
    cp   $01                ; held without combo: a tap
    jr   nz, .noTap
    ldh  a, [hJoypad]
    or   $40
    ldh  [hJoypad], a
    ldh  a, [hPressedMask]
    or   $40
    ldh  [hPressedMask], a
    or   a                  ; nz: select tap delivered
    ret
.noTap:
    xor  a
    ret

WorldLogic:
#IF TRAPS
    ; a freeze or an item lock (patches/traps.py, $C504 bit 0): no item buttons, dash, lift or restock
    ld   a, [$C504]
    and  $01
    ret  nz
#ENDIF
#IF ITEM_BUTTONS
    call BindingWorldLogic
#ENDIF
#IF QUICK_DOUBLE_TAP
    call DoubleTap
#ENDIF
#IF QUICK_LIFT
    call QuickLift
#ENDIF
#IF QUICK_RESTOCK
    call QuickRestock
#ENDIF
#IF STEER_DASH
    call RunControl
    jp   SteerRun
#ELSE
    jp   RunControl
#ENDIF

BindingWorldLogic:
    xor  a
    ld   [wStatusToggle], a
    call SelectCombos
#IF DASH_BUTTON
    call DashButton
#ENDIF

    ; A and B use their own item again
    ldh  a, [hJoypad]
    and  $10
    jr   z, .noA
    call RestoreA
    xor  a
    ld   [wOwnerA], a
.noA:
    ldh  a, [hJoypad]
    and  $20
    jr   z, .noB
    call RestoreB
    xor  a
    ld   [wOwnerB], a
.noB:

    ; Keep the game button held while the extra button that pressed it is held
    ld   a, [wOwnerA]
    and  a
    jr   z, .ownerADone
    call OwnerHeld
    jr   nz, .holdA
    xor  a
    ld   [wOwnerA], a
    jr   .ownerADone
.holdA:
    ldh  a, [hPressedMask]
    or   $10
    ldh  [hPressedMask], a
.ownerADone:
    ld   a, [wOwnerB]
    and  a
    jr   z, .ownerBDone
    call OwnerHeld
    jr   nz, .holdB
    xor  a
    ld   [wOwnerB], a
    jr   .ownerBDone
.holdB:
    ldh  a, [hPressedMask]
    or   $20
    ldh  [hPressedMask], a
.ownerBDone:

    ; Newly pressed extra buttons
    ld   e, $00
.loop:
    ld   hl, ExtraMasks
    ld   d, $00
    add  hl, de
    ld   a, [wP2Pressed]
    and  [hl]
    jr   z, .next
    push de
    ld   a, e
    call PressExtra
    pop  de
.next:
    inc  e
    ld   a, e
    cp   EXTRA_COUNT
    jr   nz, .loop
    ret

; Uses item b right now (one frame press) through whichever of the A/B slots is free,
; preferring the slot that does not hold the sword. Returns nz if the item was used.
QuickUse:
    ld   a, [wSlotA]
    cp   b
    jr   z, .pressA
    ld   a, [wSlotB]
    cp   b
    jr   z, .pressB
    ld   a, [wSlotA]
    cp   $01                ; INVENTORY_SWORD
    jr   z, .bFirst
    call .tryA
    ret  nz
    jr   .tryB
.bFirst:
    call .tryB
    ret  nz
.tryA:
    ldh  a, [hPressedMask]
    and  $10
    jr   nz, .fail
    ld   a, [wOwnerA]
    and  a
    jr   nz, .fail
    push bc
    call RestoreA
    pop  bc
    ld   hl, wSlotA
    call Borrow
    ret  z
    ld   [wBorrowA], a
.pressA:
    ld   c, $10
    jr   .press
.tryB:
    ldh  a, [hPressedMask]
    and  $20
    jr   nz, .fail
    ld   a, [wOwnerB]
    and  a
    jr   nz, .fail
    push bc
    call RestoreB
    pop  bc
    ld   hl, wSlotB
    call Borrow
    ret  z
    ld   [wBorrowB], a
.pressB:
    ld   c, $20
.press:
    ldh  a, [hJoypad]
    or   c
    ldh  [hJoypad], a
    ldh  a, [hPressedMask]
    or   c
    ldh  [hPressedMask], a
    or   $FF                ; nz
    ret
.fail:
    xor  a
    ret

; Double tap a direction: dash with the Pegasus boots, or jump with Roc's feather while holding the shield.
TAP_HOLD_MAX    := $10      ; frames the first tap may be held
TAP_WAIT_MAX    := $20      ; until the second tap must come
DoubleTap:
    ld   a, [wTapTimer]
    and  a
    jr   nz, .running
    ; Start on a single direction press
    ldh  a, [hJoypad]
    and  $0F
    ret  z
    call IsSingleDirection
    ret  nz
    ld   [wTapDir], a
    ld   a, $01
    ld   [wTapTimer], a
    ret
.running:
    cp   TAP_HOLD_MAX
    jr   nc, .waiting
    ; first tap still held?
    ld   b, a
    ldh  a, [hPressedMask]
    and  $0F
    jr   z, .released
    ld   c, a
    ld   a, [wTapDir]
    cp   c
    jr   nz, .reset
    ld   a, b
    inc  a
    ld   [wTapTimer], a
    cp   TAP_HOLD_MAX
    ret  nz
    jr   .reset             ; held too long
.released:
    ld   a, TAP_HOLD_MAX
    ld   [wTapTimer], a
    ret
.waiting:
    ld   b, a
    ldh  a, [hJoypad]
    and  $0F
    jr   z, .wait
    ld   c, a
    ld   a, [wTapDir]
    cp   c
    jr   nz, .reset
    xor  a
    ld   [wTapTimer], a
    jr   .trigger
.wait:
    ld   a, b
    inc  a
    ld   [wTapTimer], a
    cp   TAP_WAIT_MAX
    ret  nz
.reset:
    xor  a
    ld   [wTapTimer], a
    ret
.trigger:
    ld   a, [$C11C]         ; wLinkMotionState: walking around only (swimming, the item's button dives)
    and  a
    ret  nz
#IF QUICK_JUMP
    ; Holding the shield? Then jump.
    ld   a, [wSlotA]
    cp   $04                ; INVENTORY_SHIELD
    jr   nz, .shieldNotA
    ldh  a, [hPressedMask]
    and  $10
    jr   nz, .jump
.shieldNotA:
    ld   a, [wSlotB]
    cp   $04
    jr   nz, .noJump
    ldh  a, [hPressedMask]
    and  $20
    jr   z, .noJump
.jump:
    ld   b, $0A             ; INVENTORY_ROCS_FEATHER
    jp   QuickUse
.noJump:
#ENDIF
#IF QUICK_DASH
    ld   a, [$C14A]         ; wIsRunningWithPegasusBoots
    and  a
    ret  nz
    ld   b, $08             ; INVENTORY_PEGASUS_BOOTS
    call QuickUse
#IF PSEUDO_BOOTS
    jr   z, PseudoBootsRun  ; no boots to use: run anyway
#ELSE
    ret  z
#ENDIF
    ; Fully charged: the boots start running this frame
    ld   a, BOOTS_RUN_CHARGE - 1
    ld   [$C14B], a         ; wPegasusBootsChargeMeter
    ld   a, [wTapDir]
    or   $80                ; the run starts later this frame
    ld   [wRunByTap], a
#ENDIF
    ret

#IF DASH_BUTTON
; The dash button (setting dashbutton): holding it runs at once, while you own the boots (or with pseudo boots).
DashButton:
    ld   a, [wP2Raw]
    and  DASH_MASK
    ret  z
    ld   a, [$C14A]         ; wIsRunningWithPegasusBoots
    and  a
    ret  nz
#IF DASH_NEEDS_BOOTS
    ld   hl, $DB00          ; the boots anywhere in the inventory (or on A/B)
    ld   c, $0C
.findBoots:
    ldi  a, [hl]
    cp   $08                ; INVENTORY_PEGASUS_BOOTS
    jr   z, .haveBoots
    dec  c
    jr   nz, .findBoots
    ret
.haveBoots:
#ENDIF
    ld   a, $C0             ; a run with the dash button (bit 6), starting this frame (bit 7)
    jr   StartRun
#ENDIF

#IF PSEUDO_BOOTS
; Pseudo boots: run without the Pegasus boots
PseudoBootsRun:
    ld   a, [wTapDir]
    or   $80                ; the run starts later this frame
#ENDIF
#IF START_RUN
; Start running now, when the game would let you use an item (as CheckItemsToUse 00:1177). a: wRunByTap value.
StartRun:
    ld   b, a
    ld   a, [$C11C]         ; wLinkMotionState: walking around
    ld   hl, $C50A          ; wBlockItemUsage
    or   [hl]
    ld   hl, $C167
    or   [hl]
    ld   hl, $C1A4          ; wIsUsingHookshot
    or   [hl]
    ld   hl, $C117          ; wIsGelClingingToLink
    or   [hl]
    ld   hl, $C15C          ; wIsCarryingLiftedObject
    or   [hl]
    ld   hl, $FFA1          ; hLinkInteractiveMotionBlocked
    or   [hl]
    ret  nz
    ld   a, b
    ld   [wRunByTap], a
    ld   a, BOOTS_RUN_CHARGE - 1
    ld   [$C14B], a         ; wPegasusBootsChargeMeter
    jp   $1705              ; UsePegasusBoots: full charge, start running
#ENDIF

; Stopping a run: a run started with a double tap stops when its direction is let go, a run with the boots
; button when the button is let go (also with the super boots, which start running at once).
RunControl:
    ld   a, [$C14A]         ; wIsRunningWithPegasusBoots
    and  a
    jr   nz, .running
    ld   a, [wRunByTap]
    and  $7F                ; a run just triggered keeps its direction for the next frame
    ld   [wRunByTap], a
    ret
.running:
    ; A run that starts in the frame a room change begins has no speed after it: the change stops Link, and the boots
    ; set the speed only as the run starts. He ran on the spot until it ended: the boots' speed now
    ld   a, [$C124]         ; wRoomTransitionState
    ld   hl, $C11C          ; wLinkMotionState: walking around
    or   [hl]
    ld   hl, $C13E          ; wIgnoreLinkCollisionsCountdown: thrown back
    or   [hl]
    ld   hl, $FFA1          ; hLinkInteractiveMotionBlocked
    or   [hl]
    ld   l, $9A             ; hLinkSpeedX, hLinkSpeedY
    or   [hl]
    inc  l
    or   [hl]
    jr   nz, .moving
    ldh  a, [$FF9E]         ; hLinkDirection
    ld   e, a
    ld   d, $00
    ld   hl, $16FD          ; XPositionIncrementPegasusRunning
    add  hl, de
    ld   a, [hl]
    ldh  [$FF9A], a
    ld   hl, $1701          ; YPositionIncrementPegasusRunning
    add  hl, de
    ld   a, [hl]
    ldh  [$FF9B], a
.moving:
    ld   a, [wRunByTap]
#IF DASH_BUTTON
    bit  6, a
    jr   z, .notDashButton
    ld   a, [wP2Raw]
    and  DASH_MASK
    ret  nz
    jr   .stop
.notDashButton:
#ENDIF
    and  $0F
    jr   z, .byButton
    ld   c, a
    ldh  a, [hPressedMask]
    and  c
    ret  nz
    jr   .stop
.byButton:
    ld   a, [wSlotB]
    cp   $08                ; INVENTORY_PEGASUS_BOOTS
    jr   nz, .notB
    ldh  a, [hPressedMask]
    and  $20
    ret  nz
.notB:
    ld   a, [wSlotA]
    cp   $08
    jr   nz, .stop
    ldh  a, [hPressedMask]
    and  $10
    ret  nz
.stop:
    xor  a
    ld   [wRunByTap], a
    jp   $0CB6              ; ResetPegasusBoots

#IF STEER_DASH
; Steering a run (setting steerdash): a direction to the side pulls Link that way as well, where the game stops the run
; (however he runs: RunControl). On the ground in top view only: a jump goes straight, as the logic knows it. A wall at his
; side is no crash (02:74B8, patches/controls.py).
STEER_SPEED     := $14      ; (the run: $20, walking: $10)
SteerRun:
    ld   a, [$C14A]         ; wIsRunningWithPegasusBoots
    and  a
    ret  z
    ldh  a, [$FFF9]         ; hIsSideScrolling
    ld   hl, $C124          ; wRoomTransitionState
    or   [hl]
    ld   hl, $C11C          ; wLinkMotionState: walking around
    or   [hl]
    ld   hl, $C13E          ; wIgnoreLinkCollisionsCountdown: thrown back
    or   [hl]
    ld   hl, $C146          ; wIsLinkInTheAir
    or   [hl]
    ld   hl, $FFA1          ; hLinkInteractiveMotionBlocked
    or   [hl]
    inc  l                  ; hLinkPositionZ
    or   [hl]
    ret  nz
    ldh  a, [hPressedMask]
    ld   b, a
    ld   l, $9B             ; (h = $FF) up and down: hLinkSpeedY
    ldh  a, [$FF9E]         ; hLinkDirection: right, left, up, down
    and  $02
    jr   nz, .leftRight
    ld   a, b
    rrca
    rrca
    xor  $03                ; (bit 0 up, bit 1 down -> bit 0: more, bit 1: less; none: both)
    ld   b, a
    ld   e, $F3
    jr   .side
.leftRight:
    dec  l                  ; hLinkSpeedX
    ld   e, $FC
.side:
    ldh  a, [hJoypad]       ; not a new direction for the game: it stops the run
    and  e
    ldh  [hJoypad], a
    ld   a, b               ; bit 0: more, bit 1: less
    and  $03
    ld   b, STEER_SPEED
    dec  a
    jr   z, .set
    ld   b, 256 - STEER_SPEED
    dec  a
    jr   z, .set
    ld   b, $00
.set:
    ld   [hl], b
    ret
#ENDIF

; a = d-pad bits. z if exactly one direction.
IsSingleDirection:
    cp   $01
    ret  z
    cp   $02
    ret  z
    cp   $04
    ret  z
    cp   $08
    ret

; Pushing against a heavy rock for a moment lifts it, if you own the power bracelet.
; The game lifts when the bracelet's button is held while pulling away from the rock for 8 frames;
; this does that for the player.
QuickLift:
    ld   a, [wLiftPull]
    and  a
    jr   nz, .pulling
    ; Carrying a rock this lifted: A or B throws it (the game only accepts the bracelet's button)
    ld   a, [$C15C]         ; wIsCarryingLiftedObject
    and  a
    jr   z, .notCarrying
    ld   a, [wLiftButton]
    and  a
    ret  z
    ld   c, a
    ldh  a, [hJoypad]
    and  $30
    ret  z
    ldh  a, [hJoypad]
    and  $CF
    or   c
    ldh  [hJoypad], a
    ldh  a, [hPressedMask]
    and  $CF
    or   c
    ldh  [hPressedMask], a
    ret
.notCarrying:
    ld   [wLiftButton], a   ; a = 0
    ld   a, [wTouchHeavy]
    and  a
    jr   z, .notTouching
    xor  a
    ld   [wTouchHeavy], a
    ld   a, [$DB43]         ; wPowerBraceletLevel
    and  a
    ret  z
    ld   a, [wLiftTimer]
    and  $7F
    inc  a
    ld   [wLiftTimer], a
    cp   $08
    ret  c
    xor  a
    ld   [wLiftTimer], a
    ld   b, $03             ; INVENTORY_POWER_BRACELET
    call QuickUse
    ret  z
    ld   a, c
    ld   [wLiftButton], a
    ld   a, $10
    ld   [wLiftPull], a
    jr   .pull
.pulling:
    ld   a, [$C15C]         ; wIsCarryingLiftedObject
    and  a
    jr   nz, .stop
    ld   hl, wLiftPull
    dec  [hl]
    jr   z, .stop
    ld   a, [wLiftButton]
    ld   c, a
    ldh  a, [hPressedMask]
    or   c
    ldh  [hPressedMask], a
.pull:
    ; Replace the d-pad with the direction away from where Link faces; for the first frames, toward
    ; it: the bracelet must take hold before Link pulls, or he turns around (on stairs he does)
    ldh  a, [$FF9E]         ; hLinkDirection
    and  $03
    ld   e, a
    ld   d, $00
    ld   hl, PullDirection
    ld   a, [wLiftPull]
    cp   $0D
    jr   c, .away
    ld   hl, PushDirection
.away:
    add  hl, de
    ld   b, [hl]
    ldh  a, [hPressedMask]
    and  $F0
    or   b
    ldh  [hPressedMask], a
    ldh  a, [hJoypad]
    and  $F0
    ldh  [hJoypad], a
    ret
.stop:
    xor  a
    ld   [wLiftPull], a
    ld   [wLiftTimer], a
    ret
.notTouching:
    ; (one frame without a push still counts: slow in tall grass, Link does not push in every one. Bit 7: that was it)
    ld   hl, wLiftTimer
    bit  7, [hl]
    jr   nz, .letGo
    set  7, [hl]
    ret
.letGo:
    ld   [hl], a            ; a = 0
    ret

; Facing right, left, up, down -> pull left, right, down, up
PullDirection:
    db   $02, $01, $08, $04
; Facing right, left, up, down -> push right, left, up, down
PushDirection:
    db   $01, $02, $04, $08

; Using an empty item buys one with rupees: arrow 1, bomb 5, magic powder 5.
QuickRestock:
    ldh  a, [hJoypad]
    and  $10
    jr   z, .notA
    ld   a, [wSlotA]
    call .restock
.notA:
    ldh  a, [hJoypad]
    and  $20
    ret  z
    ld   a, [wSlotB]
.restock:
    cp   $02                ; INVENTORY_BOMBS
    jr   nz, .notBombs
    ld   hl, $DB4D          ; wBombCount
    ld   c, $05
    jr   .buy
.notBombs:
    cp   $05                ; INVENTORY_BOW
    jr   nz, .notBow
    ld   hl, $DB45          ; wArrowCount
    ld   c, $01
    jr   .buy
.notBow:
    cp   $0C                ; INVENTORY_MAGIC_POWDER
    ret  nz
    ld   a, [$DB4B]         ; wHasToadstool
    and  a
    ret  nz
    ld   hl, $DB4C          ; wMagicPowderCount
    ld   c, $05
.buy:
    ld   a, [hl]
    and  a
    ret  nz                 ; not empty
    ; Enough rupees (BCD, cost < 10)?
    ld   a, [$DB5D]         ; wRupeeCountHigh
    and  a
    jr   nz, .afford
    ld   a, [$DB5E]         ; wRupeeCountLow
    cp   c
    ret  c
.afford:
    ld   [hl], $01
    ld   a, [$DB92]         ; wSubstractRupeeBufferLow
    add  c
    ld   [$DB92], a
    ret

; a = owner (extra index + 1). Returns nz if that extra button is still held.
OwnerHeld:
    dec  a
    ld   e, a
    ld   d, $00
    ld   hl, ExtraMasks
    add  hl, de
    ld   a, [wP2Raw]
    and  [hl]
    ret

; a = extra button index. Uses its item through the A or B slot.
PressExtra:
    ld   [wTmpIdx], a
    ld   e, a
    ld   d, $00
    ld   hl, wBind
    add  hl, de
    ld   a, [hl]
    and  a
    ret  z                  ; nothing bound
    ld   b, a
    ; Already in one of the slots?
    ld   a, [wSlotA]
    cp   b
    jr   z, .pressA
    ld   a, [wSlotB]
    cp   b
    jr   z, .pressB
    ; Borrow into the A slot, unless A is busy
    ldh  a, [hPressedMask]
    and  $10
    jr   nz, .tryB
    ld   a, [wOwnerA]
    and  a
    jr   nz, .tryB
    push bc
    call RestoreA
    pop  bc
    ld   hl, wSlotA
    call Borrow
    ret  z                  ; item not in the inventory
    ld   [wBorrowA], a
.pressA:
    ld   a, [wTmpIdx]
    inc  a
    ld   [wOwnerA], a
    ld   c, $10
    jr   .press
.tryB:
    ldh  a, [hPressedMask]
    and  $20
    ret  nz
    ld   a, [wOwnerB]
    and  a
    ret  nz
    push bc
    call RestoreB
    pop  bc
    ld   hl, wSlotB
    call Borrow
    ret  z
    ld   [wBorrowB], a
.pressB:
    ld   a, [wTmpIdx]
    inc  a
    ld   [wOwnerB], a
    ld   c, $20
.press:
    ldh  a, [hJoypad]
    or   c
    ldh  [hJoypad], a
    ldh  a, [hPressedMask]
    or   c
    ldh  [hPressedMask], a
    ret

; Swap item b from the inventory ($DB02-$DB0F) into the slot at hl.
; Returns nz and a = inventory index it came from, or z if the item is not owned.
Borrow:
    ld   d, h
    ld   e, l
    ld   hl, $DB02
    ld   c, $02
.find:
    ld   a, [hl]
    cp   b
    jr   z, .found
    inc  hl
    inc  c
    ld   a, c
    cp   $10
    jr   nz, .find
    xor  a
    ret
.found:
    ld   a, [de]
    ld   [hl], a
    ld   a, b
    ld   [de], a
    ld   a, c
    and  a
    ret

RestoreA:
    ld   a, [wBorrowA]
    and  a
    ret  z
    ld   hl, wSlotA
    call SwapBack
    xor  a
    ld   [wBorrowA], a
    ret

RestoreB:
    ld   a, [wBorrowB]
    and  a
    ret  z
    ld   hl, wSlotB
    call SwapBack
    xor  a
    ld   [wBorrowB], a
    ret

; Swap the slot at hl with inventory index a.
SwapBack:
    ld   e, a
    ld   d, $DB
    ld   a, [de]
    ld   b, [hl]
    ld   [hl], a
    ld   a, b
    ld   [de], a
    ret

PauseLogic:
    call SelectCombos
    jr   z, .noTap
    ; A select tap toggles the status panel (normally shown while select is held)
    ld   a, [wStatusToggle]
    xor  $01
    ld   [wStatusToggle], a
    jr   nz, .noTap
    ; closing: don't deliver the select press, just stop holding it
    ldh  a, [hJoypad]
    and  $BF
    ldh  [hJoypad], a
    ldh  a, [hPressedMask]
    and  $BF
    ldh  [hPressedMask], a
.noTap:
    ld   a, [wStatusToggle]
    and  a
    jr   z, .noStatus
    ldh  a, [hPressedMask]
    or   $40
    ldh  [hPressedMask], a
.noStatus:
    ld   a, [wGameplaySub]
    cp   $08                ; GAMEPLAY_INVENTORY_INTERACTIVE
    ret  nz
    ld   a, [wP2Pressed]
    and  a
    ret  z
    ld   c, a
    ; Item under the cursor
    ld   a, [wInvSelection]
    ld   e, a
    ld   d, $00
    ld   hl, $DB02
    add  hl, de
    ld   b, [hl]
    ld   hl, wBind
    ld   de, ExtraMasks
    ld   a, EXTRA_COUNT
.loop:
    push af
    ld   a, [de]
    and  c
    jr   z, .next
    ; Pressing the ocarina's button on the ocarina again selects the next learned song
    ld   a, b
    cp   $09                ; INVENTORY_OCARINA
    jr   nz, .bind
    cp   [hl]
    jr   nz, .bind
    call NextSong
    jr   .next
.bind:
    ld   [hl], b
.next:
    inc  hl
    inc  de
    pop  af
    dec  a
    jr   nz, .loop
    ld   a, $13             ; JINGLE_VALIDATE
    ldh  [hJingleReg], a
    call SaveBindings
    jp   UpdateHud

; Select the next song in wOcarinaSongFlags (bit 2: Ballad = song 0, bit 1: Mambo = 1, bit 0: Frog = 2)
NextSong:
    push bc
    push de
    push hl
    ld   a, [$DB49]         ; wOcarinaSongFlags
    and  $07
    jr   z, .done
    ld   c, a
    ld   a, [$DB4A]         ; wSelectedSongIndex
    ld   b, a
    ld   e, 3
.try:
    inc  b
    ld   a, b
    cp   3
    jr   c, .inRange
    ld   b, 0
.inRange:
    push de
    ld   e, b
    ld   d, $00
    ld   hl, SongFlagBits
    add  hl, de
    pop  de
    ld   a, [hl]
    and  c
    jr   nz, .found
    dec  e
    jr   nz, .try
    jr   .done
.found:
    ld   a, b
    ld   [$DB4A], a
.done:
    pop  hl
    pop  de
    pop  bc
    ret

SongFlagBits:
    db   $04, $02, $01

InitControls:
    xor  a
    ld   hl, wBind
    ld   b, EXTRA_COUNT
.clear:
    ldi  [hl], a
    dec  b
    jr   nz, .clear
    ld   [wP2Raw], a
    ld   [wP2Pressed], a
    ld   [wP2Prev], a
    ld   [w2P], a
    ld   [wBorrowA], a
    ld   [wBorrowB], a
    ld   [wOwnerA], a
    ld   [wOwnerB], a
    ld   [wSelState], a
    ld   [wStatusToggle], a
    ld   [wLoadedSlot], a
    ld   [wLabelState], a
    ld   [wLiftPull], a
    ld   [wLiftTimer], a
    ld   [wTapTimer], a
    inc  a
    ld   [wMltTimer], a
    ld   a, CTL_MAGIC1
    ld   [wCtlInit], a
    ld   a, CTL_MAGIC2
    ld   [wCtlInit2], a
    ret

; Loads the bindings of the current save file when a different file was loaded.
CheckSlotLoaded:
    ld   a, [wSaveSlot]
    inc  a
    ld   hl, wLoadedSlot
    cp   [hl]
    ret  z
    ld   [hl], a
    call SramBank1
    call RecordAddress
    ld   a, [hl]
    cp   CTL_MAGIC1
    jr   nz, .fresh
    ; Same file? (a new file in this slot starts without bindings)
    inc  hl
    ld   de, wName
    ld   b, 5
.compare:
    ld   a, [de]
    cp   [hl]
    jr   nz, .fresh
    inc  hl
    inc  de
    dec  b
    jr   nz, .compare
    ld   de, wBind
    ld   b, EXTRA_COUNT
.copy:
    ldi  a, [hl]
    ld   [de], a
    inc  de
    dec  b
    jr   nz, .copy
    jr   SramBank0
.fresh:
    xor  a
    ld   hl, wBind
    ld   b, EXTRA_COUNT
.clear:
    ldi  [hl], a
    dec  b
    jr   nz, .clear
    call WriteRecord
    jr   SramBank0

SaveBindings:
    call SramBank1
    call WriteRecord
    ; fall through

SramBank0:
    xor  a
    ld   [$4000], a
    ret

SramBank1:
    ld   a, $0A
    ld   [$0000], a         ; enable cartridge RAM
    ld   a, $01
    ld   [$4000], a
    ret

; hl = record of the current save slot
RecordAddress:
    ld   a, [wSaveSlot]
    and  $03
    swap a
    ld   l, a
    ld   h, HIGH(sRecords)
    ret

; Writes magic, name and bindings of the current save slot (cartridge RAM bank 1 selected).
WriteRecord:
    call RecordAddress
    ld   a, CTL_MAGIC1
    ldi  [hl], a
    ld   de, wName
    ld   b, 5
.name:
    ld   a, [de]
    ldi  [hl], a
    inc  de
    dec  b
    jr   nz, .name
    ld   de, wBind
    ld   b, EXTRA_COUNT
.bind:
    ld   a, [de]
    ldi  [hl], a
    inc  de
    dec  b
    jr   nz, .bind
    ret

; The HUD labels: "Y"/"X" in normal gameplay, the original "B"/"A" everywhere else (pause screen).
; Tiles $BD ($8BD0, left label) and $BB ($8BB0, right label), which also hold the left edge of the item box.
UpdateLabels:
    ld   a, [wGameplayType]
    cp   $0B
    jr   nz, .wantOriginal
    ld   a, [wLabelState]
    and  a
    jr   z, .writeYX
    ; Rewrite now and then, in case the game reloaded its HUD tiles
    ldh  a, [hFrameCounter]
    and  $1F
    ret  nz
.writeYX:
    ld   hl, LabelTilesYX
    call QueueLabelTiles
    ret  z
    ld   a, $01
    ld   [wLabelState], a
    ret
.wantOriginal:
    ld   a, [wLabelState]
    and  a
    ret  z
    ld   hl, LabelTilesBA
    call QueueLabelTiles
    ret  z
    xor  a
    ld   [wLabelState], a
    ret

; Queues two draw commands copying the 2 tiles at hl to $8BD0 and $8BB0.
; Returns nz when queued, z when the draw command buffer is too full this frame.
QueueLabelTiles:
    ld   a, [wDrawCommandsSize]
    cp   $60
    jr   c, .room
    xor  a
    ret
.room:
    ld   e, a
    ld   d, $00
    push hl
    ld   hl, wDrawCommandsSize + 1
    add  hl, de
    pop  de
    ld   c, $D0
    call .command
    ld   c, $B0
    call .command
    xor  a
    ld   [hl], a            ; end of the draw commands
    ld   a, [wDrawCommandsSize]
    add  2 * (3 + 16)
    ld   [wDrawCommandsSize], a
    ret                     ; nz
.command:
    ld   a, $8B
    ldi  [hl], a
    ld   a, c
    ldi  [hl], a
    ld   a, 16 - 1
    ldi  [hl], a
    ld   b, 16
.copy:
    ld   a, [de]
    ldi  [hl], a
    inc  de
    dec  b
    jr   nz, .copy
    ret

LabelTilesYX:
    db   $00, $00, $4B, $4B, $4A, $4A, $4A, $4A, $32, $32, $32, $32, $32, $32, $32, $32  ; Y
    db   $00, $00, $4B, $4B, $4A, $4A, $32, $32, $32, $32, $32, $32, $4A, $4A, $4A, $4A  ; X
LabelTilesBA:
    db   $00, $00, $73, $73, $4A, $4A, $4A, $4A, $72, $72, $4A, $4A, $4A, $4A, $72, $72  ; B
    db   $00, $00, $33, $33, $4A, $4A, $4A, $4A, $7A, $7A, $4A, $4A, $4A, $4A, $4A, $4A  ; A

; Pause screen: show which extra button each item is bound to, with a small label sprite
; (X, Y, L1, R1, L2, R2) next to the item. Runs after the frame was drawn.
ControlsAfterFrame:
    ld   a, [wGameplayType]
    cp   $0C                ; GAMEPLAY_INVENTORY
    jr   z, .pause
    xor  a
    ld   [wMarkerUpload], a
    ret
.pause:
    ; Upload the label tiles, one per frame (the VRAM bank 1 draw buffer is small)
    ld   a, [wMarkerUpload]
    cp   EXTRA_COUNT
    jr   nc, .uploaded
    ld   b, a
    ld   a, [wDrawCommandsVRAM1Size]
    and  a
    ret  nz
    ld   a, b
    inc  a
    ld   [wMarkerUpload], a
    ; destination: $8000 + its tile (MarkerTileIds) * 16
    ld   e, b
    ld   d, $00
    ld   hl, MarkerTileIds
    add  hl, de
    ld   a, [hl]
    swap a
    ld   e, a
    and  $0F
    or   $80
    ld   d, a
    ld   a, e
    and  $F0
    ld   e, a
    ld   hl, wDrawCommandsVRAM1Size + 1
    ld   a, d
    ldi  [hl], a
    ld   a, e
    ldi  [hl], a
    ld   a, 32 - 1          ; (the label, and a blank bottom tile)
    ldi  [hl], a
    ; source: MarkerTiles + b * 16
    ld   a, b
    swap a
    ld   e, a
    ld   d, $00
    push hl
    ld   hl, MarkerTiles
    add  hl, de
    ld   d, h
    ld   e, l
    pop  hl
    ld   b, 16
.copy:
    ld   a, [de]
    ldi  [hl], a
    inc  de
    dec  b
    jr   nz, .copy
    ld   b, 16 + 1          ; the bottom tile, and the end of the commands
    xor  a
.blank:
    ldi  [hl], a
    dec  b
    jr   nz, .blank
    ld   a, 3 + 32
    ld   [wDrawCommandsVRAM1Size], a
    ret
.uploaded:
    ld   a, [wGameplaySub]
    cp   $08                ; GAMEPLAY_INVENTORY_INTERACTIVE
    ret  nz
    ld   a, [$C1B5]         ; wOcarinaMenuOpen: the song menu covers the items
    and  a
    ret  nz
    ld   c, $00             ; extra button index
    ld   hl, MARKER_OAM
.marker:
    push hl
    ld   hl, wBind
    ld   b, $00
    add  hl, bc
    ld   a, [hl]
    pop  hl
    and  a
    jr   z, .hide
    ; Where is the item? $DB00 (B box), $DB01 (A box), $DB02-$DB0F (inventory grid)
    push hl
    ld   b, a
    ld   hl, $DB00
    ld   e, $00
.find:
    ld   a, [hl]
    cp   b
    jr   z, .found
    inc  hl
    inc  e
    ld   a, e
    cp   $10
    jr   nz, .find
    pop  hl
.hide:
    ld   a, $00             ; off screen
    ldi  [hl], a
    inc  hl
    inc  hl
    inc  hl
    jr   .next
.found:
    pop  hl
    ld   a, e
    cp   $02
    jr   nc, .grid
    ; B box or A box, in the bar at the top
    ld   d, $10 - 1         ; OAM Y
    ld   a, e
    and  a
    ld   a, $08 + 24        ; OAM X, right of the B item
    jr   z, .place
    ld   a, $08 + 64        ; right of the A item
    jr   .place
.grid:
    sub  $02
    ld   d, a
    srl  a                  ; row
    swap a                  ; row * 16
    add  a, $28 - 1         ; OAM Y: top half of the item row, above the count
    ld   e, a
    ld   a, d
    and  $01
    ld   a, $08 + 24        ; left column, right of the item
    jr   z, .placeE
    ld   a, $28 + 24        ; right column
.placeE:
    ld   d, e
.place:
    ld   e, a
    ; An item on several buttons: each further label goes 7 pixels lower
    push hl
    push bc
    ld   hl, wBind
    ld   b, $00
    add  hl, bc
    ld   a, [hl]            ; this button's item
    ld   b, c               ; buttons before this one
    ld   hl, wBind
.dupLoop:
    inc  b
    dec  b
    jr   z, .dupDone
    cp   [hl]
    jr   nz, .dupNext
    push af
    ld   a, d
    add  a, 7
    ld   d, a
    pop  af
.dupNext:
    inc  hl
    dec  b
    jr   .dupLoop
.dupDone:
    pop  bc
    pop  hl
    ld   a, d
    ldi  [hl], a            ; Y
    ld   a, e
    ldi  [hl], a            ; X
    push hl
    ld   hl, MarkerTileIds
    ld   b, $00
    add  hl, bc
    ld   a, [hl]
    pop  hl
    ldi  [hl], a            ; tile
    ld   a, $0C             ; VRAM bank 1, palette 4 (same as the cursor)
    ldi  [hl], a
.next:
    inc  c
    ld   a, c
    cp   EXTRA_COUNT
    jp   nz, .marker
    ret

; The labels' 8x16 sprite pairs in VRAM bank 1: tiles nothing else uses, so they stay after the pause screen (the
; wallet's digits have $F4-$F6, patches/wallets.asm; the enemy star $D8-$E3, the question mark $E4; the follower $E8-$EF).
; Listed in patches/enemydrops.py WRITTEN_TILES too
MarkerTileIds:
    db   $88, $E6, $F8, $FA, $FC, $FE

; 8x8 labels (color 3 on a color 1 outline), uploaded to the top tile of each 8x16 sprite pair
MarkerTiles:
    db   $7C, $00, $7C, $28, $7C, $28, $7C, $10, $7C, $28, $7C, $28, $7C, $00, $00, $00  ; X
    db   $7C, $00, $7C, $28, $7C, $28, $7C, $10, $38, $10, $38, $10, $38, $00, $00, $00  ; Y
    db   $E7, $00, $EF, $42, $EF, $46, $EF, $42, $FF, $42, $FF, $77, $FF, $00, $00, $00  ; L1
    db   $F7, $00, $FF, $62, $FF, $56, $FF, $62, $FF, $52, $FF, $57, $FF, $00, $00, $00  ; R1
    db   $EF, $00, $EF, $46, $EF, $41, $EF, $42, $FF, $44, $FF, $77, $FF, $00, $00, $00  ; L2
    db   $FF, $00, $FF, $66, $FF, $51, $FF, $62, $FF, $54, $FF, $57, $FF, $00, $00, $00  ; R2
