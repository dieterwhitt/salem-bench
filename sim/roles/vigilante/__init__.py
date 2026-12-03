# dieter whittngham
# 12/03/2026
from sim.common.role import Role


class Vigilante(Role):
    alignment = "Town Killing"

    starting_charges = 3
    guilty = False

    def targets(self, game, actor):
        if game.day == 1 or not self.charges or self.guilty:
            return []
        return super().targets(game, actor)

    def apply(self, night, actor, action):
        if actor not in night.raised:
            if not self.charges or self.guilty:
                return
            self.charges -= 1
        night.attack(actor, action.target)
