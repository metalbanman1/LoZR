"""Checks left (setting checksleft): the status bar shows how many checks are left in the room Link is in, and a green
check once none are.

The LoZR core does all of it: it finds the table below in the ROM (the signature at the start of bank CHECKS_LEFT),
counts the current room's checks each frame, and draws the bar's middle part its own way: the X item's box 5 pixels to
the left, a chest and the count in the upper row, the rupee beside its count in the lower one (display.c lozr_bar_line).
The game's own bar stays as it is in its memory, so without the LoZR core nothing changes.
"""
from locations.keyLocation import KeyLocation
from locations.overworldTrees import treeTiles
from locations.pot import Pot
from patches import banks
from patches.fishingMinigame import FISH_JUNK, FISH_STATUS
from patches.mapbar import checkFlag
from roomEditor import RoomEditor

SIGNATURE = b"LoZR checks left"
COLORS, DIGITS, CHEST, CHECK, RAM, FLAGS, INDEX, LISTS = 0x10, 0x20, 0x70, 0x80, 0x88, 0x92, 0x100, 0x900


def _rgb(r, g, b):
    return (r | g << 5 | b << 10).to_bytes(2, "little")


# 4 colors each (0 of the chest: its outline; the bar's own yellow stands for $8000), RGB555
CHEST_COLORS = _rgb(0, 0, 0) + b"\x00\x80" + _rgb(27, 21, 4) + _rgb(17, 10, 0)
CHECK_COLOR = _rgb(2, 17, 5)
# The narrow digits of the rupee count (patches/wallets.asm NarrowDigits), 5 pixels wide, bits 7-3
NARROW_DIGITS = bytes.fromhex(
    "0070D8D8D8D87000" "0030703030303000" "0070D8183060F800" "00F018701818F000" "00385898F8181800"
    "00F8C0F01818F000" "0070C0F0D8D87000" "00F8183030606000" "0070D870D8D87000" "0070D8D878187000")
CHEST_ROWS = ["00000000", "01111110", "01111110", "02222220", "03322330", "02333320", "00000000"]
CHECK_ROWS = [0x00, 0x02, 0x06, 0x8C, 0xD8, 0x70, 0x20, 0x00]

# Checks one can get in a second room too (locations/droppedKey.py): the key that falls down the pit in Angler's Tunnel,
# the bosses of Angler's Tunnel and Eagle's Tower in the rooms they are fought in
SECOND_ROOMS = {"0x169": 0x17C, "0x166": 0x1FF, "0x223": 0x2E8}
FISHERMAN, MARIN = 0x54, 0x3E  # entities


def _roomsOf(rom, item):
    rooms = {item.room}
    if item.nameId in SECOND_ROOMS:
        rooms.add(SECOND_ROOMS[item.nameId])
    elif item.nameId == "0x2B1":  # the fishing game (a room of its own): where the fisherman sits, too
        rooms.update(room for room in range(0x100) if RoomEditor(rom, room).hasEntity(FISHERMAN))
    elif item.nameId == "0x092" and RoomEditor(rom, 0x0DC).hasEntity(MARIN):  # Marin sings in Animal Village too
        rooms.add(0x0DC)
    return rooms


def addChecksLeft(rom, iteminfo_list, camera, skip_fishing=False):
    import patches.freecamera
    patches.freecamera.expandRom(rom)
    rooms = {}
    for item in iteminfo_list:
        if isinstance(item, KeyLocation) or item.room is None:
            continue
        if isinstance(item, Pot):  # pots, bushes, rocks, trees, enemies: a bit each in SRAM (patches/bank3e.asm/pots.asm)
            for room in {tile[0] for tile in treeTiles(item.room, item.x, item.y)} if item.kind == "tree" else {item.room}:
                rooms.setdefault(room, ({}, set()))[1].add(item.index)  # (a tree on a room line: in both)
            continue
        flag = checkFlag(item.nameId)
        if flag is not None:
            for room in _roomsOf(rom, item):  # (the tunic fairy gives her two at once: one flag, two checks)
                rooms.setdefault(room, ({}, set()))[0][item.nameId] = flag
                if skip_fishing and item.nameId == "0x2B1":  # his other 4 fish
                    rooms[room][0].update({mask: (FISH_STATUS, mask, 0) for mask in FISH_JUNK})

    data = bytearray(LISTS)
    data[0:len(SIGNATURE)] = SIGNATURE
    data[COLORS:COLORS + 10] = CHEST_COLORS + CHECK_COLOR
    data[DIGITS:DIGITS + 80] = NARROW_DIGITS
    for y, row in enumerate(CHEST_ROWS):
        for x, c in enumerate(row):
            data[CHEST + y * 2] |= (int(c) & 1) << (7 - x)
            data[CHEST + y * 2 + 1] |= (int(c) >> 1) << (7 - x)
    data[CHECK:CHECK + 8] = bytes(CHECK_ROWS)
    for n, address in enumerate((0xB300, 0xB400, 0xB500, 0xB501, 0xD9DE)):  # POT_PEND, _SAVED, _TAG, _SIGN, _SESSION
        data[RAM + n * 2:RAM + n * 2 + 2] = address.to_bytes(2, "little")
    data[FLAGS] = 1 if camera else 0  # bit 0: hMapRoom can be a room around while the camera runs its entities
    lists = {}
    for room in sorted(rooms):
        flags, spots = rooms[room]
        body = bytes([len(flags), len(spots)])
        for address, mask, alternate in sorted(flags.values()):
            body += address.to_bytes(2, "little") + bytes([mask]) + (alternate or 0).to_bytes(2, "little")
        for index in sorted(spots):
            body += index.to_bytes(2, "little")
        if body not in lists:
            lists[body] = len(data)
            data += body
        assert room < 0x400
        data[INDEX + room * 2:INDEX + room * 2 + 2] = (0x4000 + lists[body]).to_bytes(2, "little")
    bank = rom.banks[banks.CHECKS_LEFT]
    assert len(data) <= 0x4000 and not any(bank[:len(data)]), "checks left: %d bytes" % len(data)
    bank[:len(data)] = data
    # The Piece of Power's flash on the sword in the bar's right slot (20:633A): with the box, 5 pixels to the left
    assert rom.banks[0x20][0x233B] == 0x38
    rom.banks[0x20][0x233B] = 0x33
