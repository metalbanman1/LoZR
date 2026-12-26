from backgroundEditor import BackgroundEditor
from roomEditor import RoomEditor, ObjectWarp
from assembler import ASM
from locations.constants import *
from utils import formatText

REQUIRED_ROWS = {"bingo": 1, "bingo-double": 2, "bingo-triple": 3, "bingo-full": 12}

# Few unused rooms that we can use the room status variables for to store data.
UNUSED_ROOMS = [0x15D, 0x17E, 0x17F, 0x1AD]
next_bit_flag_index = 0


def getUnusedBitFlag():
    global next_bit_flag_index
    addr = UNUSED_ROOMS[next_bit_flag_index // 8] + 0xD800
    bit_nr = next_bit_flag_index & 0x07
    mask = 1 << bit_nr
    next_bit_flag_index += 1
    check_code = checkMemoryMask("$%04x" % (addr), "$%02x" % (mask))
    set_code = "ld hl, $%04x\nset %d, [hl]" % (addr, bit_nr)
    return check_code, set_code


class Goal:
    def __init__(self, description, code, tile_info, *, kill_code=None, group=None, extra_patches=None, when=None):
        self.description = description
        self.code = code
        self.tile_info = tile_info
        self.kill_code = kill_code
        self.group = group
        self.extra_patches = extra_patches or []
        self.when = when  # LoZR: the goal is in the pool only when this is true of the settings


class TileInfo:
    def __init__(self, index1, index2=None, index3=None, index4=None, *, shift4=False, colormap=None, flipH=False):
        self.index1 = index1
        self.index2 = index2 if index2 is not None else self.index1 + 1
        self.index3 = index3
        self.index4 = index4
        if self.index3 is None:
            self.index3 = self.index1 if flipH else self.index1 + 2
        if self.index4 is None:
            self.index4 = self.index2 if flipH else self.index1 + 3
        self.shift4 = shift4
        self.colormap = colormap
        self.flipH = flipH

    def getTile(self, rom, idx):
        return rom.banks[0x2C + idx // 0x400][(idx % 0x400) * 0x10:((idx % 0x400) + 1) * 0x10]

    def get(self, rom):
        data = self.getTile(rom, self.index1) + self.getTile(rom, self.index2) + self.getTile(rom,
                                                                                              self.index3) + self.getTile(
            rom, self.index4)
        if self.shift4:
            a = []
            b = []
            for c in data[0:32]:
                a.append(c >> 4)
                b.append((c << 4) & 0xFF)
            data = bytes(a + b)
        if self.flipH:
            a = []
            for c in data[32:64]:
                d = 0
                for bit in range(8):
                    if c & (1 << bit):
                        d |= 0x80 >> bit
                a.append(d)
            data = data[0:32] + bytes(a)
        if self.colormap:
            d = []
            for n in range(0, 64, 2):
                a = data[n]
                b = data[n + 1]
                for bit in range(8):
                    col = 0
                    if a & (1 << bit):
                        col |= 1
                    if b & (1 << bit):
                        col |= 2
                    col = self.colormap[col]
                    a &= ~(1 << bit)
                    b &= ~(1 << bit)
                    if col & 1:
                        a |= 1 << bit
                    if col & 2:
                        b |= 1 << bit
                d.append(a)
                d.append(b)
            data = bytes(d)
        return data


# LoZR's own icons for its goals (original art): rows of 16, colors 1 light, 2 main, 3 outline (0 the board's white),
# with their colors for the tracker (trackerData.py)
ART = {
    "damage": (((248, 144, 144), (216, 40, 48), (56, 8, 16)), (
        "................",
        "..333333333333..",
        ".33111233111233.",
        "3312222322222233",
        "3122222231222223",
        "3122222322222223",
        "3122222231222223",
        "3222222322222223",
        "3322222231222233",
        ".33222232222233.",
        "..331222312233..",
        "...3222312233...",
        "...332212233....",
        "....3322233.....",
        ".....33233......",
        "......333.......",
    )),
    "freeze": (((232, 248, 255), (136, 208, 248), (24, 64, 136)), (
        "................",
        ".......3........",
        "......222.......",
        "...3...2...3....",
        "....2..2..2.....",
        ".....2.2.2......",
        "..2...222...2...",
        ".3222221222223..",
        "..2...222...2...",
        ".....2.2.2......",
        "....2..2..2.....",
        "...3...2...3....",
        "......222.......",
        ".......3........",
        "................",
        "................",
    )),
    "invert": (((248, 240, 160), (232, 184, 40), (88, 48, 8)), (
        "...333..3333333.",
        "..33233.3111123.",
        ".33122333122223.",
        "331222233122223.",
        "312222223122223.",
        "222222222222223.",
        "331222233122223.",
        ".31222233122223.",
        ".31222233122223.",
        ".312222331222233",
        ".312222212222212",
        ".312222322222223",
        ".312222332222233",
        ".31222233322233.",
        ".3222223.33233..",
        ".3333333..333...",
    )),
    "ambush": (((176, 240, 136), (64, 176, 64), (16, 56, 16)), (
        "................",
        "................",
        ".....333333.....",
        "....33111233....",
        "...3312222233...",
        "..331222222233..",
        ".33122222222233.",
        ".31222222222223.",
        "3312232222322233",
        "3122232222322223",
        "3122222222222223",
        "3122222222222223",
        "3122222222222223",
        "3222222222222223",
        "3333333333333333",
        "................",
    )),
    "lock": (((248, 232, 152), (200, 152, 40), (64, 40, 8)), (
        ".....333333.....",
        "....33111233....",
        "....31222223....",
        "...3312332233...",
        "...3123333123...",
        "...3123..3123...",
        ".33312333312333.",
        ".31122111122123.",
        ".31222222222223.",
        ".31222233222223.",
        ".31222233222223.",
        ".31222232222223.",
        ".31222222222223.",
        ".31222222222223.",
        ".32222222222223.",
        ".33333333333333.",
    )),
    "traps": (((248, 240, 160), (240, 200, 40), (40, 24, 0)), (
        "......333.......",
        ".....33233......",
        ".....31223......",
        "....3312233.....",
        "....3122223.....",
        "...331233233....",
        "...312233223....",
        "..33122332233...",
        "..31222332223...",
        ".3312222222233..",
        ".3122222222223..",
        "331222233222233.",
        "312222222222223.",
        "3122222222222233",
        "2222222222222223",
        "3333333333333333",
    )),
    "wall": (((200, 192, 176), (152, 136, 120), (56, 48, 40)), (
        "3333333333333333",
        "3111131111131123",
        "312223222.232223",
        "31222322.2232223",
        "3333333333333333",
        "31322222.2222323",
        "3132222.32222323",
        "3132222.32222323",
        "3333333333333333",
        "312223.222232223",
        "312223.222232223",
        "31222.2222232223",
        "3333333333333333",
        "3132222232222323",
        "3232222232222323",
        "3333333333333333",
    )),
    "pot": (((240, 176, 112), (184, 112, 56), (64, 32, 8)), (
        "...3333333333...",
        "...3111111123...",
        "...3133333323...",
        "...3222222223...",
        "...3312222233...",
        "..331222222233..",
        ".33122222222233.",
        "3312222222222233",
        "3122222222222223",
        "3122222222222223",
        "3122222222222223",
        "3222222222222223",
        "3322222222222233",
        ".33222222222233.",
        "..332222222233..",
        "...3322222233...",
    )),
    "dungeon": (((200, 192, 176), (136, 128, 120), (40, 32, 32)), (
        "................",
        ".33333333333333.",
        ".31123312331123.",
        ".31223312331223.",
        ".31221122112223.",
        ".31222222222223.",
        ".31222222222223.",
        ".31222222222223.",
        ".31222233222223.",
        ".31222333322223.",
        ".31222333322223.",
        ".31222333322223.",
        ".31222333322223.",
        ".31222333322223.",
        ".32222333322223.",
        ".33333333333333.",
    )),
    "chest": (((248, 216, 96), (176, 104, 40), (56, 24, 8)), (
        "................",
        "..333333333333..",
        ".33111111111233.",
        "3312222222222233",
        "3122222222222223",
        "3122222222222223",
        "3122222222222223",
        "3333333113333333",
        "3122222332222223",
        "3122222112222223",
        "3122222222222223",
        "3122222222222223",
        "3122222222222223",
        "3122222222222223",
        "3222222222222223",
        "3333333333333333",
    )),
    "skull": (((255, 255, 240), (216, 208, 192), (40, 32, 32)), (
        ".....333333.....",
        "...3331112333...",
        "..331122221233..",
        ".33122222222233.",
        ".31222222222223.",
        ".31233222233223.",
        ".31233222233223.",
        ".31222222222223.",
        ".32222233222223.",
        ".33222222222233.",
        "..331222222233..",
        "...3123232323...",
        "...3123232323...",
        "...3222222223...",
        "...3333333333...",
        "................",
    )),
    "sign": (((232, 192, 128), (168, 112, 56), (56, 32, 8)), (
        "................",
        "3333333333333333",
        "3111111111111123",
        "3122222222232223",
        "3123333333333223",
        "3122222222232223",
        "3123333333333223",
        "3122222222222223",
        "3122222222222223",
        "3222222222222223",
        "3333333123333333",
        "......3123......",
        "......3123......",
        "......3123......",
        "......3223......",
        "......3333......",
    )),
    "explore": (((240, 220, 180), (176, 136, 96), (64, 40, 16)), (
        ".........3333333",
        ".........3232323",
        ".........3333333",
        ".........3311233",
        ".........3122223",
        "3333333..3122223",
        "3232323..3222223",
        "3333333..3312233",
        "3311233...31223.",
        "3122223...32223.",
        "3122223...33333.",
        "3222223.........",
        "3312233.........",
        ".31223..........",
        ".32223..........",
        ".33333..........",
    )),
    "glow": (((232, 120, 248), (64, 176, 64), (16, 56, 16)), (
        "................",
        "....11111111....",
        "...1133333311...",
        "..113311123311..",
        ".11331222223311.",
        "1133122222223311",
        "1331222222222331",
        "1312222222222231",
        "3312232222322233",
        "3122232222322223",
        "3122222222222223",
        "3122222222222223",
        "3122222222222223",
        "3222222222222223",
        "3333333333333333",
        "1111111111111111",
    )),
}


class ArtTiles:
    """An ART icon as the board's 4 tiles (top left, bottom left, top right, bottom right), as TileInfo.get gives them"""
    def __init__(self, name):
        self.name = name

    def get(self, rom):
        rows = ART[self.name][1]
        data = b""
        for left, top in ((0, 0), (0, 8), (8, 0), (8, 8)):
            for y in range(top, top + 8):
                low = high = 0
                for x in range(left, left + 8):
                    color = ".123".index(rows[y][x])
                    low = low << 1 | (color & 1)
                    high = high << 1 | (color >> 1)
                data += bytes([low, high])
        return data


ITEM_TILES = {
    BOMB: TileInfo(0x80, shift4=True),
    POWER_BRACELET: TileInfo(0x82, shift4=True),
    SWORD: TileInfo(0x84, shift4=True),
    SHIELD: TileInfo(0x86, shift4=True),
    BOW: TileInfo(0x88, shift4=True),
    HOOKSHOT: TileInfo(0x8A, shift4=True),
    MAGIC_ROD: TileInfo(0x8C, shift4=True),
    MAGIC_POWDER: TileInfo(0x8E, shift4=True),
    OCARINA: TileInfo(0x4E90, shift4=True),
    FEATHER: TileInfo(0x4E92, shift4=True),
    FLIPPERS: TileInfo(0x94, shift4=True),
    SHOVEL: TileInfo(0x96, shift4=True),
    PEGASUS_BOOTS: TileInfo(0x98, shift4=True),
    SEASHELL: TileInfo(0x9E, shift4=True),
    MEDICINE: TileInfo(0xA0, shift4=True),
    BOOMERANG: TileInfo(0xA4, shift4=True),
    TOADSTOOL: TileInfo(0x28C, shift4=True),
    GOLD_LEAF: TileInfo(0xCA, shift4=True),
}


def checkMemoryEqualCode(location, value):
    return """
        ld a, [%s]
        cp %s
        ret
    """ % (location, value)


def checkMemoryNotZero(*locations):
    if len(locations) == 1:
        return """
            ld  a, [%s]
            and a
            jp   flipZ
        """ % (locations[0])
    code = ""
    for location in locations:
        code += """
            ld  a, [%s]
            and a
            jp  z, flipZ
        """ % (location)
    code += "jp flipZ"
    return code


def checkMemoryMask(location, mask):
    if isinstance(location, tuple):
        code = ""
        for loc in location:
            code += """
                ld  a, [%s]
                and %s
                jp  z, clearZ
            """ % (loc, mask)
        code += "jp setZ"
        return code
    return """
        ld  a, [%s]
        and %s
        jp   flipZ
    """ % (location, mask)


def checkCountMemoryNotZero(locations, min, max=255):
    code = "ld e, $00"
    for location in locations:
        code += """
            ld  a, [%s]
            and a
            jr  z, 1
            inc e
        """ % (location)
    code += """
        ld a, e
        cp %s
        jp c, clearZ
    """ % (min)
    if 0 <= max < 255:
        code += """
            cp %s
            jp nc, clearZ
        """ % (max + 1)
    code += "jp setZ"
    return code


def checkCountMemoryMasks(checks, min, max=255):
    code = "ld e, $00"
    for check in checks:
        (location, mask) = check
        code += """
            ld  a, [%s]
            and %s
            jr  z, 1
            inc e
        """ % (location, mask)
    code += """
        ld a, e
        cp %s
        jp c, clearZ
    """ % (min)
    if 0 <= max < 255:
        code += """
            cp %s
            jp nc, clearZ
        """ % (max + 1)
    code += "jp setZ"
    return code


def checkForSeashellsCode(count):
    return """
        ld  a, [wSeashellsCount]
        cp  $%02x
        jp  nc, setZ
        ld  a, [$DAE9]
        and $10
        jp  flipZ
    """ % (count)


def checkMemoryEqualGreater(location, count):
    return """
        ld  a, [%s]
        cp  %s
        jp  nc, setZ
        jp  clearZ
    """ % (location, count)


def InventoryGoal(item, *, memory_location=None, msg=None, group=None):
    if memory_location is not None:
        code = checkMemoryNotZero(memory_location)
    elif item in INVENTORY_MAP:
        code = """
            ld   hl, $DB00
            ld   e, INV_SIZE

        .checkLoop:
            ldi  a, [hl]
            cp   $%s
            ret  z ; item found, return with zero flag set to indicate goal done.
            dec  e
            jr   nz, .checkLoop
            rra ; clear z flag
            ret
        """ % (INVENTORY_MAP[item])
    else:
        code = """
            rra ; clear z flag
            ret
        """
    if msg is None:
        msg = "Find the {%s}" % (item)
    goal = Goal(msg, code, ITEM_TILES[item], group=group)
    goal.item = item
    return goal


def KillGoal(description, entity_id, tile_info, extra_check=None, extra_value=0, group=None):
    check_code, set_code = getUnusedBitFlag()
    kill_code = """
        cp  $%02x
        jr  nz, skip_%02x
    """ % (entity_id, entity_id)
    if extra_check == "State1":
        kill_code += """
            ld  hl, $C2B0
            add hl, bc
            ld  a, [hl]
            and a
            jr  nz, skip_%02x
        """ % (entity_id)
    elif extra_check == "Direction":
        kill_code += """
            ld  hl, wEntitiesDirectionTable
            add hl, bc
            ld  a, [hl]
            cp  $%02x
            jr  nz, skip_%02x
        """ % (extra_value, entity_id)
    kill_code += """
        %s
        jp  done
    skip_%02x:
    """ % (set_code, entity_id)
    return Goal(description, check_code, tile_info, kill_code=kill_code, group=group)


def MonkeyGoal(description, tile_info):
    check_code, set_code = getUnusedBitFlag()
    return Goal(description, check_code, tile_info, extra_patches=[
        (0x15, 0x36EC, 0x36EF, ASM("jp $7FCE")),
        (0x15, 0x3FCE, "00" * 8, ASM("""
            ld   [hl], $FA
            %s
            ret
        """ % (set_code)))
    ])


def BuzzBlobTalkGoal(description, tile_info):
    check_code, set_code = getUnusedBitFlag()
    return Goal(description, check_code, tile_info, extra_patches=[
        (0x18, 0x37C9, ASM("call $237C"), ASM("call $7FDE")),
        (0x18, 0x3FDE, "00" * 11, ASM("""
            call $237C
            ld   [hl], $FA
            %s
            ret
        """ % (set_code)))
    ])


def KillDethlGoal(description, tile_info):
    check_code, set_code = getUnusedBitFlag()
    return Goal(description, check_code, tile_info, extra_patches=[
        (0x15, 0x0606, 0x060B, ASM(set_code)),
    ])


def FishDaPondGoal(description, tile_info, group=None):
    check_code, set_code = getUnusedBitFlag()
    return Goal(description, check_code, tile_info, group=group, extra_patches=[
        (0x04, 0x21F7, 0x21FC, ASM(set_code)),
    ], when=lambda options: not options.skipfishing)


def ClearTrendyGameGoal(description, tile_info, group=None):
    check_code, set_code = getUnusedBitFlag()
    return Goal(description, check_code, tile_info, group=group, extra_patches=[
        (0x04, 0x33AB, ASM("ld hl, wEntitiesPrivateState4Table"), ASM("jp $7B96")),
        # running low on space in bank 4, now using some NOP's from the shop patches
        (0x04, 0x3B96, "00" * 22, ASM("""
            ld  hl, wEntitiesPrivateState4Table
            inc [hl]
        ; check if we just picked up the last remaining item
            ld  a, [hl]
            ld  d, a
            ld  e, $06
            ld  hl, $C390
            ld  a, [hl]
            and a
            jr  z, dollItemAvailable
            dec e
        dollItemAvailable:
            ld  a, d
            cp  e
            ret c
            jp  $7FF3
        """)),
        (0x04, 0x3FF3, "00" * 6, ASM("""
            %s
            ret
        """ % (set_code)))
    ])


def WalrusWaterGoal(description, tile_info, group=None):
    check_code, set_code = getUnusedBitFlag()
    return Goal(description, check_code, tile_info, group=group, extra_patches=[
        (0x18, 0x190D, ASM("call GetEntityTransitionCountdown"), ASM("call $7FDE")),
        (0x18, 0x3FE9, "00" * 9, ASM("""
            call GetEntityTransitionCountdown
            %s
            ret
        """ % (set_code)))
    ])


def VacuumMouthGoal(description, tile_info, group=None):
    check_code, set_code = getUnusedBitFlag()
    return Goal(description, check_code, tile_info, group=group, extra_patches=[
        (0x04, 0x28D1, ASM("ldh [hWaveSfx], a \n ret"), ASM("jp $7A76")),
        (0x04, 0x3A76, "00" * 8, ASM("""
            ldh [hWaveSfx], a
            %s
            ret
        """ % (set_code)))
    ])


PHOTO_CHECKS = (("$DC0C", "$01"),("$DC0C", "$02"),("$DC0C", "$04"),("$DC0C", "$08"),
                ("$DC0C", "$10"),("$DC0C", "$20"),("$DC0C", "$40"),("$DC0C", "$80"),
                ("$DC0D", "$01"),("$DC0D", "$02"),("$DC0D", "$04"),("$DC0D", "$08"))
MAP_ADDRESSES = ("$DB16", "$DB1B", "$DB20", "$DB25", "$DB2A", "$DB2F", "$DB34", "$DB39", "$DDDA")
COMPASS_ADDRESSES = ("$DB17", "$DB1C", "$DB21", "$DB26", "$DB2B", "$DB30", "$DB35", "$DB3A", "$DDDB")
BEAK_ADDRESSES = ("$DB18", "$DB1D", "$DB22", "$DB27", "$DB2C", "$DB31", "$DB36", "$DB3B", "$DDDC")
OW_KEY_CHECKS = (("$D8D3", "$10"), ("$D8B5", "$10"), ("$D82B", "$10"), ("$D88C", "$10"), ("$D80E", "$10"))

# LoZR's goals, each in the pool only with its setting (Goal.when). The game's events they need set a bit of
# EVENT_FLAGS: patches/traps.py (a trap of each kind, a rupoor) and patches/bootsbreak.py (a wall broken)
EVENT_FLAGS = "$DA33"  # the room status of room $233 (an unused D8 room)
TRAP_FLAGS = {"damage": 0x01, "freeze": 0x02, "invert": 0x04, "ambush": 0x08, "lock": 0x10, "rupoor": 0x20}
WALL_FLAG = 0x40
MAZE_FLAG = 0x80  # the signpost maze solved (patches/bank3e.asm/main.asm MazeSolved)
# Counters in the room status of unused rooms (patches/core.py cleanup): traps set off (patches/traps.py), walls broken
# with the boots (patches/bootsbreak.py), up to 255 each, and the enemies defeated (2 bytes, setBingoGoal's kill code)
TRAP_COUNT, WALL_COUNT, KILL_COUNT = "$DAC4", "$DAD4", "$DA77"
DUNGEONS = ("Tail Cave", "Bottle Grotto", "Key Cavern", "Angler's Tunnel", "Catfish's Maw", "Face Shrine",
            "Eagle's Tower", "Turtle Rock", "Color Dungeon")
DUNGEON_ENTRANCES = ("$D917", "$D936", "$D952", "$D97A", "$D9A1", "$D9D4", "$DA0E", "$DA5D", "$DDF2")  # visited: $80


def lozrTile(tile):
    """A LoZR item sprite (tile in VRAM bank 1: bank $3F, patches/bank3f.py) as a TileInfo index"""
    return (0x3F - 0x2C) * 0x400 + 0x280 + tile


def trapKinds(options):
    """The kinds of traps a seed can have (patches/traps.py), by TRAP_FLAGS name"""
    if not options.traps:
        return []
    import patches.traps
    names = ("damage", "freeze", "invert", "ambush", "lock")
    kinds = [names[kind] for kind in patches.traps.harmKinds(options)]
    return kinds + (["rupoor"] if options.traprupoor != "off" else [])


def checkMemoryLessEqual(location, count):
    return """
        ld  a, [%s]
        cp  %s + 1
        jp  c, setZ
        jp  clearZ
    """ % (location, count)


def checkCount16(location, count):
    """A 2-byte count (low byte first) of at least count"""
    return """
        ld   hl, %s
        ld   a, [hl+]
        sub  $%02X
        ld   a, [hl]
        sbc  $%02X
        jp   c, clearZ
        jp   setZ
    """ % (location, count & 0xFF, count >> 8)


def checkOverworldVisited(count):
    """At least count overworld screens visited (wOverworldRoomStatus, $80)"""
    return """
        ld   hl, $D800
        ld   de, $0000
    .loop:
        bit  7, [hl]
        jr   z, .next
        inc  de
    .next:
        inc  l
        jr   nz, .loop
        ld   a, e
        sub  $%02X
        ld   a, d
        sbc  $%02X
        jp   c, clearZ
        jp   setZ
    """ % (count & 0xFF, count >> 8)


def TrapGoal(description, kind, tile_info):
    return Goal(description, checkMemoryMask(EVENT_FLAGS, "$%02X" % TRAP_FLAGS[kind]), tile_info, group="trap",
                when=lambda options: kind in trapKinds(options))


SHOP_ROOMS = (0x2A1, 0x2CB, 0x29B, 0x2B4, 0x29C, 0x29D, 0x2CC, 0x2E3, 0x299)  # patches/shop.py SHOP_ROOMS
SHOP_CHECKS = [("$DA%02X" % (room & 0xFF), mask) for room in SHOP_ROOMS for mask in ("$10", "$20")]
SOUL_CHECKS = [("$DAFF", "$%02X" % (1 << n)) for n in range(8)]
WALLETS = lambda options: bool(options.wallets)
TRIFORCE = lambda options: options.goal == "mix" and bool(options.mix_triforce)

LOZR_GOALS = [
    Goal("Find the L3 {SWORD}", checkMemoryEqualGreater("wSwordLevel", "3"), TileInfo(0x84, 0x85, 0x06, 0xB3),
         group="swords4", when=lambda options: options.swords4),
    Goal("Find the L4 {SWORD}", checkMemoryEqualGreater("wSwordLevel", "4"), TileInfo(0x84, 0x85, 0x06, 0xB4),
         group="swords4", when=lambda options: options.swords4),
    Goal("Find the {SILVER_ARROWS}", checkMemoryMask("$DB6D", "$04"), TileInfo(lozrTile(0x88), shift4=True),
         when=lambda options: options.silverarrows),
    Goal("Find the large wallet", checkMemoryEqualGreater("$DB59", "2"), TileInfo(lozrTile(0x44), shift4=True),
         group="wallets", when=WALLETS),
    Goal("Find the tycoon wallet", checkMemoryEqualGreater("$DB59", "3"), TileInfo(lozrTile(0x4A), shift4=True),
         group="wallets", when=WALLETS),
    Goal("Have 1000 or more rupees", checkMemoryEqualGreater("$DB5D", "$10"), TileInfo(0xA6, 0xA7, 0xA6, 0xA7),
         group="rupees", when=WALLETS),
    Goal("Find 10 {TRIFORCE_PIECE}s", checkMemoryEqualGreater("$D9AE", "$10"), TileInfo(lozrTile(0x42), shift4=True),
         group="triforce", when=TRIFORCE),
    Goal("Find 15 {TRIFORCE_PIECE}s", checkMemoryEqualGreater("$D9AE", "$15"), TileInfo(lozrTile(0x42), shift4=True),
         group="triforce", when=TRIFORCE),
] + [
    Goal("Find %d Boss Souls" % count, checkCountMemoryMasks(SOUL_CHECKS, count), TileInfo(lozrTile(0x9C), shift4=True),
         group="souls", when=lambda options: options.bosssouls) for count in (3, 4, 5)
] + [
    Goal("Buy %d shop items" % count, checkCountMemoryMasks(SHOP_CHECKS, count), TileInfo(0x0880, colormap=[2, 3, 1, 0]),
         group="shops", when=lambda options: bool(options.shopsanity)) for count in (6, 10)
] + [
    TrapGoal("Survive a damage trap", "damage", ArtTiles("damage")),
    TrapGoal("Get frozen by a trap", "freeze", ArtTiles("freeze")),
    TrapGoal("Get your controls flipped by a trap", "invert", ArtTiles("invert")),
    TrapGoal("Survive an ambush trap", "ambush", ArtTiles("ambush")),
    TrapGoal("Get your items locked by a trap", "lock", ArtTiles("lock")),
    TrapGoal("Get robbed by a rupoor", "rupoor", TileInfo(lozrTile(0x48), shift4=True)),
    Goal("Set off 3 kinds of traps", checkCountMemoryMasks([(EVENT_FLAGS, "$%02X" % flag) for flag in TRAP_FLAGS.values()], 3),
         ArtTiles("traps"), group="traps", when=lambda options: len(trapKinds(options)) >= 3),
    Goal("Break a wall with the {PEGASUS_BOOTS}", checkMemoryMask(EVENT_FLAGS, "$%02X" % WALL_FLAG), ArtTiles("wall"),
         group="walls", when=lambda options: options.bootsbreak),
    Goal("Have 5 or less Heart Containers", checkMemoryLessEqual("$DB5B", "5"), TileInfo(0xAA, flipH=True),
         group="Health", when=lambda options: options.hpmode == "inverted"),
    Goal("Set off 5 traps", checkMemoryEqualGreater(TRAP_COUNT, "5"), ArtTiles("traps"), group="traps",
         when=lambda options: bool(trapKinds(options)) or (options.traps and options.trapminus)),
    Goal("Break 5 walls with the {PEGASUS_BOOTS}", checkMemoryEqualGreater(WALL_COUNT, "5"), ArtTiles("wall"),
         group="walls", when=lambda options: options.bootsbreak),
    # for every seed
    Goal("Visit 6 dungeons", checkCountMemoryMasks([(room, "$80") for room in DUNGEON_ENTRANCES], 6),
         ArtTiles("dungeon"), group="visit"),
    Goal("Visit all 9 dungeons", checkCountMemoryMasks([(room, "$80") for room in DUNGEON_ENTRANCES], 9),
         ArtTiles("dungeon"), group="visit"),
    Goal("Explore 100 overworld screens", checkOverworldVisited(100), ArtTiles("explore"), group="explore"),
    Goal("Explore 150 overworld screens", checkOverworldVisited(150), ArtTiles("explore"), group="explore"),
    Goal("Defeat 100 enemies", checkCount16(KILL_COUNT, 100), ArtTiles("skull"), group="kills"),
    Goal("Defeat 250 enemies", checkCount16(KILL_COUNT, 250), ArtTiles("skull"), group="kills"),
    Goal("Have exactly 777 rupees", """
        ld   a, [$DB5D]
        cp   $07
        ret  nz
        ld   a, [$DB5E]
        cp   $77
        ret
    """, TileInfo(0xA6, 0xA7, 0xA6, 0xA7), group="rupees"),
    Goal("Loot the Moblin cave", checkMemoryMask("$DAE2", "$10"), TileInfo(0x17C0, colormap=[2, 3, 1, 0])),
    Goal("Trade with Papahl on the mountain", checkMemoryMask("$D819", "$20"), TileInfo(lozrTile(0xB8))),
    Goal("Finish the signpost maze", checkMemoryMask(EVENT_FLAGS, "$%02X" % MAZE_FLAG), ArtTiles("sign"),
         extra_patches=[(0x18, 0x22D3, ASM("ld a, $02\nldh [$FFF2], a"), ASM("ld a, $30\nrst 8\nnop"))]),
]


def spotTarget(spots):
    """How many items of the seed's spots a goal asks for: about a quarter, in round numbers, from 5 up to 300"""
    target = spots / 4
    step = 5 if target < 50 else 10 if target < 200 else 25
    return min(spots, max(5, min(300, int(round(target / step)) * step)))


def checkSpots(first, end, count):
    """At least count of the spots first..end-1 taken (patches/pots.py: a bit each, the enemies' after the pots', in
    SRAM: POT_PEND for this session, else POT_SAVED, patches/bank3e.asm/pots.asm PotSession)"""
    first_byte, last_byte = first // 8, (end - 1) // 8
    first_mask = (0xFF << (first % 8)) & 0xFF
    last_mask = 0xFF >> (7 - (end - 1) % 8)
    if first_byte == last_byte:
        first_mask &= last_mask
    return """
        ld   a, $0A
        ld   [$0000], a         ; SRAM on
        ld   a, [$B501]         ; POT_SIGN: none taken yet without it
        cp   $A5
        jp   nz, clearZ
        ld   hl, $%04X          ; POT_PEND, while POT_TAG is the session (POT_SESSION)
        ld   a, [$D9DE]
        ld   b, a
        ld   a, [$B500]
        cp   b
        jr   z, .count
        ld   hl, $%04X          ; POT_SAVED: a reset since the last save
    .count:
        ld   de, $0000
        ld   c, $%02X           ; bytes
        ld   a, [hl+]
        and  $%02X              ; (the first byte's spots only)
        jr   .bit
    .byte:
        ld   a, [hl+]
        dec  c
        jr   nz, .bit
        and  $%02X              ; (the last byte's spots only)
    .bit:
        and  a
        jr   z, .next
        ld   b, a
        dec  a
        and  b
        inc  de
        jr   .bit
    .next:
        ld   a, c
        and  a
        jr   nz, .byte
        ld   a, e
        sub  $%02X
        ld   a, d
        sbc  $%02X
        jp   c, clearZ
        jp   setZ
    """ % (0xB300 + first_byte, 0xB400 + first_byte, last_byte - first_byte, first_mask, last_mask, count & 0xFF,
           count >> 8)


def SpotGoal(pots):
    """Collect items from the seed's pots, bushes and rocks"""
    count = spotTarget(len(pots))
    kinds = [name for kind, name in (("pot", "pots"), ("bush", "bushes"), ("rock", "rocks"), ("tree", "trees"))
             if any(pot[5] == kind for pot in pots)]
    where = kinds[0] if len(kinds) == 1 else ", ".join(kinds[:-1]) + " or " + kinds[-1]
    return Goal("Collect %d items from %s" % (count, where), checkSpots(0, len(pots), count), ArtTiles("pot"),
                group="spots")


def DropGoal(pots, enemies):
    """Items from the seed's glowing enemies (patches/enemydrops.py: their bits follow the pots')"""
    count = spotTarget(len(enemies))
    return Goal("Get items from %d glowing enemies" % count, checkSpots(len(pots), len(pots) + len(enemies), count),
                ArtTiles("glow"), group="drops")


def ClearGoal(dungeon, options):
    """Every check of a dungeon (checkMetadata, patches/mapbar.py checkFlag; owl statues only when they hold items)"""
    from checkMetadata import checkMetadataTable
    import patches.mapbar
    owls = options.owlstatues in ("dungeon", "both")
    flags = sorted({patches.mapbar.checkFlag(name_id) for name_id, metadata in checkMetadataTable.items()
                    if metadata.area == dungeon and (owls or "Owl" not in name_id)} - {None})
    code = ""
    for address, mask, alternate in flags:
        code += "ld a, [$%04X]\n" % address
        if alternate:
            code += "ld hl, $%04X\nor [hl]\n" % alternate
        code += "and $%02X\njp z, clearZ\n" % mask
    return Goal("Get every item in %s" % dungeon, code + "jp setZ\n", ArtTiles("chest"), group="clear")


BINGO_GOALS = [
    InventoryGoal(BOOMERANG),
    InventoryGoal(HOOKSHOT),
    InventoryGoal(MAGIC_ROD),
    InventoryGoal(PEGASUS_BOOTS),
    InventoryGoal(FEATHER),
    InventoryGoal(POWER_BRACELET),
    Goal("Find the L2 {POWER_BRACELET}", checkMemoryEqualCode("wPowerBraceletLevel", "2"), TileInfo(0x82, 0x83, 0x06, 0xB2)),
    InventoryGoal(FLIPPERS, memory_location="wHasFlippers"),
    InventoryGoal(OCARINA),
    InventoryGoal(MEDICINE, memory_location="wHasMedicine", msg="Have the {MEDICINE}"),
    InventoryGoal(BOW),
    InventoryGoal(SHOVEL),
    # InventoryGoal(MAGIC_POWDER),
    InventoryGoal(TOADSTOOL, msg="Have the {TOADSTOOL}", group="witch"),
    Goal("Find the L2 {SHIELD}", checkMemoryEqualCode("wShieldLevel", "2"), TileInfo(0x86, 0x87, 0x06, 0xB2)),
    Goal("Find 5 Secret Seashells", checkForSeashellsCode(0x05), ITEM_TILES[SEASHELL], group="seashells"),
    Goal("Find 10 Secret Seashells", checkForSeashellsCode(0x10), ITEM_TILES[SEASHELL], group="seashells"),
    Goal("Find 15 Secret Seashells", checkForSeashellsCode(0x15), ITEM_TILES[SEASHELL], group="seashells"),
    Goal("Find the L2 {SWORD}", checkMemoryEqualGreater("wSwordLevel", "2"), TileInfo(0x84, 0x85, 0x06, 0xB2)),
    Goal("Find the {TAIL_KEY}", checkMemoryNotZero("$DB11"), TileInfo(0xC0, shift4=True)),
    Goal("Find the {SLIME_KEY}", checkMemoryNotZero("$DB15"), TileInfo(0x28E, shift4=True)),
    Goal("Find the {ANGLER_KEY}", checkMemoryNotZero("$DB12"), TileInfo(0xC2, shift4=True)),
    Goal("Find the {FACE_KEY}", checkMemoryNotZero("$DB13"), TileInfo(0xC4, shift4=True)),
    Goal("Find the {BIRD_KEY}", checkMemoryNotZero("$DB14"), TileInfo(0xC6, shift4=True)),
    # {"description": "Marin's Cucco Killing Text"},
    # {"description": "Pick up Crane Game Owner"},
    BuzzBlobTalkGoal("Talk to a buzz blob", TileInfo(0x179C, colormap=[2, 3, 1, 0])),
    # {"description": "Moblin King"},
    Goal("Turtle Rock Entrance Boss", checkMemoryMask("$D810", "$20"),
         TileInfo(0x1413, flipH=True, colormap=[2, 3, 1, 0])),
    Goal("Kill Master Stalfos", checkMemoryMask("$D980", "$10"), TileInfo(0x1622, colormap=[2, 3, 1, 0])),
    # {"description": "Gohma"},
    # {"description": "Grim Creeper"},
    # {"description": "Blaino"},
    KillDethlGoal("Kill Dethl", TileInfo(0x1B38, colormap=[2, 3, 1, 0])),
    # {"description": "Rooster"},
    # {"description": "Marin"},
    # {"description": "Bow-wow"},
    # {"description": "Return Bow-wow"},
    # {"description": "8 Heart Pieces"},
    # {"description": "12 Heart Pieces"},
    Goal("{BOMB} upgrade", checkMemoryEqualCode("$DB77", "$60"), TileInfo(0x80, 0x81, 0x06, 0xA3)),
    Goal("Arrow upgrade", checkMemoryEqualCode("$DB78", "$60"), TileInfo(0x88, 0x89, 0x06, 0xA3)),
    Goal("{MAGIC_POWDER} upgrade", checkMemoryEqualCode("$DB76", "$40"), TileInfo(0x8E, 0x8F, 0x06, 0xA3)),
    # {"description": "Steal From Shop 5 Times"},
    KillGoal("Kill the giant ghini", 0x11, TileInfo(0x08A6, colormap=[2, 3, 1, 0])),
    Goal("Got the Ballad of the Wind Fish", checkMemoryMask("$DB49", "4"),
         TileInfo(0x298, flipH=True, colormap=[2, 3, 1, 0])),
    Goal("Got the Manbo's Mambo", checkMemoryMask("$DB49", "2"), TileInfo(0x29A, flipH=True, colormap=[2, 3, 1, 0])),
    Goal("Got the Frog's Song of Soul", checkMemoryMask("$DB49", "1"),
         TileInfo(0x29C, flipH=True, colormap=[2, 3, 1, 0])),
    Goal("Map and Compass in Tail Cave", checkMemoryNotZero("$DB16", "$DB17"), TileInfo(0x1BD0, index4=0xB1)),
    Goal("Map and Compass in Bottle Grotto", checkMemoryNotZero("$DB1B", "$DB1C"), TileInfo(0x1BD0, index4=0xB2)),
    Goal("Map and Compass in Key Cavern", checkMemoryNotZero("$DB20", "$DB21"), TileInfo(0x1BD0, index4=0xB3)),
    Goal("Map and Compass in Angler's Tunnel", checkMemoryNotZero("$DB25", "$DB26"), TileInfo(0x1BD0, index4=0xB4)),
    Goal("Map and Compass in Catfish's Maw", checkMemoryNotZero("$DB2A", "$DB2B"), TileInfo(0x1BD0, index4=0xB5)),
    Goal("Map and Compass in Face Shrine", checkMemoryNotZero("$DB2F", "$DB30"), TileInfo(0x1BD0, index4=0xB6)),
    Goal("Map and Compass in Eagle's Tower", checkMemoryNotZero("$DB34", "$DB35"), TileInfo(0x1BD0, index4=0xB7)),
    Goal("Map and Compass in Turtle Rock", checkMemoryNotZero("$DB39", "$DB3A"), TileInfo(0x1BD0, index4=0xB8)),
    Goal("Map and Compass in Color Dungeon", checkMemoryNotZero("$DDDA", "$DDDB"), TileInfo(0x1BD0, index4=0xB0)),
    # {"description": "Talk to all Owl Statues in Tail Cave"},
    # {"description": "Talk to all Owl Statues in Bottle Grotto"},
    # {"description": "Talk to all Owl Statues in Key Cavern"},
    # {"description": "Talk to all Owl Statues in Angler's Tunnel"},
    # {"description": "Talk to all Owl Statues in Catfish's Maw"},
    # {"description": "Talk to all Owl Statues in Face Shrine"},
    # {"description": "Talk to all Owl Statues in Eagle's Tower"},
    # {"description": "Talk to all Owl Statues in Turtle Rock"},
    # {"description": "Talk to all Owl Statues in Color Dungeon"},
    # {"description": "Defeat 2 Sets of 3-Of-A-Kind (D1, D7)"},
    # {"description": "Stand 6 HorseHeads in D6"},
    Goal("Find 3 of the Golden Leaves", checkMemoryEqualGreater("wGoldenLeaves", "3"), ITEM_TILES[GOLD_LEAF], group="leaves"),
    Goal("Find 4 of the Golden Leaves", checkMemoryEqualGreater("wGoldenLeaves", "4"), ITEM_TILES[GOLD_LEAF], group="leaves"),
    Goal("Find the 5 Golden Leaves", checkMemoryEqualGreater("wGoldenLeaves", "5"), ITEM_TILES[GOLD_LEAF], group="leaves"),
    # {"description": "Defeat Mad Bomber (outside Kanalet Castle)"},
    # {"description": "Totaka's Song in Richard's Villa"},
    Goal("Win the Yoshi Doll item in the Trendy Game", checkMemoryMask("$DAA0", "$20"), TileInfo(0x9A), group="trendy"),
    # {"description": "Save Papahl on the mountain"},
    Goal("Give the banana to Kiki", checkMemoryMask("$D87B", "$20"), TileInfo(0x1670, colormap=[2, 3, 1, 0])),
    Goal("Have 99 or less rupees", checkMemoryEqualCode("$DB5D", "0"), TileInfo(0xA6, 0xA7, shift4=True), group="rupees"),
    Goal("Have 900 or more rupees", checkMemoryEqualGreater("$DB5D", "9"), TileInfo(0xA6, 0xA7, 0xA6, 0xA7), group="rupees"),
    MonkeyGoal("Bonk the Beach Monkey", TileInfo(0x1946, colormap=[2, 3, 1, 0])),
    # {"description": "Kill an enemy after transforming"},

    Goal("Got the Red Tunic", checkMemoryMask("wCollectedTunics", "1"),
         TileInfo(0x2400, 0x0D11, 0x2400, 0x2401, flipH=True, colormap=[2, 3, 1, 0])),
    Goal("Got the Blue Tunic", checkMemoryMask("wCollectedTunics", "2"),
         TileInfo(0x2400, 0x0D01, 0x2400, 0x2401, flipH=True, colormap=[2, 3, 1, 0])),
    Goal("Buy the first shop item", checkMemoryMask("$DAA1", "$10"), TileInfo(0x0880, colormap=[2, 3, 1, 0]), group="shop"),
    Goal("Buy the second shop item", checkMemoryMask("$DAA1", "$20"), TileInfo(0x0880, colormap=[2, 3, 1, 0]), group="shop"),
    Goal("Find the {INSTRUMENT1}", checkMemoryMask("$DB65", "2"), TileInfo(0x1500, colormap=[2, 3, 1, 0])),
    Goal("Find the {INSTRUMENT2}", checkMemoryMask("$DB66", "2"), TileInfo(0x1504, colormap=[2, 3, 1, 0])),
    Goal("Find the {INSTRUMENT3}", checkMemoryMask("$DB67", "2"), TileInfo(0x1508, colormap=[2, 3, 1, 0])),
    Goal("Find the {INSTRUMENT4}", checkMemoryMask("$DB68", "2"), TileInfo(0x150C, colormap=[2, 3, 1, 0])),
    Goal("Find the {INSTRUMENT5}", checkMemoryMask("$DB69", "2"), TileInfo(0x1510, colormap=[2, 3, 1, 0])),
    Goal("Find the {INSTRUMENT6}", checkMemoryMask("$DB6A", "2"), TileInfo(0x1514, colormap=[2, 3, 1, 0])),
    Goal("Find the {INSTRUMENT7}", checkMemoryMask("$DB6B", "2"), TileInfo(0x1518, colormap=[2, 3, 1, 0])),
    Goal("Find the {INSTRUMENT8}", checkMemoryMask("$DB6C", "2"), TileInfo(0x151C, colormap=[2, 3, 1, 0])),
    # {"description": "Moldorm", "group": "d1"},
    # {"description": "Genie in a Bottle", "group": "d2"},
    # {"description": "Slime Eyes", "group": "d3"},
    # {"description": "Angler Fish", "group": "d4"},
    # {"description": "Slime Eel", "group": "d5"},
    # {"description": "Facade", "group": "d6"},
    # {"description": "Evil Eagle", "group": "d7"},
    # {"description": "Hot Head", "group": "d8"},
    # {"description": "2 Followers at the same time", "group": "multifollower"},
    # {"description": "3 Followers at the same time", "group": "multifollower"},
    Goal("Visit the 4 Fountain Fairies", checkMemoryMask(("$D853", "$D9AC", "$D9F3", "$D9FB"), "$80"),
         TileInfo(0x20, shift4=True, colormap=[2, 3, 1, 0])),
    Goal("Have at least 8 Heart Containers", checkMemoryEqualGreater("$DB5B", "8"), TileInfo(0xAA, flipH=True), group="Health"),
    Goal("Have at least 9 Heart Containers", checkMemoryEqualGreater("$DB5B", "9"), TileInfo(0xAA, flipH=True), group="Health"),
    Goal("Have at least 10 Heart Containers", checkMemoryEqualGreater("$DB5B", "10"), TileInfo(0xAA, flipH=True), group="Health"),
    Goal("Got photo 1: Here Stands A Brave Man", checkMemoryMask("$DC0C", "$01"), TileInfo(0x3008, 0x0D0F, colormap=[2, 3, 1, 0])),
    Goal("Got photo 2: Looking over the sea with Marin", checkMemoryMask("$DC0C", "$02"), TileInfo(0x08F0, 0x0D0F, colormap=[2, 3, 1, 0])),
    Goal("Got photo 3: Heads up!", checkMemoryMask("$DC0C", "$04"), TileInfo(0x0E6A, 0x0D0F, 0x0E6B, 0x0E7B)),
    Goal("Got photo 4: Say Mushroom!", checkMemoryMask("$DC0C", "$08"), TileInfo(0x0E60, 0x0D0F, 0x0E61, 0x0E71)),
    Goal("Got photo 5: Ulrira's Secret!", checkMemoryMask("$DC0C", "$10"),
         TileInfo(0x1461, 0x1464, 0x1463, 0x0D0F, colormap=[2, 3, 1, 0])),
    Goal("Got photo 6: Playing with Bowwow!", checkMemoryMask("$DC0C", "$20"),
         TileInfo(0x1A42, 0x0D0F, 0x1A42, 0x1A43, flipH=True, colormap=[2, 3, 1, 0])),
    Goal("Got photo 7: Thief!", checkMemoryMask("$DC0C", "$40"), TileInfo(0x0880, 0x0D0F, colormap=[2, 3, 1, 0])),
    Goal("Got photo 8: Be more careful next time!", checkMemoryMask("$DC0C", "$80"), TileInfo(0x14E0, index4=0x0D0F, colormap=[2, 3, 1, 0])),
    Goal("Got photo 9: I Found Zora!", checkMemoryMask("$DC0D", "$01"),
         TileInfo(0x1906, 0x0D0F, 0x1906, 0x1907, flipH=True, colormap=[2, 3, 1, 0])),
    Goal("Got photo 10: Richard at Kanalet Castle", checkMemoryMask("$DC0D", "$02"), TileInfo(0x15B0, 0x0D0F, colormap=[2, 3, 1, 0])),
    Goal("Got photo 11: Ghost", checkMemoryMask("$DC0D", "$04"), TileInfo(0x1980, 0x0D0F, colormap=[2, 3, 1, 0])),
    Goal("Got photo 12: Close Call", checkMemoryMask("$DC0D", "$08"), TileInfo(0x0FED, 0x0D0F, 0x0FED, 0x0FFD)),
    Goal("Open the 4 Overworld Warp Holes", checkMemoryMask(("$D801", "$D82C", "$D895", "$D8EC"), "$80"),
         TileInfo(0x3E, 0x3E, 0x3E, 0x3E, colormap=[2, 1, 3, 0])),
    Goal("Finish the Raft Minigame", checkMemoryMask("$D87F", "$80"), TileInfo(0x087C, flipH=True, colormap=[2, 3, 1, 0])),
    Goal("Kill the Ball and Chain Trooper", checkMemoryMask("$DAC6", "$10"), TileInfo(0x09A4, colormap=[2, 3, 1, 0])),
    Goal("Destroy all Pillars with the Ball", checkMemoryMask(("$DA14", "$DA15", "$DA18", "$DA19"), "$20"),
         TileInfo(0x166C, flipH=True)),
    FishDaPondGoal("Fish the pond empty", TileInfo(0x0A00, colormap=[2, 3, 1, 0]), group="fishing"),
    Goal("Buy all of the fisherman's fish", "ld a, [$DAB1]\nand $1F\ncp $1F\nret", TileInfo(0x0A00, colormap=[2, 3, 1, 0]),
         group="fishing", when=lambda options: options.skipfishing),  # (patches/fishingMinigame.py skipFishing)
    KillGoal("Kill an Anti-Kirby", 0x91, TileInfo(0x1550, colormap=[2, 3, 1, 0])),
    KillGoal("Kill a Rolling Bones", 0x81, TileInfo(0x0AB6, colormap=[2, 3, 1, 0])),
    KillGoal("Kill a Hinox", 0x89, TileInfo(0x1542, colormap=[2, 3, 1, 0])),
    KillGoal("Kill a Stone Hinox", 0xF4, TileInfo(0x2482, colormap=[2, 3, 1, 0])),
    KillGoal("Kill a Dodongo", 0x60, TileInfo(0x0AA0, flipH=True, colormap=[2, 3, 1, 0])),
    KillGoal("Kill a Cue Ball", 0x8E, TileInfo(0x1566, flipH=True, colormap=[2, 3, 1, 0])),
    KillGoal("Kill a Smasher", 0x92, TileInfo(0x1576, colormap=[2, 3, 1, 0])),

    Goal("Save Marin on the Mountain Bridge", checkMemoryMask("$D808", "$10"), TileInfo(0x1A6C, colormap=[2, 3, 1, 0])),
    Goal("Save Raccoon Tarin", checkMemoryMask("$D851", "$10"), TileInfo(0x1888, colormap=[2, 3, 1, 0])),
    Goal("Trade the {TOADSTOOL} with the witch", checkMemoryMask("$DAA2", "$20"), TileInfo(0x0A30, colormap=[2, 3, 1, 0]), group="witch"),

    Goal("Beat the Color Dungeon", checkMemoryMask("$DDE1", "$10"), TileInfo(0x20, 0x21, 0x6, 0xB0, colormap=[2, 3, 1, 0])),
    Goal("Solve the 3 statue puzzles in Color Dungeon", checkMemoryMask(("$DDEF", "$DDE8", "$DDEA"), "$10"),
         TileInfo(0x2470, flipH=True, colormap=[2, 3, 1, 0])),
    Goal("Enter the secret rupee room in Color Dungeon ", checkMemoryMask("$DDF3", "$80"), TileInfo(0xA6, 0xA7, 0xA6, 0xB0)),
    Goal("Play the Chest Game", checkMemoryMask("$DAF2", "$10"), TileInfo(0x160, 0x170, 0x160, 0x170, flipH=True)),
    Goal("Get the item in the fishing pond", checkMemoryMask("$DAB1", "$10"),
         TileInfo(0xA00, 0xA01, 0xAC, 0xAD, flipH=True, colormap=[2, 3, 1, 0]), group="fishing"),
    ClearTrendyGameGoal("Empty out the Trendy Game", TileInfo(0x890, flipH=True, colormap=[2, 3, 1, 0]), group="trendy"),
    Goal("Open the Kanalet Castle gate", checkMemoryMask("$D879", "$10"), TileInfo(0xE8A, 0xE9A, 0xE8A, 0xE9A)),
    Goal("Read the mural in Southern Face Shrine", checkMemoryMask("$DA6F", "$40"), TileInfo(0x1950, colormap=[2, 3, 1, 0])),
    Goal("Let Marin sing for the walrus", checkMemoryMask("$D8FD", "$20"), TileInfo(0x16E1, 0x16E8, 0x16E3, 0x16EA, colormap=[2, 3, 1, 0]), group="walrus"),
    WalrusWaterGoal("Play a song for the walrus after Marin left", TileInfo(0x170A, colormap=[2, 3, 1, 0]), group="walrus"),
    Goal("Get cursed by the 3 Mad Batters", checkMemoryMask(("$D9E0", "$D9E1", "$D9E2"), "$20"), TileInfo(0x1870, colormap=[2, 3, 1, 0])),
    VacuumMouthGoal("Get sucked in by a Vacuum Mouth", TileInfo(0xA6C, flipH=True)),

    Goal("Collect 4 Maps", checkCountMemoryNotZero(MAP_ADDRESSES, 4), TileInfo(0x1BD0, shift4=True), group="total maps"),
    Goal("Collect 5 Maps", checkCountMemoryNotZero(MAP_ADDRESSES, 5), TileInfo(0x1BD0, shift4=True), group="total maps"),
    Goal("Collect 6 Maps", checkCountMemoryNotZero(MAP_ADDRESSES, 6), TileInfo(0x1BD0, shift4=True), group="total maps"),
    Goal("Collect 4 Compasses", checkCountMemoryNotZero(COMPASS_ADDRESSES, 4), TileInfo(0x1BD2, shift4=True), group="total compasses"),
    Goal("Collect 5 Compasses", checkCountMemoryNotZero(COMPASS_ADDRESSES, 5), TileInfo(0x1BD2, shift4=True), group="total compasses"),
    Goal("Collect 6 Compasses", checkCountMemoryNotZero(COMPASS_ADDRESSES, 6), TileInfo(0x1BD2, shift4=True), group="total compasses"),
    Goal("Collect 4 Stone Beaks", checkCountMemoryNotZero(BEAK_ADDRESSES, 4), TileInfo(0x1BD4, shift4=True), group="total beaks"),
    Goal("Collect 5 Stone Beaks", checkCountMemoryNotZero(BEAK_ADDRESSES, 5), TileInfo(0x1BD4, shift4=True), group="total beaks"),
    Goal("Collect 6 Stone Beaks", checkCountMemoryNotZero(BEAK_ADDRESSES, 6), TileInfo(0x1BD4, shift4=True), group="total beaks"),

    Goal("Collect 4 photos", checkCountMemoryMasks(PHOTO_CHECKS, 4), TileInfo(0x3008, colormap=[2, 3, 1, 0]), group="total photos"),
    Goal("Collect 6 photos", checkCountMemoryMasks(PHOTO_CHECKS, 6), TileInfo(0x3008, colormap=[2, 3, 1, 0]), group="total photos"),
    Goal("Collect 8 photos", checkCountMemoryMasks(PHOTO_CHECKS, 8), TileInfo(0x3008, colormap=[2, 3, 1, 0]), group="total photos"),

    Goal("Learn 2 songs", checkCountMemoryMasks((("$DB49", "$04"), ("$DB49", "$02"), ("$DB49", "$01")), 2), TileInfo(0x4E90, 0x4E91, 0x1A0E, 0x1A0F)),
    Goal("Find 3 instruments", checkCountMemoryMasks(((str(0xDB65 + i), "$02") for i in range(8)), 3),
         TileInfo(0x1500, 0x1501, 0x1504, 0x1505, colormap=[2, 3, 1, 0]), group="total instruments"),
    Goal("Find 4 instruments", checkCountMemoryMasks(((str(0xDB65 + i), "$02") for i in range(8)), 4),
         TileInfo(0x1500, 0x1501, 0x1504, 0x1505, colormap=[2, 3, 1, 0]), group="total instruments"),
    Goal("Find 5 instruments", checkCountMemoryMasks(((str(0xDB65 + i), "$02") for i in range(8)), 5),
         TileInfo(0x1500, 0x1501, 0x1504, 0x1505, colormap=[2, 3, 1, 0]), group="total instruments"),
    Goal("Activate 3 dungeon warps", checkCountMemoryMasks(((str(0xDB65 + i), "$01") for i in range(8)), 3),
         TileInfo(0x25, 0x24, 0x1E, 0x1F, colormap=[2, 3, 1, 0]), group="total minibosses"),
    Goal("Activate 4 dungeon warps", checkCountMemoryMasks(((str(0xDB65 + i), "$01") for i in range(8)), 4),
         TileInfo(0x25, 0x24, 0x1E, 0x1F, colormap=[2, 3, 1, 0]), group="total minibosses"),
    Goal("Activate 5 dungeon warps", checkCountMemoryMasks(((str(0xDB65 + i), "$01") for i in range(8)), 5),
         TileInfo(0x25, 0x24, 0x1E, 0x1F, colormap=[2, 3, 1, 0]), group="total minibosses"),
    Goal("Use 2 keys on the overworld", checkCountMemoryMasks(OW_KEY_CHECKS, 2), TileInfo(0xF08, 0xF18, 0xF09, 0xF19), group="ow keys"),
    Goal("Use 3 keys on the overworld", checkCountMemoryMasks(OW_KEY_CHECKS, 3), TileInfo(0xF08, 0xF18, 0xF09, 0xF19), group="ow keys"),
    Goal("Use 4 keys on the overworld", checkCountMemoryMasks(OW_KEY_CHECKS, 4), TileInfo(0xF08, 0xF18, 0xF09, 0xF19), group="ow keys"),

    KillGoal("Kill an Armos Statue", 0x0F, TileInfo(0xEA6, 0xEB6, 0xEA7, 0xEB7)),
    KillGoal("Kill a Pokey", 0xE3, TileInfo(0x8C4, flipH=True, colormap=[2, 3, 1, 0]), extra_check="State1"),
    KillGoal("Kill a Piranha Plant", 0xA2, TileInfo(0x1640, flipH=True, colormap=[2, 3, 1, 0])),
    KillGoal("Kill a Wizrobe", 0x21, TileInfo(0x950, flipH=True, colormap=[2, 3, 1, 0])),
    KillGoal("Kill a group of Three-of-a-Kinds (hearts)", 0x90, TileInfo(0x1594, colormap=[2, 3, 1, 0]), extra_check="Direction", extra_value=0, group="3-of-a-kind"),
    KillGoal("Kill a group of Three-of-a-Kinds (diamonds)", 0x90, TileInfo(0x1590, colormap=[2, 3, 1, 0]), extra_check="Direction", extra_value=1, group="3-of-a-kind"),
    KillGoal("Kill a group of Three-of-a-Kinds (spades)", 0x90, TileInfo(0x1598, colormap=[2, 3, 1, 0]), extra_check="Direction", extra_value=2, group="3-of-a-kind"),
    KillGoal("Kill a group of Three-of-a-Kinds (clubs)", 0x90, TileInfo(0x159C, colormap=[2, 3, 1, 0]), extra_check="Direction", extra_value=3, group="3-of-a-kind"),
] + LOZR_GOALS


def unfitGoals(options):
    """The goals the settings make impossible, or done from the start, and LoZR's goals of settings that are off"""
    from itempool import startsWithGoldenLeaves
    hearts = ["Have at least %d Heart Containers" % n for n in (8, 9, 10)]
    skip = set()
    if options.hpmode in ("5hit", "extralow"):  # no heart containers or pieces
        skip.update(hearts)
    elif options.hpmode == "low":  # heart pieces only: 8 hearts at most
        skip.update(hearts[1:])
    elif options.hpmode == "inverted":  # 9 hearts at the start
        skip.update(hearts[:2])
    if options.bowwow == "swordless":
        skip.add("Find the L2 {SWORD}")
    if startsWithGoldenLeaves(options):  # 4 leaves at the start
        skip.update(("Find 3 of the Golden Leaves", "Find 4 of the Golden Leaves"))
    start = {options.startitem1, options.startitem2}
    return [goal for goal in BINGO_GOALS if goal.description in skip or getattr(goal, "item", None) in start
            or (goal.when is not None and not goal.when(options))]


# What a goal needs, for the overworlds other than the normal one (randomizeGoals with have, from availability):
# "ow": the game's overworld, its places and people (normal, no dungeons); ("rooms", n): dungeon n's rooms (0: the
# Color Dungeon); ("instrument", n): dungeon n's instrument; ("dungeons", k): k dungeons' rooms; ("item", NAME, k): k
# of an item in the item pool; ("items", PREFIX, k): k items whose name starts with it; ("hearts", k): k hearts in
# all; ("rupees", k): k rupees in the pool. A goal not listed needs nothing. (Where an enemy lives: its rooms in the
# game, "ow" or ("rooms", n); any one of them will do: ("any", need, need...))
_OW = ("ow",)
def _rooms(*n): return ("any",) + tuple(("rooms", d) for d in n)
NEEDS = {
    "Find the {BOOMERANG}": [("item", BOOMERANG, 1)], "Find the {HOOKSHOT}": [("item", HOOKSHOT, 1)],
    "Find the {MAGIC_ROD}": [("item", MAGIC_ROD, 1)], "Find the {PEGASUS_BOOTS}": [("item", PEGASUS_BOOTS, 1)],
    "Find the {FEATHER}": [("item", FEATHER, 1)], "Find the {POWER_BRACELET}": [("item", POWER_BRACELET, 1)],
    "Find the L2 {POWER_BRACELET}": [("item", POWER_BRACELET, 2)], "Find the {FLIPPERS}": [("item", FLIPPERS, 1)],
    "Find the {OCARINA}": [("item", OCARINA, 1)], "Have the {MEDICINE}": [("item", MEDICINE, 1)],
    "Find the {BOW}": [("item", BOW, 1)], "Find the {SHOVEL}": [("item", SHOVEL, 1)],
    "Have the {TOADSTOOL}": [("item", TOADSTOOL, 1)], "Find the L2 {SHIELD}": [("item", SHIELD, 2)],
    "Find 5 Secret Seashells": [("item", SEASHELL, 5)], "Find 10 Secret Seashells": [("item", SEASHELL, 10)],
    "Find 15 Secret Seashells": [("item", SEASHELL, 15)], "Find the L2 {SWORD}": [("item", SWORD, 2)],
    "Find the {TAIL_KEY}": [("item", TAIL_KEY, 1)], "Find the {SLIME_KEY}": [("item", SLIME_KEY, 1)],
    "Find the {ANGLER_KEY}": [("item", ANGLER_KEY, 1)], "Find the {FACE_KEY}": [("item", FACE_KEY, 1)],
    "Find the {BIRD_KEY}": [("item", BIRD_KEY, 1)],
    "Talk to a buzz blob": [_OW], "Turtle Rock Entrance Boss": [_OW], "Kill Master Stalfos": [("rooms", 5)],
    "{BOMB} upgrade": [("item", MAX_BOMBS_UPGRADE, 1)], "Arrow upgrade": [("item", MAX_ARROWS_UPGRADE, 1)],
    "{MAGIC_POWDER} upgrade": [("item", MAX_POWDER_UPGRADE, 1)], "Kill the giant ghini": [_OW],
    "Got the Ballad of the Wind Fish": [("item", SONG1, 1)], "Got the Manbo's Mambo": [("item", SONG2, 1)],
    "Got the Frog's Song of Soul": [("item", SONG3, 1)],
    "Find 3 of the Golden Leaves": [("item", GOLD_LEAF, 3)], "Find 4 of the Golden Leaves": [("item", GOLD_LEAF, 4)],
    "Find the 5 Golden Leaves": [("item", GOLD_LEAF, 5)],
    "Win the Yoshi Doll item in the Trendy Game": [_OW], "Give the banana to Kiki": [_OW],
    "Have 900 or more rupees": [("rupees", 900)], "Have 1000 or more rupees": [("rupees", 1000)],
    "Have exactly 777 rupees": [("rupees", 777)], "Bonk the Beach Monkey": [_OW],
    "Got the Red Tunic": [("item", RED_TUNIC, 1)], "Got the Blue Tunic": [("item", BLUE_TUNIC, 1)],
    "Buy the first shop item": [_OW], "Buy the second shop item": [_OW], "Buy 6 shop items": [_OW],
    "Buy 10 shop items": [_OW], "Visit the 4 Fountain Fairies": [_OW],
    "Have at least 8 Heart Containers": [("hearts", 8)], "Have at least 9 Heart Containers": [("hearts", 9)],
    "Have at least 10 Heart Containers": [("hearts", 10)],
    "Open the 4 Overworld Warp Holes": [_OW], "Finish the Raft Minigame": [_OW],
    "Kill the Ball and Chain Trooper": [_OW], "Destroy all Pillars with the Ball": [("rooms", 7)],
    "Fish the pond empty": [_OW], "Buy all of the fisherman's fish": [_OW], "Kill an Anti-Kirby": [_rooms(7)], "Kill a Rolling Bones": [_rooms(1, 8)],
    "Kill a Hinox": [_rooms(2, 7, 8)], "Kill a Stone Hinox": [_rooms(0)], "Kill a Dodongo": [_rooms(3, 6, 8)],
    "Kill a Cue Ball": [_rooms(4, 8)], "Kill a Smasher": [_rooms(6, 8)],
    "Save Marin on the Mountain Bridge": [_OW], "Save Raccoon Tarin": [_OW],
    "Trade the {TOADSTOOL} with the witch": [_OW], "Beat the Color Dungeon": [("rooms", 0)],
    "Solve the 3 statue puzzles in Color Dungeon": [("rooms", 0)],
    "Enter the secret rupee room in Color Dungeon ": [("rooms", 0)], "Play the Chest Game": [_OW],
    "Get the item in the fishing pond": [_OW], "Empty out the Trendy Game": [_OW], "Open the Kanalet Castle gate": [_OW],
    "Read the mural in Southern Face Shrine": [_OW], "Let Marin sing for the walrus": [_OW],
    "Play a song for the walrus after Marin left": [_OW], "Get cursed by the 3 Mad Batters": [_OW],
    "Get sucked in by a Vacuum Mouth": [_OW],
    "Collect 4 Maps": [("items", "MAP", 4)], "Collect 5 Maps": [("items", "MAP", 5)],
    "Collect 6 Maps": [("items", "MAP", 6)], "Collect 4 Compasses": [("items", "COMPASS", 4)],
    "Collect 5 Compasses": [("items", "COMPASS", 5)], "Collect 6 Compasses": [("items", "COMPASS", 6)],
    "Collect 4 Stone Beaks": [("items", "STONE_BEAK", 4)], "Collect 5 Stone Beaks": [("items", "STONE_BEAK", 5)],
    "Collect 6 Stone Beaks": [("items", "STONE_BEAK", 6)], "Learn 2 songs": [("items", "SONG", 2)],
    "Find 3 instruments": [("items", "INSTRUMENT", 3)], "Find 4 instruments": [("items", "INSTRUMENT", 4)],
    "Find 5 instruments": [("items", "INSTRUMENT", 5)], "Activate 3 dungeon warps": [("dungeons", 4)],
    "Activate 4 dungeon warps": [("dungeons", 5)], "Activate 5 dungeon warps": [("dungeons", 6)],
    "Use 2 keys on the overworld": [_OW], "Use 3 keys on the overworld": [_OW], "Use 4 keys on the overworld": [_OW],
    "Kill an Armos Statue": [_OW], "Kill a Pokey": [_OW], "Kill a Piranha Plant": [_rooms(2, 3)],
    "Kill a Wizrobe": [_rooms(6, 7)], "Kill a group of Three-of-a-Kinds (hearts)": [_rooms(1, 7)],
    "Kill a group of Three-of-a-Kinds (diamonds)": [_rooms(1, 7)], "Kill a group of Three-of-a-Kinds (spades)": [_rooms(1, 7)],
    "Kill a group of Three-of-a-Kinds (clubs)": [_rooms(1, 7)],
    "Find the L3 {SWORD}": [("item", SWORD, 3)], "Find the L4 {SWORD}": [("item", SWORD, 4)],
    "Find the {SILVER_ARROWS}": [("item", SILVER_ARROWS, 1)], "Find the large wallet": [("item", WALLET, 1)],
    "Find the tycoon wallet": [("item", WALLET, 2)], "Find 10 {TRIFORCE_PIECE}s": [("item", TRIFORCE_PIECE, 10)],
    "Find 15 {TRIFORCE_PIECE}s": [("item", TRIFORCE_PIECE, 15)], "Find 3 Boss Souls": [("items", "BOSS_SOUL", 3)],
    "Find 4 Boss Souls": [("items", "BOSS_SOUL", 4)], "Find 5 Boss Souls": [("items", "BOSS_SOUL", 5)],
    "Visit 6 dungeons": [("dungeons", 6)], "Visit all 9 dungeons": [("dungeons", 9)],
    "Explore 100 overworld screens": [_OW], "Explore 150 overworld screens": [_OW],
    "Loot the Moblin cave": [_OW], "Trade with Papahl on the mountain": [_OW], "Finish the signpost maze": [_OW],
}
for _n, _name in enumerate(DUNGEONS):  # (MAP1 is Tail Cave's, MAP0 the Color Dungeon's)
    NEEDS["Map and Compass in %s" % _name] = [("item", "MAP%d" % ((_n + 1) % 9), 1), ("item", "COMPASS%d" % ((_n + 1) % 9), 1)]
for _n in range(1, 9):
    NEEDS["Find the {INSTRUMENT%d}" % _n] = [("item", "INSTRUMENT%d" % _n, 1)]
for _goal in BINGO_GOALS:
    if "photo" in _goal.description:
        NEEDS[_goal.description] = [_OW]
assert all(any(goal.description == name for goal in BINGO_GOALS) for name in NEEDS), "NEEDS names a goal that is not there"


def availability(settings, world_setup, logic, item_pool):
    """What the overworld has, for NEEDS: (overworld places, {dungeons with their rooms}, {item: count in the pool})"""
    ow = settings.overworld in ("normal", "nodungeons")
    if settings.overworld == "nodungeons":  # (only each boss room)
        rooms = set()
    elif settings.overworld == "dungeonchain":  # (the game's dungeons in the chain; the others are made up)
        rooms = {d for d in world_setup.dungeon_chain if isinstance(d, int)}
    else:
        rooms = {location.dungeon for location in logic.location_list if location.dungeon is not None}
    return ow, rooms, dict(item_pool)


def fits(goal, have):
    ow, rooms, pool = have
    def met(need):
        kind = need[0]
        if kind == "ow":
            return ow
        if kind == "rooms":
            return need[1] in rooms
        if kind == "any":
            return any(met(n) for n in need[1:])
        if kind == "dungeons":
            return len(rooms) >= need[1]
        if kind == "item":
            return pool.get(need[1], 0) >= need[2]
        if kind == "items":
            return sum(count for name, count in pool.items() if name.startswith(need[1])) >= need[2]
        if kind == "hearts":
            return 3 + pool.get(HEART_CONTAINER, 0) + pool.get(HEART_PIECE, 0) // 4 >= need[1]
        if kind == "rupees":
            return sum(int(name[7:]) * count for name, count in pool.items() if name.startswith("RUPEES_") and name[7:].isdigit()) >= need[1]
        raise ValueError(need)
    return all(met(need) for need in NEEDS.get(goal.description, ()))


def randomizeGoals(rnd, options, pots=(), enemies=(), have=None):
    """25 goals of different groups. have (availability): only the goals the overworld can do."""
    unfit = unfitGoals(options)
    goals = [goal for goal in BINGO_GOALS if goal not in unfit and (have is None or fits(goal, have))]
    if pots:
        goals.append(SpotGoal(pots))
    if enemies:
        goals.append(DropGoal(pots, enemies))
    goals += [ClearGoal(dungeon, options) for n, dungeon in enumerate(DUNGEONS)
              if have is None or (n + 1) % 9 in have[1]]
    rnd.shuffle(goals)
    has_group = set()
    for n in range(len(goals)):
        if goals[n].group:
            if goals[n].group in has_group:
                goals[n] = None
            else:
                has_group.add(goals[n].group)
    goals = [goal for goal in goals if goal is not None]
    if len(goals) < 25:  # (randomizer.py tries another world)
        raise RuntimeError("Only %d kinds of bingo goals fit this overworld" % len(goals))
    return goals[:25]


def setBingoGoal(rom, goals, mode, mixed=False, game_map=True):
    # game_map: the overworld is the game's (normal, no dungeons): the egg's rooms are where the game has them
    # mixed: one of the mix and match goals (patches/goal.py setMixGoal): a done board sets bit 0 of $D9AF (the
    # room status of room $1AF, an unused D5 room) and the game goes on
    assert len(goals) == 25

    for goal in goals:
        for bank, addr, current, target in goal.extra_patches:
            rom.patch(bank, addr, current, target)

    # Setup the bingo card visuals
    be = BackgroundEditor(rom, 0x15)
    ba = BackgroundEditor(rom, 0x15, attributes=True)
    wall_tiles = []
    for y in range(2):
        for x in range(4):
            wall_tiles.append(be.tiles[0x9800 + x + y * 0x20])
    for y in range(18):
        for x in range(20):
            be.tiles[0x9800 + x + y * 0x20] = (x + (y & 2)) % 4 | ((y % 2) * 4)
            ba.tiles[0x9800 + x + y * 0x20] = 0x01

    for y in range(5):
        for x in range(5):
            idx = x + y * 5
            be.tiles[0x9843 + x * 3 + y * 3 * 0x20] = 8 + idx * 4
            be.tiles[0x9844 + x * 3 + y * 3 * 0x20] = 10 + idx * 4
            be.tiles[0x9863 + x * 3 + y * 3 * 0x20] = 9 + idx * 4
            be.tiles[0x9864 + x * 3 + y * 3 * 0x20] = 11 + idx * 4

            ba.tiles[0x9843 + x * 3 + y * 3 * 0x20] = 0x03
            ba.tiles[0x9844 + x * 3 + y * 3 * 0x20] = 0x03
            ba.tiles[0x9863 + x * 3 + y * 3 * 0x20] = 0x03
            ba.tiles[0x9864 + x * 3 + y * 3 * 0x20] = 0x03
    be.store(rom)
    ba.store(rom)

    tiles = b''
    for wall_tile_index in wall_tiles:
        tiles += rom.banks[0x30][0x3000+wall_tile_index*0x10:0x3010+wall_tile_index*0x10]
    for goal in goals:
        tiles += goal.tile_info.get(rom)
    rom.banks[0x30][0x3000:0x3000 + len(tiles)] = tiles

    # Patch the mural palette to have more useful entries for us
    rom.patch(0x21, 0x36EE, ASM("dw $7C00, $7C00, $7C00, $7C00"), ASM("dw $7FFF, $56b5, $294a, $0000"))
    rom.patch(0x21, 0x36F6, ASM("dw $7C00, $7C00, $7C00, $7C00"), ASM("dw $43f0, $32ac, $1946, $0000"))

    # Patch the face shrine mural handler stage 4, we want to jump to bank 0x0D, which normally contains
    # DMG graphics, but gives us a lot of room for our own code and graphics.
    rom.patch(0x01, 0x2B81, 0x2B99, ASM("""
        ldh  a, [hMapId]
        cp   $16
        jr   nz, notFaceShrineMural
        ld   hl, $DA6F
        set  6, [hl] ; set a flag for use in a bingo goal
    notFaceShrineMural:
        ld   a,  $0D
        ld   hl, $4000
        push hl
        jp   $080C ; switch bank
    """), fill_nop=True)
    # Fix that the mural is always centered on screen, instead offset it properly
    rom.patch(0x18, 0x1E3D, ASM("add hl, bc\nld [hl], $50"), ASM("call $7FD6"))
    rom.patch(0x18, 0x3FD6, "00" * 8, ASM("""
        add hl, bc
        ld  a, [hl]
        and $F0
        add a, $0F
        ld  [hl], a
        ret
    """))

    # In stage 5, just exit the mural without waiting for a button press.
    rom.patch(0x01, 0x2B9E, ASM("jr z, $07"), "", fill_nop=True)

    # Our custom stage 4
    rom.patch(0x0D, 0x0000, 0x3000, ASM("""
wState := $C3C4 ; Our internal state, guaranteed to be 0 on the first entry.
wCursorX := $D100
wCursorY := $D101

    call mainHandler
    ; Make sure we return with bank 1 active.
    ld   a, $01
    jp   $080C ; switch bank

mainHandler:
    ld   a, [wState]
    rst  0
    dw   init
    dw   checkGoalDone
    dw   chooseSquare
    dw   waitDialogDone
    dw   finishGame

init:
    xor  a
    ld   [wCursorX], a
    ld   [wCursorY], a
    inc  a
    ld   [wState], a
    di
    ldh  [$FF4F], a ; 2nd vram bank

    ld   hl, $9843
    ld   c, 25
    ld   b, $00
.checkDoneLoop:
    push bc
    push hl
    ld   a, b
    call goalCheck
    pop  hl
    jr   nz, .notDone
.statWait1:
    ldh  a, [$FF41] ;STAT
    and  $02
    jr   nz, .statWait1 
    ld   a, $04
    ldi  [hl], a
    ldd  [hl], a

    ld   bc, $0020
    add  hl, bc
.statWait2:
    ldh  a, [$FF41] ;STAT
    and  $02
    jr   nz, .statWait2 
    ld   a, $04
    ldi  [hl], a
    ldd  [hl], a

    ld   bc, $FFE0
    add  hl, bc
.notDone:
    inc  hl
    inc  hl
    inc  hl
    ld   a, l
    and  $1F
    cp   $12
    jr   nz, .noRowSkip
    ld   bc, $0060 - 5*3
    add  hl, bc
.noRowSkip:
    pop  bc
    inc  b
    dec  c
    jr   nz, .checkDoneLoop

    xor  a
    ldh  [$FF4F], a ; 1st vram bank
    ei

checkGoalDone:
    ld   a, $02
    ld   [wState], a
    ; Check if the egg event is already triggered (mixed: if the bingo is done)
    {done_check}

    call checkAnyGoal
    ret  c

    ; Goal done, give a message and goto state to finish the game
    ld   hl, $D9AF
    set  0, [hl]
    ld   a, $04
    ld   [wState], a
    ld   a, $E7 
    call $2385 ; open dialog 
    ret

chooseSquare:
    ld   hl, $C000 ; oam buffer

    ; Draw the cursor
    ld   a, [wCursorY]
    call multiA24
    add  a, $27
    ldi  [hl], a
    ld   a, [wCursorX]
    call multiA24
    add  a, $24
    ldi  [hl], a
    ld   a, $A2
    ldi  [hl], a
    ld   a, $02
    ldi  [hl], a

    ldh  a, [$FFCC] ; button presses
    bit  0, a
    jr   nz, .right
    bit  1, a
    jr   nz, .left
    bit  2, a
    jr   nz, .up
    bit  3, a
    jr   nz, .down
    bit  4, a
    jr   nz, .showText
    bit  5, a
    jr   nz, exitMural
    bit  7, a
    jr   nz, exitMural
    ret

.right:
    ld   a, [wCursorX]
    cp   $04
    ret  z
    inc  a
    ld   [wCursorX], a
    ret

.left:
    ld   a, [wCursorX]
    and  a
    ret  z
    dec  a
    ld   [wCursorX], a
    ret

.down:
    ld   a, [wCursorY]
    cp   $04
    ret  z
    inc  a
    ld   [wCursorY], a
    ret

.up:
    ld   a, [wCursorY]
    and  a
    ret  z
    dec  a
    ld   [wCursorY], a
    ret

.showText:
    ld   a, [wCursorY]
    ld   c, a
    add  a, a
    add  a, a
    add  a, c
    ld   c, a
    ld   a, [wCursorX]
    add  a, c
    add  a, a
    ld   l, a
    ld   h, $00
    ld   de, messageTable
    add  hl, de
    ldi  a, [hl]
    ld   h, [hl]
    ld   l, a
    ld   de, wCustomMessage
.copyLoop:
    ldi  a, [hl]
    ld   [de], a
    inc  de
    inc  a
    jr   nz, .copyLoop

    ld   a, $C9 
    call $2385 ; open dialog 
    ld   a, [wCursorY]
    cp   $03
    ld   a, [wDialogState]
    jr   nc, .top
    or   $80
    jr  .bottom
.top:
    and  $7F
.bottom:
    ld   [wDialogState], a ; dialog position depends on the selected row
    ld   a, $03
    ld   [wState], a
    ret

waitDialogDone:
    ld   a, [wDialogState]
    and  a
    ret  nz
    ld   a, $02 ; choose square
    ld   [wState], a
    ret

exitMural:
    ld   hl, $DB96 ;gameplay subtype 
    inc  [hl]
    ret

finishGame:
    ld   a, [wDialogState]
    and  a
    ret  nz
    
    ldh  a, [$FFCC] ; button presses
    and  a
    ret  z
    
    {finish}

multiA24:
    ld   c, a
    add  a, a
    add  a, c
    add  a, a
    add  a, a
    add  a, a
    ret

flipZ:
    jr   nz, setZ
clearZ: 
    rra
    ret
setZ:
    cp   a
    ret

checkAnyGoal:
    xor  a
    push af
    call checkGoalRow1
    {inc_counter}
    call checkGoalRow2
    {inc_counter}
    call checkGoalRow3
    {inc_counter}
    call checkGoalRow4
    {inc_counter}
    call checkGoalRow5
    {inc_counter}
    call checkGoalCol1
    {inc_counter}
    call checkGoalCol2
    {inc_counter}
    call checkGoalCol3
    {inc_counter}
    call checkGoalCol4
    {inc_counter}
    call checkGoalCol5
    {inc_counter}
    call checkGoalDiagonal0
    {inc_counter}
    call checkGoalDiagonal1
    {inc_counter}
    pop  af
    cp   {req_rows}
    ret

checkGoalRow1:
    call goalcheck_0
    ret  nz
    call goalcheck_1
    ret  nz
    call goalcheck_2
    ret  nz
    call goalcheck_3
    ret  nz
    call goalcheck_4
    ret

checkGoalRow2:
    call goalcheck_5
    ret  nz
    call goalcheck_6
    ret  nz
    call goalcheck_7
    ret  nz
    call goalcheck_8
    ret  nz
    call goalcheck_9
    ret

checkGoalRow3:
    call goalcheck_10
    ret  nz
    call goalcheck_11
    ret  nz
    call goalcheck_12
    ret  nz
    call goalcheck_13
    ret  nz
    call goalcheck_14
    ret

checkGoalRow4:
    call goalcheck_15
    ret  nz
    call goalcheck_16
    ret  nz
    call goalcheck_17
    ret  nz
    call goalcheck_18
    ret  nz
    call goalcheck_19
    ret

checkGoalRow5:
    call goalcheck_20
    ret  nz
    call goalcheck_21
    ret  nz
    call goalcheck_22
    ret  nz
    call goalcheck_23
    ret  nz
    call goalcheck_24
    ret

checkGoalCol1:
    call goalcheck_0
    ret  nz
    call goalcheck_5
    ret  nz
    call goalcheck_10
    ret  nz
    call goalcheck_15
    ret  nz
    call goalcheck_20
    ret

checkGoalCol2:
    call goalcheck_1
    ret  nz
    call goalcheck_6
    ret  nz
    call goalcheck_11
    ret  nz
    call goalcheck_16
    ret  nz
    call goalcheck_21
    ret

checkGoalCol3:
    call goalcheck_2
    ret  nz
    call goalcheck_7
    ret  nz
    call goalcheck_12
    ret  nz
    call goalcheck_17
    ret  nz
    call goalcheck_22
    ret

checkGoalCol4:
    call goalcheck_3
    ret  nz
    call goalcheck_8
    ret  nz
    call goalcheck_13
    ret  nz
    call goalcheck_18
    ret  nz
    call goalcheck_23
    ret

checkGoalCol5:
    call goalcheck_4
    ret  nz
    call goalcheck_9
    ret  nz
    call goalcheck_14
    ret  nz
    call goalcheck_19
    ret  nz
    call goalcheck_24
    ret

checkGoalDiagonal0:
    call goalcheck_0
    ret  nz
    call goalcheck_6
    ret  nz
    call goalcheck_12
    ret  nz
    call goalcheck_18
    ret  nz
    call goalcheck_24
    ret

checkGoalDiagonal1:
    call goalcheck_4
    ret  nz
    call goalcheck_8
    ret  nz
    call goalcheck_12
    ret  nz
    call goalcheck_16
    ret  nz
    call goalcheck_20
    ret

messageTable:
""".format(inc_counter="jr nz, 3 \n pop de \n inc d \n push de", req_rows=REQUIRED_ROWS[mode],
           done_check="ld a, [$D9AF]\n and $01\n ret nz" if mixed else "ld a, [$D806]\n and $10\n ret nz",
           finish="jp exitMural" if mixed else 'xor a\n ld [$DB96], a\n inc a\n ld [$DB95], a\n ret  ; Goto "credits"') +
    "\n".join(["dw message_%d" % (n) for n in range(25)]) + "\n" +
    "\n".join(["message_%d:\n  db m\"%s\"" % (n, goal.description) for n, goal in
               enumerate(goals)]) + "\n" +
    """
    goalCheck:
        rst  0
    """ +
    "\n".join(["dw goalcheck_%d" % (n) for n in range(25)]) + "\n" +
    "\n".join(["goalcheck_%d:\n  %s\n" % (n, goal.code) for n, goal in
               enumerate(goals)]) + "\n", 0x4000), fill_nop=True)
    rom.texts[0xE7] = formatText("BINGO!" if mixed else "BINGO!\nPress any button to finish.")

    # Patch the game to call a bit of our code when an enemy is killed by patching into the drop item handling
    rom.patch(0x00, 0x3F50, ASM("ld a, $03\nld [$C113], a\nld [$2100], a\ncall $55CF"), ASM("""
        ld a, $0D
        ld [$C113], a
        ld [$2100], a
        call $7000
    """))
    rom.patch(0x0D, 0x3000, 0x4000, ASM("""
        ld   hl, %s     ; LoZR: one more enemy defeated (KILL_COUNT)
        inc  [hl]
        jr   nz, killCounted
        inc  hl
        inc  [hl]
    killCounted:
        ldh  a, [$FFEB] ; active entity
    """ % KILL_COUNT + "\n".join([goal.kill_code for goal in goals if goal.kill_code is not None]) + """
done:   ; Return to normal item drop handler
        ld   a,  $03   ;normal drop item handler bank
        ld   hl, $55CF ;normal drop item handler address
        push hl
        jp   $080F ; switch bank
    """, 0x7000), fill_nop=True)

    if not mixed:  # the bingo wins: Dethl does not, and the egg is open
        # Patch Dethl to warp you outside
        rom.patch(0x15, 0x0682, 0x069B, ASM("""
            ld   a, $0B
            ld   [$DB95], a
            call $0C7D

            ld   a, $07
            ld   [$DB96], a
        """), fill_nop=True)
        re = RoomEditor(rom, 0x274)
        re.objects += [ObjectWarp(0, 0, 0x06, 0x58, 0x40)] * 4
        re.store(rom)
        # Patch the egg to be always open (its room's status: $D806, or the random overworld's egg room, mapgen
        # EggEntrance)
        for bank, addr, jump in ((0x00, 0x31F5, 0x25), (0x20, 0x2DEA, 0x29)):
            code = rom.banks[bank][addr:addr + 7]
            assert code[0] == 0xFA and code[2] == 0xD8 and code[3:] == bytes([0xE6, 0x10, 0x28, jump]), code.hex()
            rom.banks[bank][addr:addr + 7] = bytes(7)

    # Patch unused entity 4C into our bingo board.
    rom.patch(0x03, 0x004C, "41", "82")
    rom.patch(0x03, 0x0147, "00", "98")
    rom.patch(0x20, 0x00e4, "000000", ASM("dw $5e1b\ndb $18"))

    # Use graphics for our bingo board from 2nd WRAM bank.
    rom.patch(0x18, 0x1E0B,
              "00F85003" + "00005203" + "00085403" + "00105603",
              "00F8520B" + "0000540B" + "0008560B" + "0010580B")

    # Add the bingo board to marins house
    re = RoomEditor(rom, 0x2A3)
    re.entities.append((2, 0, 0x4C))
    re.store(rom)

    if game_map:
        # Add the bingo board to the room before the egg
        re = RoomEditor(rom, 0x016)
        re.removeObject(4, 5)
        re.entities.append((3, 4, 0x4C))
        re.updateOverlay()
        re.store(rom)

    if not mixed and game_map:  # the bingo wins: Dethl does not, and the egg is open
        # Remove the egg event from the egg room (no bomb triggers for you!)
        re = RoomEditor(rom, 0x006)
        re.entities = []
        re.store(rom)

        rom.texts[0xCF] = formatText("""
            Bingo!
            Young lad, I mean... #####, the hero!
            You have bingo!
            You have proven your wisdom, courage and power!
            ... ... ... ...
            As part of the Wind Fish's spirit, I am the guardian of his dream world...
            But one day, we decided to have a bingo game.
            Then you, #####, came to win the bingo...
            Thank you, #####...
            My work is done...
            The Wind Fish will wake soon.
            Good bye...Bingo!
        """)
        rom.texts[0xCE] = rom.texts[0xCF]
