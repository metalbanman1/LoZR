"""The Oracles logic: which item slots can be reached with which items.

The rules come from oracles-randomizer-ng (oracles/logic/*.yaml, MIT license). They form a graph of nodes:
  - and nodes ([a, b, ...], the default): reachable when all parents are (no parents: always);
  - or nodes ({or: [...]}): reachable when any parent is (no parents: never, until something is attached);
  - count nodes ({count: [n, parent]}): reachable when at least n parents of `parent` are reachable;
  - the rupees node ({rupees: [...]}): the rupee value of its reachable parents, for count nodes below it.
A parent can be a name or a nested node. Items are or nodes: placing an item in a slot makes the slot one of its
parents, so finding the slot gives the item (and count nodes count the copies found).
"""
import os

import yaml

LOGIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logic")

LOGIC_FILES = {
    "seasons": ["rings.yaml", "seasons_items.yaml", "seasons_kill.yaml", "holodrum.yaml", "subrosia.yaml",
                "portals.yaml", "seasons_dungeons.yaml", "lozr_seasons.yaml"],
    "ages": ["rings.yaml", "ages_items.yaml", "ages_kill.yaml", "labrynna.yaml", "ages_dungeons.yaml", "lozr_ages.yaml"],
}

# What the rupee items and the rupee rooms are worth (the rupee rooms give random rupees: about 2 standard
# deviations below the mean), as in oracles-randomizer-ng
RUPEE_VALUES = {
    "rupees, 1": 1, "rupees, 5": 5, "rupees, 10": 10, "rupees, 20": 20, "rupees, 30": 30, "rupees, 50": 50,
    "rupees, 100": 100, "rupees, 200": 200,
    "goron mountain old man": 300, "western coast old man": 300, "holodrum plain east old man": 200,
    "horon village old man": 100, "north horon old man": 100, "rolling ridge past old man": 200,
    "d2 rupee room": 150, "d6 rupee room": 90,
}

SEASONS = ["spring", "summer", "autumn", "winter"]
SEASON_AREAS = ["north horon", "eastern suburbs", "woods of winter", "spool swamp", "holodrum plain", "sunken city",
                "lost woods", "tarm ruins", "western coast", "temple remains"]
# The seasons each area has in the original game
# (roomPackSeasonTable in code/bank1.s, room packs $10-$1c)
VANILLA_SEASONS = {"north horon": "winter", "eastern suburbs": "autumn", "woods of winter": "summer",
                   "spool swamp": "autumn", "holodrum plain": "spring", "sunken city": "summer",
                   "lost woods": "autumn", "tarm ruins": "spring", "western coast": "winter",
                   "temple remains": "winter"}
PORTALS = {"eastern suburbs": "volcanoes east", "spool swamp": "subrosia market", "mt. cucco": "strange brothers",
           "eyeglass lake": "great furnace", "horon village": "house of pirates",
           "temple remains lower": "volcanoes west", "temple remains upper": "d8 entrance"}
DUNGEON_ENTRANCES = {
    "seasons": [("d%d" % n, "d%d" % n) for n in range(1, 9)],
    "ages": [("d1", "d1"), ("d2 present", "d2"), ("d2 past", "d2"), ("d3", "d3"), ("d4", "d4"), ("d5", "d5"),
             ("d6 present", "d6 present"), ("d6 past", "d6 past"), ("d7", "d7"), ("d8", "d8")],
}

AND, OR, COUNT, RUPEES = "and", "or", "count", "rupees"


class Node:
    __slots__ = ("name", "kind", "parents", "min_count")

    def __init__(self, name, kind, parents=None, min_count=0):
        self.name, self.kind, self.parents, self.min_count = name, kind, list(parents or []), min_count

    def __repr__(self):
        return "Node(%s %s %s)" % (self.name, self.kind, self.parents)


def _loadYaml(name):
    with open(os.path.join(LOGIC_DIR, name), encoding="utf-8") as f:
        return yaml.safe_load(f)


