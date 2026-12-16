from assembler import ASM

# Level 3 and 4 swords, and silver arrows (settings swords4, silverarrows, silvernightmare).
#
# Damage works in two steps (03:71C0): the enemy's health group and the attack's damage type give a damage class
# (Data_003_43EC, 16 types per group), and the damage type and class give the damage (Data_003_473C, 8 per type).
# The game never uses damage types 3, 4, 13, 14 and 15: they become the new attacks.
CLASS_TABLE = 0x03EC
AMOUNT_TABLE = 0x073C
HEALTH_GROUPS = 53

SWORD_L2, SWORD_L2_BOOSTED, ARROW = 0x01, 0x02, 0x05
SWORD_L3, SWORD_L3_BOOSTED, SWORD_L4, SWORD_L4_BOOSTED, SILVER_ARROW = 0x03, 0x04, 0x0D, 0x0E, 0x0F

SILVER_ARROWS_BIT = 2  # in $DB6D (wCollectedTunics: bit 0 red, bit 1 blue)


def _addDamageType(rom, new_type, base_type, factor, divisor=1):
    bank = rom.banks[0x03]
    for group in range(HEALTH_GROUPS):
        bank[CLASS_TABLE + group * 16 + new_type] = bank[CLASS_TABLE + group * 16 + base_type]
    for damage_class in range(8):
        amount = bank[AMOUNT_TABLE + base_type * 8 + damage_class]
        if 0 < amount < 0x40:  # 64 and up are special (instant kills, stun $FF, burn $FE...)
            amount = min(-(-amount * factor // divisor), 0x3F)  # rounded up
        bank[AMOUNT_TABLE + new_type * 8 + damage_class] = amount


def patchSwords(rom):
    # Each sword adds the damage of the L1 sword: L1 1, L2 2, L3 3, L4 4. So L3 does 1.5x the L2 sword, L4 2x
    # (also when boosted: spin, dash, red tunic, piece of power)
    _addDamageType(rom, SWORD_L3, SWORD_L2, 3, 2)
    _addDamageType(rom, SWORD_L3_BOOSTED, SWORD_L2_BOOSTED, 3, 2)
    _addDamageType(rom, SWORD_L4, SWORD_L2, 2)
    _addDamageType(rom, SWORD_L4_BOOSTED, SWORD_L2_BOOSTED, 2)

    # Boosts add up (bank 3E SwordDamageTypeMain): it reads the class and damage of a normal hit from these copies
    import patches.bank3e
    class_table, amount_table = patches.bank3e.SWORD_TABLES
    assert (amount_table & 0xFF) + 32 <= 0x100
    bank3, bank3e = rom.banks[0x03], rom.banks[0x3E]
    for level, damage_type in enumerate((0x00, SWORD_L2, SWORD_L3, SWORD_L4)):
        for group in range(HEALTH_GROUPS):
            bank3e[class_table - 0x4000 + group * 4 + level] = bank3[CLASS_TABLE + group * 16 + damage_type]
        for damage_class in range(8):
            bank3e[amount_table - 0x4000 + level * 8 + damage_class] = bank3[AMOUNT_TABLE + damage_type * 8 + damage_class]

    # The damage type of a sword hit: sword level - 1, +1 when boosted. Now from a table (bank 3E SwordDamageType)
    rom.patch(0x03, 0x31B6, ASM("""
        ld   a, [wSwordLevel]
        jr   z, $01
        inc  a
        dec  a
        ld   [$C19E], a
    """), ASM("""
        ld   a, $24 ; SwordDamageType
        jr   z, $02
        ld   a, $25 ; SwordDamageTypeBoosted
        rst  8
    """), fill_nop=True)
    # The sword beam did the L2 damage: now the damage of the sword
    rom.patch(0x19, 0x0568, ASM("""
        ld   a, $01
        ld   [$C19E], a
    """), ASM("""
        ld   a, $24 ; SwordDamageType
        rst  8
    """), fill_nop=True)
    # Sword beams from the L2 sword up (was: only the L2 sword)
    rom.patch(0x00, 0x156F, ASM("cp $02\nret nz"), ASM("cp $02\nret c"))


def patchSilverArrows(rom, needed_for_nightmare):
    # Silver arrows do 2x the damage of arrows
    _addDamageType(rom, SILVER_ARROW, ARROW, 2)
    rom.patch(0x03, 0x2A43, ASM("""
        ld   a, $05
        ld   [$C19E], a
    """), ASM("""
        ld   a, $26 ; ArrowDamageType
        rst  8
    """), fill_nop=True)

    if needed_for_nightmare:
        # The last form of the Nightmare (Dethl) ignores hits until Link has the silver arrows
        rom.patch(0x15, 0x2F30, ASM("call $3B39"), ASM("call $7FE0"))
        rom.patch(0x15, 0x3FE0, "00" * 16, ASM("""
            ld   a, [$DB6D]
            and  $%02X
            jr   nz, DethlHurt
            ld   hl, $C410 ; wEntitiesIgnoreHitsCountdownTable
            add  hl, bc
            ld   [hl], $02
        DethlHurt:
            jp   $3B39 ; DefaultEnemyDamageCollisionHandler_trampoline
        """ % (1 << SILVER_ARROWS_BIT), 0x7FE0), fill_nop=True)
