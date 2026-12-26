"""Checks on map: a 2-line bar at the top of the overworld map with the name of the area under the cursor
and how many of its checks are left.

The map is moved down 8 pixels (background scroll and sprites), so the top border row and the row above it
(background rows 0 and 31) show the bar. The bottom border goes off screen.

Each check belongs to the map cell where you go to reach it: outdoor checks to their own cell, indoor checks
to the cell of the door that leads to them (with shuffled entrances too). An area is a region of the map
(the game's region names; shops, houses and dungeon doors are part of the region around them). Dungeon checks
count on the dungeon's own map page, not in a region. A check is done when its room flag is set; the
flags are the ones the Magpie tracker reads.

Code and data go into the free end of bank $3D. Two bank 0 trampolines (in the unused bytes before $0100) call
it at the start and the end of every frame of the interactive map screen.
"""
import binascii
from assembler import ASM, Assembler
from entranceInfo import ENTRANCE_INFO
from checkMetadata import checkMetadataTable
from locations.keyLocation import KeyLocation

BANK = 0x3D
ADDR = 0x6550
END = 0x8000

FONT_BANK, FONT_ADDR = 0x0F, 0x5000
CODEPOINT_MAP_BANK, CODEPOINT_MAP_ADDR = 0x1C, 0x4641

WIDTH = 20
# The dialog font has no "/": ours, in its style (rows of letter pixels)
SLASH_ROWS = [0x03, 0x06, 0x06, 0x0C, 0x18, 0x30, 0x60, 0x00]


def _fontGlyph(font, codepoint_map, c):
    if c == "/":
        return bytes(b ^ 0xFF for row in SLASH_ROWS for b in (row, row))
    tile = codepoint_map[ord(c)]
    return bytes(font[tile * 16:tile * 16 + 16])
PAGES_BANK, PAGES_ADDR = 0x3C, 0x7000  # the dungeon map pages (free end of bank $3C)
FARCALL_RAM = 0xDE7E    # RAM free while the bar is on (map notes then show in the bar, not in a text box)
MINIMAP_RAM = 0xDE70
COLUMN_DUNGEONS = [1, 2, 3, 4, 5, 6, 7, 8, 0]  # the dungeon pages of the map, in this order
TRAMPOLINE_ADDR = 0x00CC
HOLE_STUB = 0x7FB0  # bank $19, free end
# Sprite tiles $F2/$F3 in VRAM bank 1 (8x16 sprites): a small diamond in the top tile, the bottom tile empty
MARKER_TILE = [0x00, 0x00, 0x18, 0x18, 0x3C, 0x24, 0x7E, 0x42, 0x7E, 0x42, 0x3C, 0x24, 0x18, 0x18, 0x00, 0x00] + [0] * 16
BAR_ATTR = 0x08 | 0x01  # VRAM bank 1 tiles, palette 1 (the palette of the map's text box: white on black)

# Names that do not fit in 20 letters (text id -> name)
SHORT_NAMES = {
    0x61: "House O' Bananas",
    0x66: "Marin's House",
    0x6C: "Tal Tal Mountains",
    0x7D: "Madam MeowMeow's",
    0x17D: "Camera Shop",
    0x7E: "Ulrira's House",
    0x80: "Crazy Tracy's Spa",
}

# Flags the game sets when a check is done (see the Magpie tracker): default room status + $10
MASK_OVERRIDES = {
    '0x106': 0x20, '0x12B': 0x20, '0x15A': 0x20, '0x166': 0x20, '0x185': 0x20, '0x1E4': 0x20, '0x1BC': 0x20,
    '0x1E0': 0x20, '0x1E1': 0x20, '0x1E2': 0x20, '0x223': 0x20, '0x234': 0x20, '0x2A3': 0x20, '0x2FD': 0x20,
    '0x1F5': 0x06, '0x301-0': 0x10, '0x301-1': 0x10,
}
ADDRESS_OVERRIDES = {
    '0x1F5': 0xDB7D, '0x223': 0xDA2E, '0x169': 0xD97C,
}
ALTERNATE_ADDRESSES = {'0x0F2': 0xD8B2}
UNTRACKED = {'None', '0x2A1-2'}


def checkFlag(name_id):
    """(address, mask, alternate address or 0) of a check, None if it cannot be tracked."""
    if name_id in UNTRACKED or name_id not in checkMetadataTable:
        return None
    room = int(name_id.split('-')[0], 16)
    if room >= 0x300:
        address = 0xDDE0 + room - 0x300  # color dungeon
    else:
        address = 0xD800 + room
    address = ADDRESS_OVERRIDES.get(name_id, address)
    second_shop_item = 0x200 <= room < 0x300 and name_id.endswith('-1')  # (patches/shop.py)
    mask = 0x20 if ('Trade' in name_id or 'Owl' in name_id or second_shop_item) else 0x10
    mask = MASK_OVERRIDES.get(name_id, mask)
    return address, mask, ALTERNATE_ADDRESSES.get(name_id, 0)


def checkCells(logic):
    """Map cell of every check: where you go on the overworld to reach it."""
    world = logic.world
    entrances = getattr(world, "entrances", {})
    mapping = getattr(logic.world_setup, "entrance_mapping", None) or {}
    outside = {e.location for n, e in entrances.items() if not n.endswith(":inside") and e.location}
    door_of_target = {}  # interior entrance name -> cell of the door that leads to it
    cells = {}
    for source in sorted(mapping, key=lambda s: ENTRANCE_INFO[s].room if s in ENTRANCE_INFO else 999):
        target = mapping[source]
        if source.endswith(":inside") or not target.endswith(":inside") or source not in ENTRANCE_INFO:
            continue
        door = ENTRANCE_INFO[source].room
        door_of_target.setdefault(target[:-7], door)
        start = entrances[target].location if target in entrances else None
        if start is None:
            continue
        seen = {start}
        todo = [start]
        while todo:
            location = todo.pop()
            for item in location.items:
                cells.setdefault(item, door)
            for other, _ in location.connections:
                if other not in seen and other not in outside:
                    seen.add(other)
                    todo.append(other)

    result = {}
    for item in logic.iteminfo_list:
        if isinstance(item, KeyLocation) or item.room is None:
            continue
        if item.room < 0x100:
            result[item] = item.room
        elif item in cells:
            result[item] = cells[item]
        else:
            # Reached in another way (a hole, a jump): the door of the interior with this room
            for name, info in ENTRANCE_INFO.items():
                if info.target == item.room and name in door_of_target:
                    result[item] = door_of_target[name]
                    break
            else:
                for name, info in ENTRANCE_INFO.items():
                    if info.target == item.room:
                        result[item] = info.room
                        break
    return result


def _cellNameIds(rom):
    """The region name (text id) of every map cell. Places with a name of their own (shops, houses, dungeon doors)
    are part of the region around them."""
    names = rom.banks[1][0x18C9:0x18C9 + 64]
    result = []
    for cell in range(256):
        if cell in (0x24, 0x34):
            text_id = 0x76  # Goponga Swamp (like the game's own exception)
        else:
            text_id = names[((cell >> 1) & 7) | ((cell >> 2) & 0x38)]
        result.append(text_id)
    return result


def _name(rom, text_id):
    if text_id in SHORT_NAMES:
        return SHORT_NAMES[text_id]
    text = rom.texts[text_id]
    if isinstance(text, int):
        return ""
    text = bytes(text).split(b"\xff")[0].decode("latin1").replace("^", "'")
    text = " ".join(text.split())
    while len(text) > WIDTH:
        text = text.rsplit(" ", 1)[0] if " " in text else text[:WIDTH]
    return text


def _db(data, per_line=16):
    data = list(data)
    return "\n".join("    db   " + ", ".join("$%02X" % b for b in data[i:i + per_line]) for i in range(0, len(data), per_line))


