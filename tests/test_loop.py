# dieter whittngham
# 12/03/2026
import asyncio
import unittest
from random import Random

from sim.common.actions import Bid, Pair, Speech, Target, Verdict
from sim.common.game import Game
from sim.common.loop import Loop, Room, Turn, player_tools
from sim.common.roster import draw_roster
from sim.common.settings import Settings
from sim.roles import (Blackmailer, Doctor, Executioner, Jailor, Jester, Mafioso,
                       Mayor, Medium)
from test_night import board


class LoopTests(unittest.IsolatedAsyncioTestCase):
    async def test_parallel_bids_then_ordered_private_speech(self):
        game = board(Doctor, Mafioso, Mayor, Blackmailer)
        started: list[int] = []
        snapshots: dict[int, str] = {}
        all_ready = asyncio.Event()

        async def decide(turn: Turn):
            if turn.schema is Bid:
                self.assertIn("chat cycle 1/1", turn.instruction)
                started.append(turn.seat)
                if len(started) == 4:
                    all_ready.set()
                await all_ready.wait()
                return Bid(bid={1: "EARLY", 2: "MIDDLE"}.get(turn.seat, "LATE"))
            snapshots[turn.seat] = turn.observation
            if turn.seat == 1:
                return Speech(kind="whisper", text="private clue", recipient=2)
            if turn.seat == 2:
                return Speech(kind="message", text="public answer")
            return Speech()

        await asyncio.wait_for(Loop(game, decide).chat(
            "opening", Room("Town chat", game.living)), 2)
        self.assertIn("private clue", snapshots[2])
        self.assertIn("Player 1 whispered to Player 2.", snapshots[3])
        self.assertNotIn("private clue", snapshots[3])
        self.assertIn("private clue", snapshots[4])
        self.assertIn("[Whisper]", snapshots[4])
        self.assertNotIn("[Whisper]", snapshots[3])
        self.assertIn("public answer", snapshots[3])
        self.assertNotIn("Player 2 (Mafioso)", snapshots[3])
        self.assertTrue(any("Player 2 (Mafioso)" in e.render(None)
                            for e in game.events))

    async def test_weighted_trial_and_jester_haunt(self):
        game = board(Mayor, Jester, Mafioso, Doctor, Jailor)
        game[1].role.revealed = True
        game.day = 2

        async def decide(t: Turn):
            if t.schema is Target:
                return Target(target=2 if t.seat == 1 else None)
            if t.schema is Verdict:
                return Verdict(vote="guilty" if t.seat == 1 else "innocent")
            return t.schema()

        loop = Loop(game, decide)
        await loop.trials()
        self.assertTrue(game[2].alive) # three guilty and three innocent
        game.death(5, "test", "Jailor", "")
        await loop.trials()
        self.assertFalse(game[2].alive)
        self.assertTrue(game[2].won)
        self.assertEqual(game[2].role.haunt, [1])
        await loop.night()
        self.assertFalse(game[1].alive)

    async def test_every_seeded_game_finishes_with_legal_actions(self):
        seen: set[str] = set()
        for seed in range(60):
            rng = Random(seed)
            settings = Settings()
            for phase in type(settings.chat_cycles_per_phase).model_fields:
                setattr(settings.chat_cycles_per_phase, phase, 0)
            game = Game(draw_roster(rng, settings.models), settings, rng)

            async def decide(t: Turn):
                role = game[t.seat].role
                seen.add(role.name)
                if game.phase == "dusk":
                    for tool in t.tools:
                        if tool.__name__ == "jail":
                            tool(rng.choice([s for s in game.living if s != t.seat]))
                        elif tool.__name__ == "reveal":
                            tool()
                if game.phase == "night actions":
                    options = role.targets(game, t.seat)
                    if not options or t.seat == game.prisoner:
                        return t.schema()
                    target = rng.choice(options)
                    if issubclass(t.schema, Pair):
                        seconds = [s for s in role.second_targets(game, t.seat)
                                   if s != target or not role.distinct_targets]
                        return t.schema(target=target, second=rng.choice(seconds))
                    return t.schema(target=target)
                return t.schema()

            self.assertIsNotNone(await Loop(game, decide).run())
            self.assertLess(game.day, 50)
        self.assertTrue({"Witch", "Arsonist", "Ambusher", "Medium"} <= seen)

    def test_tools_limits_and_private_state(self):
        game = board(Doctor, Executioner, Mafioso)
        tools = {t.__name__: t for t in player_tools(game, 1, True)}
        tools["write_scratch"]("personal")
        tools["write_will"]("publish")
        tools["write_will"]("X" * (game.settings.will_char_limit + 1))
        self.assertEqual(game[1].will, "publish")
        self.assertNotIn("personal", game.context(2))
        game.death(1, "Mafia", "Doctor", game[1].will)
        game.succession([1])
        self.assertIsInstance(game[2].role, Jester)
        self.assertIn("publish", game.context(2))
        self.assertNotIn("write_will", [t.__name__ for t in player_tools(game, 1, True)])

    async def test_private_rooms_identify_the_channel_only_to_its_members(self):
        game = board(Jailor, Doctor, Mafioso, Blackmailer, Medium, Medium, Doctor)
        game.prisoner = 2
        game.death(6, "test", "Medium", "")
        game[6].role.seance_target = 7

        async def decide(turn: Turn):
            if turn.schema is Speech:
                return Speech(kind="message", text="Anyone here?")
            return turn.schema()

        await Loop(game, decide).night()
        rooms = {"Jailor chat": {1, 2}, "Mafia chat": {3, 4},
                 "Dead chat": {5, 6}, "Medium seance": {6, 7}}
        for channel, members in rooms.items():
            lines = [e for e in game.events if e.channel == channel]
            self.assertTrue(lines, channel)
            for line in lines:
                self.assertIn(f"[{channel}]", line.render(None))
                for seat in game.players:
                    if seat in members:
                        self.assertIn(f"[{channel}]", line.render(seat))
                    else:
                        self.assertIsNone(line.render(seat))
        jail = next(e for e in game.events if e.text.startswith("Jailor:"))
        self.assertNotIn("Player 1", jail.render(2))
        self.assertIn("Player 1 (Jailor)", jail.render(None))
        seance = next(e for e in game.events if e.channel == "Medium seance"
                      and e.text.startswith("Medium:"))
        self.assertNotIn("Player 6", seance.render(7))
