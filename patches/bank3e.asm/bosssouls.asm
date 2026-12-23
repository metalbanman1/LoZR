; patches/bosssouls.py (moved out of chest.asm: bank $3E's main section is full)
BossSoulCheck:
    ; EntityInitHandler (03:48B5, patches/bosssouls.py): returns l = 0 to load a boss, 1 to not load the entity,
    ; 2 to load another entity. Bosses do not load when beaten (as the game) or without their soul; then the
    ; dungeon is remembered ($DD7A-$DD7B) and its instrument does not load either.
    push de
    ld   hl, $4000          ; BossSoulCheckMain (bosssoulcheck.asm, in its own bank): l comes back
    ld   a, BOSS_SOULS_BANK
    call FarBank
    pop  de
    ret
