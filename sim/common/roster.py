# dieter whittngham
# 12/03/2026
from dataclasses import dataclass
from random import Random

from sim.common.role import Role
from sim.common.settings import Models
from sim.roles import RANKED_ROLES

RANKED_SLOTS = (
    "Jailor", "Town Investigative", "Town Investigative", "Town Protective",
    *("Town",) * 5, "Godfather", "Mafioso", "Mafia Support", "Mafia",
    "Neutral Evil", "Neutral Killing",
)


@dataclass
class Player:
    """One seat's persistent state. Only the game constructs player views."""

    role: Role # true current role, including its remaining abilities
    model: str # model reference assigned to this seat at the draw
    alive: bool = True
    will: str = "" # last will, normally published on death
    scratch: str = "" # private notes, never published
    # role announced at death, possibly forged or "cleaned", absent while alive
    graveyard_role: str | None = None
    silenced: bool = False # blackmailed for the following day
    framed: bool = False # persists until a sheriff or investigator checks
    doused: bool = False # marked for the arsonist's next ignition
    won: bool = False # personal victory already earned by hanging
    day_chat_credits: int = 0 # remaining daytime messages or whispers


def draw_roster(rng: Random, models: Models) -> dict[int, Player]:
    """Draw the ranked slots and seat players after satisfying the override."""
    override = models.override
    if override and override.role not in {role.name for role in RANKED_ROLES}:
        raise ValueError(f"Unknown ranked role {override.role!r}")
    while True:
        drawn: list[type[Role]] = []
        for slot in RANKED_SLOTS:
            pool = [r for r in RANKED_ROLES
                    if slot in (r.name, r.alignment, r.alignment.split()[0])
                    and (not r.unique or r not in drawn)]
            drawn.append(rng.choice(pool))
        if not override or any(r.name == override.role for r in drawn):
            break

    rng.shuffle(drawn)
    players: dict[int, Player] = {}
    for seat, role_type in enumerate(drawn, 1):
        role = role_type()
        model = getattr(models, role.faction.lower())
        if override and role.name == override.role:
            # shuffled seat order chooses a single matching player
            model, override = override.model, None
        players[seat] = Player(role, model)
    return players
