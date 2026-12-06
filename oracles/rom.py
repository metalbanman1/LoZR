"""The Oracles base game: made from the player's own European ROMs of Oracle of Ages and Oracle of Seasons.

The two ROMs are joined (Ages first) and oracles/data/base.bps turns them into the combined game, with the
randomizer's hooks (oracles/tools/build_base.py makes the patch).
"""
import hashlib
import os

from . import bps

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")

# The European releases (En,Fr,De,Es,It)
AGES_SHA1 = "9f2dff3c46406839f839a8d535353dfc1e3e8670"
SEASONS_SHA1 = "360b9408e569ba826212eac1ebea1b09573cb48c"


class RomError(Exception):
    pass


def identify(data):
    """'ages', 'seasons' or None for a ROM file's contents."""
    sha1 = hashlib.sha1(data).hexdigest()
    return {AGES_SHA1: "ages", SEASONS_SHA1: "seasons"}.get(sha1)


def wrongRomMessage(data):
    title = bytes(data[0x134:0x13F]).rstrip(b"\0").decode("ascii", "replace") if len(data) > 0x143 else ""
    if title.startswith("ZELDA NAYRU") or title.startswith("ZELDA DIN"):
        return "This is %s, but not the European version (En,Fr,De,Es,It)." % (
            "Oracle of Ages" if "NAYRU" in title else "Oracle of Seasons")
    return "This is not Oracle of Ages or Oracle of Seasons (Europe)."


def baseRom(ages, seasons, patch=None):
    """The combined base game from the two European ROMs (either order)."""
    files = [(identify(data), data) for data in (ages, seasons)]
    roms = {game: data for game, data in files if game}
    for game, name in (("ages", "Oracle of Ages"), ("seasons", "Oracle of Seasons")):
        if game not in roms:
            unknown = [data for found, data in files if found is None]
            if unknown:
                raise RomError("%s (Europe) is needed. %s" % (name, wrongRomMessage(unknown[0])))
            raise RomError("Both files are %s: %s (Europe) is needed too." % (
                "Oracle of Seasons" if game == "ages" else "Oracle of Ages", name))
    if patch is None:
        with open(os.path.join(DATA_DIR, "base.bps"), "rb") as f:
            patch = f.read()
    try:
        return bps.apply(roms["ages"] + roms["seasons"], patch)
    except bps.BPSError as e:
        raise RomError("Making the base game failed: %s" % e)


def readSymbols(game):
    """{label: (bank, address)} from the build's symbol file (oracles/data/<game>.sym)."""
    symbols = {}
    with open(os.path.join(DATA_DIR, game + ".sym"), encoding="utf-8") as f:
        for line in f:
            line = line.split(";")[0].strip()
            if not line or line.startswith("["):
                continue
            parts = line.split()
            if len(parts) != 2 or ":" not in parts[0]:
                continue
            bank, addr = parts[0].split(":")
            symbols[parts[1]] = (int(bank, 16), int(addr, 16))
    return symbols
