# dieter whittngham
# 12/03/2026
from sim.common.actions import Pair
from sim.common.role import Role


class Witch(Role):
    """Control the first player's action onto the second and receive their results."""

    alignment = "Neutral Evil"

    goal = "Survive to see the Town lose."
    schema = Pair
    distinct_targets = False
    defense = 1
    priority = 1
    block_immune = True

    def apply(self, night, actor, action):
        night.control(actor, action.target, action.second)
