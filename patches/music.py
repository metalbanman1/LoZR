from assembler import ASM
import musicData
import os
from roomEditor import RoomEditor


_LOOPING_MUSIC = (1, 2, 3, 4, 5, 6, 7, 8, 9, 0x0A, 0x0B, 0x0C, 0x0D, 0x0E, 0x11, 0x12, 0x13, 0x14, 0x15, 0x16, 0x17,
                  0x18, 0x19, 0x1C, 0x1D, 0x1F, 0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x2F, 0x31, 0x32, 0x33, 0x37,
                  0x39, 0x3A, 0x3C, 0x3E, 0x40, 0x48, 0x49, 0x4A, 0x4B, 0x4E, 0x50, 0x53, 0x54, 0x55, 0x57, 0x58, 0x59,
                  0x5A, 0x5B, 0x5C, 0x5D, 0x5E, 0x5F, 0x60, 0x61)

_OVERWORLD_MUSIC_REGIONS = [
    [0x00, 0x01, 0x02, 0x10, 0x11, 0x12], # Turtle Rock
    [0x03, 0x04, 0x05, 0x13, 0x14, 0x15], # West Tal Tal Mountains
    [0x06, 0x16], # Mt. Tamaranch
    [0x07, 0x08, 0x09, 0x0A, 0x0B, 0x0C, 0x0D, 0x17 ,0x18, 0x19, 0x1A, 0x1B, 0x1C, 0x1D], # East Tal Tal Mountains
    [0x0E, 0x0F, 0x1E, 0x1F], # Eagle's Tower
    [0x20, 0x21, 0x30, 0x31], # West Goponga Swamp
    [0x22, 0x23, 0x24, 0x25, 0x32, 0x33, 0x34, 0x35], # Goponga Swamp
    [0x26, 0x27, 0x28, 0x29, 0x2A, 0x2B, 0x2C, 0x2D, 0x2E, 0x2F, 0x36, 0x37, 0x38, 0x39, 0x3A, 0x3B, 0x3C, 0x3D, 0x3E, 0x3F], # Tal Tal Heights
    [0x40, 0x41, 0x42, 0x43, 0x50, 0x51, 0x52, 0x53, 0x60, 0x61, 0x62, 0x63, 0x70, 0x71, 0x72, 0x73, 0x80], # Mysterious Woods
    [0x44, 0x45, 0x54, 0x55, 0x64, 0x65, 0x74, 0x75], # Koholint Prairie
    [0x46, 0x47, 0x56, 0x57, 0x66, 0x67, 0x76, 0x77], # Tabahl Wasteland and cemetery
    [0x48, 0x49, 0x4A, 0x4B, 0x58, 0x59, 0x5A, 0x5B, 0x68, 0x69, 0x6A, 0x6B, 0x78, 0x79, 0x7A, 0x7B], # Kanalet Castle
    [0x4C, 0x4D, 0x4E, 0x4F, 0x5C, 0x5D, 0x5E, 0x5F, 0x6C, 0x6D, 0x6E, 0x6F, 0x7C, 0x7D, 0x7E, 0x7F], # Rapids Ride
    [0x81, 0x82, 0x83, 0x84, 0x90, 0x91, 0x92, 0x93, 0x94, 0xA0, 0xA1, 0xA2, 0xA3, 0xB0, 0xB1, 0xB2, 0xB3], # Mabe Village
    [0x85, 0x86, 0x87, 0x95, 0x96, 0x97, 0xA4, 0xA5, 0xA6, 0xA7, 0xB4, 0xB5, 0xB6, 0xB7], # East Mabe Village
    [0x88, 0x89, 0x8A, 0x8B, 0x98, 0x99, 0x9A, 0x9B, 0xA8, 0xA9, 0xAA, 0xAB, 0xB8, 0xB9, 0xBA, 0xBB], # Ukuku Prairie
    [0x8C, 0x8D, 0x8E, 0x8F, 0x9C, 0x9D, 0x9E, 0x9F], # Face Shrine
    [0xAC, 0xAD, 0xAE, 0xAF, 0xBC, 0xBD, 0xBE, 0xBF], # Dream Shrine
    [0xC0, 0xC1, 0xC2, 0xC3, 0xD0, 0xD1, 0xD2, 0xD3], # South of Mabe Village
    [0xE0, 0xE1, 0xE2, 0xE3, 0xE4, 0xE5, 0xF0, 0xF1, 0xF2, 0xF3, 0xF4, 0xF5], # Toronbo Shores
    [0xC4, 0xC5, 0xC6, 0xC7, 0xD4, 0xD5, 0xD6, 0xD7], # Pothole Field
    [0xC8, 0xC9, 0xCA, 0xCB, 0xD8, 0xD9, 0xDA, 0xDB, 0xE6, 0xE7, 0xE8, 0xE9, 0xEA, 0xEB, 0xF6, 0xF7, 0xF8, 0xF9, 0xFA, 0xFB], # Martha's Bay
    [0xCC, 0xCD, 0xDC, 0xDD], # Animal Village
    [0xEC, 0xED, 0xFC, 0xFD], # South of Animal Village
    [0xCE, 0xCF, 0xDE, 0xDF, 0xEE, 0xEF, 0xFE, 0xFF], # Yarna Desert
]

