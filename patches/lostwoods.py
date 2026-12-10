"""Lost Woods: room $70 of the Mysterious Woods becomes a + shaped clearing that loops until you walk
a secret route.

Leaving the clearing in any direction brings you back into it, unless the direction is the next step
of a random route. The last step is always up, into room $60. A wrong step starts the route over. At
the start of the route (also after a wrong step), going down leaves the woods normally (to room $80),
so routes never start with down. Once the route is walked the room stays open (bit 6 of its room
status, which is saved): only left (the map edge) still loops.

The rooms around it ($60, $61, $70, $71, $80, $81, $82) use a player-made design (DESIGN below):
the clearing is symmetric (the path is open at the same places on opposite sides), so looping back in
always puts Link on the path. The design also has a sign in $80.

The sign south of the woods (room $80) shows some of the steps, and every correct step plays a sound: a faster,
higher copy of the compass sound, as the game's unused wave sound $1D (see addSound).

The check is done where the game handles getting lost in the Mysterious Woods
(RoomTransitionPrepareHandler, 02:7A6D); that check moved into the stub as well.
"""
import binascii
from assembler import ASM
from roomEditor import RoomEditor
from patches.roomencode import storeRoom
from utils import formatText
import hints

WOODS_ROOM = 0x70
DIRECTION_RIGHT, DIRECTION_LEFT, DIRECTION_UP, DIRECTION_DOWN = 0, 1, 2, 3
ARROW_NAMES = {DIRECTION_RIGHT: "<arrowR>", DIRECTION_LEFT: "<arrowL>", DIRECTION_UP: "<arrowU>", DIRECTION_DOWN: "<arrowD>"}
ARROW_BYTES = {DIRECTION_RIGHT: 0xF3, DIRECTION_LEFT: 0xF2, DIRECTION_UP: 0xF0, DIRECTION_DOWN: 0xF1}
MIN_STEPS, MAX_STEPS = 4, 10
STUB_ADDR = 0x7F00  # bank 2, free (the egg path stub is at $7E00)
PROGRESS = 0xDEB1   # WRAM, next to the map notes variables
SIGN_TEXT_ID = 0x14F  # unused phone text (patches.phone blanks it)
EGG_BOOK_TEXT_IDS = [0x217, 0x218, 0x219, 0x21A]
OVERWORLD_OWL_TEXT_IDS = hints.hint_text_ids[:9]
OWL_NAMES = {  # text id -> where the owl statue is (room)
    0x1B6: "Owl statue outside Write's house ($11)",
    0x1B7: "Owl statue near the Moblin cave ($35)",
    0x1B9: "Owl statue at the slime key ($C6)",
    0x1BA: "Owl statue on the prairie plateau ($A8)",
    0x1BB: "Owl statue at the water in Animal Village ($DA)",
    0x1BC: "Owl statue at the raft game ($5D)",
    0x1BD: "Owl statue in the Armos maze ($8F)",
    0x1BE: "Owl statue in the desert ($CF)",
    0x22D: "Owl statue below Eagle's Tower ($1E)",
}
DIRECTION_NAMES = {DIRECTION_RIGHT: "right", DIRECTION_LEFT: "left", DIRECTION_UP: "up", DIRECTION_DOWN: "down"}

