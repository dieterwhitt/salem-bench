# dieter whittngham
# 12/03/2026
from sim.common.role import Role


RESULTS = (
    ("Vigilante", "Veteran", "Mafioso", "Ambusher"),
    ("Medium", "Janitor", "Retributionist"),
    ("Survivor", "Vampire Hunter", "Amnesiac"),
    ("Spy", "Blackmailer", "Jailor"),
    ("Sheriff", "Executioner", "Werewolf"),
    ("Framer", "Vampire", "Jester"),
    ("Lookout", "Forger", "Witch"),
    ("Tavern Keeper", "Transporter", "Bootlegger", "Hypnotist"),
    ("Doctor", "Disguiser", "Serial Killer"),
    ("Investigator", "Consigliere", "Mayor"),
    ("Bodyguard", "Godfather", "Arsonist"),
)


class Investigator(Role):
    """Inspect one player for a group of possible roles."""

    alignment = "Town Investigative"

    priority = 8

    def apply(self, night, actor, action):
        target = action.target
        name = night.apparent(target, detect_douse=True).name
        group = next(group for group in RESULTS if name in group)
        night.examined.add(target)
        night.info(actor, f"Player {target} could be " + ", ".join(group) + ".")
