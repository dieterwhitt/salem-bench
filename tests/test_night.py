# dieter whittngham
# 12/03/2026
import unittest
from random import Random

from sim.common.actions import Pair, Target
from sim.common.game import Game
from sim.common.night import Night
from sim.common.roster import Player
from sim.common.settings import Settings
from sim.roles import (Bodyguard, Doctor, Forger, Framer, Godfather, Investigator,
                       Jailor, Janitor, Lookout, Mafioso, SerialKiller, Sheriff,
                       Spy, TavernKeeper, Transporter, Veteran, Witch)
from sim.roles.forger import Forge
from sim.roles.serial_killer import Stab


def board(*roles) -> Game:
    """Build a known board for testing simultaneous actions."""
    players = {s: Player(role(), "default") for s, role in enumerate(roles, 1)}
    return Game(players, Settings(), Random(1))


class NightTests(unittest.TestCase):
    def test_dawn_roster_includes_survivors_after_promotions(self):
        game = board(Jailor, Godfather, Mafioso)
        game.day = game.prisoner = 2
        Night(game, {1: Target(target=2)}).run()
        roster = game.events[-1]
        self.assertEqual(roster.render(None), "[3 dawn] [spectator only] "
                         "Alive (2): Player 1 (Jailor), Player 3 (Godfather)")
        for seat in game.players:
            self.assertIsNone(roster.render(seat))
            view = game.context(seat)
            self.assertNotIn("Alive (", view)
            self.assertIn('"living_seats": [1, 3]', view)

    def test_mafia_order_and_simultaneous_visitors(self):
        game = board(Godfather, Mafioso, SerialKiller, Doctor, Lookout, Sheriff)
        night = Night(game, {1: Target(target=6), 2: Target(target=4),
                             3: Stab(target=4), 4: Target(target=6),
                             5: Target(target=6)})
        night.run()
        self.assertEqual(night.visitors[6], [2, 4, 5])
        self.assertTrue(game[6].alive)
        self.assertFalse(game[4].alive)
        self.assertIn("Visitors to Player 6", game.context(5))
        self.assertNotIn("Visitors to Player 6", game.context(2))

    def test_bodyguard_intercepts_only_one_attack(self):
        game = board(Bodyguard, Mafioso, SerialKiller, Sheriff)
        Night(game, {1: Target(target=4), 2: Target(target=4),
                     3: Stab(target=4)}).run()
        self.assertEqual(game.living, [3])

    def test_transport_then_block_then_investigation(self):
        game = board(Transporter, TavernKeeper, Mafioso, Doctor, Sheriff, Framer)
        Night(game, {1: Pair(target=3, second=4), 2: Target(target=4),
                     3: Target(target=1), 6: Target(target=5),
                     5: Target(target=3)}).run()
        self.assertEqual(len(game.living), 6)
        self.assertIn("Player 4 appears innocent", game.context(5))
        self.assertTrue(game[5].framed)
        Night(game, {5: Target(target=6)}).run()
        self.assertIn("Player 6 appears suspicious", game.context(5))

    def test_jailed_serial_killer_and_execution(self):
        for execute in (True, False):
            game = board(Jailor, SerialKiller, Spy)
            game.prisoner = game.day = 2
            Night(game, {1: Target(target=2 if execute else None)}).run()
            self.assertEqual(game[1].alive, execute)
            self.assertEqual(game[2].alive, not execute)

    def test_janitor_and_forgery_views(self):
        for deceiver in (Janitor, Forger):
            game = board(deceiver, Mafioso, Investigator, Doctor, SerialKiller)
            game[3].will, game[3].scratch = "original", "SECRET"
            action = (Forge(target=3, role="Witch", will="forged")
                      if deceiver is Forger else Target(target=3))
            Night(game, {1: action, 2: Target(target=3), 5: Stab(target=3)}).run()
            self.assertEqual(game[3].graveyard_role,
                             "Witch" if deceiver is Forger else "Cleaned")
            self.assertNotIn("original", game.context(4))
            self.assertNotIn("SECRET", game.context(4))
            self.assertIn("forged" if deceiver is Forger else "original",
                          game.context(1))
            summary = game.stats.report(1, "running")["summary"]
            self.assertEqual(summary["deaths_by_cause"], {"Mafia": 1,
                                                         "Serial Killer": 1})
            reveal = "incorrect" if deceiver is Forger else "hidden"
            self.assertEqual(summary["graveyard_reveals"], {reveal: 1})

    def test_witch_steals_result_and_veteran_hits_all_visitors(self):
        game = board(Witch, Sheriff, Mafioso, Veteran)
        Night(game, {1: Pair(target=2, second=3), 2: Target(target=4),
                     3: Target(target=4), 4: Target(target=4)}).run()
        self.assertIn("Player 3 appears suspicious", game.context(1))
        self.assertNotIn("appears suspicious", game.context(2))
        self.assertFalse(game[3].alive)
        self.assertTrue(game[4].alive)

    def test_witch_can_only_force_execution_onto_the_prisoner(self):
        for destination in (2, 3):
            game = board(Jailor, Doctor, Sheriff, Witch)
            game.prisoner = game.day = 2
            Night(game, {1: Target(target=2),
                         4: Pair(target=1, second=destination)}).run()
            self.assertEqual(game[2].alive, destination != 2)

    def test_replacement_mafioso_stays_mafioso(self):
        game = board(Godfather, Mafioso, Janitor, Sheriff)
        for s in (1, 2):
            game.death(s, "test", game[s].role.name, "")
        game.succession([1, 2])
        self.assertIsInstance(game[3].role, Mafioso)
        Night(game, {}).run()
        self.assertIsInstance(game[3].role, Mafioso)
