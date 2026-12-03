# dieter whittngham
# 12/03/2026
import unittest
from collections import Counter
from random import Random

from sim.common.roster import draw_roster
from sim.common.settings import ModelOverride, Models
from sim.roles import RANKED_ROLES


class RosterTests(unittest.TestCase):
    def test_seeded_slots_and_unique_roles(self):
        seen: set[str] = set()
        for seed in range(100):
            seats = draw_roster(Random(seed), Models())
            roles = [p.role for p in seats.values()]
            names = [r.name for r in roles]
            self.assertEqual(list(seats), list(range(1, 16)))
            self.assertEqual(Counter(r.faction for r in roles),
                             {"Town": 9, "Mafia": 4, "Neutral": 2})
            self.assertGreaterEqual(sum(r.alignment == "Town Investigative"
                                        for r in roles), 2)
            self.assertTrue(all(names.count(r.name) == 1 for r in roles if r.unique))
            self.assertTrue({"Jailor", "Godfather", "Mafioso"} <= set(names))
            seen.update(names)
        self.assertEqual(seen, {r.name for r in RANKED_ROLES})

    def test_override_reaches_every_role_and_selects_one_seat(self):
        for role in RANKED_ROLES:
            models = Models(mafia="m", neutral="n", override=ModelOverride(
                role=role.name, model="special"))
            seats = draw_roster(Random(42), models)
            self.assertEqual([p.role.name for p in seats.values()
                              if p.model == "special"], [role.name])
        with self.assertRaisesRegex(ValueError, "Unknown ranked role"):
            draw_roster(Random(1), Models(override=ModelOverride(
                role="Vampire", model="special")))