def randomizeMusic(rom, rnd):
    # Randomize overworld
    for region in _OVERWORLD_MUSIC_REGIONS:
        result = rnd.choice(_LOOPING_MUSIC)
        for idx in region:
            rom.banks[0x02][idx] = result
    # Random music in dungeons/caves
    for n in range(0x20):
        rom.banks[0x02][0x100 + n] = rnd.choice(_LOOPING_MUSIC)


# Music pack (an MSU-1 pack, played by the LoZR RetroArch core next to the ROM): per Link's Awakening song, the
# pack's tracks to play (the first the pack has; 100 + n: its "<n>alt" track). Chosen for the user's "cadence" pack
# (Cadence of Hyrule, numbered 1-76: its "track list.txt"). Versions of one song in a pack's "sync set" (the same loop
# point and length, on one timeline: 10/11/12 Cave, 70/71/73 Temple of Brainstorms...) are swapped by the core where
# they are, crossfaded: the 2D rooms (the Pause versions), the caves without enemies, the final boss.
# Songs not listed are the game's own (jingles, the instruments, the Ballad, Marin, the Mambo, Richard's villa).
MSU_SONGS = [
    ((0x01, 0x0D, 0x1A, 0x11, 0x3C, 0x60), (1,)),           # title, file select: Main Menu (Lullaby)
    ((0x05, 0x1D, 0x31), (5,)),                              # the overworld: Overworld (Yarna Desert: MSU_DESERT)
    ((0x06,), (28,)),                                        # Tal Tal Mountains: Gerudo Desert
    ((0x09,), (34,)),                                        # Mysterious Forest: Lost Woods (Peaceful)
    ((0x08,), (19,)),                                        # the rapids: Minigame
    ((0x04,), (16,)),                                        # Mabe Village: Kakariko Village
    ((0x0B,), (64,)),                                        # Animal Village: Deku Village
    ((0x0A, 0x32, 0x37, 0x57), (42,)),                       # houses: Windmill Hut
    ((0x1C, 0x1E, 0x24, 0x53), (42,)),                       # waking up, Dream Shrine: Windmill Hut
    ((0x07, 0x02, 0x3A), (18,)),                             # shops, minigames, the fisherman: Minigame (Peaceful)
    ((0x33, 0x48), (14,)),                                   # Ulrira, the ghost's house, the witch's hut: Fortune Teller's House
    ((0x0C,), (61,)),                                        # fairy fountain: Great Fairy Fountain (Pause)
    ((0x1F,), (52,)),                                        # Southern Face Shrine: Hyrule Castle (Peaceful)
    ((0x13, 0x51), (53,)),                                   # Kanalet Castle: Hyrule Castle
    ((0x26,), (11,)),                                        # caves: Cave (MSU_CAVE_CALM without enemies, MSU_2D in 2D)
    ((0x21,), (12,)),                                        # 2D passages: Cave (Pause) (in a dungeon: its 2D track)
    ((0x14, 0x52), (70,)),                                   # D1 Tail Cave: Temple of Brainstorms (Peaceful)
    ((0x15,), (38,)),                                        # D2 Bottle Grotto: Lost Swamp
    ((0x16,), (22,)),                                        # D3 Key Cavern: Frozen Grotto
    ((0x17,), (35,)),                                        # D4 Angler's Tunnel: Lost Woods
    ((0x4B,), (71,)),                                        # D5 Catfish's Maw: Temple of Brainstorms
    ((0x58,), (48,)),                                        # D6 Face Shrine: Temple of Storms
    ((0x5B,), (67,)),                                        # D7 Eagle's Tower: Gerudo Arena
    ((0x5A,), (45,)),                                        # D8 Turtle Rock: Death Mountain
    ((0x61,), (63,)),                                        # Color Dungeon: The NecroDancer Battle
    ((0x12,), (74,)),                                        # the Wind Fish's Egg: Synthrova Battle
    ((0x19, 0x54, 0x5C), (50,)),                             # bosses (in a dungeon: MSU_DUNGEONS)
    ((0x50,), (25,)),                                        # minibosses (in a dungeon: MSU_DUNGEONS)
    ((0x39, 0x0E, 0x3E), (25,)),                             # the turtle's head, BowWow kidnapped, the Moblin hideout: Wizzroboe Battle
    ((0x5D,), (59,)),                                        # the final boss's intro: Ganon Battle
    ((0x23,), (60,)),                                        # the final boss: Ganon Battle (Organ) (the same set: it takes over)
    ((0x03,), (13,)),                                        # game over: Game Over Shop
    ((0x0F, 0x56), (8,)),                                    # a sword: Key Item Acquired
    ((0x1B, 0x5E, 0x5F), (33,)),                             # an instrument, a boss defeated: Bass Guitar Acquired
    ((0x59, 0x3F), (1,)),                                    # the Wind Fish: Main Menu (Lullaby)
    ((0x3D,), (76,)),                                        # the ending: Overworld (Ending)
]
MSU_ONCE = {0x0F, 0x56, 0x1B, 0x5E, 0x5F, 0x3D}              # songs whose track plays once
MSU_DESERT = (27,)                                          # the overworld in Yarna Desert: Gerudo Desert (Peaceful)
# Per dungeon (D1-D8, the Wind Fish's Egg, the Color Dungeon): its boss, miniboss and 2D room tracks
MSU_DUNGEONS = [
    (50, 40, 73),   # D1: Gleeokenspiel, Gohmaracas, Temple of Brainstorms (Pause)
    (50, 40, 39),   # D2: Lost Swamp (Pause)
    (50, 40, 23),   # D3: Frozen Grotto (Pause)
    (50, 40, 36),   # D4: Lost Woods (Pause)
    (50, 40, 73),   # D5: Temple of Brainstorms (Pause)
    (50, 40, 49),   # D6: Temple of Storms (Pause)
    (50, 40, 68),   # D7: Gerudo Arena (Pause)
    (50, 40, 46),   # D8: Death Mountain (Pause)
    (0, 0, 74),     # the Wind Fish's Egg: Synthrova Battle
    (50, 40, 63),   # the Color Dungeon: The NecroDancer Battle
]
MSU_2D = 12                                                 # 2D rooms outside dungeons: Cave (Pause)
MSU_CAVE_CALM = 10                                          # caves without enemies: Cave (Peaceful)
MSU_BOSS_SONGS = (0x19, 0x54, 0x5C)
MSU_MINIBOSS_SONGS = (0x50,)
MSU_PLACE_SONGS = (0x26, 0x21, 0x14, 0x52, 0x15, 0x16, 0x17, 0x4B, 0x58, 0x5B, 0x5A, 0x61, 0x12)  # 2D rooms: the 2D track
MSU_CAVE_SONGS = (0x26,)                                    # rooms without enemies: the calm track
MSU_TABLE = (0x1B, 0x3E00)                                  # bank, offset: free (the music options don't use it)
MSU_SONG_COUNT = 0x62