DESIGN = {  # 10 x 8 tiles per room, designed by the player in the room editor
    0x60: [
        0x37, 0x29, 0x2A, 0x90, 0x88, 0x84, 0x84, 0x84, 0x84, 0x84,
        0x37, 0x82, 0x29, 0x2A, 0x87, 0x08, 0x04, 0x04, 0x04, 0x04,
        0x37, 0x29, 0x2A, 0x83, 0x87, 0x44, 0x04, 0x04, 0x04, 0x44,
        0x37, 0x82, 0x29, 0x2A, 0x87, 0x04, 0x08, 0x04, 0x8F, 0x85,
        0x37, 0x90, 0x82, 0x83, 0x87, 0x04, 0x04, 0x04, 0x86, 0x29,
        0x37, 0x29, 0x2A, 0x88, 0x8C, 0x04, 0x04, 0x04, 0x86, 0x82,
        0x37, 0x82, 0x83, 0x87, 0x04, 0x04, 0x04, 0x04, 0x86, 0x90,
        0x31, 0x29, 0x2A, 0x87, 0x04, 0x04, 0x04, 0x04, 0x86, 0x90,
    ],
    0x61: [
        0x84, 0x84, 0x8C, 0x04, 0x04, 0x04, 0x04, 0x86, 0x29, 0x2A,
        0x04, 0x04, 0x04, 0x08, 0x04, 0x04, 0x04, 0x86, 0x82, 0x29,
        0x04, 0x04, 0x04, 0x04, 0x04, 0x04, 0x04, 0x86, 0x29, 0x2A,
        0x85, 0x85, 0x85, 0x8E, 0x04, 0x04, 0x5C, 0x86, 0x82, 0x83,
        0x2A, 0x29, 0x2A, 0x87, 0x44, 0x04, 0x04, 0x8D, 0x84, 0x84,
        0x83, 0x82, 0x83, 0x87, 0x04, 0x04, 0x44, 0x04, 0x04, 0x04,
        0x90, 0x88, 0x84, 0x8C, 0x04, 0x04, 0x04, 0x8F, 0x85, 0x85,
        0x90, 0x87, 0x04, 0x04, 0x04, 0x04, 0x04, 0x86, 0x90, 0x29,
    ],
    0x70: [
        0x90, 0x82, 0x83, 0x87, 0x04, 0x04, 0x04, 0x04, 0x86, 0x90,
        0x90, 0x90, 0x90, 0x87, 0x5C, 0x5C, 0x5C, 0x5C, 0x86, 0x90,
        0x84, 0x84, 0x84, 0x8C, 0x5C, 0x0A, 0x0A, 0x5C, 0x8D, 0x84,
        0x04, 0x04, 0x04, 0x5C, 0x0A, 0x0A, 0x0A, 0x0A, 0x5C, 0x04,
        0x04, 0x04, 0x04, 0x5C, 0x0A, 0x0A, 0x0A, 0x0A, 0x5C, 0x04,
        0x85, 0x85, 0x85, 0x8E, 0x5C, 0x0A, 0x0A, 0x5C, 0x8F, 0x85,
        0x2A, 0x90, 0x90, 0x87, 0x5C, 0x5C, 0x5C, 0x5C, 0x86, 0x29,
        0x83, 0x29, 0x2A, 0x87, 0x04, 0x04, 0x04, 0x04, 0x86, 0x82,
    ],
    0x71: [
        0x90, 0x87, 0x04, 0x04, 0x04, 0x04, 0x04, 0x86, 0x29, 0x2A,
        0x90, 0x87, 0x08, 0x04, 0x04, 0x04, 0x04, 0x86, 0x82, 0x29,
        0x84, 0x8C, 0x04, 0x25, 0x26, 0x25, 0x26, 0x86, 0x29, 0x2A,
        0x04, 0x04, 0x04, 0x27, 0x28, 0x27, 0x28, 0x86, 0x82, 0x29,
        0x04, 0x04, 0x04, 0x20, 0x04, 0x04, 0x25, 0x2A, 0x29, 0x2A,
        0x25, 0x26, 0x20, 0x04, 0xA0, 0x04, 0x27, 0x29, 0x2A, 0x29,
        0x2A, 0x29, 0x26, 0x04, 0x04, 0x04, 0x04, 0x27, 0x29, 0x2A,
        0x29, 0x2A, 0x29, 0x26, 0x25, 0x26, 0x25, 0x26, 0x27, 0x29,
    ],
    0x80: [
        0x8A, 0x82, 0x83, 0x87, 0x04, 0x04, 0x04, 0x04, 0x8D, 0x29,
        0x36, 0x3C, 0x86, 0x87, 0x04, 0xD4, 0x04, 0x0A, 0x25, 0x2A,
        0x0E, 0x37, 0x86, 0x87, 0x04, 0x04, 0x04, 0x0A, 0x27, 0x29,
        0x0E, 0x37, 0x8D, 0x8C, 0x04, 0x04, 0x04, 0x0A, 0x25, 0x2A,
        0x0E, 0x37, 0x25, 0x26, 0x25, 0x26, 0x04, 0x25, 0x2A, 0x29,
        0x0E, 0x37, 0x27, 0x29, 0x2A, 0x28, 0x04, 0x27, 0x29, 0x2A,
        0x0E, 0x37, 0x25, 0x2A, 0x29, 0x26, 0x04, 0x25, 0x2A, 0x29,
        0x0E, 0x37, 0x27, 0x29, 0x2A, 0x28, 0x04, 0x27, 0x29, 0x2A,
    ],
    0x81: [
        0x2A, 0x28, 0x27, 0x28, 0x27, 0x28, 0x27, 0x28, 0x25, 0x2A,
        0x28, 0x3D, 0x2F, 0x2F, 0x3C, 0x52, 0x52, 0x52, 0x27, 0x29,
        0x26, 0x38, 0x0E, 0x0E, 0x37, 0x5B, 0x5B, 0x5B, 0x25, 0x2A,
        0x28, 0x38, 0x0E, 0x0E, 0x33, 0x3C, 0x04, 0x04, 0x27, 0x29,
        0x26, 0x38, 0x0E, 0x0E, 0x0E, 0x37, 0x04, 0x44, 0x25, 0x2A,
        0x28, 0x32, 0x2C, 0x2C, 0xE0, 0x31, 0x04, 0x04, 0x27, 0x29,
        0x26, 0x04, 0x04, 0x04, 0x04, 0x04, 0x04, 0x04, 0x25, 0x2A,
        0x29, 0x26, 0x04, 0x04, 0x04, 0x04, 0x04, 0x04, 0x27, 0x29,
    ],
    0x82: [
        0x29, 0x2A, 0x29, 0x2A, 0x29, 0x2A, 0x29, 0x2A, 0x29, 0x2A,
        0x2A, 0x28, 0x27, 0x28, 0x27, 0x28, 0x27, 0x28, 0x27, 0x28,
        0x28, 0x5C, 0x04, 0x04, 0x55, 0x5A, 0x5A, 0x5A, 0x56, 0x04,
        0x26, 0x5C, 0x04, 0x04, 0x57, 0x59, 0x59, 0x59, 0x58, 0x04,
        0x28, 0x04, 0x04, 0x04, 0x5B, 0xE2, 0x5B, 0xE2, 0x5B, 0x04,
        0x26, 0xE0, 0x3C, 0x04, 0x44, 0x0B, 0x0B, 0x0B, 0x0B, 0x0B,
        0x28, 0xE0, 0x37, 0x5C, 0x5C, 0x5C, 0x5C, 0x04, 0x44, 0x04,
        0x26, 0x04, 0x2E, 0x2F, 0x2F, 0x2F, 0x2F, 0x48, 0x4A, 0x49,
    ],
}
SIGN_ROOM = 0x80                                # the sign just south of the woods (in DESIGN)
SIGN_TEXT = "Beware! The woods ahead play tricks on travelers."


