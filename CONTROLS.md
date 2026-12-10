# Extra controls (this fork)

Options in the randomizer's **User options** section. They don't change item placement, so
they can be combined with any seed.

| Option | What it does |
|---|---|
| Extra item buttons | X, Y, L1, R1, L2, R2 each use an item you bind on the pause screen |
| Quick dash/jump | Double tap a direction: run with the Pegasus Boots; while holding the shield, jump with Roc's Feather |
| Dash button | Hold X, Y, L1, R1, L2 or R2 (your choice) to dash right away; letting go stops. Needs the Pegasus Boots, or Pseudo boots |
| Quick lift | Push against a heavy rock for a moment to lift it (needs the Power Bracelet, not equipped); A or B throws it |
| Quick restock | Using an empty item buys one: arrow 1 rupee, bomb 5, magic powder 5 |
| Map notes (on by default) | Write a note on any visited cell of the map, e.g. where an entrance leads |

Always on: Link's sprite shows the shield you own even when it isn't equipped.

## Extra item buttons

**Binding:** open the pause screen, move the cursor to an item and press the button you want
it on. A small label (X, Y, L1, R1, L2, R2) next to each item shows where it's bound. A and B work as in the normal game (the item swaps into the A/B box). Pressing the
ocarina's button again while the ocarina is highlighted selects the next song you know.

**Playing:** press the button to use its item; hold it for items you hold (shield, sword charge).
The HUD shows the items on **Y** (left box) and **X** (right box), labelled Y and X; the pause screen
keeps showing B and A.

**Which emulator:** the Game Boy only has 8 buttons, so the extra buttons need help from the emulator:

* **RetroArch with the "SameBoy (Extra Buttons)" core** (see `emulator-core/README.md`):
  X, Y, L1, R1, L2, R2 work directly. Keep them mapped to RetroPad X/Y/L/R/L2/R2.
* **Any other emulator:** hold **Select** and press **A, B, Left, Right, Up, Down** instead of
  **X, Y, L1, R1, L2, R2**. A Select tap on its own still opens the map, and on the pause screen
  a tap opens/closes the status panel.
  Tip: map a shoulder button to Select in your emulator.

Bindings are saved per save file, in a part of the cartridge save RAM the original game never
uses (RAM bank 1). They're kept immediately, without saving the game. A new file in the same slot
(different name) starts without bindings.

## Tunic swap

On the inventory screen, hold **Select** to show the status window and press **A** to switch to the
next tunic you have (green, red, blue). Each A press switches again.

## Map notes

On the map screen (Select in the game):

* Cells with a note have a small dot in their top right corner.
* Rest the cursor on a cell to see its note in a text box. A direction closes it again.
* **Select** writes or changes the note of the cell under the cursor. **B** closes the map
  (Select no longer does).

In the editor: pick a lowercase letter, digit, arrow, symbol or icon (cross, skull, Link, Marin,
foot, letter) with the d-pad and press **A**. **B** deletes, LINE jumps to the second line, **Start**
(or OK) saves, **Select** cancels. A note is 2 lines of 15 characters; an empty note removes it.

Notes are saved per save file in cartridge RAM (bank 1-3, one per slot), right away without
saving the game. A new file in the slot starts without notes. Game Boy Color only.

## Hints

**Special → Hints** sets what the owl statues and library books tell you:

* **Off:** no hints at all.
* **Vague:** riddles for the item and the place. The item riddle fits more than one item, e.g.
  "a way over obstacles" is the Feather, Hookshot, Pegasus Boots or Rooster.
* **Specific** (default): the original "X is at Y" hints.
* **Hero:** Ocarina of Time style "way of the hero" (the area holds an item you need to beat the
  game) and "foolish" (nothing useful there) hints. Keys in their own dungeon and items that
  aren't randomized don't count. Hints repeat when there are more owls than areas.
* **Mixed:** every owl and book gives a random Vague, Specific or Hero hint, no item twice.

Item hints name the items you need first.

## Random egg path

**Special → Random egg path**: the 4 routes through the Wind Fish's Egg get random directions
(left, right, up; always ending with up) and 4 to 16 steps. Read the book in the library with the
magnifying lens to see the route, like normal: it picks one of the 4 and shows its arrows.

## Random signpost maze

**Special → Random signpost maze**: the 14 signs of the maze on the way to Mamu (south of Animal
Village) have to be read in a new order. Each sign still points at the next one; the first one is
still right below the sign that starts the maze, the last one still opens Mamu's cave.

## Lost Woods

**Special → Lost Woods**: room $70 of the Mysterious Woods becomes a + shaped clearing that loops
until you walk a secret route (4-10 steps, any direction, the last step is always up). A wrong step
sends you back to the start of the route; going down at the start leaves the woods. Cut the bushes
in the middle to cross the clearing. Once you have walked the route, the clearing stays open (left
still loops back).

- **No hints**: no sounds and no hint: find the route yourself.
- **Audio cues**: the compass sound plays after every correct step.
- **Hints**: no sounds. Each seed puts the route in one place: the library book (read it with the
  magnifying lens), an overworld owl statue, or the sign south of the woods (faded: only some steps
  are readable, the rest show as ?). The logic makes sure you can reach that hint before it needs
  you to pass the woods, and the spoiler log says where it is.

The rooms around the clearing are redrawn.

## How it works

`patches/controls.asm` replaces the game's joypad reading. To read the extra buttons it sends
the Super Game Boy "2 players" command, which the custom core also accepts in Game Boy Color
mode; the extra buttons then arrive as player 2. When an extra button is pressed, its item is
swapped into the A or B slot for as long as it's needed, and swapped back when A/B need their
own item or when you open the pause screen — so the inventory layout never changes.
