# dieter whittngham
# 12/03/2026
from typing import Literal

from sim.common.actions import Target
from sim.common.role import Role


MESSAGES = {
    "transported": "You were transported.",
    "blocked": "You were roleblocked.",
    "healed": "You were attacked and healed.",
    "controlled": "You were controlled.",
    "protected": "You were protected by a Bodyguard.",
    "poisoned": "You were poisoned.",
    "cured": "You were cured of poison.",
    "trapped": "A trap was triggered.",
}


class Hypnosis(Target):
    effect: Literal["transported", "blocked", "healed", "controlled",
                    "protected", "poisoned", "cured", "trapped"] = "transported"


class Hypnotist(Role):
    """Send one false night feedback message to a non-Mafia player."""

    alignment = "Mafia Deception"

    schema = Hypnosis

    def apply(self, night, actor, action):
        night.notice(action.target, MESSAGES[action.effect])
