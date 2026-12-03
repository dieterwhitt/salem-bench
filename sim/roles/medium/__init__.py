# dieter whittngham
# 12/03/2026
from sim.common.actions import Seat
from sim.common.role import Role


class Medium(Role):
    """Speak anonymously to the dead at night. After death, seance one living player."""

    alignment = "Town Support"

    schema = None
    starting_charges = 1
    seance_target: int | None = None

    def day_tool(self, game, actor):
        if game[actor].alive or not self.charges:
            return None

        def seance(target: Seat) -> str:
            """Select a living player for a private conversation tonight."""
            if target not in game.living:
                return "Choose a living player."
            self.seance_target = target
            return "Seance selection saved."
        return seance
