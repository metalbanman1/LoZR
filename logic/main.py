from . import overworld
from . import dungeon1
from . import dungeon2
from . import dungeon3
from . import dungeon4
from . import dungeon5
from . import dungeon6
from . import dungeon7
from . import dungeon8
from . import dungeonColor
from . import dungeonChain
from . import pots
from . import enemies
from .requirements import AND, OR, COUNT, COUNTS, FOUND, RequirementsSettings
from .location import Location
from locations.items import *
from locations.keyLocation import KeyLocation
import worldSetup
import itempool
import mapgen


class Logic:
    def __init__(self, configuration_options, *, world_setup, requirements_settings=None):
        self.world_setup = world_setup

        if requirements_settings == None:
            requirements_settings = RequirementsSettings(configuration_options)

        r = requirements_settings
        self.requirements_settings = requirements_settings

        def _dr(dungeon):  # requirements for one dungeon (enemy item locks, patches/enemizer.py)
            import patches.enemizer
            return patches.enemizer.dungeonRequirements(r, getattr(world_setup, "enemy_swaps", None), dungeon)

        if configuration_options.overworld == "dungeondive":
            world = overworld.DungeonDiveOverworld(configuration_options, r)
        elif configuration_options.overworld == "random":
            world = mapgen.LogicGenerator(configuration_options, world_setup, r, world_setup.map)
        elif configuration_options.overworld == "dungeonchain":
            world = overworld.DungeonChain(configuration_options, r)
        elif configuration_options.overworld == "alttp":
            world = overworld.ALttP(configuration_options, world_setup, r)
        else:
            world = overworld.World(configuration_options, world_setup, r)

        if configuration_options.overworld == "nodungeons":
            world.updateIndoorLocation("d1", dungeon1.NoDungeon1(configuration_options, world_setup, r).entrance)
            world.updateIndoorLocation("d2", dungeon2.NoDungeon2(configuration_options, world_setup, r).entrance)
            world.updateIndoorLocation("d3", dungeon3.NoDungeon3(configuration_options, world_setup, r).entrance)
            world.updateIndoorLocation("d4", dungeon4.NoDungeon4(configuration_options, world_setup, r).entrance)
            world.updateIndoorLocation("d5", dungeon5.NoDungeon5(configuration_options, world_setup, r).entrance)
            world.updateIndoorLocation("d6", dungeon6.NoDungeon6(configuration_options, world_setup, r).entrance)
            world.updateIndoorLocation("d7", dungeon7.NoDungeon7(configuration_options, world_setup, r).entrance)
            world.updateIndoorLocation("d8", dungeon8.NoDungeon8(configuration_options, world_setup, r).entrance)
            world.updateIndoorLocation("d0", dungeonColor.NoDungeonColor(configuration_options, world_setup, r).entrance)
        elif configuration_options.overworld == "dungeonchain":
            dungeonChain.construct(configuration_options, world_setup=world_setup, world=world, requirements_settings=r)
        elif configuration_options.overworld != "random":
            dungeons = {1: dungeon1.Dungeon1(configuration_options, world_setup, _dr(1)),
                        2: dungeon2.Dungeon2(configuration_options, world_setup, _dr(2)),
                        3: dungeon3.Dungeon3(configuration_options, world_setup, _dr(3)),
                        4: dungeon4.Dungeon4(configuration_options, world_setup, _dr(4)),
                        5: dungeon5.Dungeon5(configuration_options, world_setup, _dr(5)),
                        6: dungeon6.Dungeon6(configuration_options, world_setup, _dr(6)),
                        7: dungeon7.Dungeon7(configuration_options, world_setup, _dr(7))}
            if configuration_options.overworld != "alttp":
                dungeons[8] = dungeon8.Dungeon8(configuration_options, world_setup, _dr(8))
                dungeons[0] = dungeonColor.DungeonColor(configuration_options, world_setup, _dr(0))
            else:
                dungeons[8] = dungeon8.Dungeon8(configuration_options, world_setup, _dr(8), back_entrance_heartpiece=0x0E0)
            for n, d in dungeons.items():
                pots.addDungeonPots(d, n, world_setup.pots)  # pot sanity (logic/pots.py)
                enemies.addDungeonEnemies(d, n, world_setup.enemies, _dr(n))  # enemy sanity (logic/enemies.py)
                world.updateIndoorLocation("d%d" % n, d.entrance)

        if configuration_options.overworld in {"alttp"}:
            world_setup.entrance_mapping = {}
            for k, v in world.entrances.items():
                if k.endswith(":inside"):
                    world_setup.entrance_mapping[k] = k[:-7]
                else:
                    world_setup.entrance_mapping[k] = f"{k}:inside"
        if configuration_options.overworld not in {"dungeonchain", "random"}:
            pots.addHouses(world, world_setup.pots)
            for k in world.entrances.keys():
                assert k in world_setup.entrance_mapping, k
            for k in world_setup.entrance_mapping.keys():
                assert k in world.entrances, k

            for source, target in world_setup.entrance_mapping.items():
                se = world.entrances[source]
                if not se.location:
                    continue
                te = world.entrances[target]
                empty_cycle_targets = {target}
                while te.location is None:
                    # If the target is empty, we need to check if we can get from that empty location to somewhere else.
                    assert te.requirement is None
                    assert not te.enterIsSet()
                    assert not te.exitIsSet()
                    target = world_setup.entrance_mapping[target]
                    if target in empty_cycle_targets:
                        break
                    empty_cycle_targets.add(target)
                    te = world.entrances[target]
                if te.location and te.location != se.location:
                    if se.requirement is not None and te.requirement is not None:
                        se.location.connect(te.location, AND(se.requirement, te.requirement), back=False)
                    elif se.requirement is not None:
                        se.location.connect(te.location, se.requirement, back=False)
                    else:
                        se.location.connect(te.location, te.requirement, back=False)
                    if se.enterIsSet():
                        exitRequirement = te.one_way_exit_requirement if te.exitIsSet() else te.requirement
                        se.location.connect(te.location, AND(exitRequirement, se.one_way_enter_requirement), back=False)
                    if te.exitIsSet():
                        entranceRequirement = se.one_way_enter_requirement if se.enterIsSet() else se.requirement
                        se.location.connect(te.location, AND(entranceRequirement, te.one_way_exit_requirement), back=False)

        egg_trigger = AND(OCARINA, SONG1)
        if configuration_options.logic == 'glitched' or configuration_options.logic == 'hell':
            egg_trigger = OR(AND(OCARINA, SONG1), BOMB)

        # The maze inside the egg: its route is on the last page of the library book, readable with the
        # magnifying lens (patches/core.py secretBookNeedsMagnifier). Only on the overworlds with the library
        # and the trade quest; the others have no lens.
        egg_maze = Location("Wind Fish's Egg maze")
        if configuration_options.overworld in ("normal", "nodungeons"):
            egg_maze.connect(world.nightmare, r.shuffled_magnifier, back=False)
        elif configuration_options.overworld != "dungeonchain":
            egg_maze.connect(world.nightmare, None, back=False)
        if configuration_options.overworld == "dungeonchain":
            pass  # Dungeon chain has no egg, so no egg requirement.
        elif world_setup.goal == "seashells":
            egg_maze.connect(world.egg, COUNT(SEASHELL, 20))
        elif world_setup.goal == "mix":
            # Mix and match (patches/goal.py setMixGoal): the goals open the egg, or win right away. Bingo is
            # always reachable in logic (it needs 100% locations)
            goals = []
            if configuration_options.mix_instruments:
                goals.append(COUNTS([INSTRUMENT1, INSTRUMENT2, INSTRUMENT3, INSTRUMENT4, INSTRUMENT5, INSTRUMENT6, INSTRUMENT7, INSTRUMENT8], int(configuration_options.mix_instruments)))
            if configuration_options.mix_seashells:
                goals.append(COUNT(SEASHELL, int(configuration_options.mix_seashells)))
            if configuration_options.mix_triforce:
                goals.append(COUNT(TRIFORCE_PIECE, TRIFORCE_PIECES_NEEDED))
            if configuration_options.mix_need == "any":
                done = None if configuration_options.mix_bingo else OR(*goals)
            else:
                done = AND(*goals) if goals else None
            if configuration_options.mix_end == "win":
                world.start.connect(world.windfish, done, back=False)
                egg_maze.connect(world.egg, AND(egg_trigger, INSTRUMENT1, INSTRUMENT2, INSTRUMENT3, INSTRUMENT4, INSTRUMENT5, INSTRUMENT6, INSTRUMENT7, INSTRUMENT8))
            else:
                egg_maze.connect(world.egg, done)
        elif world_setup.goal == "triforce":
            # Finding the last piece wins the game right away
            egg_maze.connect(world.egg, COUNT(TRIFORCE_PIECE, TRIFORCE_PIECES_NEEDED))
            world.start.connect(world.windfish, COUNT(TRIFORCE_PIECE, TRIFORCE_PIECES_NEEDED), back=False)
        elif world_setup.goal in ("raft", "bingo", "bingo-double", "bingo-triple", "bingo-full", "maze"):
            egg_maze.connect(world.egg, egg_trigger)
        elif isinstance(world_setup.goal, str) and world_setup.goal.startswith("="):
            egg_maze.connect(world.egg, AND(egg_trigger, *["INSTRUMENT%s" % c for c in world_setup.goal[1:]]))
        elif world_setup.goal == 'open':
            egg_maze.connect(world.egg, None)
        elif world_setup.goal_count == 0:
            egg_maze.connect(world.egg, egg_trigger)
        elif world_setup.goal_count == 8:
            egg_maze.connect(world.egg, AND(egg_trigger, INSTRUMENT1, INSTRUMENT2, INSTRUMENT3, INSTRUMENT4, INSTRUMENT5, INSTRUMENT6, INSTRUMENT7, INSTRUMENT8))
        else:
            egg_maze.connect(world.egg, AND(egg_trigger, COUNTS([INSTRUMENT1, INSTRUMENT2, INSTRUMENT3, INSTRUMENT4, INSTRUMENT5, INSTRUMENT6, INSTRUMENT7, INSTRUMENT8], world_setup.goal_count)))

        if configuration_options.dungeon_keys == 'removed':
            for n in range(9):
                for count in range(9):
                    world.start.add(KeyLocation("KEY%d" % (n)))
        if configuration_options.nightmare_keys == 'removed':
            for n in range(9):
                world.start.add(KeyLocation("NIGHTMARE_KEY%d" % (n)))
        if configuration_options.dungeon_beaks == 'removed':
            for n in range(9):
                world.start.add(KeyLocation("STONE_BEAK%d" % (n)))

        if world_setup.pots and configuration_options.overworld == "normal":
            pots.addOverworldSpots(world, r, world_setup.pots, configuration_options)  # bush and rock sanity (logic/pots.py)
        if world_setup.enemies and configuration_options.overworld == "normal":
            enemies.addOverworldEnemies(world, r, world_setup.enemies, configuration_options)  # enemy sanity (logic/enemies.py)

        self.world = world
        self.start = world.start
        self.windfish = world.windfish
        self.location_list = []
        self.iteminfo_list = []

        self.__location_set = set()
        self.__recursiveFindAll(self.start)
        del self.__location_set
        # What accessibility "all" needs reached: every location that holds a check, and the Wind Fish. A location of
        # events only that nothing reaches (one that needs an item this world does not have: the D7 switch hit with
        # the boomerang, when the boomerang stays in its own trade) is an event that never happens; whatever needs
        # it is still checked, by its own locations.
        self.check_locations = [location for location in self.location_list if location is self.windfish
                                or any(not isinstance(ii, KeyLocation) for ii in location.items)]

        for ii in self.iteminfo_list:
            ii.configure(configuration_options)

    def dumpFlatRequirements(self):
        def __rec(location, req):
            if hasattr(location, "flat_requirements"):
                new_flat_requirements = requirements.mergeFlat(location.flat_requirements, requirements.flatten(req))
                if new_flat_requirements == location.flat_requirements:
                    return
                location.flat_requirements = new_flat_requirements
            else:
                location.flat_requirements = requirements.flatten(req)
            for connection, requirement in location.connections:
                __rec(connection, AND(req, requirement) if req else requirement)
        __rec(self.start, None)
        for ii in self.iteminfo_list:
            print(ii)
            for fr in ii._location.flat_requirements:
                print("    " + ", ".join(sorted(map(str, fr))))

    def __recursiveFindAll(self, location):
        if location in self.__location_set:
            return
        self.location_list.append(location)
        self.__location_set.add(location)
        for ii in location.items:
            self.iteminfo_list.append(ii)
        for connection, requirement in location.connections:
            self.__recursiveFindAll(connection)