WARP_HOLES = [(0x01, "Turtle Rock Hole"), (0x2C, "Waterfall Hole"), (0x95, "Ukuku Hole"), (0xEC, "Village Hole")]
DUNGEON_NAMES = {"d1": "D1 Tail Cave", "d2": "D2 Bottle Grotto", "d3": "D3 Key Cavern", "d4": "D4 Angler's Tunnel",
                 "d5": "D5 Catfish's Maw", "d6": "D6 Face Shrine", "d7": "D7 Eagle's Tower", "d8": "D8 Turtle Rock",
                 "d0": "D0 Color Dungeon"}
DUNGEONS = ["d1", "d2", "d3", "d4", "d5", "d6", "d7", "d8", "d0"]


def _roomStatus(room):
    if room >= 0x300:
        return 0xDDE0 + room - 0x300
    return 0xD800 + room


def dungeonDoor(mapping, name):
    """The overworld door that leads into dungeon name (shuffled entrances too). Wild modes can put a dungeon behind
    a door inside another building: that building's door."""
    door = next((source for source, target in mapping.items() if target == name + ":inside"), name)
    return door[:-len(":inside")] if door.endswith(":inside") else door


def warpDestinations(rom, logic, dungeons):
    """(cell, unlock address or 0, unlock mask, category, map, room, x, y, position tile, z, name)"""
    from roomEditor import RoomEditor
    result = [(0x45, 0, 0, 0x00, 0x00, 0x45, 0x38, 0x60, 0x53, 0, "Manbo's Pond")]  # Manbo's pond, like the song does
    for cell, name in WARP_HOLES:  # found when the screen was visited, like the warp holes themselves
        result.append((cell, 0xD800 + cell, 0x80, 0x00, 0x00, cell, 0x68, 0x70, 0x66, 0x78, name))
    if dungeons:
        mapping = getattr(logic.world_setup, "entrance_mapping", None) or {}
        for name in DUNGEONS:
            door = dungeonDoor(mapping, name)
            info = ENTRANCE_INFO[name]
            rooms = [info.room] + ([info.alt_room] if info.alt_room is not None else [])
            warp = next(w for room in rooms for w in RoomEditor(rom, room).getWarps() if w.room == info.target)
            tile = ((warp.target_y - 8) & 0xF0) | (warp.target_x >> 4)
            # unlocked when the first room of the dungeon was visited
            result.append((ENTRANCE_INFO[door].room, _roomStatus(info.target), 0x80, warp.warp_type, warp.map_nr,
                           info.target & 0xFF, warp.target_x, warp.target_y, tile, 0, DUNGEON_NAMES[name]))
    return result


