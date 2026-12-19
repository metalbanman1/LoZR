from assembler import ASM
from utils import formatText
from roomEditor import RoomEditor, Object, ObjectHorizontal


def fixShop(rom, allow_both=False, shopsanity=False):
    # Move shield visuals to the 2nd slot, and arrow to 3th slot
    rom.patch(0x04, 0x3732 + 22, "986A027FB2B098AC01BAB1", "9867027FB2B098A801BAB1")
    rom.patch(0x04, 0x3732 + 55, "986302B1B07F98A4010A09", "986B02B1B07F98AC010A09")

    if allow_both:
        # Move 2nd item to 2nd slot, move shield to 3th slot, removing the arrow buy option
        rom.patch(0x04, 0x3732 + 4 * 11, "9863", "9867")
        rom.patch(0x04, 0x3732 + 2 * 11, "9867", "986A")
        rom.patch(0x04, 0x3732 + 2 * 11 + 6, "98A8", "98AC")

    # Patch the code that decides which shop to show.
    rom.patch(0x04, 0x3839, 0x388E, ASM(f"""
ALLOW_BOTH_ITEMS := {1 if allow_both else 0}
        push bc
        jr skipSubRoutine

checkInventory:
        ld hl, $DB00 ; inventory
        ld c, INV_SIZE
loop:
        cp [hl]
        ret z
        inc hl
        dec c
        jr nz, loop
        and a
        ret

skipSubRoutine:
        ; Set the shop table to all nothing.
        ld   hl, $C505
        xor  a
        ldi  [hl], a
        ldi  [hl], a
        ldi  [hl], a
        ldi  [hl], a
        ld   de, $C505
        
        ; Check if we want to load a key item into the shop.
        ldh  a, [hRoomStatus]
        bit  4, a
        jr   nz, checkForSecondKeyItem
        ld   a, $01
        ld   [de], a
#IF ALLOW_BOTH_ITEMS == 0
        jr   checkForShield
#ENDIF
checkForSecondKeyItem:
#IF ALLOW_BOTH_ITEMS
        inc  de
        ldh  a, [hRoomStatus]
#ENDIF
        bit  5, a
        jr   nz, checkForShield
        ld   a, $05
        ld   [de], a

checkForShield:
        inc  de
        ; Check if we have the shield or the bow to see if we need to remove certain entries from the shop
        ld   a, [wShieldLevel]
        and  a
        jr   z, hasNoShieldLevel
        ld   a, $03
        ld   [de], a ; Add shield buy option
hasNoShieldLevel:

#IF ALLOW_BOTH_ITEMS == 0
        inc  de
        ld   a, $05
        call checkInventory
        jr   nz, hasNoBow
        ld   a, $06
        ld   [de], a ; Add arrow buy option
hasNoBow:
#ENDIF

        inc  de
        ld   a, $02
        call checkInventory
        jr   nz, hasNoBombs
        ld   a, $04
        ld   [de], a ; Add bomb buy option
hasNoBombs:

        pop  bc
        call IncrementEntityState
    """, 0x7839), fill_nop=True)

    # We do not have enough room at the shovel/bow buy entry to handle this
    # So jump to a bit where we have some more space to work, as there is some dead code in the shop.
    rom.patch(0x04, 0x3AA9, 0x3AAE, ASM("jp $7AC0"), fill_nop=True)
    rom.patch(0x04, 0x3AC0, 0x3AD8, ASM("""
        ; Call our chest item giving code.
        ld   a, $12 ; Get room item (in hActiveEntitySpriteVariant)
        rst  8
        ld   a, $02
        rst  8
        ; Update the room status to mark first item as bought (assumes indoor2)
        ld   h, $DA
        ldh  a, [hMapRoom]
        ld   l, a
        ld   a, [hl]
        or   $10
        ld   [hl], a
        ret
    """), fill_nop=True)
    rom.patch(0x04, 0x3A73, 0x3A7E, ASM("jp $7A91"), fill_nop=True)
    rom.patch(0x04, 0x3A91, 0x3AA9, ASM("""
        ; Call our chest item giving code.
        ld   d, $02
        ldh  a, [hMapRoom]
        ld   e, a
        call $29ED ; Get chest item (in A)
        ldh  [hActiveEntitySpriteVariant], a
        ld   a, $02
        rst  8
        ; Update the room status to mark second item as bought (assumes indoor2)
        ld   h, $DA
        ldh  a, [hMapRoom]
        ld   l, a
        ld   a, [hl]
        or   $20
        ld   [hl], a
        ret
    """), fill_nop=True)

    # Patch shop item graphics rendering to use some new code at the end of the bank.
    rom.patch(0x04, 0x3B91, 0x3BAC, ASM("""
        call $7BD3
        jr   $16 ; skip over the NOP's
    """), fill_nop=True)
    rom.patch(0x04, 0x3BD3, 0x3BE3, ASM("""
        ; Check if first key item
        and  a
        jp   nz, $7FD0 ; notShovel
        ld   a, $12 ; Get room item (in hActiveEntitySpriteVariant)
        rst  8
        ld   a, $01 ; RenderChestItem
        rst  8
        ret
    """), fill_nop=True)
    rom.patch(0x04, 0x3FD0, "00" * 40, ASM("""
    notShovel:
        cp   $04
        jr   nz, notBow
        ld   d, $02
        ldh  a, [hMapRoom]
        ld   e, a
        call $29ED ; Get chest item (in A)
        ldh  [hActiveEntitySpriteVariant], a
        ld   a, $01 ; RenderChestItem
        rst  8
        ret
notBow:
        cp   $05
        jr   nz, notArrows
        ; Load arrow graphics and render then as a dual sprite
        ld   de, $7B58
        call RenderActiveEntitySpritesPair
        ret
notArrows:
        ; Load the normal graphics
        ld   de, $7B5A
        jp   $3C77
    """), fill_nop=True)

    if shopsanity:
        rom.patch(0x04, 0x3952, ASM("call OpenDialogInTable0"), ASM("ld a, $15\nrst 8"))