class Graph:
    def __init__(self, game):
        self.game = game
        self.nodes = {}
        for filename in LOGIC_FILES[game]:
            for name, value in _loadYaml(filename).items():
                assert name not in self.nodes, "duplicate logic key: " + name
                self._add(name, value)

    def _add(self, name, value):
        """Adds a node (and its nested parents, as '<name> 1', '<name> 2', ...)."""
        counter = [0]

        def parentName(parent):
            if isinstance(parent, str):
                return parent
            counter[0] += 1
            sub = "%s %d" % (name, counter[0])
            while sub in self.nodes:
                counter[0] += 1
                sub = "%s %d" % (name, counter[0])
            self._add(sub, parent)
            return sub

        if value is None or isinstance(value, list):
            node = Node(name, AND)
            self.nodes[name] = node
            node.parents = [parentName(p) for p in (value or [])]
        elif isinstance(value, dict) and "or" in value:
            node = Node(name, OR)
            self.nodes[name] = node
            parents = value["or"]
            node.parents = [parentName(p) for p in (parents if isinstance(parents, list) else [parents])]
        elif isinstance(value, dict) and "count" in value:
            self.nodes[name] = Node(name, COUNT, [value["count"][1]], value["count"][0])
        elif isinstance(value, dict) and "rupees" in value:
            self.nodes[name] = Node(name, RUPEES, value["rupees"])
        else:
            raise ValueError("unknown logic node %s: %r" % (name, value))

    def root(self, name):
        """An or node without parents (an item, or a slot of an item): reachable once something is attached."""
        if name not in self.nodes:
            self.nodes[name] = Node(name, OR)
        return self.nodes[name]

    def attach(self, child, parent):
        self.root(child) if child not in self.nodes else None
        self.nodes[child].parents.append(parent)

    def reachable(self, extra_true=()):
        """The set of reachable node names. extra_true: names that count as reachable (e.g. items assumed found)."""
        reached = set(extra_true)
        nodes = self.nodes
        changed = True
        while changed:
            changed = False
            for name, node in nodes.items():
                if name in reached:
                    continue
                if node.kind == AND:
                    # (parents that are not in the graph are left out, as in oracles-randomizer-ng)
                    ok = all(p in reached for p in node.parents if p in nodes)
                elif node.kind == OR:
                    ok = any(p in reached for p in node.parents)
                elif node.kind == COUNT:
                    parent = nodes.get(node.parents[0])
                    if parent is None:
                        ok = False
                    elif parent.kind == RUPEES:
                        ok = sum(RUPEE_VALUES.get(p, 0) * self._copies(p, reached) for p in parent.parents) >= node.min_count
                    else:
                        ok = sum(1 for p in parent.parents if p in reached) >= node.min_count
                else:  # RUPEES: only read by count nodes
                    ok = False
                if ok:
                    reached.add(name)
                    changed = True
        return reached

    def _copies(self, name, reached):
        """How many of an item have been found (an item node's reachable parents)."""
        node = self.nodes.get(name)
        if node is None:
            return 0
        if node.kind == OR and name in RUPEE_VALUES:
            return sum(1 for p in node.parents if p in reached)
        return 1 if name in reached else 0


def worldGraph(game, *, seasons=None, companion="ricky", hard=False):
    """The logic graph of a game with its world set up (default seasons, portals and dungeons as in the original
    game unless given)."""
    g = Graph(game)
    if hard:
        g.attach("hard", "start")
    if game == "seasons":
        for area, season in (seasons or VANILLA_SEASONS).items():
            g.attach("%s default %s" % (area, season), "start")
        for portal, other in PORTALS.items():
            g.attach("exit %s portal" % other, "enter %s portal" % portal)
            g.attach("exit %s portal" % portal, "enter %s portal" % other)
        g.attach("d2 alt entrances enabled", "start")
    for entrance, dungeon in DUNGEON_ENTRANCES[game]:
        g.attach("enter %s" % dungeon, "%s entrance" % entrance)
    companion_nodes = {
        "seasons": {"ricky": "natzu prairie", "dimitri": "natzu river", "moosh": "natzu wasteland"},
        "ages": {"ricky": "ricky nuun", "dimitri": "dimitri nuun", "moosh": "moosh nuun"},
    }
    g.attach(companion_nodes[game][companion], "start")
    return g
