# dieter whittngham
# 12/03/2026
from sim.common.actions import Pair, Target
from sim.common.role import Role


class Retributionist(Role):
    """Use a dead Town visitor's ability on a living player. Each corpse works once."""

    alignment = "Town Support"

    unique = True
    schema = Pair
    priority = 2
    block_immune = control_immune = True

    def __init__(self):
        super().__init__()
        self.used: set[int] = set() # corpses already raised

    def targets(self, game, actor):
        usable = {"Doctor", "Bodyguard", "Investigator", "Sheriff", "Lookout",
                  "Spy", "Tavern Keeper", "Vigilante"}
        return [s for s, p in game.players.items() if not p.alive
                and p.graveyard_role in usable and s not in self.used]

    def apply(self, night, actor, action):
        corpse = action.target
        self.used.add(corpse)
        if night.game[corpse].role.name != night.game[corpse].graveyard_role:
            night.info(actor, "The corpse could not use that ability.")
            return
        night.raised[corpse] = actor
        night.actions[corpse] = Target(target=action.second)