def createShopRoom(rom, room_nr):
    re = RoomEditor(rom, room_nr)
    re.objects = [
                     ObjectHorizontal(1, 1, 0x00, 8),
                     ObjectHorizontal(1, 2, 0x00, 8),
                     ObjectHorizontal(1, 3, 0xCD, 8),
                     Object(6, 5, 0xCE),
                     Object(2, 0, 0xC7),
                     Object(7, 0, 0xC7),
                     Object(4, 7, 0xFD),
                 ] + re.getWarps()
    re.entities = [(7, 5, 0x4D)]
    re.animation_id = 0x04
    re.floor_object = 0x0D
    re.store(rom)
    # Fix the tileset
    rom.banks[0x20][0x2EB3 + room_nr - 0x100] = rom.banks[0x20][0x2EB3 + 0x2A1 - 0x100]

def changeShopPrices(rom, price1, price2):
    rom.patch(0x04, 0x37D3 + 1, "02", f"{price1//100:02d}")
    rom.patch(0x04, 0x37DC + 1, "00", f"{price1%100:02d}")
    rom.patch(0x04, 0x37E5 + 1, "00", f"{price1>>8:02x}")
    rom.patch(0x04, 0x37EE + 1, "C8", f"{price1&0xFF:02x}")
    rom.patch(0x04, 0x3732 + 0 * 11 + 3, "B2B0B0", f"B{price1//100:01x}B{(price1//10)%10:01x}B{price1%10:01x}")
    rom.texts[0x030] = rom.texts[0x030].replace(b"200", f"{price1:3d}".encode("ascii"))

    rom.patch(0x04, 0x37D3 + 5, "09", f"{price2//100:02d}")
    rom.patch(0x04, 0x37DC + 5, "80", f"{price2%100:02d}")
    rom.patch(0x04, 0x37E5 + 5, "03", f"{price2>>8:02x}")
    rom.patch(0x04, 0x37EE + 5, "D4", f"{price2&0xFF:02x}")
    rom.patch(0x04, 0x3732 + 4 * 11 + 3, "B9B8B0", f"B{price2//100:01x}B{(price2//10)%10:01x}B{price2%10:01x}")
    rom.texts[0x02C] = rom.texts[0x02C].replace(b"980", f"{price2:3d}".encode("ascii"))


