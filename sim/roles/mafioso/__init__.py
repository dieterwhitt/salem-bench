# dieter whittngham
# 12/03/2026
from sim.common.role import Role


class Mafioso(Role):
    """Carry out the Godfather's order, or choose a victim if there is no order."""

    alignment = "Mafia Killing"

    unique = True

    def apply(self, night, actor, action):
        night.attack(actor, action.target, cause="Mafia")
