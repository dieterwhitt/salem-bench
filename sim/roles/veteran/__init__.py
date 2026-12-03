# dieter whittngham
# 12/03/2026
from sim.common.role import Role


class Veteran(Role):
    """Target yourself to go on alert, gain basic defense and attack all visitors."""

    alignment = "Town Killing"

    unique = True
    starting_charges = 3
    block_immune = control_immune = True
    visits = 0

    def targets(self, game, actor):
        return [actor] if self.charges else []

    def apply(self, night, actor, action):
        self.charges -= 1
        night.defense[actor] = max(night.defense[actor], 1)
        for visitor in night.visitors[actor]:
            night.attack(actor, visitor, 2, direct=False)
