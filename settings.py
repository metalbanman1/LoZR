import string
from typing import List, Tuple, Optional, Union
import os
import json


class Setting:
    def __init__(self, key: str,
                 category: str, short_key: str, label: str, *,
                 description: str, aesthetic: bool = False, options: Optional[List[Tuple[str, str, str]]] = None,
                 default: Optional[Union[bool, float, str]] = None, placeholder: Optional[str] = None,
                 visible_if: Optional[List[str]] = None, needs_core: Union[bool, List[str]] = False):
        if options:
            assert default in [option_key for option_key, option_short, option_label in options], f"{default} not in {options}"
            short_options = set()
            for option_key, option_short, option_label in options:
                assert option_short != "" or option_key == default, f"No short option for non default {label}:{option_key}"
                assert option_short not in short_options, "Duplicate short option value..."
                short_options.add(option_short)

        self.key = key
        self.category = category
        self.short_key = short_key
        self.label = label
        self.description = description
        self.aesthetic = aesthetic
        self.options = options
        self.default = default
        self.placeholder = placeholder
        self.visible_if = visible_if
        # The LoZR RetroArch core (the custom SameBoy) is needed: True for any value but the default, or the values
        self.needs_core = needs_core

        self.value = default

    def set(self, value):
        if isinstance(self.default, bool):
            if not isinstance(value, bool):
                value = bool(int(value))
        elif not isinstance(value, type(self.default)):
            try:
                value = type(self.default)(value)
            except ValueError:
                raise ValueError(f"{value} is not an accepted value for {self.key} setting")
        if self.options:
            if value not in [k for k, s, v in self.options]:
                raise ValueError(f"{value} is not an accepted value for {self.key} setting: {','.join(k for k, s, v in self.options)}")
        self.value = value

    def getShortValue(self):
        if self.options:
            for option_key, option_short, option_label in self.options:
                if self.value == option_key:
                    return option_short
        return str(self.value) + "~"

    def toJson(self):
        result = {
            "key": self.key,
            "category": self.category,
            "short_key": self.short_key,
            "label": self.label,
            "description": self.description,
            "aesthetic": self.aesthetic,
            "default": self.default,
        }
        if self.options:
            result["options"] = [{"key": option_key, "short": option_short, "label": option_label} for option_key, option_short, option_label in self.options]
            for option in result["options"]:
                if "|" in option["label"]:
                    option["label"], _, option["meta"] = option["label"].partition("|")
        if self.placeholder:
            result["placeholder"] = self.placeholder
        if self.visible_if:
            result["visible_if"] = self.visible_if
        if self.needs_core:
            result["needs_core"] = self.needs_core
        return result

    def needsCore(self):
        if isinstance(self.needs_core, list):
            return self.value in self.needs_core
        return bool(self.needs_core) and self.value != self.default


