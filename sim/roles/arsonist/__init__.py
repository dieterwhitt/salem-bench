# dieter whittngham
# 12/03/2026
from sim.common.role import Role


class Arsonist(Role):
    """Douse a player or ignite by selecting yourself. Visitors are doused automatically."""

    alignment = "Neutral Killing"

    goal = "Eliminate the Town, Mafia and other killers."
    self_target = True
    defense = 1
    passive = True
    priority = 7

    def apply(self, night, actor, action):
        for visitor in night.visitors[actor]:
            night.game[visitor].doused = True
        if actor in night.blocked or actor == night.game.prisoner:
            return
        if action.target == actor:
            for seat in night.game.living:
                if night.game[seat].doused:
                    night.attack(actor, seat, 3, direct=False)
        elif action.target is None:
            night.game[actor].doused = False
        else:
            night.game[action.target].doused = True