# The witch's hut plays the shop's song: with a music pack it plays Ulrira's (its track: the Fortune Teller)
MSU_WITCH_HUT_ROOM = 0xA2      # in MAP_SHOP ($0E)
MSU_WITCH_HUT_STUB = 0x7CEC    # bank 2: free, the end of the wallets' space (patches/wallets.py), before the quick lift's $7D00


def _witchHutSong(rom):
    from assembler import ASM
    stub = ASM("""
        ld   e, a
        ld   d, $00
        ld   hl, $4100 ; HouseMusicTracks
        add  hl, de
        ld   d, [hl]
        cp   $0E ; MAP_SHOP
        ret  nz
        ldh  a, [$FFF6] ; hMapRoom
        cp   $%02X
        ret  nz
        ld   d, $33 ; MUSIC_ULRIRA
        ret
    """ % MSU_WITCH_HUT_ROOM, MSU_WITCH_HUT_STUB)
    start = MSU_WITCH_HUT_STUB - 0x4000
    stub = bytes.fromhex(stub.decode())
    assert all(b == 0 for b in rom.banks[0x02][start:start + len(stub)]), "bank 2 space for the witch's hut song is not free"
    rom.banks[0x02][start:start + len(stub)] = stub
    rom.patch(0x02, 0x018C, "5F16002100411956", ASM("call $%04X" % MSU_WITCH_HUT_STUB), fill_nop=True)


