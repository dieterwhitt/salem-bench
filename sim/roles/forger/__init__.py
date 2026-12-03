# dieter whittngham
# 12/03/2026
from sim.common.actions import Target
from sim.common.role import Role


class Forge(Target):
    role: str = "Framer"
    will: str = ""


class Forger(Role):
    """Replace a victim's public role and last will if they die the night you visit."""

    alignment = "Mafia Deception"

    schema = Forge
    starting_charges = 2

    def targets(self, game, actor):
        return super().targets(game, actor) if self.charges else []

    def check(self, game, actor, action):
        from sim.roles import RANKED_ROLES

        return (super().check(game, actor, action)
                and len(action.will) <= game.settings.will_char_limit
                and action.role in {r.name for r in RANKED_ROLES})

    def apply(self, night, actor, action):
        self.charges -= 1
        night.forgeries[action.target] = action
