import argparse
import progress
import random
import zipfile
import os
import binascii
from datetime import datetime
from typing import Optional, List, Dict, Tuple

import explorer
from logic.requirements import rupeeCost
import locations.itemInfo
import logic.main
from locations.items import *
import generator
import spoilerLog
import itempool
import mapgen
import patches.traps
from plan import Plan
import worldSetup
from settings import Settings
from utils import Error


class Randomizer:
    def __init__(self, args: argparse.Namespace, settings: Settings, *, seed: Optional[bytes] = None) -> None:
        self.seed = seed
        self.plan = None
        if self.seed is None:
            self.seed = os.urandom(16)
        self.rnd = random.Random(self.seed)
        if settings.race:
            self.rnd.random()  # Just pull 1 random number so race seeds are different then from normal seeds but still stable.
        if args.plan:
            self.plan = Plan(args.plan)

        small_pools = 0
        for n in range(1000):  # Try the world setup in case entrance randomization generates unsolvable logic
            world_setup = worldSetup.WorldSetup()
            world_setup.randomize(settings, self.rnd)
            if settings.overworld == "random":
                random.seed(self.rnd.getrandbits(64))  # the map generator draws from the global random: same seed, same map
                world_setup.map = mapgen.generate(args.input_filename, 8, 8)
                if world_setup.map is None:
                    continue
            random.setstate(self.rnd.getstate())
            try:
                self.__logic = logic.main.Logic(settings, world_setup=world_setup)
            except (KeyError, RuntimeError) as e:
                if settings.overworld != "random":
                    raise
                # A generated map the logic can't be built for (e.g. a connector cave with only one end placed)
                print("Generated map not usable (%r), trying another one" % (e,))
                continue
            if settings.overworld in ("dungeonchain", "random"):
                # Their item pools come from the chain or the map: one too small for the settings' items, another one
                try:
                    itempool.ItemPool(self.__logic, settings, self.rnd, self.plan != None)
                except RuntimeError as e:
                    small_pools += 1
                    if small_pools > 20:
                        raise
                    print("Item pool too small (%s), trying another one" % (e,))
                    continue
            if settings.overworld == "random" and world_setup.goal == "instruments" and \
                    sum(type(ii).__name__ == "Instrument" for ii in self.__logic.iteminfo_list) < world_setup.goal_count:
                print("Generated map has too few dungeons for the goal, trying another one")
                continue
            if settings.entranceshuffle not in ("split", "mixed", "wild", "chaos", "insane", "madness") or len(self.__logic.iteminfo_list) == sum(itempool.ItemPool(self.__logic, settings, self.rnd, self.plan != None).toDict().values()):
                break

        if self.plan:
            for ii in self.__logic.iteminfo_list:
                item = self.plan.forced_items.get(ii.nameId.upper(), None)
                if isinstance(item, list):
                    ii.OPTIONS = item
                elif item is not None:
                    ii.forced_item = item

        if settings.shopsanity == 'mixed':
            # Each shop item is important-only with 25% chance
            for ii in self.__logic.iteminfo_list:
                if type(ii).__name__ == "ShopItem" and ii.forced_item is None and self.rnd.random() < 0.25:
                    ii.OPTIONS = ii.IMPORTANT_OPTIONS

        if settings.logic == 'nologic':
            item_placer = NoLogicItemPlacer(self.__logic, settings.dungeon_keys, settings.nightmare_keys, settings.dungeon_beaks, settings.dungeon_maps, settings.owlstatues, settings.accessibility, settings.shopsanity)
        elif settings.forwardfactor > 0.0 or settings.overworld in {'dungeonchain'}:
            item_placer = ForwardItemPlacer(self.__logic, settings.forwardfactor, settings.accessibility)
        else:
            item_placer = RandomItemPlacer(self.__logic, settings.dungeon_keys, settings.nightmare_keys, settings.dungeon_beaks, settings.dungeon_maps, settings.owlstatues, settings.accessibility, settings.shopsanity)
        for item, count in self.readItemPool(settings, item_placer).items():
            if count > 0:
                item_placer.addItem(item, count)
        item_placer.run(self.rnd)
        patches.traps.rollMinusDrops(self.__logic.iteminfo_list, settings, self.rnd)

        if args.input_filename != "SKIP_ROM_GENERATION":
            rom = generator.generateRom(args, settings, self.seed, self.__logic, rnd=self.rnd)
            filename = args.output_filename
            if filename is None:
                filename = "LADXR_%s.gbc" % (binascii.hexlify(self.seed).decode("ascii").upper())
            progress.report(97, "Saving the ROM")
            rom.save(filename, name="LADXR")

        if (args.spoilerformat != "none" or args.log_directory) and not settings.race:
            log = spoilerLog.SpoilerLog(settings, args, rom)
            if args.log_directory:
                filename = "LADXR_%s_%s.json" % (datetime.now().strftime("%Y-%m-%d_%H-%M-%S"), log.seed)
                log_path = os.path.join(args.log_directory, filename)
                log.outputJson(log_path)
            if args.spoilerformat != "none":
                log.output(args.spoiler_filename)

    def readItemPool(self, settings: Settings, item_placer: "ItemPlacer") -> Dict[str, int]:
        item_pool = {}
        # Build the item pool to see which items we can randomize.
        item_pool = itempool.ItemPool(self.__logic, settings, self.rnd, self.plan != None).toDict()
        world_setup = self.__logic.world_setup
        if world_setup.bingo_goals is not None and settings.overworld != "normal":
            # Bingo away from the normal overworld: only the goals this world can do (patches/bingo.py NEEDS)
            from patches import bingo
            try:
                world_setup.bingo_goals = bingo.randomizeGoals(self.rnd, settings, world_setup.pots, world_setup.enemies,
                                                               bingo.availability(settings, world_setup, self.__logic, item_pool))
            except RuntimeError as e:
                raise Error(str(e))

        for spot in self.__logic.iteminfo_list:
            if spot.forced_item is not None:
                item_pool[spot.forced_item] = item_pool.get(spot.forced_item, 0) - 1
                spot.item = spot.forced_item
            elif len(spot.getOptions()) == 1:
                # If a spot has no other placement options, just ignore this spot.
                item_pool[spot.getOptions()[0]] -= 1
                spot.item = spot.getOptions()[0]
            else:
                item_placer.addSpot(spot)
                spot.item = None

        if self.plan:
            for item, count in self.plan.item_pool.items():
                item_pool[item] = item_pool.get(item, 0) + count

        # The plandomizer might cause an item pool item to go negative, and we need to correct for that.
        need_to_remove = 0
        for item, count in item_pool.items():
            if count < 0:
                need_to_remove -= count
        for item in (RUPEES_50, RUPEES_20, RUPEES_200, MESSAGE, MEDICINE, GEL, SEASHELL):
            remove = min(need_to_remove, item_pool.get(item, 0))
            if remove:
                item_pool[item] -= remove
                need_to_remove -= remove
        self.__ensureRupees(item_pool, settings)
        return item_pool

    def __ensureRupees(self, item_pool: Dict[str, int], settings: Settings) -> None:
        """Enough rupees in the pool for every purchase of the logic (its BUY requirements), so a seed never needs
        rupee farming, and in Casual for what the rupoors take too: smaller rupees become bigger ones, then junk
        becomes 500 rupees (LoZR)."""
        needed = 100 + sum(rupeeCost(req) for location in self.__logic.location_list for target, req in location.connections)
        if settings.logic == 'casual':
            needed += sum(RUPOORS[item] * count for item, count in item_pool.items() if item in RUPOORS and count > 0)
        # (with wallets a rupee counts for no more than the small wallet holds: itempool.rupeeValue)
        steps = [RUPEES_20, RUPEES_50, RUPEES_100, RUPEES_200, RUPEES_500]

        def total() -> int:
            return sum(itempool.rupeeValue(item, settings.wallets) * count for item, count in item_pool.items() if item.startswith("RUPEES_") and count > 0)
        while total() < needed:
            for small, big in zip(steps, steps[1:]):
                if item_pool.get(small, 0) > 0 and itempool.rupeeValue(big, settings.wallets) > itempool.rupeeValue(small, settings.wallets):
                    item_pool[small] -= 1
                    item_pool[big] = item_pool.get(big, 0) + 1
                    break
            else:
                for junk in (MESSAGE, GEL, SINGLE_ARROW, ARROWS_10):
                    if item_pool.get(junk, 0) > 0:
                        item_pool[junk] -= 1
                        item_pool[RUPEES_500] = item_pool.get(RUPEES_500, 0) + 1
                        break
                else:
                    return  # (no junk left: the logic will find the purchases it cannot afford)


