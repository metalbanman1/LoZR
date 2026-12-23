"""A quick look at a settings string before generating (the web UI shows it under the Randomize button): the settings
that will be changed, and the ones no seed can be made with, with what to change."""
import json
import random

import itempool
import logic.main
import worldSetup
from settings import Settings

# Settings that put items in the place of junk: (key, its value when off, its name)
EXTRAS = (
    ("wallets", "", "Wallets"),
    ("swords4", False, "L3 and L4 swords"),
    ("silverarrows", "", "Silver arrows"),
    ("bosssouls", False, "Boss souls"),
    ("mix_triforce", False, "Goal: triforce pieces"),
    ("goal", "instruments", "the Triforce hunt goal"),
)
# Settings that give more junk to take from: (key, value, what to do)
ROOM = (
    ("heartpiece", True, "turn on Randomize heart pieces"),
    ("seashells", True, "turn on Randomize hidden seashells"),
    ("itempool", "", "set Item pool to Normal"),
)


def poolProblem(settings):
    """Why no item pool can be made with these settings, or None. (Random overworld and dungeon chain: their pool
    comes from the map or the chain, and the randomizer tries other ones.)"""
    if settings.overworld in ("random", "dungeonchain"):
        return None
    rnd = random.Random(0)
    try:
        world_setup = worldSetup.WorldSetup()
        world_setup.randomize(settings, rnd)
        itempool.ItemPool(logic.main.Logic(settings, world_setup=world_setup), settings, rnd, False)
    except (RuntimeError, ValueError, AssertionError) as e:
        return str(e).replace(" with these settings", "")
    return None


def changed(settings, key, value):
    other = Settings()
    other.loadShortString(settings.getShortString())
    setattr(other, key, value)
    try:
        other.validate(quiet=True)
    except ValueError:
        return None
    return other


def orList(words):
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " or " + words[-1]


def check(short_string):
    """{"errors": [...], "changes": [...]} as JSON."""
    settings = Settings()
    settings.loadShortString(short_string)
    try:
        settings.validate(quiet=True)
    except ValueError as e:
        return json.dumps({"errors": ["Won't generate: %s." % (e,)], "changes": []})
    errors = []
    problem = poolProblem(settings)
    if problem:
        offs, others = [], []
        for key, off, name in EXTRAS:
            if getattr(settings, key) != off and not (key == "goal" and settings.goal != "triforce"):
                other = changed(settings, key, off)
                if other is not None and poolProblem(other) is None:
                    offs.append(name)
        for key, value, what in ROOM:
            if getattr(settings, key) != value:
                other = changed(settings, key, value)
                if other is not None and poolProblem(other) is None:
                    others.append(what)
        fixes = (["turn off " + orList(offs)] if offs else []) + others
        fix = "; ".join(fixes[:-1]) + "; or " + fixes[-1] if len(fixes) > 1 else (fixes[0] if fixes else "turn off some extras")
        errors.append("Won't generate: %s. Fix: %s." % (problem[0].lower() + problem[1:], fix))
    return json.dumps({"errors": errors, "changes": settings.adjustments})
