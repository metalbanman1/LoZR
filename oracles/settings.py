"""The settings of the Oracles randomizer, grouped in sections like LADXR's (same Setting class, same short strings)."""
from settings import Setting

DUNGEON_ITEM_OPTIONS = [('', '', 'Own dungeon'), ('anywhere', 'a', 'Anywhere'), ('removed', 'r', 'Removed')]


def _check(key, short_key, label, description, default=True):
    return Setting(key, 'Checks', short_key, label, default=default, description=description)


class OraclesSettings:
    def __init__(self):
        self.__all = [
            Setting('seed', 'Main', '<', 'Seed', placeholder='Leave empty for random seed', default="", aesthetic=True,
                description="""For multiple people to generate the same randomization result, enter the generated seed number here.
Note, not all strings are valid seeds."""),
            Setting('logic', 'Main', 'L', 'Logic', options=[('', '', 'Normal'), ('hard', 'h', 'Hard'), ('nologic', 'n', 'No logic')], default='',
                description="""Affects where items are allowed to be placed.
[Normal] Playable without tricks or glitches.
[Hard] Harder tricks may be needed.
[No logic] Items can be anywhere. The seed may not be beatable."""),
            Setting('mixing', 'Main', 'X', 'Item mixing', options=[('', '', 'Per game'), ('mixed', 'm', 'Mixed')], default='',
                description="""[Per game] Each game's items stay in that game.
[Mixed] Items of both games can be anywhere in either game."""),

            _check('chests', 'c', 'Chests', 'Chests outside dungeons hold random items. (Dungeon chests are always random.)'),
            _check('heartpieces', 'h', 'Heart containers', 'Heart containers and pieces of heart are random items.'),
            _check('npcgifts', 'n', 'NPC gifts', 'Items given by people are random.'),
            _check('standing', 'i', 'Items on the ground', 'Items found lying around (keys, the Rusty Bell, a ring...) are random.'),
            _check('essences', 'e', 'Essences', 'Essences are random items, and the essences can be anywhere.'),
            _check('trading', 't', 'Trading sequence', 'Each step of the trading sequences gives a random item.'),
            _check('shops', 's', 'Shops', 'Shop items are random.'),
            _check('rings', 'r', 'Rings', 'All 64 rings are items, without secret codes.'),
            _check('gasha', 'g', 'Gasha spots', 'The first nut of each gasha spot gives a random item.'),
            _check('dig', 'd', 'Dig spots', 'Fixed dig spots give random items.'),
            _check('minigames', 'm', 'Minigame prizes', 'Minigame prizes are random items.'),
            _check('maple', 'p', "Maple's drops", "Maple's special drops are random items."),
            _check('linked', 'k', 'Linked-game checks', 'The checks of a linked game (secret rewards, Hero\'s Cave) are random items.'),

            Setting('smallkeys', 'Dungeon items', 'K', 'Small keys', options=DUNGEON_ITEM_OPTIONS, default='',
                description="""[Own dungeon] Small keys are in their own dungeon.
[Anywhere] Small keys can be anywhere.
[Removed] No small keys: locked doors are open."""),
            Setting('bosskeys', 'Dungeon items', 'B', 'Boss keys', options=DUNGEON_ITEM_OPTIONS, default='',
                description="""[Own dungeon] Boss keys are in their own dungeon.
[Anywhere] Boss keys can be anywhere.
[Removed] No boss keys: boss doors are open."""),
            Setting('mapscompasses', 'Dungeon items', 'M', 'Maps and compasses', options=DUNGEON_ITEM_OPTIONS, default='',
                description="""[Own dungeon] Maps and compasses are in their own dungeon.
[Anywhere] Maps and compasses can be anywhere.
[Removed] You start with every map and compass."""),

            Setting('shopprices', 'Shops', 'P', 'Shop prices', options=[('', '', 'Vanilla'), ('cheap', 'c', 'Cheap'), ('mid', 'm', 'Mid'), ('expensive', 'e', 'Expensive'), ('random', 'r', 'Random')], default='',
                description="""Randomize the shop prices of key items.
[Cheap] 10-100 rupees.
[Mid] 100-300 rupees.
[Expensive] 300-999 rupees.
[Random] 0-999 rupees.
The Subrosia Market uses ore chunks."""),

            Setting('seasons', 'World', 'S', 'Seasons', options=[('', '', 'Vanilla'), ('random', 'r', 'Random')], default='',
                description="""The season each area of Holodrum has before you change it.
[Random] Each area starts in a random season."""),
            Setting('portals', 'World', 'O', 'Subrosia portals', options=[('', '', 'Vanilla'), ('shuffled', 's', 'Shuffled')], default='',
                description="""[Shuffled] The portals between Holodrum and Subrosia lead to random places."""),
            Setting('dungeonentrances', 'World', 'D', 'Dungeon entrances', options=[('', '', 'Vanilla'), ('shuffled', 's', 'Shuffled')], default='',
                description="""[Shuffled] Each dungeon entrance leads to a random dungeon of the same game."""),
            Setting('companion', 'World', 'C', 'Animal companion', options=[('', '', 'Random'), ('ricky', 'r', 'Ricky'), ('dimitri', 'd', 'Dimitri'), ('moosh', 'm', 'Moosh')], default='',
                description="""Which animal companion helps you in each game."""),
            Setting('seedtrees', 'World', 'T', 'Seed trees', options=[('', '', 'Vanilla'), ('shuffled', 's', 'Shuffled')], default='',
                description="""[Shuffled] Each seed tree grows a random kind of seed."""),
        ]
        self.__by_key = {s.key: s for s in self.__all}
        short_keys = set()
        for s in self.__all:
            assert s.short_key not in short_keys, s.label
            short_keys.add(s.short_key)

    def __getattr__(self, item):
        return self.__by_key[item].value

    def __setattr__(self, key, value):
        if not key.startswith("_") and key in self.__by_key:
            self.__by_key[key].set(value)
        else:
            super().__setattr__(key, value)

    def __iter__(self):
        return iter(self.__all)

    def loadShortString(self, value):
        for setting in self.__all:
            if isinstance(setting.default, bool):
                setting.value = setting.default
        index = 0
        while index < len(value):
            key = value[index]
            index += 1
            for setting in self.__all:
                if setting.short_key != key:
                    continue
                if isinstance(setting.default, bool):
                    setting.value = not setting.default  # a check in the string is the opposite of its default
                elif setting.options:
                    for option_key, option_short, option_label in setting.options:
                        if option_key != setting.default and value[index:].startswith(option_short):
                            setting.value = option_key
                            index += len(option_short)
                            break
                else:
                    end_of_param = value.find(">", index)
                    setting.set(value[index:end_of_param])
                    index = end_of_param + 1

    def getShortString(self):
        result = ""
        for setting in self.__all:
            if isinstance(setting.default, bool):
                if setting.value != setting.default:
                    result += setting.short_key
            elif setting.value != setting.default:
                result += setting.short_key + setting.getShortValue()
        return result

    def toJson(self):
        return [s.toJson() for s in self.__all]
