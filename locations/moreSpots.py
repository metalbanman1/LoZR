# Rocks, pots and skulls the flooding of the maps (locations/overworldSpots.py, indoorSpots.py) can't reach, or in houses
# the logic has no place for: (room, x, y, kind, [(entrance: its outside, or its inside, what the way there takes)]).
# What the way takes (logic/pots.py): 0: nothing (lifting others on the way takes the same bracelet)
BRIDGE = "bridge"        # over the hole in the bridge right of the rooster's house (as the seashell under the right one)
HOLES = "holes"          # over the holes in front of Mamu's plant
HOOKSHOT_ROCK = "rock"   # it is what the hookshot grabs to get to the mermaid statue
STATUE = "statue"        # into the mermaid statue

MORE_OVERWORLD = [
    (0x0C, 7, 2, 'rock', [('rooster_house', BRIDGE)]),
    (0x0C, 8, 2, 'rock', [('rooster_house', BRIDGE)]),
    (0xD4, 3, 5, 'rock', [('mamu', HOLES)]),
    (0xD4, 2, 6, 'rock', [('mamu', HOLES)]),
    (0xFA, 1, 3, 'rock', [('animal_house1', HOOKSHOT_ROCK)]),
]


def _room(room, kind, near, places):
    return [(room, x, y, kind, near) for x, y in places]


MORE_INDOOR = (
    # the mermaid statue (from Animal Village); the caves of the toadstool (they block its heart piece) and next to Mabe
    _room(0x297, 'rock', [('animal_house1', STATUE)], [(1, 1), (8, 1), (1, 2), (8, 2), (1, 3), (8, 3)])
    + _room(0x2AB, 'rock', [('toadstool_entrance:inside', 0)], [(5, 2), (4, 3)])
    + _room(0x2CD, 'rock', [('prairie_left_cave1:inside', 0)], [(8, 2)])
    # houses: Madam MeowMeow's, Ulrira's, three of Animal Village
    + _room(0x2A7, 'pot', [('madambowwow:inside', 0)], [(7, 1), (8, 1), (7, 2), (8, 2), (7, 3), (8, 3), (7, 4), (8, 4), (8, 5), (8, 6)])
    + _room(0x2A9, 'pot', [('ulrira:inside', 0)], [(7, 5), (8, 5), (7, 6), (8, 6)])
    + _room(0x2DA, 'pot', [('animal_house4:inside', 0)], [(7, 4), (8, 4), (7, 5), (8, 5), (7, 6), (8, 6)])
    + _room(0x2DB, 'pot', [('animal_house1:inside', 0)], [(x, y) for y in (4, 5, 6) for x in (1, 2, 3)])
    + _room(0x2DD, 'pot', [('animal_house2:inside', 0)], [(7, 2), (8, 5), (7, 6), (8, 6)])
)
