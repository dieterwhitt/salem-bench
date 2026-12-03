# dieter whittngham
# 12/03/2026
from sim.common.role import Role


class Consigliere(Role):
    alignment = "Mafia Support"

    priority = 8

    def apply(self, night, actor, action):
        player = night.game[action.target]
        name = "Arsonist" if player.doused else player.role.name
        night.info(actor, f"Player {action.target} appears to be {name}.")
