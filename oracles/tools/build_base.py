#!/usr/bin/env python3
"""Builds the Oracles base game (the combined Ages + Seasons ROM, with the randomizer's hooks) and its patch.

Development tool, run where the European ROMs are (it never goes into a release):
  1. soaresden's language scripts write the text and graphics of the chosen language into the disassembly (they
     take them from the European ROMs);
  2. both games are built from the disassembly (WLA-DX 9.11) and merged into one 8 MB ROM (tools/misc/merge_games.py);
  3. oracles/data/base.bps is made: from the two European ROMs joined (Ages first) to that ROM, so LoZR only ships
     the patch. The symbol files of both games go next to it.

  python3 oracles/tools/build_base.py --disasm ../lozr-oracles-disasm --scripts ../zeldaoraclecombinedfr/fr \\
      --ages "Oracle of Ages (Europe).gbc" --seasons "Oracle of Seasons (Europe).gbc" --wla ../wla-dx/binaries
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ORACLES_DIR = os.path.dirname(HERE)
sys.path.insert(0, os.path.dirname(ORACLES_DIR))
from oracles import bps  # noqa: E402

AGES_NAME = "Legend of Zelda, The - Oracle of Ages (Europe) (En,Fr,De,Es,It).gbc"
SEASONS_NAME = "Legend of Zelda, The - Oracle of Seasons (Europe) (En,Fr,De,Es,It).gbc"
LANGUAGE_SCRIPTS = [  # as in soaresden's build_all.sh
    ["make_fr_text.py", "--lang={lang}"],
    ["import_fr_gfx.py", "--lang={lang}"],
    ["patch_newgame_menu.py"],
    ["make_secret_names.py", "--lang={lang}"],
    ["make_completion.py", "--lang={lang}"],
]


def run(cmd, cwd, env=None):
    print("+ " + " ".join(cmd), flush=True)
    result = subprocess.run(cmd, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if result.returncode != 0:
        print(result.stdout[-4000:])
        raise SystemExit("failed: " + " ".join(cmd))
    return result.stdout


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--disasm", required=True, help="the lozr-oracles-disasm checkout")
    parser.add_argument("--scripts", required=True, help="soaresden's language scripts (zeldaoraclecombinedfr/fr)")
    parser.add_argument("--ages", required=True, help="Oracle of Ages (Europe) ROM")
    parser.add_argument("--seasons", required=True, help="Oracle of Seasons (Europe) ROM")
    parser.add_argument("--wla", required=True, help="directory with wla-gb and wlalink (WLA-DX 9.11)")
    parser.add_argument("--lang", default="en")
    parser.add_argument("--out", default=os.path.join(ORACLES_DIR, "data"), help="where base.bps and the symbols go")
    parser.add_argument("--rom", help="also keep the built ROM here (for testing; never commit it)")
    args = parser.parse_args()
    disasm = os.path.abspath(args.disasm)

    # The language scripts find everything next to their own folder: ROOT/fr, ROOT/oracles-disasm, ROOT/<ROMs>
    with tempfile.TemporaryDirectory() as root:
        shutil.copytree(os.path.abspath(args.scripts), os.path.join(root, "fr"), ignore=shutil.ignore_patterns("__pycache__"))
        os.symlink(disasm, os.path.join(root, "oracles-disasm"))
        os.symlink(os.path.abspath(args.ages), os.path.join(root, AGES_NAME))
        os.symlink(os.path.abspath(args.seasons), os.path.join(root, SEASONS_NAME))
        # (not ZOC_DISASM: to these scripts it means the separate games, without the Secrets list)
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        env.pop("ZOC_DISASM", None)
        for script in LANGUAGE_SCRIPTS:
            run([sys.executable, os.path.join(root, "fr", script[0])] + [a.format(lang=args.lang) for a in script[1:]], root, env)

    env = dict(os.environ, PATH=os.path.abspath(args.wla) + os.pathsep + os.environ["PATH"])
    for game in ("ages", "seasons"):
        link = os.path.join(disasm, "build")
        if os.path.islink(link):
            os.unlink(link)
        elif os.path.exists(link):
            raise SystemExit("%s is not a symlink" % link)
        build_dir = "build_%s_e" % game
        os.makedirs(os.path.join(disasm, build_dir), exist_ok=True)
        os.symlink(build_dir, link)
        run(["make", "--no-print-directory", "-j8", "PYTHON=" + sys.executable, "ROM_%s=1" % game.upper(), game + ".gbc"], disasm,
            dict(env, **{"ROM_%s" % game.upper(): "1"}))

    # Bank 0 is shared by both games in the combined ROM: it must be the same (but for the header checksum)
    ages = open(os.path.join(disasm, "ages.gbc"), "rb").read()
    seasons = open(os.path.join(disasm, "seasons.gbc"), "rb").read()
    diff = [i for i in range(0x4000) if ages[i] != seasons[i] and i not in (0x14E, 0x14F)]
    if diff:
        raise SystemExit("bank 0 differs between Ages and Seasons at " + " ".join("%04x" % i for i in diff[:16]))
    run([sys.executable, "tools/misc/merge_games.py"], disasm)
    combined = open(os.path.join(disasm, "combined.gbc"), "rb").read()

    os.makedirs(args.out, exist_ok=True)
    joined = open(args.ages, "rb").read() + open(args.seasons, "rb").read()
    patch = bps.create(joined, combined)
    assert bps.apply(joined, patch) == combined
    open(os.path.join(args.out, "base.bps"), "wb").write(patch)
    for game in ("ages", "seasons"):
        shutil.copy(os.path.join(disasm, game + ".sym"), os.path.join(args.out, game + ".sym"))
    if args.rom:
        shutil.copy(os.path.join(disasm, "combined.gbc"), args.rom)
    print("base.bps: %d bytes (%s)" % (len(patch), os.path.relpath(args.out)))


if __name__ == "__main__":
    main()