OWL_LOCATIONS = {  # owl text id -> the logic location (logic/overworld.py) the owl statue is in
    0x1B6: "writes_hut_outside", 0x1B7: "graveyard", 0x1B9: "slime_key_area", 0x1BA: "prairie_plateau",
    0x1BB: "animal_village", 0x1BC: "raft_game", 0x1BD: "armos_maze", 0x1BE: "desert", 0x22D: "water_cave_hole",
}
HINT_ITEM = "LOSTWOODS_HINT"  # logic: you have seen the hint


def pickHint(rnd, settings):
    """Where the route is told: (source, owl text id). Picked with the world setup, so the logic knows.
    Always the sign south of the woods, which the logic does not need (it only shows part of the route)."""
    if not settings.lostwoods:
        return None
    return 'sign', None


def readHint(rom):
    """pickHint's result read back from a ROM (for the spoiler log)."""
    if bytes(rom.banks[0x02][0x3A6D:0x3A70]) != bytes([0xCD, STUB_ADDR & 0xFF, STUB_ADDR >> 8]):
        return None
    for text_id in OWL_NAMES:
        if b"Walk this way" in rom.texts[text_id]:
            return 'owl', text_id
    if any(b"Lost in the" in rom.texts[t] for t in EGG_BOOK_TEXT_IDS):
        return 'book', None
    if rom.texts[SIGN_TEXT_ID].startswith(b"The words are"):
        return 'sign', None
    return None