def preventShopSaveAndQuitTheft(rom, punish=True):
    """Save & quit during a purchase (while the rupees count down) pays the rest before saving. punish: and the
    shopkeeper kills Link for trying (GGS)."""
    rom.patch(0x01, 0x1DFA, ASM("call $2802"), ASM("call $7E80"))
    rom.patch(0x01, 0x3E80, "00" * 0x180, ASM(
    """
        call $2802
        ld   hl, wSubstractRupeeBufferHigh
        ld   a, [hl+]
        or   [hl]
        ret  z ; No subtract rupee count
    """ + ("""
        ld   a, 1
        ld   [wHasStolenFromShop], a ; Have the shopkeeper kill you for your transgression
    """ if punish else "") + """

loop:
        ld   hl, wSubstractRupeeBufferHigh
        ld   a, [hl+]
        or   [hl]
        ret  z
        
        ld   a, [wRupeeCountLow]
        sub  1
        daa
        ld   [wRupeeCountLow], a
        ld   a, [wRupeeCountHigh]
        sbc  0
        daa
        ld   [wRupeeCountHigh], a
        
        ld   a, [wSubstractRupeeBufferLow]
        sub  1
        ld   [wSubstractRupeeBufferLow], a
        ld   a, [wSubstractRupeeBufferHigh]
        sbc  0
        ld   [wSubstractRupeeBufferHigh], a
        
        jr   loop
    """), fill_nop=True)

# Shop prices setting: the two key items of each shop get their own price, fixed per seed.
SHOP_ROOMS = [0x2A1, 0x2CB, 0x29B, 0x2B4, 0x29C, 0x29D, 0x2CC, 0x2E3, 0x299]  # the town shop, then the shopsanity shops
PRICE_RANGES = {"cheap": (10, 100), "mid": (100, 300), "expensive": (300, 999), "random": (0, 999)}
PRICE_MARKER = b"SHOPPRICES"


def pickPrices(rnd, mode):
    low, high = PRICE_RANGES[mode]
    return {room: [rnd.randint(low, high), rnd.randint(low, high)] for room in SHOP_ROOMS}


# Crazy Tracy's medicine (with the shop prices setting): one price per seed, a tenth of the shops' range (so that a
# spare medicine, worth half of it, stays small). MedicinePriceCharacters (BCD) and MedicinePriceDecimal: her two
# prices (28, 42), then the discount every 8th purchase (7).
MEDICINE_PRICES = (0x06, 0x1F81, 0x1F89)
VANILLA_MEDICINE_PRICE = 28


