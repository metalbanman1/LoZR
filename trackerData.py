"""The LoZR tracker's view of a seed (www/tracker.html), read from the generated ROM, so a ROM made anywhere works.

fromRom(data) gives a JSON-ready dict:
  header: the ROM's bytes $0134-$014F. The tracker finds the seed RetroArch runs by them (the checksum differs per seed).
  seed, settings (the short settings string), race.
  goal: the goal setting and how many instruments or triforce pieces open the egg (from its text).
  checks: each check's id, name, area, dungeon, map cell (the overworld room where you go to reach it) and the memory
    that says it is done: address & mask (or alt & mask) set. Pots, bushes, rocks and enemy drops: their bit at $B300.
It holds no item placements, so it is safe in races.
"""
import base64
import io
import re

from romTables import ROMWithTables
from settings import Settings
import worldSetup
import logic.main
from locations.keyLocation import KeyLocation
from locations.pot import Pot
import patches.mapbar

POT_BITS = 0xB300  # patches/pots.py PotBit: a spot's bit (pots, bushes, rocks and enemy drops share them)
HEADER = (0x134, 0x150)


# Item icons, drawn from the ROM's own sprites as the game shows them in chests (patches/bank3e.asm/chest.asm
# ItemSpriteTable and LargeItemSpriteTable): (tile, attributes) for each 8x16 sprite, left to right.
ICONS = {
    "sword": [(0x84, 0x15)], "shield": [(0x86, 0x15)], "bracelet": [(0x82, 0x15)], "bow": [(0x88, 0x14)],
    "hookshot": [(0x8A, 0x14)], "rod": [(0x8C, 0x14)], "boots": [(0x98, 0x16)], "ocarina": [(0x80, 0x1F)],
    "feather": [(0x82, 0x1D)], "shovel": [(0x96, 0x17)], "powder": [(0x84, 0x1C)], "bomb": [(0x80, 0x15)],
    "flippers": [(0x94, 0x15)], "boomerang": [(0xA4, 0x14)], "medicine": [(0xA0, 0x14)], "lens": [(0x9A, 0x10)],
    "tailkey": [(0x8C, 0x1C)], "anglerkey": [(0x8E, 0x1C)], "facekey": [(0x90, 0x1C)], "birdkey": [(0x92, 0x1C)],
    "slimekey": [(0x8A, 0x1C)], "leaf": [(0x94, 0x1C)], "map": [(0x96, 0x1C)], "compass": [(0x98, 0x1D)],
    "beak": [(0x9A, 0x1C)], "nightmarekey": [(0x9C, 0x1C)], "smallkey": [(0x9E, 0x1F)], "seashell": [(0x9E, 0x14)],
    "toadstool": [(0x86, 0x1C)], "bosssoul": [(0x9C, 0x1D)], "triforce": [(0x42, 0x1C)],
    "silverarrows": [(0x88, 0x17)], "rupee": [(0xA6, 0x15)], "rupoor": [(0x48, 0x0C)],
    "wallet1": [(0x44, 0x19)], "wallet2": [(0x44, 0x1B)], "wallet3": [(0x4A, 0x1C)],
    "heartpiece": [(0xAC, 0x02), (0xAC, 0x22)], "heartcontainer": [(0xAA, 0x04), (0xAA, 0x24)],
    "song1": [(0x36, 0x09), (0x36, 0x29)], "song2": [(0x38, 0x0B), (0x38, 0x2B)], "song3": [(0x3A, 0x08), (0x3A, 0x28)],
    "rooster": [(0x20, 0x0B), (0x22, 0x0B)],
    "redtunic": [(0x34, 0x0A), (0x34, 0x2A)], "bluetunic": [(0x34, 0x0B), (0x34, 0x2B)],
}
ICONS.update({"instrument%d" % (n + 1): [(n * 4, 0x0E), (n * 4 + 2, 0x0E)] for n in range(8)})
ICONS.update({"trade%d" % (n + 1): [(0xA0 + n * 4, 0x0C + (n >= 10)), (0xA2 + n * 4, 0x0C + (n >= 10))] for n in range(14)})
ICONS["trade1"] = [(0xA0, 0x0E), (0xA2, 0x0E)]
OBJECT_PALETTES = ((0x21, 0x1518, 6), (0x21, 0x15A0, 2))  # palettes 0-5, then the usual 6 and 7 (they change by room)


