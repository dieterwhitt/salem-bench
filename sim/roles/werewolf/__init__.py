# dieter whittngham
# 12/03/2026
from sim.common.role import Role


class Werewolf(Role):
    """On full moons, rampage at a house or stay home and attack visitors."""

    alignment = "Neutral Killing"

    goal = "Eliminate the Town, Mafia and other killers."
    unique = True
    defense = 1
    self_target = True
    passive = True
    priority = 7

    def targets(self, game, actor):
        return super().targets(game, actor) if game.full_moon else []

    def apply(self, night, actor, action):
        if not night.game.full_moon or actor == night.game.prisoner:
            return
        target = action.target or actor
        if target != actor and target != night.game.prisoner:
            night.attack(actor, target, 2)
        for visitor in night.visitors[target]:
            if visitor != actor:
                night.attack(actor, visitor, 2, direct=False)
