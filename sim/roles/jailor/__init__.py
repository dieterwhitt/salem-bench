# dieter whittngham
# 12/03/2026
from sim.common.actions import Seat
from sim.common.role import Role


class Jailor(Role):
    """Choose a prisoner by day. Speak anonymously at night and optionally execute."""

    alignment = "Town Killing"

    unique = True
    starting_charges = 3
    visits = 0

    def targets(self, game, actor):
        if game.prisoner and game.day > 1 and self.charges:
            return [game.prisoner]
        return []

    def day_tool(self, game, actor):
        def jail(target: Seat | None) -> str:
            """Select a living prisoner for tonight, or null to cancel."""
            if target is not None and (target == actor or target not in game.living):
                return "Choose another living player."
            game.prisoner = target
            return "Prisoner selection saved."
        return jail

    def apply(self, night, actor, action):
        self.charges -= 1
        if night.game[action.target].role.faction == "Town":
            self.charges = 0
        night.executed = action.target
        night.attack(actor, action.target, 3, direct=False)
