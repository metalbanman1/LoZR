import os
import assembler
from assembler import ASM, Assembler

# Bank and address of the extra item buttons code (patches/controls.asm).
# Bank $37 only holds photo album code up to $5CE3 in the original game.
CONTROLS_BANK = 0x37
CONTROLS_ADDR = 0x5D00  # bank $37: free from $5CE3 in the original game, up to the map bar code at $6800
# Bank 0: free bytes at the end, used for a trampoline into the controls bank.
FARCALL_ADDR = 0x3FEF
# Bank $20: free bytes after the tables that patches.inventory adds (advancedInventorySubscreen uses $7F00+).
HUD_STUB_ADDR = 0x7EA0
POWER_FLASH_STUB_ADDR = 0x7EC0  # bank $20, after the HUD stub


# Bank 2: free bytes after the code of the original game (ends at $7CA0).
LIFT_STUB_ADDR = 0x7D00


def fixShieldDisplay(rom):
    """Link's sprite shows the shield he owns, also when it is not equipped (from Super Awakening)."""
    rom.patch(0x00, 0x1A9A, ASM("ld a, [$C15A]"), ASM("ld a, [$DB44]"))


def used(settings):
    """Is controls.asm in the ROM? (addControls)"""
    from patches.weapons import superWeaponItems
    return bool(settings.itembuttons or settings.dashbutton or settings.quickdash != 'none' or settings.quicklift or settings.quickrestock
                or settings.pseudoboots or settings.steerdash or 'b' in superWeaponItems(settings))


def setConstants(settings):
    """Assembler constants for controls.asm, and for the bank $3E main loop hook (multiworld.asm)."""
    assembler.const("ITEM_BUTTONS", 1 if settings.itembuttons or settings.dashbutton else 0)
    assembler.const("CONTROLS_READ", 1 if used(settings) else 0)  # (it reads the joypad: ControlsReadJoypad)
    assembler.const("CONTROLS_AFTER_FRAME", CONTROLS_ADDR + 3)  # ControlsAfterFrame (controls.asm's 2nd jump)
    # Dash button: an extra button (bit in the controller 2 layout, see wP2Raw) that runs while held
    dash_mask = {'x': 0x10, 'y': 0x20, 'l1': 0x02, 'r1': 0x01, 'l2': 0x04, 'r2': 0x08}.get(settings.dashbutton, 0)
    assembler.const("DASH_BUTTON", 1 if dash_mask else 0)
    assembler.const("DASH_MASK", dash_mask)
    assembler.const("DASH_KEEP_MASK", 0xFF ^ dash_mask)
    assembler.const("DASH_NEEDS_BOOTS", 0 if settings.pseudoboots else 1)
    assembler.const("START_RUN", 1 if dash_mask or settings.pseudoboots else 0)
    # Pseudo boots run with the quick dash double tap (also without the boots)
    assembler.const("PSEUDO_BOOTS", 1 if settings.pseudoboots else 0)
    from patches.weapons import superWeaponItems
    assembler.const("BOOTS_RUN_CHARGE", 0x01 if 'b' in superWeaponItems(settings) else 0x20)  # patchSuperWeapons
    assembler.const("QUICK_DASH", 1 if settings.quickdash in ('dash', 'both') or settings.pseudoboots else 0)
    assembler.const("QUICK_JUMP", 1 if settings.quickdash in ('jump', 'both') else 0)
    assembler.const("QUICK_DOUBLE_TAP", 1 if settings.quickdash != 'none' or settings.pseudoboots else 0)
    assembler.const("STEER_DASH", 1 if settings.steerdash else 0)
    assembler.const("QUICK_LIFT", 1 if settings.quicklift else 0)
    assembler.const("QUICK_RESTOCK", 1 if settings.quickrestock else 0)
    assembler.const("SEASHELL_SENSOR", 1 if settings.seashellsensor else 0)
    from patches.freecamera import BANK as FC_BANK, CODE_ADDR as FC_ADDR
    assembler.const("FREE_CAMERA", 1 if settings.freecamera else 0)
    assembler.const("FREE_CAMERA_BANK", FC_BANK)
    assembler.const("FREE_CAMERA_HI", FC_ADDR >> 8)
    assembler.const("FREE_CAMERA_LO", FC_ADDR & 0xFF)
    assembler.const("FREE_CAMERA_FA", FC_ADDR + 3)
    from patches import banks
    assembler.const("CUTS_BANK", banks.CAMERA_CUTS)  # patches/freecamera.py CUT_SRC
    assembler.const("WARP_LOG_BANK", banks.WARP_LOG)  # patches/warplog.py
    assembler.const("ITEM_NAMES_BANK", banks.ITEM_NAMES)  # patches/bank3e.asm/itemnames.asm
    assembler.const("GOAL_MIX_BANK", banks.GOAL_MIX)  # patches/bank3e.asm/goalmixcount.asm
    assembler.const("BOSS_SOULS_BANK", banks.BOSS_SOULS)  # patches/bank3e.asm/bosssoulcheck.asm
    assembler.const("SOLVED_JINGLE_BANK", banks.SOLVED_JINGLE)  # patches/bank3e.asm/solvedjingle.asm
    assembler.const("PAUSE_SCREEN_BANK", banks.PAUSE_SCREEN)  # patches/bank3e.asm/pausescreen.asm
    from locations.items import TRIFORCE_PIECES_NEEDED
    # Triforce hunt: the pieces needed to win, in BCD (0: off)
    assembler.const("TRIFORCE_HUNT", int(str(TRIFORCE_PIECES_NEEDED), 16) if settings.goal == "triforce" else 0)
    from locations.constants import CHEST_ITEMS
    assembler.const("START_ITEM_1", CHEST_ITEMS[settings.startitem1] if settings.startitem1 else 0xFF)
    assembler.const("START_ITEM_2", CHEST_ITEMS[settings.startitem2] if settings.startitem2 else 0xFF)
    from itempool import startsWithGoldenLeaves
    assembler.const("START_GOLDEN_LEAVES", 4 if startsWithGoldenLeaves(settings) else 0)
    # Hell logic uses the boots' jump in midair in side view (logic/dungeon5.py): it stays in the game there (SideRun)
    assembler.const("MIDAIR_JUMP", 1 if settings.logic == 'hell' else 0)
    assembler.const("ENEMY_STATS_RAMP", 1 if settings.enemydamage == 'ramp' else 0)


