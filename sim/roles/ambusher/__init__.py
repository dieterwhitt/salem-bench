# dieter whittngham
# 12/03/2026
from sim.common.role import Role


class Ambusher(Role):
    """Attack one non-Mafia visitor to a house. The other visitors can identify you."""

    alignment = "Mafia Killing"

    unique = True

    def apply(self, night, actor, action):
        visitors = night.visitors[action.target]
        victims = [s for s in visitors if night.game[s].role.faction != "Mafia"]
        for seat in visitors:
            if seat != actor:
                night.info(seat, f"You saw Player {actor} preparing an ambush.")
        if victims:
            night.attack(actor, night.game.rng.choice(victims), direct=False)
