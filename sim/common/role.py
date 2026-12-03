# dieter whittngham
# 12/03/2026
import re

from sim.common.actions import Pair, Target


class Role:
    """Role card and ability rules. Each seat gets its own instance."""

    alignment: str
    name: str
    goal = ""
    unique = False
    schema: type[Target] | None = Target
    priority = 5 # early redirects and blocks precede ordinary actions and results
    visits = 1 # number of selected houses physically visited
    passive = False # whether a night with no selected target still has an effect
    self_target = False
    distinct_targets = True
    defense = 0 # an attack must exceed this strength to kill
    block_immune = False
    control_immune = False
    starting_charges: int | None = None

    def __init_subclass__(cls):
        cls.name = re.sub(r"(?<!^)(?=[A-Z])", " ", cls.__name__)

    def __init__(self):
        self.charges = self.starting_charges # remaining limited uses

    @property
    def faction(self) -> str:
        """Get the faction used for team and model selection."""
        return self.alignment.split()[0]

    def targets(self, game, actor: int) -> list[int]:
        """List legal first targets visible to the acting player."""
        return [
            seat for seat in game.living
            if (seat != actor or self.self_target)
            and (self.faction != "Mafia" or game[seat].role.faction != "Mafia")
        ]

    def second_targets(self, game, actor: int) -> list[int]:
        """List second targets for a two-target ability."""
        return game.living

    def check(self, game, actor: int, action: Target) -> bool:
        """Check a choice before hidden interactions redirect it."""
        if action.target is None:
            return not isinstance(action, Pair) or action.second is None
        if action.target not in self.targets(game, actor):
            return False
        if isinstance(action, Pair):
            return (action.second in self.second_targets(game, actor)
                    and (not self.distinct_targets or action.target != action.second))
        return True

    def apply(self, night, actor: int, action: Target) -> None:
        """Resolve the selected ability at its night priority."""

    def day_tool(self, game, actor: int):
        """Return the daytime ability available to this seat."""
        return None