def addFarCall37(rom):
    """FarCall37 (bank 0): call hl in bank $37 and return to the bank in wCurrentBank. Installed once."""
    code = ASM("""
        ld   a, [$DBAF]
        push af
        ld   a, $37
        call $080C
        call jumpHL
        pop  af
        jp   $080C
    jumpHL:
        jp   hl
    """, FARCALL_ADDR)
    if rom.banks[0][FARCALL_ADDR:FARCALL_ADDR + 17].hex().upper() == code.upper():
        return
    rom.patch(0x00, FARCALL_ADDR, "00" * 17, code)


def addControls(rom, settings):
    """Extra item buttons and the quick dash/jump/lift/restock options, see controls.asm.
    setConstants() must have been called before."""
    asm = Assembler()
    asm.processFile(os.path.dirname(__file__), "controls.asm", base_address=CONTROLS_ADDR, bank=CONTROLS_BANK)
    asm.link()
    sections = list(asm.getSections())
    assert len(sections) == 1
    code = sections[0].data
    from patches.mapbar import COMPASS_ADDR
    assert CONTROLS_ADDR + len(code) <= COMPASS_ADDR, "controls code too large: %d bytes" % len(code)
    bank = rom.banks[CONTROLS_BANK]
    start = CONTROLS_ADDR - 0x4000
    assert all(b == 0 for b in bank[start:start + len(code)]), "bank $37 space is not free"
    bank[start:start + len(code)] = code

    addFarCall37(rom)

    # ReadJoypadState: replace the joypad reading with the controls code. Its ret at 00:2886 stays: the jr at 00:2822
    # (taken while the room scrolls) lands there.
    rom.patch(0x00, 0x2852, 0x2886, ASM("""
        ld   hl, $%04X
        call $%04X
        ret
    """ % (CONTROLS_ADDR, FARCALL_ADDR)), fill_nop=True)

    if settings.quicklift:
        # Where Link pushes against an object and the game checks for a liftable rock (02:72D1), tell the
        # controls code. Keeps the original behaviour, including LADXR's removal of the "heavy" message.
        skip_message = rom.banks[0x02][0x32D3] == 0x18  # patches.aesthetics.removeNagMessages turned the jr nz into a jr
        rom.patch(0x02, 0x32D1, "FE20" + ("18" if skip_message else "20") + "25", ASM("call $%04X\nnop" % LIFT_STUB_ADDR))
        # Liftable objects (as UsePowerBracelet, 00:2139): rocks and pots ($20), pots on switches ($8E) and, outdoors,
        # bushes ($5C)
        rom.patch(0x02, LIFT_STUB_ADDR - 0x4000, "00" * 40, ASM("""
            cp   $20
            jr   z, heavy
            cp   $8E
            jr   z, liftable
            cp   $5C
            jr   nz, skip
            ld   a, [$DBA5]     ; wIsIndoor
            and  a
            jr   nz, skip
        liftable:
            ld   a, $01
            ld   [$DE36], a
            jr   skip
        heavy:
            ld   a, $01
            ld   [$DE36], a
            ld   a, $20
            %s
        skip:
            inc  sp
            inc  sp
            jp   $72FA
        """ % ("jr skip" if skip_message else "ret"), LIFT_STUB_ADDR), fill_nop=True)

    if settings.steerdash:
        # A running Link crashes when the whole side of him hits something: only the side he runs to (02:74B8; he could only
        # touch that one). wCollisionType: bits 0-1 up or down, 2-3 left or right
        rom.patch(0x02, 0x34B8, "FA33C1E603FE032808FA33C1E60CFE0CC0", ASM("""
            ld   hl, $C133
            ldh  a, [$FF9E]     ; hLinkDirection
            bit  1, a
            ld   a, $0C
            jr   z, side
            ld   a, $03
        side:
            ld   e, a
            and  [hl]
            cp   e
            ret  nz
        """, 0x74B8))

    if not (settings.itembuttons or settings.dashbutton):
        return
    # DrawInventorySlots: in normal gameplay the HUD shows the items bound to Y and X instead of B and A.
    rom.patch(0x20, 0x1C9E, ASM("ld hl, $DB00\nadd hl, bc\nld a, [hl]"), ASM("call $%04X\nnop\nnop" % HUD_STUB_ADDR))
    rom.patch(0x20, HUD_STUB_ADDR - 0x4000, "00" * 30, ASM("""
        ld   hl, $DB00
        add  hl, bc
        ld   a, c
        cp   $02
        jr   nc, normal
        ld   a, [$DB95]
        cp   $0B
        jr   nz, normal
        ld   a, [$DE20]
        cp   $C3
        jr   nz, normal
        ld   hl, $DE2A
        add  hl, bc
    normal:
        ld   a, [hl]
        ret
    """, HUD_STUB_ADDR), fill_nop=True)
    # The Piece of Power makes the sword's slot flash (20:635E reads B and A from $DB00): when the HUD shows the Y/X
    # bindings instead, look for the sword there, so the flash is on the slot that shows it (or nowhere)
    rom.patch(0x20, 0x235E, "2100DB", ASM("call $%04X" % POWER_FLASH_STUB_ADDR))
    rom.patch(0x20, POWER_FLASH_STUB_ADDR - 0x4000, "00" * 24, ASM("""
        ld   hl, $DB00
        ld   a, d
        cp   $02            ; 2: the HUD's slots (12: the pause screen's)
        ret  nz
        ld   a, [$DB95]
        cp   $0B
        ret  nz
        ld   a, [$DE20]
        cp   $C3
        ret  nz
        ld   hl, $DE2A
        ret
    """, POWER_FLASH_STUB_ADDR), fill_nop=True)

def fasterWalking(rom):
    """Walking speed: HorizontalIncrementForLinkPosition / VerticalIncrementForLinkPosition (02:48C5 / 02:48E5),
    the normal walking rows (the Piece of Power rows after them stay). $10 straight, $0C diagonal -> $13, $0E."""
    rom.patch(0x02, 0x08C5, "0010F000000CF400000CF40000000000", "0013ED00000EF200000EF20000000000")
    rom.patch(0x02, 0x08E5, "00000000F0F4F400100C0C0000000000", "00000000EDF2F200130E0E0000000000")