def randomRoute(rnd):
    length = rnd.randint(MIN_STEPS, MAX_STEPS)
    route = [rnd.choice([DIRECTION_RIGHT, DIRECTION_LEFT, DIRECTION_UP])]
    route += [rnd.choice([DIRECTION_RIGHT, DIRECTION_LEFT, DIRECTION_UP, DIRECTION_DOWN]) for _ in range(length - 2)]
    return route + [DIRECTION_UP]


def _arrows(route):
    return " ".join(ARROW_NAMES[d] for d in route)


def _bookText(old, route):
    """The egg book page, with the woods route added at the end."""
    text = bytes(old).rstrip(b"\xff")
    text += b" " * (-len(text) % 16)
    text += b"Lost in the     woods:          "
    for n in range(0, len(route), 8):
        line = b" ".join(bytes([ARROW_BYTES[d]]) for d in route[n:n + 8])
        text += line + b" " * (16 - len(line))
    return text.rstrip(b" ") + b"\xff"


OVERWORLD_TILESETS = 0x2E73  # bank $20: OverworldTilesetsTable, one entry per 2x2 block of rooms
TILESET_MYSTERIOUS_WOODS = 0x20
TILESET_KEEP = 0x0F


def _tilesetIndex(room):
    return ((room >> 2) & 0xF8) | ((room >> 1) & 0x07)


def buildRooms(rom):
    for room, tiles in DESIGN.items():
        storeRoom(rom, room, tiles)
    # Room $80 now uses Mysterious Woods tiles (the raised forest floor). Its 2x2 block ($80, $81, $90,
    # $91) kept the tileset of the previous room, which shows garbage after a warp or loading a save
    # there; load the woods tileset instead (the other 3 rooms only use tiles every tileset has).
    index = OVERWORLD_TILESETS + _tilesetIndex(0x80)
    assert rom.banks[0x20][index] in (TILESET_KEEP, TILESET_MYSTERIOUS_WOODS)
    rom.banks[0x20][index] = TILESET_MYSTERIOUS_WOODS
    re = RoomEditor(rom, WOODS_ROOM)
    re.entities = []   # no enemies in the clearing
    re.store(rom)


SOUND = 0x1D             # WAVE_SFX_UNKNOWN_1D: the game's handlers for it do nothing
SOUND_ADDR = 0x7E80      # bank $1F: free (between LADXR's sound code at $7C00 and $7F80)
WAVE_SFX_TABLE1 = 0x541B  # WaveSfxHandlersTable1/2: (start, next frame) per wave sound, from sound 1
WAVE_SFX_TABLE2 = 0x5461


