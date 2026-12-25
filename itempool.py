from locations.items import *
from logic.requirements import rupeeCost
import patches.traps


DEFAULT_ITEM_POOL = {
    SWORD: 2,
    FEATHER: 1,
    HOOKSHOT: 1,
    BOW: 1,
    BOMB: 1,
    MAGIC_POWDER: 1,
    MAGIC_ROD: 1,
    OCARINA: 1,
    PEGASUS_BOOTS: 1,
    POWER_BRACELET: 2,
    SHIELD: 2,
    SHOVEL: 1,
    ROOSTER: 1,
    TOADSTOOL: 1,

    TAIL_KEY: 1, SLIME_KEY: 1, ANGLER_KEY: 1, FACE_KEY: 1, BIRD_KEY: 1,
    GOLD_LEAF: 5,

    FLIPPERS: 1,
    BOWWOW: 1,
    SONG1: 1, SONG2: 1, SONG3: 1,

    BLUE_TUNIC: 1, RED_TUNIC: 1,
    MAX_ARROWS_UPGRADE: 1, MAX_BOMBS_UPGRADE: 1, MAX_POWDER_UPGRADE: 1,

    HEART_CONTAINER: 8,
    HEART_PIECE: 12,

    RUPEES_100: 3,
    RUPEES_20: 6,
    RUPEES_200: 3,
    RUPEES_50: 19,

    SEASHELL: 26,
    MEDICINE: 3,
    GEL: 4,
    MESSAGE: 1,

    COMPASS1: 1, COMPASS2: 1, COMPASS3: 1, COMPASS4: 1, COMPASS5: 1, COMPASS6: 1, COMPASS7: 1, COMPASS8: 1, COMPASS0: 1,
    KEY1: 3, KEY2: 5, KEY3: 9, KEY4: 5, KEY5: 3, KEY6: 3, KEY7: 3, KEY8: 7, KEY0: 3,
    MAP1: 1, MAP2: 1, MAP3: 1, MAP4: 1, MAP5: 1, MAP6: 1, MAP7: 1, MAP8: 1, MAP0: 1,
    NIGHTMARE_KEY1: 1, NIGHTMARE_KEY2: 1, NIGHTMARE_KEY3: 1, NIGHTMARE_KEY4: 1, NIGHTMARE_KEY5: 1, NIGHTMARE_KEY6: 1, NIGHTMARE_KEY7: 1, NIGHTMARE_KEY8: 1, NIGHTMARE_KEY0: 1,
    STONE_BEAK1: 1, STONE_BEAK2: 1, STONE_BEAK3: 1, STONE_BEAK4: 1, STONE_BEAK5: 1, STONE_BEAK6: 1, STONE_BEAK7: 1, STONE_BEAK8: 1, STONE_BEAK0: 1,
    
    INSTRUMENT1: 1, INSTRUMENT2: 1, INSTRUMENT3: 1, INSTRUMENT4: 1, INSTRUMENT5: 1, INSTRUMENT6: 1, INSTRUMENT7: 1, INSTRUMENT8: 1,

    TRADING_ITEM_YOSHI_DOLL: 1,
    TRADING_ITEM_RIBBON: 1,
    TRADING_ITEM_DOG_FOOD: 1,
    TRADING_ITEM_BANANAS: 1,
    TRADING_ITEM_STICK: 1,
    TRADING_ITEM_HONEYCOMB: 1,
    TRADING_ITEM_PINEAPPLE: 1,
    TRADING_ITEM_HIBISCUS: 1,
    TRADING_ITEM_LETTER: 1,
    TRADING_ITEM_BROOM: 1,
    TRADING_ITEM_FISHING_HOOK: 1,
    TRADING_ITEM_NECKLACE: 1,
    TRADING_ITEM_SCALE: 1,
    TRADING_ITEM_MAGNIFYING_GLASS: 1,

    "MEDICINE2": 1, "TOADSTOOL2": 1, "RAFT": 1, 
    TAIL_CAVE_OPENED: 1, KEY_CAVERN_OPENED: 1, ANGLER_TUNNEL_OPENED: 1, FACE_SHRINE_OPENED: 1, CASTLE_GATE_OPENED: 1, EAGLE_TOWER_OPENED: 1
}

