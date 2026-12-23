from .itemInfo import ItemInfo
from .droppedKey import DroppedKey
from .constants import *
from checkMetadata import CheckMetadata, checkMetadataTable
from patches import banks

POT_BANK = banks.POTS       # patches/pots.py: the spot table at $4100, the items at $6000 (by the spot's index)
POT_ITEMS = 0x2000
DUNGEON_NAMES = {0: "Color Dungeon", 1: "Tail Cave", 2: "Bottle Grotto", 3: "Key Cavern", 4: "Angler's Tunnel",
                 5: "Catfish's Maw", 6: "Face Shrine", 7: "Eagle's Tower", 8: "Turtle Rock"}


OVERWORLD_AREAS = {}  # overworld room -> area name (the areas of patches/music.py)
for _name, _rooms in (
    ('Turtle Rock', (0x00, 0x01, 0x02, 0x10, 0x11, 0x12)),
    ('West Tal Tal Mountains', (0x03, 0x04, 0x05, 0x13, 0x14, 0x15)),
    ('Mt. Tamaranch', (0x06, 0x16)),
    ('East Tal Tal Mountains', (0x07, 0x08, 0x09, 0x0A, 0x0B, 0x0C, 0x0D, 0x17, 0x18, 0x19, 0x1A, 0x1B, 0x1C, 0x1D)),
    ("Eagle's Tower", (0x0E, 0x0F, 0x1E, 0x1F)),
    ('West Goponga Swamp', (0x20, 0x21, 0x30, 0x31)),
    ('Goponga Swamp', (0x22, 0x23, 0x24, 0x25, 0x32, 0x33, 0x34, 0x35)),
    ('Tal Tal Heights', (0x26, 0x27, 0x28, 0x29, 0x2A, 0x2B, 0x2C, 0x2D, 0x2E, 0x2F, 0x36, 0x37, 0x38, 0x39, 0x3A, 0x3B, 0x3C, 0x3D, 0x3E, 0x3F)),
    ('Mysterious Woods', (0x40, 0x41, 0x42, 0x43, 0x50, 0x51, 0x52, 0x53, 0x60, 0x61, 0x62, 0x63, 0x70, 0x71, 0x72, 0x73, 0x80)),
    ('Koholint Prairie', (0x44, 0x45, 0x54, 0x55, 0x64, 0x65, 0x74, 0x75)),
    ('Tabahl Wasteland and cemetery', (0x46, 0x47, 0x56, 0x57, 0x66, 0x67, 0x76, 0x77)),
    ('Kanalet Castle', (0x48, 0x49, 0x4A, 0x4B, 0x58, 0x59, 0x5A, 0x5B, 0x68, 0x69, 0x6A, 0x6B, 0x78, 0x79, 0x7A, 0x7B)),
    ('Rapids Ride', (0x4C, 0x4D, 0x4E, 0x4F, 0x5C, 0x5D, 0x5E, 0x5F, 0x6C, 0x6D, 0x6E, 0x6F, 0x7C, 0x7D, 0x7E, 0x7F)),
    ('Mabe Village', (0x81, 0x82, 0x83, 0x84, 0x90, 0x91, 0x92, 0x93, 0x94, 0xA0, 0xA1, 0xA2, 0xA3, 0xB0, 0xB1, 0xB2, 0xB3)),
    ('East Mabe Village', (0x85, 0x86, 0x87, 0x95, 0x96, 0x97, 0xA4, 0xA5, 0xA6, 0xA7, 0xB4, 0xB5, 0xB6, 0xB7)),
    ('Ukuku Prairie', (0x88, 0x89, 0x8A, 0x8B, 0x98, 0x99, 0x9A, 0x9B, 0xA8, 0xA9, 0xAA, 0xAB, 0xB8, 0xB9, 0xBA, 0xBB)),
    ('Face Shrine', (0x8C, 0x8D, 0x8E, 0x8F, 0x9C, 0x9D, 0x9E, 0x9F)),
    ('Dream Shrine', (0xAC, 0xAD, 0xAE, 0xAF, 0xBC, 0xBD, 0xBE, 0xBF)),
    ('South of Mabe Village', (0xC0, 0xC1, 0xC2, 0xC3, 0xD0, 0xD1, 0xD2, 0xD3)),
    ('Pothole Field', (0xC4, 0xC5, 0xC6, 0xC7, 0xD4, 0xD5, 0xD6, 0xD7)),
    ("Martha's Bay", (0xC8, 0xC9, 0xCA, 0xCB, 0xD8, 0xD9, 0xDA, 0xDB, 0xE6, 0xE7, 0xE8, 0xE9, 0xEA, 0xEB, 0xF6, 0xF7, 0xF8, 0xF9, 0xFA, 0xFB)),
    ('Animal Village', (0xCC, 0xCD, 0xDC, 0xDD)),
    ('Yarna Desert', (0xCE, 0xCF, 0xDE, 0xDF, 0xEE, 0xEF, 0xFE, 0xFF)),
    ('Toronbo Shores', (0xE0, 0xE1, 0xE2, 0xE3, 0xE4, 0xE5, 0xF0, 0xF1, 0xF2, 0xF3, 0xF4, 0xF5)),
    ('South of Animal Village', (0xEC, 0xED, 0xFC, 0xFD)),
):
    for _room in _rooms:
        OVERWORLD_AREAS[_room] = _name


