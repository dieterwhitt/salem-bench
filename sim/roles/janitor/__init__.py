# dieter whittngham
# 12/03/2026
from sim.common.role import Role


class Janitor(Role):
    """Clean a target's role and will if they die that night. You learn both."""

    alignment = "Mafia Deception"

    starting_charges = 3

    def targets(self, game, actor):
        return super().targets(game, actor) if self.charges else []

    def apply(self, night, actor, action):
        self.charges -= 1
        night.cleaners[action.target].append(actor)