STATIC_DUNGEON_ITEMS = {
    3: { "D3_BOMBWALL": 1, "D3_GEL_CLEAR": 1, "D3_STALFOS_CLEAR": 1, "D3_ZOLS_CLEAR": 1, "SWITCH3": 1, },
    4: { "D4_BOSS_CLEAR": 1, "D4_PITKEY": 1, "D4_PUZZLE_CLUE": 1, },
    5: { "D5_ZOL_CLEAR": 1, "MS1_KILL": 1, "MS2_KILL": 1, "MS3_KILL": 1, },
    6: { "D6_THREE_WIZROBE_CLEAR": 1, "SWITCH6A": 1, "SWITCH6A_RANGE": 1, "SWITCH6B_MIDRANGE": 1, "SWITCH6B_RANGE": 1, "SWITCH6C": 1, "SWITCH6D": 1, "SWITCH6E": 1, "SWITCH6F": 1, },
    7: { "D7_BALL": 1, "D7_BOSS_CLEAR": 1, "D7_PILLAR": 4, "D7_TOAK_CLEAR": 1, "SWITCH7A": 1, "SWITCH7A_RANGE": 1, "SWITCH7B": 1, "SWITCH7B_RANGE": 1, "SWITCH7C": 1, "SWITCH7C_MIDRANGE": 1, "SWITCH7C_RANGE": 1, },
    8: { "SWITCH8": 1, },
}


def startsWithGoldenLeaves(settings):
    """The "Start with 4 golden leaves" setting (on the maps that have Richard's leaves: the normal overworld)."""
    return settings.goldenleaves and settings.overworld in ("normal", "nodungeons")


def rupeeValue(item, wallets):
    """What a rupee item counts for in the pool's rupees: with wallets, no more than the small wallet holds (the logic
    counts a rupee found before a bigger wallet so: explorer.py)."""
    value = int(item[7:])
    return min(value, WALLET_CAPS[1]) if wallets else value


