# dieter whittngham
# 12/03/2026
from sim.common.role import Role


class Jester(Role):
    """If hanged, haunt a guilty or abstaining voter the following night."""

    alignment = "Neutral Evil"

    goal = "Get yourself hanged."
    visits = 0
    passive = True

    def __init__(self):
        super().__init__()
        self.haunt: list[int] = [] # eligible surviving voters

    def targets(self, game, actor):
        return [s for s in self.haunt if game[s].alive]

    def apply(self, night, actor, action):
        targets = self.targets(night.game, actor)
        if targets:
            target = action.target or night.game.rng.choice(targets)
            night.attack(actor, target, 3, direct=False)
        self.haunt.clear()