def writeMusicPackTable(rom):
    """The song choices for a music pack, where the LoZR core finds them (by the magic): "LoZRMSU2", then per song 3
    tracks and flags (1: plays once, 2: Yarna Desert's first, 4: its dungeon's boss track first, 8: its miniboss
    track first, 16: in a 2D room the 2D track first, 32: in a room without enemies the calm track first); the
    desert's 3 tracks (and 0); per dungeon (D1-D8, the egg, the Color Dungeon) its boss, miniboss and 2D tracks (and
    0); the 2D track outside dungeons and the calm track (and 0, 0); a bit per room $100-$2FF: no enemies.
    After the enemies are placed (the enemizer)."""
    from patches.enemizer import ENEMIES
    rows = [[0, 0, 0, 0] for _ in range(MSU_SONG_COUNT)]
    for songs, tracks in MSU_SONGS:
        for song in songs:
            rows[song][:len(tracks)] = list(tracks)
            rows[song][3] = (1 if song in MSU_ONCE else 0) | (2 if song in (0x05, 0x1D, 0x31) else 0) \
                | (4 if song in MSU_BOSS_SONGS else 0) | (8 if song in MSU_MINIBOSS_SONGS else 0) \
                | (16 if song in MSU_PLACE_SONGS else 0) | (32 if song in MSU_CAVE_SONGS else 0)
    calm = bytearray(64)
    for room in range(0x100, 0x300):
        try:
            entities = RoomEditor(rom, room).entities
        except IndexError:  # (indoor B has fewer rooms)
            continue
        if not any(e in ENEMIES for x, y, e in entities):
            calm[(room - 0x100) >> 3] |= 1 << (room & 7)
    _witchHutSong(rom)
    data = b"LoZRMSU2" + bytes(b for row in rows for b in row) + bytes((list(MSU_DESERT) + [0, 0, 0])[:3] + [0])
    data += bytes(b for d in MSU_DUNGEONS for b in (*d, 0)) + bytes([MSU_2D, MSU_CAVE_CALM, 0, 0]) + bytes(calm)
    assert len(data) == 512
    bank, offset = MSU_TABLE
    assert all(b == 0 for b in rom.banks[bank][offset:offset + len(data)]), "music pack table: the space is not free"
    rom.banks[bank][offset:offset + len(data)] = data


def noMusic(rom):
    rom.patch(0x1B, 0x001E, ASM("ld hl, $D368\nldi a, [hl]"), ASM("xor a"), fill_nop=True)
    rom.patch(0x1E, 0x001E, ASM("ld hl, $D368\nldi a, [hl]"), ASM("xor a"), fill_nop=True)

