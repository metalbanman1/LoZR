import random

from assembler import ASM
from locations.constants import CHEST_ITEMS
from locations.items import ARROWS_10, MEDICINE, RUPEES_20, RUPEES_50, SINGLE_ARROW
from utils import formatText


FISH_STATUS = 0xDAB1    # the room status of the fishing game (room $2B1): $10 its check, with skipFishing 1-8 the other fish
FISH_CHECK, FISH_JUNK = 0x10, (0x01, 0x02, 0x04, 0x08)
JUNK = (RUPEES_20, RUPEES_20, RUPEES_20, RUPEES_50, ARROWS_10, SINGLE_ARROW, MEDICINE)  # 4 of these


def updateFinishingMinigame(rom):
    rom.patch(0x04, 0x26BE, 0x26DF, ASM("""
        ld   a, $0E ; GiveItemAndMessageForRoom
        rst  8
        
        ; Mark selection as stopping minigame, as we are not asking a question.
        ld   a, $01
        ld   [$C177], a
        
        ; Check if we got rupees from the item skip getting rupees from the fish.
        ld   a, [$DB90]
        ld   hl, $DB8F
        or   [hl]
        jp   nz, $66FE
    """), fill_nop=True)


def skipFishing(rom, seed, dialogs):
    """Setting skipfishing: no fishing game, 10 rupees buy the next of the fisherman's 5 fish: his check and 4 junk items, in
    the seed's order. To be called once the items are in the ROM. His code (04:5FD8) and the game's (04:60A4), which nothing
    needs any more."""
    rnd = random.Random("skipfishing" + seed.hex())
    fish = [(FISH_CHECK, rom.banks[0x3E][0x3800 + 0x2B1])] + [(mask, CHEST_ITEMS[item]) for mask, item in zip(FISH_JUNK, rnd.sample(JUNK, 4))]
    rnd.shuffle(fish)
    rom.texts[0x45] = formatText("Too busy to fish, little buddy? Take one of mine for 10 {RUPEES}!", ask="Buy Not Now")
    rom.texts[0x47] = formatText("That was my last fish, little buddy!")
    labels = {}
    code = ASM("""
        ret                     ; (the fishing game's own handler)
    Talk:                       ; Link talks to him
        ld   a, [$%(status)04X]
        and  $1F
        cp   $1F
        ld   a, $47
        jp   z, $2385           ; OpenDialogInTable0: sold out
        ld   a, $02
        ld   [$C167], a
        ld   a, $45
        call $2385
        jp   IncrementEntityState
    Sell:                       ; Link has paid; his state is 2 (Show)
        push bc
        ld   hl, Fish
        ld   a, [$%(status)04X]
        ld   d, a
    nextFish:                   ; (one is left: Talk)
        ld   a, [hl+]
        ld   e, a
        and  d
        ld   a, [hl+]
        jr   nz, nextFish
        ldh  [$FFF1], a
        ld   a, d
        or   e
        ld   [$%(status)04X], a
        ld   hl, $C2D0          ; wEntitiesPrivateState3Table: the item, for Show
        add  hl, bc
        ldh  a, [$FFF1]
        ld   [hl], a
        ld   hl, $C2E0          ; wEntitiesTransitionCountdownTable
        add  hl, bc
        ld   [hl], $30
        xor  a
        ld   [$C167], a
        ld   a, $01             ; JINGLE_TREASURE_FOUND
        ldh  [$FFF2], a
        ld   a, $02             ; GiveItemFromChest
        rst  8
        ld   a, $%(message)02X
        rst  8
        pop  bc
        ret
    Show:                       ; the item above him, until a moment after its text is read
        ld   hl, $C2D0
        add  hl, bc
        ld   a, [hl]
        ldh  [$FFF1], a
        ldh  a, [$FFEC]         ; hActiveEntityVisualPosY
        sub  $10
        ldh  [$FFEC], a
        ld   a, $01             ; RenderChestItem
        rst  8
        ld   hl, $C2E0
        add  hl, bc
        ld   a, [$C19F]         ; wDialogState
        and  a
        jr   z, noText
        ld   [hl], $30
    noText:
        ld   a, [hl]
        and  a
        ret  nz
        ld   hl, $C290          ; wEntitiesStateTable: he can be talked to again
        add  hl, bc
        ld   [hl], a
        ret
    Fish:
        db   %(fish)s
    """ % {"status": FISH_STATUS, "message": 0x03 if dialogs else 0x18,  # ItemMessage, or for dungeon items only
           "fish": ", ".join("$%02X, $%02X" % f for f in fish)}, 0x60A4, labels)
    assert 0x60A4 + len(code) // 2 <= 0x61F0, len(code) // 2  # (patches/bingo.py's fishing goal patches 04:61F7)
    rom.patch(0x04, 0x20A4, 0x20A4 + len(code) // 2, code)
    rom.patch(0x04, 0x1FE2, ASM("ld a, $02\nld [$C167], a\nld a, $45\ncall $2385\njp $3B12"), ASM("jp $%04X" % labels["Talk"]), fill_nop=True)
    rom.patch(0x04, 0x2032, ASM("ld a, $47\njp $2385"), ASM("jp $%04X" % labels["Sell"]), fill_nop=True)
    rom.patch(0x04, 0x2041, ASM("ld a, [$C19F]\nand a\nret nz\ncall $3E83\njp $67FB"), ASM("jp $%04X" % labels["Show"]), fill_nop=True)
