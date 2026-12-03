# dieter whittngham
# 12/03/2026
from sim.common.actions import Pair
from sim.common.role import Role


class Disguiser(Role):
    """Disguise one Mafia member as a non-Mafia player for the night's investigations."""

    alignment = "Mafia Deception"

    schema = Pair
    visits = 2

    def targets(self, game, actor):
        return [s for s in game.living if game[s].role.faction == "Mafia"]

    def second_targets(self, game, actor):
        return [s for s in game.living if game[s].role.faction != "Mafia"]

    def apply(self, night, actor, action):
        night.disguises[action.target] = action.second