class ItemPool:
    def __init__(self, logic, settings, rnd, plando):
        self.__pool = {}
        # Rupees kept in the pool, whatever else takes their place: every purchase of the logic (as
        # randomizer.__ensureRupees), plus in Casual what the rupoors take (no farming them back)
        self.__rupee_floor = max(1600, 100 + sum(rupeeCost(req) for location in logic.location_list for target, req in location.connections))
        self.__rupoor_loss = 0
        self.__wallets = bool(settings.wallets)
        self.__setup(logic, settings, rnd)
        self.__fixedSpots(logic, settings)

        if not plando:
            self.__randomizeRupees(settings, rnd)

    def add(self, item, count=1):
        self.__pool[item] = self.__pool.get(item, 0) + count

    def remove(self, item, count=1):
        # Never below 0 (the placer skips such an item: the pool would come out short): what is missing goes as junk
        missing = max(0, count - self.get(item))
        count -= missing
        if count or item in self.__pool:
            self.__pool[item] = self.__pool.get(item, 0) - count
            if self.__pool[item] == 0:
                del self.__pool[item]
        for _ in range(missing):
            self.removeRupee()

    def get(self, item):
        return self.__pool.get(item, 0)

    def removeRupees(self, count):
        for n in range(count):
            self.removeRupee()

    def removeRupee(self):
        # A rupee the floor can spare, else other junk, else a rupee anyway (the casual pool took most of them; path of
        # pain's filler is its bad heart containers)
        rupees = (RUPEES_20, RUPEES_50, RUPEES_100, RUPEES_200, RUPEES_500)
        spare = tuple(item for item in rupees if self.__canTakeRupee(item))
        for item in spare + (ARROWS_10, SINGLE_ARROW, GEL, MESSAGE, BAD_HEART_CONTAINER) + rupees:
            if self.get(item) > 0:
                self.remove(item)
                return
        raise RuntimeError("Wanted to remove more junk from the pool than it has")

    def __rupees(self):
        return sum(rupeeValue(name, self.__wallets) * count for name, count in self.__pool.items() if name.startswith("RUPEES_"))

    def __canTakeRupee(self, item):
        return self.__rupees() - rupeeValue(item, self.__wallets) >= self.__rupee_floor + self.__rupoor_loss

    def __fixedSpots(self, logic, settings):
        """Spots that hold one item only (heart pieces and seashells that are not shuffled...) take it from the pool:
        it has them. A pool counted from the spots (dungeon chain, random overworld) can lack them: junk makes way."""
        need = {}
        for ii in logic.iteminfo_list:
            if ii.forced_item is None and len(ii.getOptions()) == 1:
                need[ii.getOptions()[0]] = need.get(ii.getOptions()[0], 0) + 1
        for item, count in need.items():
            for _ in range(count - self.get(item)):
                if not self.__replaceJunk(settings, item, (MESSAGE, GEL, SINGLE_ARROW, ARROWS_10, MEDICINE, RUPEES_20,
                                                           RUPEES_50, RUPEES_100, BOMB, MAGIC_POWDER)):
                    raise RuntimeError("No room in the item pool for the %s of its fixed spots" % item)

    def __replaceJunk(self, settings, item, order):
        """Put item in the place of the first junk item of order that can go. Rupees stay at their floor or more
        (__init__), seashells at 20 (the mansion), and heart pieces and seashells only go when they are shuffled (else
        their fixed spots need them)."""
        for junk in order:
            if self.get(junk) <= 0:
                continue
            if junk.startswith("RUPEES_") and not self.__canTakeRupee(junk):
                continue
            if junk == SEASHELL and (self.get(SEASHELL) <= 20 or not settings.seashells):
                continue
            if junk == HEART_PIECE and not settings.heartpiece:
                continue
            self.remove(junk)
            self.add(item)
            return True
        return False

    def __setup(self, logic, settings, rnd):
        default_item_pool = DEFAULT_ITEM_POOL
        if settings.overworld == "random":
            default_item_pool = logic.world.map.get_item_pool()
        for item, count in default_item_pool.items():
            self.add(item, count)
        for start_item in (settings.startitem1, settings.startitem2):  # taken from the pool by their fixed spots
            if start_item and settings.overworld in ("normal", "nodungeons"):  # (logic/overworld.py adds them)
                if self.get(start_item) == 0:
                    self.add(start_item)  # for its spot
                else:
                    self.add(RUPEES_20)  # one of them goes to its spot: keep as many items as spots
        if startsWithGoldenLeaves(settings):  # 4 of the 5 leaves are given at the start: rupees in their place
            self.remove(GOLD_LEAF, 4)
            self.add(RUPEES_20, 4)
        lostwoods_hint = getattr(logic.world_setup, "lostwoods_hint", None) if settings.lostwoods else None
        if lostwoods_hint is not None and lostwoods_hint[0] in ('book', 'owl'):
            self.add("LOSTWOODS_HINT")
        if settings.boomerang != 'default' and settings.overworld != "random":
            self.add(BOOMERANG)
        if settings.owlstatues:  # one item per owl statue the world has (9 overworld, 24 dungeon ones in the normal one)
            from locations.owlStatue import OwlStatue
            owls = sum(1 for ii in logic.iteminfo_list if isinstance(ii, OwlStatue))
            if owls:
                self.add(RUPEES_20, owls)

        heart_container_type = HEART_CONTAINER
        if settings.hpmode == 'inverted':
            heart_container_type = BAD_HEART_CONTAINER
        elif settings.hpmode == 'low':
            heart_container_type = HEART_PIECE
        elif settings.hpmode == 'extralow':
            heart_container_type = RUPEES_20
        elif settings.hpmode == '5hit':
            heart_container_type = RUPEES_20
            self.add(RUPEES_20, self.get(HEART_PIECE))
            self.remove(HEART_PIECE, self.get(HEART_PIECE))

        if settings.goal == 'seashells' or (settings.goal == 'mix' and settings.mix_seashells):
            self.remove(SEASHELL, 2)  # (the Seashell Mansion has 1 spot instead of 3)

        if settings.shopsanity != '':
            self.add(RUPEES_20, 16)

        # Pot sanity (logic/pots.py): a filler item for each pot with a check
        fillers = (RUPEES_20, ARROWS_10, RUPEES_50, SINGLE_ARROW)
        for n in range(len(logic.world_setup.pots)):
            self.add(fillers[n % len(fillers)])
        for n in range(len(logic.world_setup.enemies)):  # and for each enemy with a check (logic/enemies.py)
            self.add(fillers[n % len(fillers)])
        for spot in logic.iteminfo_list:  # and the marks of their dungeons' checks (a pot reached once all are)
            if "_POT_CLEAR" in spot.nameId:
                self.add(spot.nameId)

        if settings.itempool == 'casual':
            self.add(SWORD)
            self.add(FLIPPERS)
            self.add(FEATHER)
            self.add(HOOKSHOT)
            self.add(BOW)
            self.add(BOMB)
            self.add(MAGIC_POWDER)
            self.add(MAGIC_ROD)
            self.add(OCARINA)
            self.add(PEGASUS_BOOTS)
            self.add(POWER_BRACELET)
            self.add(SHOVEL)
            self.add(RUPEES_200, 2)
            self.removeRupees(14)

            for n in range(9):
                self.remove(f"MAP{n}")
                self.remove(f"COMPASS{n}")
                self.add(f"KEY{n}")
                self.add(f"NIGHTMARE_KEY{n}")
        elif settings.itempool == 'pain':
            self.add(BAD_HEART_CONTAINER, 12)
            self.remove(BLUE_TUNIC)
            self.removeRupees(7-self.get(MEDICINE))
            self.remove(MEDICINE, self.get(MEDICINE))
            self.remove(HEART_PIECE, 4)
        elif settings.itempool == 'keyup':
            for n in range(9):
                self.remove(f"MAP{n}")
                self.remove(f"COMPASS{n}")
                self.add(f"KEY{n}")
                self.add(f"NIGHTMARE_KEY{n}")
            if settings.owlstatues in ("", "overworld"):
                for n in range(9):
                    self.remove(f"STONE_BEAK{n}")
                    self.add(f"KEY{n}")

        if settings.overworld == "dungeondive":
            self.remove(SWORD)
            self.remove(SHOVEL)
            self.remove(TOADSTOOL)
            self.remove(MAX_ARROWS_UPGRADE)
            self.remove(MAX_BOMBS_UPGRADE)
            self.remove(MAX_POWDER_UPGRADE)
            self.remove(SEASHELL, 26)
            self.remove(TAIL_KEY)
            self.remove(SLIME_KEY)
            self.remove(ANGLER_KEY)
            self.remove(FACE_KEY)
            self.remove(BIRD_KEY)
            self.remove(GOLD_LEAF, 5)
            self.remove(SONG2)
            self.remove(SONG3)
            self.remove(HEART_PIECE, 8)
            self.add(HEART_CONTAINER, 2)
            self.remove(RUPEES_50, 9)
            self.removeRupees(5-self.get(MEDICINE))
            self.remove(MEDICINE, self.get(MEDICINE))
            self.remove(MESSAGE)
            self.remove(BOWWOW)
            self.remove(ROOSTER)
            self.remove(GEL, 2)
            self.remove("MEDICINE2")
            self.remove("TOADSTOOL2")
            self.remove("RAFT")
            self.remove(TAIL_CAVE_OPENED)
            self.remove(KEY_CAVERN_OPENED)
            self.remove(ANGLER_TUNNEL_OPENED)
            self.remove(FACE_SHRINE_OPENED)
            self.remove(CASTLE_GATE_OPENED)
            self.remove(EAGLE_TOWER_OPENED)
            self.remove(TRADING_ITEM_YOSHI_DOLL)
            self.remove(TRADING_ITEM_RIBBON)
            self.remove(TRADING_ITEM_DOG_FOOD)
            self.remove(TRADING_ITEM_BANANAS)
            self.remove(TRADING_ITEM_STICK)
            self.remove(TRADING_ITEM_HONEYCOMB)
            self.remove(TRADING_ITEM_PINEAPPLE)
            self.remove(TRADING_ITEM_HIBISCUS)
            self.remove(TRADING_ITEM_LETTER)
            self.remove(TRADING_ITEM_BROOM)
            self.remove(TRADING_ITEM_FISHING_HOOK)
            self.remove(TRADING_ITEM_NECKLACE)
            self.remove(TRADING_ITEM_SCALE)
            self.remove(TRADING_ITEM_MAGNIFYING_GLASS)
        elif settings.overworld == "alttp":
            self.remove(BLUE_TUNIC)
            self.remove(RED_TUNIC)
            self.remove(TAIL_KEY)
            self.remove(SLIME_KEY)
            self.remove(ANGLER_KEY)
            self.remove(BIRD_KEY)
            self.remove(SLIME_KEY)
            self.remove(FACE_KEY)
            self.remove(BOWWOW)
            self.remove(SONG2)
            self.remove(ROOSTER)
            self.remove(GOLD_LEAF, 5)
            self.remove(HEART_PIECE, 8)
            self.remove("MEDICINE2")
            self.remove("TOADSTOOL2")
            self.remove("RAFT")
            self.remove(TAIL_CAVE_OPENED)
            self.remove(KEY_CAVERN_OPENED)
            self.remove(ANGLER_TUNNEL_OPENED)
            self.remove(FACE_SHRINE_OPENED)
            self.remove(EAGLE_TOWER_OPENED)
            self.remove(SEASHELL, 4)
            self.remove(MEDICINE, 3)
            self.remove(RUPEES_50, 5)
            self.add(RUPEES_200, 1)
            self.add(HAMMER)
            for item_name in {KEY, NIGHTMARE_KEY, MAP, COMPASS, STONE_BEAK}:
                self.remove(f"{item_name}0", self.get(f"{item_name}0"))
            self.remove(TRADING_ITEM_BANANAS)
            self.remove(TRADING_ITEM_STICK)
            self.remove(TRADING_ITEM_PINEAPPLE)
            self.remove(TRADING_ITEM_BROOM)
            self.remove(TRADING_ITEM_FISHING_HOOK)
            self.remove(TRADING_ITEM_NECKLACE)
            self.remove(TRADING_ITEM_SCALE)
            self.remove(TRADING_ITEM_MAGNIFYING_GLASS)
        elif not settings.rooster:
            self.remove(ROOSTER)
            self.add(RUPEES_50)

        if settings.overworld == "nodungeons":
            for n in range(9):
                for item_name in {KEY, NIGHTMARE_KEY, MAP, COMPASS, STONE_BEAK}:
                    self.remove(f"{item_name}{n}", self.get(f"{item_name}{n}"))
            if self.get(BLUE_TUNIC) > 0:
                self.remove(BLUE_TUNIC)
            else:
                self.removeRupee()
            self.remove(RED_TUNIC)
            self.remove(SEASHELL, 3)
            self.removeRupees(29-self.get(MEDICINE))
            self.remove(MEDICINE, self.get(MEDICINE))
            self.remove(GEL, 4)
            self.remove(MESSAGE, 1)
            self.add(RUPEES_500, 3)

        if settings.overworld not in {"dungeonchain", "nodungeons", "random"}:
            for dungeon,items in STATIC_DUNGEON_ITEMS.items():
                for item, qty in items.items():
                    self.add(item, qty)

        if settings.overworld == "dungeonchain":
            self.__pool = {}
            required_item_count = 1  # Start item
            key_counts = {1: 3, 2: 5, 3: 9, 4: 5, 5: 3, 6: 3, 7: 3, 8: 7, 0: 3}
            item_counts = {
                1: 3, 2: 3, 3: 4, 4: 4, 5: 5, 6: 7, 7: 4, 8: 7, 0: 0,
                "shop": 2, "mamu": 1, "trendy": 1, "dream": 2, "chestcave": 1,
            }
            if settings.owlstatues in {'both', 'dungeon'}:
                for idx, count in {1: 3, 2: 3, 3: 3, 4: 1, 5: 2, 6: 3, 7: 3, 8: 3, 0: 3}.items():
                    item_counts[idx] += count
            required_items_per_dungeon = {
                1: {FEATHER: 1, SHIELD: 1, BOMB: 1},
                2: {POWER_BRACELET: 1, FEATHER: 1},
                3: {POWER_BRACELET: 1, PEGASUS_BOOTS: 1},
                4: {SHIELD: 1, FLIPPERS: 1, FEATHER: 1, PEGASUS_BOOTS: 1, BOMB: 1},
                5: {HOOKSHOT: 1, FEATHER: 1, BOMB: 1, POWER_BRACELET: 1, FLIPPERS: 1},
                6: {POWER_BRACELET: 2, BOMB: 1, FEATHER: 1, HOOKSHOT: 1},
                7: {POWER_BRACELET: 1, SHIELD: 2, BOMB: 1, HOOKSHOT: 1},
                8: {MAGIC_ROD: 1, BOMB: 1, FEATHER: 1, POWER_BRACELET: 1, HOOKSHOT: 1},
                0: {POWER_BRACELET: 1, HOOKSHOT: 1},
                "shop": {RUPEES_100: 1, RUPEES_200: 1, RUPEES_500: 1},
                "mamu": {RUPEES_100: 1, RUPEES_200: 1, OCARINA: 1},
                "trendy": {RUPEES_50: 1},
                "dream": {PEGASUS_BOOTS: 1},
                "chestcave": {}
            }
            required_items = {SWORD: 1, BOW if rnd.uniform(0, 100) < 50 else BOOMERANG: 1, MAGIC_POWDER: 1}
            for dungeon in logic.world_setup.dungeon_chain:
                if isinstance(dungeon, int):
                    self.add(f"KEY{dungeon}", key_counts[dungeon])
                    self.add(f"NIGHTMARE_KEY{dungeon}")
                    self.add(f"MAP{dungeon}")
                    self.add(f"COMPASS{dungeon}")
                    self.add(f"STONE_BEAK{dungeon}")
                    if 1 <= dungeon <= 8:
                        self.add(HEART_CONTAINER)
                    if dungeon in STATIC_DUNGEON_ITEMS:
                        for item, qty in STATIC_DUNGEON_ITEMS[dungeon].items():
                            self.add(item, qty)
                if isinstance(dungeon, str) or isinstance(dungeon, int):  # stock dungeon or single room
                    required_item_count += item_counts[dungeon]
                    for item, amount in required_items_per_dungeon[dungeon].items():
                        required_items[item] = max(required_items.get(item, 0), amount)
                else:  # generated dungeon
                    required_item_count += dungeon.get_reward_count()
                    dungeon.get_logic_requirements(required_items)
            for item, amount in required_items.items():
                self.add(item, amount)
                required_item_count -= amount
            major_additions = [SWORD, FEATHER, HOOKSHOT, BOW, BOMB, MAGIC_POWDER, MAGIC_ROD, PEGASUS_BOOTS, POWER_BRACELET, SHIELD, BOOMERANG]
            minor_additions = [BOMB, MAGIC_POWDER, BLUE_TUNIC, RED_TUNIC, MAX_ARROWS_UPGRADE, MAX_BOMBS_UPGRADE, MAX_POWDER_UPGRADE, MEDICINE]
            junk_items = [RUPEES_100, RUPEES_20, RUPEES_50, SEASHELL, GEL, MESSAGE]
            max_counts = {BLUE_TUNIC: 1, RED_TUNIC: 1, MAX_ARROWS_UPGRADE: 1, MAX_BOMBS_UPGRADE: 1, MAX_POWDER_UPGRADE: 1, MEDICINE: 1, SWORD: 2, MESSAGE: 1}
            for n in range(3):
                pick = rnd.choice(major_additions)
                if (pick not in required_items or pick in {SWORD, SHIELD}) and required_item_count > 0:
                    self.add(pick)
                    required_item_count -= 1
                    major_additions.remove(pick)
                    if not major_additions:
                        break
            for n in range(required_item_count // 3):
                pick = rnd.choice(minor_additions)
                if required_item_count > 0 and self.get(pick) < max_counts.get(pick, 999):
                    self.add(pick)
                    required_item_count -= 1

            if required_item_count < 0:  # (randomizer.py tries another chain)
                raise RuntimeError(f"Need more items then I can place... shortage: {required_item_count}")
            while required_item_count > 0:
                pick = rnd.choice(junk_items)
                if required_item_count > 0 and self.get(pick) < max_counts.get(pick, 999):
                    self.add(pick)
                    required_item_count -= 1

        if settings.dungeon_keys == 'removed':
            for n in range(9):
                item_name = f"KEY{n}"
                if item_name in self.__pool:
                    self.add(RUPEES_20, self.__pool[item_name])
                    self.remove(item_name, self.__pool[item_name])
                self.add(item_name, 9)
        if settings.nightmare_keys == 'removed':
            for n in range(9):
                item_name = f"NIGHTMARE_KEY{n}"
                if item_name in self.__pool:
                    self.add(RUPEES_20, self.__pool[item_name])
                    self.remove(item_name, self.__pool[item_name])
                self.add(item_name, 1)
        if settings.dungeon_beaks == 'removed':
            for n in range(9):
                item_name = f"STONE_BEAK{n}"
                if item_name in self.__pool:
                    self.add(RUPEES_20, self.__pool[item_name])
                    self.remove(item_name, self.__pool[item_name])
                self.add(item_name, 1)
        if settings.dungeon_maps == 'removed':
            for n in range(9):
                for item_name in (f"MAP{n}", f"COMPASS{n}"):
                    if item_name in self.__pool:
                        self.add(RUPEES_20, self.__pool[item_name])
                        self.remove(item_name, self.__pool[item_name])

        if settings.keyrings and settings.dungeon_keys != 'removed':
            # One key ring per dungeon holds all its small keys (extra keys of the keyup pool become rupees).
            for n in KEYRING_SIZE:
                item_name = f"KEY{n}"
                count = self.get(item_name)
                if count <= 0:
                    continue
                self.remove(item_name, count)
                self.add(f"KEYRING{n}")
                self.add(RUPEES_20, count - 1)

        if settings.goal == "triforce" or (settings.goal == "mix" and settings.mix_triforce):
            # The goal comes first: other junk, then heart pieces, small rupees and spare seashells
            for n in range(TRIFORCE_PIECES_PLACED):
                if not self.__replaceJunk(settings, TRIFORCE_PIECE, (MESSAGE, GEL, SINGLE_ARROW, ARROWS_10, MEDICINE, HEART_PIECE, RUPEES_20, RUPEES_50, SEASHELL)):
                    raise RuntimeError("Not enough junk items for the 30 triforce pieces with these settings")

        if settings.bosssouls:
            # The 8 boss souls take the place of junk
            for soul in BOSS_SOULS:
                if not self.__replaceJunk(settings, soul, (MESSAGE, SINGLE_ARROW, ARROWS_10, GEL, RUPEES_20, RUPEES_50, SEASHELL, HEART_PIECE)):
                    raise RuntimeError("Not enough junk items for the 8 boss souls with these settings")

        if settings.wallets:
            # The progressive wallets (On starts with the small one) in the place of junk, and some small rupees become
            # 1, 5 and max rupees
            for n in range(2 if settings.wallets == 'on' else 3):
                if not self.__replaceJunk(settings, WALLET, (MESSAGE, GEL, SINGLE_ARROW, ARROWS_10, SEASHELL, RUPEES_20, RUPEES_50, HEART_PIECE)):
                    raise RuntimeError("Not enough junk items for the 3 wallets with these settings")
            for new_item, count in ((RUPEES_1, 2), (RUPEES_5, 2)):
                for n in range(count):
                    if self.get(RUPEES_20) > 0:
                        self.remove(RUPEES_20)
                        self.add(new_item)
            self.__replaceJunk(settings, MAX_RUPEES, (MESSAGE, GEL, SINGLE_ARROW, ARROWS_10, SEASHELL))

        if settings.swords4 and settings.bowwow != 'swordless':
            # The L3 and L4 swords (progressive)
            for n in range(2):
                if not self.__replaceJunk(settings, SWORD, (MESSAGE, GEL, SINGLE_ARROW, ARROWS_10, SEASHELL, RUPEES_20, RUPEES_50, HEART_PIECE)):
                    raise RuntimeError("Not enough junk items for the L3 and L4 swords with these settings")
        if settings.silverarrows:
            if not self.__replaceJunk(settings, SILVER_ARROWS, (MESSAGE, GEL, SINGLE_ARROW, ARROWS_10, SEASHELL, RUPEES_20, RUPEES_50, HEART_PIECE)):
                raise RuntimeError("Not enough junk items for the silver arrows with these settings")

        # Traps: a share of the junk (few 10%, many 25%), as much of it as can go. TRAP_DAMAGE: a harmful trap of an
        # enabled kind (patches/traps.py); a rupoor takes an amount of its level, rolled here (RUPOORS); what a minus drop
        # takes is rolled once it has its spot (patches/traps.py rollMinusDrops)
        trap_junk = (MESSAGE, SINGLE_ARROW, ARROWS_10, GEL, RUPEES_20, RUPEES_50, SEASHELL)
        trap_share = {'few': 0.10, 'many': 0.25}.get(settings.traps, 0)
        trap_count = max(1, round(sum(self.get(junk) for junk in trap_junk) * trap_share)) if trap_share else 0
        kinds = []
        if patches.traps.harmKinds(settings):
            kinds.append(TRAP_DAMAGE)
        if settings.traprupoor != 'off':
            kinds.append(TRAP_RUPEES)
        if settings.trapminus:
            kinds.append(MINUS_DROP)
        amount_names = {amount: name for name, amount in RUPOORS.items()}
        # (Casual: the rupoors take no more than the rupees over the floor, which then grows by them: __canTakeRupee)
        for n in range(trap_count if kinds else 0):
            kind = kinds[n % len(kinds)]
            if kind == TRAP_RUPEES:
                amounts = patches.traps.rupoorAmounts(settings)
                amount = rnd.choice(amounts)
                if settings.logic == 'casual':
                    spare = self.__rupees() - self.__rupee_floor - self.__rupoor_loss
                    if amount > spare:
                        amount = max((a for a in amounts if a <= spare), default=None)
                    if amount is None:
                        if TRAP_DAMAGE not in kinds:
                            break
                        kind = TRAP_DAMAGE
                    else:
                        self.__rupoor_loss += amount
                if kind == TRAP_RUPEES:
                    kind = amount_names[amount]
            if not self.__replaceJunk(settings, kind, trap_junk):
                break

        if settings.bowwow == 'always':
            # Bowwow mode takes a sword from the pool to give as bowwow. So we need to fix that.
            self.add(SWORD)
            self.remove(BOWWOW)
        elif settings.bowwow == 'swordless':
            # Bowwow mode takes a sword from the pool to give as bowwow, we need to remove all swords and Bowwow except for 1
            self.add(RUPEES_20, self.get(BOWWOW) + self.get(SWORD) - 1)
            self.remove(SWORD, self.get(SWORD) - 1)
            self.remove(BOWWOW, self.get(BOWWOW))
            
        if settings.goal == "seashells":
            for n in range(8):
                self.remove("INSTRUMENT%d" % (n + 1))
            self.add(SEASHELL, 8)
            if self.get(SEASHELL) < 20:
                raise RuntimeError("Not enough seashells (" + str(self.get(SEASHELL)) + ") available in itempool")

        if settings.goal == "mix" and settings.mix_seashells and self.get(SEASHELL) < int(settings.mix_seashells):
            raise RuntimeError("Not enough seashells (" + str(self.get(SEASHELL)) + ") available in itempool")

        if heart_container_type != HEART_CONTAINER:
            self.add(heart_container_type, self.get(HEART_CONTAINER))
            self.remove(HEART_CONTAINER, self.get(HEART_CONTAINER))

        if settings.logic == 'casual':
            self.remove("SWITCH7B_RANGE", self.get("SWITCH7B_RANGE"))

    def __randomizeRupees(self, options, rnd):
        # Remove rupees from the item pool and replace them with other items to create more variety
        rupee_item = []
        rupee_item_count = []
        for k, v in self.__pool.items():
            if k in {RUPEES_20, RUPEES_50} and v > 0:
                rupee_item.append(k)
                rupee_item_count.append(v)
        rupee_chests = sum(v for k, v in self.__pool.items() if k.startswith("RUPEES_"))
        if rupee_chests // 5 > sum(rupee_item_count):
            rupee_chests = 5*sum(rupee_item_count)
        for n in range(rupee_chests // 5):
            # (only while the rupees left still pay for everything: __canTakeRupee)
            if not any(self.get(item) > 0 and self.__canTakeRupee(item) for item in rupee_item):
                break
            new_item = rnd.choices((BOMB, SINGLE_ARROW, ARROWS_10, MAGIC_POWDER, MEDICINE), (10, 5, 10, 10, 1))[0]
            while True:
                remove_item = rnd.choices(rupee_item, rupee_item_count)[0]
                if self.get(remove_item) > 0 and self.__canTakeRupee(remove_item):
                    break
            self.add(new_item)
            self.remove(remove_item)

    def toDict(self):
        return self.__pool.copy()
