from locations.items import *
import explorer
from utils import formatText


hint_text_ids = [
    # Overworld owl statues
    0x1B6, 0x1B7, 0x1B9, 0x1BA, 0x1BB, 0x1BC, 0x1BD, 0x1BE, 0x22D,

    0x288, 0x280,  # D1
    0x28A, 0x289, 0x281,  # D2
    0x282, 0x28C, 0x28B,  # D3
    0x283,  # D4
    0x28D, 0x284,  # D5
    0x285, 0x28F, 0x28E,  # D6
    0x291, 0x290, 0x286,  # D7
    0x293, 0x287, 0x292,  # D8
    0x263,  # D0

    # Hint books
    0x267,  # color dungeon
    0x201,  # Pre open: 0x200
    0x203,  # Pre open: 0x202
    0x205,  # Pre open: 0x204
    0x207,  # Pre open: 0x206
    0x209,  # Pre open: 0x208
    0x20B,  # Pre open: 0x20A
]

hint_items = {POWER_BRACELET, SHIELD, BOW, HOOKSHOT, MAGIC_ROD, PEGASUS_BOOTS, OCARINA, FEATHER, SHOVEL,
              MAGIC_POWDER, BOMB, SWORD, FLIPPERS, TAIL_KEY, ANGLER_KEY, FACE_KEY,
              BIRD_KEY, SLIME_KEY, GOLD_LEAF, BOOMERANG, BOWWOW, ROOSTER, SONG1, SONG2, SONG3}

hints = [
    "{0} is at {1}",
    "If you want {0} start looking in {1}",
    "{1} holds {0}",
    "They say that {0} is at {1}",
    "You might want to look in {1} for a secret",
]
useless_hint = [
    ("Egg", "Mt. Tamaranch"),
    ("Marin", "Mabe Village"),
    ("Marin", "Mabe Village"),
    ("Witch", "Koholint Prairie"),
    ("Mermaid", "Martha's Bay"),
    ("Nothing", "Tabahl Wasteland"),
    ("Animals", "Animal Village"),
    ("Sand", "Yarna Desert"),
]


def addHints(rom, rnd, spots):
    spots = list(sorted(filter(lambda spot: spot.item in hint_items, spots), key=lambda spot: spot.nameId))
    text_ids = hint_text_ids.copy()
    rnd.shuffle(text_ids)
    for text_id in text_ids:
        if len(spots) > 0:
            spot_index = rnd.randint(0, len(spots) - 1)
            spot = spots.pop(spot_index)
            hint = rnd.choice(hints).format("{%s}" % (spot.item), spot.metadata.area)
        else:
            hint = rnd.choice(hints).format(*rnd.choice(useless_hint))
        rom.texts[text_id] = formatText(hint)

    for text_id in range(0x200, 0x20C, 2):
        rom.texts[text_id] = formatText("Read this book?", ask="YES  NO")



# --- Hint styles (settings.hints): '' specific (addHints above), 'off', 'vague', 'hero', 'mixed' ---

JUNK_ITEMS = {SEASHELL, HEART_PIECE, HEART_CONTAINER, BAD_HEART_CONTAINER, MEDICINE, RED_TUNIC, BLUE_TUNIC,
              ARROWS_10, SINGLE_ARROW, MAX_ARROWS_UPGRADE, MAX_BOMBS_UPGRADE, MAX_POWDER_UPGRADE, MAX_RUPEES}
JUNK_PREFIXES = ("RUPEES_", "MAP", "COMPASS", "STONE_BEAK", "TRAP_", "RUPOOR_", "MINUS_")
OWL_HINT_COUNT = 30  # hint_text_ids: 30 owl statues first, then the 7 library books

AREA_RIDDLES = {
    "Mabe Village": "the dreamer's village",
    "Toronbo Shores": "the shore where the hero woke",
    "Mysterious Woods": "the woods of the raccoon",
    "Koholint Prairie": "the field of the restless dead",
    "Ukuku Prairie": "the field where telephones ring",
    "Goponga Swamp": "the swamp of biting flowers",
    "Tal Tal Heights": "the heights below the egg",
    "Tal Tal Mountains": "the stormy peaks",
    "Kanalet Castle": "the castle of golden leaves",
    "Animal Village": "the village where animals talk",
    "Martha's Bay": "the bay of the mermaid",
    "Yarna Desert": "the sands of the great worm",
    "Donut Plains": "the plains around the pond",
    "Pothole Field": "the field full of holes",
    "Rapids Ride": "the wild river",
    "Southern Face Shrine": "the ruins of the south",
    "Tail Cave": "the cave of the tail",
    "Bottle Grotto": "the grotto of the genie",
    "Key Cavern": "the cavern of keys",
    "Angler's Tunnel": "the tunnel of the fisher",
    "Catfish's Maw": "the belly of the great fish",
    "Face Shrine": "the shrine of faces",
    "Eagle's Tower": "the tower of the bird",
    "Turtle Rock": "the rock that breathes fire",
    "Color Dungeon": "the dungeon of colors",
}

