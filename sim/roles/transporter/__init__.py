# dieter whittngham
# 12/03/2026
from sim.common.actions import Pair
from sim.common.role import Role


class Transporter(Role):
    """Swap two living players, redirecting incoming actions between their houses."""

    alignment = "Town Support"

    schema = Pair
    self_target = True
    visits = 2
    priority = 0
    block_immune = control_immune = True

    def apply(self, night, actor, action):
        night.transport(action.target, action.second)
