var options =
[
 {
  "key": "seed",
  "category": "Main",
  "short_key": "_s",
  "label": "Seed",
  "description": "For multiple people to generate the same randomization result, enter the generated seed number here.\nNote, not all strings are valid seeds.",
  "aesthetic": false,
  "default": "",
  "placeholder": "Leave empty for random seed"
 },
 {
  "key": "logic",
  "category": "Main",
  "short_key": "L",
  "label": "Logic",
  "description": "Affects where items are allowed to be placed.\n[Casual] Same as normal, except that a few more complex options are removed, like removing bushes with powder and killing enemies with powder or bombs. With wallets enabled, wallets are filled when gathered, up to 999.\n[Normal] playable without using any tricks or glitches. Requires nothing to be done outside of normal item usage.\n[Hard] More advanced techniques may be required, but glitches are not. Examples include tricky jumps, killing enemies with only pots and skipping keys with smart routing.\n[Glitched] Advanced glitches and techniques may be required, but extremely difficult or tedious tricks are not required. Examples include Bomb Triggers, Super Jumps and Jesus Jumps.\n[Hell] Obscure and hard techniques may be required. Examples include featherless jumping with Pegasus Boots and/or Hookshot, sequential pit buffers and unclipped superjumps. Things in here can be extremely hard to do or very time consuming. Only insane people go for this.\n[No logic] Items can be anywhere. The seed may not be beatable.",
  "aesthetic": false,
  "default": "",
  "options": [
   {
    "key": "casual",
    "short": "c",
    "label": "Casual"
   },
   {
    "key": "",
    "short": "",
    "label": "Normal"
   },
   {
    "key": "hard",
    "short": "h",
    "label": "Hard"
   },
   {
    "key": "glitched",
    "short": "g",
    "label": "Glitched"
   },
   {
    "key": "hell",
    "short": "H",
    "label": "Hell"
   },
   {
    "key": "nologic",
    "short": "n",
    "label": "No logic"
   }
  ]
 },
 {
  "key": "forwardfactor",
  "category": "Main",
  "short_key": "F",
  "label": "Forward Factor",
  "description": "Forward item weight adjustment factor, lower values generate more rear heavy seeds while higher values generate front heavy seeds. Default is 0.5.",
  "aesthetic": false,
  "default": 0.0
 },
 {
  "key": "accessibility",
  "category": "Main",
  "short_key": "A",
  "label": "Accessibility",
  "description": "\n[100% Locations] Guaranteed that every single item can be reached and gained.\n[Beatable] Only guarantees that the game is beatable. Certain items/chests might never be reachable.",
  "aesthetic": false,
  "default": "all",
  "options": [
   {
    "key": "all",
    "short": "a",
    "label": "100% Locations"
   },
   {
    "key": "goal",
    "short": "g",
    "label": "Beatable"
   }
  ]
 },
 {
  "key": "race",
  "category": "Main",
  "short_key": "V",
  "label": "Race mode",
  "description": "\nSpoiler logs can not be generated for ROMs generated with race mode enabled, and seed generation is slightly different.",
  "aesthetic": false,
  "default": false
 },
 {
  "key": "heartpiece",
  "category": "Items",
  "short_key": "h",
  "label": "Randomize heart pieces",
  "description": "Includes heart pieces in the item pool",
  "aesthetic": false,
  "default": true
 },
 {
  "key": "startitem1",
  "category": "Items",
  "short_key": "_1",
  "label": "Starting item 1",
  "description": "Start with this item. It's taken out of the item pool, and the logic counts it.",
  "aesthetic": false,
  "default": "",
  "options": [
   {
    "key": "",
    "short": "",
    "label": "None"
   },
   {
    "key": "SWORD",
    "short": "s",
    "label": "Sword"
   },
   {
    "key": "SHIELD",
    "short": "h",
    "label": "Shield"
   },
   {
    "key": "POWER_BRACELET",
    "short": "p",
    "label": "Power Bracelet"
   },
   {
    "key": "FEATHER",
    "short": "f",
    "label": "Roc's Feather"
   },
   {
    "key": "PEGASUS_BOOTS",
    "short": "b",
    "label": "Pegasus Boots"
   },
   {
    "key": "BOMB",
    "short": "o",
    "label": "Bombs"
   },
   {
    "key": "BOW",
    "short": "w",
    "label": "Bow"
   },
   {
    "key": "HOOKSHOT",
    "short": "k",
    "label": "Hookshot"
   },
   {
    "key": "MAGIC_ROD",
    "short": "r",
    "label": "Magic Rod"
   },
   {
    "key": "BOOMERANG",
    "short": "g",
    "label": "Boomerang"
   },
   {
    "key": "SHOVEL",
    "short": "v",
    "label": "Shovel"
   },
   {
    "key": "MAGIC_POWDER",
    "short": "m",
    "label": "Magic Powder"
   },
   {
    "key": "FLIPPERS",
    "short": "l",
    "label": "Flippers"
   },
   {
    "key": "OCARINA",
    "short": "c",
    "label": "Ocarina"
   }
  ]
 },
 {
  "key": "startitem2",
  "category": "Items",
  "short_key": "_2",
  "label": "Starting item 2",
  "description": "Start with this item. It's taken out of the item pool, and the logic counts it.",
  "aesthetic": false,
  "default": "",
  "options": [
   {
    "key": "",
    "short": "",
    "label": "None"
   },
   {
    "key": "SWORD",
    "short": "s",
    "label": "Sword"
   },
   {
    "key": "SHIELD",
    "short": "h",
    "label": "Shield"
   },
   {
    "key": "POWER_BRACELET",
    "short": "p",
    "label": "Power Bracelet"
   },
   {
    "key": "FEATHER",
    "short": "f",
    "label": "Roc's Feather"
   },
   {
    "key": "PEGASUS_BOOTS",
    "short": "b",
    "label": "Pegasus Boots"
   },
   {
    "key": "BOMB",
    "short": "o",
    "label": "Bombs"
   },
   {
    "key": "BOW",
    "short": "w",
    "label": "Bow"
   },
   {
    "key": "HOOKSHOT",
    "short": "k",
    "label": "Hookshot"
   },
   {
    "key": "MAGIC_ROD",
    "short": "r",
    "label": "Magic Rod"
   },
   {
    "key": "BOOMERANG",
    "short": "g",
    "label": "Boomerang"
   },
   {
    "key": "SHOVEL",
    "short": "v",
    "label": "Shovel"
   },
   {
    "key": "MAGIC_POWDER",
    "short": "m",
    "label": "Magic Powder"
   },
   {
    "key": "FLIPPERS",
    "short": "l",
    "label": "Flippers"
   },
   {
    "key": "OCARINA",
    "short": "c",
    "label": "Ocarina"
   }
  ]
 },
 {
  "key": "pseudoboots",
  "category": "Items",
  "short_key": "_b",
  "label": "Pseudo boots",
  "description": "Double tap a direction to run, even without the Pegasus Boots. The logic still expects the real boots.",
  "aesthetic": false,
  "default": false
 },
 {
  "key": "bootsbreak",
  "category": "Items",
  "short_key": "_x",
  "label": "Boots break walls",
  "description": "Real boots break bombable walls. Changes logic.",
  "aesthetic": false,
  "default": false
 },
 {
  "key": "layeredhearts",
  "category": "Items",
  "short_key": "_L",
  "label": "Layered hearts",
  "description": "Blue mail doubles your hearts instead of halving damage. The acorn adds gold hearts until they're used up. Both mails combine into purple mail.",
  "aesthetic": false,
  "default": false
 },
 {
  "key": "goldenleaves",
  "category": "Items",
  "short_key": "_g",
  "label": "1 golden leaf",
  "description": "Only need 1 golden leaf for Richard.",
  "aesthetic": false,
  "default": false
 },
 {
  "key": "traps",
  "category": "Items",
  "short_key": "_t",
  "label": "Traps",
  "description": "Some junk items become traps disguised as real items.\n[Few] 10% of the junk.\n[Many] 25% of the junk.",
  "aesthetic": false,
  "default": "",
  "options": [
   {
    "key": "",
    "short": "",
    "label": "Off"
   },
   {
    "key": "few",
    "short": "f",
    "label": "Few"
   },
   {
    "key": "many",
    "short": "m",
    "label": "Many"
   }
  ]
 },
 {
  "key": "trapdamage",
  "category": "Items",
  "short_key": "-d",
  "label": "Damage traps",
  "description": "[Easy] 1 heart. [Medium] 3. [Hard] 8. [Insane] Death. [Random] 1 heart to death.",
  "aesthetic": false,
  "default": "medium",
  "options": [
   {
    "key": "off",
    "short": "n",
    "label": "Off"
   },
   {
    "key": "easy",
    "short": "e",
    "label": "Easy"
   },
   {
    "key": "medium",
    "short": "",
    "label": "Medium"
   },
   {
    "key": "hard",
    "short": "h",
    "label": "Hard"
   },
   {
    "key": "insane",
    "short": "i",
    "label": "Insane"
   },
   {
    "key": "random",
    "short": "r",
    "label": "Random"
   }
  ],
  "visible_if": [
   "traps",
   "few",
   "many"
  ]
 },
 {
  "key": "trapfreeze",
  "category": "Items",
  "short_key": "-f",
  "label": "Freeze traps",
  "description": "Link freezes up to 3 seconds, losing hearts. Mash to break free.\n[Easy] 1 heart/s. [Medium] 2. [Hard] 4. [Insane] 8.",
  "aesthetic": false,
  "default": "off",
  "options": [
   {
    "key": "off",
    "short": "",
    "label": "Off"
   },
   {
    "key": "easy",
    "short": "e",
    "label": "Easy"
   },
   {
    "key": "medium",
    "short": "m",
    "label": "Medium"
   },
   {
    "key": "hard",
    "short": "h",
    "label": "Hard"
   },
   {
    "key": "insane",
    "short": "i",
    "label": "Insane"
   }
  ],
  "visible_if": [
   "traps",
   "few",
   "many"
  ]
 },
 {
  "key": "traprupoor",
  "category": "Items",
  "short_key": "-u",
  "label": "Rupoors",
  "description": "[Easy] 5-50. [Medium] 20-100. [Hard] 50-200. [Insane] 100-500. [Random] 1 to all (999 in Casual).\nCasual may need up to 100 farmed rupees.",
  "aesthetic": false,
  "default": "easy",
  "options": [
   {
    "key": "off",
    "short": "n",
    "label": "Off"
   },
   {
    "key": "easy",
    "short": "",
    "label": "Easy"
   },
   {
    "key": "medium",
    "short": "m",
    "label": "Medium"
   },
   {
    "key": "hard",
    "short": "h",
    "label": "Hard"
   },
   {
    "key": "insane",
    "short": "i",
    "label": "Insane"
   },
   {
    "key": "random",
    "short": "r",
    "label": "Random"
   }
  ],
  "visible_if": [
   "traps",
   "few",
   "many"
  ]
 },
 {
  "key": "trapinvert",
  "category": "Items",
  "short_key": "-i",
  "label": "Inverted controls traps",
  "description": "Directions flip for 20 seconds.",
  "aesthetic": false,
  "default": false,
  "visible_if": [
   "traps",
   "few",
   "many"
  ]
 },
 {
  "key": "trapambush",
  "category": "Items",
  "short_key": "-a",
  "label": "Ambush traps",
  "description": "Enemies drop in around Link.",
  "aesthetic": false,
  "default": false,
  "visible_if": [
   "traps",
   "few",
   "many"
  ]
 },
 {
  "key": "traplock",
  "category": "Items",
  "short_key": "-l",
  "label": "Item lock traps",
  "description": "Link turns gray and can't use items for 15 seconds.",
  "aesthetic": false,
  "default": false,
  "visible_if": [
   "traps",
   "few",
   "many"
  ]
 },
 {
  "key": "wallets",
  "category": "Items",
  "short_key": "0",
  "label": "Wallets",
  "description": "Changes how Link carries rupees. Adds the small, large and tycoon wallets to the game and to the logic, and new rupee counts as drops and chest rewards.\n[On] Start with the small wallet (99 rupees).\n[Start without wallet] Link can't carry rupees until the first wallet is found. (Potential for unbeatable seeds in No logic with honest mode.)",
  "aesthetic": false,
  "default": "",
  "options": [
   {
    "key": "",
    "short": "",
    "label": "Off"
   },
   {
    "key": "on",
    "short": "o",
    "label": "On"
   },
   {
    "key": "nowallet",
    "short": "n",
    "label": "Start without wallet"
   }
  ]
 },
 {
  "key": "seashells",
  "category": "Items",
  "short_key": "s",
  "label": "Randomize hidden seashells",
  "description": "Randomizes the secret sea shells hiding in the ground/trees/mansion. (Chests are always randomized.)",
  "aesthetic": false,
  "default": true
 },
 {
  "key": "seashellsensor",
  "category": "Items",
  "short_key": "_h",
  "label": "Seashell sensor",
  "description": "A sound plays when you enter a screen with a seashell spot you have not found yet.",
  "aesthetic": false,
  "default": false
 },
 {
  "key": "heartcontainers",
  "category": "Items",
  "short_key": "H",
  "label": "Randomize heart containers",
  "description": "Includes boss heart container drops in the item pool",
  "aesthetic": false,
  "default": true
 },
 {
  "key": "instruments",
  "category": "Items",
  "short_key": "I",
  "label": "Randomize instruments",
  "description": "Instruments are placed on random locations, dungeon goal will just contain a random item.",
  "aesthetic": false,
  "default": false
 },
 {
  "key": "tradequest",
  "category": "Items",
  "short_key": "T",
  "label": "Randomize trade quest",
  "description": "Trade quest items are randomized, each NPC takes its normal trade quest item, but gives a random item.",
  "aesthetic": false,
  "default": true
 },
 {
  "key": "witch",
  "category": "Items",
  "short_key": "W",
  "label": "Randomize item given by the witch",
  "description": "Adds both the Toadstool and the reward for giving the Toadstool to the witch to the item pool.",
  "aesthetic": false,
  "default": true
 },
 {
  "key": "rooster",
  "category": "Items",
  "short_key": "R",
  "label": "Add the rooster",
  "description": "Adds the rooster to the item pool. Without this option, the rooster spot is still a check giving an item. But you will never find the rooster. In that case, any rooster spot is accessible without rooster by other means.",
  "aesthetic": false,
  "default": true
 },
 {
  "key": "boomerang",
  "category": "Items",
  "short_key": "Z",
  "label": "Boomerang trade",
  "description": "\n[Normal] Requires Magnifying Lens to get the Boomerang.\n[Trade] Allows to trade an inventory item for a random other inventory item. The Boomerang is shuffled.\n[Gift] You get a random gift of any item, and the Boomerang is shuffled.",
  "aesthetic": false,
  "default": "gift",
  "options": [
   {
    "key": "default",
    "short": "d",
    "label": "Normal"
   },
   {
    "key": "trade",
    "short": "t",
    "label": "Trade"
   },
   {
    "key": "gift",
    "short": "g",
    "label": "Gift"
   }
  ]
 },
 {
  "key": "dungeon_keys",
  "category": "Dungeon Items",
  "short_key": "k",
  "label": "Dungeon keys",
  "description": "Sets if dungeon keys can only be in their respective dungeon, or everywhere.\n[Standard] Dungeon keys are only in their dungeon.\n[Keysanity] Dungeon keys can be anywhere.\n[Removed] No keys, key doors are already open. (also known as Keysy)",
  "aesthetic": false,
  "default": "",
  "options": [
   {
    "key": "",
    "short": "",
    "label": "Standard"
   },
   {
    "key": "keysanity",
    "short": "k",
    "label": "Keysanity"
   },
   {
    "key": "removed",
    "short": "r",
    "label": "Removed"
   }
  ]
 },
 {
  "key": "nightmare_keys",
  "category": "Dungeon Items",
  "short_key": "n",
  "label": "Nightmare keys",
  "description": "Sets if dungeon keys can only be in their respective dungeon, or everywhere.\n[Standard] Nightmare keys are only in their dungeon.\n[Keysanity] Nightmare keys can be anywhere.\n[Removed] No nightmare keys, nightmare doors are already open. (also known as Keysy)",
  "aesthetic": false,
  "default": "",
  "options": [
   {
    "key": "",
    "short": "",
    "label": "Standard"
   },
   {
    "key": "keysanity",
    "short": "k",
    "label": "Keysanity"
   },
   {
    "key": "removed",
    "short": "r",
    "label": "Removed"
   }
  ]
 },
 {
  "key": "dungeon_beaks",
  "category": "Dungeon Items",
  "short_key": "Y",
  "label": "Dungeon beaks",
  "description": "Sets if dungeon beaks can only be in their respective dungeon, or everywhere.\n[Standard] Dungeon beaks are only in their dungeon.\n[Keysanity] Dungeon beaks can be anywhere.\n[Removed] No beaks.",
  "aesthetic": false,
  "default": "",
  "options": [
   {
    "key": "",
    "short": "",
    "label": "Standard"
   },
   {
    "key": "keysanity",
    "short": "k",
    "label": "Keysanity"
   },
   {
    "key": "removed",
    "short": "r",
    "label": "Removed"
   }
  ]
 },
 {
  "key": "dungeon_maps",
  "category": "Dungeon Items",
  "short_key": "D",
  "label": "Dungeon map/compass",
  "description": "Sets if dungeon maps/compasses can only be in their respective dungeon, or everywhere.\n[Standard] Dungeon maps/compasses are only in their dungeon.\n[Keysanity] Dungeon maps/compasses can be anywhere.\n[Removed] No maps/compasses.",
  "aesthetic": false,
  "default": "",
  "options": [
   {
    "key": "",
    "short": "",
    "label": "Standard"
   },
   {
    "key": "keysanity",
    "short": "k",
    "label": "Keysanity"
   },
   {
    "key": "removed",
    "short": "r",
    "label": "Removed"
   }
  ]
 },
 {
  "key": "keyrings",
  "category": "Dungeon Items",
  "short_key": "_k",
  "label": "Key rings",
  "description": "All of a dungeon's small keys are found as a single item.",
  "aesthetic": false,
  "default": false
 },
 {
  "key": "bosssouls",
  "category": "Dungeon Items",
  "short_key": "_o",
  "label": "Boss souls",
  "description": "Bosses only spawn once you find their soul.",
  "aesthetic": false,
  "default": false
 },
 {
  "key": "potsanity",
  "category": "Dungeon Items",
  "short_key": "_p",
  "label": "Dungeon pots",
  "description": "Pots in dungeons hold checks. Lift one to get its item (needs the Power Bracelet).\n[Rare] One pot in some rooms with pots.\n[Common] One pot in every room with pots.\n[Many] Half the pots.\n[Insanity] Every pot.",
  "aesthetic": false,
  "default": "",
  "options": [
   {
    "key": "",
    "short": "",
    "label": "Normal"
   },
   {
    "key": "rare",
    "short": "r",
    "label": "Rare"
   },
   {
    "key": "common",
    "short": "c",
    "label": "Common"
   },
   {
    "key": "many",
    "short": "m",
    "label": "Many"
   },
   {
    "key": "insanity",
    "short": "i",
    "label": "Insanity"
   }
  ]
 },
 {
  "key": "bushsanity",
  "category": "Dungeon Items",
  "short_key": "_q",
  "label": "Overworld bushes",
  "description": "Bushes outside hold checks. Cut or lift one to get its item.\n[Rare] One bush on some screens with bushes.\n[Common] One bush on every screen with bushes.\n[Many] Half the bushes.\n[Insanity] Every bush.",
  "aesthetic": false,
  "default": "",
  "options": [
   {
    "key": "",
    "short": "",
    "label": "Normal"
   },
   {
    "key": "rare",
    "short": "r",
    "label": "Rare"
   },
   {
    "key": "common",
    "short": "c",
    "label": "Common"
   },
   {
    "key": "many",
    "short": "m",
    "label": "Many"
   },
   {
    "key": "insanity",
    "short": "i",
    "label": "Insanity"
   }
  ]
 },
 {
  "key": "rocksanity",
  "category": "Dungeon Items",
  "short_key": "_r",
  "label": "Overworld rocks",
  "description": "Rocks and skulls outside hold checks. Lift one to get its item (needs the Power Bracelet).\n[Rare] One rock on some screens with rocks.\n[Common] One rock on every screen with rocks.\n[Many] Half the rocks.\n[Insanity] Every rock.",
  "aesthetic": false,
  "default": "",
  "options": [
   {
    "key": "",
    "short": "",
    "label": "Normal"
   },
   {
    "key": "rare",
    "short": "r",
    "label": "Rare"
   },
   {
    "key": "common",
    "short": "c",
    "label": "Common"
   },
   {
    "key": "many",
    "short": "m",
    "label": "Many"
   },
   {
    "key": "insanity",
    "short": "i",
    "label": "Insanity"
   }
  ]
 },
 {
  "key": "cavesanity",
  "category": "Dungeon Items",
  "short_key": "_u",
  "label": "Caves and houses",
  "description": "Pots, rocks and bushes in caves and houses hold checks.\n[Rare] One in some rooms.\n[Common] One in every room that has them.\n[Many] Half of them.\n[Insanity] All of them.",
  "aesthetic": false,
  "default": "",
  "options": [
   {
    "key": "",
    "short": "",
    "label": "Normal"
   },
   {
    "key": "rare",
    "short": "r",
    "label": "Rare"
   },
   {
    "key": "common",
    "short": "c",
    "label": "Common"
   },
   {
    "key": "many",
    "short": "m",
    "label": "Many"
   },
   {
    "key": "insanity",
    "short": "i",
    "label": "Insanity"
   }
  ]
 },
 {
  "key": "enemysanity",
  "category": "Dungeon Items",
  "short_key": "_y",
  "label": "Enemy drops",
  "description": "Enemies hold checks. Defeat one to drop its item.\n[Rare] One enemy in some rooms.\n[Common] One enemy in every room with enemies.\n[Many] Half the enemies.\n[Insanity] Every enemy.",
  "aesthetic": false,
  "default": "",
  "options": [
   {
    "key": "",
    "short": "",
    "label": "Normal"
   },
   {
    "key": "rare",
    "short": "r",
    "label": "Rare"
   },
   {
    "key": "common",
    "short": "c",
    "label": "Common"
   },
   {
    "key": "many",
    "short": "m",
    "label": "Many"
   },
   {
    "key": "insanity",
    "short": "i",
    "label": "Insanity"
   }
  ]
 },
 {
  "key": "potcolor",
  "category": "Dungeon Items",
  "short_key": "-p",
  "label": "Pot color",
  "description": "Pots that still hold a check are drawn in this color.",
  "aesthetic": false,
  "default": "purple",
  "options": [
   {
    "key": "purple",
    "short": "",
    "label": "Purple"
   },
   {
    "key": "red",
    "short": "r",
    "label": "Red"
   },
   {
    "key": "gold",
    "short": "g",
    "label": "Gold"
   },
   {
    "key": "blue",
    "short": "b",
    "label": "Blue"
   },
   {
    "key": "white",
    "short": "w",
    "label": "White"
   },
   {
    "key": "off",
    "short": "n",
    "label": "Off"
   }
  ]
 },
 {
  "key": "bushcolor",
  "category": "Dungeon Items",
  "short_key": "-q",
  "label": "Bush color",
  "description": "Bushes and crystals that still hold a check are drawn in this color.",
  "aesthetic": false,
  "default": "purple",
  "options": [
   {
    "key": "purple",
    "short": "",
    "label": "Purple"
   },
   {
    "key": "red",
    "short": "r",
    "label": "Red"
   },
   {
    "key": "gold",
    "short": "g",
    "label": "Gold"
   },
   {
    "key": "blue",
    "short": "b",
    "label": "Blue"
   },
   {
    "key": "white",
    "short": "w",
    "label": "White"
   },
   {
    "key": "off",
    "short": "n",
    "label": "Off"
   }
  ]
 },
 {
  "key": "rockcolor",
  "category": "Dungeon Items",
  "short_key": "-r",
  "label": "Rock color",
  "description": "Rocks that still hold a check are drawn in this color.",
  "aesthetic": false,
  "default": "purple",
  "options": [
   {
    "key": "purple",
    "short": "",
    "label": "Purple"
   },
   {
    "key": "red",
    "short": "r",
    "label": "Red"
   },
   {
    "key": "gold",
    "short": "g",
    "label": "Gold"
   },
   {
    "key": "blue",
    "short": "b",
    "label": "Blue"
   },
   {
    "key": "white",
    "short": "w",
    "label": "White"
   },
   {
    "key": "off",
    "short": "n",
    "label": "Off"
   }
  ]
 },
 {
  "key": "enemycolor",
  "category": "Dungeon Items",
  "short_key": "-y",
  "label": "Enemy glow",
  "description": "Enemies that still hold a check glow in this color.",
  "aesthetic": false,
  "default": "purple",
  "options": [
   {
    "key": "purple",
    "short": "",
    "label": "Purple"
   },
   {
    "key": "red",
    "short": "r",
    "label": "Red"
   },
   {
    "key": "gold",
    "short": "g",
    "label": "Gold"
   },
   {
    "key": "blue",
    "short": "b",
    "label": "Blue"
   },
   {
    "key": "white",
    "short": "w",
    "label": "White"
   },
   {
    "key": "off",
    "short": "n",
    "label": "Off"
   }
  ]
 },
 {
  "key": "enemymarker",
  "category": "Dungeon Items",
  "short_key": "-Y",
  "label": "Enemy marker",
  "description": "Place a marker on each enemy that still has a drop.",
  "aesthetic": false,
  "default": "none",
  "options": [
   {
    "key": "none",
    "short": "",
    "label": "None"
   },
   {
    "key": "star",
    "short": "s",
    "label": "Star"
   },
   {
    "key": "question",
    "short": "q",
    "label": "Question mark"
   },
   {
    "key": "item",
    "short": "i",
    "label": "The drop"
   }
  ]
 },
 {
  "key": "chestcolors",
  "category": "Dungeon Items",
  "short_key": "_c",
  "label": "Chests match contents",
  "description": "Gold chests hold important items, blue chests hold keys. Others look normal.",
  "aesthetic": false,
  "default": false
 },
 {
  "key": "randomstartlocation",
  "category": "Entrances",
  "short_key": "r",
  "label": "Random start location",
  "description": "Randomize where your starting house is located",
  "aesthetic": false,
  "default": false
 },
 {
  "key": "dungeonshuffle",
  "category": "Entrances",
  "short_key": "u",
  "label": "Dungeon shuffle",
  "description": "Randomizes the dungeon that each dungeon entrance leads to",
  "aesthetic": false,
  "default": false
 },
 {
  "key": "entranceshuffle",
  "category": "Entrances",
  "short_key": "E",
  "label": "Entrance randomizer",
  "description": "Randomizes where overworld entrances lead to.\n[Simple] Single entrance caves that contain items are randomized.\n[Split] Connector caves are also randomized, in a separate pool from single entrance caves.\n[Mixed] Connector caves are also randomized, in the same pool as single entrance caves.\n[Wild] Connections can go from overworld to overworld, or inside to inside.\n[Chaos] Entrance and exits are decoupled.\n[Insane] Combines chaos and wild, anything goes anywhere, there is no God.\n[Madness] Even worse then insane, it makes it so multiple entrances can lead to the same location.\nIf random start location and/or dungeon shuffle is enabled, then these will be shuffled with all the entrances.",
  "aesthetic": false,
  "default": "none",
  "options": [
   {
    "key": "none",
    "short": "",
    "label": "Default"
   },
   {
    "key": "simple",
    "short": "s",
    "label": "Simple"
   },
   {
    "key": "split",
    "short": "S",
    "label": "Split"
   },
   {
    "key": "mixed",
    "short": "m",
    "label": "Mixed"
   },
   {
    "key": "wild",
    "short": "w",
    "label": "Wild"
   },
   {
    "key": "chaos",
    "short": "c",
    "label": "Chaos"
   },
   {
    "key": "insane",
    "short": "i",
    "label": "Insane"
   },
   {
    "key": "madness",
    "short": "M",
    "label": "Madness"
   }
  ]
 },
 {
  "key": "shufflejunk",
  "category": "Entrances",
  "short_key": "j",
  "label": "Shuffle itemless entrances",
  "description": "Caves/houses without items are also randomized when entrance shuffle is set.",
  "aesthetic": false,
  "default": false,
  "visible_if": [
   "entranceshuffle",
   "simple",
   "split",
   "mixed",
   "wild",
   "chaos",
   "insane",
   "madness"
  ]
 },
 {
  "key": "shuffleannoying",
  "category": "Entrances",
  "short_key": "a",
  "label": "Shuffle annoying entrances",
  "description": "A few very annoying entrances (Mamu and the Raft House) will also be randomized when entrance shuffle is set.",
  "aesthetic": false,
  "default": false,
  "visible_if": [
   "entranceshuffle",
   "simple",
   "split",
   "mixed",
   "wild",
   "chaos",
   "insane",
   "madness"
  ]
 },
 {
  "key": "shufflewater",
  "category": "Entrances",
  "short_key": "w",
  "label": "Shuffle water entrances",
  "description": "Entrances that lead to water (Manbo and Damp Cave) will also be randomized when entrance shuffle is set. Use the warp-to-home from the Save & Quit menu if you get stuck (hold A+B+Start+Select until it works).",
  "aesthetic": false,
  "default": false,
  "visible_if": [
   "entranceshuffle",
   "simple",
   "split",
   "mixed",
   "wild",
   "chaos",
   "insane",
   "madness"
  ]
 },
 {
  "key": "boss",
  "category": "Gameplay",
  "short_key": "B",
  "label": "Boss shuffle",
  "description": "Randomizes the dungeon bosses that each dungeon has.",
  "aesthetic": false,
  "default": "default",
  "options": [
   {
    "key": "default",
    "short": "",
    "label": "Normal"
   },
   {
    "key": "shuffle",
    "short": "s",
    "label": "Shuffle"
   },
   {
    "key": "random",
    "short": "r",
    "label": "Randomize"
   }
  ]
 },
 {
  "key": "miniboss",
  "category": "Gameplay",
  "short_key": "b",
  "label": "Miniboss shuffle",
  "description": "Randomizes the dungeon minibosses that each dungeon has.",
  "aesthetic": false,
  "default": "default",
  "options": [
   {
    "key": "default",
    "short": "",
    "label": "Normal"
   },
   {
    "key": "shuffle",
    "short": "s",
    "label": "Shuffle"
   },
   {
    "key": "random",
    "short": "r",
    "label": "Randomize"
   }
  ]
 },
 {
  "key": "goal",
  "category": "Gameplay",
  "short_key": "G",
  "label": "Goal",
  "description": "Changes the goal of the game.\n[Vanilla] 8 instruments required to open the egg.\n[X instruments] A number of instruments required to open the egg.\n[X specific instruments] A number of specific instruments required to open the egg. The sign at Mt. Tamaranch will tell you what they are.\n[Egg already open] The egg is already open, just head for it once you have the items needed to defeat the boss.\n[Randomized instrument count] A random number of instruments required to open the egg, between 0 and 8.\n[Random short/long game] A random number of instruments required to open the egg, chosen between 0-4 and 5-8 respectively.\n[Seashell hunt] The egg will open once you collected 20 seashells. Instruments are replaced by seashells and shuffled.\n[Bingo] Generate a 5x5 bingo board with various goals. Complete one row/column or diagonal to win!\n[Double/Triple Bingo] Bingo, but need to complete multiple rows/columns/diagonals to win!\n[Bingo-25] Bingo, but need to fill the whole bingo card to win!\n[Sign Maze] Go on a long trip on the overworld sign maze to open the egg.\n[Triforce hunt] 30 Triforce Pieces replace junk items. Finding the 20th wins the game.\n[Mix and match] Pick your own goals below.",
  "aesthetic": false,
  "default": "vanilla",
  "options": [
   {
    "key": "vanilla",
    "short": "v",
    "label": "Vanilla"
   },
   {
    "key": "instruments",
    "short": "i",
    "label": "X instruments"
   },
   {
    "key": "specific",
    "short": "s",
    "label": "X specific instruments"
   },
   {
    "key": "open",
    "short": "O",
    "label": "Egg already open"
   },
   {
    "key": "open-4",
    "short": "4",
    "label": "Random short game (0-4)"
   },
   {
    "key": "5-8",
    "short": "8",
    "label": "Random long game (5-8)"
   },
   {
    "key": "seashells",
    "short": "S",
    "label": "Seashell hunt (20)"
   },
   {
    "key": "bingo",
    "short": "b",
    "label": "Bingo!"
   },
   {
    "key": "bingo-double",
    "short": "d",
    "label": "Double Bingo!"
   },
   {
    "key": "bingo-triple",
    "short": "t",
    "label": "Triple Bingo!"
   },
   {
    "key": "bingo-full",
    "short": "B",
    "label": "Bingo-25!"
   },
   {
    "key": "maze",
    "short": "m",
    "label": "Sign Maze"
   },
   {
    "key": "triforce",
    "short": "T",
    "label": "Triforce hunt (20/30)"
   },
   {
    "key": "mix",
    "short": "x",
    "label": "Mix and match"
   }
  ]
 },
 {
  "key": "mix_instruments",
  "category": "Gameplay",
  "short_key": "1",
  "label": "Goal: instruments",
  "description": "Instruments to find.",
  "aesthetic": false,
  "default": "",
  "options": [
   {
    "key": "",
    "short": "",
    "label": "Off"
   },
   {
    "key": "1",
    "short": "1",
    "label": "1 instrument"
   },
   {
    "key": "2",
    "short": "2",
    "label": "2 instruments"
   },
   {
    "key": "3",
    "short": "3",
    "label": "3 instruments"
   },
   {
    "key": "4",
    "short": "4",
    "label": "4 instruments"
   },
   {
    "key": "5",
    "short": "5",
    "label": "5 instruments"
   },
   {
    "key": "6",
    "short": "6",
    "label": "6 instruments"
   },
   {
    "key": "7",
    "short": "7",
    "label": "7 instruments"
   },
   {
    "key": "8",
    "short": "8",
    "label": "8 instruments"
   }
  ],
  "visible_if": [
   "goal",
   "mix"
  ]
 },
 {
  "key": "mix_seashells",
  "category": "Gameplay",
  "short_key": "2",
  "label": "Goal: seashells",
  "description": "Seashells to find. The Seashell Mansion gives a heart piece instead.",
  "aesthetic": false,
  "default": "",
  "options": [
   {
    "key": "",
    "short": "",
    "label": "Off"
   },
   {
    "key": "10",
    "short": "1",
    "label": "10 seashells"
   },
   {
    "key": "15",
    "short": "5",
    "label": "15 seashells"
   },
   {
    "key": "20",
    "short": "2",
    "label": "20 seashells"
   }
  ],
  "visible_if": [
   "goal",
   "mix"
  ]
 },
 {
  "key": "mix_triforce",
  "category": "Gameplay",
  "short_key": "3",
  "label": "Goal: triforce pieces",
  "description": "Find 20 of the 30 triforce pieces.",
  "aesthetic": false,
  "default": false,
  "visible_if": [
   "goal",
   "mix"
  ]
 },
 {
  "key": "mix_bingo",
  "category": "Gameplay",
  "short_key": "4",
  "label": "Goal: bingo",
  "description": "Complete the bingo board in Marin's house, then look at it.",
  "aesthetic": false,
  "default": "",
  "options": [
   {
    "key": "",
    "short": "",
    "label": "Off"
   },
   {
    "key": "bingo",
    "short": "b",
    "label": "Bingo"
   },
   {
    "key": "bingo-double",
    "short": "d",
    "label": "Double bingo"
   },
   {
    "key": "bingo-triple",
    "short": "t",
    "label": "Triple bingo"
   },
   {
    "key": "bingo-full",
    "short": "B",
    "label": "Bingo-25"
   }
  ],
  "visible_if": [
   "goal",
   "mix"
  ]
 },
 {
  "key": "mix_need",
  "category": "Gameplay",
  "short_key": "8",
  "label": "Goals needed",
  "description": "Win with all the goals above, or with any one of them.",
  "aesthetic": false,
  "default": "all",
  "options": [
   {
    "key": "all",
    "short": "",
    "label": "All of them"
   },
   {
    "key": "any",
    "short": "a",
    "label": "Any one"
   }
  ],
  "visible_if": [
   "goal",
   "mix"
  ]
 },
 {
  "key": "mix_end",
  "category": "Gameplay",
  "short_key": "9",
  "label": "When the goals are done",
  "description": "Open the Wind Fish's egg (then beat the Nightmare), or win right away.",
  "aesthetic": false,
  "default": "egg",
  "options": [
   {
    "key": "egg",
    "short": "",
    "label": "Open the egg"
   },
   {
    "key": "win",
    "short": "w",
    "label": "Win right away"
   }
  ],
  "visible_if": [
   "goal",
   "mix"
  ]
 },
 {
  "key": "goalcount",
  "category": "Gameplay",
  "short_key": "i",
  "label": "Goal count",
  "description": "Amount of instruments to find for the instruments goal.",
  "aesthetic": false,
  "default": "4",
  "options": [
   {
    "key": "7",
    "short": "7",
    "label": "7 instruments"
   },
   {
    "key": "6",
    "short": "6",
    "label": "6 instruments"
   },
   {
    "key": "5",
    "short": "5",
    "label": "5 instruments"
   },
   {
    "key": "4",
    "short": "4",
    "label": "4 instruments"
   },
   {
    "key": "3",
    "short": "3",
    "label": "3 instruments"
   },
   {
    "key": "2",
    "short": "2",
    "label": "2 instruments"
   },
   {
    "key": "1",
    "short": "1",
    "label": "1 instrument"
   },
   {
    "key": "0",
    "short": "0",
    "label": "No instruments"
   },
   {
    "key": "random",
    "short": "R",
    "label": "Random instrument count"
   }
  ],
  "visible_if": [
   "goal",
   "instruments",
   "specific"
  ]
 },
 {
  "key": "itempool",
  "category": "Gameplay",
  "short_key": "P",
  "label": "Item pool",
  "description": "Effects which items are shuffled.\n[Casual] Places more inventory and key items so the seed is easier.\n[More keys] Adds more small keys and extra nightmare keys so dungeons are easier.\n[Path of pain] ...just find out yourself.",
  "aesthetic": false,
  "default": "",
  "options": [
   {
    "key": "",
    "short": "",
    "label": "Normal"
   },
   {
    "key": "casual",
    "short": "c",
    "label": "Casual"
   },
   {
    "key": "pain",
    "short": "p",
    "label": "Path of Pain"
   },
   {
    "key": "keyup",
    "short": "k",
    "label": "More keys"
   }
  ]
 },
 {
  "key": "hpmode",
  "category": "Gameplay",
  "short_key": "m",
  "label": "Health mode",
  "description": "\n[Normal] Health works as you would expect.\n[Inverted] You start with 9 heart containers, but killing a boss will take a heart container instead of giving one.\n[Start with 1] Normal game, you just start with 1 heart instead of 3.\n[Low max] Replace heart containers with heart pieces.\n[5 Hit Challenge] You can take 5 hits before you die, no healing, no saving.",
  "aesthetic": false,
  "default": "default",
  "options": [
   {
    "key": "default",
    "short": "",
    "label": "Normal"
   },
   {
    "key": "inverted",
    "short": "i",
    "label": "Inverted"
   },
   {
    "key": "1",
    "short": "1",
    "label": "Start with 1 heart"
   },
   {
    "key": "low",
    "short": "l",
    "label": "Low max"
   },
   {
    "key": "5hit",
    "short": "5",
    "label": "5Hit Challenge"
   }
  ]
 },
 {
  "key": "hardmode",
  "category": "Gameplay",
  "short_key": "X",
  "label": "Hard mode",
  "description": "\n[Oracle] Less iframes and heath from drops. Bombs damage yourself. Water damages you without flippers. No Piece of Power or Guardian Acorn drops.\n[Hero] Switch version hero mode, double damage, no heart/fairy drops.\n[One hit KO] You die on a single hit, always.",
  "aesthetic": false,
  "default": "none",
  "options": [
   {
    "key": "none",
    "short": "",
    "label": "Disabled"
   },
   {
    "key": "oracle",
    "short": "O",
    "label": "Oracle"
   },
   {
    "key": "hero",
    "short": "H",
    "label": "Hero"
   },
   {
    "key": "ohko",
    "short": "1",
    "label": "One hit KO"
   }
  ]
 },
 {
  "key": "steal",
  "category": "Gameplay",
  "short_key": "t",
  "label": "Stealing from the shop",
  "description": "Effects when you can steal from the shop. Stealing is bad and never in logic.\n[Normal] Requires the sword before you can steal.\n[Always] You can always steal from the shop.\n[Never] You can never steal from the shop.\n[GGS] Glitches get stitches, do not try to rob the shopkeeper by S&Q...",
  "aesthetic": false,
  "default": "default",
  "options": [
   {
    "key": "always",
    "short": "a",
    "label": "Always"
   },
   {
    "key": "never",
    "short": "n",
    "label": "Never"
   },
   {
    "key": "default",
    "short": "",
    "label": "Normal"
   },
   {
    "key": "ggs",
    "short": "g",
    "label": "GGS"
   },
   {
    "key": "nosteal",
    "short": "h",
    "label": "No stealing"
   }
  ]
 },
 {
  "key": "enemies",
  "category": "Enemizer",
  "short_key": "e",
  "label": "Enemizer",
  "description": "Randomizes which enemies are placed.",
  "aesthetic": false,
  "default": "default",
  "options": [
   {
    "key": "default",
    "short": "",
    "label": "Off"
   },
   {
    "key": "overworld",
    "short": "o",
    "label": "Overworld"
   },
   {
    "key": "dungeons",
    "short": "d",
    "label": "Dungeons"
   },
   {
    "key": "both",
    "short": "b",
    "label": "Both"
   }
  ]
 },
 {
  "key": "enemydifficulty",
  "category": "Enemizer",
  "short_key": "_d",
  "label": "Enemy difficulty",
  "description": "[Similar] Enemies swap with ones of the same strength.\n[Ramp] Weak enemies early, strong ones late.",
  "aesthetic": false,
  "default": "similar",
  "options": [
   {
    "key": "similar",
    "short": "",
    "label": "Similar"
   },
   {
    "key": "easier",
    "short": "e",
    "label": "Easier"
   },
   {
    "key": "harder",
    "short": "h",
    "label": "Harder"
   },
   {
    "key": "random",
    "short": "r",
    "label": "Random"
   },
   {
    "key": "ramp",
    "short": "p",
    "label": "Ramp"
   }
  ]
 },
 {
  "key": "annoyingenemies",
  "category": "Enemizer",
  "short_key": "_a",
  "label": "Annoying enemies",
  "description": "Like Like, Anti-Fairy, Pols Voice, Wizrobe, Bombites.",
  "aesthetic": false,
  "default": "include",
  "options": [
   {
    "key": "include",
    "short": "",
    "label": "Include"
   },
   {
    "key": "exclude",
    "short": "x",
    "label": "Exclude"
   }
  ]
 },
 {
  "key": "enemylocks",
  "category": "Enemizer",
  "short_key": "_l",
  "label": "Enemy item locks",
  "description": "Rooms that reward killing enemies can get enemies that need other items. The logic follows.",
  "aesthetic": false,
  "default": false
 },
 {
  "key": "enemyhealth",
  "category": "Enemizer",
  "short_key": "_e",
  "label": "Enemy health",
  "description": "[Easier] 50-100%. [Harder] 100-300%. [Random] 50-300%.\n[Ramp] Normal at the start, up to 3x with 8 instruments.",
  "aesthetic": false,
  "default": "normal",
  "options": [
   {
    "key": "normal",
    "short": "",
    "label": "Normal"
   },
   {
    "key": "easier",
    "short": "e",
    "label": "Easier"
   },
   {
    "key": "harder",
    "short": "h",
    "label": "Harder"
   },
   {
    "key": "random",
    "short": "r",
    "label": "Random"
   },
   {
    "key": "ramp",
    "short": "p",
    "label": "Ramp"
   }
  ]
 },
 {
  "key": "enemydamage",
  "category": "Enemizer",
  "short_key": "_D",
  "label": "Enemy damage",
  "description": "[Easier] 50-100%. [Harder] 100-300%. [Random] 50-300%.\n[Ramp] Normal at the start, up to 3x with 8 instruments.",
  "aesthetic": false,
  "default": "normal",
  "options": [
   {
    "key": "normal",
    "short": "",
    "label": "Normal"
   },
   {
    "key": "easier",
    "short": "e",
    "label": "Easier"
   },
   {
    "key": "harder",
    "short": "h",
    "label": "Harder"
   },
   {
    "key": "random",
    "short": "r",
    "label": "Random"
   },
   {
    "key": "ramp",
    "short": "p",
    "label": "Ramp"
   }
  ]
 },
 {
  "key": "evilshop",
  "category": "Special",
  "short_key": "v",
  "label": "Evil shop",
  "description": "Replaces the grandpa house with an evil shop, where you can sell heart pieces.",
  "aesthetic": false,
  "default": "",
  "options": [
   {
    "key": "",
    "short": "",
    "label": "Disabled"
   },
   {
    "key": "enabled",
    "short": "e",
    "label": "Enabled"
   }
  ]
 },
 {
  "key": "bowwow",
  "category": "Special",
  "short_key": "g",
  "label": "Good boy mode",
  "description": "Allows Bowwow to be taken into any area, damage bosses and more enemies. If enabled you always start with Bowwow. Swordless option removes the swords from the game and requires you to beat the game without a sword and just Bowwow.",
  "aesthetic": false,
  "default": "normal",
  "options": [
   {
    "key": "normal",
    "short": "",
    "label": "Disabled"
   },
   {
    "key": "always",
    "short": "a",
    "label": "Enabled"
   },
   {
    "key": "swordless",
    "short": "s",
    "label": "Enabled (swordless)"
   }
  ]
 },
 {
  "key": "overworld",
  "category": "Special",
  "short_key": "O",
  "label": "Overworld",
  "description": "\n[Dungeon Dive] Create a different overworld where all the dungeons are directly accessible and almost no chests are located in the overworld.\n[No dungeons] All dungeons only consist of a boss fight and a instrument reward. Rest of the dungeon is removed.\n[Dungeon Chain] Overworld is fully removed and all dungeons are chained together.\n[Random] Creates a randomized overworld. WARNING: This will error out often during generation, work in progress.\n[ALttP] Overworld is replaced with one based on A Link to the Past. Also adds the Hammer to the item pool, along with stakes that require the Hammer to remove. WARNING: Work in progress, please report any bugs!",
  "aesthetic": false,
  "default": "normal",
  "options": [
   {
    "key": "normal",
    "short": "",
    "label": "Normal"
   },
   {
    "key": "dungeondive",
    "short": "D",
    "label": "Dungeon dive"
   },
   {
    "key": "nodungeons",
    "short": "N",
    "label": "No dungeons"
   },
   {
    "key": "dungeonchain",
    "short": "C",
    "label": "Dungeon chain"
   },
   {
    "key": "random",
    "short": "R",
    "label": "Randomized"
   },
   {
    "key": "alttp",
    "short": "A",
    "label": "ALttP"
   }
  ]
 },
 {
  "key": "dungeonchainlength",
  "category": "Special",
  "short_key": "d",
  "label": "Chain length",
  "description": "Amount of dungeons in the dungeon chain.",
  "aesthetic": false,
  "default": "5",
  "options": [
   {
    "key": "3",
    "short": "3",
    "label": "3 Dungeons"
   },
   {
    "key": "4",
    "short": "4",
    "label": "4 Dungeons"
   },
   {
    "key": "5",
    "short": "5",
    "label": "5 Dungeons"
   },
   {
    "key": "6",
    "short": "6",
    "label": "6 Dungeons"
   },
   {
    "key": "7",
    "short": "7",
    "label": "7 Dungeons"
   },
   {
    "key": "8",
    "short": "8",
    "label": "8 Dungeons"
   }
  ],
  "visible_if": [
   "overworld",
   "dungeonchain"
  ]
 },
 {
  "key": "signmaze",
  "category": "Special",
  "short_key": "_m",
  "label": "Random signpost maze",
  "description": "Randomize the path to Mamu.",
  "aesthetic": false,
  "default": false
 },
 {
  "key": "eggpath",
  "category": "Special",
  "short_key": "_E",
  "label": "Random egg path",
  "description": "The 4 routes through the Wind Fish's Egg get random directions and 4 to 16 steps. The book in the library (read it with the magnifying lens) shows the route like normal.",
  "aesthetic": false,
  "default": false
 },
 {
  "key": "hints",
  "category": "Special",
  "short_key": "_H",
  "label": "Hints",
  "description": "What owl statues and library books tell you.\n[Off] No hints.\n[Vague] Riddles; the item could be one of a few.\n[Specific] Which item is where.\n[Hero] Way of the hero and foolish areas.\n[Mixed] A random mix of the above.",
  "aesthetic": false,
  "default": "",
  "options": [
   {
    "key": "off",
    "short": "o",
    "label": "Off"
   },
   {
    "key": "vague",
    "short": "v",
    "label": "Vague"
   },
   {
    "key": "",
    "short": "",
    "label": "Specific"
   },
   {
    "key": "hero",
    "short": "h",
    "label": "Hero"
   },
   {
    "key": "mixed",
    "short": "m",
    "label": "Mixed"
   }
  ]
 },
 {
  "key": "owlstatues",
  "category": "Special",
  "short_key": "o",
  "label": "Owl statues",
  "description": "Owl statues hold extra randomized items. Their hint shows after you take the item.",
  "aesthetic": false,
  "default": "",
  "options": [
   {
    "key": "",
    "short": "",
    "label": "Never"
   },
   {
    "key": "dungeon",
    "short": "D",
    "label": "In dungeons"
   },
   {
    "key": "overworld",
    "short": "O",
    "label": "On the overworld"
   },
   {
    "key": "both",
    "short": "B",
    "label": "Dungeons and Overworld"
   }
  ]
 },
 {
  "key": "keyholesanity",
  "category": "Special",
  "short_key": "K",
  "label": "Keyhole sanity",
  "description": "Makes the overworld keyholes give rewards and turns opening dungeons into findable items.",
  "aesthetic": false,
  "default": false
 },
 {
  "key": "shopsanity",
  "category": "Special",
  "short_key": "N",
  "label": "Shopsanity",
  "description": "\nTurns all the phone booths into extra shops, and lowers the prices, and allows buying the two shop items independent of each other.\n[Basic] Just extra shops.\n[Mixed] Each shop item has a 25% chance to be an important item; the others can be anything.\n[Important] Shops are guaranteed to have important items.\n                ",
  "aesthetic": false,
  "default": "",
  "options": [
   {
    "key": "",
    "short": "",
    "label": "Disabled"
   },
   {
    "key": "basic",
    "short": "b",
    "label": "Basic"
   },
   {
    "key": "mixed",
    "short": "m",
    "label": "Mixed"
   },
   {
    "key": "important",
    "short": "i",
    "label": "Important"
   }
  ]
 },
 {
  "key": "shopprices",
  "category": "Special",
  "short_key": "_P",
  "label": "Shop prices",
  "description": "Randomize the shop prices of key items. Crazy Tracy's medicine also scales at a reduced rate.\n[Cheap] 10-100 rupees.\n[Mid] 100-300 rupees.\n[Expensive] 300-999 rupees.\n[Random] 0-999 rupees.",
  "aesthetic": false,
  "default": "",
  "options": [
   {
    "key": "",
    "short": "",
    "label": "Vanilla"
   },
   {
    "key": "cheap",
    "short": "c",
    "label": "Cheap"
   },
   {
    "key": "mid",
    "short": "m",
    "label": "Mid"
   },
   {
    "key": "expensive",
    "short": "e",
    "label": "Expensive"
   },
   {
    "key": "random",
    "short": "r",
    "label": "Random"
   }
  ]
 },
 {
  "key": "superweapons",
  "category": "Special",
  "short_key": "q",
  "label": "Super weapons",
  "description": "All items become more powerful, faster, and stronger.\n[Choose] Pick which items get the upgrade.",
  "aesthetic": false,
  "default": "",
  "options": [
   {
    "key": "",
    "short": "",
    "label": "Off"
   },
   {
    "key": "on",
    "short": "1",
    "label": "On"
   },
   {
    "key": "choose",
    "short": "2",
    "label": "Choose"
   }
  ]
 },
 {
  "key": "superweaponitems",
  "category": "Special",
  "short_key": "_w",
  "label": "Super weapon items",
  "description": "Which items get the upgrade.",
  "aesthetic": false,
  "default": "",
  "visible_if": [
   "superweapons",
   "choose"
  ]
 },
 {
  "key": "swords4",
  "category": "Special",
  "short_key": "5",
  "label": "L3 and L4 swords",
  "description": "Adds 2 more swords. Each sword hits harder: L1 1, L2 2, L3 3, L4 4 damage. Sword beams too. Boosts (red mail, Piece of Power, spin or dash) each add one more hit.",
  "aesthetic": false,
  "default": false
 },
 {
  "key": "silverarrows",
  "category": "Special",
  "short_key": "6",
  "label": "Silver arrows",
  "description": "Adds the silver arrows: they do 2x damage. Found before the bow, they give you the bow.",
  "aesthetic": false,
  "default": "",
  "options": [
   {
    "key": "",
    "short": "",
    "label": "Off"
   },
   {
    "key": "on",
    "short": "1",
    "label": "On"
   }
  ]
 },
 {
  "key": "silvernightmare",
  "category": "Special",
  "short_key": "7",
  "label": "Silver arrows for the Nightmare",
  "description": "The Nightmare's last form can only be hurt once you have the silver arrows.",
  "aesthetic": false,
  "default": false,
  "visible_if": [
   "silverarrows",
   "on"
  ]
 },
 {
  "key": "lostwoods",
  "category": "Map",
  "short_key": "_W",
  "label": "Lost Woods",
  "description": "Add the classic lost woods puzzle to the mysterious woods entrance.",
  "aesthetic": false,
  "default": true
 },
 {
  "key": "warpmenu",
  "category": "Map",
  "short_key": "_M",
  "label": "Warp menu",
  "description": "Manbo's Mambo opens the map: pick a warp hole or dungeon you've found.",
  "aesthetic": false,
  "default": "",
  "options": [
   {
    "key": "",
    "short": "",
    "label": "Off"
   },
   {
    "key": "holes",
    "short": "h",
    "label": "Warp holes"
   },
   {
    "key": "dungeons",
    "short": "d",
    "label": "Warp holes + dungeons"
   }
  ]
 },
 {
  "key": "checksonmap",
  "category": "Map",
  "short_key": "_C",
  "label": "Checks on map",
  "description": "The map shows how many checks are left in the area under the cursor.",
  "aesthetic": false,
  "default": false
 },
 {
  "key": "mapnotes",
  "category": "Map",
  "short_key": "_N",
  "label": "Map notes",
  "description": "Write notes on the overworld map, e.g. to keep track of where entrances lead (Game Boy Color only).\nRest the map cursor on a cell to see its note; Select writes or changes it (B closes the map).\nIn the editor: A types, B deletes, Start saves, Select cancels. Notes are kept per save file.",
  "aesthetic": true,
  "default": true
 },
 {
  "key": "quickswap",
  "category": "User options",
  "short_key": "Q",
  "label": "Quickswap",
  "description": "Adds that the select button swaps with either A or B. The item is swapped with the top inventory slot. The map is not available when quickswap is enabled.",
  "aesthetic": true,
  "default": "none",
  "options": [
   {
    "key": "none",
    "short": "",
    "label": "Disabled"
   },
   {
    "key": "a",
    "short": "a",
    "label": "Swap A button"
   },
   {
    "key": "b",
    "short": "b",
    "label": "Swap B button"
   }
  ]
 },
 {
  "key": "itembuttons",
  "category": "User options",
  "short_key": "U",
  "label": "Extra item buttons",
  "description": "Up to 6 more buttons that each use an item: X, Y, L, R, L2 and R2 with the \"SameBoy (Extra Buttons)\" RetroArch core, or hold Select and press A, B, Left, Right, Up or Down on any emulator.\nOn the pause screen, highlight an item and press the button (or Select + button) to bind it; bindings are kept per save file. The HUD shows the items on Y and X.\nTapping Select still opens the map; on the pause screen a Select tap toggles the status panel.",
  "aesthetic": true,
  "default": false,
  "needs_core": true
 },
 {
  "key": "dashbutton",
  "category": "User options",
  "short_key": "_B",
  "label": "Dash button",
  "description": "Hold this button to dash right away, once you have the Pegasus Boots (or from the start with Pseudo boots). Turns on the extra item buttons; the button is not used for an item.",
  "aesthetic": true,
  "default": "",
  "options": [
   {
    "key": "",
    "short": "",
    "label": "None"
   },
   {
    "key": "x",
    "short": "x",
    "label": "X"
   },
   {
    "key": "y",
    "short": "y",
    "label": "Y"
   },
   {
    "key": "l1",
    "short": "l",
    "label": "L1"
   },
   {
    "key": "r1",
    "short": "r",
    "label": "R1"
   },
   {
    "key": "l2",
    "short": "L",
    "label": "L2"
   },
   {
    "key": "r2",
    "short": "R",
    "label": "R2"
   }
  ],
  "needs_core": true
 },
 {
  "key": "quickdash",
  "category": "User options",
  "short_key": "J",
  "label": "Quick dash/jump",
  "description": "Double tap a direction to use an item without equipping it, once you own it.\n[Dash] Run with the Pegasus Boots.\n[Jump] While holding the shield, jump with Roc's Feather.",
  "aesthetic": true,
  "default": "none",
  "options": [
   {
    "key": "none",
    "short": "",
    "label": "Disabled"
   },
   {
    "key": "dash",
    "short": "d",
    "label": "Dash"
   },
   {
    "key": "jump",
    "short": "j",
    "label": "Jump"
   },
   {
    "key": "both",
    "short": "b",
    "label": "Dash and jump"
   }
  ]
 },
 {
  "key": "fastwalk",
  "category": "User options",
  "short_key": "_f",
  "label": "Faster walking",
  "description": "Link walks a little faster (about 20%). Running and the Piece of Power stay the same.",
  "aesthetic": true,
  "default": false
 },
 {
  "key": "freecamera",
  "category": "User options",
  "short_key": "_F",
  "label": "Free camera (test)",
  "description": "Test: around Mabe Village (the 9 screens around the village square) the view follows Link and shows the screens next to you.",
  "aesthetic": true,
  "default": false,
  "needs_core": true
 },
 {
  "key": "quicklift",
  "category": "User options",
  "short_key": "y",
  "label": "Quick lift",
  "description": "Push against a heavy rock for a moment to lift it, once you own the Power Bracelet. No need to equip the bracelet. A or B throws it.",
  "aesthetic": true,
  "default": false
 },
 {
  "key": "quickrestock",
  "category": "User options",
  "short_key": "z",
  "label": "Quick restock",
  "description": "Using an empty item buys one with rupees: an arrow for 1 rupee, a bomb or magic powder for 5 rupees.",
  "aesthetic": true,
  "default": false
 },
 {
  "key": "textmode",
  "category": "User options",
  "short_key": "f",
  "label": "Text mode",
  "description": "[Fast] Makes text appear twice as fast.\n[Instant] Each text box appears at once, and A or B goes straight to the next one.\n[No-Text] Removes all text from the game\n[No text boxes] Removes the text box when receiving an item (chests, dropped items, trade items)",
  "aesthetic": true,
  "default": "fast",
  "options": [
   {
    "key": "fast",
    "short": "",
    "label": "Fast"
   },
   {
    "key": "instant",
    "short": "i",
    "label": "Instant"
   },
   {
    "key": "default",
    "short": "d",
    "label": "Normal"
   },
   {
    "key": "none",
    "short": "n",
    "label": "No-text"
   },
   {
    "key": "notextbox",
    "short": "b",
    "label": "No text boxes"
   }
  ]
 },
 {
  "key": "lowhpbeep",
  "category": "User options",
  "short_key": "p",
  "label": "Low HP beeps",
  "description": "Slows or disables the low health beeping sound",
  "aesthetic": true,
  "default": "slow",
  "options": [
   {
    "key": "none",
    "short": "D",
    "label": "Disabled"
   },
   {
    "key": "slow",
    "short": "S",
    "label": "Slow"
   },
   {
    "key": "default",
    "short": "N",
    "label": "Normal"
   }
  ]
 },
 {
  "key": "noflash",
  "category": "User options",
  "short_key": "l",
  "label": "Remove flashing lights",
  "description": "Remove the flashing light effects from Mamu, shopkeeper and MadBatter. Useful for capture cards and people that are sensitive for these things.",
  "aesthetic": true,
  "default": true
 },
 {
  "key": "nagmessages",
  "category": "User options",
  "short_key": "S",
  "label": "Show nag messages",
  "description": "Enables the nag messages normally shown when touching stones and crystals.",
  "aesthetic": true,
  "default": false
 },
 {
  "key": "gfxmod",
  "category": "User options",
  "short_key": "c",
  "label": "Graphics",
  "description": "Generally affects at least Link's sprite, but can alter any graphics in the game.",
  "aesthetic": true,
  "default": "",
  "options": [
   {
    "key": "",
    "short": "",
    "label": "Default"
   },
   {
    "key": "AgesGirl.bin",
    "short": "AgesGirl.bin~",
    "label": "AgesGirl",
    "meta": "Zero Meaning"
   },
   {
    "key": "Bowwow.bin",
    "short": "Bowwow.bin~",
    "label": "Bowwow",
    "meta": "Linker"
   },
   {
    "key": "Braixen.bin",
    "short": "Braixen.bin~",
    "label": "Braixen",
    "meta": "WildCard78"
   },
   {
    "key": "Bunny.bin",
    "short": "Bunny.bin~",
    "label": "Bunny",
    "meta": "Linker"
   },
   {
    "key": "GrandmaUlrira.bin",
    "short": "GrandmaUlrira.bin~",
    "label": "GrandmaUlrira",
    "meta": "Zero Meaning"
   },
   {
    "key": "Kirby.bin",
    "short": "Kirby.bin~",
    "label": "Kirby",
    "meta": "Zero Meaning"
   },
   {
    "key": "Kris.bin",
    "short": "Kris.bin~",
    "label": "Kris",
    "meta": "Mystical"
   },
   {
    "key": "LuckwurstJoe.bin",
    "short": "LuckwurstJoe.bin~",
    "label": "LuckwurstJoe",
    "meta": "Nekoni, LuckwurstJoe"
   },
   {
    "key": "Luigi.bin",
    "short": "Luigi.bin~",
    "label": "Luigi",
    "meta": "Linker"
   },
   {
    "key": "MMLink.bin",
    "short": "MMLink.bin~",
    "label": "MMLink",
    "meta": "Spikey-Valentine, Thunder Wool, and Techokami"
   },
   {
    "key": "Marin.bin",
    "short": "Marin.bin~",
    "label": "Marin",
    "meta": "Zero Meaning"
   },
   {
    "key": "MarinAlpha.bin",
    "short": "MarinAlpha.bin~",
    "label": "MarinAlpha",
    "meta": "Zero Meaning"
   },
   {
    "key": "Mario.bin",
    "short": "Mario.bin~",
    "label": "Mario",
    "meta": "Linker"
   },
   {
    "key": "Martha.bin",
    "short": "Martha.bin~",
    "label": "Martha",
    "meta": "Zero Meaning"
   },
   {
    "key": "Matty.bin",
    "short": "Matty.bin~",
    "label": "Matty",
    "meta": "Madam Materia"
   },
   {
    "key": "Meme.bin",
    "short": "Meme.bin~",
    "label": "Meme",
    "meta": "Linker"
   },
   {
    "key": "Moblin.bin",
    "short": "Moblin.bin~",
    "label": "Moblin"
   },
   {
    "key": "NESLink.bin",
    "short": "NESLink.bin~",
    "label": "NESLink",
    "meta": "Zero Meaning"
   },
   {
    "key": "Ninten.bin",
    "short": "Ninten.bin~",
    "label": "Ninten",
    "meta": "Swordy"
   },
   {
    "key": "Noelle.bin",
    "short": "Noelle.bin~",
    "label": "Noelle"
   },
   {
    "key": "Ralsei.bin",
    "short": "Ralsei.bin~",
    "label": "Ralsei",
    "meta": "Mystical"
   },
   {
    "key": "Richard.bin",
    "short": "Richard.bin~",
    "label": "Richard",
    "meta": "Linker"
   },
   {
    "key": "Ricky.bin",
    "short": "Ricky.bin~",
    "label": "Ricky"
   },
   {
    "key": "Rooster.bin",
    "short": "Rooster.bin~",
    "label": "Rooster",
    "meta": "Zero Meaning"
   },
   {
    "key": "Rosa.bin",
    "short": "Rosa.bin~",
    "label": "Rosa",
    "meta": "Jill"
   },
   {
    "key": "Saria.bin",
    "short": "Saria.bin~",
    "label": "Saria",
    "meta": "MoonSuccubus"
   },
   {
    "key": "Sig.bin",
    "short": "Sig.bin~",
    "label": "Sig",
    "meta": "Madam Materia and Techokami"
   },
   {
    "key": "SpongeBob.bin",
    "short": "SpongeBob.bin~",
    "label": "SpongeBob",
    "meta": "PK Kim"
   },
   {
    "key": "Subrosian.bin",
    "short": "Subrosian.bin~",
    "label": "Subrosian",
    "meta": "Zero Meaning"
   },
   {
    "key": "Tarin.bin",
    "short": "Tarin.bin~",
    "label": "Tarin",
    "meta": "Linker"
   },
   {
    "key": "X.bin",
    "short": "X.bin~",
    "label": "X",
    "meta": "AhziDahaka"
   }
  ]
 },
 {
  "key": "follower",
  "category": "User options",
  "short_key": "x",
  "label": "Follower",
  "description": "Gives you a pet follower in the game.",
  "aesthetic": true,
  "default": "",
  "options": [
   {
    "key": "",
    "short": "",
    "label": "None"
   },
   {
    "key": "fox",
    "short": "f",
    "label": "Fox"
   },
   {
    "key": "navi",
    "short": "n",
    "label": "Navi"
   },
   {
    "key": "ghost",
    "short": "g",
    "label": "Ghost"
   },
   {
    "key": "yipyip",
    "short": "y",
    "label": "YipYip"
   }
  ]
 },
 {
  "key": "linkspalette",
  "category": "User options",
  "short_key": "C",
  "label": "Link's color",
  "description": "Allows you to force a certain color on Link.\n[Normal] Color of Link depends on the tunic.\n[Green/Yellow/Red/Blue] Forces Link into one of these colors.\n[?? C/D] Colors of Link are usually inverted and color depends on the area you are in.",
  "aesthetic": true,
  "default": "-1",
  "options": [
   {
    "key": "-1",
    "short": "n",
    "label": "Normal"
   },
   {
    "key": "0",
    "short": "0",
    "label": "Green"
   },
   {
    "key": "1",
    "short": "1",
    "label": "Yellow"
   },
   {
    "key": "2",
    "short": "2",
    "label": "Red"
   },
   {
    "key": "3",
    "short": "3",
    "label": "Blue"
   },
   {
    "key": "4",
    "short": "4",
    "label": "Inverted Red"
   },
   {
    "key": "5",
    "short": "5",
    "label": "Inverted Blue"
   },
   {
    "key": "6",
    "short": "6",
    "label": "?? C"
   },
   {
    "key": "7",
    "short": "7",
    "label": "?? D"
   }
  ]
 },
 {
  "key": "music",
  "category": "User options",
  "short_key": "M",
  "label": "Music",
  "description": "\n[Random] Randomizes overworld and dungeon music.\n[Disable] No music in the whole game.\n[Tone shifted] Tone shifts the musics, making it sound different\n[FinalFantasyAdventure] Imports various songs from Final Fantasy Adventure\n[Music pack] Plays the songs of a music pack, set up in the app (Cadence of Hyrule). Needs the LoZR RetroArch core.",
  "aesthetic": true,
  "default": "",
  "options": [
   {
    "key": "",
    "short": "",
    "label": "Default"
   },
   {
    "key": "random",
    "short": "r",
    "label": "Random"
   },
   {
    "key": "off",
    "short": "o",
    "label": "Disable"
   },
   {
    "key": "shifted",
    "short": "s",
    "label": "Tone shifted"
   },
   {
    "key": "ffa",
    "short": "f",
    "label": "FinalFantasyAdventure"
   },
   {
    "key": "msu",
    "short": "m",
    "label": "Music pack"
   }
  ],
  "needs_core": [
   "msu"
  ]
 }
]
