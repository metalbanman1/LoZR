"""The item slots of both games (oracles/logic/<game>_slots.yaml, from oracles-randomizer-ng): name, the item they
hold in the original game, and their room."""
import os

import yaml

from .logic import LOGIC_DIR


def loadSlots(game):
    """{slot name: {"treasure": item name, "room": group<<8|room, ...}}"""
    with open(os.path.join(LOGIC_DIR, "%s_slots.yaml" % game), encoding="utf-8") as f:
        return yaml.safe_load(f)
