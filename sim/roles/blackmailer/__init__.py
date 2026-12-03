# dieter whittngham
# 12/03/2026
from sim.common.role import Role


class Blackmailer(Role):
    """Read daytime whispers and silence one player for the following day."""

    alignment = "Mafia Support"

    def apply(self, night, actor, action):
        night.game[action.target].silenced = True
        night.notice(action.target, "You were blackmailed.")
