# dieter whittngham
# 12/03/2026
from sim.common.role import Role


class Executioner(Role):
    """Get your assigned Town target hanged while alive. A night death makes you a Jester."""

    alignment = "Neutral Evil"

    goal = "Get your assigned target hanged while you live."
    schema = None
    defense = 1
    target: int | None = None
