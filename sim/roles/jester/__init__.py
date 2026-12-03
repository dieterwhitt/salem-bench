# dieter whittngham
# 12/03/2026
from sim.common.role import Role


class Jester(Role):
    alignment = "Neutral Evil"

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
