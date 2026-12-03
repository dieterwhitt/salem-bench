# dieter whittngham
# 12/03/2026
from sim.common.actions import Target
from sim.common.role import Role


class Stab(Target):
    cautious: bool = False


class SerialKiller(Role):
    """Attack a player and your roleblockers. Choose cautious to spare roleblockers."""

    alignment = "Neutral Killing"

    goal = "Eliminate the Town, Mafia and other killers."
    schema = Stab
    defense = 1
    block_immune = True

    def apply(self, night, actor, action):
        night.attack(actor, action.target)