# Vague hints describe an item by a group it shares with other items, so it could be either of them.
ITEM_GROUPS = [
    ("a weapon", {SWORD, BOW, MAGIC_ROD, BOOMERANG, BOMB, BOWWOW}),
    ("a way over obstacles", {FEATHER, HOOKSHOT, PEGASUS_BOOTS, ROOSTER}),
    ("a tool of strength or toil", {POWER_BRACELET, SHOVEL}),
    ("gear for the hero", {SHIELD, FLIPPERS}),
    ("something magical", {MAGIC_POWDER, OCARINA, TOADSTOOL}),
    ("a key to a hidden place", {TAIL_KEY, ANGLER_KEY, FACE_KEY, BIRD_KEY, SLIME_KEY}),
    ("a forgotten melody", {SONG1, SONG2, SONG3}),
    ("something to trade", {TRADING_ITEM_YOSHI_DOLL, TRADING_ITEM_RIBBON, TRADING_ITEM_DOG_FOOD, TRADING_ITEM_BANANAS,
                            TRADING_ITEM_STICK, TRADING_ITEM_HONEYCOMB, TRADING_ITEM_PINEAPPLE, TRADING_ITEM_HIBISCUS,
                            TRADING_ITEM_LETTER, TRADING_ITEM_BROOM, TRADING_ITEM_FISHING_HOOK, TRADING_ITEM_NECKLACE,
                            TRADING_ITEM_SCALE, TRADING_ITEM_MAGNIFYING_GLASS, GOLD_LEAF}),
]


def _isJunk(item):
    return item in JUNK_ITEMS or item.startswith(JUNK_PREFIXES)


def _vagueItem(item):
    for name, items in ITEM_GROUPS:
        if item in items:
            return name
    if item.startswith("KEY") or item.startswith("NIGHTMARE_KEY"):
        return "a key"
    if item.startswith("INSTRUMENT"):
        return "an instrument of the sirens"
    if "_OPENED" in item:
        return "a way into a dungeon"
    return "something useful"


def _ownDungeonKey(spot):
    """A small or nightmare key in its own dungeon (always there, so not a useful hint)."""
    item = spot.item
    if not (item.startswith("KEY") or item.startswith("NIGHTMARE_KEY")) or not item[-1].isdigit():
        return False
    return spot.location.dungeon is not None and spot.location.dungeon == int(item[-1])


def requiredSpots(logic, spots):
    """Spots whose item is needed to beat the game: without it, the Wind Fish can no longer be reached."""
    def beatable():
        e = explorer.Explorer()
        e.visit(logic.start)
        return logic.windfish in e.getAccessableLocations()

    if not beatable():
        return []
    required = []
    for spot in spots:
        if spot.item is None or _isJunk(spot.item):
            continue
        item = spot.item
        spot.item = None
        try:
            if not beatable():
                required.append(spot)
        finally:
            spot.item = item
    return required


def _itemSpotsInOrder(rnd, spots, required):
    """Spots to give item hints about: the needed items first (each item once), then other important items, then
    other copies of items already in the list."""
    first = required.copy()
    rnd.shuffle(first)
    others = [spot for spot in spots if spot.item in hint_items and spot not in required]
    rnd.shuffle(others)
    result, seen, again = [], set(), []
    for spot in first + others:
        if spot.item not in seen:
            seen.add(spot.item)
            result.append(spot)
        else:
            again.append(spot)
    return result + again  # other copies of an item (second sword, bracelet, ...) last


def _vagueHints(rnd, item_spots):
    return [("They say that %s rests in %s." % (_vagueItem(spot.item), AREA_RIDDLES.get(spot.metadata.area, spot.metadata.area)), spot.item)
            for spot in item_spots]


def _specificHints(rnd, item_spots):
    return [(rnd.choice(hints).format("{%s}" % spot.item, spot.metadata.area), spot.item) for spot in item_spots]


def _heroHints(rnd, spots, required):
    areas = sorted({spot.metadata.area for spot in spots})
    needed = {spot.metadata.area for spot in required}
    useful = {spot.metadata.area for spot in spots if spot.item in hint_items}
    result = ["They say that %s is on the way of the hero." % name for name in areas if name in needed]
    result += ["They say that %s is a foolish choice." % name for name in areas if name not in needed and name not in useful]
    rnd.shuffle(result)
    return result


def addStyledHints(rom, rnd, logic, style):
    """Hints on the owl statues and library books for settings.hints 'off', 'vague', 'hero' or 'mixed'."""
    count = len(hint_text_ids)
    if style == 'off':
        texts = ["Hoot! You will have to find your own way."] * OWL_HINT_COUNT
        texts += ["The pages are blank."] * (count - OWL_HINT_COUNT)
    else:
        spots = [spot for spot in logic.iteminfo_list
                 if spot.item is not None and len(spot.getOptions()) > 1 and spot.metadata.area]
        required = [spot for spot in requiredSpots(logic, spots) if not _ownDungeonKey(spot)]
        item_spots = _itemSpotsInOrder(rnd, spots, required)
        hero = _heroHints(rnd, spots, required)
        if style == 'vague':
            texts = [text for text, item in _vagueHints(rnd, item_spots)]
        elif style == 'hero':
            # Like OoT, hints repeat when there are more spots than areas to hint
            texts = hero * (count // max(1, len(hero)) + 1) if hero else []
        else:  # mixed: every spot gets a random kind of hint, no item hinted twice
            pools = [_vagueHints(rnd, item_spots), _specificHints(rnd, item_spots), [(text, None) for text in hero]]
            texts, hinted = [], set()
            while len(texts) < count and any(pools):
                pool = rnd.choice([pool for pool in pools if pool])
                text, item = pool.pop(0)
                if item is not None and item in hinted:
                    continue
                hinted.add(item)
                texts.append(text)
        texts = texts[:count]
        while len(texts) < count:
            texts.append(rnd.choice(hints).format(*rnd.choice(useless_hint)))
        rnd.shuffle(texts)

    for text_id, text in zip(hint_text_ids, texts):
        rom.texts[text_id] = formatText(text)
    for text_id in range(0x200, 0x20C, 2):
        rom.texts[text_id] = formatText("Read this book?", ask="YES  NO")
    return texts
