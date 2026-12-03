# dieter whittngham
# 12/03/2026
from sim.common.role import Role


class Spy(Role):
    """See Mafia visits each night. Bug one house to hear what happens there."""

    alignment = "Town Investigative"

    self_target = True
    priority = 9
    passive = True

    def apply(self, night, actor, action):
        visits = [target for target, visitors in night.visitors.items()
                  for v in visitors if night.game[v].role.faction == "Mafia"
                  and v not in night.disguises]
        report = ", ".join(f"Player {s}" for s in sorted(visits)) or "nobody"
        night.info(actor, f"The Mafia visited {report}.")
        if action.target is not None:
            night.bugs[actor] = action.target
