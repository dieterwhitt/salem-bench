# dieter whittngham
# 12/03/2026
from sim.common.role import Role


class Mafioso(Role):
    alignment = "Mafia Killing"

    unique = True

    def apply(self, night, actor, action):
        night.attack(actor, action.target, cause="Mafia")