def addMapBar(rom, logic, *, show_checks=True, warps=None, notes=False):
    """show_checks: the bar shows the checks left on the map. warps: None, "holes" or "dungeons": Manbo's Mambo opens the
    map to warp. notes: map notes are on; the bar shows the note of the cell under the cursor."""
    name_ids = _cellNameIds(rom)
    groups = sorted(set(name_ids))
    group_of_cell = [groups.index(i) for i in name_ids]
    group_names = [_name(rom, i) for i in groups]

    checks = [[] for _ in groups]
    dungeon_checks = {n: [] for n in COLUMN_DUNGEONS}
    for item, cell in checkCells(logic).items():
        flag = checkFlag(item.nameId)
        if flag is None:
            continue
        dungeon = item.location.dungeon if item.location is not None else None
        if dungeon in dungeon_checks:
            dungeon_checks[dungeon].append(flag)  # counted on the dungeon's own map page
        else:
            checks[group_of_cell[cell]].append(flag)

    # Glyphs: tile 0 is the space
    line2_texts = []
    destinations = warpDestinations(rom, logic, warps == "dungeons") if warps else []
    warp_names = [("< %s >" if len(d[10]) + 4 <= WIDTH else "<%s>") % d[10] for d in destinations]
    for n in warp_names:
        assert len(n) <= WIDTH, n
    # Work in dialog codepoints: the font has ' at ^ and the arrows at $F0-$F3
    def codepoints(text):
        return "".join({"'": "^", "<": "\xf2", ">": "\xf3"}.get(c, c) for c in text)
    door_names = [DUNGEON_NAMES["d%d" % n] for n in COLUMN_DUNGEONS]  # (the dungeon pages' names: DoorNames)
    used = set(codepoints("".join(group_names + line2_texts + warp_names + door_names)) + "0123456789/")
    if notes:
        import patches.mapnotes
        used |= set(patches.mapnotes.CHARSET)
    charset = " " + "".join(sorted(used - {" "}))
    assert len(charset) <= 0x60, len(charset)  # $60-$7F: the minimap tiles of the dungeon pages
    tile_of = {c: n for n, c in enumerate(charset)}
    codepoint_map = rom.banks[CODEPOINT_MAP_BANK][CODEPOINT_MAP_ADDR - 0x4000:CODEPOINT_MAP_ADDR - 0x4000 + 256]
    font = rom.banks[FONT_BANK][FONT_ADDR - 0x4000:]
    glyphs = b""
    for c in charset:
        glyphs += _fontGlyph(font, codepoint_map, c)

    def tiles(text):
        return [tile_of[c] for c in codepoints(text)]

    def centered(text):
        left = (WIDTH - len(text)) // 2
        return [0] * left + tiles(text) + [0] * (WIDTH - left - len(text))

    data = []
    data.append("GroupOfCell:\n" + _db(group_of_cell))
    data.append("GroupNames:\n" + "\n".join("    dw   GroupName%d" % n for n in range(len(groups))))
    for n, name in enumerate(group_names):
        data.append("GroupName%d:\n" % n + _db([len(name)] + tiles(name)))
    data.append("GroupChecks:\n" + "\n".join("    dw   Checks%d" % n for n in range(len(groups))))
    for n, group in enumerate(checks):
        body = [len(group)]
        for address, mask, alternate in group:
            body += [address & 0xFF, address >> 8, mask, alternate - 0xD800 if alternate else 0]
        data.append("Checks%d:\n" % n + _db(body))
    data.append("BarGlyphs:\n" + _db(glyphs))
    data.append("WarpNames:\n" + "\n".join("    dw   WarpName%d" % n for n in range(len(warp_names))))
    for n, name in enumerate(warp_names):
        data.append("WarpName%d:\n" % n + _db([len(name)] + tiles(name)))
    body = []
    for n, (cell, address, mask, category, map_nr, room, x, y, tile, z, name) in enumerate(destinations):
        body += [cell, address & 0xFF, address >> 8, mask, category, map_nr, room, x, y, tile, z, n]
    data.append("WarpTable:\n" + _db(body + [0xFF]))
    data.append("MarkerTile:\n" + _db(MARKER_TILE))
    # The cell of the door that leads into each dungeon (shuffled entrances too)
    mapping = getattr(logic.world_setup, "entrance_mapping", None) or {}
    doors = []
    for index, n in enumerate(COLUMN_DUNGEONS):
        name = "d%d" % n
        source = dungeonDoor(mapping, name)
        if source in ENTRANCE_INFO:
            doors += [ENTRANCE_INFO[source].room, index]
    data.append("DungeonDoors:\n" + _db(doors + [0xFF]))
    data.append("DoorNames:\n" + "\n".join("    dw   DoorName%d" % n for n in COLUMN_DUNGEONS))
    for n in COLUMN_DUNGEONS:
        name = DUNGEON_NAMES["d%d" % n]
        data.append("DoorName%d:\n" % n + _db([len(name)] + tiles(name)))
    data.append("ColumnLists:\n" + "\n".join("    dw   Dungeon%d" % n for n in COLUMN_DUNGEONS))
    for n in COLUMN_DUNGEONS:
        body = [len(dungeon_checks[n])]
        for address, mask, alternate in dungeon_checks[n]:
            body += [address & 0xFF, address >> 8, mask, alternate - 0xD800 if alternate else 0]
        data.append("Dungeon%d:\n" % n + _db(body))
    if show_checks:
        addCompassCount(rom, [dungeon_checks[n] for n in COLUMN_DUNGEONS])
    farcall = binascii.unhexlify(ASM("""
        ld   [$2100], a
        call jumpHL
        ld   a, $%02X
        ld   [$2100], a
        ret
    jumpHL:
        jp   hl
    """ % BANK, FARCALL_RAM))
    data.append("FarCallRam:\n" + _db(farcall))
    data.append("CodepointToTile:\n" + _db(tile_of.get(chr(n), 0) for n in range(256)))
    constants = "".join("%s := %d\n" % item for item in [
        ("SLASH", tile_of["/"]),
        ("DIGIT0", tile_of["0"]), ("GLYPH_BYTES", len(glyphs)), ("BAR_ATTR", BAR_ATTR), ("WIDTH", WIDTH),
        ("CHECKS_ON", 1 if show_checks else 0), ("WARP_COUNT", max(1, len(destinations))), ("NOTES_ON", 1 if notes else 0), ("NOTE_LINE", 15),
        ("MINI_TILE0", 0x60), ("FARCALL_RAM", FARCALL_RAM), ("FARCALL_RAM_SIZE", len(farcall)), ("PAGES_BANK", PAGES_BANK), ("PAGES_ADDR", PAGES_ADDR), ("COLUMN_COUNT", len(COLUMN_DUNGEONS)),
        ("SCROLL_X", 0), ("SHIFT_X", 0), ("SHIFT_X_UNDO", 0), ("BAR_ROW1", 0x9BE0), ("BAR_ROW2", 0x9800)])

    asm = Assembler()
    asm.process(constants + CODE + "\n".join(data) + "\n", base_address=ADDR, bank=BANK)
    asm.link()
    sections = list(asm.getSections())
    assert len(sections) == 1
    code = sections[0].data
    assert ADDR + len(code) <= END, "map bar too large: %d bytes" % len(code)
    bank = rom.banks[BANK]
    assert all(b == 0 for b in bank[ADDR - 0x4000:ADDR - 0x4000 + len(code)]), "bank $3D space for the map bar is not free"
    bank[ADDR - 0x4000:ADDR - 0x4000 + len(code)] = code
    if show_checks:
        pages_data = []
        pages_data.append("PageMapIds:\n" + _db([0, 1, 2, 3, 4, 5, 6, 7, 0xFF]))
        pages_data.append("PageNames:\n" + "\n".join("    dw   PageName%d" % n for n in COLUMN_DUNGEONS))
        for n in COLUMN_DUNGEONS:
            name = DUNGEON_NAMES["d%d" % n]
            pages_data.append("PageName%d:\n" % n + _db([len(name)] + tiles(name)))
        # the pause screen minimap tiles the game uses: $D0-$DF (rooms by their doorways), $ED-$EF (chest, boss, room)
        pages_data.append("MinimapTiles:\n" + _db(rom.banks[0x32][0x3E00:0x3F00] + rom.banks[0x32][0x3FD0:0x4000]))
        trampoline = ASM("""
            ld   a, $02
            ld   [$2100], a
            call $6709          ; LoadMinimap
            ld   a, $%02X
            ld   [$2100], a
            ret
        """ % PAGES_BANK, MINIMAP_RAM)
        trampoline = binascii.unhexlify(trampoline)
        pages_data.append("MinimapTrampoline:\n" + _db(trampoline))
        constants_pages = "".join("%s := %d\n" % item for item in [
            ("MINI_TILE0", 0x60), ("MINIMAP_TRAMPOLINE_SIZE", len(trampoline)), ("BAR_ATTR", BAR_ATTR),
            ("WIDTH", WIDTH), ("BAR_ROW1", 0x9BE0), ("BAR_ROW2", 0x9800), ("MINIMAP_RAM", MINIMAP_RAM)])
        pages = Assembler()
        pages.process(constants_pages + "    jp   DrawPageFar\n" + PAGES_CODE + DRAW_PAGE_CODE + "\n".join(pages_data) + "\n", base_address=PAGES_ADDR, bank=PAGES_BANK)
        pages.link()
        pages_code = list(pages.getSections())[0].data
        assert PAGES_ADDR + len(pages_code) <= 0x8000, "map pages too large"
        pbank = rom.banks[PAGES_BANK]
        assert all(b == 0 for b in pbank[PAGES_ADDR - 0x4000:PAGES_ADDR - 0x4000 + len(pages_code)])
        pbank[PAGES_ADDR - 0x4000:PAGES_ADDR - 0x4000 + len(pages_code)] = pages_code

    start_hook, _ = asm.getLabel("MapBarStart")
    end_hook, _ = asm.getLabel("MapBarEnd")
    song_hook, _ = asm.getLabel("SongHook")

    # Bank 0 trampolines in the unused bytes before $0100 (patches/core.py's frame counter ends at $00CC)
    tramp_addr = TRAMPOLINE_ADDR
    tramp = binascii.unhexlify(ASM("""
    start:
        ld   a, $%(bank)02X
        ld   [$2100], a
        call $%(start)04X
        ld   a, $01
        ld   [$2100], a
        ld   a, [$0005]     ; the instruction the call replaced
        ret  nc
        pop  hl             ; carry: we warp, skip the rest of the map handler
        ret
    end:
        call $5C49          ; the call the jump replaced
        ld   a, $%(bank)02X
        ld   [$2100], a
        call $%(end)04X
        ld   a, $01
        ld   [$2100], a
        ret
    song:
        ld   a, $%(bank)02X
        ld   [$2100], a
        call $%(song)04X
        push af
        ld   a, $02
        ld   [$2100], a
        pop  af
        ret
    """ % {"bank": BANK, "start": start_hook, "end": end_hook, "song": song_hook}, tramp_addr))
    assert tramp_addr + len(tramp) <= 0x100, "no room for the map bar trampolines"
    assert all(b == 0 for b in rom.banks[0][tramp_addr:tramp_addr + len(tramp)])
    rom.banks[0][tramp_addr:tramp_addr + len(tramp)] = tramp
    end_tramp = tramp_addr + 19
    song_tramp = end_tramp + 17

    # WorldMapInteractiveHandler: "ld a, [ROM_DebugTool3]" at the start, "call func_001_5C49" at the end
    rom.patch(0x01, 0x171C, ASM("ld a, [$0005]"), ASM("call $%04X" % tramp_addr))
    rom.patch(0x01, 0x181E, ASM("call $5C49"), ASM("jp $%04X" % end_tramp))
    if warps:
        # The ocarina: "ld a, [wSelectedSongIndex]" before Manbo's Mambo starts its warp
        rom.patch(0x02, 0x0AB6, ASM("ld a, [$DB4A]"), ASM("call $%04X" % song_tramp))
        # A warp hole (bank $19 func_019_5DAC, Link lifted up): open the warp menu instead of going to the next
        # visited hole. B there goes back out of the same hole.
        hole = ASM("""
            ld   a, $A5
            ld   [$DEEE], a     ; wWarpMenu
            ld   a, $5A
            ld   [$DEEF], a
            ld   a, $FF
            ld   [$DEF0], a     ; wWarpSel: the hole, chosen on the map
            ld   a, $01
            ld   [$DEF4], a     ; wWarpFromHole
            ld   [$D45F], a     ; a new visit of the map (map notes)
            xor  a
            ld   [$C16B], a
            ld   [$C16C], a
            ld   [$DB96], a
            ld   [$C167], a
            ld   [$C11C], a     ; wLinkMotionState: normal again
            ldh  [$FF9C], a     ; hLinkPhysicsModifier
            ld   a, $07         ; GAMEPLAY_WORLD_MAP
            ld   [$DB95], a
            ret
        """, HOLE_STUB)
        start = HOLE_STUB - 0x4000
        assert all(b == 0 for b in rom.banks[0x19][start:start + len(hole) // 2]), "bank $19 space for the warp holes is not free"
        rom.patch(0x19, start, "00" * (len(hole) // 2), hole)
        rom.patch(0x19, 0x1DBC, 0x1DF7, ASM("jp $%04X" % HOLE_STUB), fill_nop=True)

COMPASS_BANK, COMPASS_ADDR, COMPASS_END = 0x37, 0x6800, 0x6C00
COMPASS_STUB = 0x7FE0  # bank $20
COMPASS_TILE = 0x50  # 12 tiles in VRAM bank 1 ($9500): 0-9, "/", empty


def addCompassCount(rom, lists):
    """With a dungeon's compass, the pause screen shows "3/12" (checks done/checks) under its map (lists: D1-D8, D0)."""
    import patches.controls
    codepoint_map = rom.banks[CODEPOINT_MAP_BANK][CODEPOINT_MAP_ADDR - 0x4000:CODEPOINT_MAP_ADDR - 0x4000 + 256]
    font = rom.banks[FONT_BANK][FONT_ADDR - 0x4000:]
    glyphs = b""
    for c in "0123456789/":
        glyphs += bytes(b ^ 0xFF for b in _fontGlyph(font, codepoint_map, c))  # dark letters like the pause screen digits
    glyphs += bytes(16)  # empty
    data = ["CompassLists:\n" + "\n".join("    dw   CompassList%d" % n for n in range(len(lists)))]
    for n, checks in enumerate(lists):
        body = [len(checks)]
        for address, mask, alternate in checks:
            assert not alternate  # only an overworld check has one
            body += [address & 0xFF, address >> 8, mask]
        data.append("CompassList%d:\n" % n + _db(body))
    data.append("CompassGlyphs:\n" + _db(glyphs))
    asm = Assembler()
    asm.process("COMPASS_TILE := %d\n" % COMPASS_TILE + COMPASS_CODE + "\n".join(data) + "\n",
                base_address=COMPASS_ADDR, bank=COMPASS_BANK)
    asm.link()
    code = list(asm.getSections())[0].data
    assert COMPASS_ADDR + len(code) <= COMPASS_END, "compass count too large: %d bytes" % len(code)
    bank = rom.banks[COMPASS_BANK]
    assert all(b == 0 for b in bank[COMPASS_ADDR - 0x4000:COMPASS_ADDR - 0x4000 + len(code)])
    bank[COMPASS_ADDR - 0x4000:COMPASS_ADDR - 0x4000 + len(code)] = code
    entry, _ = asm.getLabel("CompassCount")
    patches.controls.addFarCall37(rom)
    stub = ASM("""
        call $5EB5          ; the call this replaces
        ld   hl, $%04X
        jp   $%04X          ; FarCall37
    """ % (entry, patches.controls.FARCALL_ADDR), COMPASS_STUB)
    rom.patch(0x20, COMPASS_STUB - 0x4000, "00" * (len(stub) // 2), stub)
    # InventoryInteractiveHandler, every frame of the pause screen
    rom.patch(0x20, 0x23C4, ASM("call $5EB5"), ASM("call $%04X" % COMPASS_STUB))


COMPASS_CODE = """
COUNT_ROW       := $9C00 + 17 * 32

CompassCount:
    ld   a, [$DBA5]         ; wIsIndoor
    and  a
    ret  z
    ldh  a, [$FFF7]         ; hMapId
    cp   $FF
    jr   z, .color
    cp   $08
    ret  nc
    ld   c, a
    ld   l, a
    ld   h, $00
    ld   d, h
    ld   e, l
    add  hl, hl
    add  hl, hl
    add  hl, de             ; * 5
    ld   de, $DB17          ; wDungeonItemFlags + 1: compass
    add  hl, de
    ld   a, [hl]
    jr   .haveCompass
.color:
    ld   c, $08
    ld   a, [$DDDB]         ; color dungeon compass
.haveCompass:
    and  a
    ret  z
    ; checks left
    ld   l, c
    ld   h, $00
    add  hl, hl
    ld   de, CompassLists
    add  hl, de
    ldi  a, [hl]
    ld   h, [hl]
    ld   l, a
    ld   a, [hl]
    push af
    call CountChecks        ; c: left
    pop  af
    ld   b, a               ; b: checks
    ; digits and "/" once: tiles and attributes
    ld   a, $01
    ldh  [$FF4F], a
    ld   hl, COUNT_ROW + 11
    call WaitVRAM
    ld   a, [hl]
    cp   $09
    jr   z, .tilesThere
    push bc
    ld   hl, CompassGlyphs
    ld   de, $9000 + COMPASS_TILE * 16
    ld   bc, 12 * 16
.glyph:
    call WaitVRAM
    ldi  a, [hl]
    ld   [de], a
    inc  de
    dec  bc
    ld   a, b
    or   c
    jr   nz, .glyph
    ld   hl, COUNT_ROW + 11
    ld   b, 5
.attr:
    call WaitVRAM
    ld   a, $09             ; VRAM bank 1, palette 1
    ldi  [hl], a
    dec  b
    jr   nz, .attr
    pop  bc
.tilesThere:
    xor  a
    ldh  [$FF4F], a
    ; "done/checks" in a buffer, then to the screen
    ld   hl, $DEDA
    ld   d, 5
    ld   a, COMPASS_TILE + 11 ; empty
.fill:
    ldi  [hl], a
    dec  d
    jr   nz, .fill
    ld   hl, $DEDA
    ld   a, b
    sub  c
    call CompassNumber
    ld   a, COMPASS_TILE + 10 ; "/"
    ldi  [hl], a
    ld   a, b
    call CompassNumber
    ld   hl, $DEDA
    ld   de, COUNT_ROW + 11
    ld   b, 5
.write:
    call WaitVRAM
    ldi  a, [hl]
    ld   [de], a
    inc  de
    dec  b
    jr   nz, .write
    ret

; a (0-99) -> hl: its digit tiles
CompassNumber:
    cp   10
    jr   c, .units
    ld   e, COMPASS_TILE
.tens:
    inc  e
    sub  10
    cp   10
    jr   nc, .tens
    ld   [hl], e
    inc  hl
.units:
    add  a, COMPASS_TILE
    ldi  [hl], a
    ret

WaitVRAM:
    ldh  a, [$FF41]
    and  $02
    jr   nz, WaitVRAM
    ret

; hl: count, then address, mask -> c: checks left
CountChecks:
    ld   b, [hl]
    inc  hl
    ld   c, $00
    ld   a, b
    and  a
    ret  z
.count:
    ldi  a, [hl]
    ld   e, a
    ldi  a, [hl]
    ld   d, a
    ld   a, [de]
    and  [hl]
    inc  hl
    jr   nz, .next
    inc  c
.next:
    dec  b
    jr   nz, .count
    ret
"""


CODE = """
wBarShifted     := $DED8    ; 1: the sprites in the OAM buffer were moved down
wBarCell        := $DED9    ; cell shown in the bar, $FF: draw again
wBarLine        := $DEDA    ; 20 tiles
wWarpMenu       := $DEEE    ; $A5 (and $5A in wWarpMenu2): the map was opened by Manbo's Mambo, A warps
wWarpMenu2      := $DEEF
wWarpSel        := $DEF0    ; selected warp, $FF: not yet
wWarpFromHole   := $DEF4    ; 1: the warp menu was opened by falling into a warp hole
hPressedMask    := $FFCB
hBaseScrollY    := $FF97
hBaseScrollX    := $FF96
wMapPage        := $DEF2    ; 0: the world map, 1-9: the map of D1-D8, D0
wPageDirty      := $DEF3
wDialogState    := $C19F
hJoypad         := $FFCC
hFrameCounter   := $FFE7
hLinkPositionX  := $FF98
hLinkPositionY  := $FF99
wCursor         := $DBB4
wGameplayType   := $DB95
wGameplaySub    := $DB96
wSelectHeld     := $D45F
rSTAT           := $FF41
rVBK            := $FF4F
ApplyMapFadeOutTransitionWithNoise := $0C7D

; Manbo's Mambo was played (bank 2, instead of "ld a, [wSelectedSongIndex]"). Outside of the dungeons it opens the
; map to pick a warp: then a = 0, so the song does nothing more.
SongHook:
    ld   a, [$DB4A]         ; wSelectedSongIndex
    cp   $01
    ret  nz
    ld   a, [$DBA5]         ; wIsIndoor
    and  a
    jr   z, .open
    ldh  a, [$FFF7]         ; hMapId: in a dungeon the song goes to its entrance, like normal
    cp   $FF
    jr   z, .normal
    cp   $0A
    jr   c, .normal
.open:
    xor  a
    ld   [$C16B], a         ; wTransitionSequenceCounter
    ld   [$C16C], a
    ld   [wGameplaySub], a
    ld   a, $07             ; GAMEPLAY_WORLD_MAP
    ld   [wGameplayType], a
    ld   a, $A5
    ld   [wWarpMenu], a
    ld   a, $5A
    ld   [wWarpMenu2], a
    ld   a, $FF
    ld   [wWarpSel], a
    xor  a
    ld   [wWarpFromHole], a
    ld   a, $01
    ld   [wSelectHeld], a   ; a new visit of the map (map notes)
    xor  a
    ret
.normal:
    ld   a, $01
    ret

; Start of a map frame: take the sprites back up, the game draws them again for this frame.
; Carry: we warp, the map handler stops here.
MapBarStart:
    xor  a
    ldh  [hBaseScrollY], a
    ldh  [hBaseScrollX], a  ; the end of the frame moves the map down again (not in the note editor)
    ld   a, [wBarShifted]
    and  a
    jr   z, .notShifted
    xor  a
    ld   [wBarShifted], a
    ld   b, $F8
    ld   d, SHIFT_X_UNDO
    call ShiftSprites
.notShifted:
    ; The map notes editor is open: its buttons are its own
    ld   a, NOTES_ON
    and  a
    jr   z, .noEditor
    ld   a, [$DE40]         ; wNoteState (patches/mapnotes.asm): 2 = editor
    cp   $02
    jr   nz, .noEditor
    and  a                  ; no carry
    ret
.noEditor:
    call InWarpMenu
    jp   z, MapPages
    ld   a, [wWarpSel]
    cp   $FF
    jr   nz, .selected
    call HoleEntry          ; fell into a warp hole: that hole, else Manbo's Pond (always there)
    ld   a, c
    ld   [wWarpSel], a
    call SelectCursor
.selected:
    ; The D-pad and A are ours: left/right pick a warp, A warps. The cursor does not move by itself.
    ldh  a, [hJoypad]
    ld   b, a
    and  $E0
    ldh  [hJoypad], a
    bit  4, b
    jr   nz, .warp
    bit  5, b               ; B after falling into a warp hole: back out of the same hole
    jr   z, .noBack
    ld   a, [wWarpFromHole]
    and  a
    jr   z, .noBack
    call HoleEntry
    ld   a, c
    ld   [wWarpSel], a
    jr   .warp
.noBack:
    bit  0, b
    call nz, NextWarp
    bit  1, b
    call nz, PrevWarp
    and  a
    ret
.warp:
    call SelectedEntry
    jp   Warp

; c: index of the warp table entry of the room Link is in when he fell into a warp hole, else 0
HoleEntry:
    ld   c, $00
    ld   a, [wWarpFromHole]
    and  a
    ret  z
    ld   a, [$DB54]         ; the overworld room
    ld   e, a
    ld   hl, WarpTable
.loop:
    ld   a, [hl]
    cp   $FF
    jr   z, .none
    cp   e
    ret  z
    push de
    ld   de, 12
    add  hl, de
    pop  de
    inc  c
    jr   .loop
.none:
    ld   c, $00
    ret

; hl: the entry of the selected warp
SelectedEntry:
    ld   a, [wWarpSel]
    ld   l, a
    ld   h, $00
    add  hl, hl
    add  hl, hl
    ld   d, h
    ld   e, l
    add  hl, hl
    add  hl, de             ; * 12
    ld   de, WarpTable
    add  hl, de
    ret

; Put the map cursor on the selected warp
SelectCursor:
    call SelectedEntry
    ld   a, [hl]
    ld   [wCursor], a
    ret

; The next/previous warp that was found (keeps b)
NextWarp:
    ld   c, WARP_COUNT
.loop:
    ld   a, [wWarpSel]
    inc  a
    cp   WARP_COUNT
    jr   c, .inRange
    xor  a
.inRange:
    ld   [wWarpSel], a
    call SelectedEntry
    call WarpFound
    jr   nc, SelectCursor
    dec  c
    jr   nz, .loop
    ret

PrevWarp:
    ld   c, WARP_COUNT
.loop:
    ld   a, [wWarpSel]
    and  a
    jr   nz, .inRange
    ld   a, WARP_COUNT
.inRange:
    dec  a
    ld   [wWarpSel], a
    call SelectedEntry
    call WarpFound
    jr   nc, SelectCursor
    dec  c
    jr   nz, .loop
    ret

; Start flips the map pages: the world map, then the map of each dungeon whose map you have. On a dungeon page,
; Left/Right go to the previous/next dungeon map you have. No carry.
MapPages:
    ld   a, CHECKS_ON
    and  a
    ret  z
    ldh  a, [hJoypad]
    ld   b, a
    ld   a, [wMapPage]
    and  a
    ld   a, b
    jr   z, .world
    and  $A0                ; a dungeon page: only B (close) and Start
.world:
    and  $6F                ; no location name text box on A (the bar shows the name), Start is ours
    ldh  [hJoypad], a
    ld   a, [wMapPage]
    and  a
    jr   z, .start
    bit  0, b               ; right
    jr   z, .notRight
    ld   e, $01
    call OtherDungeonPage
    jr   .done
.notRight:
    bit  1, b               ; left
    jr   z, .start
    ld   e, $FF
    call OtherDungeonPage
    jr   .done
.start:
    bit  7, b
    jr   z, .done
    call NextPage
.done:
    and  a
    ret

NextPage:
    ld   a, [wMapPage]
    ld   c, a
.loop:
    inc  c
    ld   a, c
    cp   COLUMN_COUNT + 1
    jr   nc, PageToWorld
    dec  a
    call PageFlags
    ld   a, [hl]
    and  a
    jr   z, .loop
ShowPage:
    ld   a, c
    ld   [wMapPage], a
    ld   a, $01
    ld   [wPageDirty], a
    ld   a, $0A             ; the sound of a page (JINGLE_MOVE_SELECTION; some other jingles stop the music)
    ldh  [$FFF2], a
    ret
PageToWorld:
    ld   a, [wMapPage]
    and  a
    ret  z                  ; no dungeon maps yet
    xor  a
    ld   [wMapPage], a
    ld   a, $04             ; load the world map screen again
    ld   [$C16B], a
    ld   a, $01
    ld   [wGameplaySub], a
    ld   [wSelectHeld], a
    ret

; e: +1 / -1. The next / previous dungeon page (going round) whose map you have.
OtherDungeonPage:
    ld   a, [wMapPage]
    ld   c, a
    ld   b, COLUMN_COUNT
.loop:
    ld   a, c
    add  e
    jr   nz, .notBelow
    ld   a, COLUMN_COUNT
.notBelow:
    cp   COLUMN_COUNT + 1
    jr   c, .inRange
    ld   a, $01
.inRange:
    ld   c, a
    push de
    dec  a
    call PageFlags
    pop  de
    ld   a, [hl]
    and  a
    jr   nz, ShowPage
    dec  b
    jr   nz, .loop
    ret

; a: page - 1 (D1-D8, D0) -> hl: its dungeon item flags (map, then compass)
PageFlags:
    cp   $08
    jr   nz, .normal
    ld   hl, $DDDA
    ret
.normal:
    ld   l, a
    ld   h, $00
    ld   d, h
    ld   e, l
    add  hl, hl
    add  hl, hl
    add  hl, de
    ld   de, $DB16
    add  hl, de
    ret

; Draw the page of dungeon [wMapPage] (bank $3C, through a far call in RAM)
DrawPage:
    ld   hl, FarCallRam
    ld   de, FARCALL_RAM
    ld   c, FARCALL_RAM_SIZE
.copy:
    ldi  a, [hl]
    ld   [de], a
    inc  de
    dec  c
    jr   nz, .copy
    ld   a, PAGES_BANK
    ld   hl, PAGES_ADDR
    call FARCALL_RAM
    ; line 2: the checks of this dungeon, "done/checks"
    ld   a, [wMapPage]
    dec  a
    ld   l, a
    ld   h, $00
    add  hl, hl
    ld   de, ColumnLists
    add  hl, de
    ldi  a, [hl]
    ld   h, [hl]
    ld   l, a
    call CountList
    ld   b, a
    call BuildCountLine
    ld   hl, wBarLine
    ld   de, BAR_ROW2
    ld   bc, WIDTH
    jp   CopyVRAM

; z: not in the warp menu (also when the RAM was never set)
InWarpMenu:
    ld   a, [wWarpMenu]
    cp   $A5
    jr   nz, .no
    ld   a, [wWarpMenu2]
    cp   $5A
    jr   nz, .no
    or   a                  ; nz
    ret
.no:
    xor  a                  ; z
    ret

; hl: warp table entry
Warp:
    push hl
    ld   a, $0B             ; GAMEPLAY_WORLD
    ld   [wGameplayType], a
    call ApplyMapFadeOutTransitionWithNoise
    pop  hl
    ld   de, $0004
    add  hl, de
    ldi  a, [hl]
    ld   [$D401], a         ; wWarp0MapCategory
    ldi  a, [hl]
    ld   [$D402], a         ; wWarp0Map
    ldi  a, [hl]
    ld   [$D403], a         ; wWarp0Room
    ldi  a, [hl]
    ld   [$D404], a         ; wWarp0DestinationX
    ldh  [hLinkPositionX], a
    ldi  a, [hl]
    ld   [$D405], a         ; wWarp0DestinationY
    ldh  [hLinkPositionY], a
    ldi  a, [hl]
    ld   [$D416], a         ; wWarp0PositionTileIndex
    ld   a, [hl]
    ld   [$DBC8], a         ; wMapEntrancePositionZ: fall in from above at a warp hole
    ld   a, $07
    ld   [wGameplaySub], a
    xor  a
    ld   [wWarpMenu], a
    ld   [wWarpFromHole], a
    scf
    ret

; hl: warp table entry -> no carry when found (keeps bc, de, hl)
WarpFound:
    push de
    push hl
    inc  hl
    ld   e, [hl]
    inc  hl
    ld   d, [hl]
    inc  hl
    ld   a, d
    or   e
    jr   z, .yes
    ld   a, [de]
    and  [hl]
    jr   nz, .yes
    pop  hl
    pop  de
    scf
    ret
.yes:
    pop  hl
    pop  de
    and  a
    ret

; Blinking markers on the warps that were found (sprite slots 0-11 and 14-15; 12-13 are the map's)
DrawWarpMarkers:
    ld   hl, WarpTable
    ld   de, $C000
.loop:
    ld   a, [hl]
    cp   $FF
    ret  z
    call WarpFound
    jr   c, .next
    ldh  a, [hFrameCounter]
    and  $10
    jr   z, .next
    ld   a, e
    cp   $30
    jr   nz, .slotOk
    ld   e, $38
.slotOk:
    cp   $40
    ret  nc
    ld   a, [hl]
    and  $F0
    rra
    add  a, 24
    ld   [de], a
    inc  de
    ld   a, [hl]
    and  $0F
    add  a, a
    add  a, a
    add  a, a
    add  a, 24
    ld   [de], a
    inc  de
    ld   a, $F2
    ld   [de], a
    inc  de
    ld   a, $08             ; VRAM bank 1, palette 0
    ld   [de], a
    inc  de
.next:
    push de
    ld   de, 12
    add  hl, de
    pop  de
    jr   .loop

; End of a map frame
MapBarEnd:
    ld   a, [wGameplaySub]
    cp   $05
    jr   z, .open
    xor  a                  ; the map closes
    ldh  [hBaseScrollY], a
    ldh  [hBaseScrollX], a
    ld   [wMapPage], a
    ld   [wWarpMenu], a
    ret
.open:
    call InWarpMenu
    jr   nz, .bar
    ld   a, CHECKS_ON
    and  a
    ret  z                  ; no bar
.bar:
    call InWarpMenu
    jr   z, .noWarpMenu
    ld   a, [wWarpSel]
    cp   $FF
    call nz, SelectCursor   ; the cursor stays on the selected warp (holding a direction moves it in the game)
    call DrawWarpMarkers
.noWarpMenu:
    ld   a, $F8
    ldh  [hBaseScrollY], a
    ld   a, SCROLL_X
    ldh  [hBaseScrollX], a
    ld   a, $01
    ld   [wBarShifted], a
    ld   b, $08
    ld   d, SHIFT_X
    call ShiftSprites

    ; The bar is set up when row 0 has our attributes (after the map is loaded, it does not)
    ld   a, $01
    ldh  [rVBK], a
    ld   hl, BAR_ROW2
    call WaitVRAM
    ld   a, [hl]
    cp   BAR_ATTR
    jr   z, .ready
    ld   hl, BarGlyphs
    ld   de, $9000
    ld   bc, GLYPH_BYTES
    call CopyVRAM
    ld   hl, MarkerTile
    ld   de, $8F20
    ld   bc, 32
    call CopyVRAM
    ld   hl, BAR_ROW2
    call FillAttrs
    ld   hl, BAR_ROW1
    call FillAttrs
    ld   a, $FF
    ld   [wBarCell], a
.ready:
    xor  a
    ldh  [rVBK], a


    ; A dungeon page: no sprites, drawn once
    ld   a, [wMapPage]
    and  a
    jr   z, .worldPage
    ld   hl, $C000
    ld   b, 40
.hide:
    xor  a
    ld   [hl], a
    ld   a, l
    add  a, 4
    ld   l, a
    dec  b
    jr   nz, .hide
    ld   a, [wPageDirty]
    and  a
    ret  z
    xor  a
    ld   [wPageDirty], a
    jp   DrawPage
.worldPage:

    ld   a, [wCursor]
    ld   hl, wBarCell
    cp   [hl]
    ret  z
    ld   [hl], a

    ; Warp menu: line 1 the selected warp, line 2 empty
    call InWarpMenu
    jr   z, .areaName
    call SelectedEntry
    ld   de, 11
    add  hl, de
    ld   l, [hl]            ; name index
    ld   h, $00
    add  hl, hl
    ld   de, WarpNames
    add  hl, de
    ldi  a, [hl]
    ld   h, [hl]
    ld   l, a
    call CenterLine
    ld   hl, wBarLine
    ld   de, BAR_ROW1
    ld   bc, WIDTH
    call CopyVRAM
    ld   hl, wBarLine
    ld   b, WIDTH
    xor  a
.clearWarp:
    ldi  [hl], a
    dec  b
    jr   nz, .clearWarp
    ld   hl, wBarLine
    ld   de, BAR_ROW2
    ld   bc, WIDTH
    jp   CopyVRAM

.areaName:
    ; A map note on this cell: its 2 lines
    ld   a, NOTES_ON
    and  a
    jr   z, .noNote
    ld   a, [wCursor]
    call NoteInSram
    jr   c, .noNote
    push hl
    ld   b, 2 * NOTE_LINE
.anyChar:
    ldi  a, [hl]
    and  a
    jr   nz, .hasNote
    dec  b
    jr   nz, .anyChar
    pop  hl
    xor  a
    ld   [$4000], a         ; cartridge RAM bank 0 again
    jr   .noNote
.hasNote:
    pop  hl
    push hl
    call NoteLine
    ld   hl, wBarLine
    ld   de, BAR_ROW1
    ld   bc, WIDTH
    call CopyVRAM
    pop  hl
    ld   de, NOTE_LINE
    add  hl, de
    call NoteLine
    xor  a
    ld   [$4000], a
    ld   hl, wBarLine
    ld   de, BAR_ROW2
    ld   bc, WIDTH
    jp   CopyVRAM

.noNote:
    ; A door into a dungeon: the dungeon and its checks
    ld   a, [wCursor]
    ld   c, a
    ld   hl, DungeonDoors
.door:
    ldi  a, [hl]
    cp   $FF
    jr   z, .noDoor
    cp   c
    ld   a, [hl]
    inc  hl
    jr   nz, .door
    push af
    ld   l, a
    ld   h, $00
    add  hl, hl
    ld   de, DoorNames
    add  hl, de
    ldi  a, [hl]
    ld   h, [hl]
    ld   l, a
    call CenterLine
    ld   hl, wBarLine
    ld   de, BAR_ROW1
    ld   bc, WIDTH
    call CopyVRAM
    pop  af
    ld   l, a
    ld   h, $00
    add  hl, hl
    ld   de, ColumnLists
    add  hl, de
    ldi  a, [hl]
    ld   h, [hl]
    ld   l, a
    call CountList
    ld   b, a
    call BuildCountLine
    ld   hl, wBarLine
    ld   de, BAR_ROW2
    ld   bc, WIDTH
    jp   CopyVRAM

.noDoor:
    ; Line 1: the name of the area
    ld   a, [wCursor]
    ld   e, a
    ld   d, $00
    ld   hl, GroupOfCell
    add  hl, de
    ld   a, [hl]
    push af
    ld   l, a
    ld   h, $00
    add  hl, hl
    ld   de, GroupNames
    add  hl, de
    ldi  a, [hl]
    ld   h, [hl]
    ld   l, a
    call CenterLine
    ld   hl, wBarLine
    ld   de, BAR_ROW1
    ld   bc, WIDTH
    call CopyVRAM

    ; Line 2: how many checks are left
    pop  af
    ld   b, a
.checks:
    ld   a, b
    ld   l, a
    ld   h, $00
    add  hl, hl
    ld   de, GroupChecks
    add  hl, de
    ldi  a, [hl]
    ld   h, [hl]
    ld   l, a
    call CountList
    and  a
    jr   z, .empty
    ld   b, a
    call BuildCountLine
    jr   .write
.empty:
    ld   hl, wBarLine
    ld   b, WIDTH
    xor  a
.clear:
    ldi  [hl], a
    dec  b
    jr   nz, .clear
.write:
    ld   hl, wBarLine
    ld   de, BAR_ROW2
    ld   bc, WIDTH
    jp   CopyVRAM

; hl = the note of cell a in cartridge RAM (map notes: bank of the save slot, 30 bytes per cell at $A100).
; Set back cartridge RAM bank 0 afterwards. Carry: no notes for this file (RAM bank 0 already set back).
NoteInSram:
    push af
    ld   a, $0A
    ld   [$0000], a
    ld   a, [$DBA6]         ; wSaveSlot
    and  $03
    inc  a
    ld   [$4000], a
    ; The notes are for this file (header: magic, file name), else there are none
    ld   hl, $A0F0
    ldi  a, [hl]
    cp   $4E
    jr   nz, .invalid
    ld   de, $DB4F          ; wName
    ld   b, 5
.name:
    ld   a, [de]
    cp   [hl]
    jr   nz, .invalid
    inc  de
    inc  hl
    dec  b
    jr   nz, .name
    pop  af
    ld   l, a
    ld   h, $00
    ld   d, h
    ld   e, l
    add  hl, hl
    add  hl, hl
    add  hl, hl
    add  hl, hl             ; * 16
    add  hl, hl             ; * 32
    ld   a, l               ; - 2 * cell = * 30
    sub  e
    ld   l, a
    ld   a, h
    sbc  d
    ld   h, a
    ld   a, l
    sub  e
    ld   l, a
    ld   a, h
    sbc  d
    ld   h, a
    ld   de, $A100
    add  hl, de
    and  a
    ret
.invalid:
    pop  af
    xor  a
    ld   [$4000], a
    scf
    ret

; hl: length, then tiles -> wBarLine, centered
CenterLine:
    push hl
    ld   hl, wBarLine
    ld   b, WIDTH
    xor  a
.clear:
    ldi  [hl], a
    dec  b
    jr   nz, .clear
    pop  hl
    ld   b, [hl]
    inc  hl
    ld   a, WIDTH
    sub  b
    srl  a
    ld   de, wBarLine
    add  a, e
    ld   e, a
    jr   nc, .noCarry
    inc  d
.noCarry:
    ld   a, b
    and  a
    ret  z
.copy:
    ldi  a, [hl]
    ld   [de], a
    inc  de
    dec  b
    jr   nz, .copy
    ret

; hl: 15 note characters (codepoints, 0: none) -> wBarLine, centered
NoteLine:
    push hl
    ld   b, $00             ; length: up to the last character
    ld   c, $00
.length:
    ldi  a, [hl]
    inc  c
    and  a
    jr   z, .empty
    ld   b, c
.empty:
    ld   a, c
    cp   NOTE_LINE
    jr   nz, .length
    ld   hl, wBarLine
    ld   c, WIDTH
    xor  a
.clear:
    ldi  [hl], a
    dec  c
    jr   nz, .clear
    ld   a, WIDTH
    sub  b
    srl  a
    ld   e, a
    ld   d, $00
    ld   hl, wBarLine
    add  hl, de
    ld   d, h
    ld   e, l
    pop  hl
    ld   a, b
    and  a
    ret  z
.copy:
    ldi  a, [hl]
    push hl
    ld   hl, CodepointToTile
    add  a, l
    ld   l, a
    jr   nc, .noCarry
    inc  h
.noCarry:
    ld   a, [hl]
    pop  hl
    ld   [de], a
    inc  de
    dec  b
    jr   nz, .copy
    ret

; hl: a list of checks (count, then address, mask, alternate) -> a: checks in it, c: checks left
CountList:
    ld   b, [hl]
    inc  hl
    ld   c, $00
    ld   a, b
    and  a
    ret  z
    push bc
.count:
    ldi  a, [hl]
    ld   e, a
    ldi  a, [hl]
    ld   d, a               ; de: flag address
    ld   a, [de]
    and  [hl]               ; mask
    jr   nz, .isDone
    inc  hl                 ; alternate address
    ld   a, [hl]
    and  a
    jr   z, .notDone
    push hl
    ld   e, a
    ld   d, $D8
    dec  hl
    ld   a, [de]
    and  [hl]
    pop  hl
    jr   nz, .next
.notDone:
    inc  c
    jr   .next
.isDone:
    inc  hl
.next:
    inc  hl
    dec  b
    jr   nz, .count
    pop  af                 ; a: the count (b pushed), c: left
    ret

; b: checks, c: checks left -> wBarLine: "done/checks", centered
BuildCountLine:
    ld   hl, wBarLine
    ld   d, WIDTH
    xor  a
.clear:
    ldi  [hl], a
    dec  d
    jr   nz, .clear
    ld   a, b
    sub  c
    ld   c, a               ; c: done
    ; length: digits of done + "/" + digits of checks
    ld   d, 3
    cp   10
    jr   c, .short1
    inc  d
.short1:
    ld   a, b
    cp   10
    jr   c, .short2
    inc  d
.short2:
    ld   a, WIDTH
    sub  d
    srl  a
    ld   hl, wBarLine
    add  a, l
    ld   l, a
    jr   nc, .noCarry
    inc  h
.noCarry:
    ld   a, c
    call PutNumber
    ld   a, SLASH
    ldi  [hl], a
    ld   a, b
    ; fall through

; a (0-99) -> hl: its digits
PutNumber:
    cp   10
    jr   c, .units
    ld   e, DIGIT0
.tens:
    inc  e
    sub  10
    cp   10
    jr   nc, .tens
    ld   [hl], e
    inc  hl
.units:
    add  a, DIGIT0
    ldi  [hl], a
    ret

; b: added to Y ($08 down, $F8 up), d: added to X. Sprites at Y 0 are hidden and stay so.
ShiftSprites:
    ld   hl, $C000
    ld   c, 40
.loop:
    ld   a, [hl]
    and  a
    jr   z, .next
    add  a, b
    ld   [hl], a
    inc  hl
    ld   a, [hl]
    add  a, d
    ld   [hl], a
    dec  hl
.next:
    ld   a, l
    add  a, 4
    ld   l, a
    dec  c
    jr   nz, .loop
    ret

; Copy bc bytes from hl to VRAM de while the LCD lets us
CopyVRAM:
.loop:
    ldh  a, [rSTAT]
    and  $02
    jr   nz, .loop
    ldi  a, [hl]
    ld   [de], a
    inc  de
    dec  bc
    ld   a, b
    or   c
    jr   nz, .loop
    ret

; 20 bytes of BAR_ATTR to VRAM hl
FillAttrs:
    ld   b, WIDTH
.loop:
    ldh  a, [rSTAT]
    and  $02
    jr   nz, .loop
    ld   a, BAR_ATTR
    ldi  [hl], a
    dec  b
    jr   nz, .loop
    ret

WaitVRAM:
    ldh  a, [rSTAT]
    and  $02
    jr   nz, WaitVRAM
    ret

"""


DRAW_PAGE_CODE = """
; Draw the page of dungeon [wMapPage]: its name in the bar, its minimap in the middle
DrawPageFar:
    ; the minimap tiles, in VRAM bank 1 after the bar glyphs
    ld   a, $01
    ldh  [rVBK], a
    ld   hl, MinimapTiles
    ld   de, $9000 + MINI_TILE0 * 16
    ld   bc, 19 * 16
    call CopyVRAM
    ; the game builds the minimap of that dungeon (bank 2 LoadMinimap) as if we were in it
    ld   hl, MinimapTrampoline
    ld   de, MINIMAP_RAM
    ld   c, MINIMAP_TRAMPOLINE_SIZE
.copyTrampoline:
    ldi  a, [hl]
    ld   [de], a
    inc  de
    dec  c
    jr   nz, .copyTrampoline
    ldh  a, [$FFF7]         ; hMapId
    push af
    ldh  a, [$FFF6]         ; hMapRoom
    push af
    ld   a, [$DBCC]         ; wHasDungeonMap, wHasDungeonCompass
    ld   b, a
    ld   a, [$DBCD]
    ld   c, a
    push bc
    ld   a, [wMapPage]
    dec  a
    ld   e, a
    ld   d, $00
    ld   hl, PageMapIds
    add  hl, de
    ld   a, [hl]
    ldh  [$FFF7], a
    xor  a
    ldh  [$FFF6], a
    ld   a, e
    call PageFlags
    ldi  a, [hl]
    ld   [$DBCC], a
    ld   a, [hl]
    ld   [$DBCD], a
    ld   a, [$DBAF]         ; LoadMinimap calls a bank 0 routine that comes back to the bank in wCurrentBank
    push af
    ld   a, $02
    ld   [$DBAF], a
    call MINIMAP_RAM
    pop  af
    ld   [$DBAF], a
    pop  bc
    ld   a, b
    ld   [$DBCC], a
    ld   a, c
    ld   [$DBCD], a
    pop  af
    ldh  [$FFF6], a
    pop  af
    ldh  [$FFF7], a

    ; the map area: empty (rows 1-16, columns 2-17)
    ld   a, $01
    ldh  [rVBK], a
    ld   e, BAR_ATTR
    call FillMapArea
    xor  a
    ldh  [rVBK], a
    ld   e, $00
    call FillMapArea
    ; the 8x8 minimap, in the middle
    ld   hl, $D480          ; wDungeonMinimap
    ld   de, $9800 + 5 * 32 + 6
    ld   b, 8
.row:
    ld   c, 8
.cell:
    ld   a, [hl]
    sub  $D0
    cp   $10
    jr   c, .tile
    sub  $ED - $D0 - $10    ; $ED-$EF after $D0-$DF
    cp   $10
    jr   c, .notRoom
    cp   $13
    jr   c, .tile
.notRoom:
    ld   a, $100 - MINI_TILE0 ; not a room: empty
.tile:
    add  a, MINI_TILE0
    push af
.wait:
    ldh  a, [rSTAT]
    and  $02
    jr   nz, .wait
    pop  af
    ld   [de], a
    inc  hl
    inc  de
    dec  c
    jr   nz, .cell
    ld   a, e
    add  a, 32 - 8
    ld   e, a
    jr   nc, .noCarry
    inc  d
.noCarry:
    dec  b
    jr   nz, .row
    ; the bar: the name of the dungeon
    ld   a, [wMapPage]
    dec  a
    ld   l, a
    ld   h, $00
    add  hl, hl
    ld   de, PageNames
    add  hl, de
    ldi  a, [hl]
    ld   h, [hl]
    ld   l, a
    call CenterLine
    ld   hl, wBarLine
    ld   de, BAR_ROW1
    ld   bc, WIDTH
    call CopyVRAM
    ld   hl, wBarLine
    ld   b, WIDTH
    xor  a
.clear:
    ldi  [hl], a
    dec  b
    jr   nz, .clear
    ld   hl, wBarLine
    ld   de, BAR_ROW2
    ld   bc, WIDTH
    jp   CopyVRAM

; e to rows 1-16, columns 2-17 (current VRAM bank)
FillMapArea:
    ld   hl, $9800 + 32 + 2
    ld   c, 16
.row:
    ld   b, 16
.tile:
    ldh  a, [rSTAT]
    and  $02
    jr   nz, .tile
    ld   [hl], e
    inc  hl
    dec  b
    jr   nz, .tile
    ld   a, l
    add  a, 32 - 16
    ld   l, a
    jr   nc, .noCarry
    inc  h
.noCarry:
    dec  c
    jr   nz, .row
    ret

"""


PAGES_CODE = """
wMapPage        := $DEF2

wBarLine        := $DEDA
rSTAT           := $FF41
rVBK            := $FF4F

CopyVRAM:
.loop:
    ldh  a, [rSTAT]
    and  $02
    jr   nz, .loop
    ldi  a, [hl]
    ld   [de], a
    inc  de
    dec  bc
    ld   a, b
    or   c
    jr   nz, .loop
    ret

CenterLine:
    push hl
    ld   hl, wBarLine
    ld   b, WIDTH
    xor  a
.clear:
    ldi  [hl], a
    dec  b
    jr   nz, .clear
    pop  hl
    ld   b, [hl]
    inc  hl
    ld   a, WIDTH
    sub  b
    srl  a
    ld   de, wBarLine
    add  a, e
    ld   e, a
    jr   nc, .noCarry
    inc  d
.noCarry:
    ld   a, b
    and  a
    ret  z
.copy:
    ldi  a, [hl]
    ld   [de], a
    inc  de
    dec  b
    jr   nz, .copy
    ret

PageFlags:
    cp   $08
    jr   nz, .normal
    ld   hl, $DDDA
    ret
.normal:
    ld   l, a
    ld   h, $00
    ld   d, h
    ld   e, l
    add  hl, hl
    add  hl, hl
    add  hl, de
    ld   de, $DB16
    add  hl, de
    ret

"""
