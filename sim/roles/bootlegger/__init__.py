# dieter whittngham
# 12/03/2026
from sim.common.role import Role


class Bootlegger(Role):
    """Block a non-Mafia player's night ability. You are immune to roleblocks."""

    alignment = "Mafia Support"

    priority = 3
    block_immune = True

    def apply(self, night, actor, action):
        night.block(actor, action.target)