COLLECTED_ITEMS = (SEASHELL, GOLD_LEAF, TRIFORCE_PIECE)  # items that do something only by their count


def collectedNeeds(logic: logic.main.Logic) -> Dict[str, int]:
    """{item: the most of it any requirement counts}, for COLLECTED_ITEMS."""
    from logic.requirements import AND, OR, COUNT
    needs: Dict[str, int] = {}
    def walk(req) -> None:
        if isinstance(req, COUNT):
            if req._COUNT__item in COLLECTED_ITEMS:
                needs[req._COUNT__item] = max(needs.get(req._COUNT__item, 0), req._COUNT__amount)
        elif isinstance(req, (AND, OR)):
            for child in getattr(req, "_%s__children" % type(req).__name__):
                walk(child)
    for location in logic.location_list:
        for target, req in location.connections:
            walk(req)
    return needs


class ItemPlacer:
    def __init__(self, logic: logic.main.Logic, accessibility: str) -> None:
        self._logic = logic
        self._collected_needs = collectedNeeds(logic)
        self._item_pool: Dict[str, int] = {}
        self._spots: List[locations.itemInfo.ItemInfo] = []
        self._accessibility: str = accessibility

    def addItem(self, item: str, count: int = 1) -> None:
        self._item_pool[item] = self._item_pool.get(item, 0) + count

    def removeItem(self, item: str) -> None:
        self._item_pool[item] -= 1
        if self._item_pool[item] == 0:
            del self._item_pool[item]

    def getItemListWithMultiplicity(self) -> List[str]:
        item_list = []
        for item, count in self._item_pool.items():
            item_list += [item for _ in range(count)]
        return item_list

    def addSpot(self, spot: locations.itemInfo.ItemInfo) -> None:
        self._spots.append(spot)

    def removeSpot(self, spot: locations.itemInfo.ItemInfo) -> None:
        self._spots.remove(spot)

    def run(self, rnd: random.Random) -> None:
        raise NotImplementedError()

    def completableWithPool(self, verbose: bool = False) -> bool:
        """With the items still to place (and the placed ones), the goal or every check can be reached."""
        e = explorer.Explorer()
        for item_pool_item, count in self._item_pool.items():
            e.addItem(item_pool_item, count)
        e.visit(self._logic.start)

        if self._accessibility == "goal":
            return self._logic.windfish in e.getAccessableLocations() and self.collectedItemsReachable()
        accessible = set(e.getAccessableLocations())
        missing = [loc for loc in self._logic.check_locations if loc not in accessible]
        if not missing and not self.collectedItemsReachable():
            if verbose:
                print("Not enough reachable spots left for the seashells, leaves or triforce pieces")
            return False
        if missing:
            if verbose:
                for loc in missing:
                    print("Cannot access: ", loc.items, loc)
                    for target, req in loc.connections:
                        print(f"  {target} {req}")
                print("Not all locations are accessible anymore with the full item pool")
            return False
        return True

    def collectedItemsReachable(self) -> bool:
        """Seashells, golden leaves and triforce pieces only count together: the explorer above is simply given the
        ones still to place, and finds what they open (the mansion, Richard, the goal) open. As many as those need must
        be placed, or still fit in empty spots, where they are reachable without them."""
        counted = [item for item in self._collected_needs if self._item_pool.get(item)]
        if not counted:
            return True
        e = explorer.Explorer()
        for item, count in self._item_pool.items():
            if item not in counted:
                e.addItem(item, count)
        e.visit(self._logic.start)
        reachable = [spot for loc in e.getAccessableLocations() for spot in loc.items]
        spots = set(self._spots)
        free = [spot for spot in reachable if spot.item is None and spot in spots]
        for item in counted:
            placed = sum(spot.item == item for spot in reachable)
            wanted = min(self._collected_needs[item] - placed, self._item_pool[item])
            if wanted > 0 and sum(item in spot.getOptions() for spot in free) < wanted:
                return False
        return True

    def hasNewPlacesToExplore(self) -> bool:
        e = explorer.Explorer()
        e.visit(self._logic.start)
        for loc in e.getAccessableLocations():
            for spot in loc.items:
                if spot.item is None:
                    return True
        return False

    def canStillPlaceItemPool(self) -> bool:
        item_pool = self._item_pool.copy()
        spots = self._spots.copy()
        def scoreSpot(s: locations.itemInfo.ItemInfo) -> Tuple[int, int, str]:
            # Spots that take only a few items first (the start item), then dungeon spots, then the rest
            if len(s.getOptions()) < 16:
                return -1, len(s.getOptions()), s.nameId
            if s.location.dungeon is not None:
                return 0, 0, s.nameId
            return len(s.getOptions()), 0, s.nameId
        spots.sort(key=scoreSpot)

        item_spot_count: Dict[str, int] = {}
        for spot in spots:
            for option in spot.getOptions():
                item_spot_count[option] = item_spot_count.get(option, 0) + 1

        item_priority_order = [item for item in item_pool.keys()]
        item_priority_order.sort(key=lambda item: item_spot_count.get(item, 0))

        for spot in spots:
            options = set(spot.getOptions())
            done = False
            for item in item_priority_order:
                if item in options:
                    item_pool[item] -= 1
                    if item_pool[item] == 0:
                        del item_pool[item]
                        item_priority_order.remove(item)
                        # Check if we can stop because all remaining items can be placed everywhere. (performance optimization)
                        if item_priority_order and item_spot_count.get(item_priority_order[0], 0) == len(spots):
                            return True
                    done = True
                    break
            if not done:
                # The greedy pass above can miss a fit that exists (spots that take only a few kinds of items, like
                # shopsanity's important-items shops with keysanity keys): check exactly before giving up.
                return self.__canFitExactly()
        return True

    def __canFitExactly(self) -> bool:
        """Whether every spot can get an item of the pool (a matching of spots to items, with each item's count)."""
        count = dict(self._item_pool)
        spot_options = [[item for item in spot.getOptions() if count.get(item, 0) > 0] for spot in self._spots]
        holders: Dict[str, List[int]] = {item: [] for item in count}  # spots given each item

        def assign(index: int, current: Optional[str], visited: set) -> bool:
            # Give spot `index` an item other than `current`: a free one, or one held by a spot that can switch
            for item in spot_options[index]:
                if item != current and len(holders[item]) < count[item]:
                    holders[item].append(index)
                    return True
            for item in spot_options[index]:
                if item == current or item in visited:
                    continue
                visited.add(item)
                for other in holders[item]:
                    if assign(other, item, visited):
                        holders[item].remove(other)
                        holders[item].append(index)
                        return True
            return False

        # Spots with the fewest options first: most of them then fit without searching
        for index in sorted(range(len(spot_options)), key=lambda i: len(spot_options[i])):
            if not assign(index, None, set()):
                return False
        return True