def pickMedicinePrice(rnd, mode):
    low, high = PRICE_RANGES[mode]
    return max(1, rnd.randint(low, high) // 10)


def setMedicinePrice(rom, price):
    bank, bcd_at, dec_at = MEDICINE_PRICES
    assert 1 <= price <= 99
    assert rom.banks[bank][bcd_at:bcd_at + 4] == b"\x28\x42\x07\x07", rom.banks[bank][bcd_at:bcd_at + 4].hex()
    assert rom.banks[bank][dec_at:dec_at + 4] == bytes([28, 42, 7, 7])
    discount = max(1, price // 4)
    rom.banks[bank][bcd_at:bcd_at + 4] = bytes([_bcd(price)[1]] * 2 + [_bcd(discount)[1]] * 2)
    rom.banks[bank][dec_at:dec_at + 4] = bytes([price, price, discount, discount])
    if len(rom.texts[0x18]) > 1:  # (not with no text)
        rom.texts[0x18] = formatText("Will you give me %d {RUPEES} for my secret?" % price, ask="Give Don't")
        rom.texts[0x19] = formatText("How about it? %d {RUPEES} for my little secret..." % price, ask="Give Don't")
        rom.texts[0x1E] = formatText("...You're so cute! I'll give you a %d {RUPEE} discount!" % discount)


def readMedicinePrice(rom):
    bank, bcd_at, dec_at = MEDICINE_PRICES
    price = rom.banks[bank][dec_at]
    return None if rom.banks[bank][dec_at:dec_at + 2] == bytes([28, 42]) else price


def _bcd(value):
    return [value // 100, ((value // 10) % 10) << 4 | (value % 10)]


def _priceTable(rom):
    start = bytes(rom.banks[0x3E]).find(PRICE_MARKER)
    return None if start < 0 else start + len(PRICE_MARKER)


def setShopPrices(rom, prices):
    """Per room prices for the two key items of the shops (patches/bank3e.asm/shopprices.asm). Run after the other
    shop patches: it copies the shop's own prices and price tiles for the other items."""
    table = _priceTable(rom)
    assert table is not None, "bank $3E has no shop price table"
    data = []
    for room, (price1, price2) in sorted(prices.items()):
        data += [room & 0xFF] + _bcd(price1) + [price1 >> 8, price1 & 0xFF] + _bcd(price2) + [price2 >> 8, price2 & 0xFF]
    assert len(data) <= 9 * 9
    rom.banks[0x3E][table:table + 9 * 9 + 1] = bytes(data + [0] * (9 * 9 + 1 - len(data)))
    rom.banks[0x3E][table + 82:table + 82 + 37] = rom.banks[0x04][0x37D3:0x37D3 + 37]  # VanillaShopPrices
    rom.banks[0x3E][table + 119:table + 119 + 66] = rom.banks[0x04][0x3732:0x3732 + 66]  # ShopDrawTable

    # Draw an item with its price under it (func_004_798B: a = item, de = draw command buffer)
    rom.patch(0x04, 0x398B, 0x39AB, ASM("""
        ldh  [$FFD7], a
        ld   a, e
        ldh  [$FFD8], a
        ld   a, d
        ldh  [$FFD9], a
        ld   a, $1C ; ShopDrawItem
        rst  8
        ret
    """), fill_nop=True)
    # Enough rupees? (e = item; the price as BCD in de)
    rom.patch(0x04, 0x3A0C, 0x3A18, ASM("""
        ld   a, e
        ldh  [$FFD7], a
        ld   a, $1A ; ShopPriceBCD
        rst  8
    """), fill_nop=True)
    # Pay (a = item)
    rom.patch(0x04, 0x3A35, 0x3A51, ASM("""
        ldh  [$FFD7], a
        ld   a, $1B ; ShopPriceSubtract
        rst  8
    """), fill_nop=True)


def readPrices(rom):
    table = _priceTable(rom)
    if table is None or rom.banks[0x04][0x398B] != 0xE0:  # the shop prices patch writes "ldh [$FFD7], a" there
        return None
    prices = {}
    data = rom.banks[0x3E]
    for n in range(9):
        entry = data[table + n * 9:table + n * 9 + 9]
        if entry[0] == 0:
            break
        prices[0x200 | entry[0]] = [entry[3] << 8 | entry[4], entry[7] << 8 | entry[8]]
    return prices or None


SHOP_NAMES = {0x2A1: "Town Tool Shop", 0x2CB: "Mabe phone shop", 0x29B: "Swamp phone shop", 0x2B4: "Prairie left phone shop",
              0x29C: "Prairie right phone shop", 0x29D: "Prairie low phone shop", 0x2CC: "Castle phone shop",
              0x2E3: "Animal Village phone shop", 0x299: "D8 phone shop"}


def spoilerLines(rom, shopsanity):
    prices = readPrices(rom)
    if not prices:
        return []
    rooms = SHOP_ROOMS if shopsanity else SHOP_ROOMS[:1]
    lines = ["Shop prices: %s: %d, %d" % (SHOP_NAMES[room], *prices[room]) for room in rooms if room in prices]
    medicine = readMedicinePrice(rom)
    if medicine:
        lines.append("Shop prices: Crazy Tracy's medicine: %d" % medicine)
    return lines
