from .pot import Pot, DUNGEON_NAMES, OVERWORLD_AREAS
from checkMetadata import CheckMetadata


class EnemyDrop(Pot):
    # An enemy (or miniboss) with a check: it drops the item when killed (patches/enemydrops.py). The item is kept as
    # a pot's (POT_BANK, by the index; pots and enemies share the numbering and the taken bits)
    def __init__(self, room, order, x, y, index, dungeon, entity, area_room=None):
        self.order, self.entity = order, entity
        super().__init__(room, x, y, index, dungeon, "enemy")
        import entityData
        name = entityData.NAME[entity].replace("_", " ").title() if entity < len(entityData.NAME) else "Enemy"
        if dungeon is not None:
            area = DUNGEON_NAMES.get(dungeon, "Dungeon")
        elif room < 0x100:
            area = OVERWORLD_AREAS.get(room, "Koholint")
        else:
            area = OVERWORLD_AREAS.get(area_room, "Koholint") if area_room is not None else "Koholint"
        self.metadata = CheckMetadata("%s %d,%d (room %03X)" % (name, x, y, room), area)

    @property
    def nameId(self):
        return "0x%03X-ENEMY%X" % (self.room, self.order)

    def __repr__(self):
        return "Enemy:%03x:%d" % (self.room, self.order)
