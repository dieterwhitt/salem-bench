# dieter whittngham
# 12/03/2026
from sim.common.actions import Target
from sim.common.role import Role


class Stab(Target):
    cautious: bool = False


class SerialKiller(Role):
    alignment = "Neutral Killing"

    schema = Stab
    defense = 1
    block_immune = True

    def apply(self, night, actor, action):
        night.attack(actor, action.target)
