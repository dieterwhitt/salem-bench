# dieter whittngham
# 12/03/2026
from sim.common.role import Role


class Godfather(Role):
    """Order a Mafia kill. If the Mafioso is unavailable, make the attack yourself."""

    alignment = "Mafia Killing"

    unique = True
    defense = 1
    visits = 0
    priority = 4

    def apply(self, night, actor, action):
        night.mafia_order(actor, action.target)
