; Traps (patches/traps.py): their effects, the inputs they change and Link's tint, in TRAP_BANK.

; rst 8 $2F, at 00:02EC in place of call ReadJoypadState (with traps): the joypad, then what the traps make of it
TrapJoypadHook:
#IF TRAPS
    jr   TrapJoypad
#ENDIF
    ret

#IF TRAPS
TrapHarmFar:                    ; chest item $67 (TrapDamage): a harmful trap of an enabled kind
    xor  a
    jr   TrapFar
TrapRupoorFar:                  ; chest items $68 and $77-$7E (TrapRupees): a rupoor
    ld   a, $03
    jr   TrapFar
TrapMinusFar:                   ; chest items from MINUS_FIRST: a minus drop
    ld   a, $0F
    jr   TrapFar
RupoorMessageFar:               ; BuildItemMessage (message.asm), items $68 and $77-$7E
    ld   a, $0C
    jr   TrapFar
TrapFrameFar:                   ; MainLoop: Link's tint while he is frozen or locked
    ld   a, $09
    jr   TrapFar

TrapJoypad:
    call $281E                  ; ReadJoypadState
    ld   a, $06
TrapFar:
    ld   [$DE03], a
    ld   a, TRAP_BANK
    ld   [$DE01], a             ; wFarcallBank
    ld   a, $40
    ld   [$DE02], a
    ld   a, $3E
    ld   [$DE04], a             ; wFarcallReturnBank
    jp   $0BD7

KeyFound:                       ; chest.asm: one more small key found in dungeon a (patches/traps.py). Keeps bc, de
    push bc
    push de
    ld   b, a
    ld   hl, $4012
    ld   a, TRAP_BANK
    call FarBank                ; extra.asm
    pop  de
    pop  bc
    ret
#ENDIF
