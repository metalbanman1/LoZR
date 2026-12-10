"""Item names as the games show them (at most 16 characters: a line of a text box), for texts the randomizer
writes, such as the shop item it sells. Items not listed get their logic name with capitals."""

NAME_LENGTH = 16

NAMES = {
    "feather": "Roc's Feather",
    "bracelet": "Power Bracelet",
    "satchel": "Seed Satchel",
    "cane": "Cane of Somaria",
    "magnet gloves": "Magnetic Gloves",
    "harp": "Harp of Ages",
    "spring": "Rod of Seasons",
    "summer": "Rod of Seasons",
    "autumn": "Rod of Seasons",
    "winter": "Rod of Seasons",
    "fool's ore": "Fool's Ore",
    "sword": "Sword",
    "piece of heart": "Piece of Heart",
    "heart container": "Heart Container",
    "bombs, 10": "10 Bombs",
    "ember tree seeds": "Ember Seeds",
    "scent tree seeds": "Scent Seeds",
    "pegasus tree seeds": "Pegasus Seeds",
    "gale tree seeds": "Gale Seeds",
    "mystery tree seeds": "Mystery Seeds",
    "dimitri's flute": "Dimitri's Flute",
    "moosh's flute": "Moosh's Flute",
    "ricky's flute": "Ricky's Flute",
    "ricky's gloves": "Ricky's Gloves",
    "x-shaped jewel": "X-Shaped Jewel",
    "member's card": "Member's Card",
    "master's plaque": "Master's Plaque",
    "like-like ring": "Like Like Ring",
    "book of seals": "Book of Seals",
    "goron letter": "Letter",
    "slate": "Slate",
}


def displayName(item):
    if item in NAMES:
        name = NAMES[item]
    elif item.startswith("rupees, "):
        amount = item.split(", ")[1]
        name = "1 Rupee" if amount == "1" else "%s Rupees" % amount
    elif item[:1] == "d" and item[1:2].isdigit():
        # d3 small key -> D3 Small Key; d6 present compass -> D6 Compass
        words = [w for w in item.split() if w not in ("present", "past")]
        name = " ".join(w.upper() if i == 0 else w.capitalize() for i, w in enumerate(words))
        if len(name) > NAME_LENGTH:
            name = name.replace("Dungeon ", "")
    else:
        name = " ".join(w if w[:1].isupper() else w.capitalize() for w in item.split())
    assert len(name) <= NAME_LENGTH, name
    return name
