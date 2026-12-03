# dieter whittngham
# 12/03/2026
from sim.common.role import Role


class Lookout(Role):
    """Watch a house and identify up to three of its other visitors."""

    alignment = "Town Investigative"

    priority = 8

    def apply(self, night, actor, action):
        visitors = [n for n in night.visitors[action.target] if n != actor]
        seen = night.game.rng.sample(visitors, min(3, len(visitors)))
        names = [f"Player {night.disguises.get(n, n)}" for n in seen]
        report = ", ".join(names) or "nobody"
        if len(visitors) > 3:
            report += " and other visitors"
        night.info(actor, f"Visitors to Player {action.target}: {report}.")
