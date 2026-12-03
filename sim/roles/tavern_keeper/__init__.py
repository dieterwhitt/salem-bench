# dieter whittngham
# 12/03/2026
from sim.common.role import Role


class TavernKeeper(Role):
    alignment = "Town Support"

    priority = 3
    block_immune = True

    def apply(self, night, actor, action):
        night.block(actor, action.target)
