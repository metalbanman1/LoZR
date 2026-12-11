"""The item slots of both games (oracles/logic/<game>_slots.yaml, from oracles-randomizer-ng): name, the item they
hold in the original game, and their room."""
import os

import yaml

from .logic import LOGIC_DIR


def loadSlots(game):
    """{slot name: {"treasure": item name, "room": group<<8|room, ...}}: ng's slots, and LoZR's own (the pieces of
    heart on the ground, the dig spots: oracles/hooks.py; their logic is in oracles/logic/lozr_<game>.yaml)."""
    from .hooks import HEART_PIECES, GIVEN_HEART_PIECES, SHOP_SLOTS, DIG_SPOTS, ESSENCES
    with open(os.path.join(LOGIC_DIR, "%s_slots.yaml" % game), encoding="utf-8") as f:
        slots = yaml.safe_load(f)
    for name, room in HEART_PIECES[game]:
        slots[name] = {"treasure": "piece of heart", "room": room}
    for name, room, item, treasure, subid in DIG_SPOTS[game]:
        slots[name] = {"treasure": item, "room": room}
    for name, room, item, n in ESSENCES[game]:
        slots[name] = {"treasure": item, "room": room}
    for name, room, subid in GIVEN_HEART_PIECES[game]:
        slots[name] = {"treasure": "piece of heart", "room": room}
    for name, room, shop_subid, treasure, subid, setting in SHOP_SLOTS[game]:
        if treasure == "TREASURE_HEART_PIECE":
            # (ng's "subrosia market, 2nd item" holds its own "rare peach stone"; here it is the piece of heart)
            slots[name] = dict(slots.get(name, {}), treasure="piece of heart", room=room)
    return slots
