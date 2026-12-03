# dieter whittngham
# 12/03/2026
import argparse
import io
import unittest
from contextlib import chdir, redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from sim.common.game import Event
from sim.main import run


class TranscriptTests(unittest.IsolatedAsyncioTestCase):
    def test_private_audience_preserves_anonymity_and_multiline_text(self):
        event = Event(1, "night", "Jailor: claim?\nYour will?",
                      "Player 3 (Jailor): claim?\nYour will?", frozenset({3, 7}))
        self.assertEqual(event.render(None), "[1 night] [to Player 3, Player 7] "
                         "Player 3 (Jailor): claim?\n    Your will?")
        self.assertEqual(event.render(7), "[1 night] [to Player 7] "
                         "Jailor: claim?\n    Your will?")
        self.assertIsNone(event.render(2))

    async def test_each_game_keeps_its_full_transcript(self):
        async def decide(turn):
            """Have the jailor select a prisoner and let other decisions pass."""
            for tool in turn.tools:
                if tool.__name__ == "jail":
                    tool(2 if turn.seat == 1 else 1)
            return turn.schema()

        args = argparse.Namespace(config=Path("config.yaml"), seed=1,
                                  player=None, smoke_test=False)
        with TemporaryDirectory() as directory, chdir(directory):
            args.config.write_text("chat_cycles_per_phase: {opening: 0, "
                                   "discussion: 0, voting: 0, night: 0}\n")
            with (patch("sim.main.load_connections", return_value={}),
                  patch("sim.main.Agents") as agents,
                  redirect_stderr(io.StringIO()) as status):
                agents.return_value.decide = decide
                with redirect_stdout(io.StringIO()) as spectator:
                    await run(args)
                first = next(Path("logs").glob("*.log"))
                transcript = first.read_text()
                self.assertTrue(transcript.endswith(spectator.getvalue()))
                self.assertIn("Seed: 1\n", transcript)
                self.assertIn("gpt-6.2-sol", transcript)
                self.assertIn("Day 1 ----", transcript)
                self.assertIn("Night 1 ----", transcript)
                self.assertIn("Day 2 ----", transcript)
                self.assertRegex(transcript, r"\[1 night\] \[to Player [12]\] "
                                             "You are in jail tonight")
                self.assertIn("Winning seats:", transcript)

                args.player = 4
                with redirect_stdout(io.StringIO()) as player:
                    await run(args)
                logs = list(Path("logs").glob("*.log"))
                self.assertEqual(len(logs), 2)
                for path in logs:
                    self.assertEqual(path.read_text(), transcript)
                    self.assertIn(path.name, status.getvalue())
                self.assertNotIn("You are in jail tonight", player.getvalue())
