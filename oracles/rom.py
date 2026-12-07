"""The Oracles base game: made from the player's own ROMs of Oracle of Ages and Oracle of Seasons (US or European).

The two ROMs are joined (Ages first) and oracles/data/base-us.bps or base-eu.bps turns them into the combined game,
with the randomizer's hooks (oracles/tools/build_base.py makes the patches).
"""
import hashlib
import os

from . import bps

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")

# The original ROMs: the European releases (En,Fr,De,Es,It) by SHA-1, the US ones by MD5 (as in the disassembly)
EU_SHA1 = {"9f2dff3c46406839f839a8d535353dfc1e3e8670": "ages", "360b9408e569ba826212eac1ebea1b09573cb48c": "seasons"}
US_MD5 = {"c4639cc61c049e5a085526bb6cac03bb": "ages", "f2dc6c4e093e4f8c6cbea80e8dbd62cb": "seasons"}
GAME_NAMES = {"ages": "Oracle of Ages", "seasons": "Oracle of Seasons"}


class RomError(Exception):
    pass


def identify(data):
    """(game, region) for a ROM file's contents: game 'ages' or 'seasons', region 'us' or 'eu'; None if unknown."""
    game = EU_SHA1.get(hashlib.sha1(data).hexdigest())
    if game:
        return game, "eu"
    game = US_MD5.get(hashlib.md5(data).hexdigest())
    if game:
        return game, "us"
    return None


def wrongRomMessage(data):
    title = bytes(data[0x134:0x13F]).rstrip(b"\0").decode("ascii", "replace") if len(data) > 0x143 else ""
    if title.startswith("ZELDA NAYRU") or title.startswith("ZELDA DIN"):
        return "This is %s, but not the US or European release (a different version, or changed)." % (
            GAME_NAMES["ages"] if "NAYRU" in title else GAME_NAMES["seasons"])
    return "This is not Oracle of Ages or Oracle of Seasons."


def baseRom(rom1, rom2, patches=None):
    """The combined base game from Ages and Seasons (either order; both US, or both European).
    patches: {region: patch data}, by default oracles/data/base-<region>.bps."""
    files = [(identify(data), data) for data in (rom1, rom2)]
    for data in (rom1, rom2):
        if identify(data) is None:
            raise RomError(wrongRomMessage(data))
    roms = {found: data for found, data in files}
    games = {found[0] for found in roms}
    if games != {"ages", "seasons"}:
        game = files[0][0][0]
        raise RomError("Both files are %s: %s is needed too." % (
            GAME_NAMES[game], GAME_NAMES["seasons" if game == "ages" else "ages"]))
    regions = {found[1] for found in roms}
    if len(regions) != 1:
        raise RomError("One ROM is from the US and the other from Europe: both need to be from the same region.")
    region = regions.pop()
    if patches is not None:
        patch = patches[region]
    else:
        with open(os.path.join(DATA_DIR, "base-%s.bps" % region), "rb") as f:
            patch = f.read()
    try:
        return bps.apply(roms[("ages", region)] + roms[("seasons", region)], patch)
    except bps.BPSError as e:
        raise RomError("Making the base game failed: %s" % e)


def symbols():
    """{game: {label: (bank, address)}} for the base game (oracles/data/symbols.json, from the build)."""
    import json
    with open(os.path.join(DATA_DIR, "symbols.json")) as f:
        return {game: {label: tuple(v) for label, v in labels.items()} for game, labels in json.load(f).items()}


GAME_BANK_OFFSET = {"ages": 0, "seasons": 0x100}  # the combined ROM: Ages in the 1st 4 MB, Seasons in the 2nd


def romOffset(game, bank, address):
    """Where a game's bank:address is in the combined ROM."""
    if bank == 0:
        return address
    return (GAME_BANK_OFFSET[game] + bank) * 0x4000 + (address - 0x4000)
