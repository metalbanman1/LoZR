"""Which of the extra ROM banks ($40-$FF: patches/freecamera.py expandRom makes the ROM 4 MB) each feature owns.

Each feature keeps its code and data in a bank of its own, so two features never write over each other. The game's
crowded banks ($00, $02, $3E) only get the few bytes that jump there. A new feature takes a free bank from this list.
"""

CAMERA = 0x40           # patches/freecamera.py: the camera's code
CAMERA_MAPS = 0x41      # to CAMERA_MAPS_END - 1: each room's tiles, attributes and objects
CAMERA_MAPS_END = 0x70
CAMERA_ZONES = 0x70     # zones (where the view stops)
CAMERA_ROOM_BG = 0x71   # each room's graphics and colours (the LoZR core)
CAMERA_SHEETS = 0x72    # indoor sprite sheets, and the overworld attribute table at $7800
WARP_LOG = 0x73         # patches/warplog.py: the door log for the tracker
ITEM_NAMES = 0x74       # patches/bank3e.asm/itemnames.asm: the item names of the item messages
GOAL_MIX = 0x75         # patches/bank3e.asm/goalmixcount.asm: the mix and match goal's count
BOSS_SOULS = 0x76       # patches/bank3e.asm/bosssoulcheck.asm: which boss may load
SOLVED_JINGLE = 0x77    # patches/bank3e.asm/solvedjingle.asm: a solved room's jingle (core.py quietSolvedRooms)
CAMERA_TABLES = 0x78    # patches/freecamera.py: tables the camera reads with FarByte (ExitMask $4000, GlideEdge $4100)
TILE_COLORS = 0x79      # patches/tilecolors.py: the colours of checks (pots, bushes, rocks, chests) with the LoZR core
CAMERA_EDGES = 0x7A     # patches/freecamera.py contextEdges: the overworld rooms' edges for an entity pass's borders
BOOTS = 0x7B            # patches/bootsbreak.py
TRAPS = 0x7C            # patches/traps.py
ENEMY_DROPS = 0x7D      # patches/enemydrops.py
POTS = 0x7E             # patches/pots.py (locations/pot.py)
PAUSE_SCREEN = 0x7F     # patches/bank3e.asm/pausescreen.asm: pause screen additions (patches/pausescreen.py)
CAMERA_SPRITES = 0x80   # patches/freecamera.py: the sprite sheets each overworld room and indoor slot needs
CAMERA_ROOM_BG2 = 0x81  # each room's graphics and colours, of the 8th world on (more dungeons)
CAMERA_WORLDS = 0x82    # the dungeons' room layouts, and each indoor room's maps (its first slot)
CAMERA_MARKS = 0x83     # patches/freecamera.py MARK_SRC: check marks in the rooms around, and code that moved out of $40
CAMERA_ACTORS = 0x84    # patches/freecamera.py ACTOR_SRC: which entity gets a slot when many are around
LOST_CHECKS = 0x85      # patches/lostchecks.py: how checks come out of enemies, and items that fall in come back
PICKUPS = 0x86          # patches/pickups.py: the numbers over Link's head as he picks something up
CAMERA_BLENDS = 0x87    # patches/freecamera.py blendSlots: the palette slots neighbouring rooms use for the same things
CAMERA_CUTS = 0x88      # patches/freecamera.py CUT_SRC: what is cut, burnt or blown up in a room next to Link's
CHECKS_LEFT = 0x89      # patches/checksleft.py: each room's checks, which the LoZR core counts for the status bar
TREES = 0x8A            # patches/trees.py: the trees that hold a check
STALFOS = 0x8B          # patches/stalfos.py: evasive stalfos look where they land
SPRITES = 0x8C          # patches/sprites.py: the entity loop without the free camera, room for every entity's sprites
MONKEY = 0x8D           # patches/monkey.py: the beach monkey comes once
CAMERA_IMAGES = 0x90    # to CAMERA_IMAGES_END - 1: each room as the camera remembers it (roomImage), a bank per bank of CAMERA_MAPS
CAMERA_IMAGES_END = CAMERA_IMAGES + CAMERA_MAPS_END - CAMERA_MAPS
# ($8C-$8F and $BF-$FF are free: a new feature takes the next one)

_owned = [CAMERA, *range(CAMERA_MAPS, CAMERA_MAPS_END), CAMERA_ZONES, CAMERA_ROOM_BG, CAMERA_SHEETS, CAMERA_TABLES, TILE_COLORS, CAMERA_EDGES, WARP_LOG, ITEM_NAMES,
          GOAL_MIX, BOSS_SOULS, SOLVED_JINGLE,
          BOOTS, TRAPS, ENEMY_DROPS, POTS, PAUSE_SCREEN, CAMERA_SPRITES, CAMERA_ROOM_BG2, CAMERA_WORLDS,
          CAMERA_MARKS, CAMERA_ACTORS, LOST_CHECKS, PICKUPS, CAMERA_BLENDS, CAMERA_CUTS, CHECKS_LEFT, TREES, STALFOS, SPRITES, MONKEY,
          *range(CAMERA_IMAGES, CAMERA_IMAGES_END)]
assert len(_owned) == len(set(_owned)) and all(0x40 <= b <= 0xFF for b in _owned), "two features share a bank"