class Pot(ItemInfo):
    # A pot, bush or rock with a check: taking it away gives the item (patches/pots.py, PotLift in patches/bank3e.asm/pots.asm)
    OPTIONS = DroppedKey.OPTIONS

    def __init__(self, room, x, y, index, dungeon, kind="pot"):
        self.x, self.y, self.index, self.kind = x, y, index, kind
        super().__init__(room)
        if dungeon is not None:
            area = DUNGEON_NAMES.get(dungeon, "Dungeon")
        elif room < 0x100:
            area = OVERWORLD_AREAS.get(room, "Koholint")
        else:  # a cave or house: the area of the door into it
            from .indoorSpots import INDOOR_SPOTS
            from entranceInfo import ENTRANCE_INFO
            door = next((near[0][0].split(":")[0] for r, sx, sy, k, near in INDOOR_SPOTS if r == room), None)
            area = OVERWORLD_AREAS.get(ENTRANCE_INFO[door].room, "Koholint") if door else "Koholint"
        self.metadata = CheckMetadata("%s %d,%d (room %03X)" % (kind.capitalize(), x, y, room), area)

    @property
    def nameId(self):
        return "0x%03X-%s%X%X" % (self.room, self.kind.upper(), self.x, self.y)

    def patch(self, rom, option):
        import patches.freecamera
        patches.freecamera.expandRom(rom)
        if option.startswith(MAP) or option.startswith(COMPASS) or option.startswith(STONE_BEAK) or option.startswith(NIGHTMARE_KEY) or option.startswith(KEY):
            if not option.endswith("OPENED") and not option.startswith("KEYRING"):
                if self._location.dungeon == int(option[-1]):
                    option = option[:-1]
        item_id = CHEST_ITEMS[option]
        if option == GEL:
            item_id = GEL_DISGUISE_MIN + ((self.room + self.index) % (GEL_DISGUISE_MAX - GEL_DISGUISE_MIN))
        rom.banks[POT_BANK][POT_ITEMS + self.index] = item_id

    def read(self, rom):
        value = rom.banks[POT_BANK][POT_ITEMS + self.index]
        if GEL_DISGUISE_MIN <= value < GEL_DISGUISE_MAX:
            return GEL
        for k, v in CHEST_ITEMS.items():
            if v == value:
                if k in [MAP, COMPASS, STONE_BEAK, NIGHTMARE_KEY, KEY]:
                    return "%s%d" % (k, self._location.dungeon)
                return k
        raise ValueError("Could not find pot contents in ROM (0x%02x)" % (value))

    def __repr__(self):
        return "%s:%03x:%d,%d" % (self.kind.capitalize(), self.room, self.x, self.y)