def addSound(rom):
    """The step sound: the compass sound (wave sound $1B: 7 notes after the first, 6 frames each) an octave higher
    and twice as fast. Uses the compass sound's own helpers in bank $1F."""
    def note(volume, low):
        frequency = 0x700 | low
        higher = 2048 - (2048 - frequency) // 2  # an octave up
        return "db $80, $EA, $%02X, $%02X, $%02X, $03" % (volume, higher & 0xFF, 0xC0 | (higher >> 8))
    lows = [0x62, 0x74, 0x7B, 0xA7]
    labels = {}
    code = ASM("""
    SoundStart:
        call $6379
        ld   hl, Note0
        jp   $62F3
    SoundNext:
        call $7A71          ; DecrementValueAtDE
        ret  nz
        call $7A75          ; IncrementValueAtBC
        cp   $08
        jp   z, $632D
        ld   hl, NoteTable
        call $7A64          ; GetHandlerAddressInTable
        jp   $7A85          ; WriteChannel3AndDE
    NoteTable:
        dw   Note4, Note1, Note5, Note2, Note6, Note3, Note7
    Note0:
        %s
    Note1:
        %s
    Note2:
        %s
    Note3:
        %s
    Note4:
        %s
    Note5:
        %s
    Note6:
        %s
    Note7:
        %s
    """ % tuple([note(0x20, low) for low in lows] + [note(0x60, low) for low in lows]), SOUND_ADDR, labels)
    code = binascii.unhexlify(code)
    start = SOUND_ADDR - 0x4000
    assert all(b == 0 for b in rom.banks[0x1F][start:start + len(code)]), "bank $1F space for the lost woods sound is not free"
    rom.banks[0x1F][start:start + len(code)] = code
    for table, label in ((WAVE_SFX_TABLE1, "SoundStart"), (WAVE_SFX_TABLE2, "SoundNext")):
        entry = table - 0x4000 + (SOUND - 1) * 2
        assert rom.banks[0x1F][entry + 1] == 0x60, "wave sound $%02X is in use" % SOUND
        rom.banks[0x1F][entry] = labels[label] & 0xFF
        rom.banks[0x1F][entry + 1] = labels[label] >> 8