class RandomItemPlacer(ItemPlacer):
    def __init__(self, logic: logic.main.Logic, dungeon_keys_setting: str, nightmare_keys_setting: str, dungeon_beaks_setting: str, dungeon_maps_setting: str, owl_statue_setting: str, accessibility: str, shopsanity_setting: str = '') -> None:
        super().__init__(logic, accessibility)
        self.dungeon_keys_setting = dungeon_keys_setting
        self.nightmare_keys_setting = nightmare_keys_setting
        self.dungeon_beaks_setting = dungeon_beaks_setting
        self.dungeon_maps_setting = dungeon_maps_setting
        self.owl_statue_setting = owl_statue_setting
        self.shopsanity_setting = shopsanity_setting

    def run(self, rnd: random.Random) -> None:
        assert sum(self._item_pool.values()) == len(self._spots), "%d != %d" % (sum(self._item_pool.values()), len(self._spots))
        if not self.logicStillValid():
            # Can happen with random entrances: the world itself is not completable. Try another world.
            raise Error("World is not completable")

        # Place keys that are restricted to their dungeon first to avoid running out of valid spots
        # The small keys first: a nightmare key or a beak placed first can take the last spot in front of a key door
        groups = []
        if self.dungeon_keys_setting != 'keysanity':
            groups.append([item for item in self.getItemListWithMultiplicity() if item.startswith("KEY")])
        if self.nightmare_keys_setting != 'keysanity':
            groups.append([item for item in self.getItemListWithMultiplicity() if item.startswith("NIGHTMARE_KEY")])
        if self.owl_statue_setting in {'both', 'dungeon'} and self.dungeon_beaks_setting != 'keysanity':
            groups.append([item for item in self.getItemListWithMultiplicity() if item.startswith("STONE_BEAK")])
        dungeon_keys = []
        for group in groups:
            rnd.shuffle(group)
            dungeon_keys += group

        # Then fill the spots that only take a few kinds of items (important-only shop items with shopsanity). Placed at random
        # with everything else, those items are usually gone before a shop spot comes up, and the attempt fails.
        restricted_spots = [spot for spot in self._spots if type(spot).__name__ == "ShopItem" and spot.OPTIONS is getattr(spot, "IMPORTANT_OPTIONS", None)]
        rnd.shuffle(restricted_spots)

        # Then the rupoors, the biggest first: each one found takes rupees the shops need (Casual can't farm them back).
        # Left to the end, only the early spots remain, where any rupoor leaves a shop unaffordable. Then the rupees,
        # the biggest first: the purchases before a weapon to farm with (any, in Casual) need the ones found; left to
        # the end, only spots behind the purchases they pay for remain
        rupoors = sorted((item for item in self.getItemListWithMultiplicity() if item in RUPOORS), key=lambda item: -RUPOORS[item])
        rupoors += sorted((item for item in self.getItemListWithMultiplicity() if item.startswith("RUPEES_")),
                          key=lambda item: -int(item[7:]))

        bail_counter = 0
        total = max(1, sum(self._item_pool.values()))
        while self._item_pool:
            progress.report(10 + 50 * (total - sum(self._item_pool.values())) / total, "Placing items")
            assert sum(self._item_pool.values()) == len(self._spots)
            if dungeon_keys:
                success = self.placeSpecificItem(dungeon_keys[0], rnd) or self.__placeSpecificInAnySpot(dungeon_keys[0], rnd)
                if success:
                    dungeon_keys.pop(0)
            elif rupoors:
                success = self.placeSpecificItem(rupoors[0], rnd) or self.__placeSpecificInAnySpot(rupoors[0], rnd)
                if success:
                    rupoors.pop(0)
            elif restricted_spots:
                if restricted_spots[0] not in self._spots:  # (a rupee or rupoor went there already)
                    restricted_spots.pop(0)
                    continue
                success = self.__placeInSpot(restricted_spots[0], rnd)
                if success:
                    restricted_spots.pop(0)
            else:
                success = self.__placeItem(rnd)
            if not success:
                bail_counter += 1
                if bail_counter > 10:
                    # Random picks keep failing; before throwing the whole world away, try every open spot once.
                    if dungeon_keys or rupoors or restricted_spots or not self.__placeInAnySpot(rnd):
                        raise Error("Failed to place an item for a bunch of retries")
                    bail_counter = 0
            else:
                bail_counter = 0

    def __placeSpecificInAnySpot(self, item: str, rnd: random.Random) -> bool:
        # (a random spot failed: try each one it can go to before giving up)
        spots = [spot for spot in self._spots if item in spot.getOptions()]
        rnd.shuffle(spots)
        for spot in spots:
            spot.item = item
            self.removeItem(item)
            self.removeSpot(spot)
            if self.logicStillValid():
                return True
            spot.item = None
            self.addItem(item)
            self.addSpot(spot)
        return False

    def __placeInAnySpot(self, rnd: random.Random) -> bool:
        spots = self._spots.copy()
        rnd.shuffle(spots)
        for spot in spots:
            if self.__placeInSpot(spot, rnd):
                return True
        return False

    def __placeItem(self, rnd: random.Random) -> bool:
        # Random placement
        spot = rnd.choice(self._spots)
        options = [i for i in spot.getOptions() if i in self._item_pool]
        if not options:
            return False
        item = rnd.choice(options)

        spot.item = item
        self.removeItem(item)
        self.removeSpot(spot)

        if not self.logicStillValid():
            spot.item = None
            self.addItem(item)
            self.addSpot(spot)
            #print("Failed to place:", item)
            return False
        #print("Placed:", item)
        return True

    def __placeInSpot(self, spot: locations.itemInfo.ItemInfo, rnd: random.Random) -> bool:
        options = [i for i in spot.getOptions() if i in self._item_pool]
        if not options:
            return False
        item = rnd.choice(options)

        spot.item = item
        self.removeItem(item)
        self.removeSpot(spot)

        if not self.logicStillValid():
            spot.item = None
            self.addItem(item)
            self.addSpot(spot)
            return False
        return True

    def placeSpecificItem(self, item: str, rnd: random.Random) -> bool:
        # Random placement of a given item
        spot_options = [spot for spot in self._spots if item in spot.getOptions()]
        spot = rnd.choice(spot_options)

        spot.item = item
        self.removeItem(item)
        self.removeSpot(spot)

        if not self.logicStillValid():
            spot.item = None
            self.addItem(item)
            self.addSpot(spot)
            #print("Failed to place:", item)
            return False
        #print("Placed:", item)
        return True

    def logicStillValid(self, verbose: bool = False) -> bool:
        # Check if we still have new places to explore
        if self._spots:
            if not self.hasNewPlacesToExplore():
                if verbose:
                    print("Can no longer find new locations to explore")
                return False

        # Check if we can still place all our items
        if not self.canStillPlaceItemPool():
            if verbose:
                print("Can no longer place our item pool")
            return False

        # Finally, check if the logic still makes everything accessible when we have all the items.
        return self.completableWithPool(verbose)


