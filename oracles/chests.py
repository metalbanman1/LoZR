"""The chests of both games: where each one is, and what is in it.

Each game has a table of chests by group (chestDataGroupTable, data/<game>/chestData.s): entries of 4 bytes,
  position (YX), room, treasure, treasure subid
ending with $ff. The treasure and subid together pick the item (constants/treasure.s, treasureObjectData.s).
"""
from . import rom as oracles_rom

GAMES = ("ages", "seasons")


class Chest:
    __slots__ = ("game", "group", "room", "position", "treasure", "subid", "offset")

    def __init__(self, game, group, room, position, treasure, subid, offset):
        self.game, self.group, self.room, self.position = game, group, room, position
        self.treasure, self.subid, self.offset = treasure, subid, offset

    @property
    def roomId(self):
        """The room as group<<8 | room, as the check table and the disassembly write it (e.g. 0x2f4)."""
        return self.group << 8 | self.room

    @property
    def contents(self):
        return self.treasure, self.subid

    def __repr__(self):
        return "Chest(%s %03x @%02x: %02x %02x)" % (self.game, self.roomId, self.position, self.treasure, self.subid)


def readChests(data, symbols=None):
    """All chests of both games in the combined ROM data."""
    symbols = symbols or oracles_rom.symbols()
    chests = []
    for game in GAMES:
        bank, table = symbols[game]["chestDataGroupTable"]
        table_offset = oracles_rom.romOffset(game, bank, table)
        for group in range(8):
            pointer = data[table_offset + group * 2] | data[table_offset + group * 2 + 1] << 8
            offset = oracles_rom.romOffset(game, bank, pointer)
            while data[offset] != 0xFF:
                position, room, treasure, subid = data[offset:offset + 4]
                chests.append(Chest(game, group, room, position, treasure, subid, offset))
                offset += 4
            # Groups can share their list (Ages groups 6 and 7): keep each chest once
    seen, unique = set(), []
    for chest in chests:
        if chest.offset not in seen:
            seen.add(chest.offset)
            unique.append(chest)
    return unique


def setContents(data, chest, treasure, subid):
    """Put an item in a chest (data: a bytearray of the ROM)."""
    data[chest.offset + 2] = treasure
    data[chest.offset + 3] = subid
    chest.treasure, chest.subid = treasure, subid