def addLostWoods(rom, rnd, settings, hint):
    """hint: (source, owl text id) from pickHint, picked before the logic."""
    route = randomRoute(rnd)
    addSound(rom)
    # (played at once: wCompassSfxCountdown would be cleared when the next room loads, before it plays)
    sound = "ld a, $%02X\n        ldh [$FFF3], a  ; hWaveSfx" % SOUND
    stub = ASM("""
        ldh  a, [$FFF6]         ; hMapRoom
        cp   $%(room)02X
        jr   nz, notWoods
        ld   a, [$%(status)04X]   ; wOverworldRoomStatus of the woods room
        bit  6, a               ; solved before: the room is open
        jr   z, notSolved
        ld   a, c
        cp   $01                ; left (the map edge): back into the room
        jr   z, stay
        xor  a                  ; z: go on normally
        ret
    notSolved:
        ld   a, [$%(progress)04X]
        ld   e, a
        and  a
        jr   nz, step
        ld   a, c
        cp   $03                ; down at the start: leave the woods
        jr   z, notWoods
    step:
        ld   d, $00
        ld   hl, route
        add  hl, de
        ld   a, c
        cp   [hl]
        jr   nz, wrong
        inc  e
        ld   a, e
        cp   %(length)d
        jr   z, through
        ld   [$%(progress)04X], a
        %(sound)s
        jr   stay
    wrong:
        xor  a
        ld   [$%(progress)04X], a
    stay:
        ld   a, $%(room)02X
        or   a                  ; nz: go to room a (the same room)
        ret
    through:
        ld   hl, $%(status)04X
        set  6, [hl]            ; solved: open for the rest of the game
        %(sound)s
    notWoods:
        xor  a
        ld   [$%(progress)04X], a
        ; The original check: going up past the raccoon gets you lost
        ld   a, [$C10C]         ; wShouldGetLostInMysteriousWoods
        and  a
        ret  z
        ld   a, c
        cp   $02
        jr   z, lost
        xor  a                  ; z: go on normally
        ret
    lost:
        ld   a, $1E             ; JINGLE_FOREST_LOST
        ld   [$C169], a
        ld   a, $63
        or   a
        ret
    route:
        db   %(route)s
    """ % {"room": WOODS_ROOM, "progress": PROGRESS, "status": 0xD800 + WOODS_ROOM, "length": len(route), "sound": sound,
           "route": ", ".join("$%02X" % d for d in route)}, STUB_ADDR)
    stub = binascii.unhexlify(stub)
    start = STUB_ADDR - 0x4000
    assert all(b == 0 for b in rom.banks[0x02][start:start + len(stub)]), "bank 2 space for the lost woods is not free"
    rom.banks[0x02][start:start + len(stub)] = stub

    # 02:7A6D-7A83: the "lost in the Mysterious Woods" check -> the stub; nz: room in a, z: normal room change.
    rom.patch(0x02, 0x3A6D, "FA0CC1A72811" "79FE02200C" "3E1EEA69C1" "3E6321F6FF1809",
              "CD%02X%02X" % (STUB_ADDR & 0xFF, STUB_ADDR >> 8)  # call stub
              + "2812"       # jr z, $7A84 (normal room change)
              + "21F6FF"     # ld hl, hMapRoom
              + "1816",      # jr $7A8D (.setRoom)
              fill_nop=True)

    source, owl_text_id = hint if hint else (None, None)
    if source is not None:
        if source == 'book':
            for text_id in EGG_BOOK_TEXT_IDS:
                rom.texts[text_id] = _bookText(rom.texts[text_id], route)
        elif source == 'owl':
            rom.texts[owl_text_id] = formatText(
                "Hoot! Lost in the woods? Walk this way: " + _arrows(route))
        else:
            shown = [d if rnd.random() < 0.5 else None for d in route]
            if all(d is None for d in shown):
                shown[0] = route[0]
    assert rom.texts[SIGN_TEXT_ID] in (b"", b"\xff"), "text %03X is in use" % SIGN_TEXT_ID
    if source == 'sign':
        rom.texts[SIGN_TEXT_ID] = formatText("The words are faded... " +
                                             " ".join(ARROW_NAMES[d] if d is not None else "?" for d in shown))
    else:
        rom.texts[SIGN_TEXT_ID] = formatText(SIGN_TEXT)
    rom.banks[0x14][0x1118 + SIGN_ROOM] = SIGN_TEXT_ID & 0xFF
    buildRooms(rom)
    return route, source


def spoilerLines(rom):
    """Lines for the spoiler log, read back from the ROM (empty when the Lost Woods are off)."""
    if bytes(rom.banks[0x02][0x3A6D:0x3A70]) != bytes([0xCD, STUB_ADDR & 0xFF, STUB_ADDR >> 8]):
        return []
    stub = bytes(rom.banks[0x02][STUB_ADDR - 0x4000:STUB_ADDR - 0x4000 + 0x100])
    length = stub[stub.index(bytes.fromhex("1C7BFE")) + 3]
    start = stub.index(bytes.fromhex("3E63B7C9")) + 4
    route = list(stub[start:start + length])
    hint = readHint(rom)
    if hint is None:
        audio = bytes([0x3E, SOUND, 0xE0, 0xF3]) in stub  # ld a, SOUND; ldh [hWaveSfx], a
        where = "none (a sound on every correct step)" if audio else "none"
    elif hint[0] == 'sign':
        where = "the faded sign south of the woods ($80); a sound on every correct step"
    elif hint[0] == 'book':
        where = "the library book (with the magnifying lens)"
    else:
        where = OWL_NAMES[hint[1]]
    return ["Lost Woods route: " + ", ".join(DIRECTION_NAMES[d] for d in route),
            "Lost Woods hint: " + where]
