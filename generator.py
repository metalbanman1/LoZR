import binascii
import progress
import importlib.util
import importlib.machinery
import os

from romTables import ROMWithTables
import assembler
import utils
import mapgen
import patches.overworld
import patches.checksleft
import patches.chestcolors
import patches.spotcolors
import patches.tilecolors
import patches.enemydrops
import patches.pickups
import patches.traps
import patches.trees
import patches.stalfos
import patches.sprites
import patches.monkey
import patches.mystery
import patches.bootsbreak
import patches.pausescreen
import patches.bosssouls
import patches.swords
import patches.dungeon
import patches.entrances
import patches.warplog
import patches.hearts
import patches.enemies
import patches.titleScreen
import patches.aesthetics
import patches.music
import patches.core
import patches.phone
import patches.mapnotes
import patches.eggpath
import patches.signmaze
import patches.freecamera
import patches.lostchecks
import patches.lostwoods
import patches.seashellsensor
import patches.enemizer
import patches.enemystats
import patches.tunicswap
import patches.instanttext
import patches.mapbar
import patches.photographer
import patches.owl
import patches.bank3e
import patches.bank3f
import patches.wallets
import patches.rupees
import patches.inventory
import patches.controls
import patches.witch
import patches.tarin
import patches.fishingMinigame
import patches.softlock
import patches.maptweaks
import patches.chest
import patches.bomb
import patches.rooster
import patches.shop
import patches.evilshop
import patches.trendy
import patches.goal
import patches.hardMode
import patches.weapons
import patches.health
import patches.heartPiece
import patches.droppedKey
import patches.goldenLeaf
import patches.songs
import patches.bowwow
import patches.follower
import patches.desert
import patches.reduceRNG
import patches.madBatter
import patches.tunicFairy
import patches.seashell
import patches.instrument
import patches.endscreen
import patches.save
import patches.bingo
import patches.maze
import patches.tradeSequence
import patches.alttp
import patches.colorBook
import hints
import locations.keyLocation
import locations.items
import locations.pot
import patches.pots


