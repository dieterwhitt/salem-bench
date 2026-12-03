# dieter whittngham
# 12/03/2026
from sim.common.role import Role


class Mayor(Role):
    """Reveal once by day for three votes. Revealing disables whispers and healing."""

    alignment = "Town Support"

    unique = True
    schema = None
    revealed = False

    def day_tool(self, game, actor):
        if self.revealed:
            return None

        def reveal() -> str:
            """Publicly reveal yourself as the Mayor."""
            if not self.revealed:
                self.revealed = True
                game.emit(f"Player {actor} revealed as Mayor.")
            return "You are revealed."
        return reveal