def shiftedMusic(rom):
    for n in range(18 * 4 + 2):
        freq = rom.banks[0x1B][0x09C2 + n * 2] | (rom.banks[0x1B][0x09C3 + n * 2] << 8)
        freq = max(0x20, min(int((freq - 8) * 0.95), 0x7FF))
        rom.banks[0x1B][0x09C2 + n * 2] = freq & 0xFF
        rom.banks[0x1B][0x09C3 + n * 2] = (freq >> 8) & 0xFF

        freq = rom.banks[0x1E][0x09BF + n * 2] | (rom.banks[0x1E][0x09C0 + n * 2] << 8)
        freq = max(0x20, min(int((freq - 8) * 0.95), 0x7FF))
        rom.banks[0x1E][0x09BF + n * 2] = freq & 0xFF
        rom.banks[0x1E][0x09C0 + n * 2] = (freq >> 8) & 0xFF

def importMusic(rom, rnd, music_directory):
    """Puts the songs of a music directory in random spots of their kind. Song sizes differ, so an order can need more
    room than a bank has: then another order is tried (LoZR)."""
    directory = os.path.join(os.path.dirname(__file__), "..", "music", music_directory)
    banks = {bank: bytes(rom.banks[bank]) for bank in (0x1B, 0x1E)}
    for attempt in range(20):
        try:
            _importMusicOnce(rom, rnd, directory)
            return
        except (RuntimeError, AssertionError, TypeError) as e:
            # Not enough room, or (rarely) the shared song data of one order trips the storing code
            if attempt == 19 or (isinstance(e, RuntimeError) and "Not enough space for song data" not in str(e)):
                raise
            print("Music does not fit (%r), trying another order" % e)
            for bank, data in banks.items():
                rom.banks[bank][:] = data


def _importMusicOnce(rom, rnd, directory):
    song_files = sorted(os.listdir(directory))
    rnd.shuffle(song_files)
    songs_a = musicData.MusicData(rom, 0x1B, 0x0077, 0x30)
    songs_b = musicData.MusicData(rom, 0x1E, 0x007F, 0x40)

    song_spots = {
        "dungeon": [
            (songs_b, 0x03, "D1"),
            (songs_b, 0x04, "D2"),
            (songs_b, 0x05, "D3"),
            (songs_b, 0x06, "D4"),
            (songs_b, 0x2A, "D5"),
            (songs_b, 0x37, "D6"),
            (songs_b, 0x3A, "D7"),
            (songs_b, 0x39, "D8"),
            (songs_a, 0x20, "D0"),
        ],
        "town": [
            (songs_a, 0x03, "Mabe"),
            (songs_a, 0x0A, "Animal"),
            (songs_a, 0x11, "MrWriteHouse"),
            (songs_a, 0x12, "Ulrira"),
            (songs_a, 0x16, "ChristineHouse"),
            (songs_a, 0x1F, "RichardHouse"),
        ],
        "overworld": [
            (songs_a, 0x04, "Overworld"),
            (songs_a, 0x05, "TalTalRange"),
            (songs_a, 0x07, "RaftRideRapids"),
            (songs_a, 0x08, "MysteriousForest"),
        ],
        "battle": [
            (songs_a, 0x1D, "MoblinHideout"),
            (songs_b, 0x08, "Boss"),
            (songs_b, 0x12, "FinalBoss"),
            (songs_b, 0x2F, "Miniboss"),
        ],
    }

    for song_file in song_files:
        importer = musicData.LADXMImporter()
        importer.load_ladxm(os.path.join(directory, song_file))
        importer.optimize()
        song = importer.to_song()
        if song_file == "town_1a.ladxm":
            song.dump()
        song_type, _, _ = song_file.partition("_")
        if song_type in song_spots and song_spots[song_type]:
            list_idx = rnd.randrange(0, len(song_spots[song_type]))
            songs, idx, name = song_spots[song_type].pop(list_idx)
            print(f"Replaced song {name} with {song_file}")
            songs.songs[idx] = song
        else:
            print(f"??? {song_type}")

    # TMP hack to save some space until we can compress song data better
    for n in range(6):  # Make all egg open songs the same
        songs_b.songs[0x20 + n] = songs_b.songs[0x26]
    songs_b.songs[0x3F] = songs_b.songs[0x00]
    # investigate Data_01E_41AF for some more space?

    songs_a.store(rom)
    songs_b.store(rom)