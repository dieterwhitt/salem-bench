# dieter whittngham
# 12/03/2026
from sim.common.role import Role


class Consigliere(Role):
    """Inspect one player's exact role. Gasoline makes a target appear to be an Arsonist."""

    alignment = "Mafia Support"

    priority = 8

    def apply(self, night, actor, action):
        player = night.game[action.target]
        name = "Arsonist" if player.doused else player.role.name
        night.info(actor, f"Player {action.target} appears to be {name}.")
