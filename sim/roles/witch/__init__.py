# dieter whittngham
# 12/03/2026
from sim.common.actions import Pair
from sim.common.role import Role


class Witch(Role):
    alignment = "Neutral Evil"

    schema = Pair
    distinct_targets = False
    defense = 1
    priority = 1
    block_immune = True

    def apply(self, night, actor, action):
        night.control(actor, action.target, action.second)
