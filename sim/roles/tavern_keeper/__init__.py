# dieter whittngham
# 12/03/2026
from sim.common.role import Role


class TavernKeeper(Role):
    """Block one player's night ability. You are immune to roleblocks."""

    alignment = "Town Support"

    priority = 3
    block_immune = True

    def apply(self, night, actor, action):
        night.block(actor, action.target)
