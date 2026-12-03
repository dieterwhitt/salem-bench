# dieter whittngham
# 12/03/2026
from sim.common.role import Role


class Bodyguard(Role):
    """Intercept one direct attack and counterattack. Vest yourself once."""

    alignment = "Town Protective"

    self_target = True
    starting_charges = 1

    def targets(self, game, actor):
        return [s for s in super().targets(game, actor) if s != actor or self.charges]

    def apply(self, night, actor, action):
        if actor == action.target:
            self.charges = max(0, self.charges - 1)
            night.defense[actor] = max(night.defense[actor], 1)
        else:
            night.guards[action.target].append(actor)
