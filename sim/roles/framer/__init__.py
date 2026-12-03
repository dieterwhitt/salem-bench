# dieter whittngham
# 12/03/2026
from sim.common.role import Role


class Framer(Role):
    """Frame a target as suspicious until a Sheriff or Investigator checks them."""

    alignment = "Mafia Deception"

    def apply(self, night, actor, action):
        night.game[action.target].framed = True
