import patches.enemies
import logic.main
from utils import Error
from locations.items import *
from entranceInfo import ENTRANCE_INFO
from patches import bingo
from patches import maze
import dungeongen.dungeongen


MULTI_CHEST_OPTIONS = [MAGIC_POWDER, BOMB, MEDICINE, RUPEES_50, RUPEES_20, RUPEES_100, RUPEES_200, RUPEES_500, SEASHELL, GEL, ARROWS_10, SINGLE_ARROW]
MULTI_CHEST_WEIGHTS = [20,           20,   20,       50,        50,        20,         10,         5,          5,        20,  10,        10]

# List of all the possible locations where we can place our starting house
start_locations = [
    "phone_d8",
    "rooster_house",
    "writes_phone",
    "castle_phone",
    "photo_house",
    "start_house",
    "prairie_right_phone",
    "banana_seller",
    "prairie_low_phone",
    "animal_phone",
]


class WorldSetup:
    def __init__(self):
        self.entrance_mapping = {k: f"{k}:inside" for k in ENTRANCE_INFO.keys()}
        self.entrance_mapping.update({f"{k}:inside": k for k in ENTRANCE_INFO.keys()})
        self.boss_mapping = list(range(9))
        self.miniboss_mapping = {
            # Main minibosses
            0: "ROLLING_BONES", 1: "HINOX", 2: "DODONGO", 3: "CUE_BALL", 4: "GHOMA", 5: "SMASHER", 6: "GRIM_CREEPER", 7: "BLAINO",
            # Color dungeon needs to be special, as always.
            "c1": "AVALAUNCH", "c2": "GIANT_BUZZ_BLOB",
            # Overworld
            "moblin_cave": "MOBLIN_KING",
            "armos_temple": "ARMOS_KNIGHT",
        }
        self.goal = "vanilla"
        self.goal_count = 8
        self.bingo_goals = None
        self.pots = []  # pot sanity: (room, x, y, index, dungeon) (logic/pots.py, patches/pots.py)
        self.enemies = []  # enemy sanity: (room, order, x, y, index, dungeon, entity) (logic/enemies.py, patches/enemydrops.py)
        self.sign_maze = None
        self.multichest = RUPEES_20
        self.map = None  # Randomly generated map data
        self.dungeon_chain = None
        self.inside_to_outside = True
        self.keep_two_way = True
        self.one_on_one = True
        self.lostwoods_hint = None  # (source, owl text id), see patches.lostwoods.pickHint
        self.enemy_swaps = None  # {dungeon: {enemy: replacement}}, see patches.enemizer.pickDungeonSwaps
        self.shop_prices = None  # {shop room: [price of item 1, price of item 2]}, see patches.shop.pickPrices
        self.medicine_price = None  # Crazy Tracy's (None: hers, 28 or 42), see patches.shop.pickMedicinePrice

    def getEntrancePool(self, settings, connectorsOnly=False):
        entrances = []

        if connectorsOnly:
            if settings.entranceshuffle in {"split", "mixed", "wild", "chaos", "insane", "madness"}:
                entrances = [k for k, v in ENTRANCE_INFO.items() if v.type == "connector"]
            entrances += [f"{k}:inside" for k in entrances]
            return entrances

        if settings.dungeonshuffle and settings.entranceshuffle == "none":
            entrances = [k for k, v in ENTRANCE_INFO.items() if v.type == "dungeon"]
        if settings.entranceshuffle in {"simple", "split", "mixed", "wild", "chaos", "insane", "madness"}:
            types = {"single"}
            if settings.tradequest:
                types.add("trade")
            if settings.shufflejunk:
                types.update(["dummy", "trade"])
            if settings.shuffleannoying:
                types.add("insanity")
            if settings.shufflewater:
                types.add("water")
            if settings.randomstartlocation:
                types.add("start")
            if settings.dungeonshuffle:
                types.add("dungeon")
            if settings.entranceshuffle in {"mixed", "wild", "chaos", "insane", "madness"}:
                types.add("connector")
            entrances = [k for k, v in ENTRANCE_INFO.items() if v.type in types]

        entrances += [f"{k}:inside" for k in entrances]
        return entrances

    def _swapEntrances(self, a, b):
        # Two two two-way entrances to connect disconnecting islands: a and b swap their partners. An entrance that
        # leads to itself (wild mode can pair a door with itself) has no partner to give: it pairs with the other's,
        # and the other leads to itself (every pair stays two-way)
        assert self.keep_two_way
        pa, pb = self.entrance_mapping[a], self.entrance_mapping[b]
        if pa == a and pb == b:
            pairs = [(a, b)]
        elif pa == a:
            pairs = [(a, pb), (b, b)]
        elif pb == b:
            pairs = [(b, pa), (a, a)]
        else:
            pairs = [(a, pb), (b, pa)]
        for x, y in pairs:
            self.entrance_mapping[x] = y
            self.entrance_mapping[y] = x

    def _injectEntrance(self, source, target):
        # Inject an entrance into a chain of entrances with decoupled mode
        assert not self.keep_two_way
        to_source = None
        for k, v in self.entrance_mapping.items():
            if v == source:
                to_source = k
                break
        assert to_source is not None
        temp = self.entrance_mapping[target]
        self.entrance_mapping[target] = source
        self.entrance_mapping[to_source] = temp

    def _addConnectionTowards(self, sources, rnd, target):
        # When no one-on-one requirement is needed, we can simply disconnect
        # one of the doulble connected entrances.
        entrance_to = {}
        for s in sources:
            if self.entrance_mapping[s] not in entrance_to:
                entrance_to[self.entrance_mapping[s]] = []
            entrance_to[self.entrance_mapping[s]].append(s)
        options = []
        for k, v in entrance_to.items():
            if len(v) > 1:
                options += v
        option = rnd.choice(options)
        self.entrance_mapping[option] = target

    def inaccessibleEntrances(self, settings, entrancePool):
        log = logic.main.Logic(settings, world_setup=self)
        return [x for x in entrancePool if log.world.entrances[x].location and log.world.entrances[x].location not in log.location_list]

    def _randomizeEntrances(self, rnd, entrancePool):
        unmappedEntrances = list(entrancePool)

        done = set()
        for entrance in [x for x in entrancePool]:
            if entrance in done:
                continue
            while entrance not in done:
                pick_idx = rnd.randrange(len(unmappedEntrances))
                pick = unmappedEntrances[pick_idx]
                if pick == entrance:
                    if len(unmappedEntrances) < 2:
                        raise Error("Cannot map entrance to itself")
                    continue
                if self.inside_to_outside and entrance.endswith(":inside") == pick.endswith(":inside"):
                    continue
                if self.one_on_one:
                    unmappedEntrances.pop(pick_idx)
                self.entrance_mapping[entrance] = pick
                done.add(entrance)
                if self.keep_two_way:
                    unmappedEntrances.remove(entrance)
                    self.entrance_mapping[pick] = entrance
                    done.add(pick)

    def pickEntrances(self, settings, rnd):
        if settings.overworld in {"random", "dungeonchain", "alttp"}:
            return
        if settings.overworld == "dungeondive":
            self.entrance_mapping = {"d%d" % (n): "d%d:inside" % (n) for n in range(9)}
            self.entrance_mapping.update({"d%d:inside" % (n): "d%d" % (n) for n in range(9)})
        if settings.randomstartlocation and settings.entranceshuffle == "none":
            start_location = start_locations[rnd.randrange(len(start_locations))]
            if start_location != "start_house":
                self.entrance_mapping[start_location] = "start_house:inside"
                self.entrance_mapping["start_house:inside"] = start_location
                self.entrance_mapping["start_house"] = f"{start_location}:inside"
                self.entrance_mapping[f"{start_location}:inside"] = "start_house"

        entrancePool = self.getEntrancePool(settings)
        self._randomizeEntrances(rnd, entrancePool)

        if settings.entranceshuffle == 'split':
            # Shuffle connectors among themselves
            # entrancePool is intentionally overwritten so we're only swapping connectors
            entrancePool = self.getEntrancePool(settings, connectorsOnly=True)
            self._randomizeEntrances(rnd, entrancePool)

        # Make sure all entrances in the pool are accessible
        for _ in range(1000):
            islands = self.inaccessibleEntrances(settings, entrancePool)

            if not islands:
                break

            island = rnd.choice(islands)
            mains = [x for x in entrancePool if x not in islands]
            main = rnd.choice(mains)

            if self.inside_to_outside:
                # a swap of partners keeps the kinds when both doors are of one kind (inside or outside); an injection
                # (main leads to island) needs one of each
                if (island.endswith(":inside") == main.endswith(":inside")) != self.keep_two_way:
                    continue

            if not self.one_on_one:
                self._addConnectionTowards(mains, rnd, island)
            elif self.keep_two_way:
                self._swapEntrances(island, main)
            else:
                self._injectEntrance(island, main)

        if self.inaccessibleEntrances(settings, entrancePool):
            raise Error("Failed to make all entrances accessible after a bunch of retries")
        self._checkEntranceRules()

    def _checkEntranceRules(self):
        if self.inside_to_outside:
            for k, v in self.entrance_mapping.items():
                if k.endswith(":inside"):
                    assert not v.endswith(":inside"), f"inside-to-outside rule violated: {k}->{v}"
                else:
                    assert v.endswith(":inside"), f"inside-to-outside rule violated: {k}->{v}"
        if self.keep_two_way:
            for k, v in self.entrance_mapping.items():
                assert self.entrance_mapping[v] == k, f"keep-two-way rule violated: {k}->{v}"
        if self.one_on_one:
            found = set()
            for k, v in self.entrance_mapping.items():
                assert v not in found, f"one-on-one rule violated: {k}->{v}"
                found.add(v)

    def randomize(self, settings, rnd):
        if settings.boss != "default":
            values = list(range(9))
            if settings.heartcontainers:
                # Color dungeon boss does not drop a heart container so we cannot shuffle him when we
                # have heart container shuffling
                values.remove(8)
            self.boss_mapping = []
            for n in range(8 if settings.heartcontainers else 9):
                value = rnd.choice(values)
                self.boss_mapping.append(value)
                if value in (3, 6) or settings.boss == "shuffle":
                    values.remove(value)
            if settings.heartcontainers:
                self.boss_mapping += [8]
        if settings.miniboss != "default":
            values = [name for name in self.miniboss_mapping.values()]
            for key in self.miniboss_mapping.keys():
                self.miniboss_mapping[key] = rnd.choice(values)
                if settings.miniboss == 'shuffle':
                    values.remove(self.miniboss_mapping[key])

        self.pots = pickPots(settings, rnd)
        self.enemies = pickEnemies(settings, rnd, self.miniboss_mapping, len(self.pots))
        self.goal = settings.goal
        if settings.goal in {"maze"}:
            self.goal = settings.goal
            self.sign_maze = maze.buildMaze(rnd)
        elif settings.goal == "specific":
            if settings.goalcount == 'random':
                self.goal_count = rnd.randint(1, 8)
            else:
                self.goal_count = max(1, int(settings.goalcount))
            instruments = [c for c in "12345678"]
            rnd.shuffle(instruments)
            self.goal = "=" + "".join(instruments[:self.goal_count])
        elif "-" in settings.goal and not settings.goal.startswith("bingo"):
            a, b = settings.goal.split("-")
            if a == "open":
                a = -1
            self.goal = 'instruments'
            self.goal_count = rnd.randint(int(a), int(b))
        elif settings.goal == 'instruments':
            if settings.goalcount == 'random':
                self.goal_count = rnd.randint(-1, 8)
                if self.goal_count < 0:
                    self.goal = 'open'
            else:
                self.goal_count = int(settings.goalcount)
        if self.goal in {"bingo", "bingo-double", "bingo-triple", "bingo-full"} or (self.goal == "mix" and settings.mix_bingo):
            self.bingo_goals = bingo.randomizeGoals(rnd, settings, self.pots, self.enemies)

        if settings.overworld == "dungeonchain":
            self._buildDungeonChain(settings, rnd)

        self.multichest = rnd.choices(MULTI_CHEST_OPTIONS, MULTI_CHEST_WEIGHTS)[0]
        if settings.enemylocks and settings.overworld == "normal":
            import patches.enemizer
            self.enemy_swaps = patches.enemizer.pickDungeonSwaps(rnd, settings)
        if settings.lostwoods and settings.overworld in ("normal", "nodungeons"):
            import patches.lostwoods
            self.lostwoods_hint = patches.lostwoods.pickHint(rnd, settings)

        self.inside_to_outside = settings.entranceshuffle not in {"wild", "insane", "madness"}
        self.keep_two_way = settings.entranceshuffle not in {"chaos", "insane", "madness"}
        self.one_on_one = settings.entranceshuffle not in {"madness"}
        self.pickEntrances(settings, rnd)
        if settings.shopprices and settings.overworld in ("normal", "nodungeons"):
            import patches.shop
            self.shop_prices = patches.shop.pickPrices(rnd, settings.shopprices)
            self.medicine_price = patches.shop.pickMedicinePrice(rnd, settings.shopprices)

    def _buildDungeonChain(self, settings, rnd):
        chainlength = int(settings.dungeonchainlength)
        # Build a chain of 5 dungeons
        self.dungeon_chain = [1, 2, 3, 4, 5, 6, 7, 8]
        if rnd.randrange(0, 100) < 50:  # Reduce the chance D0 is in the chain.
            self.dungeon_chain.append(0)
        rnd.shuffle(self.dungeon_chain)
        self.dungeon_chain = self.dungeon_chain[:chainlength]
        # Check if we randomly replace one of the dungeons with a cavegen
        if rnd.randrange(0, 100) < 80:
            random_dungeon = dungeongen.dungeongen.Generator(rnd)
            random_dungeon.generate()
            dungeongen.dungeongen.dump("cave.svg", random_dungeon)
            self.dungeon_chain[rnd.randint(0, len(self.dungeon_chain) - 2)] = random_dungeon
        # Check if we want a random extra insert.
        if rnd.randrange(0, 100) < 80:
            inserts = ["shop", "mamu", "trendy", "dream", "chestcave"]
            self.dungeon_chain.insert(rnd.randint(1, 4), rnd.choice(inserts))

    def loadFromRom(self, rom):
        import patches.overworld
        if patches.overworld.isNormalOverworld(rom):
            import patches.entrances
            self.entrance_mapping = patches.entrances.readEntrances(rom)
        else:
            self.entrance_mapping = {"d%d" % (n): "d%d:inside" % (n) for n in range(9)}
            self.entrance_mapping.update({"d%d:inside" % (n): "d%d" % (n) for n in range(9)})
        self.boss_mapping = patches.enemies.readBossMapping(rom)
        self.miniboss_mapping = patches.enemies.readMiniBossMapping(rom)
        self.goal = 8 # Better then nothing
        import patches.lostwoods
        self.lostwoods_hint = patches.lostwoods.readHint(rom)
        import patches.pots
        self.pots = patches.pots.readPots(rom)
        import patches.enemydrops
        self.enemies = patches.enemydrops.readEnemies(rom)
        import patches.enemizer
        self.enemy_swaps = patches.enemizer.readSwaps(rom)
        import patches.shop
        self.shop_prices = patches.shop.readPrices(rom)
        self.medicine_price = patches.shop.readMedicinePrice(rom)
        self.dungeon_chain = [0, 1, 2, 3, 4, 5, 6, 7, 8]  # TODO Actually read this from rom


