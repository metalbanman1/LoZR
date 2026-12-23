# LoZR (spoken - Loser)

**Is a passion project a long time in the making but a short time in production.**

Links Awakening is my favorite zelda game, by far as it was my first on the game boy.

As a long time ZOOTR and ALttP enjoyer I figured why not bring some new life to LA DX with some interesting changes.

Once I am content with LADX changes I will then move onto Seasons and Ages as a combined game randomizer as well since it's the same engine.

As I play on a handheld emulator running on android, I built an android app to run the randomizer program, and an exe to run it locally in a browser on your PC.

> Due to the massive changes I've been doing with RAM calls, I **HIGHLY recommend** using the modified Sameboy core I provide in each release as well.

If you have any questions or issues please post.

---

### Finally, a big thank you to the ones who make it possible for me to be able to even attempt any of this.

- [daid and all the LADXR contributors](https://github.com/daid/LADXR)
- LIJI32 for the [SameBoy core](https://github.com/LIJI32/SameBoy)
- The [LADX-Disassembly team](https://github.com/zladx/LADX-Disassembly) (zladx)
- jangler, Stewmath and the [oracles-randomizer-ng](https://github.com/Stewmath/oracles-randomizer-ng) contributors
- Stewmath and the [oracles-disasm](https://github.com/Stewmath/oracles-disasm) contributors
- kbranch for the [Magpie tracker](https://magpietracker.us), and work on LADXR
- The [RetroArch/libretro team](https://www.retroarch.com)
- The [Pyodide team](https://pyodide.org)
- and all the sprite artists: Linker, Zero Meaning, Mystical, Madam Materia, Nekoni, LuckwurstJoe, Techokami, Spikey-Valentine, Thunder Wool, MoonSuccubus, Noelle-Holiday, Rebecca, WildCard78, Swordy, Jill, PK Kim, AhziDahaka

--- ORIGINAL README BELOW ---

# Legend Of Zelda: Link's Awakening DX: Randomizer
Or, LADXR for short.

## What is this?

See https://daid.github.io/LADXR/

## Usage

The only requirements are: to use python3, and the English v1.0 ROM for Links Awakening DX.

The proper SHA-1 for the rom is `d90ac17e9bf17b6c61624ad9f05447bdb5efc01a`.

Basic usage:
`python3 main.py zelda.gbc`

The script will generate a new rom with item locations shuffled. There are many options, see `-h` on the script for details.

There's also a little helper that launches the web UI locally:

`python3 launch_web_ui.py`

## Development

This is still in the early stage of development. Important bits are:
* `randomizer.py`: Contains the actual logic to randomize the rom, and checks to make sure it can be solved.
* `logic/*.py`: Contains the logic definitions of what connects to what in the world and what it requires to access that part.
* `locations/*.py`: Contains definitions of location types, and what items can be there. As well as the code on how to place an item there. For example the Chest class has a list of all items that can be in a chest. And the needed rom patch to put that an item in a specific chest.
* `patches/*.py`: Various patches on the code that are not directly related to a specific location. But more general fixes
