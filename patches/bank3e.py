import os
import binascii
from assembler import ASM, Assembler
from utils import formatText


def hasBank3E(rom):
    return rom.banks[0x3E][0] != 0x00

# Bank $3E is used for large chunks of custom code.
#   Mainly for new chest and dropped items handling.
def addBank3E(rom, seed, settings):
    # No default text for getting the bow, so use an unused slot.
    rom.texts[0x89] = formatText("Found the {BOW}!")
    rom.texts[0xD9] = formatText("Found the {BOOMERANG}!")  # owl text slot reuse
    rom.texts[0xBE] = rom.texts[0x111]  # owl text slot reuse to get the master skull message in the first dialog group
    rom.texts[0xC8] = formatText("Found {BOWWOW}! Which monster put him in a chest? He is a good boi, and waits for you at the Swamp.")
    rom.texts[0xC9] = 0xC0A0  # Custom message slot
    rom.texts[0xCA] = formatText("Found {ARROWS_10}!")
    rom.texts[0xCB] = formatText("Found a {SINGLE_ARROW}... joy?")

    # Create a trampoline to bank 0x3E in bank 0x00.
    # There is very little room in bank 0, so we set this up as a single trampoline for multiple possible usages.
    # the A register is preserved and can directly be used as a jumptable in page 3E.
    # Trampoline at rst 8
    # the A register is preserved and can directly be used as a jumptable in page 3E.
    rom.patch(0, 0x0008, "0000000000000000000000000000", ASM("""
        ld   h, a
        ld   a, [$DBAF]
        push af
        ld   a, $3E
        call $080C ; switch bank
        ld   a, h
        jp $4000
    """), fill_nop=True)

    # Special trampoline to jump to the damage-entity code, we use this from bowwow to damage instead of eat.
    rom.patch(0x00, 0x0018, "000000000000000000000000000000", ASM("""
        ld   a, $03
        ld   [$2100], a
        call $71C0
        ld   a, [$DBAF]
        ld   [$2100], a
        ret
    """))

    import patches.controls
    patches.controls.addFarCall37(rom)  # (FarBank in extra.asm: code in a feature's own bank)
    my_path = os.path.dirname(__file__)
    asm = Assembler()
    asm.processFile(os.path.join(my_path, "bank3e.asm"), "main.asm", base_address=0x4000, bank=0x3E)
    # 3E:3000-32FF (between the seed and settings at 2F00 and the multiworld flags at 3300): wallets, dungeon names
    asm.processFile(os.path.join(my_path, "bank3e.asm"), "wallet.asm", base_address=0x7000, bank=0x3E)
    # 3E:3620-37FF (between the multiworld flags and the dropped key types): code moved out of the main section
    asm.processFile(os.path.join(my_path, "bank3e.asm"), "extra.asm", base_address=0x7620, bank=0x3E)
    # 3E:3E40-3FFF (after the room tables at 3800 and 3B16): enemy sanity (patches/enemydrops.py)
    asm.processFile(os.path.join(my_path, "bank3e.asm"), "enemies.asm", base_address=0x7E40, bank=0x3E)
    # the item names, in a bank of their own (ItemNameFar)
    from patches import banks
    import patches.freecamera
    patches.freecamera.expandRom(rom)
    asm.processFile(os.path.join(my_path, "bank3e.asm"), "itemnames.asm", base_address=0x4000, bank=banks.ITEM_NAMES)
    # features' code in banks of their own (called with FarBank, extra.asm)
    asm.processFile(os.path.join(my_path, "bank3e.asm"), "goalmixcount.asm", base_address=0x4000, bank=banks.GOAL_MIX)
    asm.processFile(os.path.join(my_path, "bank3e.asm"), "bosssoulcheck.asm", base_address=0x4000, bank=banks.BOSS_SOULS)
    asm.processFile(os.path.join(my_path, "bank3e.asm"), "solvedjingle.asm", base_address=0x4000, bank=banks.SOLVED_JINGLE)
    import patches.pausescreen
    patches.pausescreen.setConstants(rom)  # (the leaf tile, unless a graphics pack took it)
    asm.processFile(os.path.join(my_path, "bank3e.asm"), "pausescreen.asm", base_address=0x4000, bank=banks.PAUSE_SCREEN)
    asm.link()
    for section in asm.getSections():
        if section.bank in (banks.ITEM_NAMES, banks.GOAL_MIX, banks.BOSS_SOULS, banks.SOLVED_JINGLE, banks.PAUSE_SCREEN):
            if section.bank == banks.PAUSE_SCREEN:
                assert 0x4000 + len(section.data) <= patches.pausescreen.INSTRUMENT_SHEET, "pause screen code reaches its sheets"
            assert len(section.data) <= 0x4000, hex(len(section.data))
            assert not any(rom.banks[section.bank][0:len(section.data)])
            rom.banks[section.bank][0:len(section.data)] = section.data
            continue
        assert section.bank == 0x3E
        if section.base_address == 0x7000:
            assert len(section.data) <= 0x300, hex(len(section.data))
            rom.banks[section.bank][0x3000:0x3000 + len(section.data)] = section.data
            continue
        if section.base_address == 0x7620:
            assert len(section.data) <= 0x1E0, hex(len(section.data))
            rom.banks[section.bank][0x3620:0x3620 + len(section.data)] = section.data
            continue
        if section.base_address == 0x7E40:
            assert len(section.data) <= 0x1C0, hex(len(section.data))
            assert not any(rom.banks[section.bank][0x3E40:0x3E40 + len(section.data)])
            rom.banks[section.bank][0x3E40:0x3E40 + len(section.data)] = section.data
            continue
        assert section.base_address == 0x4000
        assert len(section.data) < 0x2F00, hex(len(section.data))
        rom.banks[section.bank][0:len(section.data)] = section.data
    # Setup 0x13 entity handler
    global SWORD_TABLES
    SWORD_TABLES = (asm.getLabel("SwordClassTable")[0], asm.getLabel("SwordAmountTable")[0])  # patches/swords.py
    global ITEM_SPRITE_TABLES  # patches/enemydrops.py (the item marker)
    ITEM_SPRITE_TABLES = {name: asm.getLabel(name)[0] for name in (
        "ItemSpriteTable", "LargeItemSpriteTable", "ItemMessageTable", "WalletSprites")}
    global RUPEE_COLOR_TABLE  # patches/rupees.py
    RUPEE_COLOR_TABLE = asm.getLabel("RupeeColorTable")[0]
    # (every item has its message: dialogue 0 is Tarin's "Whoa, boy!", what an entry left out would say)
    from locations.constants import CHEST_ITEMS
    from locations.items import MINUS_ITEMS  # (no message)
    messages = ITEM_SPRITE_TABLES["ItemMessageTable"] - 0x4000
    for item, index in CHEST_ITEMS.items():
        if index is not None and item not in MINUS_ITEMS:
            address = messages + index
            assert address < asm.getLabel("RenderDroppedKey")[0] - 0x4000 and rom.banks[0x3E][address], f"no message for {item}"
    addr, bank = asm.getLabel("NightmareMinibossHandler")
    rom.patch(0x20, 0x0000 + 0x13 * 3, "D85903", ASM(f"dw {addr}\ndb {bank}"))
    rom.patch(0x03, 0x0013, "11", "50")  # physics flags
    rom.patch(0x03, 0x00FB + 0x13, "01", "00")  # hitbox flags
    rom.patch(0x03, 0x01F6 + 0x13, "00", "26")  # healthgroup
    rom.patch(0x03, 0x02F1 + 0x13, "00", "80")  # option1
    # 3E:3300-3616: Multiworld flags per room (for both chests and dropped keys)
    # 3E:3800-3B16: DroppedKey item types
    # 3E:3B16-3E2C: Owl statue or trade quest items
    # 3E:3E30-3E32: 5 and 10 seashell rewards
    # 3E:3E33-3EXX: Nightmare miniboss settings

    # Put 20 rupees in all owls by default.
    rom.patch(0x3E, 0x3B16, "00" * 0x316, "1C" * 0x316)

    if seed:
        shortSeed = seed[:0x20]
        rom.patch(0x3E, 0x2F00, "00" * len(shortSeed), binascii.hexlify(shortSeed))

    if settings and not settings.race:
        shortSettings = settings.getShortString().encode('utf-8')
        rom.patch(0x3E, 0x2F20, "00", binascii.hexlify(len(shortSettings).to_bytes(1, 'little')))
        rom.patch(0x3E, 0x2F21, "00" * len(shortSettings), binascii.hexlify(shortSettings))

    # Prevent the photo album from crashing due to serial interrupts
    rom.patch(0x28, 0x00D2, ASM("ld a, $09"), ASM("ld a, $01"))