def pickPots(settings, rnd):
    # Pot, bush, rock and tree sanity: which spots hold checks, as (room, x, y, index, dungeon or None, kind). Per room (a
    # dungeon room's pots, an overworld screen's bushes or rocks): rare: one spot in a third of them; common: one in
    # each; many: half of the room's; insanity: all
    from locations.potList import DUNGEON_POTS
    from locations.overworldSpots import overworldSpots
    OVERWORLD_SPOTS = overworldSpots(settings.lostwoods)
    if settings.overworld != "normal":
        return []
    groups = []
    if getattr(settings, "potsanity", ""):
        for room, (dungeon, spots) in sorted(DUNGEON_POTS.items()):
            groups.append((settings.potsanity, [(room, x, y, dungeon, "pot") for x, y in spots]))
    for kind, density in (("bush", getattr(settings, "bushsanity", "")), ("rock", getattr(settings, "rocksanity", ""))):
        if not density:
            continue
        by_room = {}
        for room, x, y, k, near in OVERWORLD_SPOTS:
            if k == kind:
                by_room.setdefault(room, []).append((room, x, y, None, kind))
        for room in sorted(by_room):
            groups.append((density, by_room[room]))
    if getattr(settings, "treesanity", False):
        from locations.overworldTrees import overworldTrees
        groups.append(("insanity", [(room, x, y, None, "tree") for room, x, y, near in overworldTrees(settings.lostwoods)]))
    if getattr(settings, "cavesanity", ""):
        from locations.indoorSpots import INDOOR_SPOTS
        by_room = {}
        for room, x, y, kind, near in INDOOR_SPOTS:
            if room == 0x2A9 and settings.evilshop:  # (Ulrira's house is the shop: patches/evilshop.py)
                continue
            if kind == "bush" and settings.bowwow != "normal":
                continue  # (the cave bushes are $DD objects, which the BowWow modes take away: patches/bowwow.py)
            by_room.setdefault(room, []).append((room, x, y, None, kind))
        for room in sorted(by_room):
            groups.append((settings.cavesanity, by_room[room]))
    picked = []
    for density, spots in groups:
        if density == "rare" and rnd.randrange(3) != 0:
            continue
        count = {"rare": 1, "common": 1, "many": (len(spots) + 1) // 2}.get(density, len(spots))
        for room, x, y, dungeon, kind in sorted(rnd.sample(spots, count)):
            picked.append((room, x, y, len(picked), dungeon, kind))
    return picked


# Enemies that drop a check of their own when killed: none of enemy sanity's (one kill, one item): the Kanalet crow's
# and the Mad Bomber's Golden Leaves (room, entity)
OWN_DROPS = {(0x058, 0x7A), (0x05A, 0x93), (0x1F5, 0x8F)}  # (and the boomerang guy: nobody can defeat him)


def pickEnemies(settings, rnd, miniboss_mapping, start):
    # Enemy sanity: which placed enemies (and minibosses) hold checks, as (room, order, x, y, index, dungeon or None,
    # entity); their indexes follow the pots' (they share the numbering). Per room, as the pots: rare: one enemy in a
    # third of the rooms; common: one in each; many: half of the room's; insanity: all. A miniboss is a room alone.
    density = getattr(settings, "enemysanity", "")
    if not density or settings.overworld != "normal":
        return []
    from locations.enemyList import DUNGEON_ENEMIES, CAVE_ENEMIES, MINIBOSS_WARPS, SIDE_VIEW_ROOMS
    from locations.overworldEnemies import overworldEnemies
    groups = []
    left_out = SIDE_VIEW_ROOMS if settings.bowwow != "normal" else ()  # (BowWow is Link's sword there, and does not go in)
    for room, (dungeon, enemies) in sorted(DUNGEON_ENEMIES.items()):
        if room not in left_out:
            groups.append([(room, order, x, y, dungeon, e) for order, x, y, e in enemies])
    by_room = {}
    for room, order, x, y, e, near in overworldEnemies(settings.lostwoods) + CAVE_ENEMIES:
        if (room, e) in OWN_DROPS or room in left_out:
            continue
        by_room.setdefault(room, []).append((room, order, x, y, None, e))
    for room in sorted(by_room):
        groups.append(by_room[room])
    for target, name in sorted(miniboss_mapping.items(), key=lambda kv: str(kv[0])):
        if name.startswith("NIGHTMARE") or target == "armos_temple":  # (its room drops the Face Key)
            continue
        room = patches.enemies.MINIBOSS_ROOMS[target]
        x, y, e = patches.enemies.MINIBOSS_ENTITIES[name][0]
        dungeon = target + 1 if isinstance(target, int) else (0 if target in ("c1", "c2") else None)
        groups.append([(room, MINIBOSS_WARPS[room], x, y, dungeon, e)])
    picked = []
    for spots in groups:
        if density == "rare" and rnd.randrange(3) != 0:
            continue
        count = {"rare": 1, "common": 1, "many": (len(spots) + 1) // 2}.get(density, len(spots))
        for room, order, x, y, dungeon, e in sorted(rnd.sample(spots, count)):
            picked.append((room, order, x, y, start + len(picked), dungeon, e))
    assert start + len(picked) <= 2048
    return picked