class Settings:
    def __init__(self):
        gfx_options = [('', '', 'Default')]
        gfx_path = os.path.join(os.path.dirname(__file__), "gfx")
        for filename in sorted(os.listdir(gfx_path)):
            if filename in {"template.png", "template_extended.png", "template_extended2.png"}:
                continue
            if filename.endswith(".bin"):
                label = filename[:-4]
                meta_data = None
                try:
                    meta_data = open(os.path.join(os.path.dirname(__file__), "gfx", filename + ".txt"), "rt").read()
                    if not meta_data.startswith("{"):
                        meta_data = open(os.path.join(os.path.dirname(__file__), "gfx", meta_data), "rt").read()
                    meta_data = json.loads(meta_data)
                    label = f"{label}|{meta_data['name']}"
                except Exception as e:
                    pass
                gfx_options.append((filename, filename + "~", label))
            if filename.endswith(".png") and not filename.endswith(".bin.png"):
                gfx_options.append((filename, filename + "~", label))
            

        self.__all = [
            Setting('seed', 'Main', '_s', 'Seed', placeholder='Leave empty for random seed', default="",
                description="""For multiple people to generate the same randomization result, enter the generated seed number here.
Note, not all strings are valid seeds."""),
            Setting('logic', 'Main', 'L', 'Logic', options=[('casual', 'c', 'Casual'), ('', '', 'Normal'), ('hard', 'h', 'Hard'), ('glitched', 'g', 'Glitched'), ('hell', 'H', 'Hell'), ('nologic', 'n', 'No logic')], default='',
                description="""Affects where items are allowed to be placed.
[Casual] Same as normal, except that a few more complex options are removed, like removing bushes with powder and killing enemies with powder or bombs. With wallets enabled, wallets are filled when gathered, up to 999.
[Normal] playable without using any tricks or glitches. Requires nothing to be done outside of normal item usage.
[Hard] More advanced techniques may be required, but glitches are not. Examples include tricky jumps, killing enemies with only pots and skipping keys with smart routing.
[Glitched] Advanced glitches and techniques may be required, but extremely difficult or tedious tricks are not required. Examples include Bomb Triggers, Super Jumps and Jesus Jumps.
[Hell] Obscure and hard techniques may be required. Examples include featherless jumping with Pegasus Boots and/or Hookshot, sequential pit buffers and unclipped superjumps. Things in here can be extremely hard to do or very time consuming. Only insane people go for this.
[No logic] Items can be anywhere. The seed may not be beatable."""),
            Setting('forwardfactor', 'Main', 'F', 'Forward Factor', default=0.0,
                description="Forward item weight adjustment factor, lower values generate more rear heavy seeds while higher values generate front heavy seeds. Default is 0.5."),
            Setting('accessibility', 'Main', 'A', 'Accessibility', options=[('all', 'a', '100% Locations'), ('goal', 'g', 'Beatable')], default='all',
                description="""
[100% Locations] Guaranteed that every single item can be reached and gained.
[Beatable] Only guarantees that the game is beatable. Certain items/chests might never be reachable."""),
            Setting('race', 'Main', 'V', 'Race mode', default=False,
                description="""
Spoiler logs can not be generated for ROMs generated with race mode enabled, and seed generation is slightly different."""),
#             Setting('spoilerformat', 'Main', 'Spoiler Format', options=[('none', 'None'), ('text', 'Text'), ('json', 'JSON')], default='none',
#                 description="""Affects how the spoiler log is generated.
# [None] No spoiler log is generated. One can still be manually dumped later.
# [Text] Creates a .txt file meant for a human to read.
# [JSON] Creates a .json file with a little more information and meant for a computer to read.""")
            Setting('heartpiece', 'Items', 'h', 'Randomize heart pieces', default=True,
                description='Includes heart pieces in the item pool'),
            Setting('startitem1', 'Items', '_1', 'Starting item 1', options=[('', '', 'None'), ('SWORD', 's', 'Sword'), ('SHIELD', 'h', 'Shield'), ('POWER_BRACELET', 'p', 'Power Bracelet'), ('FEATHER', 'f', "Roc's Feather"), ('PEGASUS_BOOTS', 'b', 'Pegasus Boots'), ('BOMB', 'o', 'Bombs'), ('BOW', 'w', 'Bow'), ('HOOKSHOT', 'k', 'Hookshot'), ('MAGIC_ROD', 'r', 'Magic Rod'), ('BOOMERANG', 'g', 'Boomerang'), ('SHOVEL', 'v', 'Shovel'), ('MAGIC_POWDER', 'm', 'Magic Powder'), ('FLIPPERS', 'l', 'Flippers'), ('OCARINA', 'c', 'Ocarina')], default='',
                description="Start with this item. It's taken out of the item pool, and the logic counts it."),
            Setting('startitem2', 'Items', '_2', 'Starting item 2', options=[('', '', 'None'), ('SWORD', 's', 'Sword'), ('SHIELD', 'h', 'Shield'), ('POWER_BRACELET', 'p', 'Power Bracelet'), ('FEATHER', 'f', "Roc's Feather"), ('PEGASUS_BOOTS', 'b', 'Pegasus Boots'), ('BOMB', 'o', 'Bombs'), ('BOW', 'w', 'Bow'), ('HOOKSHOT', 'k', 'Hookshot'), ('MAGIC_ROD', 'r', 'Magic Rod'), ('BOOMERANG', 'g', 'Boomerang'), ('SHOVEL', 'v', 'Shovel'), ('MAGIC_POWDER', 'm', 'Magic Powder'), ('FLIPPERS', 'l', 'Flippers'), ('OCARINA', 'c', 'Ocarina')], default='',
                description="Start with this item. It's taken out of the item pool, and the logic counts it."),
            Setting('pseudoboots', 'Items', '_b', 'Pseudo boots', default=False,
                description='Double tap a direction to run, even without the Pegasus Boots. The logic still expects the real boots.'),
            Setting('bootsbreak', 'Items', '_x', 'Boots break walls', default=False,
                description="Real boots break bombable walls. Changes logic."),
            Setting('layeredhearts', 'Items', '_L', 'Layered hearts', default=False,
                description="Blue mail doubles your hearts instead of halving damage. The acorn adds gold hearts until they're used up. Both mails combine into purple mail."),
            Setting('goldenleaves', 'Items', '_g', '1 golden leaf', default=False,
                description='Only need 1 golden leaf for Richard.'),
            Setting('mysteryitems', 'Items', '_Q', 'Mystery items', default=False,
                description='Items on the ground show as a "?" until you pick them up. Shops and chests stay as they are.'),
            Setting('traps', 'Items', '_t', 'Traps', options=[('', '', 'Off'), ('few', 'f', 'Few'), ('many', 'm', 'Many')], default='',
                description="""Some junk items become traps disguised as real items.
[Few] 10% of the junk.
[Many] 25% of the junk."""),
            Setting('trapdamage', 'Items', '-d', 'Damage traps', options=[('off', 'n', 'Off'), ('easy', 'e', 'Easy'), ('medium', '', 'Medium'), ('hard', 'h', 'Hard'), ('insane', 'i', 'Insane'), ('random', 'r', 'Random')], default='medium',
                visible_if=['traps', 'few', 'many'],
                description="""[Easy] 1 heart. [Medium] 3. [Hard] 8. [Insane] Death. [Random] 1 heart to death."""),
            Setting('trapfreeze', 'Items', '-f', 'Freeze traps', options=[('off', '', 'Off'), ('easy', 'e', 'Easy'), ('medium', 'm', 'Medium'), ('hard', 'h', 'Hard'), ('insane', 'i', 'Insane')], default='off',
                visible_if=['traps', 'few', 'many'],
                description="""Link freezes up to 3 seconds, losing hearts. Mash to break free.
[Easy] 1 heart/s. [Medium] 2. [Hard] 4. [Insane] 8."""),
            Setting('traprupoor', 'Items', '-u', 'Rupoors', options=[('off', 'n', 'Off'), ('easy', '', 'Easy'), ('medium', 'm', 'Medium'), ('hard', 'h', 'Hard'), ('insane', 'i', 'Insane'), ('random', 'r', 'Random')], default='easy',
                visible_if=['traps', 'few', 'many'],
                description="""[Easy] 5-50. [Medium] 20-100. [Hard] 50-200. [Insane] 100-500. [Random] 1 to all (999 in Casual).
Casual may need up to 100 farmed rupees."""),
            Setting('trapinvert', 'Items', '-i', 'Inverted controls traps', default=False,
                visible_if=['traps', 'few', 'many'],
                description='Directions flip for 20 seconds.'),
            Setting('trapambush', 'Items', '-a', 'Ambush traps', default=False,
                visible_if=['traps', 'few', 'many'],
                description='Enemies drop in around Link.'),
            Setting('traplock', 'Items', '-l', 'Item lock traps', default=False,
                visible_if=['traps', 'few', 'many'],
                description="Link turns gray and can't use items for 15 seconds."),
            Setting('trapminus', 'Items', '-m', 'Minus drops', default=False,
                visible_if=['traps', 'few', 'many'],
                description='Bombs, arrows and powder (1 to 60) or hearts (1 to 3) that you lose instead of get.'),
            Setting('wallets', 'Items', '0', 'Wallets', options=[('', '', 'Off'), ('on', 'o', 'On'), ('nowallet', 'n', 'Start without wallet')], default='',
                description="""Changes how Link carries rupees. Adds the small, large and tycoon wallets to the game and to the logic, and new rupee counts as drops and chest rewards.
[On] Start with the small wallet (99 rupees).
[Start without wallet] Link can't carry rupees until the first wallet is found. (Potential for unbeatable seeds in No logic with honest mode.)"""),
            Setting('seashells', 'Items', 's', 'Randomize hidden seashells', default=True,
                description='Randomizes the secret sea shells hiding in the ground/trees/mansion. (Chests are always randomized.)'),
            Setting('seashellsensor', 'Items', '_h', 'Seashell sensor', default=False,
                description='A sound plays when you enter a screen with a seashell spot you have not found yet.'),
            Setting('heartcontainers', 'Items', 'H', 'Randomize heart containers', default=True,
                description='Includes boss heart container drops in the item pool'),
            Setting('instruments', 'Items', 'I', 'Randomize instruments', default=False,
                description='Instruments are placed on random locations, dungeon goal will just contain a random item.'),
            Setting('tradequest', 'Items', 'T', 'Randomize trade quest', default=True,
                description='Trade quest items are randomized, each NPC takes its normal trade quest item, but gives a random item.'),
            Setting('witch', 'Items', 'W', 'Randomize item given by the witch', default=True,
                description='Adds both the Toadstool and the reward for giving the Toadstool to the witch to the item pool.'),
            Setting('skipfishing', 'Items', '_j', 'Skip fishing', default=False,
                description='Pay the fisherman 10 rupees for one of his 5 fish, no fishing needed. One holds his check, the others junk (no traps).'),
            Setting('rooster', 'Items', 'R', 'Add the rooster', default=True,
                description='Adds the rooster to the item pool. Without this option, the rooster spot is still a check giving an item. But you will never find the rooster. In that case, any rooster spot is accessible without rooster by other means.'),
            Setting('boomerang', 'Items', 'Z', 'Boomerang trade', options=[('default', 'd', 'Normal'), ('trade', 't', 'Trade'), ('gift', 'g', 'Gift')], default='gift',
                description="""
[Normal] Requires Magnifying Lens to get the Boomerang.
[Trade] Allows to trade an inventory item for a random other inventory item. The Boomerang is shuffled.
[Gift] You get a random gift of any item, and the Boomerang is shuffled."""),
            Setting('dungeon_keys', 'Dungeon Items', 'k', 'Dungeon keys', options=[('', '', 'Standard'),
                                                                          ('keysanity', 'k', 'Keysanity'),
                                                                          ('removed', 'r', 'Removed')], default='',
                description="""Sets if dungeon keys can only be in their respective dungeon, or everywhere.
[Standard] Dungeon keys are only in their dungeon.
[Keysanity] Dungeon keys can be anywhere.
[Removed] No keys, key doors are already open. (also known as Keysy)"""),
            Setting('nightmare_keys', 'Dungeon Items', 'n', 'Nightmare keys', options=[('', '', 'Standard'),
                                                                                   ('keysanity', 'k', 'Keysanity'),
                                                                                   ('removed', 'r', 'Removed')],
                    default='',
                    description="""Sets if dungeon keys can only be in their respective dungeon, or everywhere.
[Standard] Nightmare keys are only in their dungeon.
[Keysanity] Nightmare keys can be anywhere.
[Removed] No nightmare keys, nightmare doors are already open. (also known as Keysy)"""),
            Setting('dungeon_beaks', 'Dungeon Items', 'Y', 'Dungeon beaks', options=[('', '', 'Standard'),
                                                                                   ('keysanity', 'k', 'Keysanity'),
                                                                                   ('removed', 'r', 'Removed')],
                    default='',
                    description="""Sets if dungeon beaks can only be in their respective dungeon, or everywhere.
[Standard] Dungeon beaks are only in their dungeon.
[Keysanity] Dungeon beaks can be anywhere.
[Removed] No beaks."""),
            Setting('dungeon_maps', 'Dungeon Items', 'D', 'Dungeon map/compass', options=[('', '', 'Standard'),
                                                                                     ('keysanity', 'k', 'Keysanity'),
                                                                                     ('removed', 'r', 'Removed')],
                    default='',
                    description="""Sets if dungeon maps/compasses can only be in their respective dungeon, or everywhere.
[Standard] Dungeon maps/compasses are only in their dungeon.
[Keysanity] Dungeon maps/compasses can be anywhere.
[Removed] No maps/compasses."""),
            Setting('keyrings', 'Dungeon Items', '_k', 'Key rings', default=False,
                description="All of a dungeon's small keys are found as a single item."),
            Setting('bosssouls', 'Dungeon Items', '_o', 'Boss souls', default=False,
                description="Bosses only spawn once you find their soul."),
            Setting('potsanity', 'Dungeon Items', '_p', 'Dungeon pots', options=[('', '', 'Normal'), ('rare', 'r', 'Rare'), ('common', 'c', 'Common'), ('many', 'm', 'Many'), ('insanity', 'i', 'Insanity')], default='',
                description="""Pots in dungeons hold checks. Lift one to get its item (needs the Power Bracelet).
[Rare] One pot in some rooms with pots.
[Common] One pot in every room with pots.
[Many] Half the pots.
[Insanity] Every pot."""),
            Setting('bushsanity', 'Dungeon Items', '_q', 'Overworld bushes', options=[('', '', 'Normal'), ('rare', 'r', 'Rare'), ('common', 'c', 'Common'), ('many', 'm', 'Many'), ('insanity', 'i', 'Insanity')], default='',
                description="""Bushes outside hold checks. Cut or lift one to get its item.
[Rare] One bush on some screens with bushes.
[Common] One bush on every screen with bushes.
[Many] Half the bushes.
[Insanity] Every bush."""),
            Setting('rocksanity', 'Dungeon Items', '_r', 'Overworld rocks', options=[('', '', 'Normal'), ('rare', 'r', 'Rare'), ('common', 'c', 'Common'), ('many', 'm', 'Many'), ('insanity', 'i', 'Insanity')], default='',
                description="""Rocks and skulls outside hold checks. Lift one to get its item (needs the Power Bracelet).
[Rare] One rock on some screens with rocks.
[Common] One rock on every screen with rocks.
[Many] Half the rocks.
[Insanity] Every rock."""),
            Setting('treesanity', 'Dungeon Items', '_T', 'Overworld trees', default=False,
                description='Trees that stand on their own hold checks, not the ones in border rows. Ram one with the real boots to get its item.'),
            Setting('cavesanity', 'Dungeon Items', '_u', 'Caves and houses', options=[('', '', 'Normal'), ('rare', 'r', 'Rare'), ('common', 'c', 'Common'), ('many', 'm', 'Many'), ('insanity', 'i', 'Insanity')], default='',
                description="""Pots, rocks and bushes in caves and houses hold checks.
[Rare] One in some rooms.
[Common] One in every room that has them.
[Many] Half of them.
[Insanity] All of them."""),
            Setting('enemysanity', 'Dungeon Items', '_y', 'Enemy drops', options=[('', '', 'Normal'), ('rare', 'r', 'Rare'), ('common', 'c', 'Common'), ('many', 'm', 'Many'), ('insanity', 'i', 'Insanity')], default='',
                description="""Enemies hold checks. Defeat one to drop its item.
[Rare] One enemy in some rooms.
[Common] One enemy in every room with enemies.
[Many] Half the enemies.
[Insanity] Every enemy."""),
            Setting('potcolor', 'Dungeon Items', '-p', 'Pot color', options=[('purple', '', 'Purple'), ('red', 'r', 'Red'), ('gold', 'g', 'Gold'), ('blue', 'b', 'Blue'), ('white', 'w', 'White'), ('off', 'n', 'Off')], default='purple',
                description='Pots that still hold a check are drawn in this color.'),
            Setting('bushcolor', 'Dungeon Items', '-q', 'Bush color', options=[('purple', '', 'Purple'), ('red', 'r', 'Red'), ('gold', 'g', 'Gold'), ('blue', 'b', 'Blue'), ('white', 'w', 'White'), ('off', 'n', 'Off')], default='purple',
                description='Bushes and crystals that still hold a check are drawn in this color.'),
            Setting('rockcolor', 'Dungeon Items', '-r', 'Rock color', options=[('purple', '', 'Purple'), ('red', 'r', 'Red'), ('gold', 'g', 'Gold'), ('blue', 'b', 'Blue'), ('white', 'w', 'White'), ('off', 'n', 'Off')], default='purple',
                description='Rocks that still hold a check are drawn in this color.'),
            Setting('treecolor', 'Dungeon Items', '-t', 'Tree color', options=[('purple', '', 'Purple'), ('red', 'r', 'Red'), ('gold', 'g', 'Gold'), ('blue', 'b', 'Blue'), ('white', 'w', 'White'), ('off', 'n', 'Off')], default='purple',
                description='Trees that still hold a check are drawn in this color (LoZR core only).'),
            Setting('enemycolor', 'Dungeon Items', '-y', 'Enemy glow', options=[('purple', '', 'Purple'), ('red', 'r', 'Red'), ('gold', 'g', 'Gold'), ('blue', 'b', 'Blue'), ('white', 'w', 'White'), ('off', 'n', 'Off')], default='purple',
                description='Enemies that still hold a check glow in this color.'),
            Setting('enemymarker', 'Dungeon Items', '-Y', 'Enemy marker', options=[('none', '', 'None'), ('star', 's', 'Star'), ('question', 'q', 'Question mark'), ('item', 'i', 'The drop')], default='none',
                description='Place a marker on each enemy that still has a drop.'),
            Setting('chestcolors', 'Dungeon Items', '_c', 'Chests match contents', default=False,
                description='Gold chests hold important items, blue chests hold keys. Others look normal.'),
            Setting('randomstartlocation', 'Entrances', 'r', 'Random start location', default=False,
                description='Randomize where your starting house is located'),
            Setting('dungeonshuffle', 'Entrances', 'u', 'Dungeon shuffle', default=False,
                description='Randomizes the dungeon that each dungeon entrance leads to'),
            Setting('entranceshuffle', 'Entrances', 'E', 'Entrance randomizer', options=[("none", '', "Default"), ("simple", 's', "Simple"), ("split", 'S', "Split"), ("mixed", 'm', "Mixed"), ("wild", 'w', "Wild"), ("chaos", "c", "Chaos"), ("insane", 'i', "Insane"), ("madness", 'M', "Madness")], default='none',
                description="""Randomizes where overworld entrances lead to.
[Simple] Single entrance caves that contain items are randomized.
[Split] Connector caves are also randomized, in a separate pool from single entrance caves.
[Mixed] Connector caves are also randomized, in the same pool as single entrance caves.
[Wild] Connections can go from overworld to overworld, or inside to inside.
[Chaos] Entrance and exits are decoupled.
[Insane] Combines chaos and wild, anything goes anywhere, there is no God.
[Madness] Even worse then insane, it makes it so multiple entrances can lead to the same location.
If random start location and/or dungeon shuffle is enabled, then these will be shuffled with all the entrances."""),
            Setting('shufflejunk', 'Entrances', 'j', 'Shuffle itemless entrances', default=False,
                description="Caves/houses without items are also randomized when entrance shuffle is set.",
                visible_if=['entranceshuffle', "simple", "split", "mixed", "wild", "chaos", "insane", "madness"]),
            Setting('shuffleannoying', 'Entrances', 'a', 'Shuffle annoying entrances', default=False,
                description="A few very annoying entrances (Mamu and the Raft House) will also be randomized when entrance shuffle is set.",
                visible_if=['entranceshuffle', "simple", "split", "mixed", "wild", "chaos", "insane", "madness"]),
            Setting('shufflewater', 'Entrances', 'w', 'Shuffle water entrances', default=False,
                description="Entrances that lead to water (Manbo and Damp Cave) will also be randomized when entrance shuffle is set. Use the warp-to-home from the Save & Quit menu if you get stuck (hold A+B+Start+Select until it works).",
                visible_if=['entranceshuffle', "simple", "split", "mixed", "wild", "chaos", "insane", "madness"]),
            Setting('boss', 'Gameplay', 'B', 'Boss shuffle', options=[('default', '', 'Normal'), ('shuffle', 's', 'Shuffle'), ('random', 'r', 'Randomize')], default='default',
                description='Randomizes the dungeon bosses that each dungeon has.'),
            Setting('miniboss', 'Gameplay', 'b', 'Miniboss shuffle', options=[('default', '', 'Normal'), ('shuffle', 's', 'Shuffle'), ('random', 'r', 'Randomize')], default='default',
                description='Randomizes the dungeon minibosses that each dungeon has.'),
            Setting('goal', 'Gameplay', 'G', 'Goal', options=[('vanilla', 'v', 'Vanilla'), ('instruments', 'i', 'X instruments'), ('specific', 's', 'X specific instruments'),
                                                         ('open', 'O', 'Egg already open'),
                                                         ('open-4', '4', 'Random short game (0-4)'), ('5-8', '8', 'Random long game (5-8)'),
                                                         ('seashells', 'S', 'Seashell hunt (20)'), ('bingo', 'b', 'Bingo!'),
                                                         ('bingo-double', 'd', 'Double Bingo!'), ('bingo-triple', 't', 'Triple Bingo!'),
                                                         ('bingo-full', 'B', 'Bingo-25!'), ('maze', 'm', 'Sign Maze'),
                                                         ('triforce', 'T', 'Triforce hunt (20/30)'), ('mix', 'x', 'Mix and match')], default='vanilla',
                description="""Changes the goal of the game.
[Vanilla] 8 instruments required to open the egg.
[X instruments] A number of instruments required to open the egg.
[X specific instruments] A number of specific instruments required to open the egg. The sign at Mt. Tamaranch will tell you what they are.
[Egg already open] The egg is already open, just head for it once you have the items needed to defeat the boss.
[Randomized instrument count] A random number of instruments required to open the egg, between 0 and 8.
[Random short/long game] A random number of instruments required to open the egg, chosen between 0-4 and 5-8 respectively.
[Seashell hunt] The egg will open once you collected 20 seashells. Instruments are replaced by seashells and shuffled.
[Bingo] Generate a 5x5 bingo board with various goals. Complete one row/column or diagonal to win!
[Double/Triple Bingo] Bingo, but need to complete multiple rows/columns/diagonals to win!
[Bingo-25] Bingo, but need to fill the whole bingo card to win!
[Sign Maze] Go on a long trip on the overworld sign maze to open the egg.
[Triforce hunt] 30 Triforce Pieces replace junk items. Finding the 20th wins the game.
[Mix and match] Pick your own goals below."""),
            Setting('mix_instruments', 'Gameplay', '1', 'Goal: instruments', options=[('', '', 'Off')] + [(str(n), str(n), '%d instrument%s' % (n, 's' if n > 1 else '')) for n in range(1, 9)], default='',
                description="Instruments to find.", visible_if=["goal", "mix"]),
            Setting('mix_seashells', 'Gameplay', '2', 'Goal: seashells', options=[('', '', 'Off'), ('10', '1', '10 seashells'), ('15', '5', '15 seashells'), ('20', '2', '20 seashells')], default='',
                description="Seashells to find. The Seashell Mansion gives a heart piece instead.", visible_if=["goal", "mix"]),
            Setting('mix_triforce', 'Gameplay', '3', 'Goal: triforce pieces', default=False,
                description="Find 20 of the 30 triforce pieces.", visible_if=["goal", "mix"]),
            Setting('mix_bingo', 'Gameplay', '4', 'Goal: bingo', options=[('', '', 'Off'), ('bingo', 'b', 'Bingo'), ('bingo-double', 'd', 'Double bingo'), ('bingo-triple', 't', 'Triple bingo'), ('bingo-full', 'B', 'Bingo-25')], default='',
                description="Complete the bingo board in Marin's house, then look at it.", visible_if=["goal", "mix"]),
            Setting('mix_need', 'Gameplay', '8', 'Goals needed', options=[('all', '', 'All of them'), ('any', 'a', 'Any one')], default='all',
                description="Win with all the goals above, or with any one of them.", visible_if=["goal", "mix"]),
            Setting('mix_end', 'Gameplay', '9', 'When the goals are done', options=[('egg', '', 'Open the egg'), ('win', 'w', 'Win right away')], default='egg',
                description="Open the Wind Fish's egg (then beat the Nightmare), or win right away.", visible_if=["goal", "mix"]),
            Setting('goalcount', 'Gameplay', 'i', 'Goal count', options=[('7', '7', '7 instruments'),
                    ('6', '6', '6 instruments'), ('5', '5', '5 instruments'), ('4', '4', '4 instruments'),
                    ('3', '3', '3 instruments'), ('2', '2', '2 instruments'), ('1', '1', '1 instrument'),
                    ('0', '0', 'No instruments'), ('random', 'R', 'Random instrument count')], default='4',
                description="""Amount of instruments to find for the instruments goal.""",
                visible_if=["goal", "instruments", "specific"]),
            Setting('itempool', 'Gameplay', 'P', 'Item pool', options=[('', '', 'Normal'), ('casual', 'c', 'Casual'), ('pain', 'p', 'Path of Pain'), ('keyup', 'k', 'More keys')], default='',
                description="""Effects which items are shuffled.
[Casual] Places more inventory and key items so the seed is easier.
[More keys] Adds more small keys and extra nightmare keys so dungeons are easier.
[Path of pain] ...just find out yourself."""),
            Setting('hpmode', 'Gameplay', 'm', 'Health mode', options=[('default', '', 'Normal'), ('inverted', 'i', 'Inverted'), ('1', '1', 'Start with 1 heart'), ('low', 'l', 'Low max'), ('5hit', '5', '5Hit Challenge')], default='default',
                description="""
[Normal] Health works as you would expect.
[Inverted] You start with 9 heart containers, but killing a boss will take a heart container instead of giving one.
[Start with 1] Normal game, you just start with 1 heart instead of 3.
[Low max] Replace heart containers with heart pieces.
[5 Hit Challenge] You can take 5 hits before you die, no healing, no saving."""),
            Setting('hardmode', 'Gameplay', 'X', 'Hard mode', options=[('none', '', 'Disabled'), ('oracle', 'O', 'Oracle'), ('hero', 'H', 'Hero'), ('ohko', '1', 'One hit KO')], default='none',
                description="""
[Oracle] Less iframes and heath from drops. Bombs damage yourself. Water damages you without flippers. No Piece of Power or Guardian Acorn drops.
[Hero] Switch version hero mode, double damage, no heart/fairy drops.
[One hit KO] You die on a single hit, always."""),
            Setting('steal', 'Gameplay', 't', 'Stealing from the shop',
                    options=[('always', 'a', 'Always'), ('never', 'n', 'Never'), ('default', '', 'Normal'),
                             ('ggs', 'g', 'GGS'), ('nosteal', 'h', 'No stealing')], default='default',
                    description="""Effects when you can steal from the shop. Stealing is bad and never in logic.
[Normal] Requires the sword before you can steal.
[Always] You can always steal from the shop.
[Never] You can never steal from the shop.
[GGS] Glitches get stitches, do not try to rob the shopkeeper by S&Q..."""),
            Setting('enemies', 'Enemizer', 'e', 'Enemizer', options=[('default', '', 'Off'), ('overworld', 'o', 'Overworld'), ('dungeons', 'd', 'Dungeons'), ('both', 'b', 'Both')], default='default',
                description='Randomizes which enemies are placed.'),
            Setting('enemydifficulty', 'Enemizer', '_d', 'Enemy difficulty', options=[('similar', '', 'Similar'), ('easier', 'e', 'Easier'), ('harder', 'h', 'Harder'), ('random', 'r', 'Random'), ('ramp', 'p', 'Ramp')], default='similar',
                description='''[Similar] Enemies swap with ones of the same strength.
[Ramp] Weak enemies early, strong ones late.'''),
            Setting('annoyingenemies', 'Enemizer', '_a', 'Annoying enemies', options=[('include', '', 'Include'), ('exclude', 'x', 'Exclude')], default='include',
                description='Like Like, Anti-Fairy, Pols Voice, Wizrobe, Bombites.'),
            Setting('enemylocks', 'Enemizer', '_l', 'Enemy item locks', default=False,
                description='Rooms that reward killing enemies can get enemies that need other items. The logic follows.'),
            Setting('enemyhealth', 'Enemizer', '_e', 'Enemy health', options=[('normal', '', 'Normal'), ('easier', 'e', 'Easier'), ('harder', 'h', 'Harder'), ('random', 'r', 'Random'), ('ramp', 'p', 'Ramp')], default='normal',
                description='''[Easier] 50-100%. [Harder] 100-300%. [Random] 50-300%.
[Ramp] Normal at the start, up to 3x with 8 instruments.'''),
            Setting('enemydamage', 'Enemizer', '_D', 'Enemy damage', options=[('normal', '', 'Normal'), ('easier', 'e', 'Easier'), ('harder', 'h', 'Harder'), ('random', 'r', 'Random'), ('ramp', 'p', 'Ramp')], default='normal',
                description='''[Easier] 50-100%. [Harder] 100-300%. [Random] 50-300%.
[Ramp] Normal at the start, up to 3x with 8 instruments.'''),
            Setting('evilshop', 'Special', 'v', 'Evil shop', options=[('', '', 'Disabled'), ('enabled', 'e', 'Enabled')], default='',
                description='Replaces the grandpa house with an evil shop, where you can sell heart pieces.'),
            Setting('bowwow', 'Special', 'g', 'Good boy mode', options=[('normal', '', 'Disabled'), ('always', 'a', 'Enabled'), ('swordless', 's', 'Enabled (swordless)')], default='normal',
                description='Allows Bowwow to be taken into any area, damage bosses and more enemies. If enabled you always start with Bowwow. Swordless option removes the swords from the game and requires you to beat the game without a sword and just Bowwow.'),
            Setting('overworld', 'Special', 'O', 'Overworld', options=[('normal', '', 'Normal'), ('dungeondive', 'D', 'Dungeon dive'), ('nodungeons', 'N', 'No dungeons'), ('dungeonchain', 'C', 'Dungeon chain'), ('random', 'R', 'Randomized'), ('alttp', 'A', 'ALttP')], default='normal',
                description="""
[Dungeon Dive] Create a different overworld where all the dungeons are directly accessible and almost no chests are located in the overworld.
[No dungeons] All dungeons only consist of a boss fight and a instrument reward. Rest of the dungeon is removed.
[Dungeon Chain] Overworld is fully removed and all dungeons are chained together.
[Random] Creates a randomized overworld. WARNING: This will error out often during generation, work in progress.
[ALttP] Overworld is replaced with one based on A Link to the Past. Also adds the Hammer to the item pool, along with stakes that require the Hammer to remove. WARNING: Work in progress, please report any bugs!"""),
            Setting('dungeonchainlength', 'Special', 'd', 'Chain length', options=[
                    ('3', '3', '3 Dungeons'), ('4', '4', '4 Dungeons'), ('5', '5', '5 Dungeons'),
                    ('6', '6', '6 Dungeons'), ('7', '7', '7 Dungeons'), ('8', '8', '8 Dungeons')], default='5',
                description="""Amount of dungeons in the dungeon chain.""",
                visible_if=["overworld", "dungeonchain"]),
            Setting('signmaze', 'Special', '_m', 'Random signpost maze', default=False,
                description='Randomize the path to Mamu.'),
            Setting('eggpath', 'Special', '_E', 'Random egg path', default=False,
                description='The 4 routes through the Wind Fish\'s Egg get random directions and 4 to 16 steps. The book in the library (read it with the magnifying lens) shows the route like normal.'),
            Setting('hints', 'Special', '_H', 'Hints', options=[('off', 'o', 'Off'), ('vague', 'v', 'Vague'), ('', '', 'Specific'), ('hero', 'h', 'Hero'), ('mixed', 'm', 'Mixed')], default='',
                description='''What owl statues and library books tell you.
[Off] No hints.
[Vague] Riddles; the item could be one of a few.
[Specific] Which item is where.
[Hero] Way of the hero and foolish areas.
[Mixed] A random mix of the above.'''),
            Setting('owlstatues', 'Special', 'o', 'Owl statues', options=[('', '', 'Never'), ('dungeon', 'D', 'In dungeons'), ('overworld', 'O', 'On the overworld'), ('both', 'B', 'Dungeons and Overworld')], default='',
                description='Owl statues hold extra randomized items. Their hint shows after you take the item.'),
            Setting('keyholesanity', 'Special', 'K', 'Keyhole sanity', default=False,
                description='Makes the overworld keyholes give rewards and turns opening dungeons into findable items.'),
            Setting('shopsanity', 'Special', 'N', 'Shopsanity', options=[('', '', 'Disabled'), ('basic', 'b', 'Basic'), ('mixed', 'm', 'Mixed'), ('important', 'i', 'Important')], default='',
                description='''
Turns all the phone booths into extra shops, and lowers the prices, and allows buying the two shop items independent of each other.
[Basic] Just extra shops.
[Mixed] Each shop item has a 25% chance to be an important item; the others can be anything.
[Important] Shops are guaranteed to have important items.
                '''),
            Setting('shopprices', 'Special', '_P', 'Shop prices', options=[('', '', 'Vanilla'), ('cheap', 'c', 'Cheap'), ('mid', 'm', 'Mid'), ('expensive', 'e', 'Expensive'), ('random', 'r', 'Random')], default='',
                description='''Randomize the shop prices of key items. Crazy Tracy's medicine also scales at a reduced rate.
[Cheap] 10-100 rupees.
[Mid] 100-300 rupees.
[Expensive] 300-999 rupees.
[Random] 0-999 rupees.'''),
            Setting('superweapons', 'Special', 'q', 'Super weapons', options=[('', '', 'Off'), ('on', '1', 'On'), ('choose', '2', 'Choose')], default='',
                description='''All items become more powerful, faster, and stronger.
[Choose] Pick which items get the upgrade.'''),
            Setting('superweaponitems', 'Special', '_w', 'Super weapon items', default='',
                description='Which items get the upgrade.', visible_if=['superweapons', 'choose']),
            Setting('swords4', 'Special', '5', 'L3 and L4 swords', default=False,
                description='Adds 2 more swords. Each sword hits harder: L1 1, L2 2, L3 3, L4 4 damage. Sword beams too. Boosts (red mail, Piece of Power, spin or dash) each add one more hit.'),
            Setting('silverarrows', 'Special', '6', 'Silver arrows', options=[('', '', 'Off'), ('on', '1', 'On')], default='',
                description='Adds the silver arrows: they do 2x damage. Found before the bow, they give you the bow.'),
            Setting('silvernightmare', 'Special', '7', 'Silver arrows for the Nightmare', default=False,
                description="The Nightmare's last form can only be hurt once you have the silver arrows.",
                visible_if=['silverarrows', 'on']),
            Setting('lostwoods', 'Map', '_W', 'Lost Woods', default=True,
                description='Add the classic lost woods puzzle to the mysterious woods entrance.'),
            Setting('warpmenu', 'Map', '_M', 'Warp menu', options=[('', '', 'Off'), ('holes', 'h', 'Warp holes'), ('dungeons', 'd', 'Warp holes + dungeons')], default='',
                description="Manbo's Mambo opens the map: pick a warp hole or dungeon you've found."),
            Setting('checksonmap', 'Map', '_C', 'Checks on map', default=False,
                description='The map shows how many checks are left in the area under the cursor.'),
            Setting('checksleft', 'Map', '_i', 'Checks left in room', default=False,
                description="The status bar shows how many checks are left in the room you're in, then a green check.",
                needs_core=True),
            Setting('mapnotes', 'Map', '_N', 'Map notes', default=True,
                description='''Write notes on the overworld map, e.g. to keep track of where entrances lead (Game Boy Color only).
Rest the map cursor on a cell to see its note; Select writes or changes it (B closes the map).
In the editor: A types, B deletes, Start saves, Select cancels. Notes are kept per save file.''',
                aesthetic=True),
            Setting('quickswap', 'User options', 'Q', 'Quickswap', options=[('none', '', 'Disabled'), ('a', 'a', 'Swap A button'), ('b', 'b', 'Swap B button')], default='none',
                description='Adds that the select button swaps with either A or B. The item is swapped with the top inventory slot. The map is not available when quickswap is enabled.',
                aesthetic=True),
            Setting('itembuttons', 'User options', 'U', 'Extra item buttons', default=False,
                description='''Up to 6 more buttons that each use an item: X, Y, L, R, L2 and R2 with the "SameBoy (Extra Buttons)" RetroArch core, or hold Select and press A, B, Left, Right, Up or Down on any emulator.
On the pause screen, highlight an item and press the button (or Select + button) to bind it; bindings are kept per save file. The HUD shows the items on Y and X.
Tapping Select still opens the map; on the pause screen a Select tap toggles the status panel.''',
                aesthetic=True, needs_core=True),
            Setting('dashbutton', 'User options', '_B', 'Dash button', options=[('', '', 'None'), ('x', 'x', 'X'), ('y', 'y', 'Y'), ('l1', 'l', 'L1'), ('r1', 'r', 'R1'), ('l2', 'L', 'L2'), ('r2', 'R', 'R2')], default='',
                description='Hold this button to dash right away, once you have the Pegasus Boots (or from the start with Pseudo boots). Turns on the extra item buttons; the button is not used for an item.',
                aesthetic=True, needs_core=True),
            Setting('quickdash', 'User options', 'J', 'Quick dash/jump', options=[('none', '', 'Disabled'), ('dash', 'd', 'Dash'), ('jump', 'j', 'Jump'), ('both', 'b', 'Dash and jump')], default='none',
                description='''Double tap a direction to use an item without equipping it, once you own it.
[Dash] Run with the Pegasus Boots.
[Jump] While holding the shield, jump with Roc's Feather.''',
                aesthetic=True),
            Setting('steerdash', 'User options', '_S', 'Steer while dashing', default=False,
                description='Press a direction to the side while you dash to run diagonally.',
                aesthetic=True),
            Setting('fastwalk', 'User options', '_f', 'Faster walking', default=False,
                description='Link walks a little faster (about 20%). Running and the Piece of Power stay the same.',
                aesthetic=True),
            Setting('freecamera', 'User options', '_F', 'Free camera (test)', default=False,
                description='Test: around Mabe Village (the 9 screens around the village square) the view follows Link and shows the screens next to you.',
                aesthetic=True, needs_core=True),
            Setting('quicklift', 'User options', 'y', 'Quick lift', default=False,
                description='Push against a heavy rock for a moment to lift it, once you own the Power Bracelet. No need to equip the bracelet. A or B throws it.',
                aesthetic=True),
            Setting('quickrestock', 'User options', 'z', 'Quick restock', default=False,
                description='Using an empty item buys one with rupees: an arrow for 1 rupee, a bomb or magic powder for 5 rupees.',
                aesthetic=True),
            Setting('textmode', 'User options', 'f', 'Text mode', options=[('fast', '', 'Fast'), ('instant', 'i', 'Instant'), ('default', 'd', 'Normal'), ('none', 'n', 'No-text'), ('notextbox', 'b', 'No text boxes')], default='fast',
                description="""[Fast] Makes text appear twice as fast.
[Instant] Each text box appears at once, and A or B goes straight to the next one.
[No-Text] Removes all text from the game
[No text boxes] Removes the text box when receiving an item (chests, dropped items, trade items)""", aesthetic=True),
            Setting('lowhpbeep', 'User options', 'p', 'Low HP beeps', options=[('none', 'D', 'Disabled'), ('slow', 'S', 'Slow'), ('default', 'N', 'Normal')], default='slow',
                description='Slows or disables the low health beeping sound', aesthetic=True),
            Setting('noflash', 'User options', 'l', 'Remove flashing lights', default=True,
                description='Remove the flashing light effects from Mamu, shopkeeper and MadBatter. Useful for capture cards and people that are sensitive for these things.',
                aesthetic=True),
            Setting('nagmessages', 'User options', 'S', 'Show nag messages', default=False,
                description='Enables the nag messages normally shown when touching stones and crystals.',
                aesthetic=True),
            Setting('gfxmod', 'User options', 'c', 'Graphics', options=gfx_options, default='',
                description='Generally affects at least Link\'s sprite, but can alter any graphics in the game.',
                aesthetic=True),
            Setting('follower', 'User options', 'x', 'Follower', options=[('', '', 'None'), ('fox', 'f', 'Fox'), ('navi', 'n', 'Navi'), ('ghost', 'g', 'Ghost'), ('yipyip', 'y', 'YipYip')], default='',
                description='Gives you a pet follower in the game.',
                aesthetic=True),
            Setting('linkspalette', 'User options', 'C', "Link's color",
                options=[('-1', 'n', 'Normal'), ('0', '0', 'Green'), ('1', '1', 'Yellow'), ('2', '2', 'Red'), ('3', '3', 'Blue'),
                         ('4', '4', 'Inverted Red'), ('5', '5', 'Inverted Blue'), ('6', '6', '?? C'), ('7', '7', '?? D')], default='-1', aesthetic=True,
                description="""Allows you to force a certain color on Link.
[Normal] Color of Link depends on the tunic.
[Green/Yellow/Red/Blue] Forces Link into one of these colors.
[?? C/D] Colors of Link are usually inverted and color depends on the area you are in."""),
            Setting('music', 'User options', 'M', 'Music', options=[('', '', 'Default'), ('random', 'r', 'Random'), ('off', 'o', 'Disable'), ('shifted', 's', 'Tone shifted'), ('ffa', 'f', 'FinalFantasyAdventure'), ('msu', 'm', 'Music pack')], default='',
                description="""
[Random] Randomizes overworld and dungeon music.
[Disable] No music in the whole game.
[Tone shifted] Tone shifts the musics, making it sound different
[FinalFantasyAdventure] Imports various songs from Final Fantasy Adventure
[Music pack] Plays the songs of a music pack, set up in the app (Cadence of Hyrule). Needs the LoZR RetroArch core.""",
                aesthetic=True, needs_core=['msu']),
        ]
        self.__by_key = {s.key: s for s in self.__all}

        # Make sure all short keys are unique
        short_keys = {}
        alnum = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
        for s in self.__all:
            assert s.short_key not in short_keys, f"{s.label}: {short_keys[s.short_key].label}"
            short_keys[s.short_key] = s
            # Codes are letters and digits only (safe in links and messages): keys a letter or digit, or "_"/"-" and one
            assert (len(s.short_key) == 1 and s.short_key in alnum) or (len(s.short_key) == 2 and s.short_key[0] in "_-" and s.short_key[1] in alnum), s.key
            for option_key, option_short, option_label in s.options or []:
                assert s.key == "gfxmod" or (option_short == "" or (len(option_short) == 1 and option_short in alnum)), (s.key, option_short)
        # print("Unused ss:", "".join([s for s in string.ascii_letters if s not in short_keys]))

    def __getattr__(self, item):
        return self.__by_key[item].value

    def __setattr__(self, key, value):
        if not key.startswith("_") and key in self.__by_key:
            self.__by_key[key].set(value)
        else:
            super().__setattr__(key, value)

    def loadShortString(self, value):
        for setting in self.__all:
            if isinstance(setting.default, bool):
                setting.value = False
        # The code: per setting its key (a letter or digit, or "_"/"-" and one), then its value: an option's
        # letter or digit (a graphics file: its name and "~"), text and "~"; a yes/no setting: just its key if yes
        index = 0
        while index < len(value):
            key_length = 2 if value[index] in "_-" else 1
            key = value[index:index + key_length]
            index += key_length
            for setting in self.__all:
                if setting.short_key != key:
                    continue
                if isinstance(setting.default, bool):
                    setting.value = True
                elif setting.options:
                    for option_key, option_short, option_label in setting.options:
                        if option_key != setting.default and value[index:].startswith(option_short):
                            setting.value = option_key
                            index += len(option_short)
                            break
                    else:
                        if setting.key == 'superweapons':
                            setting.value = 'on'  # older codes: a bare "q" (it was a yes/no setting)
                else:
                    end_of_param = value.find("~", index)
                    if end_of_param < 0:
                        end_of_param = len(value)
                    setting.set(value[index:end_of_param])
                    index = end_of_param + 1

    def getShortString(self):
        result = ""
        for setting in self.__all:
            if isinstance(setting.default, bool):
                if setting.value:
                    result += setting.short_key
            elif setting.value != setting.default:
                result += setting.short_key + setting.getShortValue()
        return result

    def validate(self, quiet: bool = False):
        self.adjustments = []  # the messages of the settings changed below (settingsCheck.py shows them)

        def note(message: str) -> None:
            if message not in self.adjustments:
                self.adjustments.append(message)
            if not quiet:
                print("Warning: %s (setting adjusted automatically)" % message)

        def req(setting: str, value: str, message: str) -> None:
            if getattr(self, setting) != value:
                note(message)
                setattr(self, setting, value)

        def dis(setting: str, value: str, new_value: str, message: str) -> None:
            if getattr(self, setting) == value:
                note(message)
                setattr(self, setting, new_value)

        for key in ("potsanity", "bushsanity", "rocksanity", "cavesanity", "enemysanity", "treesanity"):
            if getattr(self, key) and self.overworld != "normal":
                dis(key, getattr(self, key), False if key == "treesanity" else "", "Pot, bush, rock and tree checks need the normal overworld")
        if self.overworld == "nodungeons":  # (fewer checks: no room for the pieces)
            dis("goal", "triforce", "instruments", "No dungeons has no room for triforce pieces")
            dis("mix_triforce", True, False, "No dungeons has no room for triforce pieces")
            dis("itempool", "casual", "", "No dungeons has too few checks for the casual item pool's extra items")
        if self.overworld == "dungeonchain":  # (its item pool is the chain's checks: no junk to make room with)
            dis("swords4", True, False, "Dungeon chain has no room for the L3 and L4 swords")
            dis("bosssouls", True, False, "Dungeon chain has no room for boss souls")
            dis("wallets", "on", "", "Dungeon chain has no room for wallets")
            dis("wallets", "nowallet", "", "Dungeon chain has no room for wallets")
            dis("goal", "triforce", "instruments", "Dungeon chain has no room for triforce pieces")
            dis("mix_triforce", True, False, "Dungeon chain has no room for triforce pieces")
            dis("silverarrows", "on", "", "Dungeon chain has no room for the silver arrows")
        if self.overworld in ("dungeondive", "dungeonchain"):  # (no seashells in their item pools)
            dis("goal", "seashells", "instruments", "This overworld has no seashells")
            if self.goal == "mix" and self.mix_seashells:
                req("mix_seashells", "", "This overworld has no seashells")
                if not (self.mix_instruments or self.mix_triforce or self.mix_bingo):
                    req("mix_instruments", "8", "Mix and match goal: instruments in place of the seashells")
        if self.goal == "mix":
            if not (self.mix_instruments or self.mix_seashells or self.mix_triforce or self.mix_bingo):
                raise ValueError("Mix and match goal: pick at least one goal")
            if self.overworld == "dungeonchain":
                req("mix_end", "win", "Dungeon chain has no egg: the goals win right away")
        if self.goal in ("bingo", "bingo-double", "bingo-triple", "bingo-full") or (self.goal == "mix" and self.mix_bingo):
            dis("overworld", "alttp", "normal", "Bingo needs the game's map: no ALttP overworld")
            req("accessibility", "all", "Bingo goal needs 'all' accessibility")
            dis("steal", "never", "default", "With bingo goal, stealing should be allowed")
            dis("boss", "random", "shuffle", "With bingo goal, bosses need to be on normal or shuffle")
            dis("miniboss", "random", "shuffle", "With bingo goal, minibosses need to be on normal or shuffle")
            dis("itempool", "casual", "", "Bingo goal does not work with casual item pool")
            dis("itempool", "keyup", "", "Bingo goal does not work with more keys item pool")
            dis("itempool", "pain", "", "Bingo goal does not work with path of pain item pool")
            dis("dungeon_maps", "removed", "", "Bingo goal needs maps/compasses")
        if self.goal == "maze":
            req("overworld", "normal", "The sign maze goal needs the normal overworld")
            req("accessibility", "all", "Maze goal needs 'all' accessibility")
        if self.itempool == "pain":
            req("heartpiece", True, "Path of pain removes heart pieces")
        if self.overworld not in ("normal", "nodungeons"):  # (only their maps have the overworld's owl statues)
            dis("owlstatues", "overworld", "", "This overworld has no owl statues")
            dis("owlstatues", "both", "dungeon", "This overworld has no owl statues")
        if self.overworld == "dungeondive":
            req("entranceshuffle", "none", "Dungeon dive has only the dungeons' doors: dungeon shuffle shuffles them")
            req("randomstartlocation", False, "Dungeon dive has no overworld house to start in")
            dis("bosssouls", True, False, "Dungeon dive has no room for boss souls")
            dis("goal", "triforce", "instruments", "Dungeon dive has no room for triforce pieces")
            dis("mix_triforce", True, False, "Dungeon dive has no room for triforce pieces")
            if (self.itempool == "pain") & (self.owlstatues == ""):
                req("accessibility", "goal", "Dungeon dive with Path of pain has too few rupees for all accessibility")
        if self.overworld == "nodungeons":
            dis("owlstatues", "dungeon", "", "No dungeons does not work with owl statues in dungeons")
            dis("owlstatues", "both", "overworld", "No dungeons does not work with owl statues in dungeons")
        if self.overworld not in {"normal", "nodungeons"}:
            req("shopsanity", "", "Shopsanity is only allowed in normal overworlds")
            req("shopprices", "", "Shop prices only work in normal overworlds")
        if self.overworld == "alttp":
            req("tradequest", True, "ALttP overworld requires trade items")
        if self.overworld == "random":
            req("seashells", True, "Random overworld has no fixed seashell spots: its seashells are shuffled")
            dis("itempool", "casual", "", "Random overworld has only some dungeons: no room for every dungeon's keys")
            dis("itempool", "keyup", "", "Random overworld has only some dungeons: no room for every dungeon's keys")
            bingo = self.goal in ("bingo", "bingo-double", "bingo-triple", "bingo-full") or (self.goal == "mix" and self.mix_bingo)
            if not bingo:  # (4 dungeons on its map; bingo picks the goals it can do, patches/bingo.py NEEDS)
                req("goal", "instruments", "Random overworld has a goal of 4 instruments")
                req("goalcount", "4", "Random overworld has a goal of 4 instruments")
            elif self.goal == "mix" and self.mix_instruments and int(self.mix_instruments) > 4:
                req("mix_instruments", "4", "Random overworld has 4 dungeons: 4 instruments at most")
        if self.hpmode == '5hit':
            req("heartpiece", True, "5hit removes heart pieces")

    def set(self, value: str) -> None:
        if "=" in value:
            key, value = value.split("=", 1)
        else:
            key, value = value, "1"
        if key not in self.__by_key:
            raise ValueError(f"Setting {key} not found")
        self.__by_key[key].set(value)

    def toJson(self):
        return [s.toJson() for s in self.__all]

    def needsCore(self):
        """The settings set to a value that needs the LoZR RetroArch core"""
        return [s for s in self.__all if s.needsCore()]

    def __iter__(self):
        return iter(self.__all)