class NoLogicItemPlacer(RandomItemPlacer):
    """No logic: items go anywhere they are allowed (dungeon keys in their dungeon, shop items in shops...), without
    checking that they can be reached. The seed may not be beatable."""
    def logicStillValid(self, verbose: bool = False) -> bool:
        return self.canStillPlaceItemPool()


class ForwardItemPlacer(ItemPlacer):
    DUNGEON_ITEMS = [
        COMPASS1, COMPASS2, COMPASS3, COMPASS4, COMPASS5, COMPASS6, COMPASS7, COMPASS8, COMPASS0,
        MAP1, MAP2, MAP3, MAP4, MAP5, MAP6, MAP7, MAP8, MAP0,
        STONE_BEAK1, STONE_BEAK2, STONE_BEAK3, STONE_BEAK4, STONE_BEAK5, STONE_BEAK6, STONE_BEAK7, STONE_BEAK8, STONE_BEAK0
    ]

    def __init__(self, logic: logic.main.Logic, forwardfactor: float, accessibility: str, *, verbose: bool = False) -> None:
        super().__init__(logic, accessibility)
        for ii in logic.iteminfo_list:
            ii.weight = 1.0
        self.__forwardfactor = forwardfactor if forwardfactor > 0.0 else 0.5
        self.__start_spots_filled = False
        self.__verbose = verbose

    def run(self, rnd: random.Random) -> None:
        if not self.canStillPlaceItemPool() or not self.completableWithPool():
            # (as RandomItemPlacer: an item with no spot it can go to, e.g. a dungeon's items more than its spots, or
            # a place no item in the pool opens)
            raise Error("World is not completable")
        if sum(self._item_pool.values()) != len(self._spots):
            for k, v in sorted(self._item_pool.items()):
                print(k, v)
        assert sum(self._item_pool.values()) == len(self._spots), "%d != %d" % (sum(self._item_pool.values()), len(self._spots))
        # The shop spots that take only important items first (as RandomItemPlacer), checked as it does: going forward,
        # the important items are used up on the way before the shops open
        restricted_spots = [spot for spot in self._spots if type(spot).__name__ == "ShopItem" and spot.OPTIONS is getattr(spot, "IMPORTANT_OPTIONS", None)]
        rnd.shuffle(restricted_spots)
        for spot in restricted_spots:
            options = sorted(item for item in spot.getOptions() if item in self._item_pool)
            rnd.shuffle(options)
            for item in options:
                spot.item = item
                self.removeItem(item)
                self.removeSpot(spot)
                if self.canStillPlaceItemPool() and self.completableWithPool():
                    break
                spot.item = None
                self.addItem(item)
                self.addSpot(spot)
            else:
                raise Error("Failed to place an item for a bunch of retries")
        bail_counter = 0
        total = max(1, sum(self._item_pool.values()))
        while self._item_pool:
            progress.report(10 + 50 * (total - sum(self._item_pool.values())) / total, "Placing items")
            if not self._placeItem(rnd):
                bail_counter += 1
                if bail_counter > 30:
                    raise Error("Failed to place an item for a bunch of retries")
            else:
                bail_counter = 0

    def _placeItem(self, rnd: random.Random) -> bool:
        e = explorer.Explorer()
        e.visit(self._logic.start)
        if self._accessibility == "goal" and self._logic.windfish in e.getAccessableLocations():
            spots = self._spots
            req_items = []
        else:
            if not self.__start_spots_filled:
                spots = [spot for spot in self._spots if "StartItem" in str(spot)]
                if not spots:
                    self.__start_spots_filled = True
            else:
                spots = [spot for loc in e.getAccessableLocations() for spot in loc.items if spot.item is None]
            req_items = [("KEYRING" + item[3:] if item.startswith("KEY") and item[3:].isdigit() and item not in self._item_pool else item)
                         for item in e.getRequiredItemsForNextLocations()]
            req_items = [item for item in req_items if item in self._item_pool or item == "RUPEES"]
            req_items.sort()
        if not req_items:
            for di in self.DUNGEON_ITEMS:
                if di in self._item_pool:
                    req_items = [item for item in self.DUNGEON_ITEMS if item in self._item_pool]
                    break
        if req_items:
            if "RUPEES" in req_items:
                req_items.remove("RUPEES")
                for rup in [RUPEES_20, RUPEES_50, RUPEES_100, RUPEES_200, RUPEES_500]:
                    if rup in self._item_pool:
                        req_items.append(rup)
        if not req_items:
            req_items = [item for item in sorted(self._item_pool.keys())]

        if self.__verbose:
            print("Locations left: %d Considering now %d for %d items" % (len(self._spots), len(spots), len(req_items)))
        # An item with no spot to spare (traps: they do not go everywhere) takes an open spot of its own now: any other
        # item put there would leave it one spot short
        fits: Dict[str, int] = {}
        for spot in self._spots:
            for option in spot.getOptions():
                fits[option] = fits.get(option, 0) + 1
        tight = [pool_item for pool_item, count in self._item_pool.items() if fits.get(pool_item, 0) <= count]
        tight = [pool_item for pool_item in tight if any(pool_item in spot.getOptions() for spot in spots)]
        if tight:
            req_items = sorted(tight)
        if not self.__start_spots_filled:  # (the start spot first: with an item it takes)
            takes = [item for item in req_items if any(item in spot.getOptions() for spot in spots)]
            req_items = takes or sorted(set(item for spot in spots for item in spot.getOptions() if item in self._item_pool))
            if not req_items:
                return False
        item = self._chooseItem(rnd, req_items)
        spots = [spot for spot in spots if item in spot.getOptions()]
        spots.sort(key=lambda spot: spot.nameId)
        if not spots:
            return False
        spot = rnd.choices(spots, [spot.weight for spot in spots])[0]

        spot.item = item
        if self._accessibility != "goal" or self._logic.windfish not in e.getAccessableLocations():
            # (the last item: no spot left to open, and none needed)
            if len(self._spots) > 1 and e.getRequiredItemsForNextLocations() and not self.hasNewPlacesToExplore():
                spot.item = None
                return False
        self.removeItem(spot.item)
        self.removeSpot(spot)
        if not self.canStillPlaceItemPool():
            self.addItem(spot.item)
            self.addSpot(spot)
            spot.item = None
            return False
        # For each item placed, make all accessible locations less likely to be picked
        for spot in spots:
            if spot.weight > 0.001:
                spot.weight *= self.__forwardfactor
        return True

    def _chooseItem(self, rnd: random.Random, req_items: List[str]) -> str:
        return rnd.choice(req_items)

