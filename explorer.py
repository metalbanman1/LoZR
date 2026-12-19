from locations.items import KEYRING_SIZE, WALLET, WALLET_CAPS, RUPOORS
from logic.requirements import AND, OR, COUNT, FOUND, BUY, rupeeCost, walletCap
from checkMetadata import checkMetadataTable


class Explorer:
    def __init__(self):
        self.__inventory = {}
        self.__visited = set()
        self.__todo = []
        self.__pending_wallets = 0  # wallets found but not counted yet (visit)

    def getAccessableLocations(self):
        return self.__visited

    def getRequiredItemsForNextLocations(self):
        items = set()
        for loc, req in self.__todo:
            if isinstance(req, str):
                items.add(req)
            else:
                req.getItems(self.__inventory, items)
        return items

    def getInventory(self):
        return self.__visited

    def visit(self, location):
        self._visit(location)
        while True:
            while self._process():
                pass
            if not self.__pending_wallets:
                break
            # A wallet found while exploring counts only once nothing else can be reached without it: the rupees a
            # player could pick up before finding it were counted with the smaller wallet (lost without one)
            self.__pending_wallets -= 1
            self.__inventory[WALLET] = self.__inventory.get(WALLET, 0) + 1
            level = self.__inventory[WALLET] + BUY.start_wallet
            if BUY.wallet_fill and level < len(WALLET_CAPS) - 1:
                # (casual: the small and large wallets come full, the tycoon wallet only holds more)
                held = self.__inventory.get("RUPEES", 0) - self.__inventory.get("RUPEES_SPENT", 0)
                self.__inventory["RUPEES"] = self.__inventory.get("RUPEES", 0) + max(0, WALLET_CAPS[level] - held)

    def _visit(self, location):
        assert location not in self.__visited
        self.__visited.add(location)
        for ii in location.items:
            self.addItem(ii.item, pickup=True)

        for target, requirements in location.connections:
            if target not in self.__visited:
                # Purchases wait in the todo list, where they spend their rupees (_process)
                if not rupeeCost(requirements) and self.testRequirements(requirements):
                    self._visit(target)
                else:
                    self.__todo.append((target, requirements))

    def _process(self):
        self.__todo = list(filter(lambda n: n[0] not in self.__visited, self.__todo))
        for target, req in self.__todo:
            if target not in self.__visited and self.testRequirements(req):
                cost = rupeeCost(req)
                if cost:
                    self.__inventory["RUPEES_SPENT"] = self.__inventory.get("RUPEES_SPENT", 0) + cost
                self._visit(target)
                return True
        return False

    def addItem(self, item, count=1, pickup=False):
        if item is None:
            return
        if item.startswith("RUPEES_") or item == "MAX_RUPEES":
            if BUY.wallets and pickup:
                # Rupees found while exploring that the wallet can't hold are lost (all of them without a wallet):
                # count them as if the wallet was empty (max rupees fill it). The wallets found count only once
                # nothing else can be reached without them (visit)
                cap = walletCap(self.__inventory)
                value = (cap if item == "MAX_RUPEES" else min(int(item[7:]), cap)) * count
            else:
                value = 0 if item == "MAX_RUPEES" else int(item[7:]) * count
            self.__inventory["RUPEES"] = self.__inventory.get("RUPEES", 0) + value
        elif item == WALLET and BUY.wallets and pickup:
            self.__pending_wallets += count
        elif item in RUPOORS and pickup:
            # a rupoor: its amount, whenever it is found (count it as spent; Casual may farm some of it back, BUY)
            loss = RUPOORS[item] * count
            self.__inventory["RUPEES_SPENT"] = self.__inventory.get("RUPEES_SPENT", 0) + loss
            self.__inventory["RUPOOR_LOSS"] = self.__inventory.get("RUPOOR_LOSS", 0) + loss
            self.__inventory[item] = self.__inventory.get(item, 0) + count
        elif item.startswith("KEYRING"):
            # A key ring is all the small keys of its dungeon
            key = "KEY" + item[7:]
            self.__inventory[key] = self.__inventory.get(key, 0) + KEYRING_SIZE[int(item[7:])] * count
        else:
            self.__inventory[item] = self.__inventory.get(item, 0) + count

    def testRequirements(self, req):
        if isinstance(req, str):
            return req in self.__inventory
        if req is None:
            return True
        if req.test(self.__inventory):
            return True
        return False

    def dump(self, logic):
        failed = 0
        for loc in logic.location_list:
            if loc not in self.__visited:
                failed += 1
        for loc in self.__visited:
            for target, req in loc.connections:
                if target not in self.__visited:
                    print("Missing:", req)
        for item, amount in sorted(self.__inventory.items()):
            print("%s: %d" % (item, amount))
        print("Cannot reach: %d locations" % (failed))
