from .droppedKey import DroppedKey
from .constants import *


class FishingMinigame(DroppedKey):
    def __init__(self):
        super().__init__(0x2B1)

    def configure(self, options):
        if options.heartpiece:
            super().configure(options)
        else:
            self.OPTIONS = [HEART_PIECE]
        if getattr(options, "skipfishing", False):  # (patches/fishingMinigame.py skipFishing: no traps among his fish)
            self.OPTIONS = [item for item in self.OPTIONS if item not in TRAP_ITEMS + (GEL, MINUS_DROP)]