def _palettes(rom):
    colors = []
    for bank, address, count in OBJECT_PALETTES:
        data = rom.banks[bank][address:address + count * 8]
        for n in range(count * 4):
            value = data[n * 2] | data[n * 2 + 1] << 8
            colors.append(tuple((value >> shift & 31) * 255 // 31 for shift in (0, 5, 10)))
    return [colors[n:n + 4] for n in range(0, 32, 4)]


# The bosses' rooms, whose sprite palettes 6 and 7 colour them: (room, map, side view), by dungeon 1 to 8
BOSS_ROOMS = ((0x106, 0, False), (0x12B, 1, False), (0x15A, 2, False), (0x1FF, 3, True), (0x185, 4, False),
              (0x1BC, 5, False), (0x2E8, 6, True), (0x234, 7, False))


def _roomPalettes(rom, room, map_id, side_view, palettes):
    """The sprite palettes in a dungeon room: palettes 6 and 7 follow its 4 background palettes (21:41B4)"""
    from roomInfo import RoomInfo
    address = RoomInfo(rom, room, map_id, side_view).palette_addr - 0x4000 + 0x40
    colors = []
    for n in range(8):
        value = rom.banks[0x21][address + n * 2] | rom.banks[0x21][address + n * 2 + 1] << 8
        colors.append(tuple((value >> shift & 31) * 255 // 31 for shift in (0, 5, 10)))
    return palettes[:6] + [colors[:4], colors[4:]]


def _tile(rom, tile, vram_bank):
    """A tile's 16 bytes as the game loads them (00:2BCF LoadBaseTiles; patches/bank3f.py for VRAM bank 1)"""
    if vram_bank:
        bank, address = 0x3F, (0x2800 + tile * 16 if tile < 0x80 else 0x3000 + (tile - 0x80) * 16)
    elif tile < 0x40:
        bank, address = 0x2C, tile * 16
    else:
        bank, address = 0x2C, 0x0800 + (tile - 0x80) * 16
    return rom.banks[bank][address:address + 16]


def icon(rom, sprites, palettes=None):
    """RGBA bytes of a 16x16 icon from 8x16 sprites (a single sprite sits in the middle)"""
    palettes = palettes or _palettes(rom)
    pixels = bytearray(16 * 16 * 4)
    left = 4 if len(sprites) == 1 else 0
    for index, (tile, attributes) in enumerate(sprites):
        data = _tile(rom, tile & 0xFE, attributes & 0x08) + _tile(rom, tile | 0x01, attributes & 0x08)
        palette = palettes[attributes & 0x07]
        for y in range(16):
            row = 15 - y if attributes & 0x40 else y
            low, high = data[row * 2], data[row * 2 + 1]
            for x in range(8):
                bit = x if attributes & 0x20 else 7 - x
                color = (low >> bit & 1) | (high >> bit & 1) << 1
                if color:
                    at = (y * 16 + left + index * 8 + x) * 4
                    pixels[at:at + 4] = bytes(palette[color]) + b"\xFF"
    return bytes(pixels)


# The instruments in the colours of the game's artwork (the game itself cycles them through a rainbow): (outline and
# light parts, main fill), Full Moon Cello to Thunder Drum
INSTRUMENT_COLORS = (
    ((136, 72, 200), (248, 208, 48)),   # Full Moon Cello: yellow, purple neck
    ((248, 200, 56), (232, 56, 40)),    # Conch Horn: red and yellow
    ((232, 120, 32), (240, 192, 48)),   # Sea Lily's Bell: gold
    ((216, 48, 32), (248, 208, 48)),    # Surf Harp: yellow, red knobs
    ((240, 128, 48), (136, 144, 216)),  # Wind Marimba: blue bars, orange
    ((248, 200, 48), (224, 64, 48)),    # Coral Triangle: yellow, red coral
    ((240, 144, 48), (112, 72, 192)),   # Organ of Evening Calm: orange, purple top
    ((248, 200, 48), (120, 64, 200)),   # Thunder Drum: purple, yellow
)
CREAM = (248, 248, 168)


def instrumentIcon(rom, n):
    """An instrument as the subscreen shows it, its sprite with the inside cream, in its artwork's colours"""
    palette = [CREAM, INSTRUMENT_COLORS[n][0], INSTRUMENT_COLORS[n][1], (0, 0, 0)]
    pixels = icon(rom, ICONS["instrument%d" % (n + 1)], [palette] * 8)
    # colour 0 inside the instrument is cream: the transparent pixels that the outside does not reach
    outside = set()
    todo = [(x, y) for x in range(16) for y in (0, 15)] + [(x, y) for y in range(16) for x in (0, 15)]
    while todo:
        x, y = todo.pop()
        if (x, y) in outside or not (0 <= x < 16 and 0 <= y < 16) or pixels[(y * 16 + x) * 4 + 3]:
            continue
        outside.add((x, y))
        todo += [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)]
    pixels = bytearray(pixels)
    for at in range(256):
        if not pixels[at * 4 + 3] and (at % 16, at // 16) not in outside:
            pixels[at * 4:at * 4 + 4] = bytes(CREAM) + b"\xFF"
    return bytes(pixels)


def icons(rom):
    palettes = _palettes(rom)
    result = {name: base64.b64encode(icon(rom, sprites, palettes)).decode() for name, sprites in ICONS.items()}
    for n in range(8):
        result["instrument%d" % (n + 1)] = base64.b64encode(instrumentIcon(rom, n)).decode()
    return result


# Boss pictures for the boss souls: each boss drawn as the game does (its sprite list for RenderActiveEntitySpritesRect,
# ladx-disassembly src/code/entities), from its own sprite sheets (entityData.SPRITE_DATA): (entity, bank, address,
# sprite count), dungeons 1 to 8.
BOSS_SPRITES = (
    (0x59, 0x04, 0x57F2, 8),   # Moldorm
    (0x5C, 0x04, 0x4655, 10),  # Genie
    (0x5B, 0x04, 0x4BDD, 16),  # Slime Eye
    (0x65, 0x05, 0x579C, 19),  # Angler Fish
    (0x5D, 0x05, 0x7782, 8),   # Slime Eel
    (0x5A, 0x04, 0x538F, 8),   # Facade
    (0x63, 0x05, 0x6062, 12),  # Evil Eagle
    (0x62, 0x05, 0x6665, 8),   # Hot Head
)


def _sheet(rom, sheet):
    """An entity sprite sheet's 16 tiles (00:2ED4: NpcTilesBankTable at 00:2E6F, the GBC banks are $20 higher)"""
    bank = rom.banks[0][0x2E6F + (sheet >> 6 & 3)]
    if bank:
        bank += 0x20
    return rom.banks[bank][(sheet & 0x3F) * 0x100:(sheet & 0x3F) * 0x100 + 0x100]


def entityPicture(rom, entity, bank, address, count, palettes, palette=None):
    """An entity drawn as the game does (its sprite list for RenderActiveEntitySpritesRect) from its own sprite sheets
    (entityData.SPRITE_DATA), cropped: {"w", "h", "rgba"}. palette: one palette for all its sprites."""
    import entityData
    data = entityData.SPRITE_DATA[entity]
    slots = {data[n]: _sheet(rom, data[n + 1]) for n in range(0, len(data), 2)}
    sprites = []
    for n in range(count):
        y, x, tile, attributes = rom.banks[bank][address - 0x4000 + n * 4:address - 0x4000 + n * 4 + 4]
        slot = (tile - 0x40) // 16
        if tile == 0xFF or not 0x40 <= tile < 0x80 or slot not in slots:
            continue
        offset = ((tile & 0xFE) - 0x40) % 16 * 16
        sprites.append((y - 256 if y >= 0x80 else y, x - 256 if x >= 0x80 else x, slots[slot][offset:offset + 32], attributes))
    left, top = min(s[1] for s in sprites), min(s[0] for s in sprites)
    width, height = max(s[1] for s in sprites) + 8 - left, max(s[0] for s in sprites) + 16 - top
    pixels = bytearray(width * height * 4)
    for y, x, tiles, attributes in sprites:
        colors = palette or palettes[attributes & 7]
        for row in range(16):
            low, high = tiles[(15 - row if attributes & 0x40 else row) * 2:][:2]
            for column in range(8):
                bit = column if attributes & 0x20 else 7 - column
                color = (low >> bit & 1) | (high >> bit & 1) << 1
                if color:
                    at = ((y - top + row) * width + x - left + column) * 4
                    pixels[at:at + 4] = bytes(colors[color]) + b"\xFF"
    # cropped to the drawn pixels
    drawn = [(n % width, n // width) for n in range(width * height) if pixels[n * 4 + 3]]
    x0, y0 = min(p[0] for p in drawn), min(p[1] for p in drawn)
    x1, y1 = max(p[0] for p in drawn) + 1, max(p[1] for p in drawn) + 1
    cropped = b"".join(bytes(pixels[(y * width + x0) * 4:(y * width + x1) * 4]) for y in range(y0, y1))
    return {"w": x1 - x0, "h": y1 - y0, "rgba": base64.b64encode(cropped).decode()}


def bosses(rom):
    palettes = _palettes(rom)
    result = []
    for (entity, bank, address, count), room in zip(BOSS_SPRITES, BOSS_ROOMS):
        room_palettes = _roomPalettes(rom, *room, palettes)
        # (Facade: its face is the floor, only the eyes and mouth are sprites, drawn brighter)
        result.append(entityPicture(rom, entity, bank, address, count, room_palettes,
                                    room_palettes[4] if entity == 0x5A else None))
    return result


def overworldMap(rom):
    """The overworld as a PNG (base64), each room 80x64 (half size), drawn by mapexport.py"""
    import PIL.Image
    import mapexport
    export = mapexport.MapExport(rom, entities=False, dungeons=False, underworld=False)
    image = PIL.Image.new("RGB", (16 * 160, 16 * 128))
    for room in range(0x100):
        image.paste(export.buildRoom(room), (room % 16 * 160, room // 16 * 128))
    image = image.resize((16 * 80, 16 * 64), PIL.Image.BOX)
    data = io.BytesIO()
    image.save(data, "PNG")
    return base64.b64encode(data.getvalue()).decode()


def _bingoText(data):
    """A dialog text as a line (patches/utils formatText: lines of 16 characters)"""
    text = bytes(data).replace(b"^", b"'").decode("ascii", "replace")
    return " ".join(" ".join(text[n:n + 16].split()) for n in range(0, len(text), 16)).strip()


DUNGEON_NUMBERS = {"Tail Cave": "D1", "Bottle Grotto": "D2", "Key Cavern": "D3", "Angler's Tunnel": "D4",
                   "Catfish's Maw": "D5", "Face Shrine": "D6", "Eagle's Tower": "D7", "Turtle Rock": "D8",
                   "Color Dungeon": "D0"}
# A square's item icon (regular expression on its text, icon or two joined by +, badge), else its item goal
# (patches/bingo.py InventoryGoal: tiles of ITEM_TILES)
BINGO_ICONS = (
    (r"L2 Power Bracelet", "bracelet", "L2"), (r"L2 Shield", "shield", "L2"), (r"L2 Sword", "sword", "L2"),
    (r"Tail key", "tailkey", ""), (r"Angler key", "anglerkey", ""), (r"Face key", "facekey", ""),
    (r"Bird key", "birdkey", ""), (r"Slime key", "slimekey", ""),
    (r"Ballad of the Wind Fish", "song1", ""), (r"Manbo's Mambo", "song2", ""), (r"Frog's Song", "song3", ""),
    (r"Map and Compass in (.+)", "map+compass", lambda m: DUNGEON_NUMBERS.get(m[1], "")),
    (r"(\d+) Secret Seashells", "seashell", r"\1"), (r"(\d+) (?:of the )?Golden Leaves", "leaf", r"\1"),
    (r"Bombs? upgrade", "bomb", "+"), (r"Arrow upgrade", "bow", "+"), (r"Magic Powder upgrade", "powder", "+"),
    (r"at least (\d+) Heart Containers", "heartcontainer", r"\1"),
    (r"Have (\d+) or more rupees", "rupee", r"\1+"), (r"Have (\d+) or less rupees", "rupee", "\u2264" + r"\1"),
    (r"Collect (\d+) Maps", "map", r"\1"), (r"Collect (\d+) Compasses", "compass", r"\1"),
    (r"Collect (\d+) Stone Beaks", "beak", r"\1"), (r"Learn (\d+) songs", "ocarina", r"\1"),
    (r"Find (\d+) instruments", "instrument1", r"\1"), (r"Use (\d+) keys on the overworld", "smallkey", r"\1"),
    (r"Red Tunic", "redtunic", ""), (r"Blue Tunic", "bluetunic", ""),
    (r"Got photo (\d+):", None, r"\1"),
    (r"Yoshi Doll", "trade1", ""), (r"banana to Kiki", "trade4", ""), (r"Toadstool with the witch", "toadstool", ""),
    # LoZR's goals (patches/bingo.py LOZR_GOALS)
    (r"L([34]) Sword", "sword", r"L\1"), (r"Silver Arrows", "silverarrows", ""), (r"large wallet", "wallet2", ""),
    (r"tycoon wallet", "wallet3", ""), (r"(\d+) Triforce Pieces", "triforce", r"\1"),
    (r"(\d+) Boss Souls", "bosssoul", r"\1"), (r"Buy (\d+) shop items", None, r"\1"),
    (r"robbed by a rupoor", "rupoor", ""), (r"Have (\d+) or less Heart", "heartcontainer", "\u2264" + r"\1"),
    (r"Collect (\d+) items from", None, r"\1"), (r"(\d+) kinds of traps", None, r"\1"),
    (r"Set off (\d+) traps", None, r"\1"), (r"Break (\d+) walls", None, r"\1"), (r"from (\d+) glowing", None, r"\1"),
    (r"Visit (?:all )?(\d+) dungeons", None, r"\1"), (r"every item in (.+)", None, lambda m: DUNGEON_NUMBERS.get(m[1], "")),
    (r"Explore (\d+)", None, r"\1"), (r"Defeat (\d+) enemies", None, r"\1"), (r"exactly (\d+) rupees", "rupee", r"\1"),
    (r"Papahl", "trade7", ""),
)
# LoZR's own icons (patches/bingo.py ART), by the square's text
BINGO_ART = ((r"damage trap", "damage"), (r"frozen by a trap", "freeze"), (r"controls flipped", "invert"),
             (r"ambush trap", "ambush"), (r"items locked", "lock"), (r"kinds of traps", "traps"),
             (r"wall with the", "wall"), (r"Collect \d+ items from", "pot"), (r"Set off \d+ traps", "traps"),
             (r"walls with the", "wall"), (r"glowing enemies", "glow"), (r"Visit .*dungeons", "dungeon"),
             (r"every item in", "chest"), (r"Explore \d+", "explore"), (r"Defeat \d+ enemies", "skull"),
             (r"signpost maze", "sign"))


def artIcon(name):
    """An ART icon in its colors (RGBA bytes of 16x16)"""
    import patches.bingo
    colors, rows = patches.bingo.ART[name]
    pixels = bytearray(16 * 16 * 4)
    for y, row in enumerate(rows):
        for x, c in enumerate(row):
            if c != ".":
                pixels[(y * 16 + x) * 4:(y * 16 + x) * 4 + 4] = bytes(colors[int(c) - 1]) + b"\xFF"
    return bytes(pixels)
BINGO_ITEM_ICONS = {"BOOMERANG": "boomerang", "HOOKSHOT": "hookshot", "MAGIC_ROD": "rod", "PEGASUS_BOOTS": "boots",
                    "FEATHER": "feather", "POWER_BRACELET": "bracelet", "FLIPPERS": "flippers", "OCARINA": "ocarina",
                    "MEDICINE": "medicine", "BOW": "bow", "SHOVEL": "shovel", "TOADSTOOL": "toadstool",
                    "SWORD": "sword", "SHIELD": "shield", "BOMB": "bomb", "MAGIC_POWDER": "powder"}


def _bingoIcon(text, goal):
    """A square's item icon and badge for the tracker, or None (its own icon then)"""
    for pattern, icon, badge in BINGO_ICONS:
        match = re.search(pattern, text)
        if match:
            return icon, badge(match) if callable(badge) else match.expand(badge)
    for n, name in enumerate(INSTRUMENT_NAMES):
        if text.endswith(name):
            return "instrument%d" % (n + 1), ""
    if goal is not None:
        import patches.bingo
        for item, tiles in patches.bingo.ITEM_TILES.items():
            if goal.tile_info is tiles and item in BINGO_ITEM_ICONS:
                return BINGO_ITEM_ICONS[item], ""
    return None, ""


INSTRUMENT_NAMES = ("Full Moon Cello", "Conch Horn", "Sea Lily's Bell", "Surf Harp", "Wind Marimba", "Coral Triangle",
                    "Organ of Evening Calm", "Thunder Drum")


# Squares whose board icon is a corner of a big enemy: the whole enemy instead (text, entity, bank, address, sprites)
BINGO_PICTURES = (
    (r"giant ghini", 0x11, 0x04, 0x5D26, 8),  # GiantGhiniSpriteRectVariants
)
# Squares whose board icon is a poor fit: a sprite of the game instead (text, sprites as in icon()), cropped to it
BINGO_SPRITES = (
    (r"dungeon warps", ((0x1E, 0x02), (0x1E, 0x62))),  # the warp (19:4393 Unknown062SpriteVariants)
)


def croppedIcon(rgba):
    """A 16x16 icon cropped to its pixels, as a picture ({w, h, rgba})"""
    seen = [n for n in range(256) if rgba[n * 4 + 3]]
    left, right = min(n % 16 for n in seen), max(n % 16 for n in seen) + 1
    top, bottom = seen[0] // 16, seen[-1] // 16 + 1
    rows = b"".join(rgba[(y * 16 + left) * 4:(y * 16 + right) * 4] for y in range(top, bottom))
    return {"w": right - left, "h": bottom - top, "rgba": base64.b64encode(rows).decode()}


CAMERA_TILE = 0x0D0F  # patches/bingo.py: a photo square has this tile in a corner of its picture


def _photoTiles(rom, goal, raw=False):
    """A photo square's picture whole, with the corner under the camera tile put back, or None (raw: in the tiles' own
    colours)"""
    if goal is None or not hasattr(goal.tile_info, "index1"):  # (LoZR's own icons: patches/bingo.py ArtTiles)
        return None
    info = goal.tile_info
    indices = [info.index1, info.index2, info.index3, info.index4]
    if CAMERA_TILE not in indices:
        return None
    if indices[1] == CAMERA_TILE:  # bottom left: as the right column's bottom (mirrored, or one row down)
        indices[1] = indices[3] if info.flipH else indices[0] + indices[3] - indices[2]
    elif indices[3] == CAMERA_TILE:  # bottom right: one row down from the top right
        indices[3] = indices[2] + indices[1] - indices[0]
    else:
        return None
    import patches.bingo
    return patches.bingo.TileInfo(*indices, shift4=info.shift4, colormap=None if raw else info.colormap,
                                  flipH=info.flipH).get(rom)


# The board's grey squares in colour: (text, palette of the left half, of the right half if not the same). A palette is
# a sprite palette 0-7, (room, map, palette) for sprite palette 6 or 7 in a room, or ("bg", room, map, palette) for a
# background palette (its colour 0 is not see-through). From the sprites' palettes in the game where it has them.
OVERWORLD = None
BINGO_COLORS = (
    (r"buzz blob", 0), (r"Turtle Rock Entrance Boss", (0x10, OVERWORLD, 7)), (r"Master Stalfos", 0), (r"Dethl", 4),
    (r"Beach Monkey", 2), (r"shop item", 3), (r"Fountain Fairies", 2),
    (r"photo 1:", 0), (r"photo 2:", 1), (r"photo [34]:|photo 12:", ("bg", 0xAC, OVERWORLD, 0)), (r"photo 5:", 2),
    (r"photo 6:", 3), (r"photo 7:", 3), (r"photo 8:", 0), (r"photo 9:", 2), (r"photo 10:", 3), (r"photo 11:", 3),
    (r"Warp Holes", 5), (r"Raft", 1), (r"Ball and Chain", 2), (r"Pillars", (0x214, 6, 7)), (r"Fish the pond|fisherman's fish", 0),
    (r"Anti-Kirby", 1), (r"Rolling Bones", (0x111, 0, 6)), (r"Stone Hinox", (0x30C, 0xFF, 7)), (r"Hinox", 1),
    (r"Dodongo", 0), (r"Cue Ball", 0), (r"Smasher", 1), (r"Marin on the Mountain", 1), (r"Raccoon", 1),
    (r"Beat the Color Dungeon", 2, 4), (r"statue puzzles", 2), (r"rupee room", 6),
    (r"Chest Game", ("bg", 0xAC, OVERWORLD, 3)), (r"item in the fishing pond", 0, 4), (r"Trendy Game", (0x2A0, 15, 6)),
    (r"Kanalet Castle gate", ("bg", 0xAC, OVERWORLD, 1)), (r"mural", (0x1FA, 29, 7)), (r"walrus", 1),
    (r"Mad Batters", 3), (r"Vacuum Mouth", 4), (r"Collect \d+ photos", 1), (r"dungeon warps", 2),
    (r"Armos", ("bg", 0xAC, OVERWORLD, 1)), (r"Pokey", 0), (r"Piranha", 2), (r"Wizrobe", 0),
    (r"\(hearts\)", 2), (r"\(diamonds\)", 1), (r"\(spades\)", 0), (r"\(clubs\)", 3),
    (r"Moblin cave", 3),
)


def _bingoPalette(rom, spec, palettes):
    """A palette of BINGO_COLORS as 4 colours, and whether its colour 0 shows"""
    if isinstance(spec, int):
        return palettes[spec], False
    from roomInfo import RoomInfo
    if spec[0] == "bg":
        _, room, map_id, n = spec
        address = RoomInfo(rom, room, map_id, False).palette_addr - 0x4000 + n * 8
        solid = True
    else:
        room, map_id, n = spec
        address = RoomInfo(rom, room, map_id, False).palette_addr - 0x4000 + 0x40 + (n - 6) * 8
        solid = False
    colors = []
    for c in range(4):
        value = rom.banks[0x21][address + c * 2] | rom.banks[0x21][address + c * 2 + 1] << 8
        colors.append(tuple((value >> shift & 31) * 255 // 31 for shift in (0, 5, 10)))
    return colors, solid


def bingoColor(rom, text, goal, palettes):
    """A grey square's icon in colour (RGBA bytes of 16x16), or None"""
    if goal is None or not hasattr(goal.tile_info, "index1"):
        return None
    for pattern, *specs in BINGO_COLORS:
        if re.search(pattern, text, re.IGNORECASE):
            break
    else:
        return None
    import patches.bingo
    info = goal.tile_info
    tiles = _photoTiles(rom, goal, raw=True) or patches.bingo.TileInfo(
        info.index1, info.index2, info.index3, info.index4, shift4=info.shift4, flipH=info.flipH).get(rom)
    halves = [_bingoPalette(rom, spec, palettes) for spec in specs]
    pixels = bytearray(16 * 16 * 4)
    for quarter, (left, top) in enumerate(((0, 0), (0, 8), (8, 0), (8, 8))):
        colors, solid = halves[min(quarter // 2, len(halves) - 1)]
        for y in range(8):
            low, high = tiles[quarter * 16 + y * 2], tiles[quarter * 16 + y * 2 + 1]
            for x in range(8):
                color = (low >> (7 - x) & 1) | (high >> (7 - x) & 1) << 1
                if color or solid:
                    at = ((top + y) * 16 + left + x) * 4
                    pixels[at:at + 4] = bytes(colors[color]) + b"\xFF"
    return bytes(pixels)


def bingo(rom):
    """The bingo board, or None: each square's text and icon, and bank $0D with the game's own check of each square
    (patches/bingo.py setBingoGoal: messageTable, then the texts, then goalCheck: rst 0 and 25 pointers to the checks),
    so the tracker runs the same checks on the game's memory."""
    bank = rom.banks[0x0D]
    checks = None
    for at in range(0x2F00):
        if bank[at] != 0xC7:  # rst 0
            continue
        pointers = [bank[at + 1 + n * 2] | bank[at + 2 + n * 2] << 8 for n in range(25)]
        if pointers[0] == 0x4000 + at + 51 and pointers == sorted(pointers) and pointers[-1] < 0x7000:
            checks = pointers
            break
    if checks is None:
        return None
    texts = None
    for at in range(checks[0] - 0x4000):
        pointers = [bank[at + n * 2] | bank[at + 1 + n * 2] << 8 for n in range(25)]
        if pointers[0] == 0x4000 + at + 50 and pointers == sorted(pointers) and pointers[-1] < checks[0]:
            texts = [_bingoText(bank[p - 0x4000:bank.index(0xFF, p - 0x4000)]) for p in pointers]
            break
    if texts is None:
        return None
    # The squares' icons: 4 tiles each in bank $30 at $3000, after 8 wall tiles (top left, bottom left, top right,
    # bottom right), in the board's grey palette
    grey = ((255, 255, 255), (173, 173, 173), (82, 82, 82), (0, 0, 0))
    import patches.bingo
    import utils
    goals = {_bingoText(utils.formatText(goal.description)[:-1]): goal for goal in patches.bingo.BINGO_GOALS}
    palettes = _palettes(rom)
    squares = []
    for n in range(25):
        tiles = rom.banks[0x30][0x3000 + (8 + n * 4) * 16:0x3000 + (12 + n * 4) * 16]
        whole = _photoTiles(rom, goals.get(texts[n]))
        if whole:
            tiles = whole
        pixels = bytearray(16 * 16 * 4)
        for quarter, (left, top) in enumerate(((0, 0), (0, 8), (8, 0), (8, 8))):
            for y in range(8):
                low, high = tiles[quarter * 16 + y * 2], tiles[quarter * 16 + y * 2 + 1]
                for x in range(8):
                    color = (low >> (7 - x) & 1) | (high >> (7 - x) & 1) << 1
                    at = ((top + y) * 16 + left + x) * 4
                    pixels[at:at + 4] = bytes(grey[color]) + b"\xFF"
        item, badge = _bingoIcon(texts[n], goals.get(texts[n]))
        square = {"text": texts[n], "item": item, "badge": badge, "check": checks[n],
                  "icon": base64.b64encode(bytes(pixels)).decode()}
        art = next((name for pattern, name in BINGO_ART if re.search(pattern, texts[n])), None)
        color = None if item else artIcon(art) if art else bingoColor(rom, texts[n], goals.get(texts[n]), palettes)
        if color:
            square["color"] = base64.b64encode(color).decode()
        for pattern, sprites in BINGO_SPRITES:
            if re.search(pattern, texts[n], re.IGNORECASE):
                square["picture"] = croppedIcon(icon(rom, sprites, palettes))
        for pattern, *sprites in BINGO_PICTURES:
            if re.search(pattern, texts[n], re.IGNORECASE):
                square["picture"] = entityPicture(rom, *sprites, palettes)
        squares.append(square)
    return {"squares": squares, "code": base64.b64encode(bytes(bank)).decode()}


def checkFlag(item_info):
    """(address, mask, alternate address or 0) that is set once the check is done, or None"""
    if isinstance(item_info, Pot):
        return POT_BITS + item_info.index // 8, 1 << (item_info.index % 8), 0
    return patches.mapbar.checkFlag(item_info.nameId)


def neededCount(rom):
    """How many instruments (or triforce pieces) open the egg, from the egg's text"""
    match = re.search(rb"You need (\d+)", bytes(rom.texts[0x1A3]))
    return int(match.group(1)) if match else None


def _requirement(req):
    """A logic requirement as JSON: an item name, 1 (none), 0 (never), ["&" or "|", ...], ["#", item, count],
    ["+", [items], count], ["f", item, count found] or ["$", rupees]"""
    from logic import requirements as r
    if req is None or req is True:
        return 1
    if req is False:
        return 0
    if isinstance(req, str):
        return req
    if isinstance(req, r.AND):
        return ["&"] + [_requirement(x) for x in req._AND__items + req._AND__children]
    if isinstance(req, r.OR):
        return ["|"] + [_requirement(x) for x in req._OR__items + req._OR__children]
    if isinstance(req, r.COUNT):
        return ["#", req._COUNT__item, req._COUNT__amount]
    if isinstance(req, r.COUNTS):
        return ["+", list(req._COUNTS__items), req._COUNTS__amount]
    if isinstance(req, r.FOUND):
        return ["f", req._FOUND__item, req._FOUND__amount]
    if isinstance(req, r.BUY):
        return ["$", req.amount]
    raise ValueError("unknown requirement %r" % (req,))


def logicGraph(seed_logic):
    """The seed's logic for Go Mode (www/js/tracker.js reachable): its locations, each with the events found there
    (KeyLocation) and its connections [target, requirement]; where you start, and the Wind Fish. No item placements."""
    index = {location: n for n, location in enumerate(seed_logic.location_list)}
    locations = []
    for location in seed_logic.location_list:
        events = [ii.OPTIONS[0] for ii in location.items if isinstance(ii, KeyLocation)]
        connections = [[index[target], _requirement(req)] for target, req in location.connections if target in index]
        locations.append({"e": events, "c": connections} if events else {"c": connections})
    return {"locations": locations, "start": index[seed_logic.start], "windfish": index[seed_logic.windfish]}


# Names of the entrances (entranceInfo.py), for the doors on the map and the notes ("X leads to Y")
ENTRANCE_NAMES = {
    "d1": "D1 (Tail Cave)", "d2": "D2 (Bottle Grotto)", "d3": "D3 (Key Cavern)", "d4": "D4 (Angler's Tunnel)",
    "d5": "D5 (Catfish's Maw)", "d6": "D6 (Face Shrine)", "d7": "D7 (Eagle's Tower)", "d8": "D8 (Turtle Rock)",
    "d0": "Color Dungeon", "phone_d8": "Turtle Rock phone booth", "fire_cave_exit": "Fire cave exit",
    "fire_cave_entrance": "Fire cave entrance", "madbatter_taltal": "Tal Tal Mad Batter",
    "left_taltal_entrance": "Tal Tal west cave", "obstacle_cave_entrance": "Obstacle cave entrance",
    "left_to_right_taltalentrance": "Tal Tal crossing cave", "obstacle_cave_outside_chest": "Obstacle cave chest exit",
    "obstacle_cave_exit": "Obstacle cave exit", "papahl_entrance": "Papahl's cave entrance",
    "papahl_exit": "Papahl's cave exit", "rooster_house": "Rooster house", "bird_cave": "Bird key cave",
    "multichest_left": "Five chest cave, left", "multichest_right": "Five chest cave, right",
    "multichest_top": "Five chest cave, top", "right_fairy": "Tal Tal fairy fountain", "writes_cave_left": "Mr. Write's cave, left",
    "writes_cave_right": "Mr. Write's cave, right", "writes_house": "Mr. Write's house",
    "writes_phone": "Mr. Write's phone booth", "moblin_cave": "Moblin cave", "photo_house": "Photo shop",
    "mambo": "Manbo's cave", "heartpiece_swim_cave": "Swim cave", "raft_return_exit": "Raft return exit",
    "raft_house": "Raft shop", "raft_return_enter": "Raft return entrance", "hookshot_cave": "Hookshot cave",
    "toadstool_exit": "Toadstool cave exit", "forest_madbatter": "Forest Mad Batter",
    "toadstool_entrance": "Toadstool cave entrance", "crazy_tracy": "Crazy Tracy's house", "witch": "Witch's hut",
    "graveyard_cave_left": "Graveyard cave, left", "graveyard_cave_right": "Graveyard cave, right",
    "castle_jump_cave": "Kanalet jump cave", "castle_main_entrance": "Kanalet Castle",
    "castle_upper_left": "Kanalet Castle, upper left", "castle_upper_right": "Kanalet Castle, upper right",
    "castle_secret_exit": "Castle secret exit", "castle_secret_entrance": "Castle secret entrance",
    "castle_phone": "Castle phone booth", "papahl_house_left": "Papahl's house, left",
    "papahl_house_right": "Papahl's house, right", "dream_hut": "Dream Shrine", "rooster_grave": "Rooster's grave",
    "shop": "Town Tool Shop", "madambowwow": "Madam MeowMeow's house", "kennel": "Kennel",
    "start_house": "Marin and Tarin's house", "library": "Library", "ulrira": "Ulrira's house",
    "mabe_phone": "Mabe phone booth", "trendy_shop": "Trendy Game", "prairie_left_phone": "Ukuku west phone booth",
    "prairie_left_cave1": "Ukuku west cave 1", "prairie_left_cave2": "Ukuku west cave 2",
    "prairie_left_fairy": "Ukuku fairy fountain", "mamu": "Mamu's cave", "prairie_right_phone": "Ukuku east phone booth",
    "seashell_mansion": "Seashell Mansion", "prairie_right_cave_top": "Ukuku east cave, top",
    "prairie_right_cave_bottom": "Ukuku east cave, bottom", "prairie_right_cave_high": "Ukuku east cave, high",
    "prairie_to_animal_connector": "Ukuku cave to Animal Village",
    "animal_to_prairie_connector": "Animal Village cave to Ukuku", "d6_connector_exit": "Face Shrine cave exit",
    "d6_connector_entrance": "Face Shrine cave entrance", "armos_fairy": "Armos fairy fountain",
    "armos_maze_cave": "Armos maze cave", "armos_temple": "Southern Face Shrine", "boomerang_cave": "Boomerang cave",
    "banana_seller": "Sale's house", "ghost_house": "Ghost's house", "richard_house": "Richard's villa",
    "richard_maze": "Richard's maze cave", "prairie_low_phone": "Ukuku south phone booth",
    "prairie_madbatter_connector_entrance": "Mad Batter cave entrance",
    "prairie_madbatter_connector_exit": "Mad Batter cave exit", "prairie_madbatter": "Ukuku Mad Batter",
    "animal_phone": "Animal Village phone booth", "animal_cave": "Animal Village bomb cave", "desert_cave": "Desert cave",
}
ENTRANCE_NAMES.update({"right_taltal_connector%d" % n: "Tal Tal east cave %d" % n for n in range(1, 7)})
ENTRANCE_NAMES.update({"animal_house%d" % n: "Animal Village house %d" % n for n in range(1, 6)})


def entranceName(name):
    return ENTRANCE_NAMES.get(name, name.replace("_", " ").capitalize())


def _warpKey(warp):
    """Where a warp goes, as the warp log tells it (www/js/tracker.js warpKey): o:room outdoors, i:map:room indoors"""
    if warp.warp_type == 0:
        return "o:%02x" % (warp.room & 0xFF)
    return "i:%02x:%02x" % (warp.map_nr, warp.room & 0xFF)


# Where each door is in its map room: the spot the game puts you at when you come out of it (from an unshuffled
# seed; for the lines on the tracker's map)
DOOR_SPOTS = {
    "d8": (88, 16), "phone_d8": (104, 50), "fire_cave_exit": (72, 80), "fire_cave_entrance": (88, 16),
    "madbatter_taltal": (120, 112), "left_taltal_entrance": (136, 64), "obstacle_cave_entrance": (56, 50),
    "left_to_right_taltalentrance": (56, 80), "obstacle_cave_outside_chest": (104, 18),
    "obstacle_cave_exit": (136, 18), "papahl_entrance": (136, 64), "papahl_exit": (24, 112),
    "rooster_house": (72, 34), "bird_cave": (120, 112), "multichest_left": (24, 48), "multichest_right": (120, 80),
    "multichest_top": (24, 112), "right_taltal_connector1": (56, 16), "right_taltal_connector2": (40, 16),
    "right_taltal_connector3": (120, 16), "right_taltal_connector4": (88, 64), "right_taltal_connector5": (120, 16),
    "right_taltal_connector6": (72, 80), "right_fairy": (56, 80), "d7": (88, 48), "writes_cave_left": (136, 50),
    "writes_cave_right": (24, 50), "writes_house": (120, 50), "writes_phone": (104, 82), "d2": (56, 34),
    "moblin_cave": (104, 80), "photo_house": (72, 66), "mambo": (104, 48), "d4": (72, 34),
    "heartpiece_swim_cave": (88, 32), "raft_return_exit": (24, 112), "raft_house": (40, 34),
    "raft_return_enter": (8, 32), "hookshot_cave": (56, 66), "toadstool_exit": (136, 50),
    "forest_madbatter": (104, 48), "toadstool_entrance": (120, 66), "crazy_tracy": (136, 66), "witch": (72, 50),
    "graveyard_cave_left": (56, 64), "graveyard_cave_right": (104, 80), "d0": (120, 46),
    "castle_jump_cave": (40, 112), "castle_main_entrance": (88, 64), "castle_upper_left": (24, 48),
    "castle_upper_right": (88, 64), "castle_secret_exit": (104, 80), "castle_secret_entrance": (136, 48),
    "castle_phone": (72, 34), "papahl_house_left": (88, 82), "papahl_house_right": (120, 82), "dream_hut": (40, 66),
    "rooster_grave": (88, 82), "shop": (72, 98), "madambowwow": (56, 66), "kennel": (88, 66),
    "start_house": (88, 82), "library": (56, 50), "ulrira": (72, 98), "mabe_phone": (88, 82),
    "trendy_shop": (88, 82), "prairie_left_phone": (56, 66), "prairie_left_cave1": (152, 98),
    "prairie_left_cave2": (24, 64), "prairie_left_fairy": (40, 16), "mamu": (136, 48), "d3": (104, 32),
    "prairie_right_phone": (88, 82), "seashell_mansion": (88, 64), "prairie_right_cave_top": (120, 96),
    "prairie_right_cave_bottom": (40, 80), "prairie_right_cave_high": (88, 48),
    "prairie_to_animal_connector": (136, 64), "animal_to_prairie_connector": (120, 80), "d6": (56, 64),
    "d6_connector_exit": (88, 16), "d6_connector_entrance": (56, 48), "armos_fairy": (56, 32),
    "armos_maze_cave": (72, 112), "armos_temple": (88, 64), "d1": (104, 34), "boomerang_cave": (24, 32),
    "banana_seller": (72, 48), "ghost_house": (88, 66), "richard_house": (72, 80), "richard_maze": (56, 80),
    "prairie_low_phone": (56, 98), "prairie_madbatter_connector_entrance": (120, 80),
    "prairie_madbatter_connector_exit": (104, 32), "prairie_madbatter": (72, 64), "d5": (88, 64),
    "animal_phone": (120, 82), "animal_house1": (40, 80), "animal_house2": (120, 80), "animal_house3": (40, 80),
    "animal_house4": (88, 80), "animal_house5": (88, 66), "animal_cave": (136, 32), "desert_cave": (88, 16),
}


def entrances(seed_logic, settings, world_setup, rom=None):
    """With shuffled entrances: the doors whose way in is unknown until found ({id, name, cell: the overworld room,
    to: the entrance it leads to, room: that entrance's own inside room (its visited flag finds it), or None when it
    cannot tell}), the places behind them (name, group: the interior, shared by the ends of a connector, reach: the
    other places of it you can walk to, not back past a one-way passage), and the places each check is in (www/js/tracker.js shows a check on the map once a door to its place is known). None
    without shuffled entrances."""
    from entranceInfo import ENTRANCE_INFO
    mapping = world_setup.entrance_mapping
    shuffled = set(world_setup.getEntrancePool(settings)) | set(world_setup.getEntrancePool(settings, True))
    shuffled |= {source for source, target in mapping.items() if target != source + ":inside"}
    shuffled = sorted({name for name in shuffled if not name.endswith(":inside") and name in ENTRANCE_INFO},
                      key=lambda name: (ENTRANCE_INFO[name].room, name))
    if not shuffled:
        return None, {}
    world = seed_logic.world
    outside = {e.location for n, e in world.entrances.items() if not n.endswith(":inside") and e.location}
    sources = {}
    for source in shuffled:
        sources.setdefault(mapping.get(source), []).append(source)
    doors, places, inside = [], {}, {}
    # (the place's visited flag tells the door only where every door leads into a place, and only one door there)
    by_visit = settings.entranceshuffle in ("none", "simple", "split", "mixed")
    for source in shuffled:
        target = mapping.get(source, "")
        to = target[:-7] if target.endswith(":inside") else None
        room = ENTRANCE_INFO[to].target if by_visit and to in ENTRANCE_INFO and len(sources[target]) == 1 else None
        doors.append({"id": source, "name": entranceName(source), "cell": ENTRANCE_INFO[source].room, "to": to,
                      "out": None if to or target not in ENTRANCE_INFO else target, "room": room})
    # the warps, as the game's warp log (patches/warplog.py) tells them: a door's and a place's exit, from and to
    exits = []
    if rom is not None:
        from roomEditor import RoomEditor
        rooms = set(range(0x100)) | {info.target for info in ENTRANCE_INFO.values() if info.target is not None}
        warps = {}
        for room in rooms:
            try:
                warps[room] = RoomEditor(rom, room).getWarps()
            except Exception:
                warps[room] = []
        map_of = {}  # an indoor room's map, from the warps into it
        for room_warps in warps.values():
            for warp in room_warps:
                if warp.warp_type != 0:
                    map_of.setdefault(warp.room, warp.map_nr)
        for door in doors:
            info = ENTRANCE_INFO[door["id"]]
            room_warps = RoomEditor(rom, info.alt_room).getWarps() if info.alt_room is not None else warps[info.room]
            index = info.index if info.index not in (None, "all") else 0
            if index < len(room_warps):
                door["from"], door["warp"] = "o:%02x" % info.room, _warpKey(room_warps[index])
        for name in sorted({door["to"] for door in doors if door["to"]} | {door["id"] for door in doors}):
            info = ENTRANCE_INFO[name]
            target = mapping.get(name + ":inside", "")
            if info.target is None or not warps.get(info.target) or info.target not in map_of or not target:
                continue
            to = target[:-7] if target.endswith(":inside") else None
            exits.append({"id": name + ":inside", "name": entranceName(name) + " exit", "place": name,
                          "from": "i:%02x:%02x" % (map_of[info.target], info.target & 0xFF),
                          "warp": _warpKey(warps[info.target][0]), "to": to,
                          "out": None if to or target not in ENTRANCE_INFO else target})
    # where each door is on the map, in map pixels
    spots = {name: [(ENTRANCE_INFO[name].room & 0x0F) * 160 + x, (ENTRANCE_INFO[name].room >> 4) * 128 + y]
             for name, (x, y) in DOOR_SPOTS.items() if name in ENTRANCE_INFO}
    # each place behind a shuffled door: the checks reached from it without going out, and the other ways in. (Not
    # through the warps of the shuffle: with insanity, an exit can lead into another place, found by going through.)
    warped = set()
    for source, target in mapping.items():
        se, te, seen_targets = world.entrances.get(source), world.entrances.get(target), {target}
        while te is not None and te.location is None and mapping.get(target) in world.entrances \
                and mapping[target] not in seen_targets:
            target = mapping[target]
            seen_targets.add(target)
            te = world.entrances[target]
        if se is not None and se.location and te is not None and te.location:
            warped.add((se.location, te.location))
    reached = {}
    for name in sorted({source for source in shuffled} | {d["to"] for d in doors if d["to"]}):
        entrance = world.entrances.get(name + ":inside")
        start = entrance.location if entrance else None
        seen = set()
        todo = [start] if start else []
        while todo:
            location = todo.pop()
            if location in seen:
                continue
            seen.add(location)
            for other, _ in location.connections:
                if other not in outside and (location, other) not in warped:
                    todo.append(other)
        reached[name] = seen
    group = {name: name for name in reached}  # (connected interiors: one group, by union-find)

    def root(name):
        while group[name] != name:
            name = group[name]
        return name
    names = sorted(reached)
    for n, name in enumerate(names):
        for other in names[n + 1:]:
            if reached[name] & reached[other]:
                group[root(other)] = root(name)
    start = {name: world.entrances[name + ":inside"].location for name in reached if name + ":inside" in world.entrances}
    for name, seen in reached.items():
        places[name] = {"name": entranceName(name), "group": root(name)}
        # the other places of the interior you can walk to from here (not back, past a one-way passage)
        reach = sorted(other for other in reached if other != name and root(other) == root(name)
                       and start.get(other) in seen)
        if reach:
            places[name]["reach"] = reach
        for location in seen:
            for item in location.items:
                inside.setdefault(item, []).append(name)
    for door in doors + exits:
        if door["out"]:
            door["outCell"] = ENTRANCE_INFO[door["out"]].room
            door["outName"] = entranceName(door["out"])
    two_way = settings.entranceshuffle not in ("chaos", "insane", "madness")
    return {"doors": doors, "exits": exits, "places": places, "twoWay": two_way, "spots": spots}, inside


def fromRom(data):
    rom = ROMWithTables(io.BytesIO(bytes(data)))
    settings = Settings()
    settings.loadShortString(rom.readShortSettings())
    world_setup = worldSetup.WorldSetup()
    world_setup.loadFromRom(rom)
    seed_logic = logic.main.Logic(settings, world_setup=world_setup)
    cells = patches.mapbar.checkCells(seed_logic)
    shuffled, inside = entrances(seed_logic, settings, world_setup, rom)

    checks = []
    for item_info in seed_logic.iteminfo_list:
        if isinstance(item_info, KeyLocation):
            continue
        flag = checkFlag(item_info)
        if flag is None:
            continue
        location = getattr(item_info, "_location", None)
        metadata = item_info.metadata
        checks.append({
            "id": item_info.nameId,
            "name": metadata.name,
            "area": metadata.area,
            "dungeon": getattr(location, "dungeon", None),
            "cell": None if item_info in inside else cells.get(item_info),  # (behind a shuffled door: once it is found)
            "address": flag[0],
            "mask": flag[1],
            "alt": flag[2],
        })
        if item_info in inside:
            checks[-1]["inside"] = sorted(set(inside[item_info]))

    return {
        "header": bytes(rom.banks[0][HEADER[0]:HEADER[1]]).hex(),
        "seed": rom.readHexSeed(),
        "settings": rom.readShortSettings(),
        "race": rom.banks[0][7] == 0x01,
        "goal": {
            "kind": str(settings.goal),
            "needed": neededCount(rom),
            "mix": [name for name in ("instruments", "seashells", "triforce", "bingo") if getattr(settings, "mix_" + name, False)],
        },
        "options": {setting.key: setting.value for setting in settings},
        "checks": checks,
        "entrances": shuffled,
        "logic": logicGraph(seed_logic),
        "icons": icons(rom),
        "bosses": bosses(rom),
        "bingo": bingo(rom) if str(settings.goal).startswith("bingo") or getattr(settings, "mix_bingo", False) else None,
    }


def mapFromRom(data):
    return overworldMap(ROMWithTables(io.BytesIO(bytes(data))))


if __name__ == "__main__":
    import json
    import sys
    print(json.dumps(fromRom(open(sys.argv[1], "rb").read()), indent=1))
