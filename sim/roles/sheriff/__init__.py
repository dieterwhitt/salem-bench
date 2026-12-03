# dieter whittngham
# 12/03/2026
from sim.common.role import Role


class Sheriff(Role):
    """Check one player each night for suspicious activity."""

    alignment = "Town Investigative"

    priority = 8

    def apply(self, night, actor, action):
        target = action.target
        apparent = night.apparent(target)
        suspect = ((apparent.faction == "Mafia" and apparent.name != "Godfather")
                   or apparent.name == "Serial Killer"
                   or (apparent.name == "Werewolf" and night.game.full_moon))
        night.examined.add(target)
        result = "suspicious" if suspect else "innocent"
        night.info(actor, f"Player {target} appears {result}.")
