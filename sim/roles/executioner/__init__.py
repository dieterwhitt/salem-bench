# dieter whittngham
# 12/03/2026
from sim.common.role import Role


class Executioner(Role):
    alignment = "Neutral Evil"

    schema = None
    defense = 1
    target: int | None = None
