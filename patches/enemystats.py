"""Enemy health and damage (settings enemyhealth, enemydamage).

Easier / Harder / Random: every health group used by regular enemies (patches.enemizer.ENEMIES) gets
its own random multiplier: 50-100%, 100-300% or 50-300% (InitialHealthForGroup and
EntityDamagesForGroup in bank 3; bosses and minibosses have their own groups and stay as they are).

Ramp: multiplied by (4 + instruments) / 4, from normal up to 3x with 8 instruments (code in bank $37):
- health: where the game sets an entity's health as it makes it (ConfigureEntityHealth, 03:4895);
- damage: when Link was just hit by an enemy (the invincibility counter went up), the damage that is
  waiting to be subtracted is multiplied: every frame, from the bank $3E main loop (multiworld.asm,
  ENEMY_STATS_RAMP).
"""
import binascii
from assembler import ASM
from patches.enemizer import ENEMIES
import patches.controls

HEALTH_GROUP_FOR_ENTITY = 0x01F6  # bank 3
INITIAL_HEALTH = 0x07BC
DAMAGE = 0x07F1
GROUP_COUNT = 0x35
RANGES = {'easier': (0.5, 1.0), 'harder': (1.0, 3.0), 'random': (0.5, 3.0)}
RAMP_BANK, RAMP_ADDR, RAMP_END = 0x37, 0x7C00, 0x7E00
HEALTH_STUB = 0x5110  # bank 3: in the unused chest code (after patches/bomb.py's)
LAST_INVINCIBLE = 0xDEC4


def enemyGroups(rom):
    """Health groups of the regular enemies, without groups that other entities with health use too."""
    bank = rom.banks[0x03]
    groups = {bank[HEALTH_GROUP_FOR_ENTITY + e] for e in ENEMIES}
    return sorted(g for g in groups if g < GROUP_COUNT and bank[INITIAL_HEALTH + g] not in (0x00, 0xFF))


def _scaleTable(rom, rnd, table, groups, mode):
    low, high = RANGES[mode]
    bank = rom.banks[0x03]
    for g in groups:
        value = bank[table + g]
        if value in (0, 0xFF):
            continue
        bank[table + g] = max(1, min(0xFE, round(value * rnd.uniform(low, high))))


def needsRamp(settings):
    return settings.enemyhealth == 'ramp' or settings.enemydamage == 'ramp'


def changeEnemyStats(rom, rnd, settings):
    groups = enemyGroups(rom)
    if settings.enemyhealth in RANGES:
        _scaleTable(rom, rnd, INITIAL_HEALTH, groups, settings.enemyhealth)
    if settings.enemydamage in RANGES:
        _scaleTable(rom, rnd, DAMAGE, groups, settings.enemydamage)
    if not needsRamp(settings):
        return
    flags = bytes(1 if g in groups else 0 for g in range(GROUP_COUNT))
    damage = """
        ld   hl, $%(last)04X
        ld   a, [$DBC7]         ; wInvincibilityCounter
        ld   e, [hl]
        ld   [hl], a
        cp   e
        ret  z
        ret  c                  ; not just hit
        ld   hl, $DB94          ; wSubtractHealthBuffer
        ld   a, [hl]
        and  a
        ret  z
        call scale
        ld   [hl], a
    """
    labels = {}
    code = ASM(("""
        ; $7C00, each frame
    """ + ("    call Instruments\n" + damage if settings.enemydamage == 'ramp' else "") + """
        ret

    ; entity bc was just made: its health. Keeps bc
    NewHealth:
        ld   hl, $C4D0          ; wEntitiesHealthGroup
        add  hl, bc
        ld   a, [hl]
        cp   $%(count)02X
        ret  nc
        ld   e, a
        ld   d, $00
        ld   hl, groupFlags
        add  hl, de
        ld   a, [hl]
        and  a
        ret  z
        call Instruments
        ld   hl, $C360          ; wEntitiesHealthTable
        add  hl, bc
        ld   a, [hl]
        call scale
        ld   [hl], a
        ret

    ; d = the instruments Link has
    Instruments:
        ld   d, $00
        ld   e, $08
        ld   hl, $DB65
    countLoop:
        ldi  a, [hl]
        and  $02
        jr   z, noInstrument
        inc  d
    noInstrument:
        dec  e
        jr   nz, countLoop
        ret

    ; a = a * (4 + d) / 4, at most $FE; keeps hl, bc, d
    scale:
        push hl
        push bc
        ld   c, a
        ld   b, $00
        ld   hl, $0000
        ld   a, d
        add  a, $04
    mulLoop:
        add  hl, bc
        dec  a
        jr   nz, mulLoop
        srl  h
        rr   l
        srl  h
        rr   l
        ld   a, h
        and  a
        ld   a, l
        jr   z, noClamp
        ld   a, $FE
    noClamp:
        cp   $FF
        jr   c, done
        ld   a, $FE
    done:
        pop  bc
        pop  hl
        ret
    groupFlags:
        db   %(flags)s
    """) % {"count": GROUP_COUNT, "last": LAST_INVINCIBLE, "flags": ", ".join("$%02X" % f for f in flags)}, RAMP_ADDR, labels)
    code = binascii.unhexlify(code)
    start = RAMP_ADDR - 0x4000
    assert RAMP_ADDR + len(code) <= RAMP_END, "enemy ramp code too large"
    assert all(b == 0 for b in rom.banks[RAMP_BANK][start:start + len(code)])
    rom.banks[RAMP_BANK][start:start + len(code)] = code
    patches.controls.addFarCall37(rom)
    if settings.enemyhealth == 'ramp':
        # 03:48A6: its health, a, goes into the table. Bank 3 can be here by a callsb, with another bank's number in wCurrentBank, the
        # one FarCall37 comes back to: 3 for the call
        rom.patch(0x03, 0x08A6, "2160C30977D1C9", ASM("jp $%04X" % HEALTH_STUB), fill_nop=True)
        stub = ASM("""
            ld   hl, $C360
            add  hl, bc
            ld   [hl], a
            ld   a, [$DBAF]
            push af
            ld   a, $03
            ld   [$DBAF], a
            ld   hl, $%04X
            call $%04X
            pop  af
            ld   [$DBAF], a
            pop  de
            ret
        """ % ({k.upper(): v for k, v in labels.items()}["NEWHEALTH"], patches.controls.FARCALL_ADDR))
        rom.patch(0x03, HEALTH_STUB - 0x4000, "00" * (len(stub) // 2), stub)
