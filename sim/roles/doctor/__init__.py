# dieter whittngham
# 12/03/2026
from sim.common.role import Role


class Doctor(Role):
    """Give a player powerful defense. You can heal yourself once."""

    alignment = "Town Protective"

    self_target = True
    starting_charges = 1

    def targets(self, game, actor):
        return [s for s in super().targets(game, actor)
                if (s != actor or self.charges) and not game.revealed_mayor(s)]

    def apply(self, night, actor, action):
        if night.game.revealed_mayor(action.target):
            return
        night.healers[action.target].append(actor)
        if actor == action.target:
            self.charges = max(0, self.charges - 1)