# Function to generate a final rom, this patches the rom with all required patches
def generateRom(args, settings, seed, logic, *, rnd=None):
    progress.report(60, "Loading the ROM")
    print("Loading: %s" % (args.input_filename))
    rom = ROMWithTables(open(args.input_filename, 'rb'))

    pymods = []
    if args.pymod:
        for pymod in args.pymod:
            spec = importlib.util.spec_from_loader(pymod, importlib.machinery.SourceFileLoader(pymod, pymod))
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            pymods.append(module)
    for pymod in pymods:
        pymod.prePatch(rom)

    if settings.gfxmod:
        patches.aesthetics.gfxMod(rom, os.path.join(os.path.dirname(__file__), "gfx", settings.gfxmod))

    assembler.resetConsts()
    assembler.const("INV_SIZE", 16)
    patches.controls.setConstants(settings)
    patches.wallets.setConstants(settings)
    patches.rupees.setConstants()
    patches.traps.setConstants(settings)
    patches.pickups.setConstants()
    patches.mystery.setConstants(settings)
    patches.hearts.setConstants(settings)

    assembler.const("HARD_MODE", 1 if settings.hardmode != "none" else 0)
    assembler.const("SWORD_MAX_LEVEL", 4 if settings.swords4 else 2)
    mix = settings.goal == "mix"
    assembler.const("POT_CHECKS", 1 if logic.world_setup.pots or logic.world_setup.enemies else 0)  # patches/pots.py
    assembler.const("ENEMY_CHECKS", 1 if logic.world_setup.enemies else 0)  # patches/enemydrops.py
    enemy_draw = settings.enemycolor != "off" or settings.enemymarker != "none"
    assembler.const("ENEMY_DRAW", 1 if logic.world_setup.enemies and enemy_draw else 0)  # (the glow, the marker)
    assembler.const("ENEMY_BANK", patches.enemydrops.ENEMY_BANK)
    bingo_kills = settings.goal in ("bingo", "bingo-double", "bingo-triple", "bingo-full") or (mix and settings.mix_bingo)
    assembler.const("ENEMY_NEXT_BANK", 0x0D if bingo_kills else 0x03)  # the drop handler: bingo's (patches/bingo.py) or the game's
    assembler.const("ENEMY_NEXT_HI", 0x70 if bingo_kills else 0x55)
    assembler.const("ENEMY_NEXT_LO", 0x00 if bingo_kills else 0xCF)
    assembler.const("POT_BANK", locations.pot.POT_BANK)
    assembler.const("LOST_BANK", patches.lostchecks.LOST_BANK)
    assembler.const("MEDICINE_REFUND", (logic.world_setup.medicine_price or 28) // 2)  # a spare medicine (chest.asm)
    trees = any(pot[5] == "tree" for pot in logic.world_setup.pots or ())
    assembler.const("TREE_CHECKS", 1 if trees else 0)  # patches/trees.py
    assembler.const("TREE_REDRAW", 1 if trees and settings.treecolor != "off" else 0)
    assembler.const("TREE_BANK", patches.trees.TREE_BANK)
    assembler.const("STALFOS_BANK", patches.stalfos.STALFOS_BANK)
    assembler.const("ENTITY_SPRITES_BANK", patches.sprites.SPRITES_BANK)
    assembler.const("MONKEY_BANK", patches.monkey.MONKEY_BANK)
    spot_colored = any(c != "off" for c in (settings.potcolor, settings.bushcolor, settings.rockcolor, settings.treecolor))
    assembler.const("SPOT_COLORS", 1 if logic.world_setup.pots and spot_colored else 0)  # patches/spotcolors.py
    tile_colors = bool(settings.chestcolors or logic.world_setup.pots and spot_colored)
    patches.tilecolors.setConstants(tile_colors)
    assembler.const("GOAL_MIX", 1 if mix else 0)  # patches/bank3e.asm/goalmix.asm
    assembler.const("GOAL_MIX_INSTRUMENTS", int(settings.mix_instruments or 0) if mix else 0)
    assembler.const("GOAL_MIX_SEASHELLS", int(settings.mix_seashells or "0", 16) if mix else 0)  # (BCD)
    assembler.const("GOAL_MIX_TRIFORCE", int(str(locations.items.TRIFORCE_PIECES_NEEDED), 16) if mix and settings.mix_triforce else 0)
    assembler.const("GOAL_MIX_BINGO", 1 if mix and settings.mix_bingo else 0)
    assembler.const("GOAL_MIX_ANY", 1 if settings.mix_need == "any" else 0)
    assembler.const("GOAL_MIX_WIN", 1 if settings.mix_end == "win" else 0)
    assembler.const("DUNGEON_CHAIN", 1 if settings.overworld == 'dungeonchain' else 0)
    assembler.const("ITEM_DIALOGS", 1 if settings.textmode != 'notextbox' else 0)
    assembler.const("KEYSANITY_KEYS", 1 if settings.dungeon_keys == 'keysanity' else 0)
    assembler.const("KEYSANITY_NIGHTMARE_KEYS", 1 if settings.nightmare_keys == 'keysanity' else 0)
    assembler.const("KEYSANITY_BEAKS", 1 if settings.dungeon_beaks == 'keysanity' else 0)
    assembler.const("KEYSANITY_MAPS", 1 if settings.dungeon_maps == 'keysanity' else 0)

    patches.core.cleanup(rom)
    patches.core.fixD7exit(rom)
    patches.core.fixHealthFullCheck(rom)
    # patches.save.singleSaveSlot(rom)
    patches.phone.patchPhone(rom)
    patches.photographer.fixPhotographer(rom)
    patches.core.bugfixWrittingWrongRoomStatus(rom)
    progress.report(62, "Patching the game")
    patches.core.bugfixBossroomTopPush(rom)
    patches.core.bugfixPowderBagSprite(rom)
    patches.core.bugfixTreasureJingleInterruptedByKirby(rom)
    patches.core.fixEggDeathClearingItems(rom)
    if settings.textmode != 'notextbox':  # (which removes the names: aesthetics.removeDungeonTexts)
        patches.core.dungeonNameOnce(rom)
    patches.core.disablePhotoPrint(rom)
    patches.core.easyColorDungeonAccess(rom)
    patches.owl.removeOwlEvents(rom)
    patches.enemies.fixArmosKnightAsMiniboss(rom)
    patches.enemies.enemyQoL(rom)
    patches.stalfos.stalfosLanding(rom)
    patches.monkey.onlyOnce(rom)
    patches.bank3e.addBank3E(rom, seed, settings)
    patches.pickups.addPickups(rom)
    patches.bank3f.addBank3F(rom)
    patches.rupees.addRupeeColors(rom)
    patches.rupees.instantCount(rom)
    if settings.wallets:
        patches.wallets.addWallets(rom)
    patches.core.removeGhost(rom)
    patches.core.fixMarinFollower(rom)
    patches.core.fixWrongWarp(rom)
    if settings.overworld in ("normal", "nodungeons"):  # the overworlds with the library and the lens
        patches.core.secretBookNeedsMagnifier(rom)  # the egg route needs the lens (the logic knows)
    patches.core.injectMainLoop(rom)
    if settings.dungeon_keys == 'keysanity' or settings.nightmare_keys == 'keysanity':
        patches.inventory.advancedInventorySubscreen(rom)
    patches.inventory.moreSlots(rom)
    if settings.witch:
        patches.witch.updateWitch(rom)
    patches.softlock.fixAll(rom)
    if not settings.rooster:
        patches.maptweaks.tweakMap(rom)
        patches.maptweaks.tweakBirdKeyRoom(rom)
    patches.chest.fixChests(rom)        
    patches.shop.fixShop(rom, allow_both=settings.shopsanity != '', shopsanity=settings.shopsanity != '')
    if settings.evilshop != '':
        patches.evilshop.addEvilShop(rom)
    patches.rooster.patchRooster(rom)
    patches.trendy.fixTrendy(rom)
    patches.droppedKey.fixDroppedKey(rom)
    patches.madBatter.upgradeMadBatter(rom)
    patches.tunicFairy.upgradeTunicFairy(rom)
    patches.tarin.updateTarin(rom)
    patches.fishingMinigame.updateFinishingMinigame(rom)
    patches.health.upgradeHealthContainers(rom)
    if settings.dungeon_beaks == "removed":
        patches.owl.removeDungeonOwlBeakRequirement(rom)
    if settings.owlstatues in ("dungeon", "both"):
        progress.report(70, "Patching the game")
        patches.owl.upgradeDungeonOwlStatues(rom)
    if settings.owlstatues in ("overworld", "both"):
        patches.owl.upgradeOverworldOwlStatues(rom)
    patches.goldenLeaf.fixGoldenLeaf(rom)
    patches.pausescreen.addPauseScreen(rom)  # (after fixGoldenLeaf: its count code; after gfxMod: the instruments)
    patches.heartPiece.fixHeartPiece(rom)
    patches.seashell.fixSeashell(rom)
    patches.instrument.fixInstruments(rom)
    patches.seashell.upgradeMansion(rom)
    patches.songs.upgradeMarin(rom)
    patches.songs.upgradeManbo(rom)
    patches.songs.upgradeMamu(rom)
    if settings.tradequest:
        patches.tradeSequence.patchTradeSequence(rom, settings)
    else:
        patches.tradeSequence.unrequiredTradeSequence(rom)
    patches.bowwow.fixBowwow(rom, keep_moblins=bool(logic.world_setup.enemies))
    patches.follower.patchFollowerCreation(rom, bowwow_everywhere=settings.bowwow != 'normal', extra_spawn=settings.follower,
                                            keep_held=settings.freecamera)
    if settings.bowwow != 'normal':
        patches.bowwow.bowwowMapPatches(rom)
    patches.desert.desertAccess(rom)
    if settings.overworld == 'dungeondive':
        patches.overworld.patchOverworldTilesets(rom)
        patches.overworld.createDungeonOnlyOverworld(rom)
    elif settings.overworld == 'dungeonchain':
        patches.shop.changeShopPrices(rom, 200, 500)
        patches.dungeon.patchDungeonChain(rom, logic.world_setup)
    elif settings.overworld == 'nodungeons':
        patches.dungeon.patchNoDungeons(rom)
    elif settings.overworld == 'alttp':
        patches.overworld.patchOverworldTilesets(rom)
        patches.alttp.patch(rom)
    elif settings.overworld == 'random':
        patches.overworld.patchOverworldTilesets(rom)
        mapgen.store_map(rom, logic.world.map)
    if settings.dungeon_keys == 'removed':
        patches.dungeon.removeKeyDoors(rom)
    if settings.nightmare_keys == 'removed':
        patches.dungeon.removeNightmareKeyDoors(rom)
    # patches.reduceRNG.slowdownThreeOfAKind(rom)
    patches.reduceRNG.fixHorseHeads(rom)
    progress.report(78, "Placing items in the ROM")
    patches.bomb.onlyDropBombsWhenHaveBombs(rom)
    patches.colorBook.fixColorBook(rom)
    patches.aesthetics.noSwordMusic(rom)
    patches.aesthetics.reduceMessageLengths(rom, rnd)
    if settings.signmaze and settings.overworld in ("normal", "nodungeons"):  # the overworlds with the maze
        patches.signmaze.randomizeSignMaze(rom, rnd)
    if settings.eggpath:
        patches.eggpath.randomizeEggPath(rom, rnd)
    if settings.hints:
        hints.addStyledHints(rom, rnd, logic, settings.hints)
    else:
        hints.addHints(rom, rnd, logic.iteminfo_list)
    # after the hints and the egg path: the route can go on an owl or into the egg book
    if settings.lostwoods and settings.overworld in ("normal", "nodungeons"):
        patches.lostwoods.addLostWoods(rom, rnd, settings, logic.world_setup.lostwoods_hint)
    patches.aesthetics.allowColorDungeonSpritesEverywhere(rom)
    if settings.overworld == "alttp" or settings.overworld == "random":
        # Only apply this to ALTTP/random right now, as it might cause issues otherwise.
        patches.aesthetics.allowOverworldBackgroundTileTransitions(rom)
    if settings.music == 'random':
        patches.music.randomizeMusic(rom, rnd)
    elif settings.music == 'off':
        patches.music.noMusic(rom)
    elif settings.music == 'shifted':
        patches.music.shiftedMusic(rom)
    elif settings.music == 'ffa':
        patches.music.importMusic(rom, rnd, 'ffa')
    if settings.noflash:
        patches.aesthetics.removeFlashingLights(rom)
    patches.core.scrollInVBlank(rom)
    patches.core.fasterManboWarp(rom)
    patches.core.quietSolvedRooms(rom)
    patches.core.sideViewRunning(rom)
    patches.core.safePaletteCopy(rom)
    patches.core.paletteSnapshots(rom)
    if settings.hardmode == "oracle":
        patches.hardMode.oracleMode(rom)
    elif settings.hardmode == "hero":
        patches.hardMode.heroMode(rom)
    elif settings.hardmode == "ohko":
        patches.hardMode.oneHitKO(rom)
    if patches.weapons.superWeaponItems(settings):
        patches.weapons.patchSuperWeapons(rom, patches.weapons.superWeaponItems(settings))
    if settings.swords4:
        patches.swords.patchSwords(rom)
    if settings.silverarrows:
        patches.swords.patchSilverArrows(rom, settings.silvernightmare)
    if (settings.checksonmap or settings.warpmenu) and settings.overworld in ("normal", "nodungeons"):
        patches.mapbar.addMapBar(rom, logic, show_checks=settings.checksonmap, warps=settings.warpmenu or None,
                                  notes=bool(settings.mapnotes))
    if settings.checksleft:
        patches.checksleft.addChecksLeft(rom, logic.iteminfo_list, bool(settings.freecamera), bool(settings.skipfishing))
    if settings.textmode == 'instant':
        patches.aesthetics.fastText(rom)
        patches.instanttext.instantText(rom)
    if settings.textmode == 'fast':
        patches.aesthetics.fastText(rom)
    if settings.textmode == 'none':
        patches.aesthetics.fastText(rom)
        patches.aesthetics.noText(rom)
    if settings.textmode == 'notextbox':
        patches.chest.shortenDungeonItemTexts(rom)
        patches.aesthetics.fastText(rom)
        progress.report(85, "Patching the game")
        patches.aesthetics.removeDungeonTexts(rom)
    if not settings.nagmessages:
        patches.aesthetics.removeNagMessages(rom)
    if settings.lowhpbeep == 'slow':
        patches.aesthetics.slowLowHPBeep(rom)
    if settings.lowhpbeep == 'none' or settings.hardmode == 'ohko':
        patches.aesthetics.removeLowHPBeep(rom)
    if 0 <= int(settings.linkspalette):
        patches.aesthetics.forceLinksPalette(rom, int(settings.linkspalette))
    if args.romdebugmode:
        # The default rom has this build in, just need to set a flag and we get this save.
        rom.patch(0, 0x0003, "00", "01")

    # Patch the sword check on the shopkeeper turning around.
    if settings.steal == 'never' or settings.overworld == "dungeonchain":
        rom.patch(4, 0x36F9, "FA4EDB", "3E0000")
    elif settings.steal == 'always':
        rom.patch(4, 0x36F9, "FA4EDB", "3E0100")
    elif settings.steal == 'ggs':
        rom.patch(4, 0x36F9, "FA4EDB", "3E0000")
        patches.shop.preventShopSaveAndQuitTheft(rom)
    elif settings.steal == 'nosteal':
        # The shopkeeper always watches, Link stops at the door with his own thought, and save & quit during a
        # purchase still pays for it
        rom.patch(4, 0x36F9, "FA4EDB", "3E0000")
        patches.shop.preventShopSaveAndQuitTheft(rom, punish=False)
        rom.texts[0x2F] = utils.formatText("You can't bring yourself to do it...")

    if settings.shopsanity != '':
        patches.shop.changeShopPrices(rom, 100, 200)
        patches.shop.createShopRoom(rom, 0x2CB)
        patches.shop.createShopRoom(rom, 0x29B)
        patches.shop.createShopRoom(rom, 0x2B4)
        patches.shop.createShopRoom(rom, 0x29C)
        patches.shop.createShopRoom(rom, 0x29D)
        patches.shop.createShopRoom(rom, 0x2CC)
        patches.shop.createShopRoom(rom, 0x2E3)
        patches.shop.createShopRoom(rom, 0x299)
        rom.texts[0x030] = utils.formatText("Only %d {RUPEES}!" % (100,), ask="Buy  No Way")
        rom.texts[0x02C] = utils.formatText("Only %d {RUPEES}!" % (200,), ask="Buy  No Way")
        # Add a telephone in the primary shop
        progress.report(90, "Patching the game")
        import roomEditor
        re = roomEditor.RoomEditor(rom, 0x2A1)
        re.entities.append((1, 6, 0x80))
        re.objects.append(roomEditor.Object(1, 6, 0xA6))
        re.store(rom)
    if settings.shopsanity != '' or logic.world_setup.shop_prices:
        # After the other shop patches: the shopsanity messages read the prices from here too
        patches.shop.setShopPrices(rom, logic.world_setup.shop_prices or {})
    if logic.world_setup.medicine_price:  # (after the texts: Crazy Tracy says her price)
        patches.shop.setMedicinePrice(rom, logic.world_setup.medicine_price)

    if settings.hpmode == 'inverted':
        patches.health.setStartHealth(rom, 9)
    elif settings.hpmode == '1':
        patches.health.setStartHealth(rom, 1)
    elif settings.hpmode == '5hit':
        if settings.hardmode == 'ohko':
            patches.health.setStartHealth(rom, 1)
        else:
            patches.health.setStartHealth(rom, 5)
        patches.health.limitHitChallange(rom)

    patches.inventory.songSelectAfterOcarinaSelect(rom)
    patches.tunicswap.addTunicSwap(rom)
    patches.controls.fixShieldDisplay(rom)
    if settings.fastwalk:
        patches.controls.fasterWalking(rom)
    if patches.controls.used(settings):
        patches.controls.addControls(rom, settings)
    if settings.mapnotes:
        # with the bar on the map, notes show in the bar instead of a text box
        patches.mapnotes.addMapNotes(rom, in_bar=bool(settings.checksonmap) and settings.overworld in ("normal", "nodungeons"))
    if settings.quickswap == 'a':
        patches.core.quickswap(rom, 1)
    elif settings.quickswap == 'b':
        patches.core.quickswap(rom, 0)

    world_setup = logic.world_setup
    item_list = logic.iteminfo_list

    if world_setup.goal == "raft":
        patches.goal.setRaftGoal(rom)
    elif world_setup.goal in ("bingo", "bingo-double", "bingo-triple", "bingo-full"):
        patches.bingo.setBingoGoal(rom, world_setup.bingo_goals, world_setup.goal, game_map=settings.overworld in ("normal", "nodungeons"))
    elif world_setup.goal == "maze":
        patches.maze.patchMaze(rom, world_setup.sign_maze[0], world_setup.sign_maze[1])
    elif world_setup.goal == "seashells":
        patches.goal.setSeashellGoal(rom, 20)
    elif world_setup.goal == "mix":
        patches.goal.setMixGoal(rom, settings, world_setup.bingo_goals)
    elif world_setup.goal == "triforce":
        patches.goal.setTriforceGoal(rom, locations.items.TRIFORCE_PIECES_NEEDED)
    elif world_setup.goal.startswith("="):
        patches.goal.setSpecificInstruments(rom, [int(c) for c in world_setup.goal[1:]])
    elif world_setup.goal == "open":
        patches.goal.setRequiredInstrumentCount(rom, -1)
    else:
        patches.goal.setRequiredInstrumentCount(rom, world_setup.goal_count)

    spots = list(world_setup.pots or [])
    if trees and settings.treecolor != "off":
        spots += patches.trees.seashellTrees(logic.iteminfo_list)
    if world_setup.pots or world_setup.enemies:
        patches.pots.addPots(rom, spots)  # pot sanity (and the enemies' items: patches/enemydrops.py)

    # Patch the generated logic into the rom
    patches.chest.setMultiChest(rom, world_setup.multichest)
    if settings.overworld not in {"dungeondive", "dungeonchain", "random", "alttp"}:
        patches.entrances.changeEntrances(rom, world_setup.entrance_mapping)
        if settings.entranceshuffle != "none" or settings.dungeonshuffle:
            patches.warplog.addWarpLog(rom)  # the tracker follows the doors taken
    for spot in item_list:
        if spot.item and spot.item.startswith("*"):
            spot.item = spot.item[1:]
        spot.patch(rom, spot.item)
    patches.enemies.changeBosses(rom, world_setup.boss_mapping)
    patches.enemies.changeMiniBosses(rom, world_setup.miniboss_mapping)
    if settings.bosssouls:
        patches.bosssouls.addBossSouls(rom)
    if settings.enemies != "default":
        patches.enemizer.randomizeEnemies(rom, rnd, settings, world_setup.enemy_swaps, logic)
    if settings.enemyhealth != "normal" or settings.enemydamage != "normal":
        patches.enemystats.changeEnemyStats(rom, rnd, settings)

    if settings.seashellsensor:
        patches.seashellsensor.addSeashellSensor(rom, item_list)

    if not args.romdebugmode:
        patches.core.addFrameCounter(rom, len([spot for spot in item_list if type(spot) != locations.keyLocation.KeyLocation]) + (4 if settings.skipfishing else 0))

    patches.core.warpHome(rom, settings.overworld == "dungeonchain" or settings.entranceshuffle in ("chaos", "insane", "madness"))  # Needs to be done after setting the start location.
    patches.titleScreen.setRomInfo(rom, binascii.hexlify(seed).decode("ascii").upper(), settings)
    patches.endscreen.updateEndScreen(rom)
    patches.aesthetics.updateSpriteData(rom)
    chest_entries = []
    if settings.chestcolors:
        chest_entries = patches.chestcolors.chestColors(rom, item_list)
    spot_colors = {kind: color for kind, color in (("pot", settings.potcolor), ("bush", settings.bushcolor), ("rock", settings.rockcolor), ("tree", settings.treecolor)) if color != "off"}
    spot_plan = {}
    if logic.world_setup.pots and spot_colors:  # (after the chest colors: their palettes are taken)
        spot_plan = patches.spotcolors.spotColors(rom, spots, spot_colors, chest_entries)
    if tile_colors:
        patches.tilecolors.addTileColors(rom, spots, spot_colors, chest_entries)
    patches.trees.addTrees(rom, spots, bool(settings.freecamera))
    if settings.traps:
        patches.traps.addTraps(rom, settings)
        patches.traps.addTrapLooks(rom, item_list, seed, settings)
    if settings.mysteryitems:
        patches.mystery.addMysteryItems(rom)
    if settings.skipfishing:
        patches.fishingMinigame.skipFishing(rom, seed, settings.textmode != 'notextbox')
    if settings.bootsbreak:
        patches.bootsbreak.addBootsBreak(rom)
    if settings.layeredhearts:
        patches.hearts.addLayeredHearts(rom)
    if logic.world_setup.enemies:  # (after the enemizer: it finds each enemy by its tile)
        marker = "question" if settings.mysteryitems and settings.enemymarker == "item" else settings.enemymarker
        patches.enemydrops.addEnemyDrops(rom, logic.world_setup.enemies, settings.enemycolor, marker, bool(settings.traps))
    if logic.world_setup.pots or logic.world_setup.enemies:
        patches.lostchecks.addLostChecks(rom, bool(logic.world_setup.enemies), settings.freecamera)
    if args.doubletrouble:
        patches.enemies.doubleTrouble(rom)
    if settings.music == 'msu':  # after the enemies are placed: the caves without enemies
        patches.music.writeMusicPackTable(rom)
    if settings.freecamera:  # last: it copies the final overworld rooms
        patches.freecamera.addFreeCamera(rom, check_colors=(spot_plan, spots, chest_entries))
    patches.sprites.moreSprites(rom, settings.freecamera)
    progress.report(95, "Finishing the ROM")
    for pymod in pymods:
        pymod.postPatch(rom)
    return rom
