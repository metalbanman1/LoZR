#!/usr/bin/env python3
"""Builds the Oracles base game (Ages + Seasons in one ROM, with the randomizer's hooks) and its patches.

Development tool, run where the original ROMs are (they never go into the repository):
  1. both games are built from lozr-oracles-disasm (branch lozr; WLA-DX 9.11) and merged into one 8 MB ROM;
  2. a patch is made from each pair of ROMs given, joined Ages first: oracles/data/base-us.bps from the US ROMs,
     oracles/data/base-eu.bps from the European ones. symbols.json (where the randomizer's data is) goes next to them.

  python3 oracles/tools/build_base.py --disasm ../lozr-oracles-disasm --wla ../wla-dx/binaries \\
      --us-ages "Oracle of Ages (USA).gbc" --us-seasons "Oracle of Seasons (USA).gbc" \\
      --eu-ages "Oracle of Ages (Europe).gbc" --eu-seasons "Oracle of Seasons (Europe).gbc"
"""
import argparse
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ORACLES_DIR = os.path.dirname(HERE)
sys.path.insert(0, os.path.dirname(ORACLES_DIR))
from oracles import bps, rom  # noqa: E402


# Labels the randomizer needs, saved in oracles/data/symbols.json as {game: {label: [bank, address]}}
SYMBOLS = ["chestDataGroupTable", "treasureObjectData", "lozrScriptSlots", "_shopItemPrices",
           "interactionCode81@table_779e",  # (Seasons only)
           "lozrStartCompanion", "lozrSeedTreeTypes"]


def readSymbols(path):
    symbols = {}
    for line in open(path, encoding="utf-8"):
        parts = line.split(";")[0].split()
        if len(parts) == 2 and ":" in parts[0]:
            bank, addr = parts[0].split(":")
            symbols[parts[1]] = [int(bank, 16), int(addr, 16)]
    return symbols


def run(cmd, cwd, env=None):
    print("+ " + " ".join(cmd), flush=True)
    result = subprocess.run(cmd, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if result.returncode != 0:
        print(result.stdout[-4000:])
        raise SystemExit("failed: " + " ".join(cmd))
    return result.stdout


def build(disasm, wla):
    env = dict(os.environ, PATH=os.path.abspath(wla) + os.pathsep + os.environ["PATH"])
    for game in ("ages", "seasons"):
        link = os.path.join(disasm, "build")
        if os.path.islink(link):
            os.unlink(link)
        elif os.path.exists(link):
            raise SystemExit("%s is not a symlink" % link)
        build_dir = "build_" + game
        os.makedirs(os.path.join(disasm, build_dir), exist_ok=True)
        os.symlink(build_dir, link)
        # (the Makefile compares the result with the original game and says FAILED: expected, it is changed)
        run(["make", "--no-print-directory", "-j8", "PYTHON=" + sys.executable, game + ".gbc"], disasm,
            dict(env, **{"ROM_%s" % game.upper(): "1"}))

    # Bank 0 is shared by both games in the combined ROM: it must be the same (but for the header checksum)
    ages = open(os.path.join(disasm, "ages.gbc"), "rb").read()
    seasons = open(os.path.join(disasm, "seasons.gbc"), "rb").read()
    diff = [i for i in range(0x4000) if ages[i] != seasons[i] and i not in (0x14E, 0x14F)]
    if diff:
        raise SystemExit("bank 0 differs between Ages and Seasons at " + " ".join("%04x" % i for i in diff[:16]))
    run([sys.executable, "tools/misc/merge_games.py"], disasm)
    return open(os.path.join(disasm, "combined.gbc"), "rb").read()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--disasm", required=True, help="the lozr-oracles-disasm checkout (branch lozr)")
    parser.add_argument("--wla", required=True, help="directory with wla-gb and wlalink (WLA-DX 9.11)")
    for region in ("us", "eu"):
        parser.add_argument("--%s-ages" % region, help="Oracle of Ages ROM (%s)" % region.upper())
        parser.add_argument("--%s-seasons" % region, help="Oracle of Seasons ROM (%s)" % region.upper())
    parser.add_argument("--out", default=rom.DATA_DIR, help="where the patches and symbols.json go")
    parser.add_argument("--rom", help="also keep the built ROM here (for testing; never commit it)")
    args = parser.parse_args()
    disasm = os.path.abspath(args.disasm)

    from oracles import hooks
    ids = hooks.treasureIds(disasm)
    for name, value in hooks.TREASURES.items():
        if ids[name] != value:
            raise SystemExit("oracles/hooks.py TREASURES: %s is $%02x in the disassembly" % (name, ids[name]))
    hooks.writeScriptSlotTables(disasm)
    combined = build(disasm, args.wla)
    os.makedirs(args.out, exist_ok=True)
    for region in ("us", "eu"):
        ages_path, seasons_path = getattr(args, region + "_ages"), getattr(args, region + "_seasons")
        if not ages_path or not seasons_path:
            continue
        ages, seasons = open(ages_path, "rb").read(), open(seasons_path, "rb").read()
        if rom.identify(ages) != ("ages", region) or rom.identify(seasons) != ("seasons", region):
            raise SystemExit("these are not the %s ROMs of Ages and Seasons" % region.upper())
        patch = bps.create(ages + seasons, combined)
        assert bps.apply(ages + seasons, patch) == combined
        open(os.path.join(args.out, "base-%s.bps" % region), "wb").write(patch)
        print("base-%s.bps: %d bytes" % (region, len(patch)))
    exported = {}
    for game in ("ages", "seasons"):
        symbols = readSymbols(os.path.join(disasm, game + ".sym"))
        exported[game] = {label: symbols[label] for label in SYMBOLS if label in symbols}
    with open(os.path.join(args.out, "symbols.json"), "w") as f:
        json.dump(exported, f, indent=1)
    if args.rom:
        shutil.copy(os.path.join(disasm, "combined.gbc"), args.rom)


if __name__ == "__main__":
    main()
